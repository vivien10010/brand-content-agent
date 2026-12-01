"""批量模式：一条 Brief 变成接下来几天的内容日历。"""
from __future__ import annotations

from . import mock, prompts
from .knowledge import BrandKit
from .llm import LLMClient, LLMError

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def normalize_calendar(value, days: int, platforms: list[str]) -> dict:
    if not isinstance(value, dict) or not isinstance(value.get("slots"), list):
        raise LLMError("模型返回的日历缺少 slots，请重试")
    allowed = set(platforms)
    slots, seen = [], set()
    for item in value["slots"]:
        if not isinstance(item, dict):
            continue
        try:
            day = int(item.get("day", 0))
        except (TypeError, ValueError):
            continue
        platform = str(item.get("platform", "")).strip()
        if not 1 <= day <= days or (allowed and platform not in allowed):
            continue
        key = (day, platform, str(item.get("hook", "")))
        if key in seen:
            continue
        seen.add(key)
        slots.append({
            "day": day,
            "weekday": WEEKDAYS[(day - 1) % 7],
            "platform": platform,
            "angle": str(item.get("angle", "")).strip(),
            "hook": str(item.get("hook", "")).strip(),
            "goal": str(item.get("goal", "")).strip(),
            "time": str(item.get("time", "")).strip() or "20:00",
        })
    if not slots:
        raise LLMError("模型返回的日历没有可用条目，请重试")
    slots.sort(key=lambda slot: (slot["day"], slot["time"]))
    return {
        "days": days,
        "platforms": platforms,
        "theme": str(value.get("theme", "")).strip(),
        "slots": slots,
        "notes": str(value.get("notes", "")).strip(),
    }


def build_calendar(brief: str, days: int, platforms: list[str] | None = None, kit: BrandKit | None = None, llm: LLMClient | None = None) -> dict:
    from .prompts import PLATFORMS

    days = max(1, min(30, int(days)))
    platforms = [platform for platform in (platforms or PLATFORMS) if platform in PLATFORMS] or list(PLATFORMS)
    kit = kit or BrandKit.load()
    llm = llm or LLMClient()
    if not llm.live:
        return mock.mock_calendar(days, platforms)
    system, user = prompts.calendar_prompt(brief, days, platforms, kit.voice, kit.product)
    return normalize_calendar(llm.chat_json(system, user), days, platforms)


def calendar_rows(calendar: dict) -> list[list[str]]:
    header = ["天", "星期", "平台", "角度", "开头钩子", "目标", "建议时间"]
    rows = []
    for slot in calendar.get("slots", []):
        day = int(slot.get("day", 1) or 1)
        rows.append([
            str(day),
            slot.get("weekday") or WEEKDAYS[(day - 1) % 7],
            slot.get("platform", ""),
            slot.get("angle", ""),
            slot.get("hook", ""),
            slot.get("goal", ""),
            slot.get("time", ""),
        ])
    return [header] + rows
