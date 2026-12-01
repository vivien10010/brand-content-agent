"""本地规则审校：不依赖模型，也能给出可解释、可定位的合规与质量体检。

在初稿和终稿上各跑一遍。模型负责语言质量，这里负责守住下限：
广告法极限词、功效宣称、品牌禁用词、必含信息、平台长度与格式、数据是否有依据。
每个问题都带原文位置，界面可以像红笔批注一样精确标出来。
"""
from __future__ import annotations

import re
from typing import Iterable

ABSOLUTE_TERMS = [
    "最好", "最佳", "最强", "最低价", "第一名", "第一品牌", "绝对", "100%有效", "顶级", "国家级",
    "全网第一", "业界第一", "行业第一", "销量第一", "永久有效", "史上最", "全网最", "唯一", "首个",
    "首选", "顶尖", "极品", "王牌", "100%", "百分百", "万能", "驰名商标", "特供", "专供", "独家",
]
HEALTH_CLAIMS = [
    "减肥", "瘦身", "燃脂", "美白", "抗衰", "治愈", "治疗", "疗效",
    "降血糖", "降血压", "降血脂", "消炎", "药用", "无副作用", "抗癌", "增强免疫", "改善睡眠",
]
# 说明文腔 / 营销腔：不扣很多分，但提示作者读一遍是否像人话
AI_FLAVOR = ["值得一提的是", "众所周知", "综上所述", "总而言之", "在当今", "极大地", "赋能", "助力", "打造"]
# 带这些单位的数字会被当作“产品声明”，必须有产品资料或 Brief 作为依据
NUMBER_CLAIM = re.compile(
    r"(\d+(?:\.\d+)?)\s*(%|％|元|克|g|G|ml|mL|毫升|升|大卡|kcal|千卡|倍|万|毫克|mg|厘米|cm|毫米|mm|小时)"
)
PLATFORM_RULES = {
    "小红书": {"title_range": (8, 20), "min_chars": 120, "max_chars": 1000, "hash_range": (3, 6), "requires": ["#"]},
    "公众号": {"title_range": (8, 30), "min_chars": 260, "max_chars": 2000, "hash_range": None, "requires": []},
    "抖音": {"title_range": (6, 30), "min_chars": 100, "max_chars": 600, "hash_range": (2, 5), "requires": ["【画面】", "【口播】"]},
    "微博": {"title_range": None, "min_chars": 40, "max_chars": 140, "hash_range": (1, 3), "requires": ["#"]},
}
SEVERITY_PENALTY = {"high": 18, "medium": 8, "low": 3}
PASS_SCORE = 85
CTA_PATTERN = re.compile(r"(评论|留言|转发|点击|关注|私信|蹲|领取|链接|告诉我|打在评论区|主页)")


def _number_has_basis(number: str, facts: str) -> bool:
    return bool(re.search(r"(?<![\d.])" + re.escape(number) + r"(?![\d.])", facts))


