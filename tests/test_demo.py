"""The synthetic generator: planted counts, determinism, the story, nothing real."""

import csv
import re
from datetime import date
from pathlib import Path

import pytest
from helpers import LEX, POLICY, SCHEMA

from hcahps_lab.analysis import analyze, rule_counts
from hcahps_lab.demo import (
    PLANTED,
    SEED,
    STORY_START,
    STORY_UNIT,
    UNITS,
    build_rows,
    render,
    returns_csv,
    sent_csv,
)
from hcahps_lab.loader import load
from hcahps_lab.pii import EMAIL, PHONE

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
DS = load(EX / "returns.csv", SCHEMA, POLICY, EX / "sent.csv")
AN = analyze(DS, SCHEMA, POLICY, LEX)
COUNTS = rule_counts(AN)
ROWS, _ = build_rows()


def csv_rows(name):
    with (EX / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("rule,n", sorted(PLANTED.items()))
def test_each_rule_fires_exactly_its_planted_count(rule, n):
    assert COUNTS[rule] == n


def test_nothing_else_fires():
    assert sum(COUNTS.values()) == sum(PLANTED.values()) == len(AN.issues) == 79
    assert set(PLANTED) == set(COUNTS)


def test_severity_split():
    assert (AN.totals["errors"], AN.totals["warnings"]) == (43, 36)


@pytest.mark.parametrize("seed", [1, 2, 7, 12345])
def test_other_seeds_plant_the_same_counts(tmp_path, seed):
    rows, schema = build_rows(seed)
    (tmp_path / "r.csv").write_text(returns_csv(rows, schema), encoding="utf-8", newline="")
    (tmp_path / "s.csv").write_text(sent_csv(rows), encoding="utf-8", newline="")
    ds = load(tmp_path / "r.csv", schema, POLICY, tmp_path / "s.csv")
    assert rule_counts(analyze(ds, schema, POLICY, LEX)) == PLANTED


def test_generator_is_deterministic():
    assert render() == render()
    assert render(SEED) == render()


def test_a_different_seed_changes_the_data():
    assert render(SEED + 1)["returns.csv"] != render()["returns.csv"]


def test_render_returns_every_input_file():
    assert set(render()) == {"returns.csv", "sent.csv", "items.toml", "lexicon.toml",
                             "policy.toml"}


def test_committed_returns_match_the_generator():
    assert (EX / "returns.csv").read_text(encoding="utf-8") == render()["returns.csv"]


def test_row_counts():
    rows = csv_rows("returns.csv")
    assert len(rows) == 2350 and AN.totals["analysed"] == 2328
    assert (AN.totals["duplicates"], AN.totals["unknown_unit"], AN.totals["all_blank"]) == (
        6, 5, 11)


def test_survey_ids_look_synthetic():
    rows = csv_rows("returns.csv")
    assert all(re.fullmatch(r"S\d{6}", r["survey_id"]) for r in rows)
    ids = [r["survey_id"] for r in rows]
    assert len(ids) - len(set(ids)) == PLANTED["HC001"]


def test_no_identifying_columns():
    head = (EX / "returns.csv").read_text(encoding="utf-8").splitlines()[0].lower()
    for word in ("name", "mrn", "dob", "birth", "address", "phone", "email", "patient"):
        assert word not in head


def test_dates_are_in_the_synthetic_window():
    for r in csv_rows("returns.csv"):
        if r["discharge_date"]:
            assert date(2026, 1, 1) <= date.fromisoformat(r["discharge_date"]) <= date(2026, 9, 30)


def test_only_planted_comments_have_personal_shapes():
    hits = [r["comment"] for r in csv_rows("returns.csv")
            if EMAIL.search(r["comment"]) or PHONE.search(r["comment"])]
    assert len(hits) == PLANTED["HC010"]


def test_planted_personal_shapes_are_obviously_fake():
    for r in csv_rows("returns.csv"):
        for m in EMAIL.findall(r["comment"]):
            assert m.endswith("@example.org")
        for m in PHONE.findall(r["comment"]):
            assert m.startswith("555-01")


def test_personal_shapes_are_redacted_in_the_analysis():
    assert not any(EMAIL.search(s.comment) or PHONE.search(s.comment) for s in DS.surveys)
    assert sum("[redacted]" in s.comment for s in DS.surveys) == PLANTED["HC010"]


def test_unit_volumes():
    got = {}
    for r in csv_rows("returns.csv"):
        got[r["unit"]] = got.get(r["unit"], 0) + 1
    for u, cfg in UNITS.items():
        assert abs(got[u] - cfg[0]) <= 8, u


def test_service_lines_are_generic():
    assert {r["service_line"] for r in csv_rows("returns.csv")} == {
        "Medicine", "Surgery", "Cardiology", "Orthopedics", "Oncology", "Rehabilitation"}


def test_rehab_is_the_small_suppressed_unit():
    g = next(g for g in AN.groups["unit"] if g["key"] == "REHAB")
    assert g["n"] == 24 and g["suppressed"]
    assert all(c["suppressed"] and c["top"] is None for c in g["cells"].values())


def test_rehab_is_the_only_small_unit():
    assert [g["key"] for g in AN.groups["unit"] if g["suppressed"]] == ["REHAB"]


def test_sent_file_plants_one_short_unit():
    sent = {r["unit"]: int(r["sent"]) for r in csv_rows("sent.csv")}
    assert set(sent) == set(UNITS)
    bad = [r for r in AN.response if r["flag"]]
    assert [r["unit"] for r in bad] == ["REHAB"] and bad[0]["rate"] is None


@pytest.mark.parametrize("unit,rate", [("MS-A", 31.0), ("MS-B", 28.0), ("TELE", 34.0),
                                       ("ORTHO", 30.0), ("ICU", 22.0), ("ONC", 37.0)])
def test_response_rates_by_unit(unit, rate):
    r = next(r for r in AN.response if r["unit"] == unit)
    assert r["rate"] == pytest.approx(rate, abs=0.6)


# the story
def test_story_is_the_planted_unit_and_composite():
    s = AN.story
    assert s["unit"] == STORY_UNIT and s["measure"] == "environment"
    assert s["start"] == "2026-04" and s["q"] < 0.001 and s["diff"] < -10


def test_story_starts_the_month_of_the_planted_drop():
    assert AN.story["start"] == f"{STORY_START.year}-{STORY_START.month:02d}"


def test_story_top_box_falls_by_more_than_fifteen_points():
    s = AN.story
    assert s["pre"]["top"] - s["post"]["top"] > 15 and s["pre"]["n"] > 100


def test_story_quiet_item_collapses_and_clean_item_does_not():
    items = {i["item"]: i for i in AN.story["items"]}
    assert items["q_quiet_night"]["pre"] - items["q_quiet_night"]["post"] > 30
    assert items["q_room_clean"]["post"] >= items["q_room_clean"]["pre"] - 5


def test_noise_comments_rise_in_the_story_unit():
    t = AN.story["theme"]
    assert t["id"] == "noise_at_night" and t["post_share"] > 2 * t["pre_share"]


def test_p_chart_signals_only_the_story_unit():
    flagged = {(s, m) for s, charts in AN.trends.items() for m, c in charts.items() if c["runs"]}
    assert flagged == {(STORY_UNIT, "environment")}


def test_the_run_is_below_the_center_line():
    run = AN.trends[STORY_UNIT]["environment"]["runs"][0]
    assert run["side"] == "below" and run["start"] == "2026-04" and run["length"] == 6


def test_story_unit_is_the_lowest_flagged_unit_on_environment():
    flagged = [c for c in AN.comparisons if c["flag"] and c["measure"] == "environment"]
    low = min(flagged, key=lambda c: c["diff"])
    assert low["unit"] == STORY_UNIT


def test_flagged_comparisons_are_few_and_marked_exploratory():
    n = sum(c["flag"] for c in AN.comparisons)
    tested = sum(c["tested"] for c in AN.comparisons)
    assert 3 <= n <= 12 and tested == 54


def test_untested_comparisons_are_the_suppressed_unit():
    untested = {c["unit"] for c in AN.comparisons if not c["tested"]}
    assert untested == {"REHAB"}


# the headline numbers the README quotes
def test_overall_and_recommend_top_box():
    assert AN.hospital["q_overall"]["top"] == 64.8
    assert AN.hospital["q_recommend"]["top"] == 65.5


def test_driver_ranking_leads_with_nurse_communication():
    assert AN.drivers[0]["measure"] == "nurse_communication"
    assert AN.drivers[0]["quadrant"] == "protect"


def test_responsiveness_is_the_fix_first_driver():
    assert [d["measure"] for d in AN.drivers if d["quadrant"] == "fix first"] == [
        "responsiveness"]


def test_comment_share_is_realistic():
    assert 0.35 < AN.totals["with_comment"] / AN.totals["analysed"] < 0.5
    assert AN.comments["tagged"] > 0.7 * AN.comments["comments"]
