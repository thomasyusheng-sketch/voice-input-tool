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
