import mimetypes
from pathlib import Path

import httpx

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
OPENAI_URL = "https://api.openai.com/v1/audio/transcriptions"


def transcribe(audio_path, cfg):
    if cfg["stt_provider"] == "openai":
        url = OPENAI_URL
        key = cfg["openai_api_key"]
        model = cfg["stt_model_openai"]
    else:
        url = GROQ_URL
        key = cfg["groq_api_key"]
        model = cfg["stt_model_groq"]

    language = cfg.get("stt_language", "zh")
    data = {"model": model}
    if language and language != "auto":
        data["language"] = language
    if language == "zh" and cfg.get("stt_prompt"):
        data["prompt"] = cfg["stt_prompt"]

    audio_path = Path(audio_path)
    mime = mimetypes.guess_type(audio_path.name)[0] or "application/octet-stream"
    with open(audio_path, "rb") as f:
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (audio_path.name, f, mime)},
            data=data,
            timeout=60,
        )
    resp.raise_for_status()
    return resp.json()["text"].strip()
