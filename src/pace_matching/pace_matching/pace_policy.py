from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class MeasureParams:
    name: str
    base: float
    reference: float
    alpha: float
    deadband: float
    vmin: Optional[float] = None
    vmax: Optional[float] = None

    def raw_target(self, user_value: float) -> float:
        return self.base + self.alpha * (user_value - self.reference)

    def clamp(self, value: float) -> float:
        if self.vmin is not None:
            value = max(self.vmin, value)
        if self.vmax is not None:
            value = min(self.vmax, value)
        return value


RATE = MeasureParams("rate_wpm", base=161.9, reference=172.1, alpha=0.941,
                     deadband=8.6, vmin=80.0, vmax=300.0)
LENGTH = MeasureParams("length_words", base=32.0, reference=15.0, alpha=1.472,
                       deadband=5.0, vmin=8.0, vmax=300.0)
DENSITY = MeasureParams("density", base=0.49, reference=0.51, alpha=0.961,
                        deadband=0.05)

PAPER_PARAMS: Dict[str, MeasureParams] = {
    "rate_wpm": RATE, "length_words": LENGTH, "density": DENSITY}


class MeasureController:

    def __init__(self, params: MeasureParams) -> None:
        self.p = params
        self.applied: float = params.clamp(params.base)

    def update(self, user_value: Optional[float]) -> bool:
        if user_value is None:
            return False
        raw = self.p.raw_target(float(user_value))
        if abs(raw - self.applied) < self.p.deadband:
            return False
        new = self.p.clamp(raw)
        changed = new != self.applied
        self.applied = new
        return changed


class PacePolicy:

    def __init__(self, params: Optional[Dict[str, MeasureParams]] = None) -> None:
        params = params or PAPER_PARAMS
        self.ctrl = {k: MeasureController(v) for k, v in params.items()}

    def update(self, user_state: Dict[str, Optional[float]]) -> Dict[str, bool]:
        return {k: c.update(user_state.get(k)) for k, c in self.ctrl.items()}

    def targets(self) -> Dict[str, float]:
        return {k: c.applied for k, c in self.ctrl.items()}


def tts_multiplier(target_wpm: float, words: int, speech_units: float,
                   voice_units_per_s: float, *, lo: float = 0.25,
                   hi: float = 4.0) -> float:
    if words <= 0 or speech_units <= 0 or voice_units_per_s <= 0:
        return 1.0
    m = target_wpm * speech_units / (words * 60.0 * voice_units_per_s)
    return max(lo, min(hi, m))
