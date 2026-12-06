"""Policy parsing and validation."""

import pytest

from hcahps_lab.policy import POLICY_TOML, PolicyError, load_policy, parse_policy


def with_line(key, value):
    lines = [ln for ln in POLICY_TOML.splitlines() if not ln.startswith(key + " ")]
    return "\n".join([*lines, f"{key} = {value}"]) + "\n"


def test_default_policy_values():
    p = load_policy()
    assert (p.min_n, p.max_return_days, p.fdr_q, p.sigma, p.run_length) == (30, 42, 0.05, 3.0, 6)
    assert p.units == ("MS-A", "MS-B", "TELE", "ORTHO", "ICU", "ONC", "REHAB")
    assert (p.examples, p.snippet_chars) == (3, 90)


def test_default_policy_is_the_built_in_text():
    assert parse_policy(POLICY_TOML) == load_policy()


def test_policy_name_says_illustrative():
    assert "illustrative" in load_policy().name.lower()


@pytest.mark.parametrize("key,value,attr", [
    ("min_n", 10, "min_n"), ("max_return_days", 60, "max_return_days"),
    ("fdr_q", 0.1, "fdr_q"), ("sigma", 2, "sigma"), ("run_length", 8, "run_length"),
    ("examples", 0, "examples"), ("snippet_chars", 50, "snippet_chars")])
def test_values_can_be_changed(key, value, attr):
    assert getattr(parse_policy(with_line(key, value)), attr) == value


def test_units_can_be_changed():
    p = parse_policy(with_line("units", '["A", " B "]'))
    assert p.units == ("A", "B")


@pytest.mark.parametrize("key,value", [
    ("min_n", 0), ("min_n", -1), ("min_n", 2.5), ("min_n", '"x"'), ("min_n", "true"),
    ("max_return_days", 0), ("fdr_q", 0), ("fdr_q", 1.5), ("fdr_q", '"x"'),
    ("sigma", 0), ("sigma", 11), ("run_length", 1), ("run_length", 2.5),
    ("examples", -1), ("snippet_chars", 5), ("name", '""'), ("name", "3"),
    ("units", "[]"), ("units", '[""]'), ("units", '["A", "A"]'), ("units", '"A"'),
    ("units", "[1, 2]")])
def test_bad_values_are_rejected(key, value):
    with pytest.raises(PolicyError):
        parse_policy(with_line(key, value))


@pytest.mark.parametrize("key", ["name", "min_n", "max_return_days", "fdr_q", "sigma",
                                 "run_length", "examples", "snippet_chars", "units"])
def test_missing_key_is_rejected(key):
    lines = [ln for ln in POLICY_TOML.splitlines() if not ln.startswith(key + " ")]
    with pytest.raises(PolicyError, match="missing policy key"):
        parse_policy("\n".join(lines))


def test_unknown_key_is_rejected():
    with pytest.raises(PolicyError, match="unknown policy key: bogus"):
        parse_policy(POLICY_TOML + "bogus = 1\n")


def test_invalid_toml_is_a_policy_error():
    with pytest.raises(PolicyError, match="not valid TOML"):
        parse_policy("this is = = not toml")


def test_load_policy_reads_a_file(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text(with_line("min_n", 12), encoding="utf-8")
    assert load_policy(f).min_n == 12


def test_load_policy_missing_file(tmp_path):
    with pytest.raises(PolicyError, match="cannot read policy"):
        load_policy(tmp_path / "nope.toml")


def test_policy_is_frozen():
    with pytest.raises(AttributeError):
        load_policy().min_n = 5
