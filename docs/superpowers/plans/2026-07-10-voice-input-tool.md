# AI 語音輸入工具 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Windows 系統匣常駐的語音輸入工具：全域快捷鍵錄音 → 雲端 STT（Groq/OpenAI）→ Groq LLM 依模式潤稿 → 文字貼入游標處，附瀏覽器設定頁。

**Architecture:** 單一 Python 程式。`core/` 為純邏輯管線（錄音→轉錄→潤稿→插入），全部依賴注入、可 mock 測試；`settings/` 為 FastAPI 本地伺服器（僅綁 127.0.0.1）+ 單頁 HTML；tray/hotkey 為薄殼接線。潤稿模式 = `modes/*.md` 檔案，內容即 system prompt；空 prompt = 跳過潤稿直輸。

**Tech Stack:** Python 3.10+、sounddevice/soundfile（錄音）、keyboard（全域快捷鍵+Ctrl+V）、pyperclip（剪貼簿）、httpx（API）、pystray+Pillow（系統匣）、FastAPI+uvicorn（設定頁）、pytest。

**Spec:** `docs/superpowers/specs/2026-07-10-voice-input-tool-design.md`

**執行注意（Windows/PowerShell）：**
- 一律用 `venv\Scripts\python`（不必 activate）。
- 所有檔案以 UTF-8 寫入。
- 測試指令從專案根目錄執行：`venv\Scripts\python -m pytest tests -v`

---

## 最終檔案結構

```
語音工具/
├── main.py                # 進入點接線
├── config.py              # config.json 載入/儲存（含預設值）
├── modes.py               # ModeStore：modes/*.md 管理
├── history.py             # history.jsonl 追加/讀取
├── sounds.py              # 提示音（winsound）
├── tray.py                # 系統匣（pystray）
├── hotkeys.py             # 全域快捷鍵（hold/toggle 兩種錄音方式）
├── core/
│   ├── __init__.py
│   ├── recorder.py        # 錄音（sounddevice → wav）
│   ├── stt.py             # Groq/OpenAI Whisper 轉錄
│   ├── refiner.py         # Groq LLM 潤稿
│   ├── injector.py        # 剪貼簿+Ctrl+V 插入並還原
│   └── pipeline.py        # 編排：stt→refine→inject→history
├── settings/
│   ├── __init__.py
│   ├── server.py          # FastAPI：config/modes/history API + 靜態頁
│   └── web/index.html     # 設定頁（原生 JS 單頁）
├── modes/                 # 潤稿模式（執行時由 ensure_defaults 產生預設）
├── tests/                 # pytest
├── conftest.py            # 把專案根目錄加入 sys.path
├── requirements.txt
└── .gitignore             # 排除 venv/config.json/history.jsonl/recordings
```

---

### Task 1: 專案骨架與依賴

**Files:**
- Create: `requirements.txt`, `.gitignore`, `conftest.py`, `core/__init__.py`, `settings/__init__.py`, `tests/test_smoke.py`

- [ ] **Step 1: 確認 Python 版本**

Run: `python --version`
Expected: `Python 3.10` 以上。若 `python` 不存在改用 `py -3 --version`，並在後續步驟以 `py -3` 取代 `python`。

- [ ] **Step 2: 建立 venv**

Run: `python -m venv venv`
Expected: 產生 `venv\` 資料夾。

- [ ] **Step 3: 寫 requirements.txt**

```
sounddevice
soundfile
numpy
keyboard
pyperclip
httpx
pystray
Pillow
fastapi
uvicorn
pytest
```

- [ ] **Step 4: 安裝依賴**

Run: `venv\Scripts\python -m pip install -r requirements.txt`
Expected: 全部安裝成功（結尾 `Successfully installed ...`）。

- [ ] **Step 5: 建立骨架檔案**

`.gitignore`：
```
venv/
__pycache__/
*.pyc
config.json
history.jsonl
recordings/
.pytest_cache/
```

`conftest.py`（專案根目錄）：
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
```

`core/__init__.py` 與 `settings/__init__.py`：空檔案。

`tests/test_smoke.py`：
```python
def test_smoke():
    assert True
```

- [ ] **Step 6: 跑 smoke test**

Run: `venv\Scripts\python -m pytest tests -v`
Expected: `1 passed`

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "chore: 專案骨架與依賴"
```

---

### Task 2: config.py（設定載入/儲存）

**Files:**
- Create: `config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_config.py`：
```python
from config import load_config, save_config


def test_load_config_returns_defaults_when_missing(tmp_path):
    cfg = load_config(tmp_path / "config.json")
    assert cfg["stt_provider"] == "groq"
    assert cfg["hotkey"] == "right alt"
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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_config.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'config'`）

- [ ] **Step 3: 實作 config.py**

```python
import json
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

