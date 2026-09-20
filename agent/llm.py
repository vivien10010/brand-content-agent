"""LLM 调用封装：支持 OpenAI 及兼容接口（如智谱 GLM），无 Key 时降级为演示模式。"""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    """从项目根目录的 .env 读取配置（不引入额外依赖，兼容 BOM）。"""
    env_file = BASE / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_env()


def get_llm_mode() -> str:
    """返回当前模式：openai（含兼容接口）或 mock。"""
    return "openai" if os.getenv("OPENAI_API_KEY") else "mock"


def get_model_name() -> str:
    return os.getenv("LLM_MODEL", "glm-4-flash")


def get_base_url() -> str:
    return os.getenv("OPENAI_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")


def chat(system: str, user: str) -> str:
    """调用 Chat Completion，返回纯文本。"""
    if get_llm_mode() != "openai":
        return ""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url=get_base_url())
    resp = client.chat.completions.create(
        model=get_model_name(),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.8,
    )
    return resp.choices[0].message.content or ""
