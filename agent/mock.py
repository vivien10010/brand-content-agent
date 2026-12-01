"""演示模式的示例输出：没有配置 API Key 时也能完整体验工作流。

输出是确定性的（同一条 Brief 得到同一份结果），也用于离线测试。
小红书示例初稿里故意保留了一个绝对化用语，用来看审校是怎么标红并改掉的。
"""
from __future__ import annotations

import re

_SUBJECT = re.compile(r"([\u4e00-\u9fffA-Za-z0-9 ]{2,12}?)(新品|上市|全新|新配方)")
_VARIANTS = [
    ("场景代入", "加班到下午三点，最想来一口甜的", "让用户第一时间想到自己"),
    ("对比反差", "同样的快乐，热量只有一半", "用可感知的数字突出差异"),
    ("情绪共鸣", "对自己好一点，可以从一杯开始", "把产品变成一种小奖励"),
]


def _subject(brief: str) -> str:
    match = _SUBJECT.search(brief)
    if match:
        return "前段时间试了" + match.group(1).strip()
    return "前段时间试了一款新产品"


def mock_plan(brief: str, platform: str, variant: int = 1) -> dict:
    first = _VARIANTS[(variant - 1) % len(_VARIANTS)]
    angles = [
        {"name": name, "hook": hook, "why": why}
        for name, hook, why in [_VARIANTS[(variant - 1 + shift) % len(_VARIANTS)] for shift in range(3)]
    ]
    return {
        "audience": "18–30 岁、生活在城市的年轻人，关注健康也舍不得口感，习惯在下午茶或加班时刷社媒找推荐。",
        "insight": "他们不是不想喝，而是不想为一杯快乐付出负罪感。",
        "angles": angles,
        "recommended": first[0],
        "reason": f"{platform} 上，真实体验感强的内容完读和互动更好，先让用户代入再讲产品。",
        "avoid": ["功效承诺", "绝对化用语", "编造用户评价和销量"],
        "publish_tip": "工作日下午 2–4 点发布，结尾用提问引导评论；用收藏率检验“值不值得回购”这个假设。",
    }


def mock_draft(brief: str, platform: str, variant: int = 1) -> dict:
    subject = _subject(brief)
    if platform == "小红书":
        return {
            "title": "谁懂啊，0 糖也能好喝到跺脚",
            "body": (
                "姐妹们，我真的挖到宝了！\n\n"
                f"{subject}，本来没抱期待，结果一口下去直接封神，绝对是本命。\n\n"
                "口感是那种清爽不齁的甜，喝完完全没有负罪感。下午茶来一杯，加班的快乐直接拉满。\n\n"
                "已经回购第 3 次了。你们想不想蹲一个？评论区告诉我。"
            ),
            "hashtags": ["低糖生活", "下午茶推荐", "办公室好物"],
        }
    if platform == "抖音":
        return {
            "title": "还在喝全是糖的奶茶？",
            "body": (
                "【画面：手拿产品怼镜头】\n【口播】还在喝全是糖的奶茶？停一下！\n\n"
                "【画面：产品特写】\n"
                f"【口播】{subject}，0 糖也好喝到离谱。\n\n"
                "【画面：办公室场景】\n【口播】下午犯困来一杯，快乐又没有负担。\n\n"
                "【画面：举起产品】\n【口播】把“想喝”打在评论区，我抽 3 位送同款！"
            ),
            "hashtags": ["0糖奶茶", "下午茶", "办公室零食"],
        }
    if platform == "微博":
        return {
            "title": "",
            "body": f"下午茶自由有了！{subject}，0 糖也好喝到跺脚，快乐不打折。转发抽 3 位送同款！",
            "hashtags": ["0糖也好喝", "下午茶自由"],
        }
    return {
        "title": "0 糖时代，好喝和健康终于不冲突了",
        "body": (
            "## 每到下午，总想喝点什么\n\n"
            "每到下午三四点，总想喝点什么犒劳自己。但一想到糖分，快乐瞬间打了折。\n\n"
            "## 这一次，把选择权还给你\n\n"
            f"{subject}。它用清爽的甜感替代负担，让每一口都心安理得。\n\n"
            "## 好喝，不该以健康为代价\n\n"
            "如果你也怕胖又爱喝，点击文末链接，把这份安心带回家。"
        ),
        "hashtags": [],
    }


_FIXES = {"绝对是": "真的是", "绝对": "真的", "最好喝": "很好喝", "最好": "不错"}


def _clean(text: str) -> str:
    for old, new in _FIXES.items():
        text = text.replace(old, new)
    return text


def mock_review(draft: dict, rules: dict) -> dict:
    """把规则结果包装成模型审核的结构；终稿只修掉规则命中的词。"""
    issues = [
        {
            "dimension": "事实边界" if item["severity"] == "high" else "平台适配",
            "severity": item["severity"],
            "problem": f"{item['type']}：{item['term']}",
            "fix": item["fix"],
        }
        for item in rules["issues"]
    ]
    final = {"title": _clean(draft.get("title", "")), "body": _clean(draft.get("body", "")), "hashtags": list(draft.get("hashtags", []))}
    return {
        "verdict": "revise" if issues else "pass",
        "issues": issues,
        "scores": {"brand_voice": 4, "facts": 5, "platform": 4, "cta": 4, "quality": 4},
        "final": final,
        "notes": "演示模式的示例审校。接入模型后，这一步会由模型给出逐条问题和改写后的终稿。",
    }


_WEEK = [
    (1, "小红书", "场景种草", "加班到下午三点，最想来一口甜的", "让目标用户代入并收藏", "14:00"),
    (1, "抖音", "痛点解决", "还在喝全是糖的奶茶？", "用前 3 秒钩子拉新", "19:30"),
    (2, "微博", "互动福利", "转发抽 3 位送同款", "带动转发和话题", "12:00"),
    (3, "公众号", "知识科普", "0 蔗糖和 0 糖有什么区别", "建立专业信任", "08:30"),
    (4, "小红书", "证据测评", "连喝一周，身体最诚实", "用真实体验说服比价用户", "14:00"),
    (5, "抖音", "场景种草", "办公室下午茶可以这样喝", "展示使用场景", "19:30"),
    (6, "小红书", "互动提问", "你们最想蹲什么口味？", "收集评论关键词", "15:00"),
    (7, "微博", "热点跟进", "周末下午茶自由指南", "借周末流量收尾", "18:00"),
]


def mock_calendar(days: int, platforms: list[str]) -> dict:
    from .calendar import WEEKDAYS

    allowed = set(platforms)
    slots = []
    for day, platform, angle, hook, goal, time in _WEEK:
        if day <= days and (not allowed or platform in allowed):
            slots.append({
                "day": day,
                "weekday": WEEKDAYS[(day - 1) % 7],
                "platform": platform,
                "angle": angle,
                "hook": hook,
                "goal": goal,
                "time": time,
            })
    return {
        "theme": "下午茶场景 + 0 糖快乐，先让人代入，再给证据，最后用福利收口",
        "slots": slots,
        "notes": "演示模式的示例排期。工作日下午发种草，晚间发短视频，周末用互动收尾。",
    }
