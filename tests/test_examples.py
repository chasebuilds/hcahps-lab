"""The committed examples are exactly what the generator writes, byte for byte."""

import csv
import json
from pathlib import Path

import pytest

from hcahps_lab.cli import main

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
COMMITTED = sorted(p.relative_to(EX).as_posix() for p in EX.rglob("*") if p.is_file())


def test_expected_files_are_committed():
    assert COMMITTED == ["items.toml", "lexicon.toml", "out/issues.csv", "out/report.html",
                         "out/report.json", "out/report.txt", "policy.toml", "returns.csv",
                         "sent.csv"]


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("fresh") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_file_matches_regenerated_bytes(fresh, name):
    assert (EX / name).read_bytes() == (fresh / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_no_carriage_returns_in_committed_files(name):
    assert b"\r" not in (EX / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_files_end_with_newline(name):
    assert (EX / name).read_bytes().endswith(b"\n")


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_files_are_utf8(name):
    (EX / name).read_bytes().decode("utf-8")


def test_docs_report_is_the_demo_report():
    assert (ROOT / "docs" / "example-report.html").read_bytes() == (
        EX / "out" / "report.html").read_bytes()


def test_report_json_parses_and_matches_planted():
    data = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["totals"]["issues"] == 79 and data["rules"]["HC004"]["count"] == 4
    assert data["tool"] == "hcahps-lab" and "Synthetic" in data["note"]
    assert data["story"]["unit"] == "ORTHO" and data["story"]["start"] == "2026-04"


def test_report_json_rule_counts_equal_planted():
    from hcahps_lab.demo import PLANTED

    data = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert {r: v["count"] for r, v in data["rules"].items()} == PLANTED


def test_issues_csv_lists_every_finding():
    with (EX / "out" / "issues.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 79 and {r["rule"] for r in rows} == {f"HC{n:03d}" for n in range(1, 12)}


def test_issues_csv_never_prints_personal_values():
    text = (EX / "out" / "issues.csv").read_text(encoding="utf-8")
    assert "@" not in text and "555" not in text


def test_gitattributes_forces_lf_for_everything_text():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in attrs and "*.png binary" in attrs
    assert "*.csv text eol=lf" in attrs and "*.toml text eol=lf" in attrs


@pytest.mark.parametrize("name,attr", [("policy.toml", "POLICY_TOML"), ("items.toml", "ITEMS_TOML"),
                                       ("lexicon.toml", "LEXICON_TOML")])
def test_config_examples_are_the_built_ins(name, attr):
    import importlib

    mod = {"POLICY_TOML": "policy", "ITEMS_TOML": "items", "LEXICON_TOML": "lexicon"}[attr]
    text = getattr(importlib.import_module(f"hcahps_lab.{mod}"), attr)
    assert (EX / name).read_text(encoding="utf-8") == text


def test_check_on_committed_inputs_reports_every_planted_finding(capsys):
    argv = ["check", str(EX / "returns.csv"), "--sent", str(EX / "sent.csv"),
            "--policy", str(EX / "policy.toml"), "--items", str(EX / "items.toml")]
    assert main(argv) == 1
    assert capsys.readouterr().out == (EX / "out" / "issues.csv").read_text(encoding="utf-8")


def test_text_report_on_committed_inputs_matches(capsys):
    assert main(["report", str(EX / "returns.csv"), "--sent", str(EX / "sent.csv"),
                 "--lexicon", str(EX / "lexicon.toml")]) == 0
    assert capsys.readouterr().out == (EX / "out" / "report.txt").read_text(encoding="utf-8")


def test_html_report_on_committed_inputs_matches(tmp_path):
    out = tmp_path / "r.html"
    assert main(["report", str(EX / "returns.csv"), "--sent", str(EX / "sent.csv"),
                 "--format", "html", "-o", str(out)]) == 0
    assert out.read_bytes() == (EX / "out" / "report.html").read_bytes()


def test_png_screenshots_exist_and_are_real_pngs():
    for name in ("overview-light.png", "trends-dark.png"):
        data = (ROOT / "docs" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 20_000
