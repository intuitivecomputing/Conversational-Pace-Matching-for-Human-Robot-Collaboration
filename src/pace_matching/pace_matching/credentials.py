import json
import os

DEFAULT_OPENAI_KEY_FILE = "/root/openai_api.json"


def load_openai_key(path: str = DEFAULT_OPENAI_KEY_FILE) -> str:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if key:
        return key
    try:
        with open(path, "r", encoding="utf-8") as f:
            key = str(json.load(f).get("api_key", "")).strip()
    except Exception as exc:
        raise RuntimeError(f"no OpenAI API key: cannot read {path} ({exc})")
    if not key:
        raise RuntimeError(f"no OpenAI API key: {path} has no \"api_key\"")
    return key
