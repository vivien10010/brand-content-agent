"""命令行入口：不打开浏览器也能跑完整工作流。

    python -m agent.cli --brief "新品奶茶上市，主打 0 糖" --all
    python -m agent.cli --brief "..." --platform 小红书 抖音 --goal 种草 --out run.md
    python -m agent.cli --brief "..." --calendar 7 --out week.csv
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from . import __version__, storage
from .calendar import build_calendar, calendar_rows
from .knowledge import BrandKit
from .llm import LLMClient, LLMError
from .pipeline import generate_many, normalize_options
from .prompts import PLATFORMS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m agent.cli", description="品牌内容创作 Agent：内容规划 -> 初稿写作 -> 合规审校")
    parser.add_argument("--brief", help="产品 Brief，例如“轻甜 0 糖奶茶新品上市，主打 0 蔗糖、冷萃茶底”")
    parser.add_argument("--platform", nargs="*", default=[], choices=PLATFORMS, help="目标平台，可多选")
    parser.add_argument("--all", action="store_true", help="四个平台全部生成")
    parser.add_argument("--calendar", type=int, metavar="N", help="改为生成接下来 N 天的内容日历")
    parser.add_argument("--goal", default="", help="内容目标，如“种草”“新品上市”")
    parser.add_argument("--audience", default="", help="受众补充")
    parser.add_argument("--offer", default="", help="促销信息或行动号召")
    parser.add_argument("--must-include", default="", help="必须覆盖的信息，逗号分隔")
    parser.add_argument("--avoid", default="", help="禁止出现的表达，逗号分隔")
    parser.add_argument("--creativity", type=int, default=6, help="创意强度 1–10，默认 6")
    parser.add_argument("--variant", type=int, default=1, help="变体编号，换一个开头钩子")
    parser.add_argument("--no-llm-review", action="store_true", help="只跑规则审校，不让模型改写")
    parser.add_argument("--mock", action="store_true", help="强制演示模式，不调用模型")
    parser.add_argument("--kit", help="品牌资料目录，默认 data/brand_kit")
    parser.add_argument("--out", help="把结果写到文件（.md / .json / .csv）")
    parser.add_argument("--json", action="store_true", help="结果以 JSON 打印")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _calendar_table(calendar: dict) -> str:
    rows = calendar_rows(calendar)
    lines = [f"本周主线：{calendar.get('theme', '')}", ""]
    widths = [max(len(row[index]) for row in rows) for index in range(len(rows[0]))]
    for number, row in enumerate(rows):
        lines.append("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))
        if number == 0:
            lines.append("  ".join("-" * width for width in widths))
    if calendar.get("notes"):
        lines += ["", f"排期说明：{calendar['notes']}"]
    return "\n".join(lines)


def _calendar_csv(calendar: dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(calendar_rows(calendar))
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.brief:
        parser.error("请用 --brief 提供产品 Brief")
    platforms = list(PLATFORMS) if args.all else (args.platform or list(PLATFORMS))
    kit = BrandKit.load(Path(args.kit)) if args.kit else BrandKit.load()
    llm = LLMClient(api_key="" if args.mock else None, allow_env_fallback=not args.mock)
    options = normalize_options({
        "goal": args.goal,
        "audience": args.audience,
        "offer": args.offer,
        "must_include": args.must_include,
        "avoid_terms": args.avoid,
        "creativity": args.creativity,
        "variant": args.variant,
        "llm_review": not args.no_llm_review,
    })
    try:
        if args.calendar:
            calendar = build_calendar(args.brief, args.calendar, platforms, kit, llm)
            text = _calendar_csv(calendar) if (args.out or "").lower().endswith(".csv") else _calendar_table(calendar)
            payload = calendar
        else:
            items = generate_many(args.brief, platforms, kit, llm, options)
            text = storage.content_to_markdown(items)
            payload = items
    except LLMError as exc:
        print(f"模型调用失败：{exc}", file=sys.stderr)
        return 2

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() == ".json":
            out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            out.write_text(text, encoding="utf-8")
        print(f"已写入 {out}", file=sys.stderr)
    else:
        if args.json:
            text = json.dumps(payload, ensure_ascii=False, indent=2)
        sys.stdout.write(text + "\n")
    status = llm.describe()
    print(f"模式：{'演示模式（未配置 API Key）' if status['mode'] == 'mock' else '已接入 ' + status['model']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