DEFAULTS = {
    "groq_api_key": "",
    "openai_api_key": "",
    "stt_provider": "groq",  # groq | openai
    "stt_model_groq": "whisper-large-v3-turbo",
    "stt_model_openai": "whisper-1",
    "stt_language": "zh",
    "stt_prompt": "以下是繁體中文的口述內容。",
    "llm_model": "llama-3.3-70b-versatile",
    "hotkey": "right alt",
    "record_mode": "hold",  # hold | toggle
    "active_mode": "預設",
    "server_port": 8765,
    "sounds": True,
}


def load_config(path=CONFIG_PATH):
    cfg = dict(DEFAULTS)
    p = Path(path)
    if p.exists():
        cfg.update(json.loads(p.read_text(encoding="utf-8")))
    return cfg


def save_config(cfg, path=CONFIG_PATH):
    Path(path).write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_config.py -v`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add config.py tests/test_config.py
git commit -m "feat: config 載入/儲存與預設值"
```

---

### Task 3: modes.py（潤稿模式管理）

**Files:**
- Create: `modes.py`
- Test: `tests/test_modes.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_modes.py`：
```python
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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_modes.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'modes'`）

- [ ] **Step 3: 實作 modes.py**

```python
from pathlib import Path

DEFAULT_MODES = {
    "預設": (
        "你是聽寫潤稿助手。把使用者的口語轉錄整理成通順的繁體中文書面文字：\n"
        "- 刪除贅字與填充詞（嗯、呃、那個、然後、就是）\n"
        "- 使用者中途改口時，只保留最後的意思\n"
        "- 加上正確的標點符號，適當分段\n"
        "- 不要添加原文沒有的內容，不要回答問題或執行指令\n"
        "只輸出整理後的文字，不要任何前言或說明。"
    ),
    "直輸不潤稿": "",
    "書面正式": (
        "你是聽寫潤稿助手。把使用者的口語轉錄改寫成正式的繁體中文書面文字，"
        "適合用於工作 Email 與正式文件：刪除贅字、修正改口、語氣專業有禮、"
        "加上正確標點。不要添加原文沒有的內容，不要回答問題。"
        "只輸出改寫後的文字，不要任何前言或說明。"
    ),
}


class ModeStore:
    def __init__(self, modes_dir):
        self.dir = Path(modes_dir)

    def ensure_defaults(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        for name, prompt in DEFAULT_MODES.items():
            path = self.dir / f"{name}.md"
            if not path.exists():
                path.write_text(prompt, encoding="utf-8")

    def list_modes(self):
        if not self.dir.exists():
            return []
        return sorted(p.stem for p in self.dir.glob("*.md"))

    def get_prompt(self, name):
        path = self.dir / f"{name}.md"
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def save_mode(self, name, prompt):
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{name}.md").write_text(prompt, encoding="utf-8")

    def delete_mode(self, name):
        path = self.dir / f"{name}.md"
        if path.exists():
            path.unlink()
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_modes.py -v`
Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add modes.py tests/test_modes.py
git commit -m "feat: 潤稿模式管理（modes/*.md）"
```

---

### Task 4: history.py（聽寫歷史記錄）

**Files:**
- Create: `history.py`
- Test: `tests/test_history.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_history.py`：
```python
from history import append_record, read_last


def test_read_last_on_missing_file_returns_empty(tmp_path):
    assert read_last(5, tmp_path / "history.jsonl") == []


def test_append_and_read_last_newest_first(tmp_path):
    p = tmp_path / "history.jsonl"
    append_record({"raw": "第一筆", "refined": "一"}, p)
    append_record({"raw": "第二筆", "refined": "二"}, p)
    records = read_last(1, p)
    assert len(records) == 1
    assert records[0]["raw"] == "第二筆"
    assert "time" in records[0]


def test_read_last_limit_larger_than_file(tmp_path):
    p = tmp_path / "history.jsonl"
    append_record({"raw": "a"}, p)
    assert len(read_last(10, p)) == 1
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_history.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'history'`）

- [ ] **Step 3: 實作 history.py**

```python
import json
from datetime import datetime
from pathlib import Path

from config import APP_DIR

HISTORY_PATH = APP_DIR / "history.jsonl"


def append_record(record, path=HISTORY_PATH):
    record = dict(record)
    record.setdefault("time", datetime.now().isoformat(timespec="seconds"))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_last(n, path=HISTORY_PATH):
    p = Path(path)
    if not p.exists():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    return list(reversed(records[-n:]))
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_history.py -v`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add history.py tests/test_history.py
git commit -m "feat: history.jsonl 追加與讀取"
```

---

### Task 5: core/stt.py（雲端轉錄）

**Files:**
- Create: `core/stt.py`
- Test: `tests/test_stt.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_stt.py`：
```python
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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_stt.py -v`
Expected: FAIL（`cannot import name 'stt'` 或 `ModuleNotFoundError`）

- [ ] **Step 3: 實作 core/stt.py**

