from __future__ import annotations

import re
from typing import List


def norm_words(text: str) -> List[str]:
    return [w for w in (re.sub(r"[^\w']", "", t).lower()
                        for t in text.split()) if w]


def overlap_words(prev: List[str], new: List[str]) -> int:
    for k in range(min(len(prev), len(new)), 2, -1):
        if prev[-k:] == new[:k]:
            return k
    return 0


def compress_stutters(words: List[str]) -> List[str]:
    out = list(words)
    changed = True
    while changed:
        changed = False
        for n in (3, 2, 1):
            i = 0
            while i + 2 * n <= len(out):
                if out[i:i + n] == out[i + n:i + 2 * n]:
                    del out[i + n:i + 2 * n]
                    changed = True
                else:
                    i += 1
    return out


def compress_stutter_indices(words: List[str]) -> List[int]:
    keep = list(range(len(words)))
    changed = True
    while changed:
        changed = False
        for n in (3, 2, 1):
            i = 0
            while i + 2 * n <= len(keep):
                a = [words[k] for k in keep[i:i + n]]
                b = [words[k] for k in keep[i + n:i + 2 * n]]
                if a == b:
                    del keep[i + n:i + 2 * n]
                    changed = True
                else:
                    i += 1
    return keep


def strip_overlap(prev_text: str, new_text: str) -> str:
    k = overlap_words(norm_words(prev_text), norm_words(new_text))
    if k == 0:
        return new_text
    toks = new_text.split()
    consumed = i = 0
    while i < len(toks) and consumed < k:
        if re.sub(r"[^\w']", "", toks[i]):
            consumed += 1
        i += 1
    return " ".join(toks[i:])
