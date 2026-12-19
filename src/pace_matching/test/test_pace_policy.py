import pytest

from pace_matching.pace_policy import (DENSITY, LENGTH, PAPER_PARAMS, RATE,
                                        MeasureController, PacePolicy,
                                        tts_multiplier)


def test_table_b2_parameters():
    assert (RATE.base, RATE.reference, RATE.alpha, RATE.deadband,
            RATE.vmin, RATE.vmax) == (161.9, 172.1, 0.941, 8.6, 80.0, 300.0)
    assert (LENGTH.base, LENGTH.reference, LENGTH.alpha, LENGTH.deadband,
            LENGTH.vmin, LENGTH.vmax) == (32.0, 15.0, 1.472, 5.0, 8.0, 300.0)
    assert (DENSITY.base, DENSITY.reference, DENSITY.alpha,
            DENSITY.deadband) == (0.49, 0.51, 0.961, 0.05)
    assert DENSITY.vmin is None and DENSITY.vmax is None


@pytest.mark.parametrize("p", list(PAPER_PARAMS.values()))
def test_user_at_reference_gives_base(p):
    assert p.raw_target(p.reference) == pytest.approx(p.base)


def test_linear_rule():
    assert RATE.raw_target(200.0) == pytest.approx(161.9 + 0.941 * 27.9)
    assert LENGTH.raw_target(25.0) == pytest.approx(32 + 1.472 * 10)
    assert DENSITY.raw_target(0.40) == pytest.approx(0.49 - 0.961 * 0.11)


def test_starts_at_base_and_holds_without_estimate():
    c = MeasureController(RATE)
    assert c.applied == 161.9
    assert c.update(None) is False and c.applied == 161.9


def test_deadband():
    c = MeasureController(RATE)
    assert c.update(172.1 + 9) is False and c.applied == 161.9
    assert c.update(172.1 + 10) is True
    assert c.applied == pytest.approx(161.9 + 9.41)


def test_clamp_rate_and_length_not_density():
    c = MeasureController(RATE)
    c.update(500.0)
    assert c.applied == 300.0
    c.update(0.0)
    assert c.applied == 80.0
    lc = MeasureController(LENGTH)
    lc.update(1.0)
    assert lc.applied == pytest.approx(11.392)
    lc.update(-100.0)
    assert lc.applied == 8.0
    lc.update(1000.0)
    assert lc.applied == 300.0
    dc = MeasureController(DENSITY)
    dc.update(0.10)
    assert dc.applied == pytest.approx(0.49 + 0.961 * (0.10 - 0.51))


def test_policy_updates_all_three():
    pol = PacePolicy()
    changed = pol.update({"rate_wpm": 230.0, "length_words": 6.0,
                          "density": 0.60})
    assert changed == {"rate_wpm": True, "length_words": True, "density": True}
    t = pol.targets()
    assert t["rate_wpm"] == pytest.approx(161.9 + 0.941 * 57.9)
    assert t["length_words"] == pytest.approx(32 + 1.472 * -9)
    assert t["density"] == pytest.approx(0.49 + 0.961 * 0.09)


def test_tts_multiplier_delivers_target():
    words, units, sps = 30, 52.0, 4.7
    for target in (80.0, 161.9, 300.0):
        m = tts_multiplier(target, words, units, sps)
        duration = units / (sps * m)
        assert words / duration * 60.0 == pytest.approx(target)
    assert tts_multiplier(150.0, 0, 0.0, 4.7) == 1.0
