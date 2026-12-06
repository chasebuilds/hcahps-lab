"""Comment theme counts, polarity and example snippets from the redacted comments."""

from __future__ import annotations

from typing import Any

from hcahps_lab.lexicon import Lexicon, polarity, polarity_label, tag_themes
from hcahps_lab.model import Survey
from hcahps_lab.stats import pct


def snippet(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def month_key(s: Survey) -> str | None:
    d = s.discharge
    return f"{d.year}-{d.month:02d}" if d else None


def analyze_comments(rows: list[Survey], lex: Lexicon, examples: int,
                     chars: int) -> dict[str, Any]:
    """Counts per theme, with polarity, examples, and counts by unit and by month."""
    commented = [r for r in rows if r.comment.strip()]
    tagged: dict[str, list[tuple[Survey, int]]] = {t.id: [] for t in lex.themes}
    n_tagged = 0
    totals = {"positive": 0, "negative": 0, "neutral": 0}
    for r in commented:
        score = polarity(r.comment, lex)
        totals[polarity_label(score)] += 1
        themes = tag_themes(r.comment, lex)
        n_tagged += bool(themes)
        for t in themes:
            tagged[t].append((r, score))
    n = len(commented)
    out_themes = []
    for t in lex.themes:
        hits = tagged[t.id]
        labels = [polarity_label(sc) for _, sc in hits]
        by_unit: dict[str, int] = {}
        by_month: dict[str, int] = {}
        for r, _ in hits:
            by_unit[r.unit] = by_unit.get(r.unit, 0) + 1
            mk = month_key(r)
            if mk:
                by_month[mk] = by_month.get(mk, 0) + 1
        out_themes.append({
            "id": t.id, "label": t.label, "n": len(hits), "share": pct(len(hits) / n) if n else 0.0,
            "positive": labels.count("positive"), "negative": labels.count("negative"),
            "neutral": labels.count("neutral"),
            "mean_polarity": round(sum(sc for _, sc in hits) / len(hits), 2) if hits else 0.0,
            "examples": [{"unit": r.unit, "polarity": polarity_label(sc),
                          "text": snippet(r.comment, chars)} for r, sc in hits[:examples]],
            "by_unit": dict(sorted(by_unit.items())), "by_month": dict(sorted(by_month.items())),
        })
    return {"comments": n, "tagged": n_tagged, "untagged": n - n_tagged, "polarity": totals,
            "themes": out_themes}