```python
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

    data = {"model": model, "language": cfg.get("stt_language", "zh")}
    if cfg.get("stt_prompt"):
        data["prompt"] = cfg["stt_prompt"]

    audio_path = Path(audio_path)
    with open(audio_path, "rb") as f:
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (audio_path.name, f, "audio/wav")},
            data=data,
            timeout=60,
        )
    resp.raise_for_status()
    return resp.json()["text"].strip()
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_stt.py -v`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add core/stt.py tests/test_stt.py
git commit -m "feat: Groq/OpenAI Whisper 轉錄"
```

---

### Task 6: core/refiner.py（LLM 潤稿）

**Files:**
- Create: `core/refiner.py`
- Test: `tests/test_refiner.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_refiner.py`：
```python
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
    assert calls["json"]["messages"][0] == {
        "role": "system", "content": "你是潤稿助手"
    }
    assert calls["json"]["messages"][1] == {
        "role": "user", "content": "嗯 今天 天氣 很好"
    }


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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_refiner.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作 core/refiner.py**

```python
import httpx

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


def refine(text, mode_prompt, cfg):
    if not mode_prompt.strip():
        return text
    resp = httpx.post(
        GROQ_CHAT_URL,
        headers={"Authorization": f"Bearer {cfg['groq_api_key']}"},
        json={
            "model": cfg["llm_model"],
            "messages": [
                {"role": "system", "content": mode_prompt},
                {"role": "user", "content": text},
            ],
            "temperature": 0.2,
        },
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_refiner.py -v`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add core/refiner.py tests/test_refiner.py
git commit -m "feat: Groq LLM 潤稿（空 prompt 直輸）"
```

---

### Task 7: core/injector.py（文字插入）

**Files:**
- Create: `core/injector.py`
- Test: `tests/test_injector.py`

剪貼簿與鍵盤事件用依賴注入，讓核心邏輯（先存舊值→寫入→貼上→還原）可測試；真實的 pyperclip/keyboard 只在預設參數用到。

- [ ] **Step 1: 寫失敗測試**

`tests/test_injector.py`：
```python
from core.injector import inject


def test_inject_copies_pastes_and_restores():
    events = []

    def read_clip():
        return "舊內容"

    def write_clip(text):
        events.append(("copy", text))

    def paste_fn():
        events.append(("paste", None))

    inject("新文字", read_clip=read_clip, write_clip=write_clip,
           paste_fn=paste_fn, settle=0, restore_delay=0)
    assert events == [
        ("copy", "新文字"),
        ("paste", None),
        ("copy", "舊內容"),
    ]


def test_inject_skips_restore_when_old_clipboard_unreadable():
    events = []

    def read_clip():
        return None

    inject("新文字", read_clip=read_clip,
           write_clip=lambda t: events.append(("copy", t)),
           paste_fn=lambda: events.append(("paste", None)),
           settle=0, restore_delay=0)
    assert events == [("copy", "新文字"), ("paste", None)]


def test_inject_empty_text_does_nothing():
    events = []
    inject("", read_clip=lambda: "舊",
           write_clip=lambda t: events.append(t),
           paste_fn=lambda: events.append("paste"),
           settle=0, restore_delay=0)
    assert events == []
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_injector.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作 core/injector.py**

```python
import time

import keyboard
import pyperclip


def _read_clipboard():
    try:
        return pyperclip.paste()
    except Exception:
        return None


def _send_ctrl_v():
    keyboard.send("ctrl+v")


def inject(text, read_clip=None, write_clip=None, paste_fn=None,
           settle=0.05, restore_delay=0.15):
    if not text:
        return
    read_clip = read_clip or _read_clipboard
    write_clip = write_clip or pyperclip.copy
    paste_fn = paste_fn or _send_ctrl_v

    old = read_clip()
    write_clip(text)
    time.sleep(settle)
    paste_fn()
    time.sleep(restore_delay)
    if old:
        write_clip(old)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_injector.py -v`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add core/injector.py tests/test_injector.py
git commit -m "feat: 剪貼簿貼上式文字插入（含剪貼簿還原）"
```

---

### Task 8: core/recorder.py（錄音）

**Files:**
- Create: `core/recorder.py`
- Test: `tests/test_recorder.py`

純邏輯（frames→wav、過短丟棄）用單元測試；實際麥克風錄音用 `python -m core.recorder` 手動驗證。

- [ ] **Step 1: 寫失敗測試**

`tests/test_recorder.py`：
```python
import numpy as np
import soundfile as sf

from core.recorder import frames_to_wav, SAMPLE_RATE


def test_frames_to_wav_writes_file(tmp_path):
    one_sec = np.zeros((SAMPLE_RATE, 1), dtype="int16")
    path = frames_to_wav([one_sec], tmp_path / "out.wav")
    assert path is not None
    data, sr = sf.read(path, dtype="int16")
    assert sr == SAMPLE_RATE
    assert len(data) == SAMPLE_RATE


def test_frames_to_wav_too_short_returns_none(tmp_path):
    tiny = np.zeros((int(SAMPLE_RATE * 0.1), 1), dtype="int16")
    assert frames_to_wav([tiny], tmp_path / "out.wav") is None
    assert not (tmp_path / "out.wav").exists()


