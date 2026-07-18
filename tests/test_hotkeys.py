import hotkeys


class FakeKeyboard:
    """記錄綁定/解除呼叫的假 keyboard；可設定在某方法拋錯以測試原子回滾。"""

    def __init__(self):
        self.fail = set()      # 內含方法名時該方法拋 ValueError
        self.unhooked = []
        self.removed = []
        self._id = 0

    def _next(self, kind):
        self._id += 1
        return (kind, self._id)

    def on_press_key(self, key, cb):
        if "on_press_key" in self.fail:
            raise ValueError("bad key")
        return self._next("press")

    def on_release_key(self, key, cb):
        if "on_release_key" in self.fail:
            raise ValueError("bad key")
        return self._next("release")

    def add_hotkey(self, key, cb):
        if "add_hotkey" in self.fail:
            raise ValueError("bad key")
        return self._next("hotkey")

    def unhook(self, h):
        self.unhooked.append(h)

    def remove_hotkey(self, h):
        self.removed.append(h)


def _controller(monkeypatch, cfg, notices=None):
    fake = FakeKeyboard()
    monkeypatch.setattr(hotkeys, "keyboard", fake)
    state = {"start": 0, "stop": 0}
    ctl = hotkeys.HotkeyController(
        cfg_loader=lambda: cfg,
        on_start=lambda: state.__setitem__("start", state["start"] + 1),
        on_stop=lambda: state.__setitem__("stop", state["stop"] + 1),
        notifier=(notices.append if notices is not None else None),
    )
    return ctl, fake, state


def test_register_hold_mode_binds_press_and_release(monkeypatch):
    cfg = {"hotkey": "right alt", "record_mode": "hold"}
    ctl, fake, _ = _controller(monkeypatch, cfg)
    assert ctl.register() is True
    assert len(ctl._hooks) == 2
    assert ctl._hotkeys == []


def test_register_toggle_mode_binds_one_hotkey(monkeypatch):
    cfg = {"hotkey": "f9", "record_mode": "toggle"}
    ctl, fake, _ = _controller(monkeypatch, cfg)
    assert ctl.register() is True
    assert len(ctl._hotkeys) == 1
    assert ctl._hooks == []


def test_hold_press_release_fires_callbacks_once_each(monkeypatch):
    cfg = {"hotkey": "right alt", "record_mode": "hold"}
    ctl, fake, state = _controller(monkeypatch, cfg)
    ctl.register()
    ctl._press(None)
    ctl._press(None)  # 按住不放的重複事件，不應再次觸發
    assert state["start"] == 1
    ctl._release(None)
    assert state["stop"] == 1
    ctl._press(None)  # 放開後再按，重新開始
    assert state["start"] == 2


def test_reregister_tears_down_old_hooks(monkeypatch):
    cfg = {"hotkey": "right alt", "record_mode": "hold"}
    ctl, fake, _ = _controller(monkeypatch, cfg)
    ctl.register()
    ctl.register()  # 第二次註冊應先解除前兩個 hook
    assert len(fake.unhooked) == 2
    assert len(ctl._hooks) == 2  # 新的仍在


def test_failed_register_keeps_old_and_notifies(monkeypatch):
    cfg = {"hotkey": "right alt", "record_mode": "hold"}
    notices = []
    ctl, fake, state = _controller(monkeypatch, cfg, notices=notices)
    assert ctl.register() is True
    old_hooks = list(ctl._hooks)

    fake.fail.add("on_press_key")  # 下次綁定失敗
    assert ctl.register() is False
    assert ctl._hooks == old_hooks  # 舊的沒被拆
    assert fake.unhooked == []      # 沒有解除任何舊 hook
    assert len(notices) == 1        # 有通知使用者

    # 舊快捷鍵仍能運作
    ctl._press(None)
    assert state["start"] == 1
