# AI 語音輸入工具 設計文件（兼交接紀錄）

- 日期：2026-07-10
- 狀態：設計已經 User 逐段核可，待書面審查後進入 writing-plans
- 專案目錄：專案根目錄（本文件位於 `docs/superpowers/specs/`）

## 1. 背景與目標

打造一個常駐 Windows 系統匣的語音輸入工具：按住快捷鍵說話，放開後自動
轉錄並潤稿，文字直接進入游標所在的任何應用程式。設計目標（依優先序）：

1. **潤稿完全可控**：自己寫 prompt、分場合多組潤稿模式
2. **深度整合自己的工作流**：日後可串 Obsidian、Claude Code 等
3. **成本可控**：使用自己的 API key，用多少付多少

定位：**自用 Windows 工具**，不做產品。不需多平台、計費、帳號系統。

### 設計原則

- **只做聽寫這件事**：不蒐集前景視窗、不讀取游標周圍文字，送出的只有你的錄音
- **模式即檔案**：潤稿行為由 `modes/*.md` 的內容決定，改檔即改行為，不必動程式
- **資料留在本機**：API key、歷史記錄、暫存音檔一律不離開這台機器

## 2. 確定的需求（User 逐題確認）

| 決策點 | 結論 |
|--------|------|
| 定位 | 自用工具 |
| 架構 | **全雲端**（不用本地模型；直接呼叫自己選定的 API 供應商） |
| STT | Groq `whisper-large-v3-turbo` ↔ OpenAI `whisper-1`，設定頁可切換 |
| 潤稿 LLM | Groq，預設 `llama-3.3-70b-versatile`，模型可在設定頁選 |
| 技術棧 | **Python** |
| 常駐形式 | 系統匣（tray） |
| 設定介面 | 瀏覽器開本地網頁（FastAPI，僅綁 127.0.0.1） |
| API key | 只存本地 `config.json` |
| v1 功能 | 核心聽寫 + 多組潤稿模式 + 網頁設定頁 + 歷史記錄（jsonl） |
| 主要語言 | zh-TW |

## 3. 架構

```
語音工具/
├── main.py            # 進入點：啟動 tray + hotkey 監聽 + 設定伺服器
├── core/
│   ├── recorder.py    # 錄音（sounddevice，16kHz 單聲道）
│   ├── stt.py         # 雲端轉錄（Groq / OpenAI Whisper，可切換）
│   ├── refiner.py     # LLM 潤稿（Groq，依當前模式套用 prompt）
│   └── injector.py    # 文字插入（剪貼簿 + 模擬 Ctrl+V，事後還原剪貼簿）
├── settings/
│   ├── server.py      # FastAPI 本地伺服器（僅綁 127.0.0.1:8765）
│   └── web/           # 設定頁面（單頁 HTML + 原生 JS，無打包工具）
├── modes/             # 潤稿模式：一個 .md 檔 = 一個模式，內容即 system prompt
│   ├── 預設.md
│   ├── 直輸不潤稿.md
│   └── 書面正式.md
├── config.json        # API keys、快捷鍵、模式選擇（只存本地）
├── history.jsonl      # 每筆聽寫記錄（原始轉錄、潤稿後、模式、時間）
└── recordings/        # 暫存音檔（STT 成功後刪除；失敗保留）
```

**關鍵設計決定**：潤稿模式 = `modes/` 資料夾裡的 Markdown 檔，檔案內容就是 system prompt。加模式＝加檔案，調邏輯＝改字。這是「潤稿完全可控」的最直接實現。

## 4. 核心資料流

```
按住 RightAlt（可設定；註：實作後預設改為 F9，原因見 README 已知限制）
  → 提示音 + tray 圖示變紅，開始錄音
放開 RightAlt
  → 停止錄音，音檔先落地 recordings/
  → 送 STT（Groq whisper-large-v3-turbo）取得原始轉錄
  → 原始轉錄 + 當前模式 prompt 送 Groq LLM 潤稿
  → 結果經剪貼簿貼到游標處，還原原剪貼簿內容
  → 記錄追加寫入 history.jsonl；音檔刪除
```

- 錄音方式預設**按住說話**（push-to-talk），設定頁可改「按一下開始／再按一下結束」
- 模式切換：tray 選單或設定頁
- 延遲目標：10 秒語音全程 1.5~2.5 秒上屏（Groq 為業界最快推論）

## 5. 設定網頁介面

- Tray 選單「設定」→ 預設瀏覽器開 `http://127.0.0.1:8765`
- 僅綁 127.0.0.1，外部無法連入；API key 不出本機
- 設定項目：
  - API keys（Groq、OpenAI）→ 存 `config.json`
  - STT 供應商與 LLM 模型切換
  - 快捷鍵、錄音方式（按住 ↔ 切換）
  - 潤稿模式管理：列出／線上編輯 prompt／新增／刪除（等同編輯 .md）
  - 歷史記錄檢視：最近 N 筆原始 vs 潤稿對照，一鍵複製
- 儲存立即生效（快捷鍵重註冊、模式重載），免重啟

## 6. 錯誤處理

原則：**說過的話永遠不能丟**。

- 錄音先落地存檔，STT 成功才刪；網路失敗音檔保留 + tray 通知
- STT 失敗自動重試一次，仍失敗播錯誤音 + 通知
- **LLM 潤稿失敗 → 降級直接貼原始轉錄**，通知標示未潤稿
- API key 未設定 → 自動開設定頁
- 錯誤寫本地 log，設定頁可查看

## 7. 測試策略

- **pytest 單元測試**：模式載入、config 讀寫、pipeline 編排（STT/LLM 一律 mock，不打真 API）
- **手動煙霧清單**：記事本聽寫上屏、剪貼簿還原、history.jsonl 記錄、錯誤降級路徑
- 錄音／文字插入等 OS 綁定部分以手動驗證為主

## 8. 交接備註（若換 session 接手）

- 流程依 superpowers:brainstorming skill 進行，下一步是 **User 審查本文件 → 呼叫 superpowers:writing-plans 寫實作計畫**，之後才動工
- User 要求：遇 usage limit 先更新本節交接紀錄
- 開發環境：Windows 11、主語言 zh-TW、以一般 USB／藍牙麥克風測試
- git 已初始化，baseline commit 為本設計文件（3beebc1）
