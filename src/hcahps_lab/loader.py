"""Read the returns CSV and the optional sent-count CSV, apply the data-quality rules.

Excluded from every rate: the later copy of a duplicate survey id (HC001), a return from an
unknown unit (HC003) and a return with every item blank (HC009). A bad answer (HC002, HC007)
and a follow-up answered past a "no" gate (HC008) is set to missing and the rest of the row is
kept. A row with no usable discharge date (HC006, or an unreadable one under HC007) stays in
the unit and service-line tables and is left out of the month, quarter and weekday tables.
"""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

from hcahps_lab.items import Schema
from hcahps_lab.model import Dataset, Issue, Survey, returns_by_unit
from hcahps_lab.pii import pii_kinds, redact
from hcahps_lab.policy import Policy
from hcahps_lab.rules import RULES

BASE_COLUMNS = ("survey_id", "unit", "service_line", "discharge_date", "return_date")
RETURNS_NAME = "returns.csv"
SENT_NAME = "sent.csv"
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")
INT_RX = re.compile(r"-?\d+")


class InputError(ValueError):
    """An input file is missing, unreadable or lacks a required column."""


def _read(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            rows = [{k: (v or "") for k, v in r.items() if k is not None} for r in reader]
            return [h.strip() for h in (reader.fieldnames or [])], rows
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from e
    except UnicodeDecodeError as e:
        raise InputError(f"{path} is not UTF-8 text") from e
    except csv.Error as e:
        raise InputError(f"{path} is not a readable CSV: {e}") from e


def parse_date(text: str) -> date | None:
    """An ISO date, or None when the text is not one."""
    text = text.strip()
    if not DATE_RX.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def load(returns_path: str | Path, schema: Schema, policy: Policy,
         sent_path: str | Path | None = None) -> Dataset:
    header, raw = _read(returns_path)
    need = [*BASE_COLUMNS, *schema.item_ids]
    missing = [c for c in need if c not in header]
    if missing:
        raise InputError(f"{returns_path} is missing column(s): {', '.join(missing)}")
    name = RETURNS_NAME
    issues: list[Issue] = []

    def flag(line: int, sid: str, rule: str, field: str, text: str) -> None:
        issues.append(Issue(name, line, sid, rule, RULES[rule].severity, field, text))

    surveys: list[Survey] = []
    seen: set[str] = set()
    for i, r in enumerate(raw):
        line = i + 2
        sid = r["survey_id"].strip()
        if sid and sid in seen:
            flag(line, sid, "HC001", "survey_id", f"survey id {sid} already appeared")
            surveys.append(Survey(line, sid, r["unit"].strip(), "", None, None, {}, "",
                                  "duplicate"))
            continue
        seen.add(sid)
        unit = r["unit"].strip()
        s = Survey(line, sid, unit, r["service_line"].strip(), None, None, {}, "")
        if unit not in policy.units:
            flag(line, sid, "HC003", "unit", f"unit {unit!r} is not in the policy list")
            s.excluded = "unknown_unit"
        for col in ("discharge_date", "return_date"):
            text = r[col].strip()
            if not text:
                if col == "discharge_date":
                    flag(line, sid, "HC006", col, "discharge date is blank")
                continue
            d = parse_date(text)
            if d is None:
                flag(line, sid, "HC007", col, f"{text!r} is not a date (YYYY-MM-DD)")
            elif col == "discharge_date":
                s.discharge = d
            else:
                s.returned = d
        if s.discharge and s.returned:
            gap = (s.returned - s.discharge).days
            if gap < 0:
                flag(line, sid, "HC004", "return_date",
                     f"returned {-gap} day(s) before discharge")
            elif gap > policy.max_return_days:
                flag(line, sid, "HC005", "return_date",
                     f"returned {gap} days after discharge (policy {policy.max_return_days})")
        blank = 0
        for item in schema.items:
            text = r[item.id].strip()
            if not text:
                blank += 1
            elif not INT_RX.fullmatch(text):
                flag(line, sid, "HC007", item.id, f"{text!r} is not a whole number")
            elif int(text) not in schema.scales[item.scale].values:
                flag(line, sid, "HC002", item.id, f"{int(text)} is outside the {item.scale} scale")
            else:
                s.answers[item.id] = int(text)
        for item in schema.items:
            if item.gate and item.id in s.answers and item.gate in s.answers:
                if s.answers[item.gate] != item.gate_value:
                    flag(line, sid, "HC008", item.id,
                         f"answered although {item.gate} is {s.answers[item.gate]}")
                    del s.answers[item.id]
        if blank == len(schema.items):
            flag(line, sid, "HC009", "items", "every item is blank")
            s.excluded = s.excluded or "all_blank"
        comment = r.get("comment", "")
        kinds = pii_kinds(comment)
        if kinds:
            flag(line, sid, "HC010", "comment",
                 f"comment has a likely {' and '.join(kinds)} shape; redacted")
        s.comment = redact(comment).strip()
        surveys.append(s)

    sent = _load_sent(sent_path, policy) if sent_path else {}
    counts = returns_by_unit(surveys)
    if sent_path:
        for line, (unit, n_sent) in _sent_lines(sent_path):
            if counts.get(unit, 0) > n_sent:
                issues.append(Issue(SENT_NAME, line, "", "HC011", RULES["HC011"].severity,
                                    "sent", f"{unit}: sent {n_sent} but {counts[unit]} returns"))
    issues.sort(key=lambda x: (x.file != name, x.file, x.line, x.rule, x.field))
    return Dataset(surveys, sent, issues, len(raw))


def _sent_lines(path: str | Path) -> list[tuple[int, tuple[str, int]]]:
    header, rows = _read(path)
    if "unit" not in header or "sent" not in header:
        raise InputError(f"{path} needs the columns unit and sent")
    out = []
    for i, r in enumerate(rows):
        text = r["sent"].strip()
        if not text.isdigit():
            raise InputError(f"{path} line {i + 2}: sent must be a whole number")
        out.append((i + 2, (r["unit"].strip(), int(text))))
    return out


def _load_sent(path: str | Path, policy: Policy) -> dict[str, int]:
    out: dict[str, int] = {}
    for line, (unit, n) in _sent_lines(path):
        if unit not in policy.units:
            raise InputError(f"{path} line {line}: unknown unit {unit!r}")
        if unit in out:
            raise InputError(f"{path} line {line}: unit {unit} appears twice")
        out[unit] = n
    return out
