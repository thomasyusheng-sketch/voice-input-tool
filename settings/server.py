import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from config import load_config, save_config
from core import stt
from history import append_record, read_last

WEB_DIR = Path(__file__).resolve().parent / "web"

MAX_UPLOAD_BYTES = 24 * 1024 * 1024  # Groq 單檔上限 25MB，留餘裕


def _upstream_detail(exc):
    """把上游 API 的真實錯誤訊息透出來，不要用通用訊息蓋掉真因
    （例如 Groq 回 400 說檔案格式不支援，蓋成「請檢查網路與 API key」會誤導）。"""
    resp = getattr(exc, "response", None)
    if resp is not None:
        try:
            msg = resp.json()["error"]["message"]
        except Exception:
            msg = (resp.text or "").strip()[:200]
        if msg:
            return f"轉錄失敗（{resp.status_code}）：{msg}"
    return f"轉錄失敗：{type(exc).__name__} {exc}"[:300]


def _validate_mode_name(name):
    if (not name.strip() or "/" in name or "\\" in name
            or ".." in name or ":" in name):
        raise HTTPException(status_code=400, detail="模式名稱不合法")


def _validate_config(body):
    if "hotkey" in body and not str(body["hotkey"]).strip():
        raise HTTPException(status_code=400, detail="快捷鍵不可為空")
    if "server_port" in body:
        port = body["server_port"]
        if isinstance(port, bool) or not isinstance(port, int) \
                or not (1024 <= port <= 65535):
            raise HTTPException(
                status_code=400, detail="連接埠必須是 1024–65535 的整數"
            )


def create_app(config_path, mode_store, history_path, on_config_change=None,
                transcribe_fn=None):
    app = FastAPI()
    transcribe_fn = transcribe_fn or stt.transcribe

    @app.get("/")
    def index():
        # no-cache：改版後使用者不必強制重新整理才能看到新設定頁
        return FileResponse(
            WEB_DIR / "index.html",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/api/config")
    def get_config():
        return load_config(config_path)

    @app.post("/api/config")
    def post_config(body: dict):
        _validate_config(body)
        cfg = load_config(config_path)
        cfg.update(body)
        save_config(cfg, config_path)
        if on_config_change:
            try:
                on_config_change()
            except Exception:
                pass
        return {"ok": True}

    @app.get("/api/modes")
    def get_modes():
        return [
            {"name": name, "prompt": mode_store.read_raw(name)}
            for name in mode_store.list_modes()
        ]

    @app.put("/api/modes/{name:path}")
    def put_mode(name: str, body: dict):
        _validate_mode_name(name)
        mode_store.save_mode(name, body.get("prompt", ""))
        return {"ok": True}

    @app.delete("/api/modes/{name:path}")
    def delete_mode(name: str):
        _validate_mode_name(name)
        if name == load_config(config_path)["active_mode"]:
            raise HTTPException(
                status_code=400, detail="無法刪除使用中的模式，請先切換模式"
            )
        mode_store.delete_mode(name)
        return {"ok": True}

    @app.get("/api/history")
    def get_history(limit: int = 20):
        return read_last(limit, history_path)

    @app.post("/api/transcribe")
    def transcribe_upload(file: UploadFile, language: str = Form("mode")):
        if language not in ("mode", "zh", "en", "auto"):
            raise HTTPException(status_code=400, detail="語言參數不合法")
        data = file.file.read()
        if not data:
            raise HTTPException(status_code=400, detail="檔案是空的")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=400, detail="檔案超過 24MB 上限，請切短或壓縮"
            )
        cfg = load_config(config_path)
        if language == "mode":
            lang = (mode_store.get_lang(cfg["active_mode"])
                    or cfg.get("stt_language", "zh"))
        else:
            lang = language
        cfg = dict(cfg)
        cfg["stt_language"] = lang
        suffix = Path(file.filename or "audio.wav").suffix or ".wav"
        tmp = Path(tempfile.gettempdir()) / f"voicetool_{uuid.uuid4()}{suffix}"
        tmp.write_bytes(data)
        try:
            text = transcribe_fn(tmp, cfg)
        except Exception as e:
            raise HTTPException(status_code=502, detail=_upstream_detail(e))
        finally:
            tmp.unlink(missing_ok=True)
        try:
            append_record(
                {"mode": "檔案轉錄", "raw": text, "refined": text,
                 "refined_ok": True, "injected_ok": True},
                history_path,
            )
        except Exception:
            pass  # 歷史寫入失敗不犧牲已成功的轉錄結果
        return {"text": text}

    return app


if __name__ == "__main__":
    # 手動測試用：以真實 config/modes/history 啟動
    import uvicorn

    from config import APP_DIR, CONFIG_PATH
    from history import HISTORY_PATH
    from modes import ModeStore

    store = ModeStore(APP_DIR / "modes")
    store.ensure_defaults()
    dev_app = create_app(CONFIG_PATH, store, HISTORY_PATH)
    uvicorn.run(dev_app, host="127.0.0.1", port=load_config()["server_port"])
