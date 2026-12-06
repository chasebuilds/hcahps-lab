"""README claims are backed by real output: demo numbers, links, counts, rule table."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_demo import AN, COUNTS

from hcahps_lab.demo import PLANTED
from hcahps_lab.rules import RULES

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FLAT = " ".join(README.split())
STATED_TESTS = 1000
T = AN.totals


def comp(measure):
    return AN.hospital[measure]


def test_first_line():
    assert README.splitlines()[0] == "# hcahps-lab"


def test_badge_line_is_second_block():
    badge = README.split("\n\n")[1]
    assert badge.startswith("[![ci](https://github.com/chasebuilds/hcahps-lab/actions/"
                            "workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/"
                            "hcahps-lab/actions)")
    assert "python-3.11%2B-blue" in badge and "license-MIT-green" in badge


def test_top_section_order():
    order = ["**Who it's for:**", "**All data in this repository is synthetic.**",
             "**Not clinical decision support.**",
             "![Overview of the hcahps-lab report, light theme](docs/overview-light.png)",
             "![Monthly p-charts for the ORTHO unit, dark theme](docs/trends-dark.png)",
             "[Live example report](https://chasebuilds.github.io/hcahps-lab/"
             "example-report.html)", "## What it answers"]
    at_ = [README.index(s) for s in order]
    assert at_ == sorted(at_)


def test_who_its_for_names_the_audience():
    who = README.split("**Who it's for:**")[1].split("\n\n")[0].lower()
    assert "quality-improvement analysts" in who and "health data teams" in who


@pytest.mark.parametrize("name", ["overview-light.png", "trends-dark.png"])
def test_screenshots_exist_and_are_png(name):
    data = (ROOT / "docs" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 20_000


def test_related_repos_line():
    for repo in ("nurse-hppd", "readmit-lab"):
        assert f"https://github.com/chasebuilds/{repo}" in README


def test_urls_use_the_allowed_prefixes():
    for url in re.findall(r"https?://[^\s)\]>\"'`]+", README):
        assert url.startswith(("https://github.com/chasebuilds/", "https://img.shields.io/",
                               "https://chasebuilds.github.io/")), url


def test_totals_claims():
    assert (f"{T['rows']:,} return rows leave {T['analysed']:,} analysed ({T['duplicates']} "
            f"duplicates, {T['unknown_unit']} unknown units and {T['all_blank']} blank returns "
            f"dropped); {T['issues']} findings ({T['errors']} error, {T['warnings']} warning)"
            ) in FLAT


def test_every_rule_fires_exactly_planted():
    assert dict(COUNTS) == PLANTED


def test_overall_and_recommend_claims():
    o, r = comp("q_overall"), comp("q_recommend")
    assert (f"{o['top']}% gave an overall rating of 9 or 10 (95% interval {o['lo']} to "
            f"{o['hi']}, n={o['n']:,}) and {r['top']}% said \"definitely yes\" to recommend "
            f"(n={r['n']:,})") in FLAT


def test_composite_claims():
    assert f"Discharge information is {comp('discharge_information')['top']}% top-box" in FLAT
    assert f"nurse communication {comp('nurse_communication')['top']}%" in FLAT
    assert f"medicine information is the lowest at {comp('medicine_information')['top']}%" in FLAT
    assert f"room and quiet at {comp('environment')['top']}%" in FLAT


def test_medicine_information_really_is_lowest_then_environment():
    comps = sorted((c for m, c in AN.hospital.items() if m not in ("q_overall", "q_recommend")),
                   key=lambda c: c["top"])
    assert comps[0] is comp("medicine_information") and comps[1] is comp("environment")


def test_unit_claim():
    c = next(c for c in AN.comparisons if c["flag"] and c["unit"] == "ORTHO"
             and c["measure"] == "environment")
    flagged = sum(x["flag"] for x in AN.comparisons)
    tested = sum(x["tested"] for x in AN.comparisons)
    assert f"ORTHO is {abs(c['diff'])} points below the rest of the hospital on room and quiet" \
        in FLAT and c["q"] < 0.001
    assert f"{flagged} of {tested} unit comparisons are marked at q below 0.05" in FLAT
    assert "REHAB has 24 returns" in FLAT


def test_story_claim():
    s = AN.story
    run = AN.trends["ORTHO"]["environment"]["runs"][0]
    assert (f"a p-chart run of {run['length']} months below the center line "
            f"({run['start']} to {run['end']}) fires for ORTHO room and quiet and nowhere else"
            ) in FLAT
    assert (f"fell from {s['pre']['top']}% (n={s['pre']['n']}) to {s['post']['top']}% "
            f"(n={s['post']['n']})") in FLAT
    q = next(i for i in s["items"] if i["item"] == "q_quiet_night")
    assert f"quiet-at-night item from {q['pre']}% to {q['post']}%" in FLAT


def test_comment_claims():
    c, t = AN.comments, AN.story["theme"]
    assert f"{c['comments']} comments, {c['tagged']} tagged to a theme" in FLAT
    assert (f"Noise at night comments were {t['pre_share']}% of ORTHO comments before April "
            f"and {t['post_share']}% after") in FLAT


def test_driver_claims():
    d = {x["measure"]: x for x in AN.drivers}
    n, r = d["nurse_communication"], d["responsiveness"]
    assert AN.drivers[0] is n
    assert (f"(r={n['r']:.3f}, {n['performance']}% top-box); staff responsiveness is the one "
            f"\"fix first\" composite (r={r['r']:.3f}, {r['performance']}% top-box)") in FLAT
    assert [x["measure"] for x in AN.drivers if x["quadrant"] == "fix first"] == [
        "responsiveness"]


def test_response_claims():
    resp = {r["unit"]: r for r in AN.response}
    total = AN.totals["response"]
    assert total["left_out"] == ["REHAB"]
    assert f"{total['rate']}% overall, leaving out REHAB" in FLAT
    rated = [r for r in AN.response if r["rate"] is not None]
    lo, hi = min(rated, key=lambda r: r["rate"]), max(rated, key=lambda r: r["rate"])
    assert f"{lo['unit']} is lowest at {lo['rate']}% and {hi['unit']} highest at {hi['rate']}%" \
        in FLAT
    r = resp["REHAB"]
    assert f"{r['returns']} returns against {r['sent']} sent" in FLAT and r["rate"] is None


def test_test_count_is_stated_and_true():
    assert f"{STATED_TESTS}+ tests" in README
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
                        "no:cacheprovider", str(ROOT / "tests")], capture_output=True, text=True,
                       cwd=ROOT, check=False)
    m = re.search(r"(\d+) tests? collected", r.stdout)
    assert m and int(m.group(1)) >= STATED_TESTS


@pytest.mark.parametrize("rid", list(RULES))
def test_rule_table_matches_rules(rid):
    m = re.search(rf"\| {rid} \| (\w+) \| (.+?) \|", README)
    assert m and m.group(1) == RULES[rid].severity and m.group(2) == RULES[rid].title


def test_rule_range_stated():
    assert "`HC001`\nto `HC011`" in README or "`HC001` to `HC011`" in FLAT


@pytest.mark.parametrize("cmd", ["demo", "check", "report", "policy", "items", "lexicon", "rules"])
def test_quickstart_commands_exist(cmd):
    assert f"hcahps-lab {cmd}" in README


def test_scope_wording():
    for s in ("modeled on HCAHPS-style composites", "not the official survey",
              "not the official CMS patient-mix or mode adjustment", "not star ratings",
              "no vendor percentile benchmarks", "Not clinical decision support",
              "to your own program's definitions", "exploratory"):
        assert s in FLAT, s


def test_item_wording_disclaimer():
    assert "short paraphrases written for this tool, not the official wording" in FLAT


def test_definitions_name_the_methods():
    for s in ("Wilson", "Benjamini-Hochberg", "p-chart", "pooled two-proportion z-test"):
        assert s in README, s


@pytest.mark.parametrize("name", ["returns.csv", "sent.csv", "policy.toml", "items.toml",
                                  "lexicon.toml"])
def test_readme_mentions_committed_example_paths(name):
    assert (ROOT / "examples" / "demo" / name).exists()
    assert name in README


def test_readme_input_columns_match_the_loader():
    from hcahps_lab.loader import BASE_COLUMNS

    section = README.split("## Input")[1].split("## Definitions")[0]
    for col in (*BASE_COLUMNS, "comment", "unit", "sent"):
        assert col in section, col


@pytest.mark.parametrize("term", ["top, middle, bottom box", "composite", "suppressed",
                                  "Wilson interval", "unit comparison", "p-chart", "importance",
                                  "performance", "theme", "polarity", "response rate"])
def test_definitions_table_has_term(term):
    assert f"| {term} |" in README


def test_example_count_of_items_is_true():
    from helpers import SCHEMA

    assert f"({len(SCHEMA.items)} in the example)" in README


def test_no_dashes_for_asides_in_the_readme():
    assert chr(0x2014) not in README
