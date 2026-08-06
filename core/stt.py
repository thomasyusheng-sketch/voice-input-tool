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
    # Groq/OpenAI 依副檔名判斷格式且大小寫敏感（手機錄音常存成 .M4A），
    # 送出前一律轉小寫，否則會被回 400 unsupported file type。
    send_name = audio_path.stem + audio_path.suffix.lower()
    mime = mimetypes.guess_type(send_name)[0] or "application/octet-stream"
    # 大檔（會議錄音等）上傳與轉錄都要更久，逾時依檔案大小放寬；
    # 聽寫短句遠小於 1MB，維持原本的 60 秒。
    size_mb = audio_path.stat().st_size / (1024 * 1024)
    timeout = max(60, int(size_mb * 20))
    with open(audio_path, "rb") as f:
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (send_name, f, mime)},
            data=data,
            timeout=timeout,
        )
    resp.raise_for_status()
    return resp.json()["text"].strip()
