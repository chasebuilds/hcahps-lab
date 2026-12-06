"""Seeded synthetic survey returns with every rule planted a known number of times.

Every value is invented. Each return draws a latent satisfaction level, a quality score per
composite, and item answers from those scores, so the composites relate to the overall rating.
One story is planted: from 2026-04-01 the ORTHO unit's quiet-at-night item drops, and noise
comments rise there. Rule plants go on distinct, otherwise clean rows, so each rule fires exactly
its planted count and nothing else fires.
"""

from __future__ import annotations

import csv
import io
import random
from datetime import date, timedelta
from pathlib import Path

from hcahps_lab.analysis import analyze
from hcahps_lab.items import ITEMS_TOML, Schema, load_items
from hcahps_lab.lexicon import LEXICON_TOML, load_lexicon
from hcahps_lab.loader import BASE_COLUMNS, load
from hcahps_lab.policy import POLICY_TOML, load_policy
from hcahps_lab.reports import issues_csv, to_json, to_text

SEED = 20260518
START = date(2026, 1, 1)
DAYS = 273
STORY_UNIT = "ORTHO"
STORY_START = date(2026, 4, 1)
STORY_ITEM = "q_quiet_night"
STORY_DROP = 1.9

PLANTED = {"HC001": 6, "HC002": 9, "HC003": 5, "HC004": 4, "HC005": 7, "HC006": 8, "HC007": 10,
           "HC008": 12, "HC009": 11, "HC010": 6, "HC011": 1}

# unit: (returns, {service line: weight}, {composite: shift in sd units}, response rate)
UNITS: dict[str, tuple[int, dict[str, float], dict[str, float], float]] = {
    "MS-A": (480, {"Medicine": 0.6, "Surgery": 0.4}, {}, 0.31),
    "MS-B": (440, {"Medicine": 0.5, "Surgery": 0.5},
             {"nurse_communication": 0.15, "medicine_information": -0.2}, 0.28),
    "TELE": (420, {"Cardiology": 0.7, "Medicine": 0.3},
             {"doctor_communication": 0.25, "responsiveness": 0.1}, 0.34),
    "ORTHO": (420, {"Orthopedics": 0.8, "Surgery": 0.2},
              {"pain_management": -0.25, "discharge_information": 0.2}, 0.30),
    "ICU": (300, {"Medicine": 0.5, "Surgery": 0.3, "Cardiology": 0.2},
            {"nurse_communication": 0.3, "environment": -0.25, "discharge_information": -0.15},
            0.22),
    "ONC": (260, {"Oncology": 0.9, "Medicine": 0.1},
            {"nurse_communication": 0.35, "doctor_communication": 0.3, "pain_management": 0.1},
            0.37),
    "REHAB": (24, {"Rehabilitation": 1.0}, {c: 0.4 for c in (
        "nurse_communication", "doctor_communication", "responsiveness", "medicine_information",
        "pain_management", "environment", "discharge_information")}, 0.40),
}
MU = {"nurse_communication": 0.55, "doctor_communication": 0.45, "responsiveness": 0.15,
      "medicine_information": 0.1, "pain_management": 0.3, "environment": 0.2,
      "discharge_information": 0.5}
ITEM_OFFSET = {"q_room_clean": 0.2, "q_quiet_night": -0.25}
OVERALL_W = {"nurse_communication": 0.50, "doctor_communication": 0.35, "responsiveness": 0.25,
             "medicine_information": 0.10, "pain_management": 0.25, "environment": 0.15,
             "discharge_information": 0.20}
GATE_YES = {"g_call_button": 0.85, "g_bathroom_help": 0.45, "g_new_medicine": 0.70,
            "g_had_pain": 0.65}
FREQ_CUTS = (-1.4, -0.7, 0.0)
YESNO_CUT = -0.5
ITEM_MISSING = 0.03
COMMENT_RATE = 0.42

# comment phrases: theme -> (negative, positive)
PHRASES: dict[str, tuple[list[str], list[str]]] = {
    "noise": (["It was too noisy at night and I could not sleep.",
               "Loud alarms and hallway talk kept me awake.",
               "The noise at night woke me again and again.",
               "Carts and alarms in the hallway were loud all night."], []),
    "call": (["I waited a long time after I pressed the call button.",
              "The call light went unanswered for far too long.",
              "Help was slow when I used the call button."],
             ["They came quickly when I used the call button.",
              "The call light was answered right away."]),
    "discharge": (["The discharge instructions were confusing and rushed.",
                   "I left without knowing which symptoms to watch for.",
                   "The paperwork for going home was unclear."],
                  ["The discharge instructions were clear and complete.",
                   "Going home was easy because the paperwork was explained well."]),
    "pain": (["My pain was awful and it took too long to get help.",
              "My pain was not controlled for hours.",
              "It was painful and nobody seemed to care about it."],
             ["My pain was controlled and the nurses were helpful.",
              "They kept my pain under control the whole time."]),
    "food": (["The food was cold and bland.", "Meals were late and the tray was cold.",
              "The dinner was bland and the portions were poor."],
             ["The meals were tasty and always warm.", "Breakfast was fresh and good."]),
    "kind": (["A few staff were rude and dismissive.",
              "One nurse was rude and did not listen."],
             ["My nurse was kind and caring.", "Everyone was friendly and respectful.",
              "The staff were gentle and so helpful."]),
    "generic": ([], ["Thank you to the whole team.", "Great care overall, I am grateful.",
                     "Everything went fine and the stay was good.", "Parking was hard to find.",
                     "The waiting room chairs were old."]),
}
THEME_BASE = {"noise": 0.03, "call": 0.11, "discharge": 0.11, "pain": 0.11, "food": 0.15,
              "kind": 0.19, "generic": 0.20}
