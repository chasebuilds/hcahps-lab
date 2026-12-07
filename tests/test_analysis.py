"""Box rates, suppression, groups, comparisons, p-charts, drivers, response rates, story."""

from dataclasses import replace
from datetime import date

import pytest
from helpers import POLICY, SCHEMA, dataset, row, rows, run

from hcahps_lab.analysis import (
    DIMENSIONS,
    EMPTY,
    cell,
    compare_units,
    dim_key,
    item_rate,
    measure_rate,
    months_span,
    order_keys,
    quarter_of,
    rule_counts,
    weekday_of,
)
from hcahps_lab.model import Survey

MS = {m.id: m for m in SCHEMA.measures}


def surveys(tmp_path, data):
    return dataset(tmp_path, data).included


def mix(top, mid, bot, item="q_nurse_courtesy", **extra):
    """Rows whose answer to one item has the given top, middle and bottom counts."""
    out = []
    for i, v in enumerate(["4"] * top + ["3"] * mid + ["1"] * bot):
        out.append(row(survey_id=f"M{i}", **{item: v}, **extra))
    return out


# item and composite rates
def test_item_rate_boxes(tmp_path):
    rs = surveys(tmp_path, mix(6, 3, 1))
    r = item_rate(rs, SCHEMA, "q_nurse_courtesy")
    assert (r.n, r.top, r.middle, r.bottom) == (10, 0.6, 0.3, 0.1)


def test_item_rate_ignores_missing(tmp_path):
    rs = surveys(tmp_path, [row(survey_id="A", q_nurse_courtesy=""), row(survey_id="B")])
    assert item_rate(rs, SCHEMA, "q_nurse_courtesy").n == 1


def test_item_rate_empty_is_zero_n(tmp_path):
    assert item_rate([], SCHEMA, "q_overall") == EMPTY


def test_rating_boxes(tmp_path):
    data = [row(survey_id=str(i), q_overall=str(v)) for i, v in enumerate([10, 9, 8, 7, 6, 0])]
    r = item_rate(surveys(tmp_path, data), SCHEMA, "q_overall")
    assert (r.top, r.middle, r.bottom) == (2 / 6, 2 / 6, 2 / 6)


def test_recommend_definitely_yes_is_top(tmp_path):
    data = [row(survey_id=str(i), q_recommend=str(v)) for i, v in enumerate([4, 4, 3, 2])]
    r = item_rate(surveys(tmp_path, data), SCHEMA, "q_recommend")
    assert (r.top, r.middle, r.bottom) == (0.5, 0.25, 0.25)


def test_yesno_has_no_middle(tmp_path):
    data = [row(survey_id=str(i), q_discharge_plan=v) for i, v in enumerate(["1", "1", "2"])]
    r = item_rate(surveys(tmp_path, data), SCHEMA, "q_discharge_plan")
    assert r.middle == 0 and r.top == pytest.approx(2 / 3)


def test_composite_is_the_mean_of_item_top_rates(tmp_path):
    data = []
    for i in range(10):
        data.append(row(survey_id=f"A{i}", q_room_clean="4" if i < 8 else "1",
                        q_quiet_night="4" if i < 4 else "1"))
    r = measure_rate(surveys(tmp_path, data), SCHEMA, MS["environment"])
    assert r.top == pytest.approx((0.8 + 0.4) / 2) and r.n == 10
    assert r.top + r.middle + r.bottom == pytest.approx(1.0)


def test_composite_n_is_the_smallest_item_n(tmp_path):
    data = [row(survey_id=f"A{i}", q_quiet_night="" if i < 3 else "4") for i in range(10)]
    assert measure_rate(surveys(tmp_path, data), SCHEMA, MS["environment"]).n == 7


def test_composite_skips_an_item_nobody_answered(tmp_path):
    data = [row(survey_id=f"A{i}", q_quiet_night="") for i in range(4)]
    r = measure_rate(surveys(tmp_path, data), SCHEMA, MS["environment"])
    assert r.n == 4 and r.top == 1.0


def test_composite_with_no_answers_is_empty(tmp_path):
    data = [row(survey_id="A", q_room_clean="", q_quiet_night="")]
    assert measure_rate(surveys(tmp_path, data), SCHEMA, MS["environment"]) == EMPTY


