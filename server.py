"""本地 Web 服务：静态页面 + JSON API，只依赖标准库。

    python server.py                     # 启动并打开浏览器
    python server.py --port 9000 --no-browser

默认只监听 127.0.0.1。API Key 只保存在进程内存里，不会写进任何文件；
没有 Key 时自动进入演示模式，工作流和审校界面都能完整体验。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from agent import __version__, storage
from agent.calendar import build_calendar
from agent.compliance import PLATFORM_RULES
from agent.knowledge import BrandKit
from agent.llm import DEFAULT_BASE_URL, DEFAULT_MODEL, LLMClient, LLMError
from agent.pipeline import generate_many, normalize_options, review_text
from agent.prompts import PLATFORMS

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
MAX_BODY = 1_000_000
MAX_BRIEF = 4000
PLATFORM_META = {
    name: {key: (list(value) if isinstance(value, tuple) else value) for key, value in PLATFORM_RULES[name].items()}
    for name in PLATFORMS
}


def _clean_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = value.replace("，", ",").replace("、", ",").replace("\n", ",").split(",")
    return [str(item).strip() for item in value if str(item).strip()]


class AppState:
    """进程内共享状态：品牌资料与模型配置。写入加锁，密钥只在内存。"""

    def __init__(self, kit_root: Path | None = None) -> None:
        self.lock = threading.Lock()
        self.kit_root = Path(kit_root) if kit_root else None
        self.kit = BrandKit.load(self.kit_root) if self.kit_root else BrandKit.load()
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.base_url = os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL).strip()
        self.model = os.getenv("LLM_MODEL", DEFAULT_MODEL).strip()
        self.mock = os.getenv("BRAND_AGENT_MOCK") == "1"

    def client(self) -> LLMClient:
        with self.lock:
            return LLMClient(api_key=self.api_key, base_url=self.base_url, model=self.model, allow_env_fallback=not self.mock)

    def status(self) -> dict:
        return {**self.client().describe(), "version": __version__, "kit": self.kit.summary(), "has_key": bool(self.api_key) and not self.mock}

    def kit_payload(self) -> dict:
        with self.lock:
            return {"voice": self.kit.voice, "product": self.kit.product, "banned": self.kit.banned}

    def update_kit(self, voice, product, banned) -> dict:
        if not isinstance(voice, str) or not isinstance(product, str):
            raise ValueError("品牌资料必须是文本")
        if len(voice) > 50_000 or len(product) > 50_000:
            raise ValueError("品牌资料过长（上限 5 万字）")
        with self.lock:
            self.kit = BrandKit(voice=voice.lstrip("\ufeff"), product=product.lstrip("\ufeff"), banned=_clean_list(banned))
            self.kit.save(self.kit_root)
            return self.kit.summary()

    def update_config(self, model, base_url, api_key, mock: bool | None = None) -> dict:
        with self.lock:
            if mock is not None:
                self.mock = bool(mock)
            if model:
                self.model = str(model).strip()[:80]
            if base_url:
                self.base_url = str(base_url).strip().rstrip("/")[:200]
            if api_key is not None and str(api_key).strip():
                self.api_key = str(api_key).strip()
        return self.status()


def make_handler(state: AppState):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"BrandContentAgent/{__version__}"

        def log_message(self, format: str, *args) -> None:  # noqa: A002 - 保持安静，出错时单独打印
            return

        # ---------- helpers
        def _send_bytes(self, body: bytes, status: int, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, payload, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(body, status, "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._send_json({"error": message}, status)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError("请求体过大")
            raw = self.rfile.read(length) if length else b""
            try:
                data = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ValueError("请求不是合法的 JSON") from None
            if not isinstance(data, dict):
                raise ValueError("请求必须是 JSON 对象")
            return data

        def _serve_file(self, relative: str) -> None:
            target = (WEB_DIR / relative).resolve()
            if WEB_DIR.resolve() not in target.parents or not target.is_file():
                raise FileNotFoundError(relative)
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
                content_type += "; charset=utf-8"
            self._send_bytes(target.read_bytes(), 200, content_type)

        def _platforms(self, value) -> list[str]:
            platforms = _clean_list(value) if isinstance(value, (list, str)) else []
            platforms = [platform for platform in platforms if platform in PLATFORMS]
            return platforms or list(PLATFORMS)

        @staticmethod
        def _brief(data: dict) -> str:
            brief = str(data.get("brief") or "").strip()
            if not brief:
                raise ValueError("请先填写产品 Brief")
            if len(brief) > MAX_BRIEF:
                raise ValueError("Brief 太长了")
            return brief

        # ---------- routes
        def do_GET(self) -> None:  # noqa: N802
            path = unquote(urlsplit(self.path).path)
            try:
                if path in ("/", "/index.html"):
                    return self._serve_file("index.html")
                if path == "/api/health":
                    return self._send_json(state.status())
                if path == "/api/brand_kit":
                    return self._send_json(state.kit_payload())
                if path == "/api/platforms":
                    return self._send_json({"platforms": PLATFORM_META})
                if path == "/api/history":
                    return self._send_json({"runs": storage.list_runs()})
                if path.startswith("/api/history/"):
                    return self._send_json(storage.load_run(path.rsplit("/", 1)[-1]))
                if path.startswith("/api/"):
                    return self._error(404, "接口不存在")
                return self._serve_file(path.lstrip("/"))
            except FileNotFoundError:
                self._error(404, "没有找到这个文件或记录")
            except ValueError as exc:
                self._error(400, str(exc))
            except Exception:  # noqa: BLE001
                self._crash()

        def do_POST(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            try:
                data = self._read_json()
                if path == "/api/generate":
                    platforms = self._platforms(data.get("platforms", data.get("platform")))
                    items = generate_many(self._brief(data), platforms, state.kit, state.client(), normalize_options(data.get("options")))
                    return self._send_json({"items": items})
                if path == "/api/review":
                    platform = str(data.get("platform") or "")
                    if platform not in PLATFORMS:
                        raise ValueError("请指定平台")
                    text = str(data.get("text") or "").strip()
                    if not text:
                        raise ValueError("稿件是空的")
                    result = review_text(text, platform, state.kit, state.client(), normalize_options(data.get("options")), self._brief(data))
                    return self._send_json({"review": result})
                if path == "/api/calendar":
                    try:
                        days = int(data.get("days") or 7)
                    except (TypeError, ValueError):
                        raise ValueError("天数必须是整数") from None
                    if not 1 <= days <= 30:
                        raise ValueError("天数需要在 1 到 30 之间")
                    calendar = build_calendar(self._brief(data), days, self._platforms(data.get("platforms")), state.kit, state.client())
                    return self._send_json({"calendar": calendar})
                if path == "/api/history":
                    run_id = storage.save_run(data)
                    return self._send_json({"id": run_id, "runs": storage.list_runs()})
                if path == "/api/brand_kit":
                    return self._send_json({"summary": state.update_kit(data.get("voice"), data.get("product"), data.get("banned"))})
                if path == "/api/config":
                    return self._send_json(state.update_config(data.get("model"), data.get("base_url"), data.get("api_key"), mock=data.get("mock")))
                return self._error(404, "接口不存在")
            except ValueError as exc:
                self._error(400, str(exc))
            except LLMError as exc:
                self._error(502, str(exc))
            except Exception:  # noqa: BLE001
                self._crash()

        def _crash(self) -> None:
            traceback.print_exc(file=sys.stderr)
            try:
                self._error(500, "服务出了点问题，请看终端里的错误信息")
            except OSError:
                pass

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(host: str = "127.0.0.1", port: int = 0, state: AppState | None = None) -> Server:
    """创建服务但不启动。测试用 port=0 让系统自动分配端口。"""
    return Server((host, port), make_handler(state or AppState()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="品牌内容创作 Agent 本地服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认只允许本机访问")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--kit", help="品牌资料目录，默认 data/brand_kit")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args(argv)

    state = AppState(Path(args.kit) if args.kit else None)
    server = make_server(args.host, args.port, state)
    host, port = server.server_address[:2]
    status = state.status()
    mode = "演示模式（未配置 API Key）" if status["mode"] == "mock" else f"已接入模型 {status['model']}"
    print(f"品牌内容创作 Agent {__version__}  {mode}")
    print(f"打开 http://{host}:{port}/  （Ctrl+C 停止）", flush=True)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{host}:{port}/")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
