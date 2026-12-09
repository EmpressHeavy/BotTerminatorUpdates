"""Per-user scope, cadence, and auto-removal (v3.5.26). Defaults for every owner.

Nothing here is one person's handle or private list. Each setting lives in that owner's
config.json. A switch is logged and applies to future runs only.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

try:
    from . import storage as st
except ImportError:  # pragma: no cover
    import storage as st

EVERYTHING, WORST = "everything_suspicious", "only_the_worst"
SCOPE_LABELS = {
    EVERYTHING: "Everything suspicious",
    WORST: "Only the worst ones",
}
SCOPE_DETAILS = {
    EVERYTHING: "bot-like, spam, impersonators, and inactive followers you don't follow back",
    WORST: "scams, impersonators, spam sellers, crypto pushers, inactive accounts (no posts in 90+ days), and repeat follow/unfollow churners (2+ cycles)",
}
CSV_WEEKLY, CSV_MONTHLY = "weekly", "monthly"
LIST_NIGHTLY, LIST_WEEKLY = "nightly", "weekly"
SCAN_ON, SCAN_OFF = "on", "off"
DEFAULT_INACTIVITY_DAYS = 90
# Words that mark "the worst" (scams, impersonators, spam sellers, crypto). Generic bot-like accounts
# without one of these stay off the cards under "Only the worst ones". Inactive accounts (no posts for
# the owner's inactivity threshold, default 90 days) are flagged separately in in_removal_scope.
_WORST_MARKERS = ("scam", "impersonat", "crypto", "forex", "spam", "seller", "giveaway", "phishing", "pusher")

AUTO_QUESTION = ("Auto-removal removes only high-confidence bots without a card, within your daily cap, "
                 "and then tells you who was removed. Uncertain accounts still come to you as cards. "
                 "Turn it on? (yes/no; default: no)")
SCOPE_QUESTION = ("What should I clean up? Everything suspicious (default: bot-like, spam, impersonators, "
                  "and inactive followers you don't follow back) or Only the worst ones "
                  "(scams, impersonators, spam sellers, crypto pushers, inactive accounts with no posts in 90+ days, and repeat follow/unfollow churners)?")
CSV_QUESTION = "How often should I save the CSV backup? Weekly (default) or monthly?"
LIST_CADENCE_QUESTION = "How often should I check lists you're on? Nightly (default) or weekly?"
DAILY_SCAN_QUESTION = ("Should I run the daily scan on a schedule? (yes/no; default: yes; "
                       "no means cleanups only when you ask)")

_YES = {"yes", "y", "on", "true", "1"}
_NO = {"no", "n", "off", "false", "0"}


def _section(cfg: dict | None, key: str, default: dict) -> dict:
    raw = (cfg or {}).get(key)
    out = dict(default)
    if isinstance(raw, dict):
        out.update(raw)
    return out


def auto_removal_enabled(cfg: dict | None) -> bool:
    """Missing means off. Opt-in only."""
    raw = (cfg or {}).get("auto_removal")
    if isinstance(raw, dict):
        return bool(raw.get("enabled"))
    return False


def cleanup_scope(cfg: dict | None) -> str:
    raw = (cfg or {}).get("cleanup_scope") or EVERYTHING
    return raw if raw in SCOPE_LABELS else EVERYTHING


def cadence(cfg: dict | None) -> dict:
    raw = (cfg or {}).get("cadence") if isinstance((cfg or {}).get("cadence"), dict) else {}
    csv = raw.get("csv_backup") if raw.get("csv_backup") in (CSV_WEEKLY, CSV_MONTHLY) else CSV_WEEKLY
    lists = raw.get("list_check") if raw.get("list_check") in (LIST_NIGHTLY, LIST_WEEKLY) else LIST_NIGHTLY
    scan = raw.get("daily_scan") if raw.get("daily_scan") in (SCAN_ON, SCAN_OFF) else SCAN_ON
    return {"csv_backup": csv, "list_check": lists, "daily_scan": scan}


def daily_scan_on(cfg: dict | None) -> bool:
    return cadence(cfg)["daily_scan"] == SCAN_ON


def list_check_nightly(cfg: dict | None) -> bool:
    return cadence(cfg)["list_check"] == LIST_NIGHTLY


def csv_backup_every_days(cfg: dict | None) -> int:
    return 7 if cadence(cfg)["csv_backup"] == CSV_WEEKLY else 30


def inactivity_threshold(cfg: dict | None) -> int:
    """The owner's inactivity threshold in days (protection.inactivity_days_threshold, default 90)."""
    raw = ((cfg or {}).get("protection") or {}).get("inactivity_days_threshold")
    try:
        days = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_INACTIVITY_DAYS
    return days if days > 0 else DEFAULT_INACTIVITY_DAYS


