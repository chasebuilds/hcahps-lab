"""Text, JSON and CSV outputs."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from hcahps_lab import __version__
from hcahps_lab.analysis import DIMENSIONS, Analysis, rule_counts
from hcahps_lab.rules import RULES

NOTE = ("Synthetic data. Modeled on HCAHPS-style composites: not the official survey, not the "
        "official CMS patient-mix or mode adjustment, not star ratings, and no vendor percentile "
        "benchmarks. Unit comparisons are exploratory.")


def p_text(v: float) -> str:
    """A p or q value to four places, with the smallest shown as a bound instead of 0.0000."""
    return "<0.0001" if v < 0.0001 else f"{v:.4f}"


def eq_text(v: float) -> str:
    """'=0.0379' or '<0.0001', to follow a p or q."""
    s = p_text(v)
    return s if s.startswith("<") else f"={s}"


def cell_text(c: dict[str, Any]) -> str:
    return f"n={c['n']} (suppressed)" if c["suppressed"] else (
        f"{c['top']:.1f}% top ({c['lo']:.1f}-{c['hi']:.1f}), n={c['n']}")


def story_rate(side: dict[str, Any]) -> str:
    """One side of the story's before/after, with no rate when it is under the minimum n."""
    if side["top"] is None:
        return f"n={side['n']} (suppressed)"
    return f"{side['top']:.1f}% (n={side['n']})"


def _f3(v: float | None) -> str:
    return "-" if v is None else f"{v:.3f}"


def _top(c: dict[str, Any]) -> str:
    return "-" if c["suppressed"] else f"{c['top']:.1f}"


def to_text(an: Analysis) -> str:
    t = an.totals
    out = [f"hcahps-lab {__version__}: {an.policy.name}", NOTE, "",
           f"Returns read {t['rows']}, analysed {t['analysed']} "
           f"(dropped: {t['duplicates']} duplicate, {t['unknown_unit']} unknown unit, "
           f"{t['all_blank']} all blank). Findings {t['issues']} "
           f"({t['errors']} error, {t['warnings']} warning). Cells under n={t['min_n']} are "
           "suppressed.", "", "Composites (top-box = mean of item top-box rates)"]
    for m in an.schema.measures:
        c = an.hospital[m.id]
        out.append(f"  {m.label:<24} {cell_text(c)}")
    out += ["", "Items (top / middle / bottom)"]
    for it in an.items:
        out.append(f"  {it['id']:<22} " + ("suppressed" if it["suppressed"] else
                   f"{it['top']:.1f} / {it['middle']:.1f} / {it['bottom']:.1f}") + f"  n={it['n']}")
    for dim in DIMENSIONS:
        out += ["", f"By {dim.replace('_', ' ')} (top-box %, n)"]
        ms = an.schema.measures
        out.append("  " + f"{'':<14}" + " ".join(f"{m.short:>9}" for m in ms) + "      n")
        for g in an.groups[dim]:
            cells = " ".join(f"{_top(g['cells'][m.id]):>9}" for m in ms)
            out.append(f"  {g['key']:<14}{cells} {g['n']:>6}")
    label = {m.id: m.label for m in an.schema.measures}
    out += ["", f"Unit comparisons (exploratory; BH q < {an.policy.fdr_q:g} marked *)"]
    for c in an.comparisons:
        if c["flag"]:
            out.append(f"  * {c['unit']:<6} {label[c['measure']]:<26} {c['diff']:+.1f} pts vs "
                       f"rest, q{eq_text(c['q'])} (n {c['n']} vs {c['rest_n']})")
    out += ["", "P-chart signals (hospital and units)"]
    for scope, charts in an.trends.items():
        for mid, ch in charts.items():
            for r in ch["runs"]:
                out.append(f"  {scope:<6} {label[mid]:<26} {r['length']} months {r['side']} "
                           f"center ({r['start']} to {r['end']})")
            for p in ch["points"]:
                if p["signal"] == "limit":
                    out.append(f"  {scope:<6} {label[mid]:<26} {p['month']} beyond a limit")
    out += ["", "Key drivers (r with overall 9-10; performance = top-box %)"]
    for d in an.drivers:
        perf = "-" if d["performance"] is None else f"{d['performance']:.1f}"
        out.append(f"  {d['label']:<24} r={_f3(d['r'])} perf={perf} "
                   f"{d['quadrant'] or '-'}")
    cm = an.comments
    out += ["", f"Comment themes ({cm['comments']} comments, {cm['tagged']} tagged)"]
    for th in cm["themes"]:
        out.append(f"  {th['label']:<24} {th['n']:>4} ({th['share']:.1f}%)  "
                   f"positive {th['positive']}, negative {th['negative']}, neutral {th['neutral']}")
    if an.response:
        out += ["", "Response rate by unit"]
        for r in an.response:
            rate = "-  (HC011)" if r["flag"] else "-" if r["rate"] is None else f"{r['rate']:.1f}%"
            out.append(f"  {r['unit']:<6} sent {r['sent']:>5} returns {r['returns']:>5} "
                       f"rate {rate}")
        tot = t["response"]
        if tot:
            left = f", {', '.join(tot['left_out'])} left out" if tot["left_out"] else ""
            out.append(f"  Overall {tot['rate']:.1f}% ({tot['returns']} of {tot['sent']}{left})")
    s = an.story
    if s and s["start"]:
        out += ["", f"Story: {s['unit']} {s['label']} fell from {story_rate(s['pre'])} to "
                f"{story_rate(s['post'])} top-box from {s['start']}."]
        if s.get("theme"):
            th = s["theme"]
            out.append(f"  {th['label']} comments: {th['pre_share']:.1f}% before, "
                       f"{th['post_share']:.1f}% after.")
    counts = rule_counts(an)
    out += ["", "Data-quality rules"]
    out += [f"  {r.id} {r.severity:<8} {counts[r.id]:>3}  {r.title}" for r in RULES.values()]
    return "\n".join(out) + "\n"


def to_json(an: Analysis) -> str:
    counts = rule_counts(an)
    data = {
        "tool": "hcahps-lab", "version": __version__, "note": NOTE, "policy": an.policy.name,
        "totals": an.totals,
        "rules": {r.id: {"severity": r.severity, "title": r.title, "count": counts[r.id]}
                  for r in RULES.values()},
        "measures": [{"id": m.id, "label": m.label, "kind": m.kind, "items": list(m.items)}
                     for m in an.schema.measures],
        "hospital": an.hospital, "items": an.items, "groups": an.groups,
        "comparisons": an.comparisons, "trends": an.trends, "drivers": an.drivers,
        "comments": an.comments, "response": an.response, "story": an.story,
        "issues": [i.__dict__ for i in an.issues]}
    return json.dumps(data, indent=2) + "\n"


def issues_csv(an: Analysis) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["file", "line", "survey_id", "rule", "severity", "field", "text"])
    for i in an.issues:
        w.writerow([i.file, i.line, i.survey, i.rule, i.severity, i.field, i.text])
    return buf.getvalue()