def test_frames_to_wav_empty_returns_none(tmp_path):
    assert frames_to_wav([], tmp_path / "out.wav") is None
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_recorder.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作 core/recorder.py**

```python
import uuid
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf

SAMPLE_RATE = 16000
MIN_SECONDS = 0.3  # 短於此視為誤觸，不送轉錄


def frames_to_wav(frames, path):
    if not frames:
        return None
    audio = np.concatenate(frames)
    if len(audio) < SAMPLE_RATE * MIN_SECONDS:
        return None
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, audio, SAMPLE_RATE, subtype="PCM_16")
    return path


class Recorder:
    def __init__(self, recordings_dir):
        self.dir = Path(recordings_dir)
        self._frames = []
        self._stream = None

    def start(self):
        if self._stream is not None:
            return
        self._frames = []
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16",
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status):
        self._frames.append(indata.copy())

    def stop(self):
        if self._stream is None:
            return None
        self._stream.stop()
        self._stream.close()
        self._stream = None
        return frames_to_wav(self._frames, self.dir / f"{uuid.uuid4()}.wav")


if __name__ == "__main__":
    # 手動麥克風測試：錄 3 秒存檔
    import time

    r = Recorder(Path(__file__).resolve().parent.parent / "recordings")
    print("開始錄音 3 秒，請說話...")
    r.start()
    time.sleep(3)
    p = r.stop()
    print("存檔：", p)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_recorder.py -v`
Expected: `3 passed`

- [ ] **Step 5: 手動麥克風驗證**

Run: `venv\Scripts\python -m core.recorder`（對麥克風說話 3 秒）
Expected: 印出 `存檔： ...recordings\<uuid>.wav`，且該 wav 用播放器聽得到剛才的聲音。若拿到 `None` 表示麥克風沒收到音，檢查 Windows 預設輸入裝置。

- [ ] **Step 6: Commit**

```bash
git add core/recorder.py tests/test_recorder.py
git commit -m "feat: sounddevice 錄音（16kHz 單聲道 wav）"
```

---

### Task 9: core/pipeline.py（編排與錯誤降級）

**Files:**
- Create: `core/pipeline.py`
- Test: `tests/test_pipeline.py`

規則（來自 spec §6）：STT 失敗重試一次，仍失敗→通知並保留音檔；潤稿失敗→降級貼原始轉錄；空 prompt→跳過潤稿；成功後寫 history、刪音檔。

- [ ] **Step 1: 寫失敗測試**

`tests/test_pipeline.py`：
```python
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


def _make_pipeline(tmp_path, store, cfg, state, stt_fn, refine_fn):
    return Pipeline(
        cfg_loader=lambda: cfg,
        mode_store=store,
        history_path=tmp_path / "history.jsonl",
        stt_fn=stt_fn,
        refine_fn=refine_fn,
        inject_fn=lambda text: state["injected"].append(text),
        notifier=lambda msg: state["notices"].append(msg),
    )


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
    assert not audio.exists()  # 成功後刪音檔
    lines = (tmp_path / "history.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[0])
    assert rec["raw"] == "嗯 今天 天氣 很好"
    assert rec["refined"] == "今天天氣很好。"
    assert rec["refined_ok"] is True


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
    rec = json.loads(
        (tmp_path / "history.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert rec["refined_ok"] is False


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
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_pipeline.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作 core/pipeline.py**

```python
from pathlib import Path

from core import injector, refiner, stt
from history import append_record


class Pipeline:
    def __init__(self, cfg_loader, mode_store, history_path,
                 stt_fn=stt.transcribe, refine_fn=refiner.refine,
                 inject_fn=injector.inject, notifier=None):
        self.cfg_loader = cfg_loader
        self.mode_store = mode_store
        self.history_path = history_path
        self.stt_fn = stt_fn
        self.refine_fn = refine_fn
        self.inject_fn = inject_fn
        self.notifier = notifier

    def _notify(self, msg):
        if self.notifier:
            self.notifier(msg)

    def process(self, audio_path):
        cfg = self.cfg_loader()
        audio_path = Path(audio_path)

        raw = None
        for attempt in range(2):  # STT 失敗重試一次
            try:
                raw = self.stt_fn(audio_path, cfg)
                break
            except Exception:
                if attempt == 1:
                    self._notify("轉錄失敗，音檔已保留於 recordings/")
                    return None

        prompt = self.mode_store.get_prompt(cfg["active_mode"])
        refined = raw
        refined_ok = True
        if prompt.strip():
            try:
                refined = self.refine_fn(raw, prompt, cfg)
            except Exception:
                refined_ok = False
                self._notify("潤稿失敗，已改貼原始轉錄")

        self.inject_fn(refined)
        append_record(
            {
                "mode": cfg["active_mode"],
                "raw": raw,
                "refined": refined,
                "refined_ok": refined_ok,
            },
            self.history_path,
        )
        audio_path.unlink(missing_ok=True)
        return refined
