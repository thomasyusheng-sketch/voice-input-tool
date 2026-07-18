# 執行進度與交接紀錄

## 2026-07-18 增量：英文轉錄 + 檔案轉錄（計畫：plans/2026-07-18-en-and-file-transcribe.md）

| 任務 | 狀態 |
|------|------|
| E1 模式語言 metadata（lang: en）+ STT 語言規則 | ✅ f33f670 + 0be321a（BOM 修復） |
| E2 檔案上傳轉錄 API + 設定頁 UI | ✅ 3840db8 + 修復（threadpool、歷史失敗不犧牲結果） |
| E3 文件 + User 手動驗證 | ✅ User 實測 4 項全過（2026-07-18）；另修設定頁 no-cache（f9b5f6f） |

審查後決定：`lang: auto` 手寫模式檔可用（power-user rope，不擋）；檔案轉錄不潤稿、不切檔（>24MB 拒絕）。測試 82。

> 本檔在每次 usage limit 中斷或 session 交接時更新。最後更新：2026-07-10（Task 12 已完成，待品質審查）
>
> **測試現況：61 passed。**（計畫原本預期 34；審查一路補測試：history 6、stt 4、refiner 5、injector 4、recorder 6、pipeline 8、server 14、hotkeys 5、config 3、modes 5、smoke 1。Task 13 Step 2 的「34 個測試」數字早已過時。Task 13 不新增自動化測試，收尾仍應是 61 passed。）

## 目前狀態

- 分支：`feat/voice-input-tool`（不要在 master 上動工）
- 設計文件：`docs/superpowers/specs/2026-07-10-voice-input-tool-design.md`
- 實作計畫：`docs/superpowers/plans/2026-07-10-voice-input-tool.md`（13 個任務，含完整程式碼，無佔位符）
- 執行方式：**superpowers:subagent-driven-development**
  - 每個任務：派 implementer subagent（sonnet）→ spec 合規審查 → 程式碼品質審查 → 標記完成
  - implementer 一律**貼上完整任務原文**；reviewer 可以叫它自己讀計畫檔的對應段落
  - 任務間不停下來問 User，連續執行到全部完成

## 任務進度

| # | 任務 | 狀態 |
|---|------|------|
| 1 | 專案骨架與依賴 | ✅ 998b5ed |
| 2 | config.py | ✅ e025da9 |
| 3 | modes.py | ✅ 622df0a |
| 4 | history.py | ✅ febbe2d，品質審查發現 2 個真 bug，修復中 |
| 5 | core/stt.py | ✅ e9a81f0 + cf3244f（補 stt_prompt 覆蓋） |
| 6 | core/refiner.py | ✅ cf9a44a + 637eb39（transcript 標籤護欄） |
| 7 | core/injector.py | ✅ 16fda04（+ 補測試中） |
| 8 | core/recorder.py | ✅ 59c23ef + 9b998ac（補 Recorder 覆蓋） |
| 9 | core/pipeline.py | ✅ ffef181（修正已納入）；spec 審查過，**品質審查尚未跑** |
| 10 | settings/server.py | ✅ a0b8764 + 冒號繞過修復（進行中）；路由用 {name:path} |
| 11 | settings/web/index.html | ✅ 08af21d + 84909cc（轉義、初始隔離） |
| 12 | sounds / hotkeys / tray | ✅ 3cdfc92（原子 register + 5 測試）；審查通過 |
| 13 | main.py 整合 + README | ✅ fd92c0e（程式碼＋4 測試，65 passed）；最終整合審查通過。**互動式語音煙霧測試待 User 配合**（需 User 自己在設定頁填 Groq API key——輸入金鑰是 Claude 禁止動作）。 |

## 煙霧測試後的強化項（happy path 確認後再做，勿在測試前動以免破壞系統匣）

來自 Task 13 最終整合審查（fd92c0e），皆為需特殊前置才觸發、不影響第一次 happy-path 測試：

