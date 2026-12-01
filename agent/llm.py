"""LLM 调用封装：OpenAI 兼容接口（如智谱 GLM、OpenAI），未配置 Key 时为演示模式。

只依赖标准库：用 urllib 直接请求 `<base_url>/chat/completions`，
因此演示模式、测试和 CI 都不需要安装任何第三方包。
"""
from __future__ import annotations

import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

BASE = Path(__file__).resolve().parent.parent
DEFAULT_BASE_URL = "https://open.bigmodel.cn/api/paas/v4"
DEFAULT_MODEL = "glm-4-flash"


def load_env(path: Path | None = None) -> None:
    """从项目根目录读取 .env（兼容 BOM、export 前缀与常见引号），不覆盖已有环境变量。"""
    env_file = path or BASE / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if line.startswith("export "):
            line = line[7:].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


load_env()


class LLMError(RuntimeError):
    """调用失败时抛出。message 面向使用者，绝不包含密钥。"""


def extract_json(text: str) -> dict:
    """从模型输出里取出第一个完整的 JSON 对象。

    兼容 ```json 代码块、前后说明文字和尾随逗号；输出不完整或无法解析时抛出 LLMError。
    """
    if not isinstance(text, str) or not text.strip():
        raise LLMError("模型没有返回文本")
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.S)
    if fence:
        cleaned = fence.group(1).strip()
    start = cleaned.find("{")
    if start < 0:
        raise LLMError("模型输出里没有找到 JSON")
    depth, in_str, escaped, end = 0, False, False, -1
    for index in range(start, len(cleaned)):
        char = cleaned[index]
        if in_str:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_str = False
            continue
        if char == '"':
            in_str = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end < 0:
        raise LLMError("模型输出的 JSON 不完整，请重试")
    body = cleaned[start:end + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        try:
            return json.loads(re.sub(r",\s*([}\]])", r"\1", body))
        except json.JSONDecodeError as exc:
            raise LLMError(f"模型输出的 JSON 无法解析（{exc.msg}），请重试") from None


class LLMClient:
    """OpenAI 兼容接口的最小客户端。

    live 为 False 时处于演示模式：不发起任何请求，由 agent.mock 提供示例输出。
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 90.0,
        retries: int = 2,
        sleep: Callable[[float], None] = time.sleep,
        allow_env_fallback: bool = True,
    ) -> None:
        # 环境变量 BRAND_AGENT_MOCK=1 可以强制演示模式：截图、测试和离线演示时很有用
        forced_mock = os.getenv("BRAND_AGENT_MOCK") == "1" or not allow_env_fallback
        key = "" if forced_mock else (api_key or os.getenv("OPENAI_API_KEY") or "")
        self.api_key = key.strip()
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.model = (model or os.getenv("LLM_MODEL") or DEFAULT_MODEL).strip()
        self.timeout = timeout
        self.retries = max(0, int(retries))
        self._sleep = sleep

    @property
    def live(self) -> bool:
        return bool(self.api_key)

    @property
    def mode(self) -> str:
        return "live" if self.live else "mock"

    def describe(self) -> dict:
        """给界面展示的状态信息，不含密钥。"""
        return {"mode": self.mode, "model": self.model if self.live else "演示模式", "base_url": self.base_url}

    def _mask(self, message: str) -> str:
        return message.replace(self.api_key, "***") if self.api_key else message

    def chat(self, system: str, user: str, temperature: float = 0.75, max_tokens: int = 2600) -> str:
        """一次 Chat Completion，返回纯文本。临时性错误自动重试。"""
        if not self.live:
            raise LLMError("未配置 API Key，当前为演示模式")
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        last_error = LLMError("LLM 调用失败")
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(
                self.base_url + "/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode("utf-8"))
                content = data["choices"][0]["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise LLMError("模型返回了空内容")
                return content.strip()
            except urllib.error.HTTPError as exc:
                detail = exc.read()[:300].decode("utf-8", errors="replace")
                if exc.code in (400, 401, 403, 404):
                    # 请求本身有问题，重试没有意义
                    raise LLMError(self._mask(f"接口拒绝了请求（{exc.code}）：{detail}")) from None
                last_error = LLMError(self._mask(f"接口返回错误（{exc.code}）：{detail}"))
            except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
                last_error = LLMError(self._mask(f"连接模型接口失败：{exc}"))
            except LLMError as exc:
                last_error = exc
            except (KeyError, IndexError, TypeError, ValueError):
                last_error = LLMError("接口返回格式异常，请检查 base_url 是否为 OpenAI 兼容地址")
            if attempt < self.retries:
                self._sleep(1.5 * (attempt + 1))
        raise last_error

    def chat_json(self, system: str, user: str, temperature: float = 0.6, max_tokens: int = 2600) -> dict:
        """一次 Chat Completion，并解析为 JSON 对象。"""
        return extract_json(self.chat(system, user, temperature=temperature, max_tokens=max_tokens))