def review_compliance(
    text: str,
    platform: str,
    must_include: Iterable[str] = (),
    avoid_terms: Iterable[str] = (),
    facts: str = "",
    title: str | None = None,
    extra_banned: Iterable[str] = (),
) -> dict:
    """对一篇稿件做规则审核，返回分数、风险、问题、建议和可用于高亮的批注位置。"""
    text = text or ""
    issues: list[dict] = []
    annotations: list[dict] = []
    suggestions: list[str] = []

    def flag_term(term: str, severity: str, kind: str, fix: str) -> int:
        count = 0
        for match in re.finditer(re.escape(term), text, flags=re.IGNORECASE):
            count += 1
            issues.append({"type": kind, "severity": severity, "term": term, "position": match.start(), "fix": fix})
            annotations.append({"start": match.start(), "end": match.end(), "label": term, "severity": severity, "type": kind})
        return count

    counts = {"absolute": 0, "claims": 0, "brand": 0, "numbers": 0, "must_include": 0}
    for term in ABSOLUTE_TERMS:
        counts["absolute"] += flag_term(term, "high", "绝对化用语", f"删除或改写“{term}”，改为可验证的具体描述")
    for term in HEALTH_CLAIMS:
        counts["claims"] += flag_term(term, "high", "功效宣称", f"删除“{term}”，除非产品资料提供了合规证据")
    for term in list(extra_banned) + [t for t in avoid_terms if t and t not in ABSOLUTE_TERMS and t not in HEALTH_CLAIMS]:
        if term:
            counts["brand"] += flag_term(term, "medium", "品牌禁用表达", f"按品牌要求移除“{term}”")
    for term in must_include:
        if term and term not in text:
            counts["must_include"] += 1
            issues.append({"type": "必含信息缺失", "severity": "medium", "term": term, "position": -1, "fix": f"自然补入“{term}”"})
    for match in NUMBER_CLAIM.finditer(text):
        if not _number_has_basis(match.group(1), facts):
            counts["numbers"] += 1
            issues.append({
                "type": "数据待核对", "severity": "medium", "term": match.group(0),
                "position": match.start(), "fix": f"“{match.group(0)}”在产品资料和 Brief 里没有依据，发布前请核对或删除",
            })
            annotations.append({"start": match.start(), "end": match.end(), "label": match.group(0), "severity": "medium", "type": "数据待核对"})

    rule = PLATFORM_RULES.get(platform, {})
    length = len(re.sub(r"\s", "", text))
    if rule.get("min_chars") and length < int(rule["min_chars"]):
        issues.append({"type": "平台适配", "severity": "low", "term": "内容偏短", "position": -1,
                       "fix": f"{platform}建议至少 {rule['min_chars']} 字（不含空白）"})
    if rule.get("max_chars") and length > int(rule["max_chars"]):
        issues.append({"type": "平台适配", "severity": "medium", "term": "超出长度", "position": -1,
                       "fix": f"压缩到 {rule['max_chars']} 字以内（当前 {length} 字）"})
    title = (title or "").strip()
    title_range = rule.get("title_range")
    if title and title_range:
        title_length = len(re.sub(r"\s", "", title))
        if not (title_range[0] <= title_length <= title_range[1]):
            issues.append({"type": "平台适配", "severity": "low", "term": f"标题 {title_length} 字", "position": -1,
                           "fix": f"{platform}标题建议 {title_range[0]}–{title_range[1]} 字"})
    hash_count = len(re.findall(r"#[^\s#]+", text))
    hash_range = rule.get("hash_range")
    if hash_range and not (hash_range[0] <= hash_count <= hash_range[1]):
        issues.append({"type": "平台适配", "severity": "low", "term": f"话题标签 {hash_count} 个", "position": -1,
                       "fix": f"调整为 {hash_range[0]}–{hash_range[1]} 个相关标签"})
    for required in rule.get("requires", []):
        if required not in text:
            issues.append({"type": "平台格式", "severity": "medium", "term": required, "position": -1,
                           "fix": f"补充 {platform} 必要格式：{required}"})

    if not CTA_PATTERN.search(text):
        issues.append({"type": "转化路径", "severity": "medium", "term": "缺少行动号召", "position": -1,
                       "fix": "结尾增加具体、低门槛的下一步动作"})
    for term in AI_FLAVOR:
        if term in text:
            issues.append({"type": "表达腔调", "severity": "low", "term": term, "position": text.find(term),
                           "fix": f"“{term}”像说明文或新闻稿，换成口语"})
            annotations.append({"start": text.find(term), "end": text.find(term) + len(term), "label": term, "severity": "low", "type": "表达腔调"})
    if not re.search(r"[！!?？]", text):
        suggestions.append("可增加少量情绪标点，但避免连续感叹号")
    if len(re.findall(r"[！!]{2,}", text)) > 1:
        issues.append({"type": "表达节奏", "severity": "low", "term": "感叹号过密", "position": -1,
                       "fix": "保留 1–2 个重点位置即可"})

    score = 100
    for item in issues:
        score -= SEVERITY_PENALTY[item["severity"]]
    score = max(35, min(100, score))
    high_count = sum(item["severity"] == "high" for item in issues)
    medium_count = sum(item["severity"] == "medium" for item in issues)
    risk = "high" if high_count else ("medium" if medium_count >= 2 else "low")
    if not issues:
        suggestions.append("规则全部通过。发布前请人工读一遍事实和语气")
    annotations.sort(key=lambda item: item["start"])
    return {
        "score": score,
        "risk": risk,
        "passed": score >= PASS_SCORE and high_count == 0,
        "platform": platform,
        "character_count": length,
        "hash_count": hash_count,
        "issues": issues,
        "annotations": annotations,
        "counts": counts,
        "suggestions": suggestions,
    }


def summarize(result: dict, limit: int = 12) -> str:
    """把规则结果压成几行文字，供模型审核时参考。"""
    if result["passed"] and not result["issues"]:
        return "规则检查全部通过。"
    lines = [f"{item['type']}：{item['term']} → {item['fix']}" for item in result["issues"][:limit]]
    if len(result["issues"]) > limit:
        lines.append(f"……另有 {len(result['issues']) - limit} 条")
    return "\n".join(lines) if lines else "规则检查全部通过。"
