"""Repo hygiene: no em dash, no local paths, synthetic-looking data, packaging metadata."""

import csv
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "build", "dist", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv"}
TEXT_EXT = {".py", ".md", ".toml", ".csv", ".json", ".txt", ".html", ".yml", ".yaml", ".cfg",
            ".gitignore", ".gitattributes", ""}
EM_DASH = chr(0x2014)
LOCAL_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|[\\/](Users|home)[\\/]")


def text_files():
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS or part.endswith(".egg-info")
                                  for part in p.relative_to(ROOT).parts):
            continue
        if p.suffix in TEXT_EXT or p.name in {"LICENSE", ".gitignore", ".gitattributes"}:
            out.append(p)
    return sorted(out)


FILES = text_files()


def test_found_text_files():
    names = {p.name for p in FILES}
    assert {"README.md", "pyproject.toml", "LICENSE", "ci.yml", "issues.csv", "returns.csv",
            "sent.csv", "items.toml", "lexicon.toml", "policy.toml", "report.html",
            "report.json", "report.txt", "example-report.html"} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_em_dash(path):
    assert EM_DASH not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_unix_line_endings(path):
    assert b"\r" not in path.read_bytes()


PUBLIC = [p for p in FILES
          if p.relative_to(ROOT).parts[0] in ("docs", "examples") or p.name == "README.md"]


