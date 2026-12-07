"""All the numbers: box rates, groups, unit comparisons, p-charts, drivers, comments, story.

Rates are fractions inside the code and percents (one decimal) in the output dictionaries.
A cell with fewer responses than the policy minimum is suppressed: its n is kept, its rates
are None. Composite rates follow items.py (mean of item top-box rates, n is the smallest item n).
Unit comparisons are exploratory: each unit against the rest of the hospital, a pooled
two-proportion z-test, Benjamini-Hochberg across every comparison that was run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from hcahps_lab.comments import analyze_comments, month_key
from hcahps_lab.items import Measure, Schema
from hcahps_lab.lexicon import Lexicon
from hcahps_lab.model import Dataset, Issue, Survey, returns_by_unit
from hcahps_lab.policy import Policy
from hcahps_lab.rules import RULES
from hcahps_lab.stats import bh_adjust, mean, median, pct, pearson, two_prop_z, wilson

DIMENSIONS = ("unit", "month", "quarter", "service_line", "weekday")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass(frozen=True)
class Rate:
    n: int
    top: float
    middle: float
    bottom: float


EMPTY = Rate(0, 0.0, 0.0, 0.0)


def item_rate(rows: list[Survey], schema: Schema, item_id: str) -> Rate:
    sc = schema.scale_of(item_id)
    vals = [r.answers[item_id] for r in rows if item_id in r.answers]
    if not vals:
        return EMPTY
    n = len(vals)
    return Rate(n, sum(v in sc.top for v in vals) / n, sum(v in sc.middle for v in vals) / n,
                sum(v in sc.bottom for v in vals) / n)


def measure_rate(rows: list[Survey], schema: Schema, m: Measure) -> Rate:
    rates = [x for x in (item_rate(rows, schema, i) for i in m.items) if x.n]
    if not rates:
        return EMPTY
    return Rate(min(x.n for x in rates), mean([x.top for x in rates]),
                mean([x.middle for x in rates]), mean([x.bottom for x in rates]))


def cell(rate: Rate, min_n: int) -> dict[str, Any]:
    if rate.n < min_n:
        return {"n": rate.n, "suppressed": True, "top": None, "middle": None, "bottom": None,
                "lo": None, "hi": None}
    lo, hi = wilson(rate.top, rate.n)
    return {"n": rate.n, "suppressed": False, "top": pct(rate.top), "middle": pct(rate.middle),
            "bottom": pct(rate.bottom), "lo": pct(lo), "hi": pct(hi)}


def quarter_of(s: Survey) -> str | None:
    d = s.discharge
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}" if d else None


def weekday_of(s: Survey) -> str | None:
    return WEEKDAYS[s.discharge.weekday()] if s.discharge else None


def dim_key(s: Survey, dim: str) -> str | None:
    if dim == "unit":
        return s.unit
    if dim == "service_line":
        return s.service_line or "(blank)"
    return {"month": month_key, "quarter": quarter_of, "weekday": weekday_of}[dim](s)


def order_keys(dim: str, keys: set[str], policy: Policy) -> list[str]:
    if dim == "unit":
        return [u for u in policy.units if u in keys]
    if dim == "weekday":
        return [d for d in WEEKDAYS if d in keys]
    return sorted(keys)


def group_table(rows: list[Survey], schema: Schema, policy: Policy,
                dim: str) -> list[dict[str, Any]]:
    buckets: dict[str, list[Survey]] = {}
    for r in rows:
        k = dim_key(r, dim)
        if k is not None:
            buckets.setdefault(k, []).append(r)
    out = []
    for k in order_keys(dim, set(buckets), policy):
        grp = buckets[k]
        out.append({"key": k, "n": len(grp), "suppressed": len(grp) < policy.min_n,
                    "cells": {m.id: cell(measure_rate(grp, schema, m), policy.min_n)
                              for m in schema.measures}})
    return out


def compare_units(rows: list[Survey], schema: Schema, policy: Policy) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in schema.measures:
        for u in policy.units:
            mine = [r for r in rows if r.unit == u]
            rest = [r for r in rows if r.unit != u]
            a, b = measure_rate(mine, schema, m), measure_rate(rest, schema, m)
            row: dict[str, Any] = {
                "measure": m.id, "unit": u, "n": a.n, "rest_n": b.n,
                "unit_top": pct(a.top) if a.n >= policy.min_n else None,
                "rest_top": pct(b.top) if b.n >= policy.min_n else None,
                "diff": None, "z": None, "p": None, "q": None, "tested": False, "flag": False,
                "direction": None}
            if a.n >= policy.min_n and b.n >= policy.min_n:
                z, p = two_prop_z(a.top * a.n, a.n, b.top * b.n, b.n)
                row.update(diff=round(100 * (a.top - b.top), 1), z=round(z, 2), p=p,
                           tested=True, direction="above" if a.top >= b.top else "below")
            out.append(row)
    tested = [r for r in out if r["tested"]]
    for r, q in zip(tested, bh_adjust([r["p"] for r in tested]), strict=True):
        r["q"], r["flag"] = q, q < policy.fdr_q
    for r in tested:
        r["p"], r["q"] = round(r["p"], 4), round(r["q"], 4)
    return out


def months_span(rows: list[Survey]) -> list[str]:
    keys = sorted({k for r in rows if (k := month_key(r))})
    if not keys:
        return []
    y, m = int(keys[0][:4]), int(keys[0][5:])
    last = keys[-1]
    out = []
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _runs(use: list[dict[str, Any]], center: float, length: int) -> list[dict[str, Any]]:
    """Runs of `length` or more plotted months on one side of the center line.

    Suppressed months are not plotted, so they neither extend nor break a run. A point exactly
    on the center line is skipped the same way (the usual run-chart convention).
    """
    runs: list[dict[str, Any]] = []
    chunk: list[dict[str, Any]] = []
    side = 0

    def close() -> None:
        if side and len(chunk) >= length:
            runs.append({"side": "above" if side > 0 else "below", "start": chunk[0]["month"],
                         "end": chunk[-1]["month"], "length": len(chunk)})
            for x in chunk:
                x["signal"] = x["signal"] or "run"

    for p in use:
        s = (p["p"] > center) - (p["p"] < center)
        if s == 0:
            continue
        if s != side:
            close()
            chunk, side = [], s
        chunk.append(p)
    close()
    return runs


def pchart(rows: list[Survey], schema: Schema, policy: Policy, m: Measure,
           months: list[str]) -> dict[str, Any]:
    """Monthly p-chart: center = response-weighted mean, limits = center +/- sigma * SE(n).

    A composite's n is its smallest item n (see stats.py for why that is conservative).
    """
    pts: list[dict[str, Any]] = []
    for mk in months:
        rate = measure_rate([r for r in rows if month_key(r) == mk], schema, m)
        pts.append({"month": mk, "n": rate.n, "p": rate.top, "suppressed": rate.n < policy.min_n,
                    "ucl": None, "lcl": None, "signal": ""})
    use = [p for p in pts if not p["suppressed"]]
    center: float | None = None
    runs: list[dict[str, Any]] = []
    if len(use) >= 3:
        center = sum(p["p"] * p["n"] for p in use) / sum(p["n"] for p in use)
        for p in use:
            se = (center * (1 - center) / p["n"]) ** 0.5
            p["ucl"], p["lcl"] = min(1.0, center + policy.sigma * se), max(
                0.0, center - policy.sigma * se)
            if p["p"] > p["ucl"] or p["p"] < p["lcl"]:
                p["signal"] = "limit"
        runs = _runs(use, center, policy.run_length)
    for p in pts:
        for key in ("p", "ucl", "lcl"):
            if p[key] is not None:
                p[key] = pct(p[key])
        if p["suppressed"]:
            p["p"] = None
    return {"measure": m.id, "center": None if center is None else pct(center), "points": pts,
            "runs": runs, "signals": sum(1 for p in pts if p["signal"])}


def respondent_scores(rows: list[Survey], schema: Schema) -> dict[str, tuple[list[float],
                                                                         list[float]]]:
    overall = next(m for m in schema.measures if m.kind == "overall").items[0]
    top = schema.scale_of(overall).top
    out: dict[str, tuple[list[float], list[float]]] = {}
    for m in schema.measures:
        if m.kind != "composite":
            continue
        xs: list[float] = []
        ys: list[float] = []
        for r in rows:
            if overall not in r.answers:
                continue
            flags = [r.answers[i] in schema.scale_of(i).top for i in m.items if i in r.answers]
            if flags:
                xs.append(sum(flags) / len(flags))
                ys.append(1.0 if r.answers[overall] in top else 0.0)
        out[m.id] = (xs, ys)
    return out


def drivers(rows: list[Survey], schema: Schema, policy: Policy) -> list[dict[str, Any]]:
    """Importance = correlation with overall 9-10; performance = composite top-box rate."""
    scores = respondent_scores(rows, schema)
    out = []
    for m in schema.measures:
        if m.kind != "composite":
            continue
        xs, ys = scores[m.id]
        perf = measure_rate(rows, schema, m)
        ok = perf.n >= policy.min_n and len(xs) >= policy.min_n
        r = pearson(xs, ys) if ok else None
        out.append({"measure": m.id, "label": m.label, "r": None if r is None else round(r, 3),
                    "pairs": len(xs), "performance": pct(perf.top) if ok else None, "n": perf.n,
                    "quadrant": ""})
    ok = [d for d in out if d["r"] is not None]
    if ok:
        mi = median([d["r"] for d in ok])
        mp = median([d["performance"] for d in ok])
        for d in ok:
            hi_i, hi_p = d["r"] >= mi, d["performance"] >= mp
            d["quadrant"] = ("protect" if hi_i and hi_p else "fix first" if hi_i
                             else "maintain" if hi_p else "watch")
    return sorted(out, key=lambda d: (d["r"] is None, -(d["r"] or 0), d["measure"]))


def response_rates(ds: Dataset, policy: Policy) -> list[dict[str, Any]]:
    if not ds.sent:
        return []
    counts = returns_by_unit(ds.surveys)
    out = []
    for u in policy.units:
        if u not in ds.sent:
            continue
        sent, got = ds.sent[u], counts.get(u, 0)
        ok = sent >= got and sent > 0
        out.append({"unit": u, "sent": sent, "returns": got,
                    "rate": pct(got / sent) if ok else None, "flag": got > sent})
    return out


def response_total(response: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Overall response rate across the units that have a rate (an HC011 unit is left out)."""
    rated = [r for r in response if r["rate"] is not None]
    sent = sum(r["sent"] for r in rated)
    if not sent:
        return None
    got = sum(r["returns"] for r in rated)
    return {"sent": sent, "returns": got, "rate": pct(got / sent),
            "left_out": [r["unit"] for r in response if r["rate"] is None]}