THEME_COMPOSITE = {"call": "responsiveness", "discharge": "discharge_information",
                   "pain": "pain_management", "kind": "nurse_communication"}
BAD_VALUES = ["n/a", "abc", "2x", "?", "yes"]
PII_TAILS = [" Call me at 555-0142.", " You can email me at pat.sample@example.org.",
             " My number is 555-0187.", " Reach me at lee.demo@example.org.",
             " Text 555-0119 for details.", " Write to avery.test@example.org."]


def _freq(u: float) -> int:
    return 1 + sum(u >= c for c in FREQ_CUTS)


def _draw_return(rng: random.Random, unit: str, schema: Schema) -> tuple[date, dict[str, str],
                                                                       dict[str, float]]:
    cfg = UNITS[unit]
    day = START + timedelta(days=rng.randrange(DAYS))
    z = rng.gauss(0, 1)
    comps = [c.id for c in schema.composites]
    score = {c: 0.55 * z + 0.85 * rng.gauss(0, 1) + cfg[2].get(c, 0.0) for c in comps}
    vals: dict[str, str] = {}
    for it in schema.items:
        if it.role == "gate":
            vals[it.id] = "1" if rng.random() < GATE_YES[it.id] else "2"
    for it in schema.items:
        if it.role != "scored":
            continue
        if it.gate and vals.get(it.gate) != str(it.gate_value):
            vals[it.id] = ""
            continue
        u = (MU[it.composite] + score[it.composite] + ITEM_OFFSET.get(it.id, 0.0)
             + rng.gauss(0, 0.35))
        if unit == STORY_UNIT and it.id == STORY_ITEM and day >= STORY_START:
            u -= STORY_DROP
        if rng.random() < ITEM_MISSING:
            vals[it.id] = ""
        elif it.scale == "yesno":
            vals[it.id] = "1" if u > YESNO_CUT else "2"
        else:
            vals[it.id] = str(_freq(u))
    o = sum(OVERALL_W[c] * score[c] for c in comps) + 0.35 * z + rng.gauss(0, 0.5)
    rating = max(0, min(10, round(9.1 + 1.1 * o + rng.gauss(0, 0.4))))
    vals["q_overall"] = "" if rng.random() < ITEM_MISSING else str(rating)
    rec = 0.9 * o + rng.gauss(0, 0.6) + 0.8
    vals["q_recommend"] = ("" if rng.random() < ITEM_MISSING
                           else str(4 if rec > 0.2 else 3 if rec > -0.5 else 2 if rec > -1.3
                                    else 1))
    return day, vals, score


def _comment(rng: random.Random, vals: dict[str, str], score: dict[str, float]) -> str:
    if rng.random() >= COMMENT_RATE:
        return ""
    parts: list[str] = []
    for _ in range(rng.choice((1, 1, 2))):
        weights = dict(THEME_BASE)
        if vals.get("q_quiet_night") in ("1", "2"):
            weights["noise"] += 0.45
        theme = rng.choices(list(weights), list(weights.values()))[0]
        neg, pos = PHRASES[theme]
        comp = THEME_COMPOSITE.get(theme)
        bad = (theme == "noise" or (comp is not None and score[comp] < -0.2)
               or (theme == "food" and rng.random() < 0.35))
        pool = neg if (bad and neg) or not pos else pos
        parts.append(rng.choice(pool))
    return " ".join(parts)


def build_rows(seed: int = SEED) -> tuple[list[dict[str, str]], Schema]:
    rng = random.Random(seed)
    schema = load_items()
    rows: list[dict[str, str]] = []
    for unit, cfg in UNITS.items():
        lines = list(cfg[1])
        for _ in range(cfg[0]):
            day, vals, score = _draw_return(rng, unit, schema)
            line = rng.choices(lines, [cfg[1][k] for k in lines])[0]
            rows.append({"unit": unit, "service_line": line, "discharge_date": day.isoformat(),
                         "return_date": (day + timedelta(days=rng.randint(7, 35))).isoformat(),
                         **vals, "comment": _comment(rng, vals, score)})
    rows.sort(key=lambda r: (r["return_date"], r["unit"], r["discharge_date"]))
    for i, r in enumerate(rows):
        r["survey_id"] = f"S{100001 + i}"
    _plant(rng, rows, schema)
    return rows, schema


