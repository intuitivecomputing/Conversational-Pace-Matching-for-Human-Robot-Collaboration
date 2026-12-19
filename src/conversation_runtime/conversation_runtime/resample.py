from __future__ import annotations

import numpy as np

MIC_RATE = 16000
API_RATE = 24000


def _design_lowpass(cutoff_ratio: float, half_taps: int = 24) -> np.ndarray:
    n = np.arange(-half_taps, half_taps + 1, dtype=np.float64)
    sinc = 2.0 * cutoff_ratio * np.sinc(2.0 * cutoff_ratio * n)
    return (sinc * np.hamming(n.size)).astype(np.float64)


class Resampler:

    def __init__(self, up: int, down: int, half_taps: int = 24) -> None:
        if up < 1 or down < 1:
            raise ValueError("up and down must be >= 1")
        self.up = up
        self.down = down
        self._taps = _design_lowpass(0.5 / max(up, down) * 0.92, half_taps) * up
        self._tail = np.zeros(self._taps.size - 1, dtype=np.float64)
        self._phase = 0

    def reset(self) -> None:
        self._tail[:] = 0.0
        self._phase = 0

    def process(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float64).ravel()
        if x.size == 0:
            return np.zeros(0, dtype=np.float32)

        if self.up > 1:
            up = np.zeros(x.size * self.up, dtype=np.float64)
            up[:: self.up] = x
        else:
            up = x

        buf = np.concatenate((self._tail, up))
        y = np.convolve(buf, self._taps, mode="valid")
        self._tail = buf[-(self._taps.size - 1):] if self._taps.size > 1 else buf[:0]

        out = y[self._phase::self.down]
        next_index = self._phase + out.size * self.down
        self._phase = max(0, next_index - y.size)
        return out.astype(np.float32)


def mic_to_api() -> Resampler:
    return Resampler(up=3, down=2)


def api_to_mic() -> Resampler:
    return Resampler(up=2, down=3)


def float_to_pcm16(x: np.ndarray) -> bytes:
    x = np.clip(np.asarray(x, dtype=np.float32), -1.0, 1.0)
    return (x * 32767.0).astype("<i2").tobytes()


def pcm16_to_float(raw: bytes) -> np.ndarray:
    if len(raw) % 2:
        raw = raw[:-1]
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32767.0


def mono_to_stereo_pcm16(raw: bytes) -> bytes:
    mono = np.frombuffer(raw[: len(raw) - (len(raw) % 2)], dtype="<i2")
    return np.repeat(mono, 2).tobytes()
