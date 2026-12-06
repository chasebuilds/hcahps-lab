"""Comment analysis: counts, polarity, examples, snippets."""

import pytest
from helpers import LEX, POLICY, row, run

from hcahps_lab.comments import analyze_comments, snippet
from hcahps_lab.model import Survey

THEME_IDS = ["noise_at_night", "call_button_wait", "discharge_info", "pain", "food",
             "staff_kindness"]


def surveys(*comments, unit="MS-A", discharge=None):
    from datetime import date
    return [Survey(i + 2, f"S{i}", unit, "", discharge or date(2026, 3, 2), None, {}, c)
            for i, c in enumerate(comments)]


def theme(out, tid):
    return next(t for t in out["themes"] if t["id"] == tid)


def test_empty_input():
    out = analyze_comments([], LEX, 3, 90)
    assert out["comments"] == 0 and out["tagged"] == 0
    assert [t["id"] for t in out["themes"]] == THEME_IDS
    assert all(t["n"] == 0 and t["share"] == 0.0 for t in out["themes"])


def test_blank_comments_are_not_comments():
    out = analyze_comments(surveys("", "   ", "The food was cold."), LEX, 3, 90)
    assert out["comments"] == 1


def test_theme_counts_and_share():
    out = analyze_comments(surveys("The food was cold.", "Breakfast was fresh.",
                                   "Thank you.", "Nothing at all"), LEX, 3, 90)
    f = theme(out, "food")
    assert f["n"] == 2 and f["share"] == 50.0
    assert out["comments"] == 4 and out["tagged"] == 2 and out["untagged"] == 2


def test_comment_with_two_themes_counts_in_both_but_once_in_tagged():
    out = analyze_comments(surveys("The food was cold and my nurse was rude."), LEX, 3, 90)
    assert theme(out, "food")["n"] == 1 and theme(out, "staff_kindness")["n"] == 1
    assert out["tagged"] == 1


def test_polarity_split_inside_a_theme():
    out = analyze_comments(surveys("The food was cold and bland.", "Meals were tasty.",
                                   "The food arrived."), LEX, 3, 90)
    f = theme(out, "food")
    assert (f["positive"], f["negative"], f["neutral"]) == (1, 1, 1)
    assert f["mean_polarity"] == pytest.approx(-0.33, abs=0.01)


def test_overall_polarity_totals_add_up():
    out = analyze_comments(surveys("Kind staff.", "Awful food.", "Okay."), LEX, 3, 90)
    assert out["polarity"] == {"positive": 1, "negative": 1, "neutral": 1}


def test_examples_are_first_in_file_order_and_limited():
    out = analyze_comments(surveys("food one", "food two", "food three", "food four"), LEX, 2, 90)
    assert [e["text"] for e in theme(out, "food")["examples"]] == ["food one", "food two"]


def test_examples_zero_keeps_none():
    out = analyze_comments(surveys("food one"), LEX, 0, 90)
    assert theme(out, "food")["examples"] == []


def test_examples_carry_unit_and_polarity():
    out = analyze_comments(surveys("The food was cold.", unit="ICU"), LEX, 3, 90)
    assert theme(out, "food")["examples"] == [
        {"unit": "ICU", "polarity": "negative", "text": "The food was cold."}]


def test_by_unit_and_by_month_counts():
    from datetime import date
    rs = (surveys("food a", unit="ICU", discharge=date(2026, 1, 5))
          + surveys("food b", "food c", unit="ONC", discharge=date(2026, 2, 5)))
    f = theme(analyze_comments(rs, LEX, 3, 90), "food")
    assert f["by_unit"] == {"ICU": 1, "ONC": 2} and f["by_month"] == {"2026-01": 1, "2026-02": 2}


def test_comments_without_a_discharge_date_skip_month_counts():
    rs = [Survey(2, "A", "ICU", "", None, None, {}, "food")]
    assert theme(analyze_comments(rs, LEX, 3, 90), "food")["by_month"] == {}


@pytest.mark.parametrize("text,limit,out", [
    ("short", 20, "short"), ("a  b\n c", 20, "a b c"),
    ("x" * 30, 20, "x" * 17 + "..."), ("word " * 10, 12, "word word..."),
])
def test_snippet(text, limit, out):
    assert snippet(text, limit) == out


def test_snippet_never_exceeds_the_limit():
    assert len(snippet("abc def " * 40, 25)) <= 25


def test_example_text_is_snipped_to_policy_length(tmp_path):
    an = run(tmp_path, [row(comment="The food was cold. " * 20)])
    ex = theme(an.comments, "food")["examples"][0]["text"]
    assert len(ex) <= POLICY.snippet_chars and ex.endswith("...")


def test_analysis_uses_redacted_text(tmp_path):
    an = run(tmp_path, [row(comment="The food was cold. Call me at 555-0142.")])
    ex = theme(an.comments, "food")["examples"][0]["text"]
    assert "555" not in ex and "[redacted]" in ex


def test_analysis_comment_total_counts_only_included_rows(tmp_path):
    data = [row(survey_id="A", comment="food"), row(survey_id="A", comment="food"),
            row(survey_id="B", unit="XX", comment="food")]
    assert run(tmp_path, data).comments["comments"] == 1
