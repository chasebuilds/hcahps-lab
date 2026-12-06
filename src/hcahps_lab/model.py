"""Row and finding types shared by the loader and the analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Survey:
    line: int
    survey_id: str
    unit: str
    service_line: str
    discharge: date | None
    returned: date | None
    answers: dict[str, int]
    comment: str
    excluded: str | None = None


@dataclass(frozen=True)
class Issue:
    file: str
    line: int
    survey: str
    rule: str
    severity: str
    field: str
    text: str


@dataclass
class Dataset:
    surveys: list[Survey]
    sent: dict[str, int]
    issues: list[Issue] = field(default_factory=list)
    rows_read: int = 0

    @property
    def included(self) -> list[Survey]:
        return [s for s in self.surveys if s.excluded is None]


def returns_by_unit(surveys: list[Survey]) -> dict[str, int]:
    """Returns per unit for the response rate: every return except a duplicate copy or an
    unknown unit. An all-blank return still counts as returned."""
    out: dict[str, int] = {}
    for s in surveys:
        if s.excluded not in ("duplicate", "unknown_unit"):
            out[s.unit] = out.get(s.unit, 0) + 1
    return out
