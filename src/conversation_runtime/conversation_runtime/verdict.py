from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

SILENT = "silent"
BACKCHANNEL = "backchannel"
INTERJECT = "interject"
ACTIONS = (SILENT, BACKCHANNEL, INTERJECT)


@dataclass(frozen=True)
class Verdict:

    action: str = SILENT
    rule: str = ""
    reason: str = ""
    raw: str = ""
    error: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def speaks(self) -> bool:
        return self.action in (BACKCHANNEL, INTERJECT)

    @property
    def takes_floor(self) -> bool:
        return self.action == INTERJECT

    def to_dict(self) -> Dict[str, Any]:
        d = {"action": self.action, "rule": self.rule, "reason": self.reason}
        if self.error:
            d["error"] = self.error
        return d


def _strip_fences(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
    if s.endswith("```"):
        s = s.rsplit("\n", 1)[0] if "\n" in s else s[:-3]
    return s.strip()


def parse_verdict(raw_text: str, *, log: Optional[Callable[[str], None]] = None,
                  require_rule: bool = True) -> Verdict:
    if not raw_text or not raw_text.strip():
        return Verdict(action=SILENT, raw=raw_text or "", error="empty response")

    cleaned = _strip_fences(raw_text)
    try:
        payload = json.loads(cleaned)
        if not isinstance(payload, dict):
            raise ValueError("response must be a JSON object")

        action = str(payload.get("action", SILENT)).strip().lower()
        if action not in ACTIONS:
            raise ValueError(f"unknown action {action!r}")

        rule = str(payload.get("rule", "") or "").strip()
        reason = str(payload.get("reason", "") or "").strip()

        missing = (not reason) or (require_rule and not rule)
        if action == INTERJECT and missing:
            if log:
                log(f"[verdict] unjustified interject, demoting to silent: {cleaned!r}")
            return Verdict(action=SILENT, rule=rule, reason=reason, raw=raw_text,
                           error="interject missing rule or reason")

        return Verdict(action=action, rule=rule, reason=reason, raw=raw_text)

    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        if log:
            log(f"[verdict] parse failed ({exc}); raw={cleaned[:200]!r}")
        return Verdict(action=SILENT, raw=raw_text, error=str(exc))


def normalize_words(text: str) -> list:
    s = (text or "").lower()
    for ch in ("’", "ʼ", "`", "´"):
        s = s.replace(ch, "'")
    return [w for w in "".join(c if (c.isalpha() or c == "'") else " "
                               for c in s).split() if w]


def looks_hallucinated(text: str, *, expect_latin: bool = True,
                       min_latin_ratio: float = 0.5) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    if not expect_latin:
        return False
    letters = [c for c in s if c.isalpha()]
    if not letters:
        return True
    latin = sum(1 for c in letters if c.isascii())
    return (latin / len(letters)) < min_latin_ratio


def is_own_voice(text: str, recent_assistant_text: str, *,
                 short_max_words: int = 3, threshold: float = 0.7,
                 mode: str = "ngram", ngram_n: int = 3) -> bool:
    recent_words = normalize_words(recent_assistant_text)
    recent = " ".join(recent_words)
    if not recent:
        return False
    words = normalize_words(text)
    if not words:
        return False
    if len(words) <= short_max_words:
        return all(w in recent for w in words)
    if mode == "bag":
        frac = sum(1 for w in words if w in recent) / len(words)
        return frac > threshold
    hay = " " + recent + " "
    for i in range(len(words) - ngram_n + 1):
        if " " + " ".join(words[i:i + ngram_n]) + " " in hay:
            return True
    return False


def looks_like_echo(live: str, recent_assistant_text: str, *, threshold: float = 0.7) -> bool:
    words = [w for w in "".join(c.lower() if c.isalpha() or c == "'" else " "
                                for c in str(live)).split() if w]
    if len(words) < 4:
        return False
    assistant = str(recent_assistant_text or "").lower()
    if not assistant:
        return False
    hits = sum(1 for w in words if w in assistant)
    return (hits / len(words)) > threshold