```

- [ ] **Step 4: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_pipeline.py -v`
Expected: `5 passed`

- [ ] **Step 5: 跑全部測試確認沒破壞**

Run: `venv\Scripts\python -m pytest tests -v`
Expected: 全部 passed

- [ ] **Step 6: Commit**

```bash
git add core/pipeline.py tests/test_pipeline.py
git commit -m "feat: 聽寫管線（重試、降級、歷史、清理）"
```

---

### Task 10: settings/server.py（設定 API）

**Files:**
- Create: `settings/server.py`
- Test: `tests/test_server.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_server.py`：
```python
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
```

- [ ] **Step 2: 建立佔位 index.html（讓靜態頁測試可過，完整頁面在 Task 11）**

`settings/web/index.html`：
```html
<!doctype html>
<meta charset="utf-8">
<title>語音工具 設定</title>
<p>設定頁建置中</p>
```

- [ ] **Step 3: 跑測試確認失敗**

Run: `venv\Scripts\python -m pytest tests/test_server.py -v`
Expected: FAIL（`cannot import name 'create_app'`）

- [ ] **Step 4: 實作 settings/server.py**

```python
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from config import load_config, save_config
from history import read_last

WEB_DIR = Path(__file__).resolve().parent / "web"


def create_app(config_path, mode_store, history_path, on_config_change=None):
    app = FastAPI()

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/config")
    def get_config():
        return load_config(config_path)

    @app.post("/api/config")
    def post_config(body: dict):
        cfg = load_config(config_path)
        cfg.update(body)
        save_config(cfg, config_path)
        if on_config_change:
            on_config_change()
        return {"ok": True}

    @app.get("/api/modes")
    def get_modes():
        return [
            {"name": name, "prompt": mode_store.get_prompt(name)}
            for name in mode_store.list_modes()
        ]

    @app.put("/api/modes/{name}")
    def put_mode(name: str, body: dict):
        mode_store.save_mode(name, body.get("prompt", ""))
        return {"ok": True}

    @app.delete("/api/modes/{name}")
    def delete_mode(name: str):
        mode_store.delete_mode(name)
        return {"ok": True}

    @app.get("/api/history")
    def get_history(limit: int = 20):
        return read_last(limit, history_path)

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
```

- [ ] **Step 5: 跑測試確認通過**

Run: `venv\Scripts\python -m pytest tests/test_server.py -v`
Expected: `5 passed`

- [ ] **Step 6: Commit**

```bash
git add settings/server.py settings/web/index.html tests/test_server.py
git commit -m "feat: 設定 API（config/modes/history，僅供本機頁面使用）"
```

---

### Task 11: settings/web/index.html（設定頁）

**Files:**
- Modify: `settings/web/index.html`（覆蓋 Task 10 的佔位頁）

- [ ] **Step 1: 寫完整設定頁**