@pytest.mark.parametrize("path", PUBLIC, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_local_paths_in_public_files(path):
    assert not LOCAL_PATH.search(path.read_text(encoding="utf-8"))


def test_local_path_regex_works():
    assert LOCAL_PATH.search("C:" + chr(92) + "x")
    assert LOCAL_PATH.search("/" + "home" + "/x")
    assert not LOCAL_PATH.search("https://github.com/chasebuilds/hcahps-lab")
    assert not LOCAL_PATH.search("HC005: return far after discharge")


SRC = sorted((ROOT / "src" / "hcahps_lab").glob("*.py"))


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_no_builtin_hash_in_source(path):
    text = path.read_text(encoding="utf-8")
    assert "hash" + "(" not in text and "random.seed(" not in text


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_stdlib_only_imports(path):
    import sys

    allowed = set(sys.stdlib_module_names) | {"hcahps_lab", "__future__"}
    for m in re.finditer(r"^(?:from|import)\s+([A-Za-z_][\w]*)", path.read_text(encoding="utf-8"),
                         re.M):
        assert m.group(1) in allowed, m.group(1)


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_is_typed_with_future_annotations(path):
    if path.name in ("__init__.py", "__main__.py"):
        pytest.skip("no annotations here")
    assert "from __future__ import annotations" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_has_a_docstring_or_is_tiny(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith('"""') or len(text) < 100


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_never_names_a_local_path(path):
    assert not LOCAL_PATH.search(path.read_text(encoding="utf-8"))


def test_generator_uses_an_explicit_seeded_random():
    text = (ROOT / "src" / "hcahps_lab" / "demo.py").read_text(encoding="utf-8")
    assert "random.Random(seed)" in text
    assert "import time" not in text and "datetime.now" not in text and "today(" not in text


def test_tests_never_seed_with_hash():
    for p in (ROOT / "tests").glob("*.py"):
        text = p.read_text(encoding="utf-8")
        bad = "hash" + "("
        assert "seed(" + bad not in text and "Random(" + bad not in text


def _rows(name):
    with (ROOT / "examples" / "demo" / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_demo_ids_look_synthetic():
    rows = _rows("returns.csv")
    assert len(rows) > 2000
    assert all(re.fullmatch(r"S\d{6}", r["survey_id"]) for r in rows)


def test_demo_has_no_patient_columns():
    for name in ("returns.csv", "sent.csv"):
        head = (ROOT / "examples" / "demo" / name).read_text(encoding="utf-8").splitlines()[0]
        for word in ("name", "mrn", "dob", "birth", "address", "phone", "email", "patient"):
            assert word not in head.lower()


def test_demo_units_are_generic_codes():
    units = {r["unit"] for r in _rows("returns.csv")}
    assert {"MS-A", "MS-B", "TELE", "ORTHO", "ICU", "ONC", "REHAB"} <= units


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\(?\d{3}\)?[-. ]?)?\d{3}[-. ]\d{4}(?!\d)")


@pytest.mark.parametrize("path", PUBLIC, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_only_obviously_fake_emails_and_phones(path):
    text = path.read_text(encoding="utf-8")
    assert all(m.endswith("@example.org") for m in EMAIL.findall(text))
    assert all(m.startswith("555-01") for m in PHONE.findall(text))


@pytest.mark.parametrize("name", ["report.html", "report.json", "report.txt", "issues.csv"])
def test_outputs_carry_no_email_or_phone_at_all(name):
    text = (ROOT / "examples" / "demo" / "out" / name).read_text(encoding="utf-8")
    assert not EMAIL.search(text) and not PHONE.search(text)


def test_docs_report_carries_no_email_or_phone_at_all():
    text = (ROOT / "docs" / "example-report.html").read_text(encoding="utf-8")
    assert not EMAIL.search(text) and not PHONE.search(text)


def test_readme_says_synthetic_plainly():
    text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert "All data in this repository is synthetic" in text
    assert "no real patient" in text.lower() and "protected health information" in text.lower()
    assert "Not clinical decision support" in text


def test_readme_states_the_scope_wording():
    text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").lower().split())
    for s in ("modeled on hcahps-style composites", "not the official survey",
              "not the official cms patient-mix or mode adjustment", "not star ratings",
              "no vendor percentile benchmarks", "exploratory", "your own program's"):
        assert s in text, s


BANNED = "compl" + "ian"
WORDING = [ROOT / "README.md", ROOT / "docs" / "example-report.html",
           ROOT / "examples" / "demo" / "out" / "report.html",
           ROOT / "examples" / "demo" / "out" / "report.txt",
           ROOT / "examples" / "demo" / "out" / "report.json",
           ROOT / "examples" / "demo" / "policy.toml", ROOT / "examples" / "demo" / "items.toml",
           ROOT / "examples" / "demo" / "lexicon.toml", ROOT / "examples" / "demo" / "returns.csv",
           *sorted((ROOT / "src").rglob("*.py")),
           *[p for p in sorted((ROOT / "tests").glob("*.py")) if p.name != "test_hygiene.py"]]


@pytest.mark.parametrize("path", WORDING, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_banned_wording(path):
    assert BANNED not in path.read_text(encoding="utf-8").lower()


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_long_hex_or_base64_blobs(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        text = re.sub(r"#[0-9a-fA-F]{3,8}", "", text)
    assert not re.search(r"\b[0-9a-fA-F]{32,}\b", text)
    assert not re.search(r"[A-Za-z0-9+/]{40,}={0,2}", text.replace("-", " ").replace("_", " "))


@pytest.fixture(scope="module")
def pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_pyproject_script_and_python(pyproject):
    assert pyproject["project"]["scripts"]["hcahps-lab"] == "hcahps_lab.cli:main"
    assert pyproject["project"]["requires-python"] == ">=3.11"
    assert pyproject["project"]["dependencies"] == []
    assert pyproject["build-system"]["build-backend"] == "setuptools.build_meta"


def test_pyproject_identity(pyproject):
    assert pyproject["project"]["authors"] == [{"name": "chasebuilds"}]
    assert pyproject["project"]["urls"]["Homepage"] == "https://github.com/chasebuilds/hcahps-lab"
    assert pyproject["project"]["name"] == "hcahps-lab"


def test_pytest_config(pyproject):
    ini = pyproject["tool"]["pytest"]["ini_options"]
    assert ini["pythonpath"] == ["src"]
    assert "-q" not in ini.get("addopts", "")


def test_ruff_excludes_build_dist(pyproject):
    assert {"build", "dist"} <= set(pyproject["tool"]["ruff"]["extend-exclude"])


def test_license_text():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    assert "Copyright (c) 2026 chasebuilds" in text


def test_ci_workflow():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for s in ("ubuntu-latest", "windows-latest", '"3.11"', '"3.14"', "actions/checkout@v7",
              "actions/setup-python@v7", "contents: read", "ruff check .", "pytest"):
        assert s in ci, s
    assert " -q" not in ci


def test_gitignore_covers_caches():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for s in (".venv/", "__pycache__/", ".pytest_cache/", ".ruff_cache/", "*.egg-info/"):
        assert s in text


def test_gitattributes_normalizes_line_endings():
    assert "text=auto eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_version_matches(pyproject):
    from hcahps_lab import __version__

    assert pyproject["project"]["version"] == __version__


def test_no_double_q_flag_anywhere():
    for p in FILES:
        if p.suffix in (".md", ".yml", ".toml"):
            assert " -qq" not in p.read_text(encoding="utf-8"), p.name


def test_all_source_modules_present():
    assert {p.name for p in SRC} == {
        "__init__.py", "__main__.py", "_style.py", "analysis.py", "cli.py", "comments.py",
        "demo.py", "html_report.py", "items.py", "lexicon.py", "loader.py", "model.py",
        "pii.py", "policy.py", "reports.py", "rules.py", "stats.py"}


def test_no_stray_build_artifacts_listed_as_text():
    assert not any(p.name.endswith(".egg-info") for p in FILES)


def test_readme_urls_are_allowlisted():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for url in re.findall(r"https?://[^\s)\]>\"'`]+", text):
        assert url.startswith(("https://github.com/chasebuilds/", "https://img.shields.io/",
                               "https://chasebuilds.github.io/", "http://example.org/")), url


def test_drive_letter_regex_matches_paths_not_urls():
    rx = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]")
    assert rx.search("C:" + chr(92) + "Users") and rx.search("d:/x")
    assert not rx.search("https://example.org/a")


def test_item_labels_are_not_copied_survey_wording():
    text = (ROOT / "examples" / "demo" / "items.toml").read_text(encoding="utf-8").lower()
    assert "paraphrase" in text and "not official survey wording" in text
