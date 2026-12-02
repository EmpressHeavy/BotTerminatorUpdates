"""Daily scan routine (beta feedback 2026-10-20). Time picked by each owner at setup (config daily_scan.time,
HH:MM in the owner's time zone). Each run: read the Book, scan, then show TWO cards: likely bots (groups of 5)
and a few inactive mutuals. Nothing is removed without the owner's marks. Optional reminder via the owner's
front-door bot (a reminder message is an outgoing message: only if the owner turned it on at setup).

Not the same thing: the optional "Terminate reminder" (src/terminate_reminder.py), the bot's own "Hey, want to
terminate some bots?" card in chat (daily, or weekly on a chosen day). Its Yes button runs scan_steps() below."""
from __future__ import annotations

import re

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
# Last, and only after results are delivered. Not a gate. See src/tip_prompt.py.
TIP_STEP = ("optional tip, after the scan results are already delivered and never during first-run setup: "
            "tip_prompt.record_use(user_key, kind='scan'); send the prompt only when show is true. "
            "Never wait on it and never block or delay this scan. Bot Terminator stays free.")
VERIFIED_STEP = ("verified check: one line in the run report from visual_verified.summary_line "
                 "(blue badge only: data-testid icon-verified, or the svg aria-label next to the display name; "
                 "never page text, a URL, a bio, or a paid X API; an unknown badge skips that account and the run continues)")


def _lists_on_this_daily_run(cfg: dict) -> bool:
    """List checks ride along with the daily scan when they are on and the cadence is nightly.

    Weekly list checks are a separate schedule, so they are not part of this daily run.
    A missing cadence is nightly (the default)."""
    if not (cfg.get("lists") or {}).get("enabled"):
        return False
    try:
        from . import owner_prefs as prefs
    except ImportError:  # pragma: no cover
        import owner_prefs as prefs
    return prefs.list_check_nightly(cfg)


def validate_time(t: str) -> str:
    t = (t or "").strip()
    if not TIME_RE.match(t):
        raise ValueError("daily scan time must be HH:MM (24-hour), e.g. 09:00")
    return t


def scan_steps(cfg: dict) -> list[str]:
    """The steps of one daily scan. The terminate reminder's "Yes" button runs these same steps now.

    The tip step is last. It does not gate the scan."""
    steps = ["preflight: recheck Google Sheets + Google Drive, read the Bot Terminator Book",
             "scan new followers (signed-in browser: Profile > Followers)",
             "card 1: likely bots (build_candidate_cards.render_cards)",
             "card 2: inactive mutuals (inactive_mutuals.build_card)"]
    if _lists_on_this_daily_run(cfg):
        steps += ["lists: scope card first (lists_scan.scope_card): 'Only lists from people I don't follow back' "
                  "or 'Show all lists'; that run sticks to the choice",
                  "lists: rescan lists you're on (signed-in browser: Profile > Lists > Lists you're on; "
                  "lists_scan.build_snapshot), report them",
                  "lists: detect soft-blocked owners who added you again (list_runner.detect_returns)",
                  "cards: negative lists, 4 per card + Remove / Keep buttons (list_cards.build_cards); then the "
                  "final skipped-lists card",
                  "on each 'Remove me ...' tap: leave the chosen lists NOW, one at a time (list_flow, "
                  "docs/list_runbook.md); write each list to List Graveyard the moment its task finishes",
                  "card: repeat offenders (list_cards.build_repeat_offender_card)"]
    steps.append(VERIFIED_STEP)
    steps.append(TIP_STEP)
    return steps


def routine_spec(cfg: dict) -> dict:
    scan = cfg.get("daily_scan") or {}
    try:
        from . import owner_prefs as prefs
    except ImportError:  # pragma: no cover
        import owner_prefs as prefs
    if not prefs.daily_scan_on(cfg):
        return {"name": "Bot Terminator daily scan", "enabled": False, "on_demand": True, "cron": None,
                "time_zone": cfg.get("time_zone") or "America/Los_Angeles", "steps": scan_steps(cfg),
                "reminder_via_front_door": bool(scan.get("reminder_via_front_door")),
                "removes_without_marks": False, "cadence": prefs.cadence(cfg),
                "note": "Daily scan is off. Cleanups run when the owner asks."}
    t = validate_time(scan.get("time", ""))
    hh, mm = t.split(":")
    tr = cfg.get("terminate_reminder") or {}
    return {"name": "Bot Terminator daily scan", "cron": f"{int(mm)} {int(hh)} * * *",
            "time_zone": cfg.get("time_zone") or "America/Los_Angeles",
            "steps": scan_steps(cfg),
            "reminder_via_front_door": bool(scan.get("reminder_via_front_door")),
            # the bot's own chat nudge (daily or weekly) is a separate routine (terminate_reminder.routine_spec); nothing here sends it
            "terminate_reminder": ({"enabled": True, "time": tr.get("time"), "routine": "Bot Terminator terminate reminder"}
                                   if tr.get("enabled") else {"enabled": False}),
            "removes_without_marks": False, "cadence": prefs.cadence(cfg)}