`settings/web/index.html`（整檔覆蓋）：
```html
<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>語音工具 設定</title>
<style>
  body { font-family: "Microsoft JhengHei", sans-serif; max-width: 720px;
         margin: 2rem auto; padding: 0 1rem; color: #222; }
  h1 { font-size: 1.4rem; }
  h2 { font-size: 1.1rem; border-bottom: 1px solid #ddd; padding-bottom: .3rem;
       margin-top: 2rem; }
  label { display: block; margin: .6rem 0 .2rem; font-weight: bold; }
  input[type=text], input[type=password], select {
    width: 100%; padding: .4rem; box-sizing: border-box; }
  textarea { width: 100%; min-height: 90px; box-sizing: border-box;
             font-family: inherit; }
  button { padding: .4rem 1rem; margin-top: .5rem; cursor: pointer; }
  .mode { border: 1px solid #ddd; border-radius: 6px; padding: .8rem;
          margin: .8rem 0; }
  .mode-head { display: flex; justify-content: space-between;
               align-items: center; }
  table { width: 100%; border-collapse: collapse; font-size: .9rem; }
  td, th { border: 1px solid #ddd; padding: .4rem; vertical-align: top;
           text-align: left; }
  #status { position: fixed; top: 1rem; right: 1rem; background: #2a7;
            color: #fff; padding: .5rem 1rem; border-radius: 6px;
            display: none; }
</style>
</head>
<body>
<div id="status">已儲存</div>
<h1>語音工具 設定</h1>

<h2>API Keys（只存本機 config.json）</h2>
<label>Groq API Key</label>
<input type="password" id="groq_api_key">
<label>OpenAI API Key</label>
<input type="password" id="openai_api_key">

<h2>轉錄與潤稿</h2>
<label>STT 供應商</label>
<select id="stt_provider">
  <option value="groq">Groq（whisper-large-v3-turbo）</option>
  <option value="openai">OpenAI（whisper-1）</option>
</select>
<label>潤稿 LLM 模型（Groq）</label>
<input type="text" id="llm_model">
<label>使用中的潤稿模式</label>
<select id="active_mode"></select>

<h2>快捷鍵與錄音</h2>
<label>錄音快捷鍵（keyboard 套件鍵名，例：right alt）</label>
<input type="text" id="hotkey">
<label>錄音方式</label>
<select id="record_mode">
  <option value="hold">按住說話（放開結束）</option>
  <option value="toggle">按一下開始、再按一下結束</option>
</select>
<label><input type="checkbox" id="sounds" style="width:auto"> 提示音</label>

<button id="save">儲存設定</button>

<h2>潤稿模式</h2>
<div id="modes"></div>
<label>新增模式名稱</label>
<input type="text" id="new_mode_name" placeholder="例如：翻譯成英文">
<button id="add_mode">新增模式</button>

<h2>最近記錄</h2>
<button id="reload_history">重新整理</button>
<table id="history">
  <thead><tr><th>時間</th><th>模式</th><th>原始轉錄</th><th>潤稿後</th></tr></thead>
  <tbody></tbody>
</table>

<script>
const $ = (id) => document.getElementById(id);
const FIELDS = ["groq_api_key", "openai_api_key", "stt_provider",
                "llm_model", "hotkey", "record_mode", "active_mode"];

function flash(msg) {
  const el = $("status");
  el.textContent = msg;
  el.style.display = "block";
  setTimeout(() => { el.style.display = "none"; }, 1500);
}

async function loadConfig() {
  const cfg = await (await fetch("/api/config")).json();
  for (const f of FIELDS) if ($(f)) $(f).value = cfg[f] ?? "";
  $("sounds").checked = !!cfg.sounds;
  return cfg;
}

async function saveConfig() {
  const body = {};
  for (const f of FIELDS) body[f] = $(f).value;
  body.sounds = $("sounds").checked;
  await fetch("/api/config", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  flash("已儲存，立即生效");
}

async function loadModes() {
  const modes = await (await fetch("/api/modes")).json();
  const sel = $("active_mode");
  const current = sel.value;
  sel.innerHTML = modes.map(m => `<option>${m.name}</option>`).join("");
  if (current) sel.value = current;

  $("modes").innerHTML = "";
  for (const m of modes) {
    const div = document.createElement("div");
    div.className = "mode";
    div.innerHTML = `
      <div class="mode-head"><strong></strong>
        <span><button class="save-mode">儲存</button>
        <button class="del-mode">刪除</button></span></div>
      <textarea></textarea>`;
    div.querySelector("strong").textContent = m.name;
    div.querySelector("textarea").value = m.prompt;
    div.querySelector(".save-mode").onclick = async () => {
      await fetch(`/api/modes/${encodeURIComponent(m.name)}`, {
        method: "PUT",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({prompt: div.querySelector("textarea").value}),
      });
      flash(`模式「${m.name}」已儲存`);
    };
    div.querySelector(".del-mode").onclick = async () => {
      if (!confirm(`確定刪除模式「${m.name}」？`)) return;
      await fetch(`/api/modes/${encodeURIComponent(m.name)}`,
                  {method: "DELETE"});
      await loadModes();
    };
    $("modes").appendChild(div);
  }
}

async function loadHistory() {
  const records = await (await fetch("/api/history?limit=20")).json();
  $("history").querySelector("tbody").innerHTML = records.map(r => `
    <tr><td>${r.time ?? ""}</td><td>${r.mode ?? ""}</td>
    <td>${r.raw ?? ""}</td><td>${r.refined ?? ""}</td></tr>`).join("");
}

$("save").onclick = saveConfig;
$("add_mode").onclick = async () => {
  const name = $("new_mode_name").value.trim();
  if (!name) return;
  await fetch(`/api/modes/${encodeURIComponent(name)}`, {
    method: "PUT",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({prompt: ""}),
  });
  $("new_mode_name").value = "";
  await loadModes();
};
$("reload_history").onclick = loadHistory;

(async () => { await loadModes(); await loadConfig(); await loadHistory(); })();
</script>
</body>
</html>
```

- [ ] **Step 2: 跑 server 測試確認頁面仍可被服務**

Run: `venv\Scripts\python -m pytest tests/test_server.py -v`
Expected: `5 passed`

- [ ] **Step 3: 手動驗證**

Run: `venv\Scripts\python -m settings.server`（背景執行或另開終端）
瀏覽器開 `http://127.0.0.1:8765`，確認：
1. 三個預設模式有列出、prompt 內文正確
2. 改一個欄位按「儲存設定」→ 出現「已儲存」，重新整理後值仍在
3. 新增模式「臨時測試」→ 出現在列表與下拉選單 → 刪除成功
驗證完 Ctrl+C 停掉 server。

- [ ] **Step 4: Commit**

```bash
git add settings/web/index.html
git commit -m "feat: 設定頁（config/模式/歷史）"
```

---

### Task 12: sounds.py + hotkeys.py + tray.py（OS 接線層）

