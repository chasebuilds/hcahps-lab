"""The command line: every subcommand, exit codes, error messages."""

import csv
import io
import json
from pathlib import Path

import pytest
from helpers import row, rows, write_returns, write_sent

from hcahps_lab import __version__
from hcahps_lab.cli import build_parser, main
from hcahps_lab.items import ITEMS_TOML
from hcahps_lab.lexicon import LEXICON_TOML
from hcahps_lab.policy import POLICY_TOML
from hcahps_lab.rules import RULES

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
RET, SENT = str(EX / "returns.csv"), str(EX / "sent.csv")


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and f"hcahps-lab {__version__}" in capsys.readouterr().out


def test_a_subcommand_is_required():
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2


def test_parser_prog():
    assert build_parser().prog == "hcahps-lab"


def test_rules_lists_all_eleven(capsys):
    assert main(["rules"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 11 and out[0].startswith("HC001") and out[-1].startswith("HC011")


@pytest.mark.parametrize("cmd,text", [("policy", POLICY_TOML), ("items", ITEMS_TOML),
                                      ("lexicon", LEXICON_TOML)])
def test_config_printers(capsys, cmd, text):
    assert main([cmd]) == 0 and capsys.readouterr().out == text


@pytest.mark.parametrize("cmd,text", [("policy", POLICY_TOML), ("items", ITEMS_TOML),
                                      ("lexicon", LEXICON_TOML)])
def test_config_printers_write_files(tmp_path, cmd, text):
    out = tmp_path / "x.toml"
    assert main([cmd, "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == text and b"\r" not in out.read_bytes()


def test_demo_writes_inputs_and_outputs(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d")]) == 0
    assert "wrote 9 files" in capsys.readouterr().out
    names = sorted(p.relative_to(tmp_path / "d").as_posix() for p in (tmp_path / "d").rglob("*")
                   if p.is_file())
    assert names == ["items.toml", "lexicon.toml", "out/issues.csv", "out/report.html",
                     "out/report.json", "out/report.txt", "policy.toml", "returns.csv",
                     "sent.csv"]


def test_demo_inputs_only(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d"), "--inputs-only"]) == 0
    assert "wrote 5 files" in capsys.readouterr().out
    assert not (tmp_path / "d" / "out").exists()


def test_check_exits_one_with_errors(capsys):
    assert main(["check", RET, "--sent", SENT]) == 1
    rows_ = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(rows_) == 79 and {r["rule"] for r in rows_} == set(RULES)


def test_check_without_sent_has_no_hc011(capsys):
    assert main(["check", RET]) == 1
    assert "HC011" not in capsys.readouterr().out


@pytest.mark.parametrize("rule,n", [("HC001", 6), ("HC004", 4), ("hc010", 6), ("HC011", 1)])
def test_check_rule_filter(capsys, rule, n):
    main(["check", RET, "--sent", SENT, "--rule", rule])
    got = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(got) == n and {r["rule"] for r in got} == {rule.upper()}


def test_check_warning_only_filter_exits_zero(capsys):
    assert main(["check", RET, "--rule", "HC005"]) == 0
    capsys.readouterr()


def test_check_unknown_rule(capsys):
    assert main(["check", RET, "--rule", "HC999"]) == 2
    assert "unknown rule" in capsys.readouterr().err


def test_check_clean_file_exits_zero(tmp_path, capsys):
    p = write_returns(tmp_path / "r.csv", rows(3))
    assert main(["check", str(p)]) == 0
    assert capsys.readouterr().out.startswith("file,line,survey_id,rule,severity,field,text")


def test_check_writes_to_output_file(tmp_path):
    out = tmp_path / "i.csv"
    assert main(["check", RET, "--sent", SENT, "-o", str(out)]) == 1
    assert len(out.read_text(encoding="utf-8").splitlines()) == 80


def test_report_text_default(capsys):
    assert main(["report", RET, "--sent", SENT]) == 0
    out = capsys.readouterr().out
    assert out.startswith("hcahps-lab") and "Story: ORTHO" in out


def test_report_json_parses(capsys):
    assert main(["report", RET, "--sent", SENT, "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["tool"] == "hcahps-lab" and data["totals"]["issues"] == 79


def test_report_html_is_a_document(tmp_path):
    out = tmp_path / "r.html"
    assert main(["report", RET, "--sent", SENT, "--format", "html", "-o", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>") and "<svg" in text and "\r" not in text


def test_report_accepts_edited_config(tmp_path, capsys):
    pol = tmp_path / "p.toml"
    pol.write_text(POLICY_TOML.replace("min_n = 30", "min_n = 500"), encoding="utf-8")
    assert main(["report", RET, "--policy", str(pol)]) == 0
    assert "Cells under n=500 are suppressed" in capsys.readouterr().out


def test_report_accepts_edited_lexicon(tmp_path, capsys):
    lex = tmp_path / "l.toml"
    lex.write_text(LEXICON_TOML.replace('"noise", "noisy"', '"zzznope", "noisy"'),
                   encoding="utf-8")
    assert main(["report", RET, "--lexicon", str(lex), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["comments"]["themes"][0]["n"] > 0


def test_report_accepts_edited_items(tmp_path, capsys):
    items = tmp_path / "i.toml"
    items.write_text(ITEMS_TOML, encoding="utf-8")
    assert main(["report", RET, "--items", str(items)]) == 0
    capsys.readouterr()


@pytest.mark.parametrize("argv,msg", [
    (["report", "nope.csv"], "cannot read"),
    (["report", RET, "--policy", "nope.toml"], "cannot read policy"),
    (["report", RET, "--items", "nope.toml"], "cannot read item map"),
    (["report", RET, "--lexicon", "nope.toml"], "cannot read lexicon"),
    (["report", RET, "--sent", "nope.csv"], "cannot read"),
])
def test_input_errors_exit_two(capsys, argv, msg):
    assert main(argv) == 2
    assert msg in capsys.readouterr().err


def test_bad_policy_value_exits_two(tmp_path, capsys):
    pol = tmp_path / "p.toml"
    pol.write_text(POLICY_TOML.replace("min_n = 30", "min_n = 0"), encoding="utf-8")
    assert main(["report", RET, "--policy", str(pol)]) == 2
    assert "min_n" in capsys.readouterr().err


def test_missing_column_exits_two(tmp_path, capsys):
    p = tmp_path / "r.csv"
    p.write_text("survey_id,unit\nA,MS-A\n", encoding="utf-8")
    assert main(["report", str(p)]) == 2
    assert "missing column" in capsys.readouterr().err


def test_sent_file_option(tmp_path, capsys):
    r = write_returns(tmp_path / "r.csv", rows(4))
    s = write_sent(tmp_path / "s.csv", [("MS-A", "2")])
    assert main(["check", str(r), "--sent", str(s)]) == 1
    assert "HC011" in capsys.readouterr().out


def test_cli_output_files_use_lf(tmp_path):
    out = tmp_path / "r.txt"
    main(["report", RET, "-o", str(out)])
    assert b"\r" not in out.read_bytes()


def test_python_dash_m_entry_point():
    import subprocess
    import sys

    p = subprocess.run([sys.executable, "-m", "hcahps_lab", "rules"], capture_output=True,
                       text=True, cwd=ROOT, env={**__import__("os").environ,
                                                 "PYTHONPATH": str(ROOT / "src")})
    assert p.returncode == 0 and "HC011" in p.stdout


def test_row_helper_roundtrip_for_cli(tmp_path, capsys):
    p = write_returns(tmp_path / "r.csv", [row(q_overall="11")])
    assert main(["check", str(p)]) == 1
    assert "HC002" in capsys.readouterr().out
