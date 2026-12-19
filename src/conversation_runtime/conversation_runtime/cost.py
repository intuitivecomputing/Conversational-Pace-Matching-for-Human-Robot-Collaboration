from __future__ import annotations

import threading
from typing import Any, Dict, Optional

PRICES_RETRIEVED = "2026-08-04"

PRICES: Dict[str, float] = {
    "rt_audio_in": 32.00,
    "rt_audio_in_cached": 0.40,
    "rt_audio_out": 64.00,
    "rt_text_in": 4.00,
    "rt_text_in_cached": 0.40,
    "rt_text_out": 16.00,
    "mini_text_in": 0.40,
    "mini_text_in_cached": 0.10,
    "mini_text_out": 1.60,
    "tts_text_in": 0.60,
    "tts_audio_out": 12.00,
    "google_tts_per_1M_chars": 16.00,
    "transcribe_per_min": 0.003,
    "google_stt_per_min": 0.016,
}

TTS_TOKENS_PER_SECOND = 20.0


class CostAccumulator:

    def __init__(self, *, prices: Optional[Dict[str, float]] = None) -> None:
        self._prices = dict(prices or PRICES)
        self._lock = threading.Lock()
        self._usd: Dict[str, float] = {}
        self._units: Dict[str, float] = {}
        self._calls: Dict[str, int] = {}
        self._derived: set = set()


    def _add(self, item: str, usd: float, units: float = 0.0,
             derived: bool = False) -> None:
        if usd <= 0 and units <= 0:
            return
        with self._lock:
            self._usd[item] = self._usd.get(item, 0.0) + usd
            self._units[item] = self._units.get(item, 0.0) + units
            self._calls[item] = self._calls.get(item, 0) + 1
            if derived:
                self._derived.add(item)

    @staticmethod
    def _num(d: Any, *keys: str) -> float:
        cur = d
        for k in keys:
            if cur is None:
                return 0.0
            cur = cur.get(k) if isinstance(cur, dict) else getattr(cur, k, None)
        return float(cur) if isinstance(cur, (int, float)) else 0.0


    def add_realtime(self, usage: Any) -> None:
        if not usage:
            return
        audio_in = self._num(usage, "input_token_details", "audio_tokens")
        text_in = self._num(usage, "input_token_details", "text_tokens")
        cached = self._num(usage, "input_token_details", "cached_tokens")
        audio_out = self._num(usage, "output_token_details", "audio_tokens")
        text_out = self._num(usage, "output_token_details", "text_tokens")

        fresh_text = max(0.0, text_in - cached)

        p = self._prices
        self._add("realtime_audio_in", audio_in / 1e6 * p["rt_audio_in"], audio_in)
        self._add("realtime_text_in", fresh_text / 1e6 * p["rt_text_in"], fresh_text)
        self._add("realtime_cached_in", cached / 1e6 * p["rt_text_in_cached"], cached)
        self._add("realtime_audio_out", audio_out / 1e6 * p["rt_audio_out"], audio_out)
        self._add("realtime_text_out", text_out / 1e6 * p["rt_text_out"], text_out)

    def add_chat(self, usage: Any, *, item: str = "chat") -> None:
        if not usage:
            return
        pin = self._num(usage, "prompt_tokens")
        pout = self._num(usage, "completion_tokens")
        cached = self._num(usage, "prompt_tokens_details", "cached_tokens")
        fresh = max(0.0, pin - cached)

        p = self._prices
        self._add(f"{item}_in", fresh / 1e6 * p["mini_text_in"], fresh)
        self._add(f"{item}_cached", cached / 1e6 * p["mini_text_in_cached"], cached)
        self._add(f"{item}_out", pout / 1e6 * p["mini_text_out"], pout)

    def add_google_stt(self, seconds: float, *, derived: bool = False) -> None:
        if seconds <= 0:
            return
        self._add("google_stt", seconds / 60.0 * self._prices["google_stt_per_min"],
                  seconds, derived=derived)

    def add_transcription_minutes(self, seconds: float, *, derived: bool = True) -> None:
        if seconds <= 0:
            return
        self._add("transcription", seconds / 60.0 * self._prices["transcribe_per_min"],
                  seconds, derived=derived)


    def add_tts_audio(self, seconds: float, *, text_chars: int = 0) -> None:
        if seconds <= 0:
            return
        tokens = seconds * TTS_TOKENS_PER_SECOND
        usd = tokens / 1e6 * self._prices["tts_audio_out"]
        if text_chars:
            usd += (text_chars / 4.0) / 1e6 * self._prices["tts_text_in"]
        self._add("tts_audio_out", usd, tokens, derived=True)


    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            items = {}
            for name, usd in sorted(self._usd.items()):
                items[name] = {
                    "usd": round(usd, 6),
                    "units": round(self._units.get(name, 0.0), 1),
                    "events": self._calls.get(name, 0),
                    "source": "derived" if name in self._derived else "billed",
                }
            total = sum(self._usd.values())
            derived_total = sum(v for k, v in self._usd.items() if k in self._derived)
            return {
                "total_usd": round(total, 4),
                "billed_usd": round(total - derived_total, 4),
                "derived_usd": round(derived_total, 4),
                "prices_retrieved": PRICES_RETRIEVED,
                "items": items,
            }

    @property
    def total_usd(self) -> float:
        with self._lock:
            return sum(self._usd.values())

    def summary_line(self) -> str:
        s = self.snapshot()
        parts = " ".join(f"{k}={v['usd']:.4f}" for k, v in s["items"].items() if v["usd"])
        return (f"session cost ${s['total_usd']:.4f} "
                f"(billed ${s['billed_usd']:.4f}, derived ${s['derived_usd']:.4f}) {parts}")
