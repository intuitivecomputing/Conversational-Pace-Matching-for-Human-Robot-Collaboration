from __future__ import annotations

import threading


class PcmRingBuffer:

    def __init__(self, max_bytes: int = 24000 * 2 * 30) -> None:
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._max = int(max_bytes)
        self._dropped = 0
        self._generation = 0


    def write(self, data: bytes) -> None:
        if not data:
            return
        with self._lock:
            self._append_locked(data)

    def write_if_generation(self, data: bytes, generation: int) -> bool:
        if not data:
            return False
        with self._lock:
            if generation != self._generation:
                return False
            self._append_locked(data)
            return True

    def _append_locked(self, data: bytes) -> None:
        self._buf.extend(data)
        if len(self._buf) > self._max:
            excess = len(self._buf) - self._max
            del self._buf[:excess]
            self._dropped += excess


    def read(self, n: int) -> bytes:
        if n <= 0:
            return b""
        with self._lock:
            take = min(n, len(self._buf))
            if not take:
                return b""
            out = bytes(self._buf[:take])
            del self._buf[:take]
            return out

    def read_padded(self, n: int) -> bytes:
        out = self.read(n)
        if len(out) < n:
            out += b"\x00" * (n - len(out))
        return out


    def flush(self) -> int:
        with self._lock:
            n = len(self._buf)
            self._buf.clear()
            self._generation += 1
            return n


    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)

    @property
    def generation(self) -> int:
        with self._lock:
            return self._generation

    @property
    def dropped_bytes(self) -> int:
        with self._lock:
            return self._dropped

    def seconds_queued(self, rate: int, sample_width: int = 2, channels: int = 1) -> float:
        with self._lock:
            return len(self._buf) / float(rate * sample_width * channels)
