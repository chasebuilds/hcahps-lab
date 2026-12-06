"""The data-quality rules, HC001 and up. Severity: error rows are wrong, warning rows are odd."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    title: str


RULES: dict[str, Rule] = {r.id: r for r in (
    Rule("HC001", "error", "Duplicate survey id (later copy dropped)"),
    Rule("HC002", "error", "Response outside the allowed scale (treated as missing)"),
    Rule("HC003", "error", "Unknown unit (row dropped)"),
    Rule("HC004", "error", "Return date before discharge date"),
    Rule("HC005", "warning", "Return far after discharge (policy days)"),
    Rule("HC006", "error", "Missing discharge date (left out of period tables)"),
    Rule("HC007", "error", "Unreadable value (treated as missing)"),
    Rule("HC008", "warning", "Skip pattern violation: follow-up answered when the gate says no"),
    Rule("HC009", "warning", "All items blank (row dropped)"),
    Rule("HC010", "warning", "Comment has a likely phone or email shape (redacted)"),
    Rule("HC011", "error", "Sent count lower than returns"),
)}
