"""品牌内容创作 Agent 的标准库测试：不联网、不需要 Key，全部在演示模式运行。

运行：python -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 在导入任何 agent 模块之前强制演示模式，确保测试绝不发起网络请求
os.environ["BRAND_AGENT_MOCK"] = "1"

from agent import compliance, storage  # noqa: E402
from agent.calendar import build_calendar, calendar_rows, normalize_calendar  # noqa: E402
from agent.knowledge import BrandKit, banned_from_voice, parse_banned_file, split_sections  # noqa: E402
from agent.llm import LLMClient, LLMError, extract_json  # noqa: E402
from agent.pipeline import (  # noqa: E402
    generate,
    generate_many,
    normalize_options,
    parse_text,
    render_draft,
    review_text,
)
from agent.prompts import PLATFORMS  # noqa: E402

import server as server_module  # noqa: E402


def mock_llm() -> LLMClient:
    return LLMClient(api_key="", allow_env_fallback=False)


class TestExtractJson(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(extract_json('{"a": 1}'), {"a": 1})

    def test_fenced_json(self):
        self.assertEqual(extract_json('说明\n```json\n{"a": 2}\n```\n后续'), {"a": 2})

    def test_trailing_comma(self):
        self.assertEqual(extract_json('{"a": 1, "b": [1, 2,],}'), {"a": 1, "b": [1, 2]})

    def test_no_json_raises(self):
        with self.assertRaises(LLMError):
            extract_json("这里没有 JSON")

    def test_incomplete_json_raises(self):
        with self.assertRaises(LLMError):
            extract_json('{"a": 1')

    def test_empty_raises(self):
        with self.assertRaises(LLMError):
            extract_json("")


class TestCompliance(unittest.TestCase):
    def test_clean_text_passes(self):
        text = "姐妹们，" + "这杯真的很好喝，下午犯困来一口很清爽。" * 8
        text += "想试的评论区告诉我。#低糖生活 #下午茶推荐 #办公室好物"
        result = compliance.review_compliance(text, "小红书", facts="")
        self.assertTrue(result["passed"], msg=json.dumps(result["issues"], ensure_ascii=False))
        self.assertEqual(result["score"], 100)

    def test_absolute_terms_flagged(self):
        result = compliance.review_compliance("这是全网最便宜的，绝对有效！", "小红书", facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertIn("绝对化用语", types)
        self.assertLess(result["score"], 100)
        self.assertFalse(result["passed"])
        self.assertTrue(result["annotations"])

    def test_health_claims_flagged(self):
        result = compliance.review_compliance("这款能减肥，还能美白。", "微博", facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertIn("功效宣称", types)

    def test_must_include_missing(self):
        result = compliance.review_compliance("随便写点内容。", "公众号", must_include=["0 蔗糖"], facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertIn("必含信息缺失", types)

    def test_must_include_present(self):
        result = compliance.review_compliance("这杯 0 蔗糖很好喝。", "公众号", must_include=["0 蔗糖"], facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertNotIn("必含信息缺失", types)

    def test_number_without_basis(self):
        result = compliance.review_compliance("单杯 12.9 元，很划算。", "微博", facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertIn("数据待核对", types)

    def test_number_with_basis(self):
        result = compliance.review_compliance("单杯 12.9 元，很划算。", "微博", facts="单杯 12.9 元")
        types = [issue["type"] for issue in result["issues"]]
        self.assertNotIn("数据待核对", types)

    def test_missing_cta(self):
        result = compliance.review_compliance("今天天气不错，出去走了走。", "公众号", facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertIn("转化路径", types)

    def test_weibo_too_long(self):
        result = compliance.review_compliance("字" * 200, "微博", facts="")
        types = [issue["type"] for issue in result["issues"]]
        self.assertIn("平台适配", types)


class TestKnowledge(unittest.TestCase):
    VOICE = (
        "# 手册\n示例说明。\n\n"
        "## 人设\n像朋友一样。\n\n"
        "## 必须遵守\n- 禁止“最”“第一”等绝对化用词\n- 不承诺减肥功效\n"
    )

    def test_split_sections(self):
        sections = split_sections(self.VOICE)
        self.assertEqual([section["title"] for section in sections], ["手册", "人设", "必须遵守"])

    def test_banned_from_voice(self):
        terms = banned_from_voice(self.VOICE)
        self.assertIn("最", terms)
        self.assertIn("第一", terms)

    def test_parse_banned_file(self):
        terms = parse_banned_file("# 注释\n禁用词\n\n另一个 # 行尾注释\n")
        self.assertEqual(terms, ["禁用词", "另一个"])

    def test_brand_kit_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = BrandKit(voice="# V\n禁止“绝对”\n", product="# P\n0 糖\n", banned=["禁用词"])
            kit.save(Path(tmp))
            loaded = BrandKit.load(Path(tmp))
            self.assertEqual(loaded.voice, kit.voice)
            self.assertEqual(loaded.product, kit.product)
            self.assertIn("禁用词", loaded.banned)
            self.assertIn("绝对", loaded.banned_terms())

    def test_retrieve_limits(self):
        kit = BrandKit(voice="", product="\n".join(f"## 小节{i}\n内容{i}" for i in range(10)))
        sections = kit.retrieve("内容3", top_k=3)
        self.assertLessEqual(len(sections), 3)


class TestPipeline(unittest.TestCase):
    BRIEF = "轻甜 0 糖奶茶新品上市，主打 0 蔗糖、冷萃茶底"

    def test_mock_client_is_not_live(self):
        self.assertFalse(mock_llm().live)

    def test_generate_single_platform(self):
        result = generate(
            brief=self.BRIEF,
            platform="小红书",
            llm=mock_llm(),
            options=normalize_options({"goal": "种草"}),
        )
        self.assertEqual(result["meta"]["mode"], "mock")
        self.assertEqual(len(result["plan"]["angles"]), 3)
        self.assertTrue(result["draft_text"])
        self.assertIn("final_text", result["review"])
        self.assertTrue(result["review"]["final_rules"]["passed"])

    def test_generate_many(self):
        items = generate_many(self.BRIEF, list(PLATFORMS), llm=mock_llm())
        self.assertEqual(len(items), 4)
        self.assertEqual({item["platform"] for item in items}, set(PLATFORMS))

    def test_render_and_parse_roundtrip(self):
        draft = {"title": "标题", "body": "正文第一行\n正文第二行", "hashtags": ["标签一", "标签二"]}
        text = render_draft(draft, "小红书")
        back = parse_text(text, "小红书")
        self.assertEqual(back["title"], "标题")
        self.assertEqual(back["hashtags"], ["标签一", "标签二"])
        self.assertIn("正文第一行", back["body"])

    def test_review_text_in_mock(self):
        text = "这是全网最便宜的！评论区告诉我。#低糖生活"
        result = review_text(text, "小红书", BrandKit.load(), mock_llm(), normalize_options(None), self.BRIEF)
        self.assertIn("draft", result)
        self.assertIn("final_text", result)
        self.assertIn("final_rules", result)

    def test_normalize_options_strings(self):
        options = normalize_options({"must_include": "0 蔗糖，冷萃", "creativity": 99, "variant": "3"})
        self.assertEqual(options["must_include"], ["0 蔗糖", "冷萃"])
        self.assertEqual(options["creativity"], 10)
        self.assertEqual(options["variant"], 3)


class TestCalendar(unittest.TestCase):
    BRIEF = "轻甜 0 糖奶茶新品上市"

    def test_mock_calendar(self):
        calendar = build_calendar(self.BRIEF, 7, ["小红书", "抖音"], BrandKit.load(), mock_llm())
        self.assertTrue(calendar["slots"])
        for slot in calendar["slots"]:
            self.assertTrue(1 <= slot["day"] <= 7)
            self.assertIn(slot["platform"], ("小红书", "抖音"))

    def test_calendar_rows(self):
        calendar = build_calendar(self.BRIEF, 5, ["小红书"], BrandKit.load(), mock_llm())
        rows = calendar_rows(calendar)
        self.assertEqual(rows[0][0], "天")
        self.assertEqual(len(rows), len(calendar["slots"]) + 1)

    def test_normalize_empty_raises(self):
        with self.assertRaises(LLMError):
            normalize_calendar({"slots": []}, 7, ["小红书"])

    def test_normalize_filters_invalid(self):
        calendar = normalize_calendar(
            {"slots": [
                {"day": 1, "platform": "小红书", "angle": "a", "hook": "h", "goal": "g", "time": ""},
                {"day": 99, "platform": "小红书", "angle": "a", "hook": "h", "goal": "g", "time": ""},
                {"day": 2, "platform": "不存在的平台", "angle": "a", "hook": "h", "goal": "g", "time": ""},
            ]},
            7,
            ["小红书"],
        )
        self.assertEqual(len(calendar["slots"]), 1)
        self.assertEqual(calendar["slots"][0]["time"], "20:00")


class TestStorage(unittest.TestCase):
    def test_save_list_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = Path(tmp)
            run_id = storage.save_run(
                {"kind": "content", "brief": "测试", "items": [], "meta": {"mode": "mock"}},
                runs_dir=runs_dir,
            )
            self.assertRegex(run_id, r"^\d{8}-\d{6}-[a-f0-9]{6}$")
            runs = storage.list_runs(runs_dir)
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["brief"], "测试")
            record = storage.load_run(run_id, runs_dir)
            self.assertEqual(record["brief"], "测试")

    def test_load_missing_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                storage.load_run("20260101-000000-abcdef", Path(tmp))

    def test_invalid_id_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                storage.load_run("bad-id", Path(tmp))

    def test_bad_kind_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                storage.save_run({"kind": "其它"}, runs_dir=Path(tmp))

    def test_calendar_csv_has_bom(self):
        csv_text = storage.calendar_csv({"slots": [
            {"day": 1, "weekday": "周一", "platform": "小红书", "angle": "a", "hook": "h", "goal": "g", "time": "20:00"},
        ]})
        self.assertTrue(csv_text.startswith("\ufeff"))
        self.assertIn("小红书", csv_text)


class TestServer(unittest.TestCase):
    def setUp(self):
        self.server = server_module.make_server("127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def _post(self, path, payload):
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_health_in_mock_mode(self):
        data = self._get("/api/health")
        self.assertEqual(data["mode"], "mock")
        self.assertFalse(data["has_key"])

    def test_index_page_served(self):
        with urllib.request.urlopen(self.base + "/", timeout=10) as response:
            html = response.read().decode("utf-8")
        self.assertIn("品牌内容创作 Agent", html)

    def test_app_js_served(self):
        with urllib.request.urlopen(self.base + "/app.js", timeout=10) as response:
            script = response.read().decode("utf-8")
        self.assertIn("fetch", script)

    def test_generate_endpoint(self):
        data = self._post("/api/generate", {"brief": "轻甜 0 糖奶茶新品上市", "platforms": ["小红书"]})
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["platform"], "小红书")

    def test_review_endpoint(self):
        data = self._post("/api/review", {
            "brief": "轻甜 0 糖奶茶新品上市",
            "platform": "小红书",
            "text": "这是全网最便宜的！评论区告诉我。#低糖生活",
        })
        self.assertIn("review", data)
        self.assertIn("final_rules", data["review"])

    def test_calendar_endpoint(self):
        data = self._post("/api/calendar", {"brief": "轻甜 0 糖奶茶新品上市", "days": 5, "platforms": ["小红书"]})
        self.assertIn("slots", data["calendar"])

    def test_unknown_api_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/nope")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