def find_story(an_comp: list[dict[str, Any]], trends: dict[str, dict[str, Any]],
               rows: list[Survey], schema: Schema, policy: Policy,
               themes: Lexicon) -> dict[str, Any] | None:
    cands = [c for c in an_comp if c["tested"] and c["direction"] == "below" and c["flag"]
             and any(m.id == c["measure"] and m.kind == "composite" for m in schema.measures)]
    if not cands:
        return None
    best = min(cands, key=lambda c: (c["q"], c["p"], c["unit"], c["measure"]))
    unit, mid = best["unit"], best["measure"]
    m = next(x for x in schema.measures if x.id == mid)
    runs = [r for r in trends[unit][mid]["runs"] if r["side"] == "below"]
    mine = [r for r in rows if r.unit == unit]
    story: dict[str, Any] = {"unit": unit, "measure": mid, "label": m.label,
                             "q": best["q"], "diff": best["diff"], "start": None}
    if not runs:
        return story
    start = runs[0]["start"]
    pre = [r for r in mine if (k := month_key(r)) and k < start]
    post = [r for r in mine if (k := month_key(r)) and k >= start]
    def top_or_none(rate: Rate) -> float | None:
        return pct(rate.top) if rate.n >= policy.min_n else None

    a, b = measure_rate(pre, schema, m), measure_rate(post, schema, m)
    story.update(start=start, run_length=runs[0]["length"],
                 pre={"n": a.n, "top": top_or_none(a)}, post={"n": b.n, "top": top_or_none(b)},
                 items=[{"item": i, "label": schema.item(i).label,
                         "pre": top_or_none(item_rate(pre, schema, i)),
                         "post": top_or_none(item_rate(post, schema, i))} for i in m.items])
    pre_c = analyze_comments(pre, themes, 0, 10)
    post_c = analyze_comments(post, themes, 0, 10)
    best_theme = None
    if min(pre_c["comments"], post_c["comments"]) < policy.min_n:
        return story
    for tp, tq in zip(pre_c["themes"], post_c["themes"], strict=True):
        sp = tp["n"] / pre_c["comments"] if pre_c["comments"] else 0.0
        sq = tq["n"] / post_c["comments"] if post_c["comments"] else 0.0
        if tq["n"] >= 3 and (best_theme is None or sq - sp > best_theme[0]):
            best_theme = (sq - sp, tp, tq, sp, sq)
    if best_theme:
        _, tp, tq, sp, sq = best_theme
        story["theme"] = {"id": tp["id"], "label": tp["label"], "pre_n": tp["n"],
                          "pre_comments": pre_c["comments"], "pre_share": pct(sp),
                          "post_n": tq["n"], "post_comments": post_c["comments"],
                          "post_share": pct(sq)}
    return story


