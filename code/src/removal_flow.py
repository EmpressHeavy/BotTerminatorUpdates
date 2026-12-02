"""v3.5.16: the one removal flow every copy must follow. The X connector has no remove-follower tool, so the bot
removes followers itself in its own signed-in box browser (computerUse). It never hands the owner a TXT/DOCX/HTML
report or tells them to remove accounts by hand. The only file it may give the owner is the optional CSV backup."""
import re

ROUND_SIZE = 5
SECONDS_APART = 10
ALLOWED_OWNER_FILE = "csv_backup"
OVERFLOW_ACCESSIBLE_NAME = "More"
OVERFLOW_TEST_ID = "userActions"
MENU_ITEM = "Remove this follower"
FORBIDDEN_CONTROLS = ("X Money", "Pay", "Tip", "Send money", "Payment")
PAY_PROMPT_MARKERS = ("passkey", "security key", "security-key", "x money", "payment prompt")
PAGE_STOP_TEXT = "something went wrong"
SKIP_PROFILE_STATES = ("suspended", "missing", "not_following", "not_followed", "content_warning",
                       "unavailable", "not_found")
PARALLEL = False
REQUIRED_SKILL_TERMS = (
    "computerUse", "request_box_help", "sign-in skill", "Remove this follower",
    "Mark all 5 for termination", "10 seconds", "Follows you", "Graveyard",
    "rounds of 5", "CSV backup", "x.com/<handle>",
    "userActions", "awaiting_retry", "Something went wrong", "passkey", "one at a time",
    "icon-verified",
)
FLOW_STEPS = (
    "review flagged followers in chat in rounds of 5: clickable x.com link, label, reason, stats",
    "multi-select card with 'Mark all 5 for termination'",
    "bot removes checked accounts in its signed-in box browser via 'Remove this follower', ~10 s apart",
    "verify the 'Follows you' badge is gone",
    "log to the Graveyard",
    "stop on any X warning",
)
FORBIDDEN = [re.compile(p, re.I) for p in (
    r"remove (?:them|these|those|the accounts|each|it|followers?) (?:by hand|manually|yourself)",
    r"(?:you|owner) (?:can|should|will need to|must) remove",
    r"(?<!requirements)(?<!-dev)(?<!-sheets)\.txt\b", r"\b(?:txt|docx|html|word) (?:file|report|export|list)",
    r"download (?:the|this) (?:list|report)",
)]
NEGATED = re.compile(r"\b(?:never|no|not|don't|do not|without)\b", re.I)


def check_text(text):
    """Return offending lines: manual-removal or file-handoff wording not inside a 'never/no' rule."""
    bad = []
    for line in text.splitlines():
        if any(p.search(line) for p in FORBIDDEN) and not NEGATED.search(line):
            bad.append(line.strip())
    return bad


def missing_terms(text):
    return [t for t in REQUIRED_SKILL_TERMS if t not in text]


def removal_click_plan(account: dict) -> dict:
    """What the signed-in browser must do for one account. Never a pay or tip control."""
    handle = str((account or {}).get("handle") or (account or {}).get("username") or "").lstrip("@")
    return {
        "one_at_a_time": True,
        "parallel": PARALLEL,
        "spacing_seconds": SECONDS_APART,
        "open": f"https://x.com/{handle}" if handle else "https://x.com/<handle>",
        "confirm_before": "Follows you",
        "overflow": {
            "accessible_name": OVERFLOW_ACCESSIBLE_NAME,
            "test_id": OVERFLOW_TEST_ID,
            "never_click": list(FORBIDDEN_CONTROLS),
        },
        "menu_must_contain": MENU_ITEM,
        "on_pay_or_passkey": "cancel and stop",
        "confirm_after_reload": "Follows you is gone",
        "retry_once_if_still_following": True,
        "if_still_following": "PENDING awaiting_retry",
        "skip_profiles": list(SKIP_PROFILE_STATES),
        "stop_day_on": ["Something went wrong", "warning", "rate limit"],
    }


def is_pay_prompt(status: str, message: str = "") -> bool:
    blob = f"{status or ''} {message or ''}".lower()
    return status in {"pay_prompt", "passkey", "security_key"} or any(m in blob for m in PAY_PROMPT_MARKERS)


def page_stop_reason(fresh: dict | None) -> str | None:
    """Something went wrong, or an account-level warning or rate limit, stops the run for the day."""
    fresh = fresh or {}
    blob = " ".join(str(fresh.get(k) or "") for k in ("page_notice", "page_error", "notice", "warning", "message")).lower()
    if PAGE_STOP_TEXT in blob:
        return "something went wrong"
    state = str(fresh.get("profile_state") or fresh.get("account_state") or "").lower().replace("-", " ").replace("_", " ")
    if "something went wrong" in state:
        return "something went wrong"
    if state in {"warning", "rate limit", "rate limited"}:
        return "warning" if state == "warning" else "rate limit"
    return None


def profile_skip_reason(fresh: dict | None) -> str | None:
    state = str((fresh or {}).get("profile_state") or (fresh or {}).get("account_state") or "")
    state = state.lower().replace("-", "_").replace(" ", "_")
    if state in SKIP_PROFILE_STATES:
        return state
    return None
