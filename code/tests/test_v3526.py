"""v3.5.26: robust removals, visual verified badge, hostile list names, opt-in auto mode, scope and cadence.

Made-up demo accounts only. No X calls, no owner handles, no secrets.
"""
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import auto_removal
import classify as cl
import lists_scan as ls
import list_cards as lc
import owner_prefs as prefs
import removal_flow as rf
import removal_runner as rr
import storage as st
import visual_verified as vv
from automatic_policy import independent_bot_signals
from protections import verified_reason
from removal_test_adapter import DryTestAdapter
from test_removal_runner import UK, env, hist, select, run  # noqa: F401


def test_click_plan_avoids_pay_and_requires_the_overflow_menu():
    plan = rf.removal_click_plan({"handle": "@demo_01"})
    assert plan["parallel"] is False and plan["one_at_a_time"] is True
    assert plan["spacing_seconds"] == 10
    assert plan["overflow"]["test_id"] == "userActions"
    assert plan["overflow"]["accessible_name"] == "More"
    assert "X Money" in plan["overflow"]["never_click"] and "Tip" in plan["overflow"]["never_click"]
    assert plan["menu_must_contain"] == "Remove this follower"
    assert plan["confirm_before"] == "Follows you"
    assert plan["retry_once_if_still_following"] is True
    assert "awaiting_retry" in plan["if_still_following"]
    assert rf.is_pay_prompt("pay_prompt", "passkey")
    assert rf.page_stop_reason({"page_notice": "Something went wrong"}) == "something went wrong"
    assert rf.profile_skip_reason({"profile_state": "content_warning"}) == "content_warning"


def test_url_containing_verified_is_not_a_badge():
    link = {"tag": "a", "href": "https://x.com/i/user/verified", "text": "Verified",
            "adjacent_to_display_name": True}
    profile = {"url": "https://x.com/i/user/verified", "bio": "Verified creator", "page_text": "Verified",
               "links": [link], "elements": [link], "name_row_seen": True}
    assert vv.badge_state(profile) == vv.NOT_VERIFIED
    assert vv.USES_PAID_X_API is False
    assert verified_reason({"profile_url": "https://x.com/i/user/verified", "bio": "Verified",
                            "page_text": "Verified account"}) is None
    assert vv.badge_state({"url": "https://x.com/verified", "page_text": "Verified"}) == vv.UNKNOWN
    assert vv.badge_state({"elements": [{"testid": "icon-verified"}], "name_row_seen": True}) == vv.VERIFIED
    assert vv.badge_state({"elements": [{"tag": "svg", "aria_label": "Verified account",
                                        "adjacent_to_display_name": True}]}) == vv.VERIFIED
    assert "unknown skipped" in vv.summary_line(1, 2, 1)
    assert "no badge read" in vv.summary_line()


def test_unknown_badge_skips_one_account_and_the_run_continues(env):
    sel = select(env)
    fresh = {sel[0]: {"visual_profile": {"url": "https://x.com/i/user/verified", "page_text": "Verified",
                                         "bio": "Verified"}}}
    s = run(env, DryTestAdapter(fresh=fresh))
    assert s["stopped_reason"] is None and s["removed"] == len(sel) - 1
    assert any("unknown" in x["reason"] for x in s["skipped"])
    assert "unknown" in s["verified_check"] and "no paid X API" not in s["verified_check"] or "unknown" in s["verified_check"]


def test_something_went_wrong_stops_the_day(env):
    sel = select(env)
    fresh = {h: {"page_notice": "Something went wrong"} for h in sel}
    a = DryTestAdapter(fresh=fresh)
    s = run(env, a)
    assert s["stopped_reason"] == "something went wrong" and s["removed"] == 0
    assert not [c for c in a.calls if c[0] == "remove"]
    with pytest.raises(rr.RefusedError, match="paused for today"):
        run(env, DryTestAdapter())


def test_pay_prompt_cancels_and_stops(env):
    select(env)
    s = run(env, DryTestAdapter(results=[rr.RemovalResult("pay_prompt", "Use your passkey to pay")]))
    assert s["stopped_reason"] == "pay prompt" and s["removed"] == 0
    assert any(e.get("status") == "REMOVAL_STOPPED" and e.get("locks_day") for e in hist(env))


def test_suspended_profile_is_skipped(env):
    sel = select(env)
    s = run(env, DryTestAdapter(fresh={sel[0]: {"profile_state": "suspended"}}))
    assert s["removed"] == len(sel) - 1
    assert any("suspended" in x["reason"] for x in s["skipped"])
    assert s["stopped_reason"] is None


