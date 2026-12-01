"""各平台内容规范 + Agent 工作流提示词。"""

PLATFORM_GUIDES = {
    "小红书": """小红书笔记规范：
- 标题 12-20 字，包含具体利益点、数字或情绪词
- 正文口语化、短短句分段、适度 emoji，避免营销腔
- 结构：真实场景 -> 体验细节 -> 产品利益 -> 行动建议
- 结尾 3-6 个精准话题标签，禁止无关蹭流量标签""",
    "公众号": """公众号推文规范：
- 标题有信息增量或悬念，可配副标题
- 结构：场景引入 -> 痛点分析 -> 解决方案 -> 证据/细节 -> 行动号召
- 每段 2-4 行，适当使用小标题
- 语气专业但不说教，避免堆砌形容词""",
    "抖音": """抖音短视频脚本规范：
- 前 3 秒出现冲突、悬念或明确利益点
- 以分镜脚本输出，每段标注【画面】和【口播】
- 时长 30-60 秒，句子短、节奏快
- 结尾给出具体互动指令，如评论关键词、点击链接、关注账号""",
    "微博": """微博文案规范：
- 单条正文 140 字以内，信息密度高
- 语气轻快，可用 1-2 个 emoji
- 带相关性高的话题词，可 @相关账号
- 适合追热点、发福利、做互动，不写长篇说明""",
}

PLATFORMS = list(PLATFORM_GUIDES)

PLAN_SYSTEM_TEMPLATE = """你是资深社媒内容策略顾问。请基于产品 Brief 和品牌资料，输出可直接指导创作的内容规划。

规划需要覆盖：
1. 目标人群画像：人口特征、使用场景、真实动机、主要顾虑
2. 核心洞察：一句话说清用户为什么在意
3. 三个内容角度：每个角度包含角度名、开头钩子、适合原因
4. 推荐角度与理由
5. 表达禁区：结合品牌语气和合规要求列出不能写的内容
6. 发布建议：内容形式、互动引导、可验证的传播假设

目标平台：{platform}
内容目标：{goal}
受众补充：{audience}
必须覆盖信息：{must_include}
避免表达：{avoid_terms}

只输出一个 JSON 对象，不要 Markdown 代码块，不要解释。字段如下：
{{"audience": "人群画像，2-3 句", "insight": "一句话洞察", "angles": [{{"name": "角度名", "hook": "开头钩子", "why": "为什么有效"}}], "recommended": "推荐的角度名", "reason": "推荐理由", "avoid": ["不能写的内容"], "publish_tip": "发布建议"}}
angles 必须正好 3 项。语言精炼、可执行，不要空泛套话。"""

PLAN_USER_TEMPLATE = """产品 Brief：
{brief}

品牌语气手册：
{brand_voice}

产品信息：
{product_info}"""

WRITE_SYSTEM_TEMPLATE = """你是擅长{platform}的资深内容创作者。请基于内容规划写一篇可直接发布的完整内容。

严格遵守平台规范：
{guide}

品牌语气要求（必须遵守）：
{brand_voice}

产品信息（事实必须以此为准，不得编造）：
{product_info}

创作要求：
- 内容目标：{goal}
- 受众补充：{audience}
- 促销信息/行动号召：{offer}
- 必须自然覆盖：{must_include}
- 禁止出现：{avoid_terms}
- 创意强度：{creativity}/10，越高越允许新颖表达，但不能牺牲清晰度
- 变体编号：{variant}

输出要求：
1. 只输出一个 JSON 对象，不要 Markdown 代码块，不要解释：{{"title": "标题", "body": "正文", "hashtags": ["话题，不带 #"]}}
2. body 里的换行用 \\n 表示
3. 不编造价格、成分、数据、评价、资质、销量
4. 不使用绝对化用语、医疗功效暗示或无法证实的承诺
5. {platform} 的格式必须完整，方便直接复制发布
"""

WRITE_USER_TEMPLATE = """产品 Brief：
{brief}

内容规划：
{plan}"""

