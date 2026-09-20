"""端到端测试：验证三步工作流在演示模式下可完整运行。"""
import sys
from pathlib import Path

BASE = Path(__file__).parent
sys.path.insert(0, str(BASE))

from agent.pipeline import run_pipeline

bv = (BASE / "data" / "brand_kit" / "brand_voice.md").read_text(encoding="utf-8")
pi = (BASE / "data" / "brand_kit" / "product_info.md").read_text(encoding="utf-8")

for platform in ["小红书", "公众号", "抖音", "微博"]:
    r = run_pipeline("轻甜 0 糖奶茶新品上市", platform, bv, pi)
    assert len(r["plan"]) > 50, f"{platform} plan 太短"
    assert len(r["draft"]) > 50, f"{platform} draft 太短"
    assert len(r["review"]) > 50, f"{platform} review 太短"
    print(f"{platform} OK: plan={len(r['plan'])} draft={len(r['draft'])} review={len(r['review'])}")

print("全部平台测试通过")