def _plant(rng: random.Random, rows: list[dict[str, str]], schema: Schema) -> None:
    pool = [i for i, r in enumerate(rows) if r["unit"] != "REHAB"]
    rng.shuffle(pool)

    def take(n: int) -> list[int]:
        return [pool.pop() for _ in range(n)]

    scored = [it for it in schema.items if it.role != "gate"]
    for i in take(PLANTED["HC002"]):
        it = rng.choice([x for x in scored if rows[i][x.id]])
        rows[i][it.id] = str(max(schema.scales[it.scale].values) + 1)
    for i in take(PLANTED["HC003"]):
        rows[i]["unit"] = rng.choice(["7-W", "NICU", "XRAY", "OR", "ER"])
    for i in take(PLANTED["HC004"]):
        d = date.fromisoformat(rows[i]["discharge_date"])
        rows[i]["return_date"] = (d - timedelta(days=rng.randint(1, 5))).isoformat()
    for i in take(PLANTED["HC005"]):
        d = date.fromisoformat(rows[i]["discharge_date"])
        rows[i]["return_date"] = (d + timedelta(days=rng.randint(50, 90))).isoformat()
    for i in take(PLANTED["HC006"]):
        rows[i]["discharge_date"] = ""
    for i in take(PLANTED["HC007"]):
        it = rng.choice([x for x in scored if rows[i][x.id]])
        rows[i][it.id] = rng.choice(BAD_VALUES)
    follow = {it.gate: [x.id for x in schema.items if x.gate == it.gate]
              for it in schema.items if it.gate}
    for i in take(PLANTED["HC008"]):
        gate = rng.choice(sorted(follow))
        for f in follow[gate]:
            rows[i][f] = ""
        rows[i][gate] = "2"
        rows[i][rng.choice(follow[gate])] = "3"
    for i in take(PLANTED["HC009"]):
        for it in schema.items:
            rows[i][it.id] = ""
        rows[i]["comment"] = ""
    for i in take(PLANTED["HC010"]):
        base = rows[i]["comment"] or "Thank you to the whole team."
        rows[i]["comment"] = base + PII_TAILS[len(rows[i]["comment"]) % len(PII_TAILS)]
    copies = [(i, dict(rows[i])) for i in take(PLANTED["HC001"])]
    for i, copy in sorted(copies, reverse=True):
        rows.insert(min(len(rows), i + 1 + rng.randint(2, 40)), copy)


def _csv(header: list[str], rows: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, header, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def returns_csv(rows: list[dict[str, str]], schema: Schema) -> str:
    return _csv([*BASE_COLUMNS, *schema.item_ids, "comment"], rows)


def sent_csv(rows: list[dict[str, str]]) -> str:
    """Sent counts from fixed unit response rates; REHAB is planted lower than its returns."""
    seen: set[str] = set()
    counts: dict[str, int] = {}
    for r in rows:
        if r["survey_id"] in seen or r["unit"] not in UNITS:
            continue
        seen.add(r["survey_id"])
        counts[r["unit"]] = counts.get(r["unit"], 0) + 1
    out = []
    for unit, cfg in UNITS.items():
        n = counts[unit]
        sent = n - PLANTED["HC011"] if unit == "REHAB" else round(n / cfg[3])
        out.append({"unit": unit, "sent": str(sent)})
    return _csv(["unit", "sent"], out)


def render(seed: int = SEED) -> dict[str, str]:
    """Every demo file as text, keyed by its path under the demo folder."""
    rows, schema = build_rows(seed)
    files = {"returns.csv": returns_csv(rows, schema), "sent.csv": sent_csv(rows),
             "items.toml": ITEMS_TOML, "lexicon.toml": LEXICON_TOML, "policy.toml": POLICY_TOML}
    return files


def write_demo(folder: str | Path, inputs_only: bool = False) -> list[Path]:
    from hcahps_lab.html_report import to_html

    root = Path(folder)
    files = render()
    root.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in files.items():
        p = root / name
        p.write_text(text, encoding="utf-8", newline="\n")
        written.append(p)
    if not inputs_only:
        schema, policy, lex = load_items(), load_policy(), load_lexicon()
        ds = load(root / "returns.csv", schema, policy, root / "sent.csv")
        an = analyze(ds, schema, policy, lex)
        out = root / "out"
        out.mkdir(exist_ok=True)
        for name, text in (("issues.csv", issues_csv(an)), ("report.txt", to_text(an)),
                           ("report.json", to_json(an)), ("report.html", to_html(an))):
            (out / name).write_text(text, encoding="utf-8", newline="\n")
            written.append(out / name)
    return written
