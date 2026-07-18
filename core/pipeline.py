from pathlib import Path

from core import injector, refiner, stt
from history import append_record


class Pipeline:
    def __init__(self, cfg_loader, mode_store, history_path,
                 stt_fn=stt.transcribe, refine_fn=refiner.refine,
                 inject_fn=injector.inject, notifier=None):
        self.cfg_loader = cfg_loader
        self.mode_store = mode_store
        self.history_path = history_path
        self.stt_fn = stt_fn
        self.refine_fn = refine_fn
        self.inject_fn = inject_fn
        self.notifier = notifier

    def _notify(self, msg):
        if self.notifier:
            self.notifier(msg)

    def process(self, audio_path):
        cfg = self.cfg_loader()
        mode_lang = self.mode_store.get_lang(cfg["active_mode"])
        if mode_lang:
            cfg = dict(cfg)
            cfg["stt_language"] = mode_lang
        audio_path = Path(audio_path)

        raw = None
        for attempt in range(2):  # STT 失敗重試一次
            try:
                raw = self.stt_fn(audio_path, cfg)
                break
            except Exception:
                if attempt == 1:
                    self._notify("轉錄失敗，音檔已保留於 recordings/")
                    return None

        if not raw.strip():  # 錄到靜音：不打 LLM、不貼空白
            self._notify("沒有聽到內容")
            audio_path.unlink(missing_ok=True)
            return None

        prompt = self.mode_store.get_prompt(cfg["active_mode"])
        refined = raw
        refined_ok = True
        if prompt.strip():
            try:
                refined = self.refine_fn(raw, prompt, cfg)
            except Exception:
                refined_ok = False
                self._notify("潤稿失敗，已改貼原始轉錄")

        injected_ok = True
        try:
            self.inject_fn(refined)
        except Exception:
            injected_ok = False
            self._notify("貼上失敗，剪貼簿可能被其他程式佔用")

        try:
            append_record(
                {
                    "mode": cfg["active_mode"],
                    "raw": raw,
                    "refined": refined,
                    "refined_ok": refined_ok,
                    "injected_ok": injected_ok,
                },
                self.history_path,
            )
            audio_path.unlink(missing_ok=True)
        except Exception:
            self._notify("寫入歷史記錄失敗")

        return refined if injected_ok else None