def test_global_measures_are_their_item(tmp_path):
    rs = surveys(tmp_path, rows(4))
    assert measure_rate(rs, SCHEMA, MS["q_overall"]) == item_rate(rs, SCHEMA, "q_overall")


# cells and suppression
def test_cell_below_min_n_is_suppressed():
    c = cell(measure_rate([], SCHEMA, MS["environment"]), 30)
    assert c == {"n": 0, "suppressed": True, "top": None, "middle": None, "bottom": None,
                 "lo": None, "hi": None}


@pytest.mark.parametrize("n,suppressed", [(29, True), (30, False), (31, False), (1, True)])
def test_suppression_boundary(tmp_path, n, suppressed):
    rs = surveys(tmp_path, rows(n))
    assert cell(item_rate(rs, SCHEMA, "q_overall"), 30)["suppressed"] is suppressed


def test_cell_reports_percents_and_wilson(tmp_path):
    rs = surveys(tmp_path, mix(30, 15, 5))
    c = cell(item_rate(rs, SCHEMA, "q_nurse_courtesy"), 30)
    assert (c["top"], c["middle"], c["bottom"], c["n"]) == (60.0, 30.0, 10.0, 50)
    assert c["lo"] == 46.2 and c["hi"] == 72.4


def test_cell_interval_brackets_the_rate(tmp_path):
    rs = surveys(tmp_path, mix(40, 5, 5))
    c = cell(item_rate(rs, SCHEMA, "q_nurse_courtesy"), 30)
    assert c["lo"] < c["top"] < c["hi"]


def test_suppressed_cells_leak_no_rates(tmp_path):
    an = run(tmp_path, mix(10, 0, 0))
    assert an.hospital["nurse_communication"]["top"] is None


# groups
def test_group_keys_and_order(tmp_path):
    data = [row(survey_id=str(i), unit=u) for i, u in enumerate(["ICU", "MS-A", "ONC", "MS-A"])]
    an = run(tmp_path, data)
    assert [g["key"] for g in an.groups["unit"]] == ["MS-A", "ICU", "ONC"]


def test_group_n_counts_returns(tmp_path):
    data = [row(survey_id=str(i), unit="ICU" if i < 3 else "MS-A") for i in range(8)]
    g = {x["key"]: x["n"] for x in run(tmp_path, data).groups["unit"]}
    assert g == {"MS-A": 5, "ICU": 3}


def test_month_groups_use_the_discharge_date(tmp_path):
    data = [row(survey_id="A", discharge_date="2026-01-31", return_date="2026-02-10"),
            row(survey_id="B", discharge_date="2026-02-01", return_date="2026-02-10")]
    assert [g["key"] for g in run(tmp_path, data).groups["month"]] == ["2026-01", "2026-02"]


@pytest.mark.parametrize("d,q", [("2026-01-01", "2026-Q1"), ("2026-03-31", "2026-Q1"),
                                 ("2026-04-01", "2026-Q2"), ("2026-09-30", "2026-Q3"),
                                 ("2026-12-31", "2026-Q4"), ("2027-01-01", "2027-Q1")])
def test_quarter_keys(d, q):
    s = Survey(2, "A", "MS-A", "", date.fromisoformat(d), None, {}, "")
    assert quarter_of(s) == q and dim_key(s, "quarter") == q


@pytest.mark.parametrize("d,wd", [("2026-03-02", "Mon"), ("2026-03-03", "Tue"),
                                  ("2026-03-04", "Wed"), ("2026-03-05", "Thu"),
                                  ("2026-03-06", "Fri"), ("2026-03-07", "Sat"),
                                  ("2026-03-08", "Sun")])
def test_weekday_keys(d, wd):
    s = Survey(2, "A", "MS-A", "", date.fromisoformat(d), None, {}, "")
    assert weekday_of(s) == wd


def test_weekday_groups_in_week_order(tmp_path):
    data = [row(survey_id=str(i), discharge_date=f"2026-03-0{d}", return_date="2026-03-20")
            for i, d in enumerate([8, 2, 5])]
    assert [g["key"] for g in run(tmp_path, data).groups["weekday"]] == ["Mon", "Thu", "Sun"]


