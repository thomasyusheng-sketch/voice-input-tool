import ctypes
import os
import sys
import threading
import time

import keyboard
import uvicorn

import sounds
from config import APP_DIR, CONFIG_PATH, load_config, save_config
from core import injector
from core.pipeline import Pipeline
from core.recorder import Recorder
from history import HISTORY_PATH
from hotkeys import HotkeyController
from modes import ModeStore
from settings.server import create_app
from tray import TrayApp


def wait_for_key_release(key, timeout=2.0, interval=0.02,
                         sleep=time.sleep, now=time.monotonic):
    """貼上前等實體快捷鍵放開，避免合成的 Ctrl+V 被實體按住的 Alt 汙染成
    Ctrl+Alt+V。無法判斷按鍵狀態（未知鍵名）時直接放行；最多等 timeout 秒。"""
    deadline = now() + timeout
    while now() < deadline:
        try:
            if not keyboard.is_pressed(key):
                return
        except Exception:
            return
        sleep(interval)


def acquire_single_instance(name="VoiceTool_Singleton_v1"):
    """用 Windows 具名 mutex 確保只有一個實例在跑。已有實例時回傳 None；
    否則回傳 handle（需在程式生命週期內保留，別讓它被 GC）。
    避免第二個實例啟動時撞埠、留下沒有設定伺服器的殭屍程序。"""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, name)
    ERROR_ALREADY_EXISTS = 183
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        return None
    return handle


def ensure_std_streams():
    """pythonw.exe 沒有主控台，sys.stdout/stderr 會是 None，導致 uvicorn 等
    函式庫呼叫 sys.stdout.isatty() 時崩潰。接到 devnull 讓它們有東西可用。"""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))


def main():
    ensure_std_streams()

    instance_lock = acquire_single_instance()
    if instance_lock is None:
        ctypes.windll.user32.MessageBoxW(
            0, "語音工具已經在執行中，請看右下角系統匣圖示。", "語音工具", 0x40
        )
        return

    mode_store = ModeStore(APP_DIR / "modes")
    mode_store.ensure_defaults()
    recorder = Recorder(APP_DIR / "recordings")

    tray = TrayApp(cfg_loader=load_config, cfg_saver=save_config,
                   mode_store=mode_store)

    def inject_after_release(text):
        wait_for_key_release(load_config()["hotkey"])
        injector.inject(text)

    pipeline = Pipeline(
        cfg_loader=load_config,
        mode_store=mode_store,
        history_path=HISTORY_PATH,
        inject_fn=inject_after_release,
        notifier=tray.notify,
    )

    def on_start():
        cfg = load_config()
        try:
            recorder.start()
        except Exception:
            tray.notify("麥克風無法啟動，請檢查輸入裝置")
            if cfg["sounds"]:
                sounds.error()
            return
        if cfg["sounds"]:
            sounds.start()
        tray.set_recording(True)

    def on_stop():
        tray.set_recording(False)
        try:
            path = recorder.stop()
        except Exception:
            tray.notify("錄音停止失敗")
            return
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

    hotkey_ctl = HotkeyController(load_config, on_start, on_stop,
                                  notifier=tray.notify)
    hotkey_ctl.register()

    app = create_app(CONFIG_PATH, mode_store, HISTORY_PATH,
                     on_config_change=hotkey_ctl.register)
    port = load_config()["server_port"]

    def run_server():
        # uvicorn 綁不上埠時會 sys.exit()（SystemExit 屬 BaseException），
        # 在 daemon 執行緒裡會靜默結束——攔下來寫 log 並通知，不再無聲失敗。
        try:
            uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        except BaseException:
            import traceback
            (APP_DIR / "server_error.log").write_text(
                traceback.format_exc(), encoding="utf-8"
            )
            tray.notify(f"設定伺服器啟動失敗（埠 {port}），詳見 server_error.log")

    threading.Thread(target=run_server, daemon=True).start()

    tray.run()  # blocks until 結束


if __name__ == "__main__":
    main()
