# voice-input-tool（語音工具）

> A Windows tray app for AI voice typing: hold a hotkey, speak, release — your
> words are transcribed, polished by an LLM, and typed straight into whatever
> app has focus.

## What & Why

Speaking is faster than typing, but raw transcription is full of filler words
and false starts. This tool closes that gap: it records while you hold a key,
transcribes the audio, runs the result through an LLM that cleans it up, and
types the finished text wherever your cursor is.

Every "polish mode" is just a markdown file whose contents are the system
prompt — edit the file, change the behaviour. An empty mode file means raw
transcription with no rewriting at all. You supply your own API key, so you
control which provider sees your audio and what it costs.

Built for zh-TW dictation first, but any Whisper-supported language works via
per-mode `lang:` metadata.

## Features

- **Hold-to-talk** global hotkey (default `F9`), text lands at the cursor
- **Swappable polish modes** — `modes/*.md`, each file's content is its prompt
- **Pluggable STT** — Groq or OpenAI Whisper, switchable in settings
- **Local web settings page** (FastAPI, bound to `127.0.0.1` only)
- **File transcription** — upload audio (≤24MB) and get a transcript
- **History log** of raw vs. polished text (`history.jsonl`, local only)
- 82 pytest tests; STT/LLM calls are mocked, no live API needed to run them

## Quick Start

```bash
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python main.py
```

Then open the tray icon → settings → paste your Groq API key (or copy
`config.example.json` to `config.json` and fill it in). Hold `F9` and talk.

## Structure

| Path | Purpose |
|------|---------|
| `main.py` | Entry point: tray + hotkey listener + settings server |
| `core/recorder.py` | Audio capture (sounddevice, 16 kHz mono, silence gate) |
| `core/stt.py` | Cloud transcription (Groq / OpenAI Whisper) |
| `core/refiner.py` | LLM polishing using the active mode's prompt |
| `core/injector.py` | Text insertion (clipboard + Ctrl+V, clipboard restored) |
| `core/pipeline.py` | Orchestration and error degradation |
| `settings/server.py` | FastAPI settings API + file transcription |
| `settings/web/index.html` | Settings page UI |
| `modes/*.md` | Polish modes — filename is the mode, content is the prompt |
| `docs/superpowers/` | Design spec, implementation plans, progress log |

## Privacy

Audio and text go to the STT/LLM provider **you** configure, using **your** key.
Nothing goes anywhere else. `config.json` (your key), `history.jsonl`, and
`recordings/` stay on your machine and are gitignored. This tool does not
collect surrounding window or cursor context.

---

# 繁體中文說明

Windows 系統匣常駐的 AI 語音輸入工具：按住快捷鍵說話，放開後自動
轉錄（Groq / OpenAI Whisper）、由 Groq LLM 依當前模式潤稿，文字直接
貼入游標所在處。

## 安裝

    python -m venv venv
    venv\Scripts\pip install -r requirements.txt

首次執行前，複製 `config.example.json` 為 `config.json` 並填入 Groq API
key（或先啟動，再從設定頁填）。

## 啟動

雙擊桌面的「**語音工具**」捷徑即可（不會留終端機視窗）。若捷徑不見了，
雙擊專案裡的 `建立桌面捷徑.bat` 重建。

也可從終端機啟動：

    venv\Scripts\python main.py

（背景常駐請用 `venv\Scripts\pythonw.exe main.py`，見「開機自啟」。）

第一次使用：系統匣圖示 →「開啟設定」→ 填入 Groq API key。

## 預設操作

- 按住 `F9` 說話，放開後約 1~3 秒文字上屏（快捷鍵可在設定頁改）
- 系統匣「模式」切換潤稿模式
- `modes/*.md` 檔案內容就是該模式的 system prompt，直接編輯即可；
  空檔案 = 不潤稿，直接輸出原始轉錄
- 設定頁：http://127.0.0.1:8765 （僅本機可連，API key 只存在本機）

## 潤稿模式

`modes/` 資料夾每個 `.md` 檔是一個模式，檔名是模式名、內容是 prompt。
預設附四個：

- `預設`：整理成通順書面中文、刪贅字、修正改口
- `直輸不潤稿`：空 prompt，原始轉錄直接上屏
- `英文逐字稿`：切到此模式講英文，輸出英文逐字稿（不潤稿）
- `書面正式`：改寫成正式 Email／文件語氣

**模式可指定轉錄語言**：模式檔第一行寫 `lang: en`（或其他 ISO 語言碼），
該模式的聽寫就用那個語言轉錄；不寫 = 中文。第一行之後才是潤稿 prompt。

## 檔案轉錄

設定頁的「檔案轉錄」區塊可上傳語音檔（wav / mp3 / m4a / ogg / flac /
webm，**單檔上限 24MB**，約 25 分鐘的 m4a），選擇語言後轉出逐字稿，
可一鍵複製，並寫入歷史記錄。只轉錄不潤稿；超過 24MB 請先切短或壓縮。

## 開機自啟

`Win+R` → `shell:startup` → 放入一個捷徑，目標設為：

    <專案路徑>\venv\Scripts\pythonw.exe <專案路徑>\main.py

（用 `pythonw.exe` 才不會留一個黑色終端機視窗。）

## 測試

    venv\Scripts\python -m pytest tests -v

## 資料位置（皆在專案資料夾，不上雲）

- `config.json`：設定與 API key（已 gitignore）
- `history.jsonl`：聽寫歷史（原始／潤稿對照，設定頁可查看）
- `recordings/`：僅在轉錄失敗時保留的音檔，成功即刪

## 已知限制

- **剪貼簿圖片會被覆蓋**：聽寫用「複製→貼上→還原剪貼簿」的方式插入
  文字。若貼上前剪貼簿裡是圖片（非文字），還原會失敗——因為讀不回也
  存不回非文字內容，你的圖片會被聽寫文字取代。純文字剪貼簿不受影響。
- **`config.json` 若損毀無法開啟**：設定寫入不是原子操作，若在寫入
  當下斷電／強制關機，`config.json` 可能半寫入而讓程式起不來。刪掉
  `config.json` 即可回到預設值（API key 需重填）。
- **修飾鍵（Alt / Ctrl / Shift）不適合當快捷鍵**：`keyboard` 套件裡
  左右修飾鍵共用同一個基礎掃描碼（例如 left/right alt 都含掃描碼 56），
  所以設 `right alt` 會連 `left alt` 也觸發；`right alt` 在部分鍵盤還是
  AltGr，貼上時殘留的修飾鍵會讓 Ctrl+V 變成 Ctrl+Alt+V 而貼不上。預設
  用 `F9`（獨立掃描碼）就沒這些問題，建議快捷鍵挑功能鍵或其他非修飾鍵。
- **對著靜音會被忽略**：低於音量門檻（RMS 100）的錄音視為沒說話、不送
  轉錄，避免 Whisper 對靜音幻覺出無關文字（例如日文「字幕視聴…」）。
  若你講話很小聲卻常被忽略，可調低 `core/recorder.py` 的 `SILENCE_RMS`。
- **潤稿延遲**：轉錄與潤稿都走雲端 API，各自逾時上限 60 秒；轉錄失敗會
  重試一次，所以最壞情況約 3 分鐘（轉錄逾時重試＋潤稿）才回饋。網路
  不穩時可切到「直輸不潤稿」關閉潤稿以省一段延遲。
