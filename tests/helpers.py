"""Small builders for tests: clean rows, written CSVs, a quick analysis run."""

from __future__ import annotations

import csv
from pathlib import Path

from hcahps_lab.analysis import Analysis, analyze
from hcahps_lab.items import load_items
from hcahps_lab.lexicon import load_lexicon
from hcahps_lab.loader import BASE_COLUMNS, load
from hcahps_lab.model import Dataset
from hcahps_lab.policy import Policy, load_policy

SCHEMA = load_items()
POLICY = load_policy()
LEX = load_lexicon()
HEADER = [*BASE_COLUMNS, *SCHEMA.item_ids, "comment"]

CLEAN = {
    "survey_id": "S1", "unit": "MS-A", "service_line": "Medicine",
    "discharge_date": "2026-03-02", "return_date": "2026-03-20",
    "q_nurse_courtesy": "4", "q_nurse_listen": "4", "q_nurse_explain": "3",
    "q_doc_courtesy": "4", "q_doc_listen": "3", "q_doc_explain": "4",
    "g_call_button": "1", "q_call_button_wait": "4",
    "g_bathroom_help": "2", "q_bathroom_wait": "",
    "g_new_medicine": "1", "q_med_purpose": "3", "q_med_effects": "2",
    "g_had_pain": "2", "q_pain_controlled": "", "q_pain_staff": "",
    "q_room_clean": "4", "q_quiet_night": "2",
    "q_discharge_plan": "1", "q_discharge_symptoms": "2",
    "q_overall": "9", "q_recommend": "4", "comment": "",
}


def row(**over: str) -> dict[str, str]:
    out = dict(CLEAN)
    out.update(over)
    return out


def rows(n: int, **over: str) -> list[dict[str, str]]:
    """n clean rows with unique ids."""
    return [row(survey_id=f"S{i}", **over) for i in range(1, n + 1)]


def write_returns(path: Path, data: list[dict[str, str]], header: list[str] | None = None) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, header or HEADER, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(data)
    return path


def write_sent(path: Path, pairs: list[tuple[str, str]]) -> Path:
    path.write_text("unit,sent\n" + "".join(f"{u},{n}\n" for u, n in pairs), encoding="utf-8")
    return path


def dataset(tmp_path: Path, data: list[dict[str, str]], policy: Policy = POLICY,
            sent: list[tuple[str, str]] | None = None) -> Dataset:
    p = write_returns(tmp_path / "returns.csv", data)
    s = write_sent(tmp_path / "sent.csv", sent) if sent is not None else None
    return load(p, SCHEMA, policy, s)


def run(tmp_path: Path, data: list[dict[str, str]], policy: Policy = POLICY,
        sent: list[tuple[str, str]] | None = None) -> Analysis:
    return analyze(dataset(tmp_path, data, policy, sent), SCHEMA, policy, LEX)


def rules_of(ds: Dataset) -> list[str]:
    return [i.rule for i in ds.issues]
