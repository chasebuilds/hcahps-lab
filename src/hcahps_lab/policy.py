"""Policy: the small set of numbers and unit names a program sets for itself."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

POLICY_TOML = """# hcahps-lab policy. Illustrative values: set them to your own program's choices.
name = "Example survey policy (illustrative)"
# Cells with fewer responses than this are suppressed (the count is shown, the rate is not).
min_n = 30
# A return more than this many days after discharge is flagged (HC005).
max_return_days = 42
# Unit comparisons with a Benjamini-Hochberg q below this are marked. Exploratory only.
fdr_q = 0.05
# p-chart limits are the center line plus or minus this many sigma.
sigma = 3.0
# A run of this many consecutive months on one side of the center line is a signal.
run_length = 6
# Example comment snippets kept per theme, and the longest snippet.
examples = 3
snippet_chars = 90
# Allowed unit codes. A return from any other unit is flagged (HC003) and dropped.
units = ["MS-A", "MS-B", "TELE", "ORTHO", "ICU", "ONC", "REHAB"]
"""


class PolicyError(ValueError):
    """The policy file is unreadable or has a bad value."""


@dataclass(frozen=True)
class Policy:
    name: str
    min_n: int
    max_return_days: int
    fdr_q: float
    sigma: float
    run_length: int
    examples: int
    snippet_chars: int
    units: tuple[str, ...]


def parse_policy(text: str) -> Policy:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise PolicyError(f"policy is not valid TOML: {e}") from e
    known = {"name", "min_n", "max_return_days", "fdr_q", "sigma", "run_length", "examples",
             "snippet_chars", "units"}
    extra = sorted(set(raw) - known)
    if extra:
        raise PolicyError(f"unknown policy key: {extra[0]}")
    missing = sorted(known - set(raw))
    if missing:
        raise PolicyError(f"missing policy key: {missing[0]}")

    def whole(key: str, low: int) -> int:
        v = raw[key]
        if isinstance(v, bool) or not isinstance(v, int) or v < low:
            raise PolicyError(f"{key} must be a whole number of at least {low}")
        return v

    def num(key: str, low: float, high: float) -> float:
        v = raw[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low < v <= high:
            raise PolicyError(f"{key} must be above {low:g} and at most {high:g}")
        return float(v)

    if not isinstance(raw["name"], str) or not raw["name"].strip():
        raise PolicyError("name must be a non-empty string")
    units = raw["units"]
    if (not isinstance(units, list) or not units
            or not all(isinstance(u, str) and u.strip() for u in units)):
        raise PolicyError("units must be a non-empty list of unit codes")
    if len({u.strip() for u in units}) != len(units):
        raise PolicyError("units has a repeated code")
    return Policy(
        name=raw["name"].strip(), min_n=whole("min_n", 1),
        max_return_days=whole("max_return_days", 1), fdr_q=num("fdr_q", 0, 1),
        sigma=num("sigma", 0, 10), run_length=whole("run_length", 2),
        examples=whole("examples", 0), snippet_chars=whole("snippet_chars", 20),
        units=tuple(u.strip() for u in units))


def load_policy(path: str | Path | None = None) -> Policy:
    if path is None:
        return parse_policy(POLICY_TOML)
    try:
        return parse_policy(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise PolicyError(f"cannot read policy {path}: {e.strerror}") from e
