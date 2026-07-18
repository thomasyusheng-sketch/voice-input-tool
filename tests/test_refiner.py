import pytest

from core import refiner


class FakeResp:
    def __init__(self, data, status=200):
        self._data = data
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self._data


def _cfg():
    return {"groq_api_key": "gsk_key", "llm_model": "llama-3.3-70b-versatile"}


def test_refine_calls_groq_chat(monkeypatch):
    calls = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["url"] = url
        calls["headers"] = headers
        calls["json"] = json
        return FakeResp(
            {"choices": [{"message": {"content": " 今天天氣很好。 "}}]}
        )

    monkeypatch.setattr(refiner.httpx, "post", fake_post)
    result = refiner.refine("嗯 今天 天氣 很好", "你是潤稿助手", _cfg())
    assert result == "今天天氣很好。"
    assert "api.groq.com" in calls["url"]
    assert calls["json"]["model"] == "llama-3.3-70b-versatile"
    system_msg = calls["json"]["messages"][0]
    assert system_msg["role"] == "system"
    assert system_msg["content"].startswith("你是潤稿助手")
    assert "<transcript>" in system_msg["content"]
    assert calls["json"]["messages"][1] == {
        "role": "user",
        "content": "<transcript>\n嗯 今天 天氣 很好\n</transcript>",
    }
    assert calls["json"]["temperature"] == 0.2


def test_refine_empty_prompt_returns_input_without_api_call(monkeypatch):
    def boom(*a, **kw):
        raise AssertionError("不應該呼叫 API")

    monkeypatch.setattr(refiner.httpx, "post", boom)
    assert refiner.refine("原文", "", _cfg()) == "原文"
    assert refiner.refine("原文", "   \n", _cfg()) == "原文"


def test_refine_http_error_raises(monkeypatch):
    monkeypatch.setattr(
        refiner.httpx, "post", lambda *a, **kw: FakeResp({}, status=500)
    )
    with pytest.raises(RuntimeError):
        refiner.refine("原文", "prompt", _cfg())


def test_refine_raises_on_empty_choices(monkeypatch):
    monkeypatch.setattr(
        refiner.httpx, "post", lambda *a, **kw: FakeResp({"choices": []})
    )
    with pytest.raises(IndexError):
        refiner.refine("原文", "prompt", _cfg())


def test_refine_raises_on_null_content(monkeypatch):
    monkeypatch.setattr(
        refiner.httpx,
        "post",
        lambda *a, **kw: FakeResp({"choices": [{"message": {"content": None}}]}),
    )
    with pytest.raises(AttributeError):
        refiner.refine("原文", "prompt", _cfg())