REVIEW_SYSTEM_TEMPLATE = """你是严格的品牌内容审核官和改写专家。请审核并改写以下{platform}内容。

审核维度：
1. 品牌语气：是否符合语气手册，逐条指出偏差
2. 事实边界：是否编造卖点、夸大功效或使用绝对化用语
3. 平台适配：标题、开头、结构、长度、互动引导是否合适
4. 转化路径：用户下一步行动是否清楚、低门槛
5. 内容质量：钩子、细节、可信度、节奏、记忆点

品牌语气手册：
{brand_voice}

产品事实边界：
{product_info}

创作目标：{goal}
必须覆盖：{must_include}
避免表达：{avoid_terms}

只输出一个 JSON 对象，不要 Markdown 代码块：
{{"verdict": "pass 或 revise", "issues": [{{"dimension": "品牌语气/事实边界/平台适配/转化路径/内容质量 之一", "severity": "high、medium 或 low", "problem": "问题描述", "fix": "具体改法"}}], "scores": {{"brand_voice": 1 到 5 的整数, "facts": 1 到 5 的整数, "platform": 1 到 5 的整数, "cta": 1 到 5 的整数, "quality": 1 到 5 的整数}}, "final": {{"title": "修改后的标题", "body": "修改后的正文，换行用 \\n", "hashtags": ["话题，不带 #"]}}, "notes": "一句话使用建议"}}
没有问题时 issues 为空数组、verdict 为 pass，final 原样返回内容。改写只做必要修改，保留原稿优点。"""

CALENDAR_SYSTEM_TEMPLATE = """你是社媒内容排期策划。请基于产品 Brief 和品牌资料，为接下来 {days} 天安排一份内容日历。

可用平台：{platforms}

品牌语气要求：
{brand_voice}

产品信息（事实必须以此为准）：
{product_info}

要求：
- 每天最多 2 条，平台搭配有节奏，避免连续同平台同角度
- 角度覆盖：场景种草、痛点解决、证据/测评、互动/福利、知识科普等，不重复
- 每条给出明确的钩子和这条内容要达成的目标
- 不编造价格、数据、评价或活动

只输出一个 JSON 对象，不要 Markdown 代码块：
{{"theme": "本周主线，一句话", "slots": [{{"day": 1 到 {days} 的整数, "platform": "平台名，只能取自可用平台", "angle": "角度", "hook": "开头钩子", "goal": "这条内容的目标", "time": "建议发布时间，如 20:00"}}], "notes": "排期说明"}}
slots 数量在 {days} 到 {days_times_two} 条之间。"""


def _join(value) -> str:
    """把列表或字符串拼成提示词里的一行。"""
    if value is None:
        return "（无）"
    if isinstance(value, (list, tuple, set)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return "、".join(items) if items else "（无）"
    text = str(value).strip()
    return text if text else "（无）"


def plan_prompt(brief: str, platform: str, brand_voice: str, product_info: str, options: dict) -> tuple[str, str]:
    system = PLAN_SYSTEM_TEMPLATE.format(
        platform=platform,
        goal=_join(options.get("goal")),
        audience=_join(options.get("audience")),
        must_include=_join(options.get("must_include")),
        avoid_terms=_join(options.get("avoid_terms")),
    )
    user = PLAN_USER_TEMPLATE.format(brief=brief.strip(), brand_voice=brand_voice.strip(), product_info=product_info.strip())
    return system, user


def write_prompt(brief: str, platform: str, plan: dict, brand_voice: str, product_info: str, options: dict) -> tuple[str, str]:
    system = WRITE_SYSTEM_TEMPLATE.format(
        platform=platform,
        guide=PLATFORM_GUIDES[platform],
        brand_voice=brand_voice.strip(),
        product_info=product_info.strip(),
        goal=_join(options.get("goal")),
        audience=_join(options.get("audience")),
        offer=_join(options.get("offer")),
        must_include=_join(options.get("must_include")),
        avoid_terms=_join(options.get("avoid_terms")),
        creativity=options.get("creativity", 6),
        variant=options.get("variant", 1),
    )
    plan_text = json_dumps(plan)
    user = WRITE_USER_TEMPLATE.format(brief=brief.strip(), plan=plan_text)
    return system, user


def review_prompt(platform: str, draft_text: str, rule_summary: str, brand_voice: str, product_info: str, options: dict) -> tuple[str, str]:
    system = REVIEW_SYSTEM_TEMPLATE.format(
        platform=platform,
        brand_voice=brand_voice.strip(),
        product_info=product_info.strip(),
        goal=_join(options.get("goal")),
        must_include=_join(options.get("must_include")),
        avoid_terms=_join(options.get("avoid_terms")),
    )
    user = f"待审核的{platform}内容：\n{draft_text.strip()}\n\n规则检查结果（请一并修正其中的问题）：\n{rule_summary}"
    return system, user


def calendar_prompt(brief: str, days: int, platforms: list[str], brand_voice: str, product_info: str) -> tuple[str, str]:
    system = CALENDAR_SYSTEM_TEMPLATE.format(
        days=days,
        days_times_two=days * 2,
        platforms=_join(platforms),
        brand_voice=brand_voice.strip(),
        product_info=product_info.strip(),
    )
    return system, brief.strip()


def json_dumps(value) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, indent=2)