**Files:**
- Create: `sounds.py`, `hotkeys.py`, `tray.py`

此層直接綁 Windows API 與 GUI，不寫自動化測試，於 Task 13 手動煙霧驗證。

- [ ] **Step 1: 寫 sounds.py**

```python
import threading
import winsound


def _beep(freq, ms):
    threading.Thread(
        target=lambda: winsound.Beep(freq, ms), daemon=True
    ).start()


def start():
    _beep(880, 120)


def stop():
    _beep(660, 120)


def error():
    _beep(220, 300)
```

- [ ] **Step 2: 寫 hotkeys.py**

```python
import keyboard


class HotkeyController:
    """依 config 註冊錄音快捷鍵；register() 可重複呼叫（設定變更後熱套用）。"""

    def __init__(self, cfg_loader, on_start, on_stop):
        self.cfg_loader = cfg_loader
        self.on_start = on_start
        self.on_stop = on_stop
        self._recording = False
        self._hooks = []      # keyboard.unhook 用
        self._hotkeys = []    # keyboard.remove_hotkey 用

    def register(self):
        self._unregister()
        cfg = self.cfg_loader()
        key = cfg["hotkey"]
        if cfg["record_mode"] == "toggle":
            self._hotkeys.append(keyboard.add_hotkey(key, self._toggle))
        else:
            self._hooks.append(keyboard.on_press_key(key, self._press))
            self._hooks.append(keyboard.on_release_key(key, self._release))

    def _unregister(self):
        for h in self._hooks:
            try:
                keyboard.unhook(h)
            except (KeyError, ValueError):
                pass
        for h in self._hotkeys:
            try:
                keyboard.remove_hotkey(h)
            except (KeyError, ValueError):
                pass
        self._hooks = []
        self._hotkeys = []

    def _press(self, event):
        if not self._recording:  # 擋住按住不放時的鍵盤重複事件
            self._recording = True
            self.on_start()

    def _release(self, event):
        if self._recording:
            self._recording = False
            self.on_stop()

    def _toggle(self):
        if self._recording:
            self._recording = False
            self.on_stop()
        else:
            self._recording = True
            self.on_start()
```

- [ ] **Step 3: 寫 tray.py**

```python
import webbrowser

import pystray
from PIL import Image, ImageDraw


def _make_icon(color):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 56, 56), fill=color)
    return img


class TrayApp:
    def __init__(self, cfg_loader, cfg_saver, mode_store, on_quit=None):
        self.cfg_loader = cfg_loader
        self.cfg_saver = cfg_saver
        self.mode_store = mode_store
        self.on_quit = on_quit
        self.icon = pystray.Icon(
            "語音工具",
            _make_icon("gray"),
            "語音工具",
            menu=pystray.Menu(
                pystray.MenuItem("模式", pystray.Menu(self._mode_items)),
                pystray.MenuItem("開啟設定", self._open_settings),
                pystray.MenuItem("結束", self._quit),
            ),
        )

    def _mode_items(self):
        for name in self.mode_store.list_modes():
            yield pystray.MenuItem(
                name,
                self._set_mode(name),
                radio=True,
                checked=lambda item, n=name:
                    self.cfg_loader()["active_mode"] == n,
            )

    def _set_mode(self, name):
        def callback(icon, item):
            cfg = self.cfg_loader()
            cfg["active_mode"] = name
            self.cfg_saver(cfg)
        return callback

    def _open_settings(self, icon, item):
        port = self.cfg_loader()["server_port"]
        webbrowser.open(f"http://127.0.0.1:{port}")

    def _quit(self, icon, item):
        icon.stop()
        if self.on_quit:
            self.on_quit()

    def set_recording(self, recording):
        self.icon.icon = _make_icon("red" if recording else "gray")

    def notify(self, msg):
        try:
            self.icon.notify(msg, "語音工具")
        except Exception:
            pass

    def run(self):
        self.icon.run()
```

- [ ] **Step 4: 語法檢查**

Run: `venv\Scripts\python -c "import sounds, hotkeys, tray; print('ok')"`
Expected: `ok`

- [ ] **Step 5: Commit**

```bash
git add sounds.py hotkeys.py tray.py
git commit -m "feat: 提示音、全域快捷鍵、系統匣"
```

---

### Task 13: main.py 整合 + 煙霧測試 + README

**Files:**
- Create: `main.py`, `README.md`

- [ ] **Step 1: 寫 main.py**

