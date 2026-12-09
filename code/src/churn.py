"""Follow/unfollow churn flag (v3.5.26), plus an info-only list of followed-back accounts that unfollowed the owner.

Churn = an account that followed the owner, dropped out of a later scan, then came back (one full leave-and-return
cycle). It is built ONLY from this owner's own saved follower snapshots (data/users/<user_key>/snapshots/*), which are
read, never changed. Rules:
  - Evidence only. It is a signal on review cards, never proof on its own. 2+ cycles is stronger.
  - Missing history is "Not available" (fewer than 3 usable saved scans), never a guess of zero or one.
  - A scan that looks incomplete (fewer than half the followers of the last good scan) is ignored, so a broken
    scan can't invent "left" events.
  - Protections still come first: accounts the owner follows, verified accounts, and Always Keep are never flagged
    (the classifier runs its protections before it reads any churn field).
  - Dates are scan dates: "left" is the first scan that no longer listed the account, "came back" is the first scan
    that listed it again.
  - Info-only list: accounts the owner followed (as of the previous scan) that no longer follow her. It is reported in
    the scan report. Nothing here unfollows, blocks, mutes, or writes to X.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

try:
    from . import storage as st
except ImportError:  # pragma: no cover
    import storage as st

NA = "Not available"
MIN_USABLE_SNAPSHOTS = 3        # a full cycle (present, gone, back) needs three scans
INCOMPLETE_FRACTION = 0.5       # a scan with under half the last good scan's followers is treated as incomplete
STRONG_CYCLES = 2
SIGNAL_PREFIX = "Follow/unfollow churn"
UNFOLLOWERS_FILE = "followed_unfollowers.json"


def churn_signal(cycles: Any) -> str:
    if isinstance(cycles, int) and not isinstance(cycles, bool) and cycles > 0:
        return f"{SIGNAL_PREFIX}: left and refollowed {cycles} time{'s' if cycles != 1 else ''}"
    return f"{SIGNAL_PREFIX}: {NA}"


def strength(cycles: Any) -> str | None:
    """'strong' for 2+ cycles, 'moderate' for one, None when none or Not available. Never proof alone."""
    if isinstance(cycles, bool) or not isinstance(cycles, int) or cycles < 1:
        return None
    return "strong" if cycles >= STRONG_CYCLES else "moderate"


def _id(x: Any) -> str:
    s = str(x or "").strip().lstrip("'")
    return s if s.isdigit() else ""


def _h(x: Any) -> str:
    return str(x or "").strip().lstrip("@").lower()


def _rec_id(rec: dict) -> str:
    return _id(rec.get("user_id") or rec.get("x_user_id") or rec.get("id") or rec.get("rest_id"))


def _rec_handle(rec: dict) -> str:
    return _h(rec.get("username") or rec.get("handle") or rec.get("screen_name"))


class Snapshot:
    """One saved scan, reduced to who was listed (and who the owner followed at that time)."""

    def __init__(self, snapshot_id: str, at: str | None, records: list[dict]):
        self.snapshot_id = snapshot_id
        self.at = at
        self.records = [r for r in records if isinstance(r, dict)]

    @property
    def count(self) -> int:
        return len(self.records)

    @property
    def date(self) -> str:
        return (self.at or "")[:10] or NA


def _aliases(snaps: Iterable[Snapshot]) -> dict[str, str]:
    """handle -> numeric id, learned from every scan, so an account listed once without an id still matches."""
    out: dict[str, str] = {}
    for s in snaps:
        for r in s.records:
            i, h = _rec_id(r), _rec_handle(r)
            if i and h:
                out[h] = i
    return out


def _key(rec: dict, alias: dict[str, str]) -> str:
    i = _rec_id(rec)
    if i:
        return i
    h = _rec_handle(rec)
    return alias.get(h) or (f"h:{h}" if h else "")


def load_history(user_key: str, root=None) -> list[Snapshot]:
    """This owner's saved scans, oldest first. Read-only. Only this user's own folder is ever read."""
    st.validate_user_key(user_key)
    base = st.snapshots_path(root, user_key=user_key)
    if not base.is_dir():
        return []
    snaps = []
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        cpath = d / "candidates.json"
        if not cpath.is_file():
            continue
        try:
            records = json.loads(cpath.read_text(encoding="utf-8"))
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").is_file() else {}
        except (OSError, ValueError):
            continue
        if not isinstance(records, list):
            continue
        at = (meta or {}).get("scan_completed") or (meta or {}).get("created_at")
        snaps.append(Snapshot(d.name, at, records))
    snaps.sort(key=lambda s: (s.at or "", s.snapshot_id))
    return snaps


def usable(snaps: list[Snapshot]) -> tuple[list[Snapshot], list[str]]:
    """Drop empty scans and scans that look incomplete next to the last good scan. Returns (usable, skipped ids)."""
    good, skipped = [], []
    for s in snaps:
        if s.count == 0 or (good and s.count < INCOMPLETE_FRACTION * good[-1].count):
            skipped.append(s.snapshot_id)
            continue
        good.append(s)
    return good, skipped


def cycles_for(presence: list[tuple[bool, str]]) -> dict[str, Any]:
    """presence: [(listed?, scan date)] oldest first. A cycle is listed, then not listed, then listed again."""
    seen, left_at, events = False, None, []
    for listed, date in presence:
        if listed:
            if left_at is not None:
                events.append({"left": left_at, "came_back": date})
                left_at = None
            seen = True
        elif seen and left_at is None:
            left_at = date
    return {"cycles": len(events), "events": events}


def analyze(history: list[Snapshot], current: Snapshot) -> dict[str, Any]:
    """Churn for every account listed in `current`, using the saved scans before it (oldest first).

    Returns {"available": bool, "reason": str|None, "by_key": {key: {cycles, events}}, "alias": {...},
             "scans_used": int, "scans_skipped": [ids]}.
    """
    good, skipped = usable(list(history) + [current])
    result: dict[str, Any] = {"available": False, "reason": None, "by_key": {}, "alias": {},
                              "scans_used": len(good), "scans_skipped": skipped}
    if current.snapshot_id in skipped or not good or good[-1].snapshot_id != current.snapshot_id:
        result["reason"] = "this scan looks incomplete, so churn was not judged"
        return result
    if len(good) < MIN_USABLE_SNAPSHOTS:
        result["reason"] = (f"needs at least {MIN_USABLE_SNAPSHOTS} saved scans, only {len(good)} so far")
        return result
    alias = _aliases(good)
    listed_by_scan = [{_key(r, alias) for r in s.records} - {""} for s in good]
    dates = [s.date for s in good]
    by_key: dict[str, Any] = {}
    for k in listed_by_scan[-1]:
        c = cycles_for([(k in listed, d) for listed, d in zip(listed_by_scan, dates)])
        by_key[k] = c
    result.update(available=True, by_key=by_key, alias=alias)
    return result


def annotate_records(raw_followers: list[dict], user_key: str, root=None, *, current_at: str | None = None,
                     current_snapshot_id: str = "__current__") -> dict[str, Any]:
    """Set churn_cycles / churn_events on this scan's raw follower records (in memory, before classification).

    churn_cycles is an int, or "Not available" when there isn't enough usable history. Returns a summary.
    """
    hist = load_history(user_key, root)
    cur = Snapshot(current_snapshot_id, current_at or "9999", list(raw_followers))
    res = analyze(hist, cur)
    alias = res["alias"] or _aliases(hist + [cur])
    flagged = strong = 0
    for rec in raw_followers:
        if not isinstance(rec, dict):
            continue
        if not res["available"]:
            rec["churn_cycles"], rec["churn_events"] = NA, []
            continue
        info = res["by_key"].get(_key(rec, alias)) or {"cycles": 0, "events": []}
        rec["churn_cycles"], rec["churn_events"] = info["cycles"], info["events"]
        flagged += 1 if info["cycles"] else 0
        strong += 1 if info["cycles"] >= STRONG_CYCLES else 0
    return {"available": res["available"], "reason": res["reason"], "scans_used": res["scans_used"],
            "scans_skipped": res["scans_skipped"], "churners": flagged, "strong_churners": strong}


def followed_unfollowers(user_key: str, root=None, *, current_records: list[dict],
                         current_at: str | None = None, current_snapshot_id: str = "__current__") -> dict[str, Any]:
    """INFO ONLY. Accounts the owner followed as of the previous scan that no longer follow her.

    Positive evidence only: the previous scan must have said the owner followed them. Nothing is done about them.
    """
    hist, _ = usable(load_history(user_key, root))
    cur = Snapshot(current_snapshot_id, current_at or "9999", list(current_records))
    out: dict[str, Any] = {"info_only": True, "action": "none", "available": False, "since_snapshot": None,
                           "since_date": None, "count": 0, "accounts": [],
                           "note": ("Info only: you followed these accounts as of the earlier scan and they no longer "
                                    "follow you. Some may be suspended or deleted. Nothing was changed on X.")}
    if not hist:
        out["reason"] = "no earlier saved scan to compare with"
        return out
    prev = hist[-1]
    if cur.count == 0 or cur.count < INCOMPLETE_FRACTION * prev.count:
        out["reason"] = "this scan looks incomplete, so the comparison was skipped"
        return out
    alias = _aliases(hist + [cur])
    now_keys = {_key(r, alias) for r in cur.records} - {""}
    accounts = []
    for r in prev.records:
        k = _key(r, alias)
        if not k or k in now_keys:
            continue
        if r.get("i_follow") is True or r.get("followed_by_me") is True:
            accounts.append({"handle": _rec_handle(r) or NA, "user_id": _rec_id(r) or NA,
                             "name": r.get("name") or NA})
    out.update(available=True, since_snapshot=prev.snapshot_id, since_date=prev.date,
               count=len(accounts), accounts=accounts)
    return out


def report_lines(summary: dict | None, unfollowers: dict | None) -> list[str]:
    """Plain lines for the scan report."""
    lines = []
    if summary is not None:
        if summary.get("available"):
            lines.append(f"Follow/unfollow churn: {summary['churners']} account(s) left and refollowed "
                         f"({summary['strong_churners']} with 2+ cycles). Evidence only, never proof alone.")
        else:
            lines.append(f"Follow/unfollow churn: {NA} ({summary.get('reason')}).")
    if unfollowers is not None:
        if unfollowers.get("available"):
            names = ", ".join(f"@{a['handle']}" for a in unfollowers["accounts"][:25]) or "none"
            more = max(0, unfollowers["count"] - 25)
            lines.append(f"Accounts you follow that stopped following you since {unfollowers['since_date']} "
                         f"(info only, no action taken): {unfollowers['count']}: {names}" +
                         (f" and {more} more" if more else ""))
        else:
            lines.append(f"Accounts you follow that stopped following you: {NA} ({unfollowers.get('reason')}).")
    return lines


def write_unfollowers(user_key: str, snapshot_id: str, unfollowers: dict, root=None) -> Path:
    """Write the info-only list into the NEW snapshot's own folder (a new file; no earlier file is changed)."""
    path = st.snapshot_dir(snapshot_id, root, user_key=user_key) / UNFOLLOWERS_FILE
    if not path.exists():
        st.save_json(path, unfollowers)
    return path
