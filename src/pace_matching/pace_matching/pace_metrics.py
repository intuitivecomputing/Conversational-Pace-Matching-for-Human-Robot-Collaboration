from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional

PRIOR_MASS, PRIOR_TOTAL = 1.32, 3.0

ANNOTATION_RE = re.compile(r"\(\([^)]*\)\)|\[[^\]]*\]")
WORDY_RE = re.compile(r"[A-Za-z0-9]")
CONTENT_TAGS = ("NN", "VB", "JJ", "RB")

AUXILIARIES = {
    "be", "am", "is", "are", "was", "were", "been", "being", "'s", "'re", "'m",
    "have", "has", "had", "'ve", "'d", "do", "does", "did", "doing",
    "will", "'ll", "would", "can", "could", "shall", "should", "may", "might",
    "must", "ca", "wo",
}
FILLERS = {
    "okay", "ok", "kay", "mkay", "yeah", "yea", "yep", "yup",
    "uh", "uh-huh", "uhhuh", "huh", "eh", "um", "umm", "erm", "ehm", "er",
    "ah", "aha", "oh", "ooh", "hm", "hmm", "mm", "mmm", "mm-hmm", "mmhmm", "mhm",
    "nah", "nope", "hey", "wow", "oops", "ugh", "aye",
    "til", "s", "m", "d", "re",
}
ACKNOWLEDGEMENTS = {
    "alright", "right", "cool", "nice", "good", "great", "sure", "well",
    "definitely", "fine",
}
DISCOURSE = {"so", "and", "but", "like", "yes", "no"}

MIN_UTTERANCE_WORDS = 3

_NLTK_READY = False


def _nltk():
    global _NLTK_READY
    import nltk
    if not _NLTK_READY:
        for res, path in (("punkt", "tokenizers/punkt"),
                          ("punkt_tab", "tokenizers/punkt_tab"),
                          ("averaged_perceptron_tagger",
                           "taggers/averaged_perceptron_tagger"),
                          ("averaged_perceptron_tagger_eng",
                           "taggers/averaged_perceptron_tagger_eng")):
            try:
                nltk.data.find(path)
            except LookupError:
                try:
                    nltk.download(res, quiet=True)
                except Exception:
                    pass
        _NLTK_READY = True
    return nltk


def tokenize(text: str) -> List[str]:
    nltk = _nltk()
    stripped = ANNOTATION_RE.sub(" ", text or "")
    return [t for t in nltk.word_tokenize(stripped) if WORDY_RE.search(t)]


def count_info_words(tokens: List[str]) -> int:
    if len(tokens) == 1 and tokens[0].lower() in ACKNOWLEDGEMENTS:
        return 0
    n = 0
    for word, tag in _nltk().pos_tag(tokens):
        low = word.lower()
        if low in FILLERS or low in AUXILIARIES:
            continue
        if tag[:2] in CONTENT_TAGS or tag == "CD":
            n += 1
    return n


def lexical_density(text: str) -> Optional[float]:
    tokens = tokenize(text)
    if not tokens:
        return None
    info = count_info_words(tokens)
    return (info + PRIOR_MASS) / (len(tokens) + PRIOR_TOTAL)


def word_count(text: str) -> int:
    return len((text or "").split())


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9'\-]", "", word.lower())


def is_substantive(text: str) -> bool:
    words = [w for w in (_norm(t) for t in (text or "").split()) if w]
    if len(words) < MIN_UTTERANCE_WORDS:
        return False
    return any(w not in FILLERS and w not in ACKNOWLEDGEMENTS
               and w not in DISCOURSE for w in words)


@dataclass
class Utterance:
    t_end: float
    text: str
    words: int
    density: Optional[float]
    speech_s: Optional[float]


class OneMinuteWindow:

    def __init__(self, window_s: float = 60.0) -> None:
        self.window_s = float(window_s)
        self._utts: Deque[Utterance] = deque()

    def add(self, utt: Utterance) -> None:
        self._utts.append(utt)

    def _prune(self, now: float) -> List[Utterance]:
        cutoff = now - self.window_s
        while self._utts and self._utts[0].t_end < cutoff:
            self._utts.popleft()
        return list(self._utts)

    def estimate(self, now: float) -> Dict[str, Optional[float]]:
        utts = self._prune(now)
        timed = [u for u in utts if u.speech_s and u.speech_s > 0]
        speech = sum(u.speech_s for u in timed)
        rate = (60.0 * sum(u.words for u in timed) / speech) if speech > 0 else None
        length = (sum(u.words for u in utts) / len(utts)) if utts else None
        dens = [u for u in utts if u.density is not None and u.words > 0]
        dw = sum(u.words for u in dens)
        density = (sum(u.density * u.words for u in dens) / dw) if dw else None
        return {"rate_wpm": rate, "length_words": length, "density": density,
                "n_utts": len(utts), "n_words": sum(u.words for u in utts),
                "speech_s": round(speech, 3)}
