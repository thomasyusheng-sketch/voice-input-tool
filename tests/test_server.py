from pathlib import Path

from fastapi.testclient import TestClient

from history import append_record
from modes import ModeStore
from settings.server import create_app


def _client(tmp_path, on_config_change=None):
    store = ModeStore(tmp_path / "modes")
    store.ensure_defaults()
    app = create_app(
        config_path=tmp_path / "config.json",
        mode_store=store,
        history_path=tmp_path / "history.jsonl",
        on_config_change=on_config_change,
    )
    return TestClient(app), store


def test_get_config_returns_defaults(tmp_path):
    client, _ = _client(tmp_path)
    resp = client.get("/api/config")
    assert resp.status_code == 200
    assert resp.json()["stt_provider"] == "groq"


def test_post_config_saves_and_triggers_callback(tmp_path):
    calls = []
    client, _ = _client(tmp_path, on_config_change=lambda: calls.append(1))
    cfg = client.get("/api/config").json()
    cfg["groq_api_key"] = "gsk_new"
    resp = client.post("/api/config", json=cfg)
    assert resp.status_code == 200
    assert client.get("/api/config").json()["groq_api_key"] == "gsk_new"
    assert calls == [1]


def test_modes_crud(tmp_path):
    client, _ = _client(tmp_path)
    names = [m["name"] for m in client.get("/api/modes").json()]
    assert "預設" in names

    resp = client.put("/api/modes/測試", json={"prompt": "測試prompt"})
    assert resp.status_code == 200
    modes = {m["name"]: m["prompt"] for m in client.get("/api/modes").json()}
    assert modes["測試"] == "測試prompt"

    assert client.delete("/api/modes/測試").status_code == 200
    names = [m["name"] for m in client.get("/api/modes").json()]
    assert "測試" not in names


def test_history_endpoint(tmp_path):
    client, _ = _client(tmp_path)
    append_record({"raw": "舊"}, tmp_path / "history.jsonl")
    append_record({"raw": "新"}, tmp_path / "history.jsonl")
    records = client.get("/api/history?limit=1").json()
    assert len(records) == 1
    assert records[0]["raw"] == "新"


def test_index_page_served(tmp_path):
    client, _ = _client(tmp_path)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert resp.headers["cache-control"] == "no-cache"  # 改版即生效，不吃舊快取


def test_put_mode_rejects_path_traversal(tmp_path):
    client, store = _client(tmp_path)
    resp = client.put("/api/modes/..%2Fescaped", json={"prompt": "壞東西"})
    assert resp.status_code == 400
    assert not (tmp_path / "escaped.md").exists()
    assert "escaped" not in store.list_modes()


def test_put_mode_rejects_blank_name(tmp_path):
    client, _ = _client(tmp_path)
    assert client.put("/api/modes/%20", json={"prompt": "x"}).status_code == 400


def test_delete_mode_rejects_active_mode(tmp_path):
    client, store = _client(tmp_path)
    cfg = client.get("/api/config").json()
    assert cfg["active_mode"] == "預設"
    resp = client.delete("/api/modes/預設")
    assert resp.status_code == 400
    assert "預設" in store.list_modes()


def test_put_mode_rejects_backslash_name(tmp_path):
    client, store = _client(tmp_path)
    resp = client.put("/api/modes/..%5Cescaped", json={"prompt": "壞東西"})
    assert resp.status_code == 400
    assert "..\\escaped" not in store.list_modes()


def test_put_mode_rejects_colon_name(tmp_path):
    client, store = _client(tmp_path)
    resp = client.put("/api/modes/C:預設", json={"prompt": "壞"})
    assert resp.status_code == 400


def test_delete_mode_colon_cannot_bypass_active_guard(tmp_path):
    client, store = _client(tmp_path)
    assert client.get("/api/config").json()["active_mode"] == "預設"
    resp = client.delete("/api/modes/C:預設")
    assert resp.status_code == 400
    assert "預設" in store.list_modes()  # 使用中的模式沒被冒號繞過刪掉


def test_post_config_rejects_empty_hotkey(tmp_path):
    client, _ = _client(tmp_path)
    resp = client.post("/api/config", json={"hotkey": "  "})
    assert resp.status_code == 400
    assert client.get("/api/config").json()["hotkey"] == "f9"  # 沒被存壞


def test_post_config_rejects_bad_port(tmp_path):
    client, _ = _client(tmp_path)
    assert client.post(
        "/api/config", json={"server_port": "not-a-number"}
    ).status_code == 400
    assert client.post(
        "/api/config", json={"server_port": 80}
    ).status_code == 400  # 低於 1024


def test_post_config_survives_callback_failure(tmp_path):
    def boom():
        raise RuntimeError("hotkey register failed")

    client, _ = _client(tmp_path, on_config_change=boom)
    resp = client.post("/api/config", json={"groq_api_key": "gsk_x"})
    assert resp.status_code == 200  # 存檔成功，回呼失敗不影響回應
    assert client.get("/api/config").json()["groq_api_key"] == "gsk_x"


