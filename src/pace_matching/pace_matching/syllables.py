from __future__ import annotations

import re

_VOWELS = "aeiouy"


def count_word(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        digits = re.sub(r"[^0-9]", "", word)
        return max(1, len(digits)) if digits else 0
    groups = len(re.findall(rf"[{_VOWELS}]+", w))
    if w.endswith("e") and not w.endswith(("le", "ee", "ye")) and groups > 1:
        groups -= 1
    if w.endswith("ed") and groups > 1 and not w.endswith(("ted", "ded")):
        groups -= 1
    return max(1, groups)


def count_syllables(text: str) -> int:
    return sum(count_word(w) for w in text.split())


def count_speech_units(text: str) -> float:
    strong = len(re.findall(r"[.?!]+", text))
    weak = len(re.findall(r"[,;:]|—|–|\s-\s", text))
    return count_syllables(text) + 2.0 * strong + 1.0 * weak