def test_missing_discharge_date_leaves_period_tables_only(tmp_path):
    data = [row(survey_id="A", discharge_date=""), row(survey_id="B")]
    an = run(tmp_path, data)
    assert sum(g["n"] for g in an.groups["unit"]) == 2
    for dim in ("month", "quarter", "weekday"):
        assert sum(g["n"] for g in an.groups[dim]) == 1


def test_blank_service_line_is_labelled(tmp_path):
    an = run(tmp_path, [row(service_line="")])
    assert an.groups["service_line"][0]["key"] == "(blank)"


def test_service_lines_sorted(tmp_path):
    data = [row(survey_id=str(i), service_line=s) for i, s in enumerate(["Surgery", "Medicine"])]
    assert [g["key"] for g in run(tmp_path, data).groups["service_line"]] == [
        "Medicine", "Surgery"]


def test_group_marks_small_groups_suppressed(tmp_path):
    an = run(tmp_path, rows(5))
    g = an.groups["unit"][0]
    assert g["suppressed"] and all(c["suppressed"] for c in g["cells"].values())


def test_order_keys_unit_follows_policy():
    assert order_keys("unit", {"ICU", "MS-A"}, POLICY) == ["MS-A", "ICU"]


def test_dimensions_are_the_documented_five():
    assert DIMENSIONS == ("unit", "month", "quarter", "service_line", "weekday")


@pytest.mark.parametrize("dim", DIMENSIONS)
def test_every_dimension_covers_every_measure(tmp_path, dim):
    an = run(tmp_path, rows(3))
    assert set(an.groups[dim][0]["cells"]) == {m.id for m in SCHEMA.measures}


# unit comparisons
def two_units(tmp_path, a_top, b_top, n=60, ua="ICU", ub="MS-A"):
    data = []
    for i in range(n):
        data.append(row(survey_id=f"A{i}", unit=ua, q_overall="9" if i < a_top else "5"))
        data.append(row(survey_id=f"B{i}", unit=ub, q_overall="9" if i < b_top else "5"))
    return run(tmp_path, data)


def test_comparison_row_for_every_measure_and_unit(tmp_path):
    an = two_units(tmp_path, 30, 30)
    assert len(an.comparisons) == 9 * 7


def test_equal_units_are_not_flagged(tmp_path):
    an = two_units(tmp_path, 30, 30)
    assert not any(c["flag"] for c in an.comparisons)


def test_a_clear_gap_is_flagged_below(tmp_path):
    an = two_units(tmp_path, 15, 50)
    c = next(c for c in an.comparisons if c["unit"] == "ICU" and c["measure"] == "q_overall")
    assert c["tested"] and c["flag"] and c["direction"] == "below" and c["diff"] < 0
    assert c["q"] >= c["p"]


def test_direction_above(tmp_path):
    an = two_units(tmp_path, 55, 20)
    c = next(c for c in an.comparisons if c["unit"] == "ICU" and c["measure"] == "q_overall")
    assert c["direction"] == "above" and c["diff"] > 0


def test_units_under_min_n_are_not_tested(tmp_path):
    data = rows(10, unit="ICU") + [row(survey_id=f"B{i}") for i in range(60)]
    an = run(tmp_path, data)
    c = next(c for c in an.comparisons if c["unit"] == "ICU" and c["measure"] == "q_overall")
    assert not c["tested"] and c["p"] is None and c["q"] is None and c["unit_top"] is None


def test_rest_of_hospital_excludes_the_unit(tmp_path):
    an = two_units(tmp_path, 30, 30)
    c = next(c for c in an.comparisons if c["unit"] == "ICU" and c["measure"] == "q_overall")
    assert c["n"] == 60 and c["rest_n"] == 60


def test_bh_q_is_at_least_p_for_every_test(tmp_path):
    an = two_units(tmp_path, 20, 40)
    assert all(c["q"] >= c["p"] for c in an.comparisons if c["tested"])


