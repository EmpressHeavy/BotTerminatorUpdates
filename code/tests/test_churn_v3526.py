"""v3.5.26: follow/unfollow churn flag + info-only list of followed accounts that stopped following the owner.

Made-up demo accounts only. No X calls, no owner handles, no secrets. Nothing here acts on X.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from preflight_helpers import confirmed  # noqa: E402
import build_snapshot as bs
import card_text as ct
import churn
import classify as cl
import owner_prefs as prefs
import run_classify_pipeline as rp
import storage as st
from automatic_policy import independent_bot_signals

UK = "demo_churn"
HEALTHY = dict(followers_count=100, following_count=1200, post_count=50, account_age_days=700,
               days_inactive_cheap=40, has_default_avatar=False, profile_complete=True, bio="hello", deep_inspected=True)


def _write_snap(root, user_key, sid, at, accounts):
    """accounts: [(user_id, handle, i_follow)] saved exactly like a real scan's candidates.json + meta.json."""
    d = st.snapshot_dir(sid, root, user_key=user_key)
    d.mkdir(parents=True)
    rows = [{"user_id": uid, "username": h, "i_follow": f, "followed_by_me": f} for uid, h, f in accounts]
    (d / "candidates.json").write_text(json.dumps(rows))
    (d / "meta.json").write_text(json.dumps({"snapshot_id": sid, "scan_completed": at}))
    return d


def _people(n, extra=()):
    return [(str(1000 + i), f"demo_p{i}", False) for i in range(n)] + list(extra)


def _result(root, uid, handle, current, user_key=UK, at="2026-12-04T12:00:00-08:00"):
    recs = [{"user_id": u, "username": h} for u, h, _ in current]
    summary = churn.annotate_records(recs, user_key, root, current_at=at)
    by = {r["user_id"]: r for r in recs}
    return summary, by


def test_single_cycle_records_count_and_dates(tmp_path):
    base = _people(10)
    gone = [a for a in base if a[1] != "demo_p3"]
    _write_snap(tmp_path, UK, "snap_a", "2026-11-01T10:00:00-07:00", base)
    _write_snap(tmp_path, UK, "snap_b", "2026-11-10T10:00:00-08:00", gone)
    summary, by = _result(tmp_path, "1003", "demo_p3", base)
    assert summary["available"] is True and summary["churners"] == 1 and summary["strong_churners"] == 0
    r = by["1003"]
    assert r["churn_cycles"] == 1
    assert r["churn_events"] == [{"left": "2026-11-10", "came_back": "2026-12-04"}]
    assert by["1004"]["churn_cycles"] == 0 and by["1004"]["churn_events"] == []


def test_multi_cycle_counts_each_leave_and_return(tmp_path):
    base = _people(10)
    gone = [a for a in base if a[1] != "demo_p3"]
    seq = [("a", "2026-10-01", base), ("b", "2026-10-08", gone), ("c", "2026-10-15", base),
           ("d", "2026-10-22", gone), ("e", "2026-10-29", base), ("f", "2026-11-05", gone)]
    for sid, day, accts in seq:
        _write_snap(tmp_path, UK, f"snap_{sid}", f"{day}T09:00:00-07:00", accts)
    summary, by = _result(tmp_path, "1003", "demo_p3", base)
    assert by["1003"]["churn_cycles"] == 3
    assert [e["left"] for e in by["1003"]["churn_events"]] == ["2026-10-08", "2026-10-22", "2026-11-05"]
    assert summary["strong_churners"] == 1
    assert churn.strength(3) == "strong" and churn.strength(1) == "moderate" and churn.strength(0) is None
    assert churn.strength("Not available") is None
    assert churn.churn_signal(1) == "Follow/unfollow churn: left and refollowed 1 time"
    assert churn.churn_signal(3) == "Follow/unfollow churn: left and refollowed 3 times"


def test_account_first_seen_late_is_not_a_leave(tmp_path):
    base = _people(10)
    newcomer = base + [("5000", "demo_new", False)]
    _write_snap(tmp_path, UK, "snap_a", "2026-11-01T10:00:00-07:00", base)
    _write_snap(tmp_path, UK, "snap_b", "2026-11-10T10:00:00-08:00", base)
    _, by = _result(tmp_path, "5000", "demo_new", newcomer)
    assert by["5000"]["churn_cycles"] == 0


def test_missing_history_is_not_available_never_invented(tmp_path):
    base = _people(10)
    summary, by = _result(tmp_path, "1003", "demo_p3", base)  # no saved scans at all
    assert summary["available"] is False and summary["reason"]
    assert by["1003"]["churn_cycles"] == "Not available" and by["1003"]["churn_events"] == []
    _write_snap(tmp_path, UK, "snap_a", "2026-11-01T10:00:00-07:00", base)  # one earlier scan: still not enough
    summary, by = _result(tmp_path, "1003", "demo_p3", base)
    assert summary["available"] is False and by["1003"]["churn_cycles"] == "Not available"
    # the classifier adds no count and no score for it, and the card text shows no churn line
    c = cl.Candidate(user_id="1", username="demo_x", name="Demo", churn_cycles="Not available", **HEALTHY)
    res = cl.classify(c)
    assert "Follow/unfollow churn: Not available" in res["signals"]
    assert not any("left and refollowed" in s for s in res["signals"])
    assert ct.round_reason(res) == ct.round_reason(cl.classify(cl.Candidate(user_id="1", username="demo_x",
                                                                           name="Demo", **HEALTHY)))
    snap_row = bs._ui_candidate(c, res)
    assert snap_row["churn_cycles"] == "Not available"
    assert ct.churn_text(snap_row) == ""