def _protected_for_scope(account: dict) -> bool:
    """Owner follows them (this includes inactive mutuals), verified, or Always Keep: never flagged on
    inactivity or churn alone."""
    a = account or {}
    if a.get("i_follow") or a.get("followed_by_me") or a.get("inactive_mutual") or a.get("always_keep"):
        return True
    return bool(a.get("verified") or str(a.get("verified_type") or "none").lower() not in ("none", "", "false"))


def _inactive_for_scope(account: dict, threshold: int) -> bool:
    """True only for a non-followed, unverified, not-kept account with no posts for >= threshold days.

    Protections come first: accounts the owner follows, verified accounts, Always Keep, and
    inactive mutuals are never flagged on inactivity.
    """
    a = account or {}
    if _protected_for_scope(a):
        return False
    label = str(a.get("label") or "").upper()
    if label.startswith("INACTIVE") or "+ INACTIVE" in label:
        return True
    days = a.get("days_inactive")
    if isinstance(days, bool) or not isinstance(days, (int, float)):
        return False
    return days >= threshold


CHURN_STRONG_CYCLES = 2


def _churn_for_scope(account: dict) -> bool:
    """Only the worst ones includes follow/unfollow churners with 2+ full cycles. One cycle alone is not enough,
    and "Not available" is never counted. Protections come first."""
    a = account or {}
    if _protected_for_scope(a):
        return False
    cycles = a.get("churn_cycles")
    return isinstance(cycles, int) and not isinstance(cycles, bool) and cycles >= CHURN_STRONG_CYCLES


def in_removal_scope(account: dict, scope: str | None = None, inactivity_days: int | None = None) -> bool:
    """Default scope (Everything suspicious) includes every candidate.

    'Only the worst ones' includes scams, impersonators, spam sellers, crypto pushers, inactive
    accounts (no posts for the inactivity threshold, default 90 days) the owner doesn't follow back, and
    follow/unfollow churners with 2+ leave-and-return cycles (one cycle alone is not enough).
    Generic bot-like accounts that are none of those stay off the cards. Protections still win.
    """
    if (scope or EVERYTHING) != WORST:
        return True
    if _inactive_for_scope(account, inactivity_days or DEFAULT_INACTIVITY_DAYS):
        return True
    if _churn_for_scope(account):
        return True
    blob = " ".join(str(s) for s in ((account or {}).get("signals") or []))
    blob += " " + " ".join(str((account or {}).get(k) or "") for k in ("bio", "name", "reason"))
    return any(m in blob.lower() for m in _WORST_MARKERS)


def _card(prompt: str, options: list[tuple[str, str]]) -> dict:
    return {"multiSelect": False, "allowCustom": False, "prompt": prompt,
            "options": [{"label": label, "value": value} for label, value in options]}


def auto_removal_card(cfg: dict | None = None) -> dict:
    on = auto_removal_enabled(cfg)
    state = "on" if on else "off"
    return _card(
        f"Auto-removal is {state}. When it's on, I remove only high-confidence bots (several bot signals, "
        "protections rechecked) without a card, within your daily cap, and then tell you who was removed. "
        "Uncertain accounts still come to you as cards. It's off unless you turn it on.",
        [("Leave auto-removal off", "off"), ("Turn auto-removal on", "on")])


def scope_card(cfg: dict | None = None) -> dict:
    current = SCOPE_LABELS[cleanup_scope(cfg)]
    return _card(
        f"What should I clean up? Right now: {current}. "
        "Everything suspicious includes bot-like accounts, spam, impersonators, and inactive followers you don't follow back. "
        "Only the worst ones is scams, impersonators, spam sellers, crypto pushers, inactive accounts with no posts in 90+ days, and accounts that left and refollowed you 2+ times.",
        [(SCOPE_LABELS[EVERYTHING], EVERYTHING), (SCOPE_LABELS[WORST], WORST)])


def csv_cadence_card(cfg: dict | None = None) -> dict:
    current = cadence(cfg)["csv_backup"]
    return _card(f"How often should I save the CSV backup? Right now: {current}.",
                 [("Weekly", CSV_WEEKLY), ("Monthly", CSV_MONTHLY)])


def list_cadence_card(cfg: dict | None = None) -> dict:
    current = cadence(cfg)["list_check"]
    return _card(f"How often should I check lists you're on? Right now: {current}.",
                 [("Nightly", LIST_NIGHTLY), ("Weekly", LIST_WEEKLY)])