def test_flag_uses_the_policy_q(tmp_path):
    loose = replace(POLICY, fdr_q=0.999999)
    data = [row(survey_id=f"{u}{i}", unit=u, q_overall="9" if i < cut else "5")
            for u, cut in (("ICU", 20), ("MS-A", 30)) for i in range(60)]
    an = run(tmp_path, data, loose)
    got = [c for c in an.comparisons if c["tested"] and c["measure"] == "q_overall"]
    assert got and all(c["flag"] for c in got)


def test_compare_units_matches_a_hand_z_test(tmp_path):
    rs = dataset(tmp_path, [row(survey_id=f"A{i}", unit="ICU", q_overall="9" if i < 24 else "5")
                            for i in range(40)]
                 + [row(survey_id=f"B{i}", q_overall="9" if i < 20 else "5") for i in range(40)]
                 ).included
    c = next(c for c in compare_units(rs, SCHEMA, POLICY)
             if c["unit"] == "ICU" and c["measure"] == "q_overall")
    assert c["diff"] == 10.0 and c["z"] == pytest.approx(0.9, abs=0.01)
    assert c["p"] == pytest.approx(0.3681, abs=1e-3)


# months and p-charts
def test_months_span_is_contiguous():
    rs = [Survey(2, "A", "MS-A", "", date(2025, 11, 5), None, {}, ""),
          Survey(3, "B", "MS-A", "", date(2026, 2, 5), None, {}, "")]
    assert months_span(rs) == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_months_span_empty():
    assert months_span([]) == []


def monthly(tmp_path, tops, n=40, unit="MS-A"):
    data = []
    for m, top in enumerate(tops, 1):
        for i in range(n):
            data.append(row(survey_id=f"{m}-{i}", unit=unit, discharge_date=f"2026-{m:02d}-10",
                            return_date=f"2026-{m:02d}-20",
                            q_nurse_courtesy="4" if i < top else "1",
                            q_nurse_listen="4" if i < top else "1",
                            q_nurse_explain="4" if i < top else "1"))
    return run(tmp_path, data)


def test_pchart_center_is_weighted_mean(tmp_path):
    an = monthly(tmp_path, [20, 30, 20, 30])
    c = an.trends["ALL"]["nurse_communication"]
    assert c["center"] == 62.5 and len(c["points"]) == 4


def test_pchart_limits_follow_the_binomial_formula(tmp_path):
    c = monthly(tmp_path, [20, 20, 20, 20, 20]).trends["ALL"]["nurse_communication"]
    p = c["points"][0]
    se = (0.5 * 0.5 / 40) ** 0.5
    assert p["ucl"] == pytest.approx(100 * (0.5 + 3 * se), abs=0.06)
    assert p["lcl"] == pytest.approx(100 * (0.5 - 3 * se), abs=0.06)


def test_pchart_limit_signal(tmp_path):
    c = monthly(tmp_path, [20, 20, 20, 20, 20, 20, 39]).trends["ALL"]["nurse_communication"]
    assert c["points"][-1]["signal"] == "limit" and c["signals"] >= 1


def test_pchart_run_signal(tmp_path):
    tops = [24, 26, 25, 15, 16, 15, 16, 15, 16]
    c = monthly(tmp_path, tops).trends["ALL"]["nurse_communication"]
    runs = c["runs"]
    assert any(r["side"] == "below" and r["length"] >= 6 for r in runs)
    assert all(p["signal"] for p in c["points"][3:])


def test_pchart_short_run_is_not_a_signal(tmp_path):
    c = monthly(tmp_path, [24, 26, 25, 24, 15, 16, 15, 16, 24, 26]).trends["ALL"][
        "nurse_communication"]
    assert c["runs"] == []


def test_pchart_run_length_comes_from_policy(tmp_path):
    p = replace(POLICY, run_length=3)
    data = []
    for m, top in enumerate([24, 26, 25, 15, 16, 15], 1):
        data += [row(survey_id=f"{m}-{i}", discharge_date=f"2026-{m:02d}-10",
                     return_date="2026-07-01",
                     q_nurse_courtesy="4" if i < top else "1") for i in range(40)]
    assert run(tmp_path, data, p).trends["ALL"]["nurse_communication"]["runs"]