def test_incomplete_scan_cannot_invent_a_leave(tmp_path):
    base = _people(10)
    _write_snap(tmp_path, UK, "snap_a", "2026-11-01T10:00:00-07:00", base)
    _write_snap(tmp_path, UK, "snap_b", "2026-11-10T10:00:00-08:00", base[:3])   # broken scan: 3 of 10 listed
    _write_snap(tmp_path, UK, "snap_c", "2026-11-20T10:00:00-08:00", base)
    summary, by = _result(tmp_path, "1005", "demo_p5", base)
    assert "snap_b" in summary["scans_skipped"]
    assert by["1005"]["churn_cycles"] == 0


def test_churn_adds_evidence_to_classification_but_is_never_proof_alone():
    review = {}
    for cycles in (None, 0, 1, 2):
        review[cycles] = cl.classify(cl.Candidate(user_id="1", username="demo_x", name="Demo", churn_cycles=cycles,
                                                  **HEALTHY))
    assert review[0]["label"] == review[None]["label"] == "REVIEW"
    assert review[0]["signals"] == review[None]["signals"]
    assert review[1]["label"] == "REVIEW"
    assert "Follow/unfollow churn: left and refollowed 1 time" in review[1]["signals"]
    assert "Follow/unfollow churn: left and refollowed 2 times" in review[2]["signals"]
    assert review[2]["bot_score"] > review[1]["bot_score"] > review[0]["bot_score"]
    # a person-looking account with churn alone stays out: churn on its own is not a candidate
    healthy = dict(HEALTHY, followers_count=400, following_count=380, days_inactive_cheap=2)
    alone = cl.classify(cl.Candidate(user_id="2", username="demo_y", name="Demo", churn_cycles=5, **healthy))
    assert alone["label"] == "KEEP" and alone["removal_card_eligible"] is False
    # churn is never independent evidence for auto-removal
    assert independent_bot_signals([churn.churn_signal(4)]) == []


@pytest.mark.parametrize("extra", [{"followed_by_me": True}, {"verified": True}, {"always_keep": True}])
def test_followed_verified_always_keep_are_never_flagged(extra):
    res = cl.classify(cl.Candidate(user_id="1", username="demo_x", name="Demo", churn_cycles=4, **HEALTHY, **extra))
    assert res["label"].startswith(("PROTECTED", "ALWAYS KEEP", "KEEP"))
    assert not any("churn" in s.lower() for s in res.get("signals") or [])
    acct = {"label": "REVIEW", "churn_cycles": 4, "i_follow": bool(extra.get("followed_by_me")),
            "verified": bool(extra.get("verified")), "always_keep": bool(extra.get("always_keep"))}
    assert prefs.in_removal_scope(acct, prefs.WORST) is False
    assert prefs.in_removal_scope(acct, prefs.EVERYTHING) is True  # broad scope never drops; protections drop earlier


def test_scope_everything_counts_churn_worst_needs_two_cycles():
    base = {"label": "REVIEW", "signals": [], "i_follow": False, "verified": False, "verified_type": "none"}
    assert prefs.in_removal_scope(dict(base, churn_cycles=1), prefs.EVERYTHING) is True
    assert prefs.in_removal_scope(dict(base, churn_cycles=1), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base, churn_cycles=2), prefs.WORST) is True
    assert prefs.in_removal_scope(dict(base, churn_cycles=5), prefs.WORST) is True
    assert prefs.in_removal_scope(dict(base, churn_cycles="Not available"), prefs.WORST) is False
    assert prefs.in_removal_scope(dict(base), prefs.WORST) is False
    assert "repeat follow/unfollow churners" in prefs.SCOPE_DETAILS[prefs.WORST]


def test_card_text_shows_signal_and_dates_only_when_known():
    acct = {"handle": "demo_p3", "label": "REVIEW", "followers": 10, "following": 20,
            "signals": [churn.churn_signal(2), "High following vs followers"],
            "churn_cycles": 2, "churn_events": [{"left": "2026-11-10", "came_back": "2026-11-20"},
                                                {"left": "2026-11-25", "came_back": "2026-12-01"}]}
    line = ct.round_line(1, acct)
    assert "Follow/unfollow churn: left and refollowed 2 times" in line
    assert "left 2026-11-25, came back 2026-12-01 (latest of 2)" in line
    assert ct.churn_text({"churn_cycles": "Not available", "churn_events": []}) == ""
    assert ct.churn_text({"churn_cycles": 0, "churn_events": []}) == ""


