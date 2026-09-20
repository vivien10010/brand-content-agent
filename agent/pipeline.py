"""Agent 三步工作流：内容规划 -> 初稿写作 -> 合规审核。"""
from .llm import chat, get_llm_mode
from .prompts import PLATFORM_GUIDES, PLAN_SYSTEM, WRITE_SYSTEM_TEMPLATE, REVIEW_SYSTEM_TEMPLATE


def run_pipeline(brief: str, platform: str, brand_voice: str, product_info: str) -> dict:
    """执行完整工作流，返回 plan / draft / review 三个阶段的文本。"""
    if get_llm_mode() == "openai":
        plan = chat(PLAN_SYSTEM, f"产品 Brief：{brief}\n目标平台：{platform}")
        write_sys = WRITE_SYSTEM_TEMPLATE.format(
            platform=platform,
            guide=PLATFORM_GUIDES[platform],
            brand_voice=brand_voice,
            product_info=product_info,
        )
        draft = chat(write_sys, f"产品 Brief：{brief}\n内容规划：{plan}")
        review_sys = REVIEW_SYSTEM_TEMPLATE.format(platform=platform, brand_voice=brand_voice)
        review = chat(review_sys, f"产品 Brief：{brief}\n初稿：{draft}")
        return {"plan": plan, "draft": draft, "review": review}
    return {
        "plan": _mock_plan(brief, platform),
        "draft": _mock_write(brief, platform),
        "review": _mock_review(platform),
    }


def _mock_plan(brief: str, platform: str) -> str:
    return f"""【目标人群画像】
18-30 岁一二线城市年轻用户，关注健康生活方式，愿意为品质买单。

【核心痛点】
想享受美味但担心糖分摄入，怕"放纵一次毁三天"。

【推荐的 3 个内容角度】
1. 场景代入：加班/下午茶场景，让用户立刻代入"这就是我"
2. 对比反差：同类产品横评，突出核心差异点
3. 情绪共鸣：把产品变成"对自己好一点"的小奖励

【最终选用角度与开头钩子】
角度：场景代入 + 对自己好一点的情绪价值。
开头钩子：用一个真实瞬间切入，前 3 秒让用户想到自己。

（说明：当前为演示模式，未接入真实 LLM。设置 OPENAI_API_KEY 后会基于你的 Brief 生成真实规划。）"""


def _mock_write(brief: str, platform: str) -> str:
    if platform == "小红书":
        return _mock_xhs(brief)
    if platform == "抖音":
        return _mock_dy(brief)
    if platform == "公众号":
        return _mock_gzh(brief)
    return _mock_wb(brief)


def _mock_xhs(brief: str) -> str:
    return f"""标题：谁懂啊！0 糖也能好喝到跺脚

正文：
姐妹们，我真的找到本命了！

{brief}——本来没抱期待，结果一口下去直接封神。

口感是那种清爽不齁的甜，喝完完全没有负罪感。
下午茶来一杯，加班的快乐直接拉满。

已经回购第 3 箱了，真心建议蹲一个！

#低糖生活 #下午茶推荐 #办公室零食 #好物分享"""

def _mock_dy(brief: str) -> str:
    return f"""【画面：手拿产品怼镜头】
【口播】还在喝全是糖的奶茶？停一下！

【画面：产品特写】
【口播】{brief}，0 糖也好喝到离谱。

【画面：办公室场景】
【口播】下午犯困来一杯，快乐又不胖，谁懂这个含金量！

【画面：举起产品】
【口播】评论区告诉我，你能忍住不回购吗？"""

def _mock_gzh(brief: str) -> str:
    return f"""标题：0 糖时代，好喝和健康终于不冲突了

副标题：{brief}

每到下午三四点，总想喝点什么犒劳自己。
但一想到糖分，快乐瞬间打了折。

这一次，我们决定把选择权还给你。
{brief}，用清爽的甜感替代负担，让每一口都心安理得。

好喝，不该以健康为代价。
点击文末链接，把这份安心带回家。"""

def _mock_wb(brief: str) -> str:
    return f"""下午茶自由有了！{brief}，0 糖也好喝到跺脚，快乐不打折。转发抽 3 位送同款！#0糖也好喝 #下午茶自由"""

def _mock_review(platform: str) -> str:
    return """【品牌语气检查】
整体符合"真诚、轻快、不说教"的语气要求，未发现绝对化用词。

【事实检查】
卖点均来自产品资料，未发现编造功效的问题。

【平台合规】
未发现医疗功效宣称或广告法禁用词，通过。

【爆款潜力评分】
- 标题：4/5（有情绪词，可再加强数字对比）
- 开头：4/5（前 3 秒钩子清晰）
- 结构：4/5（节奏紧凑，分段合理）
- 互动引导：3/5（可增加具体提问式引导）
- 总分：15/20

【修改后终稿】
终稿已在初稿基础上微调：强化了标题数字对比，结尾增加了提问式互动引导。
接入真实 LLM 后，此步骤会逐条对照品牌语气手册输出完整审核报告和改写终稿。"""
