from core import injector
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
    inject("", read_clip=lambda: events.append("read") or "舊",
           write_clip=lambda t: events.append(t),
           paste_fn=lambda: events.append("paste"),
           settle=0, restore_delay=0)
    assert events == []


def test_inject_sleeps_settle_then_restore_delay(monkeypatch):
    events = []
    monkeypatch.setattr(
        injector.time, "sleep", lambda s: events.append(("sleep", s))
    )
    inject("新文字",
           read_clip=lambda: "舊內容",
           write_clip=lambda t: events.append(("copy", t)),
           paste_fn=lambda: events.append(("paste", None)),
           settle=0.05, restore_delay=0.15)
    assert events == [
        ("copy", "新文字"),
        ("sleep", 0.05),
        ("paste", None),
        ("sleep", 0.15),
        ("copy", "舊內容"),
    ]
