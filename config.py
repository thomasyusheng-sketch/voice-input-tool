import json
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

DEFAULTS = {
    "groq_api_key": "",
    "openai_api_key": "",
    "stt_provider": "groq",  # groq | openai
    "stt_model_groq": "whisper-large-v3-turbo",
    "stt_model_openai": "whisper-1",
    "stt_language": "zh",
    "stt_prompt": "以下是繁體中文的口述內容。",
    "llm_model": "llama-3.3-70b-versatile",
    "hotkey": "f9",  # 避免 right alt：keyboard 套件會與 left alt 共用掃描碼 56
    "record_mode": "hold",  # hold | toggle
    "active_mode": "預設",
    "server_port": 8765,
    "sounds": True,
}


def load_config(path=CONFIG_PATH):
    cfg = dict(DEFAULTS)
    p = Path(path)
    if p.exists():
        cfg.update(json.loads(p.read_text(encoding="utf-8")))
    return cfg


def save_config(cfg, path=CONFIG_PATH):
    Path(path).write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )
