"""The loader and every data-quality rule: when it fires, when it does not."""

from dataclasses import replace

import pytest
from helpers import CLEAN, HEADER, POLICY, SCHEMA, dataset, row, rows, rules_of, write_returns

from hcahps_lab.loader import InputError, load, parse_date
from hcahps_lab.rules import RULES

ITEM_COLS = list(SCHEMA.item_ids)
GATED = [i for i in SCHEMA.items if i.gate]


def test_clean_rows_have_no_findings(tmp_path):
    ds = dataset(tmp_path, rows(5))
    assert ds.issues == [] and len(ds.included) == 5 and ds.rows_read == 5


def test_every_rule_has_a_severity_and_title():
    assert list(RULES) == [f"HC{n:03d}" for n in range(1, 12)]
    assert all(r.severity in ("error", "warning") and r.title for r in RULES.values())


@pytest.mark.parametrize("text,ok", [("2026-03-02", True), ("2026-02-30", False),
                                     ("20260302", False), ("3/2/2026", False), ("", False),
                                     (" 2026-03-02 ", True), ("2026-3-2", False),
                                     ("2026-13-01", False), ("abcd-ef-gh", False)])
def test_parse_date(text, ok):
    assert (parse_date(text) is not None) is ok


# HC001
def test_hc001_flags_the_later_copy_only(tmp_path):
    data = [row(survey_id="A"), row(survey_id="B"), row(survey_id="A")]
    ds = dataset(tmp_path, data)
    assert rules_of(ds) == ["HC001"] and ds.issues[0].line == 4
    assert [s.excluded for s in ds.surveys] == [None, None, "duplicate"]


def test_hc001_counts_each_extra_copy(tmp_path):
    ds = dataset(tmp_path, [row(survey_id="A")] * 3)
    assert rules_of(ds) == ["HC001", "HC001"]


def test_hc001_does_not_judge_other_fields_of_the_copy(tmp_path):
    ds = dataset(tmp_path, [row(survey_id="A"), row(survey_id="A", unit="XX", q_overall="99")])
    assert rules_of(ds) == ["HC001"]


def test_blank_survey_ids_are_not_duplicates(tmp_path):
    assert rules_of(dataset(tmp_path, [row(survey_id=""), row(survey_id="")])) == []


def test_ids_are_compared_after_trimming(tmp_path):
    ds = dataset(tmp_path, [row(survey_id="A"), row(survey_id=" A ")])
    assert rules_of(ds) == ["HC001"]


# HC002
@pytest.mark.parametrize("col,bad", [("q_nurse_courtesy", "5"), ("q_nurse_courtesy", "0"),
                                     ("q_overall", "11"), ("q_overall", "-1"),
                                     ("q_recommend", "5"), ("q_discharge_plan", "3"),
                                     ("g_call_button", "7")])
def test_hc002_out_of_scale(tmp_path, col, bad):
    ds = dataset(tmp_path, [row(**{col: bad})])
    assert rules_of(ds) == ["HC002"] and ds.issues[0].field == col
    assert col not in ds.surveys[0].answers


@pytest.mark.parametrize("col,good", [("q_nurse_courtesy", "1"), ("q_nurse_courtesy", "4"),
                                      ("q_overall", "0"), ("q_overall", "10"),
                                      ("q_recommend", "1"), ("q_discharge_plan", "2")])
def test_hc002_scale_edges_are_fine(tmp_path, col, good):
    assert rules_of(dataset(tmp_path, [row(**{col: good})])) == []


def test_hc002_fires_once_per_bad_cell(tmp_path):
    ds = dataset(tmp_path, [row(q_nurse_courtesy="9", q_nurse_listen="9")])
    assert rules_of(ds) == ["HC002", "HC002"]


# HC003
def test_hc003_unknown_unit_drops_the_row(tmp_path):
    ds = dataset(tmp_path, [row(survey_id="A", unit="NICU"), row(survey_id="B")])
    assert rules_of(ds) == ["HC003"] and len(ds.included) == 1
    assert ds.surveys[0].excluded == "unknown_unit"


@pytest.mark.parametrize("unit", POLICY.units)
def test_hc003_every_policy_unit_is_known(tmp_path, unit):
    assert rules_of(dataset(tmp_path, [row(unit=unit)])) == []


@pytest.mark.parametrize("unit", ["", "ms-a", "MS A", "MSA"])
def test_hc003_is_exact_match_after_trim(tmp_path, unit):
    assert rules_of(dataset(tmp_path, [row(unit=unit)])) == ["HC003"]


def test_hc003_trims_whitespace(tmp_path):
    assert rules_of(dataset(tmp_path, [row(unit=" MS-A ")])) == []


def test_hc003_follows_an_edited_policy(tmp_path):
    p = replace(POLICY, units=("NICU",))
    assert rules_of(dataset(tmp_path, [row(unit="NICU")], p)) == []
    assert rules_of(dataset(tmp_path, [row(unit="MS-A")], p)) == ["HC003"]


# HC004 and HC005
@pytest.mark.parametrize("ret,rules", [
    ("2026-03-01", ["HC004"]), ("2026-02-20", ["HC004"]), ("2026-03-02", []),
    ("2026-03-03", []), ("2026-04-13", []), ("2026-04-14", ["HC005"]),
    ("2026-06-01", ["HC005"])])
def test_hc004_hc005_boundaries(tmp_path, ret, rules):
    assert rules_of(dataset(tmp_path, [row(return_date=ret)])) == rules


def test_hc005_follows_the_policy_days(tmp_path):
    p = replace(POLICY, max_return_days=10)
    assert rules_of(dataset(tmp_path, [row(return_date="2026-03-12")], p)) == []
    assert rules_of(dataset(tmp_path, [row(return_date="2026-03-13")], p)) == ["HC005"]


def test_hc004_text_names_the_gap(tmp_path):
    ds = dataset(tmp_path, [row(return_date="2026-02-28")])
    assert "2 day(s) before" in ds.issues[0].text


def test_missing_return_date_is_not_a_finding(tmp_path):
    assert rules_of(dataset(tmp_path, [row(return_date="")])) == []


# HC006
def test_hc006_missing_discharge_date(tmp_path):
    ds = dataset(tmp_path, [row(discharge_date="")])
    assert rules_of(ds) == ["HC006"] and ds.surveys[0].discharge is None
    assert len(ds.included) == 1


def test_hc006_skips_the_date_order_rules(tmp_path):
    assert rules_of(dataset(tmp_path, [row(discharge_date="", return_date="2020-01-01")])) == [
        "HC006"]


# HC007
@pytest.mark.parametrize("col", ["q_nurse_courtesy", "q_overall", "g_had_pain", "q_recommend"])
@pytest.mark.parametrize("bad", ["abc", "n/a", "2x", "3.5", "yes", "?"])
def test_hc007_unreadable_item_value(tmp_path, col, bad):
    ds = dataset(tmp_path, [row(**{col: bad})])
    assert [i.rule for i in ds.issues if i.field == col] == ["HC007"]
    assert col not in ds.surveys[0].answers


@pytest.mark.parametrize("col", ["discharge_date", "return_date"])
@pytest.mark.parametrize("bad", ["tomorrow", "03/02/2026", "2026-02-30"])
def test_hc007_unreadable_date(tmp_path, col, bad):
    ds = dataset(tmp_path, [row(**{col: bad})])
    assert rules_of(ds) == ["HC007"] and ds.issues[0].field == col


def test_hc007_unreadable_discharge_does_not_also_fire_hc006(tmp_path):
    assert "HC006" not in rules_of(dataset(tmp_path, [row(discharge_date="soon")]))


def test_blank_item_is_missing_not_unreadable(tmp_path):
    assert rules_of(dataset(tmp_path, [row(q_nurse_courtesy="")])) == []


def test_negative_whole_number_is_out_of_scale_not_unreadable(tmp_path):
    assert rules_of(dataset(tmp_path, [row(q_overall="-2")])) == ["HC002"]


# HC008
@pytest.mark.parametrize("item", GATED, ids=lambda i: i.id)
def test_hc008_follow_up_answered_when_gate_says_no(tmp_path, item):
    others = {i.id: "" for i in GATED if i.gate == item.gate}
    ds = dataset(tmp_path, [row(**{item.gate: "2"}, **{**others, item.id: "3"})])
    assert rules_of(ds) == ["HC008"] and ds.issues[0].field == item.id
    assert item.id not in ds.surveys[0].answers


@pytest.mark.parametrize("item", GATED, ids=lambda i: i.id)
def test_hc008_not_fired_when_gate_says_yes(tmp_path, item):
    assert rules_of(dataset(tmp_path, [row(**{item.gate: "1", item.id: "3"})])) == []


def test_hc008_not_fired_when_gate_is_blank(tmp_path):
    assert rules_of(dataset(tmp_path, [row(g_call_button="", q_call_button_wait="3")])) == []


def test_hc008_not_fired_when_gate_is_itself_invalid(tmp_path):
    ds = dataset(tmp_path, [row(g_call_button="9", q_call_button_wait="3")])
    assert rules_of(ds) == ["HC002"]


def test_hc008_counts_each_violating_follow_up(tmp_path):
    ds = dataset(tmp_path, [row(g_had_pain="2", q_pain_controlled="3", q_pain_staff="3")])
    assert rules_of(ds) == ["HC008", "HC008"]


def test_hc008_keeps_the_rest_of_the_row(tmp_path):
    ds = dataset(tmp_path, [row(g_call_button="2", q_call_button_wait="3")])
    assert ds.surveys[0].answers["q_overall"] == 9


# HC009
def test_hc009_all_items_blank_drops_the_row(tmp_path):
    blank = {c: "" for c in ITEM_COLS}
    ds = dataset(tmp_path, [row(survey_id="A", **blank), row(survey_id="B")])
    assert rules_of(ds) == ["HC009"] and len(ds.included) == 1


def test_hc009_one_answer_is_enough(tmp_path):
    blank = {c: "" for c in ITEM_COLS}
    assert rules_of(dataset(tmp_path, [row(**{**blank, "q_overall": "8"})])) == []


def test_hc009_requires_blank_not_just_unusable(tmp_path):
    bad = {c: "x" for c in ITEM_COLS}
    ds = dataset(tmp_path, [row(**bad)])
    assert "HC009" not in rules_of(ds) and len(ds.included) == 1


# HC010
@pytest.mark.parametrize("comment,kind", [
    ("Call me at 555-0142.", "phone"), ("pat.sample@example.org", "email"),
    ("nice. my number is 555-0187", "phone"), ("write avery.test@example.org", "email")])
def test_hc010_personal_info_is_flagged_and_redacted(tmp_path, comment, kind):
    ds = dataset(tmp_path, [row(comment=comment)])
    assert rules_of(ds) == ["HC010"] and kind in ds.issues[0].text
    assert "[redacted]" in ds.surveys[0].comment
    assert "555" not in ds.surveys[0].comment and "@" not in ds.surveys[0].comment


def test_hc010_issue_text_never_repeats_the_value(tmp_path):
    ds = dataset(tmp_path, [row(comment="mail me pat.sample@example.org or 555-0142")])
    assert "pat" not in ds.issues[0].text and "555" not in ds.issues[0].text
    assert "email and phone" in ds.issues[0].text


def test_hc010_fires_once_per_row(tmp_path):
    ds = dataset(tmp_path, [row(comment="555-0101 and 555-0102")])
    assert rules_of(ds) == ["HC010"]


def test_ordinary_comments_pass_untouched(tmp_path):
    ds = dataset(tmp_path, [row(comment="  The food was cold.  ")])
    assert ds.issues == [] and ds.surveys[0].comment == "The food was cold."


# HC011
def test_hc011_sent_lower_than_returns(tmp_path):
    ds = dataset(tmp_path, rows(5), sent=[("MS-A", "4")])
    assert rules_of(ds) == ["HC011"] and ds.issues[0].file == "sent.csv"
    assert ds.issues[0].line == 2 and "sent 4 but 5 returns" in ds.issues[0].text


@pytest.mark.parametrize("sent", ["5", "6", "100"])
def test_hc011_not_fired_when_sent_covers_returns(tmp_path, sent):
    assert rules_of(dataset(tmp_path, rows(5), sent=[("MS-A", sent)])) == []


def test_hc011_counts_blank_rows_but_not_duplicates_or_unknown_units(tmp_path):
    blank = {c: "" for c in ITEM_COLS}
    data = [row(survey_id="A"), row(survey_id="B", **blank), row(survey_id="A"),
            row(survey_id="C", unit="NICU")]
    assert sorted(rules_of(dataset(tmp_path, data, sent=[("MS-A", "2")]))) == [
        "HC001", "HC003", "HC009"]
    assert rules_of(dataset(tmp_path, data, sent=[("MS-A", "1")])).count("HC011") == 1


def test_no_sent_file_means_no_hc011(tmp_path):
    ds = dataset(tmp_path, rows(5))
    assert ds.sent == {} and rules_of(ds) == []


