from unittest.mock import patch

import numpy as np
import soundfile as sf

from core.recorder import Recorder, frames_to_wav, SAMPLE_RATE


def test_frames_to_wav_writes_file(tmp_path):
    one_sec = np.full((SAMPLE_RATE, 1), 500, dtype="int16")  # RMS 500，非靜音
    path = frames_to_wav([one_sec], tmp_path / "out.wav")
    assert path is not None
    data, sr = sf.read(path, dtype="int16")
    assert sr == SAMPLE_RATE
    assert len(data) == SAMPLE_RATE


def test_frames_to_wav_too_short_returns_none(tmp_path):
    tiny = np.full((int(SAMPLE_RATE * 0.1), 1), 500, dtype="int16")
    assert frames_to_wav([tiny], tmp_path / "out.wav") is None
    assert not (tmp_path / "out.wav").exists()


def test_frames_to_wav_silence_returns_none(tmp_path):
    # 一秒的近靜音（RMS 遠低於門檻）→ 不寫檔、不送轉錄
    quiet = np.full((SAMPLE_RATE, 1), 10, dtype="int16")
    assert frames_to_wav([quiet], tmp_path / "out.wav") is None
    assert not (tmp_path / "out.wav").exists()


def test_frames_to_wav_empty_returns_none(tmp_path):
    assert frames_to_wav([], tmp_path / "out.wav") is None


def test_stop_without_start_returns_none(tmp_path):
    assert Recorder(tmp_path).stop() is None


def test_start_twice_opens_only_one_stream(tmp_path):
    with patch("core.recorder.sd.InputStream") as fake_stream:
        r = Recorder(tmp_path)
        r.start()
        r.start()
    assert fake_stream.call_count == 1


def test_callback_copies_buffer_instead_of_aliasing(tmp_path):
    r = Recorder(tmp_path)
    buf = np.ones((4, 1), dtype="int16")
    r._callback(buf, len(buf), None, None)
    buf[:] = 7
    assert r._frames[0].tolist() == [[1], [1], [1], [1]]