def test_followed_unfollowers_info_only_list(tmp_path):
    mutual = ("7001", "demo_mutual", True)
    plain = ("7002", "demo_plain", False)
    prev = _people(10, [mutual, plain])
    _write_snap(tmp_path, UK, "snap_a", "2026-11-01T10:00:00-07:00", prev)
    before = {p: p.read_bytes() for p in (tmp_path / "data").rglob("*") if p.is_file()}
    cur = [{"user_id": u, "username": h} for u, h, _ in _people(10)]  # both left; only the mutual was followed
    out = churn.followed_unfollowers(UK, tmp_path, current_records=cur, current_at="2026-12-04T10:00:00-08:00")
    assert out["available"] is True and out["info_only"] is True and out["action"] == "none"
    assert out["count"] == 1 and out["accounts"][0]["handle"] == "demo_mutual"
    assert out["since_date"] == "2026-11-01"
    assert all(p.read_bytes() == before[p] for p in before)  # reading changed nothing
    lines = churn.report_lines({"available": False, "reason": "x"}, out)
    assert any("@demo_mutual" in l and "info only" in l for l in lines)
    # nothing to compare with, or an incomplete scan, is "Not available" and lists nobody
    none = churn.followed_unfollowers("demo_other", tmp_path, current_records=cur)
    assert none["available"] is False and none["accounts"] == []
    broken = churn.followed_unfollowers(UK, tmp_path, current_records=cur[:2])
    assert broken["available"] is False and broken["accounts"] == []
    assert not hasattr(churn, "unfollow") and not hasattr(churn, "remove")


def test_history_is_per_user(tmp_path):
    other = "demo_other"
    base = _people(10)
    gone = [a for a in base if a[1] != "demo_p3"]
    _write_snap(tmp_path, other, "snap_a", "2026-11-01T10:00:00-07:00", base)
    _write_snap(tmp_path, other, "snap_b", "2026-11-10T10:00:00-08:00", gone)
    summary, by = _result(tmp_path, "1003", "demo_p3", base)          # UK has no scans of its own
    assert summary["available"] is False and by["1003"]["churn_cycles"] == "Not available"
    summary, by = _result(tmp_path, "1003", "demo_p3", base, user_key=other)
    assert by["1003"]["churn_cycles"] == 1
    with pytest.raises(ValueError):
        churn.load_history("../escape", tmp_path)


def test_pipeline_end_to_end_writes_signal_report_and_info_list(tmp_path, monkeypatch):
    demo = json.loads((ROOT / "tests/fixtures/demo_followers.json").read_text())["records"]
    mutual = dict(demo[4], username="demo_mutual", user_id="2000000099", you_follow_them=True, verified=False)
    d = st.user_data_root(UK, tmp_path)
    (d / "scan_raw").mkdir(parents=True)
    cfg = {"user_key": UK, "runtime": "grokbot", "connections": confirmed(), "owner_x_handle": "@demo_owner",
           "data_root_relative": f"data/users/{UK}", "time_zone": "America/Los_Angeles", "protected_handles": [],
           "inactivity": {"use_profile_fields_without_sample": False}}
    (d / "config.json").write_text(json.dumps(cfg))

    def scan(records, sid):
        (d / "scan_raw/batch_000.json").write_text(json.dumps(records))
        monkeypatch.setattr(bs, "_snapshot_id", lambda: sid)
        out = rp.run_pipeline(tmp_path, user_key=UK, write_checkpoint=False)
        return Path(out["snapshot_dir"]), json.loads((d / "last_scan_report.json").read_text())

    everyone = demo + [mutual]
    s1, r1 = scan(everyone, "snap_readonly_20261201_100000")
    assert r1["churn"]["available"] is False
    assert r1["followed_unfollowers"]["available"] is False
    s2, r2 = scan([x for x in everyone if x["username"] not in ("demo_01", "demo_mutual")],
                  "snap_readonly_20261202_100000")
    assert r2["churn"]["available"] is False                                      # only 2 scans so far
    assert [a["handle"] for a in r2["followed_unfollowers"]["accounts"]] == ["demo_mutual"]
    s3, r3 = scan(demo, "snap_readonly_20261203_100000")
    assert r3["churn"]["available"] is True and r3["churn"]["churners"] == 1
    rows = {r["username"]: r for r in json.loads((s3 / "candidates.json").read_text())}
    assert rows["demo_01"]["churn_cycles"] == 1 and rows["demo_01"]["churn_events"][0]["left"]
    assert rows["demo_02"]["churn_cycles"] == 0
    assert any("Follow/unfollow churn: left and refollowed 1 time" in s for s in rows["demo_01"]["signals"])
    assert (s2 / churn.UNFOLLOWERS_FILE).is_file() and (s3 / churn.UNFOLLOWERS_FILE).is_file()
    assert any("Follow/unfollow churn" in l for l in r3["churn_report_lines"])
    # earlier snapshots were not rewritten by later scans
    assert "churn_cycles" in json.loads((s1 / "candidates.json").read_text())[0]
    assert json.loads((s1 / "candidates.json").read_text())[0]["churn_cycles"] == "Not available"
