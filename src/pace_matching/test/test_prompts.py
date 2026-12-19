from pace_matching import response_generator as rg


def _gen(adaptive=None):
    g = rg.ResponseGenerator.__new__(rg.ResponseGenerator)
    g.language, g.task_context, g.clock_text = "en", "", ""
    g.live_context = ""
    g.adaptive = dict(adaptive or {})
    return g


def test_seven_registers_with_l5_text():
    regs = list(rg.DENSITY_REGISTERS.values())
    assert len(regs) == 7 and all(r.strip() for r in regs)
    assert rg.DENSITY_REGISTERS["L5_neutral"].strip() == (
        "Use natural, neutral conversational wording, balancing ordinary "
        "connecting words with specific nouns and verbs.")


def test_base_prompt_matches_appendix_excerpt():
    p = _gen().system_prompt()
    assert p.startswith(
        "You are Ella, a social robot, taking part in a live spoken "
        "conversation. As a helpful assistant, you by DEFAULT give friendly, "
        "informative spoken responses.")
    assert "always reply in English, whatever language the transcript " \
           "appears to be in." in p


def test_baseline_has_no_pace_block():
    assert "ADAPTIVE SPOKEN STYLE" not in _gen().system_prompt()


def test_pace_block_length_instruction():
    p = _gen({"target_words": 23, "density_target": 0.47}).system_prompt()
    assert p.endswith(
        "ADAPTIVE SPOKEN STYLE (follow all that apply):\n"
        "Reply in exactly 23 words. Count the words and land on 23; do not "
        "run over. Keep every sentence complete; if you must fit, cut "
        "content, not grammar words.")
    assert "0.47" not in p


def test_reply_targets_snapshot_overrides_live_targets():
    g = _gen({"target_words": 40, "density_target": 0.6})
    p = g.system_prompt({"target_words": 12})
    assert "exactly 12 words" in p and "exactly 40 words" not in p