def _client_with_stt(tmp_path, transcribe_fn):
    store = ModeStore(tmp_path / "modes")
    store.ensure_defaults()
    app = create_app(
        config_path=tmp_path / "config.json",
        mode_store=store,
        history_path=tmp_path / "history.jsonl",
        transcribe_fn=transcribe_fn,
    )
    return TestClient(app), store


def test_transcribe_upload_success_and_history(tmp_path):
    seen = {}

    def fake_stt(path, cfg):
        seen["suffix"] = path.suffix
        seen["lang"] = cfg["stt_language"]
        return "轉出來的字"

    client, _ = _client_with_stt(tmp_path, fake_stt)
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.mp3", b"fakemp3data", "audio/mpeg")},
        data={"language": "zh"},
    )
    assert resp.status_code == 200
    assert resp.json()["text"] == "轉出來的字"
    assert seen["suffix"] == ".mp3"
    assert seen["lang"] == "zh"
    records = client.get("/api/history?limit=5").json()
    assert records[0]["mode"] == "檔案轉錄"
    assert records[0]["raw"] == "轉出來的字"


def test_transcribe_language_follows_active_mode(tmp_path):
    seen = {}

    def fake_stt(path, cfg):
        seen["lang"] = cfg["stt_language"]
        return "hello"

    client, store = _client_with_stt(tmp_path, fake_stt)
    cfg = client.get("/api/config").json()
    cfg["active_mode"] = "英文逐字稿"
    client.post("/api/config", json=cfg)
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"RIFF00", "audio/wav")},
        data={"language": "mode"},
    )
    assert resp.status_code == 200
    assert seen["lang"] == "en"  # 跟著英文逐字稿模式


def test_transcribe_rejects_oversize(tmp_path, monkeypatch):
    import settings.server as srv
    monkeypatch.setattr(srv, "MAX_UPLOAD_BYTES", 10)
    client, _ = _client_with_stt(
        tmp_path, lambda p, c: (_ for _ in ()).throw(AssertionError("不應呼叫"))
    )
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"0123456789ABCDEF", "audio/wav")},
        data={"language": "zh"},
    )
    assert resp.status_code == 400
    assert "24MB" in resp.json()["detail"] or "上限" in resp.json()["detail"]


def test_transcribe_rejects_empty_and_bad_language(tmp_path):
    client, _ = _client_with_stt(tmp_path, lambda p, c: "x")
    assert client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"", "audio/wav")},
        data={"language": "zh"},
    ).status_code == 400
    assert client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"data", "audio/wav")},
        data={"language": "de"},
    ).status_code == 400


def test_transcribe_mode_falls_back_to_config_language(tmp_path):
    seen = {}

    def fake_stt(path, cfg):
        seen["lang"] = cfg["stt_language"]
        return "ok"

    client, _ = _client_with_stt(tmp_path, fake_stt)
    cfg = client.get("/api/config").json()
    cfg["stt_language"] = "en"  # 預設模式沒有 lang 行 → 落回 config 的語言
    client.post("/api/config", json=cfg)
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"RIFF00", "audio/wav")},
        data={"language": "mode"},
    )
    assert resp.status_code == 200
    assert seen["lang"] == "en"


def test_transcribe_history_failure_still_returns_text(tmp_path):
    client, _ = _client_with_stt(tmp_path, lambda p, c: "珍貴的轉錄")
    (tmp_path / "history.jsonl").mkdir()  # 讓歷史寫入失敗
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"data", "audio/wav")},
        data={"language": "zh"},
    )
    assert resp.status_code == 200  # 轉錄成功就回傳，不因歷史失敗變 500
    assert resp.json()["text"] == "珍貴的轉錄"


def test_transcribe_stt_failure_returns_502_and_cleans_tmp(tmp_path):
    def bad_stt(path, cfg):
        raise RuntimeError("network down")

    client, _ = _client_with_stt(tmp_path, bad_stt)
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"data", "audio/wav")},
        data={"language": "zh"},
    )
    assert resp.status_code == 502
    import glob, tempfile
    assert glob.glob(str(Path(tempfile.gettempdir()) / "voicetool_*")) == []


def test_transcribe_error_surfaces_upstream_message(tmp_path):
    """上游真實錯誤要透出來，不能被「請檢查網路與 API key」蓋掉——
    那句通用訊息曾讓「副檔名大寫被拒」的真因完全看不出來。"""
    class FakeResponse:
        status_code = 400

        def json(self):
            return {"error": {"message": "file must be one of the following types"}}

    class UpstreamError(Exception):
        response = FakeResponse()

    def bad_stt(path, cfg):
        raise UpstreamError()

    client, _ = _client_with_stt(tmp_path, bad_stt)
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"data", "audio/wav")},
        data={"language": "zh"},
    )
    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert "file must be one of the following types" in detail
    assert "400" in detail


def test_transcribe_error_without_response_still_readable(tmp_path):
    def bad_stt(path, cfg):
        raise ConnectionError("network unreachable")

    client, _ = _client_with_stt(tmp_path, bad_stt)
    resp = client.post(
        "/api/transcribe",
        files={"file": ("a.wav", b"data", "audio/wav")},
        data={"language": "zh"},
    )
    assert resp.status_code == 502
    assert "network unreachable" in resp.json()["detail"]
