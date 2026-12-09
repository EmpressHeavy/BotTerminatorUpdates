"""v3.5.26: 'Only the worst ones' also flags inactive accounts (no posts in 90+ days).

Made-up demo accounts only. Protections come first and stay unchanged.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import build_candidate_cards as bcc
import classify as cl
import owner_prefs as prefs

QUIET = dict(followers_count=80, following_count=90, post_count=40, account_age_days=800,
             has_default_avatar=False, bio="hi", deep_inspected=True, account_country_unavailable=True)


def _classified(days, uid, **kw):
    c = cl.Candidate(user_id=uid, username=f"demo_q{uid}", name="Demo Person", days_inactive_cheap=days,
                     days_inactive=days, followed_by_me=False, **QUIET, **kw)
    res = cl.classify(c)
    return dict(res, handle=c.username, user_id=uid, i_follow=False, verified=False, verified_type="none",
                days_inactive=days)


def test_inactive_90_plus_unverified_not_followed_is_in_narrow_scope():
    acct = _classified(120, "11")
    assert acct["label"].startswith("INACTIVE")
    assert prefs.in_removal_scope(acct, prefs.WORST) is True
    assert prefs.in_removal_scope(acct, prefs.EVERYTHING) is True
    # exactly at the threshold counts, and the numeric days alone are enough
    assert prefs.in_removal_scope({"label": "REVIEW", "days_inactive": 90, "i_follow": False}, prefs.WORST) is True


def test_45_day_inactive_is_not_included_on_inactivity_alone():
    acct = _classified(45, "12")
    assert not acct["label"].startswith("INACTIVE")
    assert prefs.in_removal_scope(acct, prefs.WORST) is False
    assert prefs.in_removal_scope({"label": "REVIEW", "days_inactive": 89, "i_follow": False}, prefs.WORST) is False
    assert prefs.in_removal_scope(acct, prefs.EVERYTHING) is True  # broad scope unchanged


def test_owner_threshold_is_used_and_defaults_to_90():
    assert prefs.inactivity_threshold({}) == 90
    assert prefs.inactivity_threshold({"protection": {"inactivity_days_threshold": 60}}) == 60
    assert prefs.inactivity_threshold({"protection": {"inactivity_days_threshold": "bad"}}) == 90
    acct = {"label": "REVIEW", "days_inactive": 70, "i_follow": False}
    assert prefs.in_removal_scope(acct, prefs.WORST, 60) is True
    assert prefs.in_removal_scope(acct, prefs.WORST, 90) is False


def test_protected_accounts_are_never_flagged_for_inactivity():
    base = {"label": "INACTIVE / REMOVE CANDIDATE", "days_inactive": 400, "i_follow": False,
            "verified": False, "verified_type": "none"}
    assert prefs.in_removal_scope(base, prefs.WORST) is True
    assert prefs.in_removal_scope(dict(base, i_follow=True), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base, followed_by_me=True), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base, verified=True), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base, verified_type="blue"), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base, always_keep=True), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base, inactive_mutual=True), prefs.WORST) is False


def test_generic_bot_like_stays_off_cards_under_narrow_scope():
    generic = {"label": "BOT-LIKE / REMOVE CANDIDATE", "signals": ["Extreme following ratio"], "days_inactive": 3,
               "i_follow": False}
    assert prefs.in_removal_scope(generic, prefs.WORST) is False
    assert prefs.in_removal_scope(generic, prefs.EVERYTHING) is True
    crypto = dict(generic, bio="crypto signals")
    assert prefs.in_removal_scope(crypto, prefs.WORST) is True


def test_cards_keep_protections_first_with_inactive_in_scope():
    inactive = {"handle": "demo_in", "user_id": "21", "label": "INACTIVE / REMOVE CANDIDATE", "days_inactive": 200,
                "i_follow": False, "verified": False, "verified_type": "none", "removal_card_eligible": True}
    followed = dict(inactive, handle="demo_fol", user_id="22", i_follow=True)
    verified = dict(inactive, handle="demo_ver", user_id="23", verified=True, verified_type="blue")
    keep = dict(inactive, handle="demo_keep", user_id="24", always_keep=True)
    mutual = dict(inactive, handle="demo_mut", user_id="25", i_follow=True, inactive_mutual=True)
    accounts = [a for a in (inactive, followed, verified, keep, mutual)
                if prefs.in_removal_scope(a, prefs.WORST, 90) or a.get("inactive_mutual")]
    res = bcc.build_cards(accounts)
    assert [a["handle"] for a in res["accounts"]] == ["demo_in"]
    assert {e["handle"] for e in res["excluded"]} == {a["handle"] for a in accounts} - {"demo_in"}


def test_wording_matches_everywhere():
    assert "inactive accounts (no posts in 90+ days)" in prefs.SCOPE_DETAILS[prefs.WORST]
    card = prefs.scope_card({})
    assert "inactive accounts with no posts in 90+ days" in card["prompt"]
    assert "inactive accounts with no posts in 90+ days" in prefs.SCOPE_QUESTION