def test_pchart_suppressed_months_have_no_rate(tmp_path):
    data = []
    for m in (1, 2, 3, 4):
        data += [row(survey_id=f"{m}-{i}", discharge_date=f"2026-{m:02d}-10",
                     return_date="2026-06-01") for i in range(40 if m != 2 else 5)]
    pts = run(tmp_path, data).trends["ALL"]["nurse_communication"]["points"]
    assert pts[1]["suppressed"] and pts[1]["p"] is None and pts[1]["ucl"] is None


def test_pchart_needs_three_usable_months(tmp_path):
    c = monthly(tmp_path, [20, 30]).trends["ALL"]["nurse_communication"]
    assert c["center"] is None and c["runs"] == []


def test_trends_cover_every_unit_and_composite(tmp_path):
    an = run(tmp_path, rows(3))
    assert list(an.trends) == ["ALL", *POLICY.units]
    assert len(an.trends["ALL"]) == 7


def test_unit_trend_uses_only_that_unit(tmp_path):
    an = monthly(tmp_path, [20, 20, 20, 20], unit="ICU")
    assert an.trends["ICU"]["nurse_communication"]["center"] == 50.0
    assert an.trends["MS-A"]["nurse_communication"]["center"] is None


# drivers
def driver_rows(n=120):
    out = []
    for i in range(n):
        good = i % 2 == 0
        out.append(row(survey_id=f"D{i}", q_overall="10" if good else "5",
                       q_nurse_courtesy="4" if good else "1",
                       q_nurse_listen="4" if good else "1", q_nurse_explain="4" if good else "1",
                       q_room_clean="4" if (i % 3 == 0) else "1",
                       q_quiet_night="4" if (i % 3 == 0) else "1"))
    return out


def test_driver_importance_ranks_the_related_composite_first(tmp_path):
    an = run(tmp_path, driver_rows())
    assert an.drivers[0]["measure"] == "nurse_communication"
    assert an.drivers[0]["r"] == pytest.approx(1.0, abs=1e-9)


def test_driver_performance_is_top_box_percent(tmp_path):
    an = run(tmp_path, driver_rows())
    nurse = next(d for d in an.drivers if d["measure"] == "nurse_communication")
    assert nurse["performance"] == 50.0 and nurse["pairs"] == 120


def test_driver_quadrants_are_assigned_from_medians(tmp_path):
    an = run(tmp_path, driver_rows())
    got = {d["quadrant"] for d in an.drivers if d["r"] is not None}
    assert got and got <= {"protect", "fix first", "maintain", "watch"}


def test_driver_with_no_variance_has_no_r(tmp_path):
    an = run(tmp_path, rows(40))
    assert all(d["r"] is None and d["quadrant"] == "" for d in an.drivers)


def test_drivers_cover_only_composites(tmp_path):
    an = run(tmp_path, driver_rows())
    assert len(an.drivers) == 7 and "q_overall" not in {d["measure"] for d in an.drivers}


def test_driver_pairs_need_an_overall_answer(tmp_path):
    data = driver_rows(40)
    for r in data[:10]:
        r["q_overall"] = ""
    nurse = next(d for d in run(tmp_path, data).drivers if d["measure"] == "nurse_communication")
    assert nurse["pairs"] == 30


# response rates
def test_response_rate_by_unit(tmp_path):
    an = run(tmp_path, rows(5), sent=[("MS-A", "20"), ("ICU", "10")])
    assert [r["unit"] for r in an.response] == ["MS-A", "ICU"]
    assert an.response[0] == {"unit": "MS-A", "sent": 20, "returns": 5, "rate": 25.0,
                              "flag": False}
    assert an.response[1]["returns"] == 0 and an.response[1]["rate"] == 0.0


def test_response_rate_none_when_sent_is_lower(tmp_path):
    an = run(tmp_path, rows(5), sent=[("MS-A", "4")])
    assert an.response[0]["rate"] is None and an.response[0]["flag"]


def test_response_rate_none_when_sent_is_zero(tmp_path):
    an = run(tmp_path, [], sent=[("MS-A", "0")])
    assert an.response[0]["rate"] is None and not an.response[0]["flag"]


def test_no_sent_file_no_response_table(tmp_path):
    assert run(tmp_path, rows(3)).response == []


