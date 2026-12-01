"""三步工作流：内容规划 -> 初稿写作 -> 合规审校（规则 + 模型）。

每一步的输入输出都是结构化数据，界面可以逐字段展示，规则引擎可以精确定位问题。
人在环里：初稿可以直接改，改完调用 review_text 重新审校。
"""
from __future__ import annotations

import re
import time

from . import compliance, mock, prompts
from .knowledge import BrandKit
from .llm import LLMClient, LLMError

_HASHTAG = re.compile(r"#[^\s#]+")
_SPACES = re.compile(r"[ \t]{2,}")

DEFAULT_OPTIONS = {
    "goal": "",
    "audience": "",
    "must_include": [],
    "avoid_terms": [],
    "offer": "",
    "creativity": 6,
    "variant": 1,
    "llm_review": True,
}
DIMENSIONS = ("品牌语气", "事实边界", "平台适配", "转化路径", "内容质量")
SCORE_KEYS = ("brand_voice", "facts", "platform", "cta", "quality")


def normalize_options(options: dict | None) -> dict:
    merged = dict(DEFAULT_OPTIONS)
    for key, value in (options or {}).items():
        if key in merged and value is not None:
            merged[key] = value
    for key in ("must_include", "avoid_terms"):
        value = merged[key]
        if isinstance(value, str):
            merged[key] = [part.strip() for part in value.replace("，", ",").replace("、", ",").split(",") if part.strip()]
        else:
            merged[key] = [str(item).strip() for item in value if str(item).strip()]
    for key in ("goal", "audience", "offer"):
        merged[key] = str(merged[key]).strip()
    try:
        merged["creativity"] = max(1, min(10, int(merged["creativity"])))
    except (TypeError, ValueError):
        merged["creativity"] = 6
    try:
        merged["variant"] = max(1, int(merged["variant"]))
    except (TypeError, ValueError):
        merged["variant"] = 1
    merged["llm_review"] = bool(merged["llm_review"])
    return merged


def normalize_draft(value, platform: str) -> dict:
    """把模型返回的内容整理成 {title, body, hashtags}，容忍字段缺失和双重转义的换行。"""
    if not isinstance(value, dict):
        value = {"body": str(value or "")}
    title = str(value.get("title") or "").strip()
    body = str(value.get("body") or "").strip().replace("\\n", "\n")
    raw_tags = value.get("hashtags") or []
    if isinstance(raw_tags, str):
        raw_tags = [part for part in raw_tags.replace("，", " ").replace(",", " ").split() if part]
    hashtags = [str(tag).strip().lstrip("#") for tag in raw_tags if str(tag).strip().lstrip("#")]
    if platform == "微博":
        title = ""
    return {"title": title, "body": body, "hashtags": hashtags}


def render_draft(draft: dict, platform: str) -> str:
    """把结构化稿件排成可直接复制发布的文本。"""
    parts = []
    if draft.get("title"):
        parts.append(draft["title"].strip())
    if draft.get("body"):
        parts.append(draft["body"].strip())
    tags = ["#" + tag for tag in draft.get("hashtags", [])]
    if tags:
        parts.append(" ".join(tags))
    return " ".join(parts) if platform == "微博" else "\n\n".join(parts)


def parse_text(text: str, platform: str) -> dict:
    """把人改过的纯文本还原成结构化稿件：第一行是标题，# 开头的词是话题标签。"""
    text = (text or "").strip()
    hashtags = [tag.lstrip("#") for tag in _HASHTAG.findall(text)]
    body_text = _HASHTAG.sub("", text)
    body_text = _SPACES.sub(" ", body_text).strip()
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    title = ""
    if platform != "微博" and len(lines) >= 2:
        title, body = lines[0], "\n".join(lines[1:])
    else:
        body = "\n".join(lines)
    return {"title": title, "body": body, "hashtags": hashtags}


def plan(brief: str, platform: str, kit: BrandKit, llm: LLMClient, options: dict) -> dict:
    if not llm.live:
        return mock.mock_plan(brief, platform, options.get("variant", 1))
    system, user = prompts.plan_prompt(brief, platform, kit.voice, kit.product, options)
    value = llm.chat_json(system, user)
    angles = value.get("angles") if isinstance(value, dict) else None
    if not isinstance(angles, list) or not angles:
        raise LLMError("模型返回的规划缺少 angles，请重试")
    value["angles"] = [
        {"name": str(a.get("name", "")).strip(), "hook": str(a.get("hook", "")).strip(), "why": str(a.get("why", "")).strip()}
        for a in angles if isinstance(a, dict)
    ]
    value.setdefault("audience", "")
    value.setdefault("insight", "")
    value.setdefault("recommended", "")
    value.setdefault("reason", "")
    value.setdefault("avoid", [])
    value.setdefault("publish_tip", "")
    return value