```python
import threading

import uvicorn

import sounds
from config import APP_DIR, CONFIG_PATH, load_config, save_config
from core.pipeline import Pipeline
from core.recorder import Recorder
from history import HISTORY_PATH
from hotkeys import HotkeyController
from modes import ModeStore
from settings.server import create_app
from tray import TrayApp


def main():
    mode_store = ModeStore(APP_DIR / "modes")
    mode_store.ensure_defaults()
    recorder = Recorder(APP_DIR / "recordings")

    tray = TrayApp(cfg_loader=load_config, cfg_saver=save_config,
                   mode_store=mode_store)

    pipeline = Pipeline(
        cfg_loader=load_config,
        mode_store=mode_store,
        history_path=HISTORY_PATH,
        notifier=tray.notify,
    )

    def on_start():
        if load_config()["sounds"]:
            sounds.start()
        tray.set_recording(True)
        recorder.start()

    def on_stop():
        tray.set_recording(False)
        path = recorder.stop()
        cfg = load_config()
        if path is None:
            return  # 過短視為誤觸
        if cfg["sounds"]:
            sounds.stop()
        if not cfg["groq_api_key"] and not cfg["openai_api_key"]:
            tray.notify("尚未設定 API key，請開啟設定頁")
            tray._open_settings(None, None)
            return

        def run():
            result = pipeline.process(path)
            if result is None and cfg["sounds"]:
                sounds.error()

        threading.Thread(target=run, daemon=True).start()

    hotkey_ctl = HotkeyController(load_config, on_start, on_stop)
    hotkey_ctl.register()

    app = create_app(CONFIG_PATH, mode_store, HISTORY_PATH,
                     on_config_change=hotkey_ctl.register)
    port = load_config()["server_port"]
    threading.Thread(
        target=lambda: uvicorn.run(app, host="127.0.0.1", port=port,
                                   log_level="warning"),
        daemon=True,
    ).start()

    tray.run()  # blocks until 結束


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 跑全部自動化測試**

Run: `venv\Scripts\python -m pytest tests -v`
Expected: 全部 passed（此時應有 34 個測試：smoke 1 + config 3 + modes 5 + history 3 + stt 3 + refiner 3 + injector 3 + recorder 3 + pipeline 5 + server 5）

- [ ] **Step 3: 手動煙霧測試（需 User 配合，逐項回報結果）**

前置：請 User 在設定頁填入 Groq API key。

Run: `venv\Scripts\python main.py`

清單：
1. 系統匣出現灰色圓形圖示
2. tray「開啟設定」→ 瀏覽器開啟設定頁，填入 Groq API key 並儲存
3. 開記事本，按住 RightAlt 說「嗯，今天天氣，呃，今天天氣很好」再放開 → 記事本出現潤稿後文字（無贅字）
4. 錄音時 tray 圖示變紅，結束後變回灰
5. 先複製一段文字，做一次聽寫，再 Ctrl+V → 貼出的是原本複製的文字（剪貼簿有還原）
6. 設定頁「最近記錄」看得到剛才那筆（原始 vs 潤稿對照）
7. tray「模式」切到「直輸不潤稿」再聽寫 → 貼出原始轉錄
8. 按一下 RightAlt 立刻放開（<0.3 秒）→ 不觸發任何輸出
9. 拔掉網路（關 Wi-Fi）聽寫 → 跳「轉錄失敗」通知，`recordings/` 留有音檔；開回網路
10. tray「結束」→ 程式退出、圖示消失

任何一項失敗：停下修復，修好後重跑該項。

- [ ] **Step 4: 寫 README.md**

```markdown
# 語音工具

Windows 系統匣常駐的 AI 語音輸入工具：按住快捷鍵說話，放開後自動
轉錄（Groq/OpenAI Whisper）、LLM 潤稿（Groq），文字直接貼入游標處。

## 啟動

    venv\Scripts\python main.py

第一次使用：tray 圖示 →「開啟設定」→ 填入 Groq API key。

## 預設操作

- 按住 `RightAlt` 說話，放開後 1~3 秒文字上屏
- tray「模式」切換潤稿模式；`modes/*.md` 檔案內容就是 system prompt，
  直接編輯即可，空檔案 = 不潤稿直輸
- 設定頁：http://127.0.0.1:8765 （僅本機可連）

## 開機自啟

Win+R → `shell:startup` → 放入捷徑，目標設為：

    <專案路徑>\venv\Scripts\pythonw.exe <專案路徑>\main.py

## 測試

    venv\Scripts\python -m pytest tests -v

## 資料位置

- `config.json`：設定與 API key（已 gitignore，不入版控）
- `history.jsonl`：聽寫歷史（原始/潤稿對照）
- `recordings/`：轉錄失敗時保留的音檔
```

- [ ] **Step 5: Commit**

```bash
git add main.py README.md
git commit -m "feat: main 整合與 README（煙霧測試通過）"
```

---

## 已知風險與對策

- **`keyboard` 套件需系統權限**：若快捷鍵沒反應，用系統管理員身分開終端再跑。
- **RightAlt 在某些鍵盤配置是 AltGr**：若 hold 模式行為怪異，設定頁把快捷鍵改成其他鍵（如 `f9`）。
- **貼上目標不支援 Ctrl+V**（少數終端）：先在記事本/瀏覽器驗證，特殊目標日後再處理（YAGNI）。
- **Groq 免費層 rate limit**：錯誤處理已涵蓋（STT 重試、潤稿降級），撞牆時考慮升級或切 OpenAI。
