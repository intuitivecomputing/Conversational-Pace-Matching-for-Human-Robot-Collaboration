from __future__ import annotations

import threading
from typing import Dict, List, Optional

BACKCHANNELS: List[str] = ["mm-hm", "right", "okay", "got it"]
OPENERS: List[str] = ["Wait—", "Hold on—", "Actually—", "Hmm—"]


class InterjectionCache:

    def __init__(self, streamer, *, instructions: str = "", speed: float = 1.0) -> None:
        self._streamer = streamer
        self._instructions = instructions
        self._speed = speed
        self._lock = threading.Lock()
        self._audio: Dict[str, bytes] = {}
        self._bc_index = 0
        self._op_index = 0
        self.failures: List[str] = []


    def warm(self, phrases: Optional[List[str]] = None,
             log=None, workers: int = 8) -> int:
        from concurrent.futures import ThreadPoolExecutor

        todo = list(phrases) if phrases is not None else (BACKCHANNELS + OPENERS)
        if not todo:
            return 0

        def render(phrase: str):
            return phrase, self._streamer.synthesize(
                phrase, instructions=self._instructions, speed=self._speed)

        done = 0
        with ThreadPoolExecutor(max_workers=min(workers, len(todo))) as pool:
            for future in [pool.submit(render, p) for p in todo]:
                try:
                    phrase, pcm = future.result()
                except Exception as exc:
                    if log:
                        log(f"[cache] render failed: {exc}")
                    continue
                if pcm:
                    with self._lock:
                        self._audio[phrase] = pcm
                    done += 1
                else:
                    self.failures.append(phrase)

        self.failures.extend(p for p in todo if p not in self._audio
                             and p not in self.failures)
        if log:
            secs = sum(len(v) for v in self._audio.values()) / 2 / 24000
            log(f"[cache] {done}/{len(todo)} phrases ready ({secs:.1f}s of audio)")
        return done


    def get(self, phrase: str) -> Optional[bytes]:
        with self._lock:
            return self._audio.get(phrase)

    def backchannel(self) -> Optional[tuple]:
        return self._rotate(BACKCHANNELS, "_bc_index")

    def opener(self) -> Optional[tuple]:
        return self._rotate(OPENERS, "_op_index")

    def _rotate(self, pool: List[str], attr: str) -> Optional[tuple]:
        with self._lock:
            available = [p for p in pool if p in self._audio]
            if not available:
                return None
            i = getattr(self, attr) % len(available)
            setattr(self, attr, i + 1)
            phrase = available[i]
            return phrase, self._audio[phrase]

    @property
    def ready(self) -> bool:
        with self._lock:
            return bool(self._audio)

    def __len__(self) -> int:
        with self._lock:
            return len(self._audio)
