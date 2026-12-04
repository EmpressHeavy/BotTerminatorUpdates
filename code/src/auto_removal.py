"""Opt-in auto-removal (v3.5.26). Off unless this owner turns it on.

When on, a future run may remove high-confidence bots with no review card, inside the daily
cap, after protections are rechecked. Everyone else still goes on a review card. The run
reports how many were removed and who. A switch applies only to runs that start afterward.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

try:
    from . import owner_prefs as prefs
    from . import removal_runner as rr
    from . import storage as st
    from .automatic_policy import independent_bot_signals
    from .protections import execution_protection_reason, verified_reason
except ImportError:  # pragma: no cover
    import owner_prefs as prefs
    import removal_runner as rr
    import storage as st
    from automatic_policy import independent_bot_signals
    from protections import execution_protection_reason, verified_reason

MIN_SIGNALS = 2
AUTH = "AUTO_REMOVAL_OWNER_OPT_IN"


def real_signals(signals: list[str] | None) -> list[str]:
    """Independent bot evidence. Hints and the non-Latin note never count."""
    out = []
    for s in independent_bot_signals(list(signals or [])):
        t = s.lower()
        if t.startswith("hint only") or t.startswith("non-latin"):
            continue
        out.append(s)
    return out


def is_high_confidence(account: dict) -> bool:
    label = str((account or {}).get("label") or "").upper()
    if not label.startswith("BOT-LIKE"):
        return False
    return len(real_signals((account or {}).get("signals"))) >= MIN_SIGNALS


def _fresh_from_record(account: dict) -> dict:
    verified = account.get("verified")
    vtype = account.get("verified_type")
    if vtype is None and verified is False:
        vtype = "none"
    return {
        "user_id": account.get("user_id") or account.get("x_user_id"),
        "handle": account.get("handle") or account.get("username"),
        "i_follow": account.get("i_follow", account.get("followed_by_me")),
        "verified": verified,
        "verified_type": vtype,
        "recent_interaction": account.get("recent_interaction"),
    }


def protection_block(account: dict, *, user_key: str, root=None, always_keep=(), keepers=(),
                     protected_handles=()) -> str | None:
    """Same protections the removal runner rechecks. Missing interaction data stays protected."""
    if verified_reason(account):
        return "verified"
    return execution_protection_reason(
        _fresh_from_record(account), always_keep=always_keep, protected_handles=protected_handles,
        recorded=account, keepers=keepers, require_interaction=True)


def partition(accounts: list[dict], *, user_key: str, root=None, scope: str | None = None,
              always_keep=(), keepers=(), protected_handles=(), inactivity_days: int | None = None) -> tuple[list[dict], list[dict]]:
    """High-confidence removable accounts, and everyone else (still a review card)."""
    auto, review = [], []
    for account in accounts or []:
        if not prefs.in_removal_scope(account, scope, inactivity_days):
            review.append(account)
            continue
        if not is_high_confidence(account):
            review.append(account)
            continue
        if protection_block(account, user_key=user_key, root=root, always_keep=always_keep,
                            keepers=keepers, protected_handles=protected_handles):
            review.append(account)
            continue
        auto.append(account)
    return auto, review


def count_report(summary: dict) -> str:
    handles = [str(h).lstrip("@") for h in (summary.get("removed_handles") or [])]
    n = int(summary.get("removed") or 0)
    who = ", ".join(f"@{h}" for h in handles) if handles else "no one"
    word = "account" if n == 1 else "accounts"
    return (f"Auto-removal removed {n} high-confidence {word}: {who}. "
            "Uncertain accounts stayed on review cards.")


def _selected(account: dict) -> dict:
    return {"handle": account.get("handle") or account.get("username"),
            "x_user_id": account.get("user_id") or account.get("x_user_id"),
            "auto_removal": True}


def authorize(user_key: str, snapshot_id: str, accounts: list[dict], *, root=None) -> None:
    rr._append(user_key, root, {
        "status": "AUTO_REMOVAL_SELECTION",
        "at": dt.datetime.now().astimezone().isoformat(),
        "snapshot_id": snapshot_id,
        "authorization": AUTH,
        "selected": [_selected(a) for a in accounts],
        "action": "NONE (authorization only)",
        "applies_to": "this run; a later switch affects only future runs",
    })


def run_auto_removals(user_key: str, snapshot_id: str, adapter, accounts: list[dict], *, root=None,
                      sleep=None, now_fn=None, out=None) -> dict[str, Any]:
    """Remove high-confidence bots only when this owner's auto-removal is on. Otherwise do nothing."""
    cfg = st.load_user_config_dict(root, user_key=user_key)
    review_handles = [a.get("handle") or a.get("username") for a in accounts or []]
    if not prefs.auto_removal_enabled(cfg):
        return {"ran": False, "reason": "auto-removal is off", "removed": 0, "removed_handles": [],
                "review": review_handles,
                "report": "Auto-removal is off. Nothing was removed without a card."}
    always_keep = st.load_always_keep(root, user_key=user_key)
    auto, review = partition(accounts, user_key=user_key, root=root, scope=prefs.cleanup_scope(cfg),
                             inactivity_days=prefs.inactivity_threshold(cfg), always_keep=always_keep, protected_handles=cfg.get("protected_handles") or [])
    if not auto:
        return {"ran": True, "removed": 0, "removed_handles": [],
                "review": [a.get("handle") or a.get("username") for a in review],
                "report": count_report({"removed": 0, "removed_handles": []})}
    authorize(user_key, snapshot_id, auto, root=root)
    kwargs = {"root": root}
    if sleep is not None:
        kwargs["sleep"] = sleep
    if now_fn is not None:
        kwargs["now_fn"] = now_fn
    if out is not None:
        kwargs["out"] = out
    summary = rr.run_removals(user_key, snapshot_id, adapter, **kwargs)
    summary = dict(summary)
    summary["ran"] = True
    summary["review"] = [a.get("handle") or a.get("username") for a in review]
    summary["report"] = count_report(summary)
    return summary
