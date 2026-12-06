"""Likely personal-information shapes in free text: phone numbers and email addresses."""

from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\(?\d{3}\)?[-. ]?)?\d{3}[-. ]\d{4}(?!\d)")
MASK = "[redacted]"


def pii_kinds(text: str) -> list[str]:
    """Which shapes appear, in a fixed order: email, then phone."""
    return [k for k, rx in (("email", EMAIL), ("phone", PHONE)) if rx.search(text)]


def redact(text: str) -> str:
    return PHONE.sub(MASK, EMAIL.sub(MASK, text))
