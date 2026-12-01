"""运行历史与导出：每次生成保存为 output/runs/<id>.json 和 <id>.md，可导出 CSV。"""
from __future__ import annotations

import csv
import io
import json
import re
import secrets
from datetime import datetime
from pathlib import Path

RUNS_DIR = Path(__file__).resolve().parent.parent / "output" / "runs"
ID_PATTERN = re.compile(r"^\d{8}-\d{6}-[a-f0-9]{6}$")


def new_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"


def save_run(payload: dict, runs_dir: Path = RUNS_DIR) -> str:
    """保存一次运行，返回 run id。payload 需包含 kind（content 或 calendar）。"""
    kind = payload.get("kind")
    if kind not in ("content", "calendar"):
        raise ValueError("kind 必须是 content 或 calendar")
    runs_dir = Path(runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)
    run_id = new_id()
    record = {"id": run_id, "created": datetime.now().isoformat(timespec="seconds"), **payload}
    (runs_dir / f"{run_id}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    (runs_dir / f"{run_id}.md").write_text(record_to_markdown(record), encoding="utf-8")
    return run_id


def _summary(record: dict) -> dict:
    brief = str(record.get("brief", ""))
    platforms = []
    if record.get("kind") == "content":
        platforms = [item.get("platform", "") for item in record.get("items", [])]
    else:
        platforms = sorted({slot.get("platform", "") for slot in record.get("calendar", {}).get("slots", [])})
    return {
        "id": record.get("id"),
        "created": record.get("created"),
        "kind": record.get("kind"),
        "brief": brief[:60],
        "platforms": platforms,
        "mode": (record.get("meta") or {}).get("mode", ""),
    }


def list_runs(runs_dir: Path = RUNS_DIR) -> list[dict]:
    runs_dir = Path(runs_dir)
    if not runs_dir.exists():
        return []
    records = []
    for path in runs_dir.glob("*.json"):
        try:
            records.append(_summary(json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    return sorted(records, key=lambda item: item["created"] or "", reverse=True)


def load_run(run_id: str, runs_dir: Path = RUNS_DIR) -> dict:
    if not ID_PATTERN.match(run_id or ""):
        raise ValueError("run id 格式不正确")
    path = Path(runs_dir) / f"{run_id}.json"
    if not path.is_file():
        raise FileNotFoundError("没有找到这次运行")
    return json.loads(path.read_text(encoding="utf-8"))


def content_to_markdown(items: list[dict]) -> str:
    blocks = []
    for item in items:
        review = item.get("review") or {}
        final = review.get("final_text") or item.get("draft_text", "")
        blocks.append(
            f"## {item.get('platform', '')}\n\n"
            f"- 模式：{(item.get('meta') or {}).get('mode', '')}　耗时：{(item.get('meta') or {}).get('elapsed_ms', 0)} ms\n"
            f"- 规则得分：初稿 {(review.get('rules') or {}).get('score', '-')} → 终稿 {(review.get('final_rules') or {}).get('score', '-')}\n\n"
            f"### 内容规划\n\n{json.dumps(item.get('plan', {}), ensure_ascii=False, indent=2)}\n\n"
            f"### 初稿\n\n{item.get('draft_text', '')}\n\n"
            f"### 终稿\n\n{final}\n"
        )
    return "\n".join(blocks)


def record_to_markdown(record: dict) -> str:
    head = f"# {'内容日历' if record.get('kind') == 'calendar' else '内容生成'}　{record.get('created', '')}\n\nBrief：{record.get('brief', '')}\n\n"
    if record.get("kind") == "calendar":
        from .calendar import calendar_rows

        rows = calendar_rows(record.get("calendar", {}))
        table = "| " + " | ".join(rows[0]) + " |\n|" + "---|" * len(rows[0]) + "\n"
        table += "".join("| " + " | ".join(cell.replace("|", "／") for cell in row) + " |\n" for row in rows[1:])
        return head + table
    return head + content_to_markdown(record.get("items", []))


def calendar_csv(calendar: dict) -> str:
    """日历导出为 CSV；开头写入 BOM，Excel 打开中文不乱码。"""
    from .calendar import calendar_rows

    buffer = io.StringIO()
    buffer.write("\ufeff")  # Excel 识别 UTF-8 的标记
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(calendar_rows(calendar))
    return buffer.getvalue()