# sent file errors
def test_sent_unknown_unit_is_an_input_error(tmp_path):
    with pytest.raises(InputError, match="unknown unit"):
        dataset(tmp_path, rows(2), sent=[("NICU", "10")])


@pytest.mark.parametrize("n", ["x", "-3", "1.5", ""])
def test_sent_must_be_a_whole_number(tmp_path, n):
    with pytest.raises(InputError, match="whole number"):
        dataset(tmp_path, rows(2), sent=[("MS-A", n)])


def test_sent_repeated_unit_is_an_input_error(tmp_path):
    with pytest.raises(InputError, match="twice"):
        dataset(tmp_path, rows(2), sent=[("MS-A", "10"), ("MS-A", "12")])


def test_sent_needs_its_columns(tmp_path):
    (tmp_path / "s.csv").write_text("unit,count\nMS-A,5\n", encoding="utf-8")
    p = write_returns(tmp_path / "r.csv", rows(2))
    with pytest.raises(InputError, match="columns unit and sent"):
        load(p, SCHEMA, POLICY, tmp_path / "s.csv")


# file handling
def test_missing_returns_file(tmp_path):
    with pytest.raises(InputError, match="cannot read"):
        load(tmp_path / "none.csv", SCHEMA, POLICY)


def test_missing_columns_are_named(tmp_path):
    header = [c for c in HEADER if c not in ("q_overall", "unit")]
    p = write_returns(tmp_path / "r.csv", rows(1), header)
    with pytest.raises(InputError, match="q_overall") as e:
        load(p, SCHEMA, POLICY)
    assert "unit" in str(e.value)


def test_comment_column_is_optional(tmp_path):
    header = [c for c in HEADER if c != "comment"]
    ds = load(write_returns(tmp_path / "r.csv", rows(2), header), SCHEMA, POLICY)
    assert len(ds.included) == 2 and ds.surveys[0].comment == ""


def test_extra_columns_are_ignored(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text(",".join([*HEADER, "extra"]) + "\n"
                 + ",".join([*(CLEAN[c] for c in HEADER), "zzz"]) + "\n", encoding="utf-8")
    assert load(p, SCHEMA, POLICY).issues == []


def test_bom_is_tolerated(tmp_path):
    p = write_returns(tmp_path / "r.csv", rows(1))
    p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
    assert len(load(p, SCHEMA, POLICY).included) == 1


def test_non_utf8_file_is_an_input_error(tmp_path):
    p = tmp_path / "r.csv"
    p.write_bytes(b"survey_id,unit\n\xff\xfe\n")
    with pytest.raises(InputError, match="UTF-8"):
        load(p, SCHEMA, POLICY)


def test_header_only_file_loads_empty(tmp_path):
    ds = dataset(tmp_path, [])
    assert ds.surveys == [] and ds.rows_read == 0


def test_issue_line_numbers_count_the_header(tmp_path):
    ds = dataset(tmp_path, [row(survey_id="A"), row(survey_id="B", q_overall="12")])
    assert ds.issues[0].line == 3


def test_issues_are_sorted_by_file_line_rule(tmp_path):
    data = [row(survey_id="A", q_overall="12", q_recommend="9"), row(survey_id="B")]
    ds = dataset(tmp_path, data, sent=[("MS-A", "1")])
    keys = [(i.file, i.line, i.rule) for i in ds.issues]
    assert keys == sorted(keys, key=lambda k: (k[0] != "returns.csv", k[0], k[1], k[2]))


def test_issue_severity_comes_from_the_rule(tmp_path):
    ds = dataset(tmp_path, [row(q_overall="12", return_date="2027-01-01")])
    assert {i.rule: i.severity for i in ds.issues} == {"HC002": "error", "HC005": "warning"}


def test_trimmed_cells_still_parse(tmp_path):
    ds = dataset(tmp_path, [row(q_overall=" 9 ", discharge_date=" 2026-03-02 ")])
    assert ds.issues == [] and ds.surveys[0].answers["q_overall"] == 9


def test_answers_hold_only_valid_values(tmp_path):
    ds = dataset(tmp_path, [row(q_overall="99", q_recommend="abc")])
    assert "q_overall" not in ds.surveys[0].answers and "q_recommend" not in ds.surveys[0].answers


def test_blank_service_line_is_kept_blank(tmp_path):
    assert dataset(tmp_path, [row(service_line="")]).surveys[0].service_line == ""
