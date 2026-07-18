import uuid
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf

SAMPLE_RATE = 16000
MIN_SECONDS = 0.3  # 短於此視為誤觸，不送轉錄
SILENCE_RMS = 100  # 低於此視為靜音/雜訊，不送轉錄（真人說話 RMS 通常 >200）
                   # 避免 Whisper 對著靜音幻覺出「字幕視聴…」之類的訓練資料殘留


def frames_to_wav(frames, path):
    if not frames:
        return None
    audio = np.concatenate(frames)
    if len(audio) < SAMPLE_RATE * MIN_SECONDS:
        return None
    if np.sqrt(np.mean(audio.astype("float64") ** 2)) < SILENCE_RMS:
        return None
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, audio, SAMPLE_RATE, subtype="PCM_16")
    return path


class Recorder:
    def __init__(self, recordings_dir):
        self.dir = Path(recordings_dir)
        self._frames = []
        self._stream = None

    def start(self):
        if self._stream is not None:
            return
        self._frames = []
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16",
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status):
        self._frames.append(indata.copy())

    def stop(self):
        if self._stream is None:
            return None
        self._stream.stop()
        self._stream.close()
        self._stream = None
        return frames_to_wav(self._frames, self.dir / f"{uuid.uuid4()}.wav")


if __name__ == "__main__":
    # 手動麥克風測試：錄 3 秒存檔
    import time

    r = Recorder(Path(__file__).resolve().parent.parent / "recordings")
    print("開始錄音 3 秒，請說話...")
    r.start()
    time.sleep(3)
    p = r.stop()
    print("存檔：", p)