# totals and story
def test_totals_split_the_exclusions(tmp_path):
    blank = {c: "" for c in SCHEMA.item_ids}
    data = [row(survey_id="A"), row(survey_id="A"), row(survey_id="B", unit="XX"),
            row(survey_id="C", **blank), row(survey_id="D")]
    t = run(tmp_path, data).totals
    assert (t["rows"], t["analysed"], t["duplicates"], t["unknown_unit"], t["all_blank"]) == (
        5, 2, 1, 1, 1)
    assert t["issues"] == 3 and t["errors"] == 2 and t["warnings"] == 1


def test_rule_counts_cover_every_rule(tmp_path):
    counts = rule_counts(run(tmp_path, [row(survey_id="A"), row(survey_id="A")]))
    assert counts["HC001"] == 1 and sum(counts.values()) == 1 and len(counts) == 11


def test_no_story_on_flat_data(tmp_path):
    assert run(tmp_path, rows(40)).story is None


def test_story_on_a_planted_drop(tmp_path):
    data = []
    for u in ("MS-A", "ICU", "TELE"):
        for m in range(1, 10):
            for i in range(40):
                q = "4" if i < 24 else "1"
                if u == "ICU" and m >= 4:
                    q = "4" if i < 6 else "1"
                data.append(row(survey_id=f"{u}{m}-{i}", unit=u,
                                discharge_date=f"2026-{m:02d}-10", return_date="2026-10-20",
                                q_quiet_night=q, q_room_clean=q))
    s = run(tmp_path, data).story
    assert s["unit"] == "ICU" and s["measure"] == "environment" and s["start"] == "2026-04"
    assert s["pre"]["top"] == 60.0 and s["post"]["top"] == 15.0
    assert {i["item"] for i in s["items"]} == {"q_room_clean", "q_quiet_night"}


def test_story_suppresses_a_before_side_under_min_n(tmp_path):
    data = []
    for u in ("MS-A", "ICU", "TELE"):
        for m in range(1, 10):
            size = 20 if (u, m) == ("ICU", 1) else 200 if u == "ICU" and m >= 8 else 40
            for i in range(size):
                q = "4" if i < 0.6 * size else "1"
                if u == "ICU" and 2 <= m <= 7:
                    q = "4" if i < 6 else "1"
                data.append(row(survey_id=f"{u}{m}-{i}", unit=u,
                                discharge_date=f"2026-{m:02d}-10", return_date="2026-10-20",
                                q_quiet_night=q, q_room_clean=q))
    from hcahps_lab.html_report import to_html
    from hcahps_lab.reports import to_text

    an = run(tmp_path, data)
    s = an.story
    assert "n=20 (suppressed)" in to_text(an) and "n=20 (suppressed)" in to_html(an)
    assert s["unit"] == "ICU" and s["start"] == "2026-02"
    assert s["pre"] == {"n": 20, "top": None} and s["post"]["top"] is not None
    assert all(i["pre"] is None for i in s["items"])


def test_driver_under_min_n_has_no_r_or_performance(tmp_path):
    an = run(tmp_path, driver_rows(), replace(POLICY, min_n=500))
    assert all(d["r"] is None and d["performance"] is None for d in an.drivers)


def test_pchart_point_on_the_center_line_does_not_break_a_run(tmp_path):
    from hcahps_lab.analysis import _runs

    pts = [{"month": f"2026-{m:02d}", "p": v, "signal": ""}
           for m, v in enumerate([0.4, 0.4, 0.5, 0.4, 0.4, 0.4, 0.4], 1)]
    runs = _runs(pts, 0.5, 6)
    assert runs == [{"side": "below", "start": "2026-01", "end": "2026-07", "length": 6}]
    assert pts[2]["signal"] == ""


def test_overall_response_rate_leaves_out_hc011_units(tmp_path):
    from hcahps_lab.analysis import response_total

    resp = [{"unit": "A", "sent": 100, "returns": 30, "rate": 30.0, "flag": False},
            {"unit": "B", "sent": 5, "returns": 9, "rate": None, "flag": True}]
    assert response_total(resp) == {"sent": 100, "returns": 30, "rate": 30.0, "left_out": ["B"]}
    assert response_total([]) is None
