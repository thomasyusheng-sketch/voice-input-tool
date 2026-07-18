import webbrowser

import pystray
from PIL import Image, ImageDraw


def _make_icon(color):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 56, 56), fill=color)
    return img


class TrayApp:
    def __init__(self, cfg_loader, cfg_saver, mode_store, on_quit=None):
        self.cfg_loader = cfg_loader
        self.cfg_saver = cfg_saver
        self.mode_store = mode_store
        self.on_quit = on_quit
        self.icon = pystray.Icon(
            "語音工具",
            _make_icon("gray"),
            "語音工具",
            menu=pystray.Menu(
                pystray.MenuItem("模式", pystray.Menu(self._mode_items)),
                pystray.MenuItem("開啟設定", self._open_settings),
                pystray.MenuItem("結束", self._quit),
            ),
        )

    def _mode_items(self):
        for name in self.mode_store.list_modes():
            yield pystray.MenuItem(
                name,
                self._set_mode(name),
                radio=True,
                checked=lambda item, n=name:
                    self.cfg_loader()["active_mode"] == n,
            )

    def _set_mode(self, name):
        def callback(icon, item):
            cfg = self.cfg_loader()
            cfg["active_mode"] = name
            self.cfg_saver(cfg)
        return callback

    def _open_settings(self, icon, item):
        port = self.cfg_loader()["server_port"]
        webbrowser.open(f"http://127.0.0.1:{port}")

    def _quit(self, icon, item):
        icon.stop()
        if self.on_quit:
            self.on_quit()

    def set_recording(self, recording):
        self.icon.icon = _make_icon("red" if recording else "gray")

    def notify(self, msg):
        try:
            self.icon.notify(msg, "語音工具")
        except Exception:
            pass

    def run(self):
        self.icon.run()
