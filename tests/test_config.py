from config import load_config, save_config


def test_load_config_returns_defaults_when_missing(tmp_path):
    cfg = load_config(tmp_path / "config.json")
    assert cfg["stt_provider"] == "groq"
    assert cfg["hotkey"] == "f9"
    assert cfg["record_mode"] == "hold"
    assert cfg["active_mode"] == "預設"


def test_save_then_load_roundtrip(tmp_path):
    p = tmp_path / "config.json"
    cfg = load_config(p)
    cfg["groq_api_key"] = "gsk_test"
    save_config(cfg, p)
    assert load_config(p)["groq_api_key"] == "gsk_test"


def test_load_merges_new_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text('{"stt_provider": "openai"}', encoding="utf-8")
    cfg = load_config(p)
    assert cfg["stt_provider"] == "openai"
    assert "llm_model" in cfg
