"""Personal-information shapes in comments are found and masked."""

import pytest

from hcahps_lab.pii import MASK, pii_kinds, redact


@pytest.mark.parametrize("text", [
    "Call me at 555-0142.", "my number is 555 0187", "reach 555.0119 please",
    "try (555) 555-0142 tonight", "555-555-0123 is best", "5555550123 no wait 555-0101"])
def test_phone_shapes_are_found(text):
    assert pii_kinds(text) == ["phone"]


@pytest.mark.parametrize("text", [
    "write to pat.sample@example.org", "avery.test@example.org for details",
    "a+b@example.org", "x_y-z@sub.example.org"])
def test_email_shapes_are_found(text):
    assert pii_kinds(text) == ["email"]


def test_both_kinds_listed_email_first():
    assert pii_kinds("lee@example.org or 555-0101") == ["email", "phone"]


@pytest.mark.parametrize("text", [
    "", "The nurse was kind.", "I waited 20 minutes.", "Room 4412 was cold.",
    "Discharged on 2026-03-02.", "At 3:45 the alarm sounded.", "about 12 to 15 staff",
    "Parking was hard to find."])
def test_ordinary_text_is_clean(text):
    assert pii_kinds(text) == []


@pytest.mark.parametrize("text", ["Call me at 555-0142.", "mail pat@example.org now",
                                  "555-0101 and sam@example.org"])
def test_redact_removes_every_shape(text):
    out = redact(text)
    assert pii_kinds(out) == [] and MASK in out


def test_redact_keeps_the_rest_of_the_sentence():
    assert redact("Call me at 555-0142 soon.") == "Call me at [redacted] soon."


def test_redact_leaves_clean_text_alone():
    assert redact("The food was cold.") == "The food was cold."


def test_redact_is_idempotent():
    once = redact("mail a@example.org or 555-0102")
    assert redact(once) == once


def test_redact_handles_repeats():
    assert redact("555-0101 555-0102").count(MASK) == 2