def test_hostile_list_names_are_negative_and_sort_first(tmp_path):
    uk = "demo_lists_v3526"
    d = st.user_data_root(uk, tmp_path)
    d.mkdir(parents=True)
    (d / "config.json").write_text(json.dumps({
        "user_key": uk, "runtime": "grokbot", "owner_x_handle": "@demo",
        "data_root_relative": f"data/users/{uk}", "time_zone": "America/Los_Angeles",
        "daily_removal_cap": 10, "lists": {"enabled": True}}))
    assert ls.classify_list({"name": "Xbots"})["tone"] == ls.NEGATIVE
    assert ls.classify_list({"name": "bots"})["tone"] == ls.NEGATIVE
    assert ls.classify_list({"name": "idiots"})["tone"] == ls.NEGATIVE
    assert ls.classify_list({"name": "r*tards"})["tone"] == ls.NEGATIVE
    assert ls.classify_list({"name": "r3t4rds"})["tone"] == ls.NEGATIVE
    softened = ls.classify_list({"name": "Best AI bots", "description": "bot builders I love"})
    assert softened["tone"] == ls.REVIEW
    assert ls.classify_list({"name": "Gardening"})["tone"] == ls.OK
    snap = ls.build_snapshot(uk, tmp_path, records=[
        {"list_id": "1", "name": "Gardening", "owner_handle": "demo_a"},
        {"list_id": "2", "name": "Xbots", "owner_handle": "demo_b"},
        {"list_id": "3", "name": "Rust", "owner_handle": "demo_c"},
    ])
    names = [r["name"] for r in snap["lists"]]
    assert names[0] == "Xbots"
    cards = lc.build_cards(uk, snap["snapshot_id"], tmp_path)
    assert cards[0]["card_spec"]["options"][0]["label"].endswith("Xbots")


def test_non_latin_script_is_not_a_flag_on_its_own():
    healthy = dict(followers_count=400, following_count=380, post_count=500, account_age_days=1000,
                   days_inactive_cheap=2, has_default_avatar=False, profile_complete=True, bio="hello")
    arabic = cl.classify(cl.Candidate(user_id="1", username="demo_ar", name="محمد", **healthy))
    latin = cl.classify(cl.Candidate(user_id="2", username="demo_lat", name="Demo Person", **healthy))
    accented = cl.classify(cl.Candidate(user_id="3", username="demo_jose", name="José", **healthy))
    assert arabic["label"] == latin["label"] == accented["label"] == "KEEP"
    assert cl.SCRIPT_NOTE not in (arabic.get("signals") or [])
    assert not cl.has_non_latin_script("José", "cafe")
    assert cl.has_non_latin_script("محمد", "")
    assert cl.has_non_latin_script("Иван", "")

    bottish = dict(followers_count=2, following_count=7000, post_count=100, account_age_days=40,
                   has_default_avatar=True, bio="crypto signals", days_inactive_cheap=1, deep_inspected=True)
    ar_bot = cl.classify(cl.Candidate(user_id="4", username="demo_ar_bot", name="محمد", **bottish))
    lat_bot = cl.classify(cl.Candidate(user_id="5", username="demo_lat_bot", name="Crypto Pin", **bottish))
    assert ar_bot["label"] == lat_bot["label"]
    assert cl.SCRIPT_NOTE in ar_bot["signals"] and cl.SCRIPT_NOTE not in lat_bot["signals"]
    assert any(s != cl.SCRIPT_NOTE and not s.lower().startswith("unverified") for s in ar_bot["signals"])
    assert all(not s.lower().startswith("non-latin") for s in independent_bot_signals(ar_bot["signals"]))

    quiet = dict(followers_count=80, following_count=90, post_count=40, account_age_days=800,
                 has_default_avatar=False, bio="hi", days_inactive_cheap=200, days_inactive=200,
                 deep_inspected=True, account_country_unavailable=True)
    inactive = cl.classify(cl.Candidate(user_id="6", username="demo_quiet", name="محمد", followed_by_me=False, **quiet))
    assert inactive["label"].startswith("INACTIVE")
    assert prefs.in_removal_scope(inactive, prefs.EVERYTHING) is True
    assert prefs.in_removal_scope(inactive, prefs.WORST) is True  # inactive 90+ days is flagged under the narrow scope
    scam = {"label": "BOT-LIKE / REMOVE CANDIDATE", "signals": ["Possible impersonation of someone you follow"],
            "bio": "crypto giveaway"}
    assert prefs.in_removal_scope(scam, prefs.WORST) is True


