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


def test_uppercase_suffix_sent_as_lowercase(tmp_path, monkeypatch):
    """手機錄音常存成 .M4A；Groq 依副檔名判斷格式且大小寫敏感，
    大寫會被回 400 unsupported file type。"""
    calls = {}

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls["filename"] = files["file"][0]
        calls["mime"] = files["file"][2]
        return FakeResp({"text": "ok"})

    p = tmp_path / "錄音檔.M4A"
    p.write_bytes(b"fake m4a data")
    monkeypatch.setattr(stt.httpx, "post", fake_post)
    stt.transcribe(p, _base_cfg())
    assert calls["filename"] == "錄音檔.m4a"  # 副檔名轉小寫，檔名主體保留
    assert calls["mime"] == "audio/mp4"  # 小寫後才猜得到正確 MIME


def test_timeout_scales_with_file_size(tmp_path, monkeypatch):
    seen = []

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        seen.append(timeout)
        return FakeResp({"text": "ok"})

    monkeypatch.setattr(stt.httpx, "post", fake_post)

    small = tmp_path / "s.wav"
    small.write_bytes(b"x" * 1000)  # 聽寫短句
    stt.transcribe(small, _base_cfg())

    big = tmp_path / "b.m4a"
    big.write_bytes(b"x" * (15 * 1024 * 1024))  # 15MB 會議錄音
    stt.transcribe(big, _base_cfg())

    assert seen[0] == 60  # 小檔維持原本逾時
    assert seen[1] >= 300  # 大檔放寬，否則長錄音會逾時失敗