def write(brief: str, platform: str, plan_data: dict, kit: BrandKit, llm: LLMClient, options: dict) -> dict:
    if not llm.live:
        return mock.mock_draft(brief, platform, options.get("variant", 1))
    system, user = prompts.write_prompt(brief, platform, plan_data, kit.voice, kit.product, options)
    return normalize_draft(llm.chat_json(system, user), platform)


def review(draft: dict, platform: str, kit: BrandKit, llm: LLMClient, options: dict, facts: str) -> dict:
    """规则检查 -> 模型审核 -> 终稿再过一遍规则。模型审核失败时保留初稿并记录原因。"""
    banned_extra = kit.banned_terms()
    common = dict(
        must_include=options.get("must_include", []),
        avoid_terms=options.get("avoid_terms", []),
        facts=facts,
        title=draft.get("title", ""),
    )
    draft_text = render_draft(draft, platform)
    rules = compliance.review_compliance(draft_text, platform, extra_banned=banned_extra, **common)
    llm_review, error = None, None
    final = dict(draft)
    if not llm.live:
        # 演示模式：用固定示例审校完整演示“标红 → 改写终稿”的流程
        llm_review = mock.mock_review(draft, rules)
        final = normalize_draft(llm_review.get("final") or draft, platform)
    elif options.get("llm_review", True):
        try:
            system, user = prompts.review_prompt(platform, draft_text, compliance.summarize(rules), kit.voice, kit.product, options)
            llm_review = _normalize_review(llm.chat_json(system, user))
            final = normalize_draft(llm_review["final"], platform) if llm_review.get("final") else dict(draft)
        except LLMError as exc:
            error = str(exc)
    final_text = render_draft(final, platform)
    final_rules = compliance.review_compliance(final_text, platform, extra_banned=banned_extra, **common)
    return {
        "rules": rules,
        "llm": llm_review,
        "error": error,
        "final": final,
        "final_text": final_text,
        "final_rules": final_rules,
        "passed": bool(final_rules["passed"]),
    }


def _normalize_review(value) -> dict:
    if not isinstance(value, dict):
        raise LLMError("模型返回的审核结果不是 JSON 对象")
    issues = []
    for item in value.get("issues") or []:
        if isinstance(item, dict) and item.get("problem"):
            issues.append({
                "dimension": str(item.get("dimension") or "内容质量").strip(),
                "severity": str(item.get("severity") or "medium").lower(),
                "problem": str(item.get("problem")).strip(),
                "fix": str(item.get("fix") or "").strip(),
            })
    raw_scores = value.get("scores") if isinstance(value.get("scores"), dict) else {}
    scores = {}
    for key in SCORE_KEYS:
        try:
            scores[key] = max(1, min(5, int(raw_scores.get(key, 0))))
        except (TypeError, ValueError):
            scores[key] = 0
    final = value.get("final") if isinstance(value.get("final"), dict) else None
    return {
        "verdict": "pass" if str(value.get("verdict", "")).lower().startswith("pass") and not issues else "revise",
        "issues": issues,
        "scores": scores,
        "final": final,
        "notes": str(value.get("notes") or "").strip(),
    }


def review_text(text: str, platform: str, kit: BrandKit, llm: LLMClient, options: dict, brief: str) -> dict:
    """人改完稿子后重新审校：把纯文本还原成结构化稿件，再走一遍 review。"""
    draft = parse_text(text, platform)
    facts = f"{kit.product}\n{brief}"
    result = review(draft, platform, kit, llm, options, facts)
    result["draft"] = draft
    result["draft_text"] = render_draft(draft, platform)
    return result


def generate(brief: str, platform: str, kit: BrandKit | None = None, llm: LLMClient | None = None, options: dict | None = None) -> dict:
    """为单个平台跑完整三步，返回可直接保存 / 展示的结果。"""
    from .prompts import PLATFORMS

    if platform not in PLATFORMS:
        raise ValueError(f"不支持的平台：{platform}")
    kit = kit or BrandKit.load()
    llm = llm or LLMClient()
    options = normalize_options(options)
    started = time.perf_counter()
    plan_data = plan(brief, platform, kit, llm, options)
    draft = write(brief, platform, plan_data, kit, llm, options)
    review_result = review(draft, platform, kit, llm, options, facts=f"{kit.product}\n{brief}")
    elapsed = int((time.perf_counter() - started) * 1000)
    calls = (3 if options.get("llm_review", True) else 2) if llm.live else 0
    return {
        "platform": platform,
        "brief": brief,
        "options": options,
        "plan": plan_data,
        "draft": draft,
        "draft_text": render_draft(draft, platform),
        "review": review_result,
        "meta": {"mode": llm.mode, "model": llm.model if llm.live else "演示模式", "elapsed_ms": elapsed, "calls": calls},
    }


def generate_many(brief: str, platforms: list[str], kit: BrandKit | None = None, llm: LLMClient | None = None, options: dict | None = None) -> list[dict]:
    return [generate(brief, platform, kit, llm, options) for platform in platforms]
