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
