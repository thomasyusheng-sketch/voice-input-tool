import pytest

from core import stt


class FakeResp:
    def __init__(self, data, status=200):
        self._data = data
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self._data


def _base_cfg():
    return {
        "stt_provider": "groq",
        "groq_api_key": "gsk_key",
        "openai_api_key": "sk_key",
        "stt_model_groq": "whisper-large-v3-turbo",
        "stt_model_openai": "whisper-1",
        "stt_language": "zh",
        "stt_prompt": "以下是繁體中文的口述內容。",
    }


def _make_audio(tmp_path):
    p = tmp_path / "a.wav"
    p.write_bytes(b"RIFF0000WAVE")
    return p


def test_transcribe_groq(tmp_path, monkeypatch):
    calls = {}

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls["url"] = url
        calls["headers"] = headers
        calls["data"] = data
        return FakeResp({"text": "  今天天氣很好 "})

    monkeypatch.setattr(stt.httpx, "post", fake_post)
    result = stt.transcribe(_make_audio(tmp_path), _base_cfg())
    assert result == "今天天氣很好"
    assert "api.groq.com" in calls["url"]
    assert calls["headers"]["Authorization"] == "Bearer gsk_key"
    assert calls["data"]["model"] == "whisper-large-v3-turbo"
    assert calls["data"]["language"] == "zh"
    assert calls["data"]["prompt"] == "以下是繁體中文的口述內容。"


def test_transcribe_openai(tmp_path, monkeypatch):
    calls = {}

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls["url"] = url
        calls["headers"] = headers
        calls["data"] = data
        return FakeResp({"text": "hello"})

    cfg = _base_cfg()
    cfg["stt_provider"] = "openai"
    monkeypatch.setattr(stt.httpx, "post", fake_post)
    result = stt.transcribe(_make_audio(tmp_path), cfg)
    assert result == "hello"
    assert "api.openai.com" in calls["url"]
    assert calls["headers"]["Authorization"] == "Bearer sk_key"
    assert calls["data"]["model"] == "whisper-1"


def test_transcribe_http_error_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(
        stt.httpx, "post",
        lambda *a, **kw: FakeResp({}, status=401),
    )
    with pytest.raises(RuntimeError):
        stt.transcribe(_make_audio(tmp_path), _base_cfg())


def test_transcribe_omits_prompt_when_empty(tmp_path, monkeypatch):
    calls = {}

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls["data"] = data
        return FakeResp({"text": "ok"})

    cfg = _base_cfg()
    cfg["stt_prompt"] = ""
    monkeypatch.setattr(stt.httpx, "post", fake_post)
    stt.transcribe(_make_audio(tmp_path), cfg)
    assert "prompt" not in calls["data"]


def test_transcribe_english_sends_en_and_no_prompt(tmp_path, monkeypatch):
    calls = {}

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls["data"] = data
        return FakeResp({"text": "hello"})

    cfg = _base_cfg()
    cfg["stt_language"] = "en"
    monkeypatch.setattr(stt.httpx, "post", fake_post)
    stt.transcribe(_make_audio(tmp_path), cfg)
    assert calls["data"]["language"] == "en"
    assert "prompt" not in calls["data"]  # 繁中偏向 prompt 不該送給英文


def test_transcribe_auto_omits_language(tmp_path, monkeypatch):
    calls = {}

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls["data"] = data
        return FakeResp({"text": "hi"})

    cfg = _base_cfg()
    cfg["stt_language"] = "auto"
    monkeypatch.setattr(stt.httpx, "post", fake_post)
    stt.transcribe(_make_audio(tmp_path), cfg)
    assert "language" not in calls["data"]
    assert "prompt" not in calls["data"]
