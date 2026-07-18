import json

from core.pipeline import Pipeline
from modes import ModeStore


def _setup(tmp_path, mode_prompt="潤稿prompt"):
    """回傳 (pipeline 參數用的共用物件, 記錄用 dict)"""
    store = ModeStore(tmp_path / "modes")
    store.save_mode("預設", mode_prompt)
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF0000WAVE")
    cfg = {"active_mode": "預設"}
    state = {"injected": [], "notices": []}
    return store, audio, cfg, state


def _make_pipeline(tmp_path, store, cfg, state, stt_fn, refine_fn,
                   inject_fn=None):
    return Pipeline(
        cfg_loader=lambda: cfg,
        mode_store=store,
        history_path=tmp_path / "history.jsonl",
        stt_fn=stt_fn,
        refine_fn=refine_fn,
        inject_fn=inject_fn or (lambda text: state["injected"].append(text)),
        notifier=lambda msg: state["notices"].append(msg),
    )


def _read_record(tmp_path, index=0):
    lines = (tmp_path / "history.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    return json.loads(lines[index])


def test_success_path(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)
    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=lambda path, c: "嗯 今天 天氣 很好",
        refine_fn=lambda text, prompt, c: "今天天氣很好。",
    )
    result = p.process(audio)
    assert result == "今天天氣很好。"
    assert state["injected"] == ["今天天氣很好。"]
    assert state["notices"] == []
    assert not audio.exists()  # 成功後刪音檔
    rec = _read_record(tmp_path)
    assert rec["raw"] == "嗯 今天 天氣 很好"
    assert rec["refined"] == "今天天氣很好。"
    assert rec["refined_ok"] is True
    assert rec["injected_ok"] is True
    assert rec["mode"] == "預設"


def test_refine_failure_falls_back_to_raw(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)

    def bad_refine(text, prompt, c):
        raise RuntimeError("LLM down")

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=lambda path, c: "原始轉錄",
        refine_fn=bad_refine,
    )
    result = p.process(audio)
    assert result == "原始轉錄"
    assert state["injected"] == ["原始轉錄"]
    assert len(state["notices"]) == 1
    rec = _read_record(tmp_path)
    assert rec["refined_ok"] is False
    assert rec["injected_ok"] is True


def test_inject_failure_notifies_and_still_records(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)

    def bad_inject(text):
        raise RuntimeError("clipboard locked")

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=lambda path, c: "原始轉錄",
        refine_fn=lambda text, prompt, c: "潤稿後",
        inject_fn=bad_inject,
    )
    result = p.process(audio)
    assert result is None  # 沒有東西落到游標處
    assert len(state["notices"]) == 1
    assert not audio.exists()  # STT 已成功，音檔沒用了
    rec = _read_record(tmp_path)
    assert rec["refined"] == "潤稿後"  # 文字沒丟，還在歷史裡
    assert rec["refined_ok"] is True
    assert rec["injected_ok"] is False


def test_stt_failure_retries_once_then_keeps_audio(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)
    attempts = []

    def bad_stt(path, c):
        attempts.append(1)
        raise RuntimeError("network")

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=bad_stt,
        refine_fn=lambda text, prompt, c: text,
    )
    result = p.process(audio)
    assert result is None
    assert len(attempts) == 2  # 重試一次
    assert audio.exists()  # 音檔保留
    assert state["injected"] == []
    assert len(state["notices"]) == 1
    assert not (tmp_path / "history.jsonl").exists()  # 沒有轉錄就沒有記錄


def test_stt_fails_once_then_succeeds(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)
    attempts = []

    def flaky_stt(path, c):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("network")
        return "第二次成功"

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=flaky_stt,
        refine_fn=lambda text, prompt, c: text,
    )
    assert p.process(audio) == "第二次成功"
    assert state["notices"] == []


def test_empty_prompt_skips_refine(tmp_path):
    store, audio, cfg, state = _setup(tmp_path, mode_prompt="")

    def boom(text, prompt, c):
        raise AssertionError("不應呼叫潤稿")

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=lambda path, c: "直輸文字",
        refine_fn=boom,
    )
    assert p.process(audio) == "直輸文字"
    assert state["injected"] == ["直輸文字"]
    assert state["notices"] == []  # boom 若被呼叫，例外會被吞掉並發通知


def test_blank_transcript_notifies_and_skips_everything(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)

    def boom(text, prompt, c):
        raise AssertionError("不應呼叫潤稿")

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=lambda path, c: "   \n",
        refine_fn=boom,
    )
    assert p.process(audio) is None
    assert state["injected"] == []  # 不貼空白
    assert len(state["notices"]) == 1
    assert not audio.exists()  # STT 成功了，音檔沒用了
    assert not (tmp_path / "history.jsonl").exists()  # 沒說話就沒記錄


def test_history_write_failure_does_not_escape(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)
    (tmp_path / "history.jsonl").mkdir()  # 讓 append_record 寫入失敗

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=lambda path, c: "原始轉錄",
        refine_fn=lambda text, prompt, c: "潤稿後",
    )
    assert p.process(audio) == "潤稿後"  # 文字仍落到游標處
    assert state["injected"] == ["潤稿後"]
    assert len(state["notices"]) == 1
    assert audio.exists()  # 歷史寫失敗時保留音檔當證據


def test_mode_lang_overrides_stt_language(tmp_path):
    store, audio, cfg, state = _setup(tmp_path)
    store.save_mode("英文逐字稿", "lang: en\n")
    cfg["active_mode"] = "英文逐字稿"
    cfg["stt_language"] = "zh"
    seen = {}

    def spy_stt(path, c):
        seen["lang"] = c.get("stt_language")
        return "hello world"

    p = _make_pipeline(
        tmp_path, store, cfg, state,
        stt_fn=spy_stt,
        refine_fn=lambda text, prompt, c: text,
    )
    assert p.process(audio) == "hello world"
    assert seen["lang"] == "en"
    assert cfg["stt_language"] == "zh"  # 原 cfg 不被改到
