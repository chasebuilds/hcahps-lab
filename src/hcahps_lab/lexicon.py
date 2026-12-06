"""Comment theme lexicon, user-editable TOML, and the tagging and polarity rules.

Tagging is plain keyword matching: a comment gets a theme when any of the theme's keywords
(a word or a short phrase, lower case) appears in it as whole words. Polarity is a tiny word
count: each positive word adds one, each negative word subtracts one, and a negator in the two
words before a polar word flips it. A comment is positive above zero, negative below zero and
neutral at zero. It is a rough signal, not a sentiment model.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

LEXICON_TOML = """# hcahps-lab comment lexicon. Edit the words; the tagger is plain matching.

[polarity]
positive = ["kind", "caring", "clean", "calm", "clear", "complete", "controlled", "friendly",
  "gentle", "great", "helpful", "prompt", "quick", "quickly", "respectful", "tasty", "thank",
  "thanks", "wonderful", "excellent", "fresh", "warm", "patient", "good", "grateful"]
negative = ["awful", "bland", "cold", "confusing", "dismissive", "ignored", "late", "loud",
  "noisy", "painful", "poor", "rude", "slow", "terrible", "unanswered", "unclear", "worst",
  "waited", "rushed", "stale", "bad", "unhelpful", "forgot"]
negators = ["not", "no", "never", "wasn't", "weren't", "didn't", "couldn't", "without"]

[themes.noise_at_night]
label = "Noise at night"
keywords = ["noise", "noisy", "loud", "alarm", "alarms", "hallway", "could not sleep",
  "couldn't sleep", "kept me awake", "woke me"]

[themes.call_button_wait]
label = "Wait for call button"
keywords = ["call button", "call light", "buzzer", "pressed the button", "waited for help"]

[themes.discharge_info]
label = "Discharge information"
keywords = ["discharge", "going home", "instructions", "paperwork", "follow-up", "left without"]

[themes.pain]
label = "Pain"
keywords = ["pain", "painful", "hurt", "hurting", "medication for pain"]

[themes.food]
label = "Food"
keywords = ["food", "meal", "meals", "breakfast", "lunch", "dinner", "tray"]

[themes.staff_kindness]
label = "Staff kindness"
keywords = ["kind", "caring", "rude", "friendly", "respectful", "dismissive", "gentle",
  "compassion"]
"""


class LexiconError(ValueError):
    """The lexicon file is unreadable or has a bad value."""


@dataclass(frozen=True)
class Theme:
    id: str
    label: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Lexicon:
    themes: tuple[Theme, ...]
    positive: frozenset[str]
    negative: frozenset[str]
    negators: frozenset[str]


def _words(raw: object, where: str, single: bool) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw or not all(isinstance(w, str) and w for w in raw):
        raise LexiconError(f"{where} must be a non-empty list of words")
    out = tuple(w.strip() for w in raw)
    for w in out:
        if w != w.lower():
            raise LexiconError(f"{where}: {w!r} must be lower case")
        if single and " " in w:
            raise LexiconError(f"{where}: {w!r} must be a single word")
    return out


def parse_lexicon(text: str) -> Lexicon:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise LexiconError(f"lexicon is not valid TOML: {e}") from e
    pol = raw.get("polarity")
    if not isinstance(pol, dict):
        raise LexiconError("missing [polarity] table")
    lists = {k: _words(pol.get(k), f"polarity.{k}", True)
             for k in ("positive", "negative", "negators")}
    if set(lists["positive"]) & set(lists["negative"]):
        raise LexiconError("a word cannot be both positive and negative")
    themes: list[Theme] = []
    for tid, body in (raw.get("themes") or {}).items():
        if not isinstance(body, dict) or not isinstance(body.get("label"), str):
            raise LexiconError(f"theme {tid} needs a label")
        themes.append(Theme(tid, body["label"], _words(body.get("keywords"),
                                                       f"themes.{tid}.keywords", False)))
    if not themes:
        raise LexiconError("no themes defined")
    return Lexicon(tuple(themes), frozenset(lists["positive"]), frozenset(lists["negative"]),
                   frozenset(lists["negators"]))


def load_lexicon(path: str | Path | None = None) -> Lexicon:
    if path is None:
        return parse_lexicon(LEXICON_TOML)
    try:
        return parse_lexicon(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise LexiconError(f"cannot read lexicon {path}: {e.strerror}") from e


def _pattern(keyword: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w'])" + re.escape(keyword) + r"(?![\w'])")


def tag_themes(text: str, lex: Lexicon) -> list[str]:
    """Theme ids whose keywords appear in the text, in lexicon order."""
    low = text.lower()
    return [t.id for t in lex.themes if any(_pattern(k).search(low) for k in t.keywords)]


def polarity(text: str, lex: Lexicon) -> int:
    """Positive words minus negative words, with a negator in the two words before flipping."""
    toks = re.findall(r"[a-z']+", text.lower())
    score = 0
    for i, tok in enumerate(toks):
        sign = 1 if tok in lex.positive else -1 if tok in lex.negative else 0
        if sign and any(t in lex.negators for t in toks[max(0, i - 2):i]):
            sign = -sign
        score += sign
    return score


def polarity_label(score: int) -> str:
    return "positive" if score > 0 else "negative" if score < 0 else "neutral"
