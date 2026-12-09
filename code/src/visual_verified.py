"""Verified status from the blue checkmark on the profile (v3.5.26).

The badge is the element with data-testid="icon-verified", or an svg whose aria-label
contains "Verified" and sits next to the display name. Page text, URLs, bios, and links
are ignored, including a profile link whose URL contains the word "verified". This module
never calls the X API. If the badge cannot be read, the result is unknown: skip that one
account and keep the run going.
"""
from __future__ import annotations

from typing import Any

VERIFIED, NOT_VERIFIED, UNKNOWN = "verified", "not_verified", "unknown"
USES_PAID_X_API = False
BADGE_TEST_ID = "icon-verified"
_VERIFIED_LABEL = "verified"


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _elements(profile: dict) -> list[dict]:
    raw = profile.get("elements") or profile.get("nodes") or []
    if isinstance(raw, dict):
        raw = [raw]
    badge = profile.get("badge")
    out = [e for e in raw if isinstance(e, dict)]
    if isinstance(badge, dict):
        out.append(badge)
    return out


def _is_link(el: dict) -> bool:
    tag = _norm(el.get("tag") or el.get("role"))
    return tag in {"a", "link"} or bool(el.get("href") or el.get("url"))


def _testid(el: dict) -> str:
    return _norm(el.get("testid") or el.get("test_id") or el.get("data-testid") or el.get("data_testid"))


def _aria(el: dict) -> str:
    return _norm(el.get("aria_label") or el.get("aria-label") or el.get("label"))


def _adjacent(el: dict) -> bool:
    return el.get("adjacent_to_display_name") is True or el.get("next_to_display_name") is True


def _is_badge(el: dict) -> bool:
    """A real checkmark element. A link, even one whose URL or text says Verified, is not a badge."""
    if _is_link(el):
        return False
    if _testid(el) == BADGE_TEST_ID:
        return True
    tag = _norm(el.get("tag") or el.get("role"))
    if tag in {"svg", "img"} and _VERIFIED_LABEL in _aria(el) and _adjacent(el):
        return True
    return False


def _name_row_seen(profile: dict, elements: list[dict]) -> bool:
    if profile.get("name_row_seen") is True or profile.get("badge_checked") is True:
        return True
    return any("adjacent_to_display_name" in e or "next_to_display_name" in e for e in elements)


def badge_state(profile: dict | None) -> str:
    """Return verified, not_verified, or unknown. Text, URLs, bios, and links never decide this."""
    if not isinstance(profile, dict):
        return UNKNOWN
    explicit = _norm(profile.get("badge_state"))
    if explicit in {VERIFIED, NOT_VERIFIED, UNKNOWN} and not _elements(profile) and profile.get("name_row_seen") is not True:
        # An adapter that already applied this same check may pass the result through.
        # A bare word or URL is not a badge_state; only the three result values are.
        if "elements" not in profile and "badge" not in profile and "visual_profile" not in profile:
            return explicit
    elements = _elements(profile)
    if any(_is_badge(e) for e in elements):
        return VERIFIED
    if _name_row_seen(profile, elements):
        return NOT_VERIFIED
    return UNKNOWN


def summary_line(verified: int = 0, not_verified: int = 0, unknown: int = 0, *, reads: int | None = None) -> str:
    """One line for a nightly scan report or a removal run report."""
    checked = verified + not_verified + unknown if reads is None else reads
    if not checked:
        return "Verified check: visual badge only, no paid X API; no badge read this run."
    return (f"Verified check: {verified} verified, {not_verified} not verified, "
            f"{unknown} unknown (unknown skipped, run continued).")


def report_line(records) -> str:
    """Summarize badge reads already stored on records. Records with no badge read are not guesses."""
    verified = not_verified = unknown = 0
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        if "badge_state" not in rec and "visual_profile" not in rec and "elements" not in rec:
            continue
        state = rec.get("badge_state")
        if state not in {VERIFIED, NOT_VERIFIED, UNKNOWN}:
            state = badge_state(rec.get("visual_profile") if isinstance(rec.get("visual_profile"), dict) else rec)
        if state == VERIFIED:
            verified += 1
        elif state == NOT_VERIFIED:
            not_verified += 1
        else:
            unknown += 1
    return summary_line(verified, not_verified, unknown)