1. **開機 register 失敗的通知會遺失（Important）**：`main.py` 在 `tray.run()` 之前呼叫 `hotkey_ctl.register()`，此時 `tray.notify`/`icon.notify` 因 icon 視窗尚未建立而是靜默 no-op（已實測）。若 config.json 內已存有非空但無效的快捷鍵（server 只擋空字串），開機會靜默沒有任何快捷鍵。修法：改用 pystray 的 `icon.run(setup=...)`，在 setup callback 內（圖示已可見後）才 `register()` 並啟動 uvicorn 執行緒。需改 `tray.run()` 加 `setup` 參數。**此改動無法無頭驗證**（改錯系統匣不出現），務必配合 User 重跑確認圖示仍出現。
2. **連續聽寫的剪貼簿 race（Important）**：`pipeline.process` 每次錄音開一條 daemon thread，兩次聽寫的 `injector.inject` 可能並行，交錯破壞「還原舊剪貼簿」。修法：`injector.inject` 加 module-level `threading.Lock()`（比照 `history.append_record`）。另 `wait_for_key_release` 的 2 秒逾時在長延遲時可能不夠，導致貼上仍撞到實體按住的鍵 → Ctrl+Alt+V。可考慮拉長逾時或序列化處理。
3. **README 延遲數字**：已修正為約 3 分鐘（原寫 2 分鐘，漏算 STT 重試＋潤稿）。
4. （Minor，可不改）`sounds.stop()` 在「未設定 API key」bail 之前就播了；純提示音順序，不影響功能。

## 計畫修正（審查後決定，計畫檔本身未改，以此處為準）

**Task 4（已派工修復）**
- `append_record` 加 `threading.Lock()`：Windows 文字模式 append 非原子，兩條執行緒同時寫會產生無法解析的行（實測 600 次 append 壞 50 行）。壞一行後 `read_last` 永久拋 `JSONDecodeError`。
- `read_last(n)` 當 `n <= 0` 回傳 `[]`：`records[-0:]` 等於整份清單，`?limit=0` 會吐出全部歷史。
- `read_last` 跳過無法解析的行（斷電/當機留下的殘行）。

