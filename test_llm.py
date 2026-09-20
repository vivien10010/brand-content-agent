"""LLM 连通性测试：验证 .env 配置和智谱兼容接口可用。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from agent.llm import chat, get_llm_mode, get_model_name, get_base_url

print(f"mode={get_llm_mode()} model={get_model_name()} base_url={get_base_url()}")
reply = chat("你是一个连通性测试助手，请只回复两个字：成功", "测试")
print(f"reply={reply}")
assert "成功" in reply, "LLM 调用失败"
print("LLM 连通性测试通过")
