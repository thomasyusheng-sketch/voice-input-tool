import keyboard


class HotkeyController:
    """依 config 註冊錄音快捷鍵；register() 可重複呼叫（設定變更後熱套用）。
    register() 為原子操作：先綁定新快捷鍵，成功才拆掉舊的；
    失敗則保留舊設定並通知，避免落入沒有任何可用快捷鍵的狀態。
    """

    def __init__(self, cfg_loader, on_start, on_stop, notifier=None):
        self.cfg_loader = cfg_loader
        self.on_start = on_start
        self.on_stop = on_stop
        self.notifier = notifier
        self._recording = False
        self._hooks = []      # keyboard.unhook 用
        self._hotkeys = []    # keyboard.remove_hotkey 用

    def register(self):
        cfg = self.cfg_loader()
        key = cfg["hotkey"]
        new_hooks = []
        new_hotkeys = []
        try:
            if cfg["record_mode"] == "toggle":
                new_hotkeys.append(keyboard.add_hotkey(key, self._toggle))
            else:
                new_hooks.append(keyboard.on_press_key(key, self._press))
                new_hooks.append(keyboard.on_release_key(key, self._release))
        except Exception:
            self._safe_unhook(new_hooks, new_hotkeys)
            if self.notifier:
                self.notifier(f"快捷鍵「{key}」註冊失敗，仍使用舊設定")
            return False
        self._unregister()  # 新的已綁好，才拆舊的
        self._hooks = new_hooks
        self._hotkeys = new_hotkeys
        return True

    @staticmethod
    def _safe_unhook(hooks, hotkeys_):
        for h in hooks:
            try:
                keyboard.unhook(h)
            except (KeyError, ValueError):
                pass
        for h in hotkeys_:
            try:
                keyboard.remove_hotkey(h)
            except (KeyError, ValueError):
                pass

    def _unregister(self):
        self._safe_unhook(self._hooks, self._hotkeys)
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
