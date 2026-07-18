from modes import ModeStore


def test_ensure_defaults_creates_mode_files(tmp_path):
    store = ModeStore(tmp_path)
    store.ensure_defaults()
    assert (tmp_path / "預設.md").exists()
    assert (tmp_path / "直輸不潤稿.md").exists()
    assert (tmp_path / "書面正式.md").exists()


def test_ensure_defaults_does_not_overwrite(tmp_path):
    (tmp_path / "預設.md").write_text("我自己改過的", encoding="utf-8")
    store = ModeStore(tmp_path)
    store.ensure_defaults()
    assert store.get_prompt("預設") == "我自己改過的"


def test_list_modes(tmp_path):
    store = ModeStore(tmp_path)
    store.ensure_defaults()
    names = store.list_modes()
    assert "預設" in names
    assert "直輸不潤稿" in names


def test_save_and_get_and_delete(tmp_path):
    store = ModeStore(tmp_path)
    store.save_mode("測試模式", "prompt 內容")
    assert store.get_prompt("測試模式") == "prompt 內容"
    store.delete_mode("測試模式")
    assert "測試模式" not in store.list_modes()


def test_get_prompt_missing_returns_empty(tmp_path):
    store = ModeStore(tmp_path)
    assert store.get_prompt("不存在") == ""


def test_lang_metadata_parsed_and_stripped(tmp_path):
    store = ModeStore(tmp_path)
    store.save_mode("英文", "lang: en\n潤稿prompt")
    assert store.get_lang("英文") == "en"
    assert store.get_prompt("英文") == "潤稿prompt"


def test_no_lang_line_returns_none_and_full_prompt(tmp_path):
    store = ModeStore(tmp_path)
    store.save_mode("普通", "整份都是prompt\nlang: en 不在第一行不算")
    assert store.get_lang("普通") is None
    assert store.get_prompt("普通") == "整份都是prompt\nlang: en 不在第一行不算"


def test_default_english_mode(tmp_path):
    store = ModeStore(tmp_path)
    store.ensure_defaults()
    assert store.get_lang("英文逐字稿") == "en"
    assert store.get_prompt("英文逐字稿") == ""  # 空 prompt = 不潤稿


def test_read_raw_keeps_lang_line(tmp_path):
    store = ModeStore(tmp_path)
    store.save_mode("英文", "lang: en\nabc")
    assert store.read_raw("英文") == "lang: en\nabc"


def test_bom_prefixed_lang_line_is_still_detected(tmp_path):
    # 使用者用記事本或 PS5.1 Set-Content 存檔會帶 UTF-8 BOM
    (tmp_path / "英文.md").write_text("lang: en\nprompt內容", encoding="utf-8-sig")
    store = ModeStore(tmp_path)
    assert store.get_lang("英文") == "en"
    assert store.get_prompt("英文") == "prompt內容"
