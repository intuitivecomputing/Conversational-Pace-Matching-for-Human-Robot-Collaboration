import pytest

from pace_matching.pace_metrics import (OneMinuteWindow, Utterance,
                                         count_info_words, is_substantive,
                                         lexical_density, tokenize)


def test_tokenize_drops_punctuation_and_annotations():
    assert tokenize("I don't know ((laughs)), [REDACTED - City] okay.") == \
        ["I", "do", "n't", "know", "okay"]


def test_cardinal_numbers_are_information_bearing():
    toks = tokenize("we need 3 of them")
    assert count_info_words(toks) == 2


def test_auxiliaries_fillers_and_lone_acknowledgement():
    assert count_info_words(tokenize("um it is")) == 0
    assert count_info_words(tokenize("Nice.")) == 0
    assert count_info_words(tokenize("yeah that is a nice mirror")) == 2


def test_smoothed_density():
    text = "we need 3 of them"
    toks = tokenize(text)
    info = count_info_words(toks)
    assert lexical_density(text) == pytest.approx((info + 1.32) / (len(toks) + 3))
    assert lexical_density("((laughs))") is None


@pytest.mark.parametrize("text,ok", [
    ("yeah", False), ("mm-hm", False), ("so, um", False),
    ("yeah okay sure", False), ("I think so", True),
    ("let's take the mirror first", True),
])
def test_substantive(text, ok):
    assert is_substantive(text) is ok


def test_window_aggregation_and_expiry():
    w = OneMinuteWindow(60.0)
    w.add(Utterance(t_end=0.0, text="a", words=10, density=0.4, speech_s=4.0))
    w.add(Utterance(t_end=30.0, text="b", words=20, density=0.6, speech_s=6.0))
    w.add(Utterance(t_end=40.0, text="c", words=6, density=0.5, speech_s=None))
    e = w.estimate(50.0)
    assert e["rate_wpm"] == pytest.approx(60 * 30 / 10.0)
    assert e["length_words"] == pytest.approx(36 / 3)
    assert e["density"] == pytest.approx((4 + 12 + 3) / 36)
    e = w.estimate(65.0)
    assert e["n_utts"] == 2
    assert e["rate_wpm"] == pytest.approx(60 * 20 / 6.0)
    e = w.estimate(200.0)
    assert e["rate_wpm"] is None and e["length_words"] is None \
        and e["density"] is None
