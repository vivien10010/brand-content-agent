# 品牌内容创作 Agent（Brand Content Agent）

一条产品 Brief，自动走完 **内容规划 → 初稿写作 → 合规审校**，产出适配小红书 / 公众号 / 抖音 / 微博的稿子，并给出可定位、可解释的审校批注。

社媒运营日常最大的痛点不是「写不出来」，而是：多平台内容适配耗时、品牌语气不统一、初稿质量不稳定、踩广告法红线。这个项目把「想角度 → 写初稿 → 自查合规」整条链路自动化，人只负责判断和拍板。

## 功能

- **三步工作流**：规划（人群 / 洞察 / 三个角度 / 推荐钩子）→ 初稿 → 审校，每一步都是结构化数据，界面逐字段展示
- **规则引擎**（不依赖模型也能跑）：广告法极限词、功效宣称、品牌禁用词、必含信息、平台字数与格式、数字是否有依据、缺少行动号召、说明文腔调等，每个问题都带原文位置
- **模型审校与改写**：五维评分（品牌语气 / 事实边界 / 平台适配 / 转化路径 / 内容质量）+ 逐条问题 + 终稿
- **人在环里**：初稿可以直接在页面上改，改完一键重新审校
- **一次生成多平台**：四个平台并行产出，标签页切换对比
- **一周内容日历**：一条 Brief 排 5 / 7 / 14 天，含平台、角度、钩子、目标、发布时间，可导出 CSV
- **运行历史与导出**：保存到本机 `output/runs/`，可载入复看，导出 Markdown / CSV
- **演示模式**：没有 API Key 也能完整体验全流程（示例内容 + 演示审校），适合截图和离线演示
- **零第三方依赖**：纯 Python 标准库（`urllib` / `http.server`）+ 原生 HTML/CSS/JS，克隆即用

## 快速开始

```bash
# 1. 启动本地服务（默认 http://127.0.0.1:8765）
python server.py

# 2. 不打开浏览器 / 换端口
python server.py --port 9000 --no-browser
```

打开页面后，Brief 已预填一条示例，点「生成内容」即可。没有配置 Key 时自动进入演示模式。

### 命令行

```bash
# 四个平台全量生成，写入 Markdown
python -m agent.cli --brief "轻甜 0 糖奶茶新品上市，主打 0 蔗糖、冷萃茶底" --all --out run.md

# 指定平台 + 内容目标
python -m agent.cli --brief "..." --platform 小红书 抖音 --goal 种草

# 一周内容日历，导出 CSV
python -m agent.cli --brief "..." --calendar 7 --out week.csv

# 强制演示模式（不调用模型）
python -m agent.cli --brief "..." --all --mock

# 以 JSON 输出
python -m agent.cli --brief "..." --platform 小红书 --json
```

## 接入模型

任何 OpenAI 兼容接口都可以。三种方式任选：

1. 页面右上角「模型设置」里填接口地址、模型名、Key（Key 只存在进程内存，不落盘）
2. 项目根目录 `.env`（参考 `.env.example`）
3. 环境变量：`OPENAI_API_KEY` / `OPENAI_BASE_URL` / `LLM_MODEL` / `BRAND_AGENT_MOCK=1`

未配置 Key 或设置 `BRAND_AGENT_MOCK=1` 时为演示模式：不发起任何网络请求。

## 品牌资料

`data/brand_kit/` 下三个文件，页面「品牌资料」里可直接编辑：

| 文件 | 作用 |
| --- | --- |
| `brand_voice.md` | 品牌语气手册，按 Markdown 标题分节；「禁止 / 不得」那几行引号内的词会当作禁用词 |
| `product_info.md` | 产品事实，模型的事实依据 |
| `banned_words.txt` | 品牌禁用词，一行一个（可选） |

检索不依赖向量库：按标题切小节，用关键词重合度挑选与当前 Brief 最相关的小节注入提示词。

## 项目结构

```
brand-content-agent/
├── agent/
│   ├── pipeline.py     三步工作流编排（plan / write / review）
│   ├── compliance.py   本地规则引擎（极限词、功效、禁用词、字数、数据依据……）
│   ├── knowledge.py    品牌资料加载、保存与轻量检索
│   ├── prompts.py      各平台规范 + 提示词模板
│   ├── llm.py          OpenAI 兼容客户端（标准库实现，失败重试，密钥不回显）
│   ├── calendar.py     一周内容日历
│   ├── storage.py      运行历史与导出
│   ├── mock.py         演示模式示例输出（确定性，用于测试）
│   └── cli.py          命令行入口
├── web/                审校台（原生 HTML/CSS/JS，无构建步骤）
├── server.py           本地 JSON API + 静态页服务
├── data/brand_kit/     品牌语气、产品事实、禁用词
├── tests/              标准库 unittest
└── output/runs/        运行历史（git 忽略）
```

## 设计取舍

- **规则守下限，模型管语言，人做判断**：规则引擎保证「不能踩的线不踩」，可解释、可定位；模型负责语言质量和改写；最终发布由人拍板。
- **事实优先**：模型被要求以产品资料和 Brief 为准，不编造价格、成分、数据、评价；规则引擎也会提示「带单位的数字没有依据」。
- **演示模式是特性不是退路**：没有 Key 也能完整走通流程，便于截图、演示和自动化测试。
- **密钥不落盘**：界面里填的 Key 只存在进程内存；`.env` 已在 `.gitignore` 中。

## 测试

```bash
python -m unittest discover -s tests -v
```

测试全部在演示模式下运行，不联网、不需要 Key。CI 配置见 `.github/workflows/ci.yml`。

## 截图

> 截图位：审校台（三步并排 + 红色批注）、多平台标签页、一周日历、历史记录。

## Roadmap

- [ ] 品牌资料切块向量化，检索后注入（当前是关键词重合度）
- [ ] 一次 Brief 生成一周内容日历并联动多篇初稿
- [ ] 接入真实投放数据（点赞 / 收藏 / 转化）反哺角度选择
- [ ] 审校规则做成可配置的规则集，支持多品牌

## License

MIT