def test_auto_removal_is_opt_in_and_reports_who(env):
    high = {"handle": "demo_bot", "user_id": "424242", "label": "BOT-LIKE / REMOVE CANDIDATE",
            "signals": ["Extreme following ratio", "Sparse/incomplete profile"], "i_follow": False, "followed_by_me": False,
            "verified": False, "verified_type": "none", "recent_interaction": False}
    unsure = {"handle": "demo_maybe", "user_id": "434343", "label": "REVIEW", "signals": ["Unverified"],
              "i_follow": False, "verified": False, "verified_type": "none", "recent_interaction": False}
    auto, review = auto_removal.partition([high, unsure], user_key=UK, root=env["root"], scope=prefs.EVERYTHING)
    assert [a["handle"] for a in auto] == ["demo_bot"] and [a["handle"] for a in review] == ["demo_maybe"]
    off = auto_removal.run_auto_removals(UK, env["sid"], DryTestAdapter(), [high, unsure], root=env["root"],
                                         sleep=lambda s: None, out=io.StringIO())
    assert off["ran"] is False and off["removed"] == 0
    prefs.set_auto_removal(UK, True, root=env["root"], by="owner")
    on = auto_removal.run_auto_removals(UK, env["sid"], DryTestAdapter(), [high, unsure], root=env["root"],
                                        sleep=lambda s: None, out=io.StringIO())
    assert on["removed"] == 1 and "@demo_bot" in on["report"] and "demo_maybe" in on["review"]
    log = (env["dir"] / "settings_log.jsonl").read_text()
    assert "auto_removal" in log and "future runs only" in log
    prefs.set_auto_removal(UK, False, root=env["root"], by="owner")
    later = auto_removal.run_auto_removals(UK, env["sid"], DryTestAdapter(), [high], root=env["root"],
                                           sleep=lambda s: None, out=io.StringIO())
    assert later["ran"] is False


def test_scope_and_cadence_default_and_switch_future_only(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "templates").mkdir()
    (tmp_path / "config" / "default_user_config.json").write_text((ROOT / "config" / "default_user_config.json").read_text())
    (tmp_path / "templates" / "bot_terminator_book.md").write_text((ROOT / "templates" / "bot_terminator_book.md").read_text())
    import new_user
    p = new_user.create_user("demo_prefs", "@demo_h", daily_cap=10, scan_time="09:00", root=tmp_path)
    cfg = json.loads(p.read_text())
    assert cfg["auto_removal"]["enabled"] is False
    assert cfg["cleanup_scope"] == "everything_suspicious"
    assert cfg["cadence"] == {"csv_backup": "weekly", "list_check": "nightly", "daily_scan": "on"}
    assert cfg["daily_scan"] == {"time": "09:00", "reminder_via_front_door": False}
    assert "default: no" in prefs.AUTO_QUESTION
    assert prefs.AUTO_QUESTION in new_user.SETUP_QUESTIONS
    prefs.set_scope("demo_prefs", "only_the_worst", root=tmp_path)
    prefs.set_cadence("demo_prefs", root=tmp_path, csv_backup="monthly", list_check="weekly", daily_scan="off")
    saved = json.loads(p.read_text())
    assert saved["cleanup_scope"] == "only_the_worst"
    assert saved["cadence"]["csv_backup"] == "monthly" and saved["cadence"]["daily_scan"] == "off"
    import daily_routine
    spec = daily_routine.routine_spec(saved)
    assert spec["on_demand"] is True and spec["cron"] is None
    steps = " ".join(daily_routine.scan_steps(dict(saved, lists={"enabled": True})))
    assert "lists:" not in steps  # weekly list check is not part of the daily run
    logged = (st.user_data_root("demo_prefs", tmp_path) / "settings_log.jsonl").read_text()
    assert logged.count("future runs only") >= 2
    for card in prefs.setup_cards(saved):
        assert len(card["options"]) <= 6


def test_installed_version_label_is_current():
    for rel in (ROOT / "docs/skills/bot-terminator-getting-started.md",
                ROOT.parent / "skills/bot-terminator-getting-started/SKILL.md"):
        text = rel.read_text(encoding="utf-8")
        assert "installed_version v3.5.24" not in text
        assert "currently v3.5.26" in text
        assert rf.missing_terms(text) == []
