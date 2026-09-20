"""品牌内容创作 Agent - Streamlit 界面"""
from datetime import datetime
from pathlib import Path

import streamlit as st

from agent.llm import get_llm_mode, get_model_name
from agent.pipeline import run_pipeline

BASE = Path(__file__).parent
BRAND_VOICE = (BASE / "data" / "brand_kit" / "brand_voice.md").read_text(encoding="utf-8")
PRODUCT_INFO = (BASE / "data" / "brand_kit" / "product_info.md").read_text(encoding="utf-8")

st.set_page_config(page_title="品牌内容创作 Agent", page_icon="🌿", layout="wide")

st.title("🌿 品牌内容创作 Agent")
st.caption("输入一条产品 Brief，自动完成：内容规划 → 初稿写作 → 品牌合规审核")

with st.sidebar:
    st.header("⚙️ 设置")
    platform = st.selectbox("目标平台", ["小红书", "公众号", "抖音", "微博"])
    mode = get_llm_mode()
    if mode == "openai":
        st.success(f"已接入真实 LLM\n\n模型：{get_model_name()}")
    else:
        st.info("演示模式（Mock）\n\n未检测到 OPENAI_API_KEY，工作流界面可完整体验，输出为示例模板。")
    with st.expander("查看品牌语气手册"):
        st.markdown(BRAND_VOICE)
    with st.expander("查看产品信息"):
        st.markdown(PRODUCT_INFO)

brief = st.text_area(
    "📝 产品 Brief",
    value="轻甜 0 糖奶茶新品上市，主打 0 蔗糖、冷萃茶底，目标人群是怕胖又爱喝奶茶的年轻人",
    height=120,
)

if st.button("🚀 开始生成", type="primary", use_container_width=True):
    if not brief.strip():
        st.warning("请先填写产品 Brief")
        st.stop()
    with st.spinner("Agent 正在执行三步工作流…"):
        result = run_pipeline(brief, platform, BRAND_VOICE, PRODUCT_INFO)

    tab1, tab2, tab3 = st.tabs(["1️⃣ 内容规划", "2️⃣ 初稿", "3️⃣ 审核终稿"])
    with tab1:
        st.markdown(result["plan"])
    with tab2:
        st.markdown(result["draft"])
    with tab3:
        st.markdown(result["review"])

    full = (
        f"# {platform} 内容\n\n"
        f"- 生成时间：{datetime.now():%Y-%m-%d %H:%M}\n"
        f"- Brief：{brief}\n\n"
        f"## 内容规划\n\n{result['plan']}\n\n"
        f"## 初稿\n\n{result['draft']}\n\n"
        f"## 审核终稿\n\n{result['review']}\n"
    )
    st.download_button("📥 导出 Markdown", full, file_name=f"{platform}_{datetime.now():%Y%m%d_%H%M}.md")
    out = BASE / "output" / f"{platform}_{datetime.now():%Y%m%d_%H%M}.md"
    out.write_text(full, encoding="utf-8")
    st.toast("已保存到 output/ 目录")
