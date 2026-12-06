"""Lexicon parsing, theme tagging and the tiny polarity count."""

import pytest

from hcahps_lab.lexicon import (
    LEXICON_TOML,
    LexiconError,
    load_lexicon,
    parse_lexicon,
    polarity,
    polarity_label,
    tag_themes,
)

LEX = load_lexicon()
THEMES = ["noise_at_night", "call_button_wait", "discharge_info", "pain", "food",
          "staff_kindness"]


def test_default_themes_in_order():
    assert [t.id for t in LEX.themes] == THEMES


def test_default_matches_built_in_text():
    assert parse_lexicon(LEXICON_TOML) == LEX


@pytest.mark.parametrize("text,theme", [
    ("It was too noisy at night.", "noise_at_night"),
    ("Loud alarms in the hallway.", "noise_at_night"),
    ("I could not sleep at all.", "noise_at_night"),
    ("The noise woke me twice.", "noise_at_night"),
    ("I waited after I pressed the call button.", "call_button_wait"),
    ("The call light went unanswered.", "call_button_wait"),
    ("Discharge instructions were confusing.", "discharge_info"),
    ("The paperwork for going home was unclear.", "discharge_info"),
    ("My pain was awful.", "pain"), ("It hurt a lot.", "pain"),
    ("The food was cold.", "food"), ("Breakfast was fresh.", "food"),
    ("My nurse was kind.", "staff_kindness"), ("Some staff were rude.", "staff_kindness"),
])
def test_keywords_tag_their_theme(text, theme):
    assert theme in tag_themes(text, LEX)


@pytest.mark.parametrize("text", [
    "Thank you to the whole team.", "Parking was hard to find.", "", "   ",
    "Everything went fine."])
def test_untagged_text(text):
    assert tag_themes(text, LEX) == []


def test_a_comment_can_have_several_themes():
    got = tag_themes("The food was cold and my nurse was rude.", LEX)
    assert got == ["food", "staff_kindness"]


def test_tagging_is_case_insensitive():
    assert tag_themes("NOISY ALL NIGHT", LEX) == ["noise_at_night"]


def test_whole_words_only():
    assert "pain" not in tag_themes("a painting hung there", LEX)
    assert "food" not in tag_themes("foodstuff aisle", LEX)
    assert "staff_kindness" not in tag_themes("unkind of them", LEX)


def test_apostrophe_phrase_matches():
    assert tag_themes("I couldn't sleep", LEX) == ["noise_at_night"]


def test_theme_order_follows_lexicon_not_text():
    assert tag_themes("kind nurse, cold food", LEX) == ["food", "staff_kindness"]


@pytest.mark.parametrize("text,score", [
    ("My nurse was kind and caring.", 2), ("The food was cold and bland.", -2),
    ("Nothing to say.", 0), ("The room was clean.", 1), ("It was awful.", -1),
    ("Thank you, great care, I am grateful.", 3)])
def test_polarity_counts(text, score):
    assert polarity(text, LEX) == score


@pytest.mark.parametrize("text,score", [
    ("My pain was not controlled.", -1), ("The nurse was not kind.", -1),
    ("It was not rude at all.", 1), ("never rude", 1), ("They didn't ignore me, so helpful", 1),
    ("not very kind", -1)])
def test_negators_flip_the_next_polar_word(text, score):
    assert polarity(text, LEX) == score


def test_negator_reaches_only_two_words_back():
    assert polarity("not at all today kind", LEX) == 1


@pytest.mark.parametrize("score,label", [(3, "positive"), (1, "positive"), (0, "neutral"),
                                         (-1, "negative"), (-4, "negative")])
def test_polarity_labels(score, label):
    assert polarity_label(score) == label


def test_polarity_is_case_insensitive():
    assert polarity("KIND", LEX) == 1


def with_toml(extra=""):
    return LEXICON_TOML + extra


@pytest.mark.parametrize("old,new,match", [
    ('positive = ["kind"', 'positive = ["Kind"', "lower case"),
    ('negators = ["not"', 'negators = ["not a"', "single word"),
    ('positive = ["kind"', 'positive = ["awful"', "both positive and negative"),
    ('label = "Noise at night"\n', '', "needs a label"),
    ('negators = [', 'negators = [3, ', "non-empty list"),
])
def test_bad_lexicons_are_rejected(old, new, match):
    assert old in LEXICON_TOML
    with pytest.raises(LexiconError, match=match):
        parse_lexicon(LEXICON_TOML.replace(old, new, 1))


def test_missing_polarity_table():
    text = LEXICON_TOML.split("[themes.")[1]
    with pytest.raises(LexiconError, match="polarity"):
        parse_lexicon("[themes." + text)


def test_no_themes():
    with pytest.raises(LexiconError, match="no themes"):
        parse_lexicon(LEXICON_TOML.split("[themes.")[0])


def test_empty_keywords_rejected():
    with pytest.raises(LexiconError, match="non-empty list"):
        parse_lexicon(with_toml('\n[themes.extra]\nlabel = "x"\nkeywords = []\n'))


def test_invalid_toml():
    with pytest.raises(LexiconError, match="not valid TOML"):
        parse_lexicon("[[[")


def test_user_can_add_a_theme():
    lex = parse_lexicon(with_toml('\n[themes.parking]\nlabel = "Parking"\n'
                                  'keywords = ["parking", "garage"]\n'))
    assert tag_themes("The garage was full.", lex) == ["parking"]
    assert lex.themes[-1].label == "Parking"


def test_load_lexicon_reads_a_file(tmp_path):
    f = tmp_path / "l.toml"
    f.write_text(LEXICON_TOML, encoding="utf-8")
    assert load_lexicon(f) == LEX


def test_load_lexicon_missing_file(tmp_path):
    with pytest.raises(LexiconError, match="cannot read lexicon"):
        load_lexicon(tmp_path / "nope.toml")


@pytest.mark.parametrize("theme", THEMES)
def test_every_theme_has_keywords_and_a_label(theme):
    t = next(t for t in LEX.themes if t.id == theme)
    assert t.label and len(t.keywords) >= 3
