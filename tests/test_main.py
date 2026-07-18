import ctypes
import os

import main


def test_single_instance_guard_blocks_second_acquire():
    name = "VoiceTool_test_" + str(os.getpid())
    h1 = main.acquire_single_instance(name)
    assert h1 is not None  # 第一個取得成功
    h2 = main.acquire_single_instance(name)
    assert h2 is None  # 同名 mutex 已存在，第二個被擋
    ctypes.windll.kernel32.CloseHandle(h1)  # 釋放，不留給其他測試


class FakeKeyboard:
    def __init__(self, sequence):
        self._seq = list(sequence)  # 每次 is_pressed 依序回傳的布林值
        self.calls = 0

    def is_pressed(self, key):
        self.calls += 1
        return self._seq.pop(0) if self._seq else False


def test_wait_returns_immediately_when_not_pressed(monkeypatch):
    monkeypatch.setattr(main, "keyboard", FakeKeyboard([False]))
    slept = []
    main.wait_for_key_release("right alt", sleep=lambda s: slept.append(s))
    assert slept == []  # 一開始就沒按著，完全不睡


def test_wait_polls_until_released(monkeypatch):
    fake = FakeKeyboard([True, True, False])
    monkeypatch.setattr(main, "keyboard", fake)
    slept = []
    main.wait_for_key_release("right alt", sleep=lambda s: slept.append(s))
    assert len(slept) == 2  # 睡兩次後看到放開
    assert fake.calls == 3


def test_wait_times_out_if_never_released(monkeypatch):
    fake = FakeKeyboard([True] * 1000)
    monkeypatch.setattr(main, "keyboard", fake)
    clock = {"t": 0.0}
    main.wait_for_key_release(
        "right alt", timeout=0.1,
        sleep=lambda s: clock.__setitem__("t", clock["t"] + s),
        now=lambda: clock["t"],
    )
    assert fake.calls <= 6  # ~0.1/0.02 次後逾時放行，不會無限等


def test_wait_proceeds_when_key_state_unknown(monkeypatch):
    class Boom:
        def is_pressed(self, key):
            raise ValueError("unknown key name")

    monkeypatch.setattr(main, "keyboard", Boom())
    slept = []
    main.wait_for_key_release("weird key", sleep=lambda s: slept.append(s))
    assert slept == []  # 無法判斷時立刻放行，不卡住