**Task 10（實作時要一併做）**
- `PUT/DELETE /api/modes/{name}`：`name` 來自 URL，`ModeStore` 直接把它接進路徑（實測 `../x` 會寫到 modes/ 外面）。在 server 邊界擋掉含 `/`、`\`、`..` 的名字，回 400。
- `DELETE /api/modes/{name}`：若 `name` 等於 `config.json` 的 `active_mode`，拒絕刪除並回 400。否則刪掉後每次聽寫都會靜默變成「不潤稿直輸」（因為 `get_prompt` 對不存在的模式回 `""`，與「直輸不潤稿」無法區分）。

**Task 6（已完成）**
- `refiner.py` 加 `GUARD` 常數接在 system prompt 後面，逐字稿包在 `<transcript></transcript>` 裡。避免口述內容（例如信裡剛好有「請把這段改寫成三點式」）被模型當成指令執行。護欄放在程式碼不放 `modes/*.md`，使用者自訂模式自動繼承。

**Task 9（實作時必做）**
- `Pipeline.process` 必須把 `self.inject_fn(refined)` 包進 `try/except`，比照 `refine_fn`。理由：`pyperclip.copy` 在剪貼簿被別的程式鎖住時（剪貼簿管理員、Win+V、RDP）會拋例外，而 `append_record` 與 `audio_path.unlink()` 都在 `inject_fn` 之後。目前計畫的程式碼會讓例外一路穿出背景執行緒 → 用 `pythonw.exe` 跑時 traceback 無處可去 → 使用者看到的是：沒文字、沒通知、沒錯誤音、沒歷史記錄。這是整條 pipeline 唯一完全無訊號的失敗路徑。修法：catch → `self._notify("貼上失敗，文字已存入歷史記錄")` → 仍寫 history（加 `injected_ok: False`）→ 仍刪音檔（STT 已成功，音檔沒用了）。

**Task 13（實作時必做，來自 Task 8 審查）**
- `main.py` 的 `on_start()` 必須把 `recorder.start()` 包進 `try/except`，失敗時 `tray.notify()` + 錯誤音。理由：麥克風被拔掉／被佔用／取樣率不支援時 `sd.InputStream()` 會拋 `PortAudioError`，而 `keyboard` 套件的 hook dispatcher（`venv\Lib\site-packages\keyboard\_generic.py:19-26`）用 `try/except Exception: traceback.print_exc()` 吞掉所有 handler 例外——用 `pythonw.exe` 跑時 traceback 無處可去。使用者看到的：圖示閃紅轉灰、沒聲音、沒文字、沒通知，**和「按太快被丟棄」完全無法區分**。
- 同理 `on_stop()` 的 `recorder.stop()` 也要包（磁碟滿時 `frames_to_wav` 會拋）。

**Task 12（實作時必做，來自 Task 10 審查）**
- `HotkeyController.register()` 要做成「原子」：先嘗試綁定新快捷鍵，成功了才 `_unregister()` 舊的。目前計畫的順序是先 unregister 再 register，若新快捷鍵綁定失敗（例如使用者填了 `notarealkey` 這種合法非空但 keyboard 套件不認得的字），會落到「舊的已解除、新的沒綁上」的死快捷鍵狀態。server 端只擋了「空字串」，非空但無效的鍵名擋不掉。
- register 失敗時要透過 tray.notify 告知使用者（server 的 `on_config_change` 已用 try/except 包住吞掉例外，所以 server 不會 500，但也因此使用者不會知道快捷鍵沒生效——真正的回報責任在 Task 12）。

**Task 12/13（實作時必做）**
- `keyboard.send("ctrl+v")` 不會清除實體按住的修飾鍵（已核對 `venv\Lib\site-packages\keyboard\__init__.py` 原始碼）。連續聽寫時：第一段還在跑 API，使用者已按住 RightAlt 講第二段 → 貼上時目標程式收到 **Ctrl+Alt+V**。多數程式靜默無反應，Excel/LibreOffice 會跳「選擇性貼上」。
- **不要**在 `injector` 裡用 `keyboard.release()` 清修飾鍵：那個合成的 keyup 會觸發我們自己的 `on_release_key` hook，把第二段錄音提早切斷。
- 正確修法在 `main.py`：貼上前先等實體快捷鍵放開（`keyboard.is_pressed(cfg["hotkey"])` 輪詢，設上限逾時）。toggle 模式不受影響。

**Task 13**
- README 加：`config.json` 若損毀（`save_config` 非原子寫入，寫到一半斷電）程式會開不起來，刪掉該檔即可回到預設值。
- README 加已知限制：聽寫會覆蓋剪貼簿中的**非文字內容**（圖片）。原因是 `pyperclip.paste()` 遇到圖片時回傳空字串而非拋例外（已核對 pyperclip 原始碼），所以 `_read_clipboard` 的 except 分支不會觸發，`if old:` 判定為假而跳過還原；且 pyperclip 本來也存不回圖片。無解，只能告知。
- 煙霧測試觀察項目（非阻擋）：
  - 模型是否會把 `<transcript>` 標籤原樣吐回貼到游標處。若出現，再在 `refine()` 加 2 行 strip。
  - `timeout=60` × pipeline 重試一次 = 最壞 120 秒無任何回饋（tray 圖示已變回灰色）。刻意不縮短 timeout：toggle 模式可能錄很長一段，砍短會誤殺正常聽寫。
  - `restore_delay=0.15` 在慢的目標程式（VS Code、Slack、Discord 等 Electron app）可能不夠 → 貼出的是**舊剪貼簿內容**而非聽寫文字。若發生，調大該值。

## 環境事實（subagent 必須知道）

- Windows 11、PowerShell 為主；路徑含空格與中文，**一律加引號**
- Python 直接用 `venv\Scripts\python`（3.11.9），不要 activate
- 測試：從專案根目錄跑 `venv\Scripts\python -m pytest tests -v`
- 寫檔一律 UTF-8，用 Write 工具而非 shell heredoc
- 根目錄 `conftest.py` 已把專案根塞進 `sys.path`，測試才能 `from config import ...`

## 已做的判斷（勿重複討論）

- **`modes/` 刻意不列入 .gitignore**：模式 .md 就是 User 調校過的 prompt，納入版控才有演進歷史可回溯。私有 repo，無外洩風險。
- `config.json`、`history.jsonl`、`recordings/` 已在 .gitignore（金鑰、資料、暫存）
- 不用 git worktree：Windows 中文路徑下容易出狀況，改用一般分支

## 尚未定案 / 需 User 配合

- Task 13 手動煙霧測試需要 User 提供 Groq API key 才能實跑