def daily_scan_card(cfg: dict | None = None) -> dict:
    current = cadence(cfg)["daily_scan"]
    return _card("Should I run the daily scan on a schedule? Off means cleanups only when you ask. "
                 f"Right now: {current}.",
                 [("Daily scan on", SCAN_ON), ("Daily scan off", SCAN_OFF)])


def setup_cards(cfg: dict | None = None) -> list[dict]:
    return [auto_removal_card(cfg), scope_card(cfg), csv_cadence_card(cfg), list_cadence_card(cfg), daily_scan_card(cfg)]


def monthly_cards(cfg: dict | None = None) -> list[dict]:
    """Same choices as setup, offered again at the monthly check-in. Each card is two options."""
    return setup_cards(cfg)


def status_line(cfg: dict | None) -> str:
    c = cadence(cfg)
    scope = SCOPE_LABELS[cleanup_scope(cfg)]
    auto = "ON" if auto_removal_enabled(cfg) else "OFF (default)"
    return (f"Auto-removal: {auto}. Scope: {scope}. CSV backup: {c['csv_backup']}. "
            f"List check: {c['list_check']}. Daily scan: {c['daily_scan']}.")


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat()


def _log(user_key: str, root, entry: dict) -> None:
    p = st.user_data_root(user_key, root) / "settings_log.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    st.apply_user_permissions(user_key, root)


def _load(user_key: str, root) -> tuple[dict, Any]:
    cfg = st.load_user_config_dict(root, user_key=user_key)
    path = st.user_config_path(root, user_key=user_key)
    if path is None:
        raise ValueError(f"no config for {user_key}")
    return cfg, path


def _store(user_key: str, root, cfg: dict, path) -> dict:
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    st.apply_user_permissions(user_key, root)
    return cfg


def _switch(user_key: str, root, cfg: dict, path, *, setting: str, before, after, by: str) -> dict:
    if before == after:
        return cfg
    cfg_out = _store(user_key, root, cfg, path)
    _log(user_key, root, {"at": _now(), "setting": setting, "from": before, "to": after, "by": by,
                          "applies_to": "future runs only"})
    return cfg_out


def set_auto_removal(user_key: str, enabled: bool, *, root=None, by: str = "owner") -> dict:
    cfg, path = _load(user_key, root)
    section = _section(cfg, "auto_removal", {"enabled": False})
    before, after = bool(section.get("enabled")), bool(enabled)
    section["enabled"] = after
    cfg["auto_removal"] = section
    return _switch(user_key, root, cfg, path, setting="auto_removal", before=before, after=after, by=by)


def set_scope(user_key: str, scope: str, *, root=None, by: str = "owner") -> dict:
    if scope not in SCOPE_LABELS and scope not in SCOPE_LABELS.values():
        raise ValueError("scope must be Everything suspicious or Only the worst ones")
    if scope in SCOPE_LABELS.values():
        scope = next(k for k, v in SCOPE_LABELS.items() if v == scope)
    cfg, path = _load(user_key, root)
    before = cleanup_scope(cfg)
    cfg["cleanup_scope"] = scope
    return _switch(user_key, root, cfg, path, setting="cleanup_scope", before=before, after=scope, by=by)


def set_cadence(user_key: str, *, root=None, by: str = "owner", csv_backup: str | None = None,
                list_check: str | None = None, daily_scan: str | None = None) -> dict:
    cfg, path = _load(user_key, root)
    current = cadence(cfg)
    nxt = dict(current)
    if csv_backup is not None:
        if csv_backup not in (CSV_WEEKLY, CSV_MONTHLY):
            raise ValueError("csv backup cadence must be weekly or monthly")
        nxt["csv_backup"] = csv_backup
    if list_check is not None:
        if list_check not in (LIST_NIGHTLY, LIST_WEEKLY):
            raise ValueError("list check cadence must be nightly or weekly")
        nxt["list_check"] = list_check
    if daily_scan is not None:
        if daily_scan not in (SCAN_ON, SCAN_OFF):
            raise ValueError("daily scan must be on or off")
        nxt["daily_scan"] = daily_scan
    cfg["cadence"] = nxt
    return _switch(user_key, root, cfg, path, setting="cadence", before=current, after=nxt, by=by)


def parse_yes_no(answer: str, *, default: bool) -> bool:
    a = str(answer or "").strip().lower()
    if a in _YES:
        return True
    if a in _NO:
        return False
    if not a:
        return default
    raise ValueError("answer yes or no")