@dataclass
class Analysis:
    policy: Policy
    schema: Schema
    totals: dict[str, Any]
    items: list[dict[str, Any]]
    hospital: dict[str, Any]
    groups: dict[str, list[dict[str, Any]]]
    comparisons: list[dict[str, Any]]
    trends: dict[str, dict[str, Any]]
    months: list[str]
    drivers: list[dict[str, Any]]
    comments: dict[str, Any]
    response: list[dict[str, Any]]
    story: dict[str, Any] | None
    issues: list[Issue] = field(default_factory=list)


def analyze(ds: Dataset, schema: Schema, policy: Policy, lex: Lexicon) -> Analysis:
    rows = ds.included
    reasons = [s.excluded for s in ds.surveys if s.excluded]
    totals = {"rows": ds.rows_read, "analysed": len(rows), "duplicates": reasons.count("duplicate"),
              "unknown_unit": reasons.count("unknown_unit"),
              "all_blank": reasons.count("all_blank"),
              "issues": len(ds.issues), "errors": sum(i.severity == "error" for i in ds.issues),
              "warnings": sum(i.severity == "warning" for i in ds.issues),
              "units": len(policy.units), "min_n": policy.min_n}
    items = []
    for it in schema.items:
        if it.role == "gate":
            continue
        c = cell(item_rate(rows, schema, it.id), policy.min_n)
        items.append({"id": it.id, "label": it.label, "composite": it.composite or it.role, **c})
    hospital = {m.id: cell(measure_rate(rows, schema, m), policy.min_n) for m in schema.measures}
    groups = {d: group_table(rows, schema, policy, d) for d in DIMENSIONS}
    comparisons = compare_units(rows, schema, policy)
    months = months_span(rows)
    comps = [m for m in schema.measures if m.kind == "composite"]
    trends: dict[str, dict[str, Any]] = {}
    for scope in ("ALL", *policy.units):
        sub = rows if scope == "ALL" else [r for r in rows if r.unit == scope]
        trends[scope] = {m.id: pchart(sub, schema, policy, m, months) for m in comps}
    comments = analyze_comments(rows, lex, policy.examples, policy.snippet_chars)
    totals["with_comment"] = comments["comments"]
    response = response_rates(ds, policy)
    totals["response"] = response_total(response)
    return Analysis(policy, schema, totals, items, hospital, groups, comparisons, trends, months,
                    drivers(rows, schema, policy), comments, response,
                    find_story(comparisons, trends, rows, schema, policy, lex), list(ds.issues))


def rule_counts(an: Analysis) -> dict[str, int]:
    out = {r: 0 for r in RULES}
    for i in an.issues:
        out[i.rule] += 1
    return out
