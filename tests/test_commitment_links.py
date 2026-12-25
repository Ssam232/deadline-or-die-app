"""🔗 Commitments in the admin queue, a quota linked to a goal + a to-do on session days, and the Pit Wall pace."""
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import admin as A  # noqa: E402
import commitments as CM  # noqa: E402
from notion_store import dashboard_content  # noqa: E402

TZ = ZoneInfo("America/Edmonton")
SAT = datetime(2026, 12, 19, 12, 0, tzinfo=TZ)   # a Saturday
TUE = datetime(2026, 12, 22, 10, 0, tzinfo=TZ)   # the Tuesday after


def bank(save, delta, reason):
    save["coins"] = save.get("coins", 0) + delta
    save.setdefault("ledger", []).insert(0, {"delta": delta, "reason": reason})


def fresh():
    return {"coins": 100, "xp": 0, "streak": 0, "tasks": [], "todos": [], "settings": {},
            "goals": [{"id": "g1", "title": "Learn Python (Spellbook)", "target": "2027-03-01"},
                      {"id": "g2", "title": "Graduate Award Competitions", "target": "2027-01-11"}]}


SPELL = {"op": "commit_add", "name": "Spellbook session", "kind": "quota", "per_week": 3, "days": ["Tue", "Wed", "Sat"],
         "stay": 45, "stakes": "yellow", "proof": "tick", "goal": "Spellbook", "todo": True}


def add_spell(save, now=SAT):
    res = A.apply_batch(save, [dict(SPELL)], now, TZ, "test")
    assert res[0]["state"] == "applied", res
    return CM.items(save)[0]


# ── admin ──
def test_commit_add_quota_with_links():
    s = fresh()
    c = add_spell(s)
    assert (c["kind"], c["per_week"], c["days"], c["stay"], c["stakes"], CM.proof(c)) == ("quota", 3, [1, 2, 5], 45, "yellow", "tick")
    assert c["goal_id"] == "g1" and c["todo"] is True
    assert CM.counts_from(c).isoformat() == "2026-12-21"  # stakes from the Monday after
    again = A.apply_batch(s, [dict(SPELL)], SAT, TZ, "test")[0]
    assert again["state"] == "rejected" and "already" in again["summary"]


@pytest.mark.parametrize("bad,why", [
    ({"kind": "daily"}, "kind"), ({"stakes": "purple"}, "stakes"), ({"days": ["Funday"]}, "day"),
    ({"per_week": 4}, "can't fit"), ({"goal": "nope"}, "no goal"), ({"todo": "yes"}, "true or false"),
    ({"stay": -5}, "stay"),
])
def test_commit_add_rejects(bad, why):
    s = fresh()
    r = A.apply_batch(s, [dict(SPELL, **bad)], SAT, TZ, "test")[0]
    assert r["state"] == "rejected" and why in r["summary"], r
    assert not s.get("commitments")  # all or nothing


def test_weekly_and_oneoff_need_their_fields():
    s = fresh()
    r = A.apply_batch(s, [{"op": "commit_add", "name": "TKD", "kind": "weekly", "stakes": "red"}], SAT, TZ, "t")[0]
    assert r["state"] == "rejected" and "needs days" in r["summary"]
    r = A.apply_batch(s, [{"op": "commit_add", "name": "TKD", "kind": "weekly", "stakes": "red", "days": "Thu",
                           "time": "19:00", "minutes": 60, "todo": True}], SAT, TZ, "t")[0]
    assert r["state"] == "rejected" and "quotas only" in r["summary"]
    r = A.apply_batch(s, [{"op": "commit_add", "name": "Club night", "kind": "oneoff", "stakes": "green",
                           "date": "2027-01-08", "time": "18:30"}], SAT, TZ, "t")[0]
    assert r["state"] == "applied" and CM.items(s)[0]["date"] == "2027-01-08"


def test_edit_pause_resume_remove_restore_list():
    s = fresh()
    c = add_spell(s)
    r = A.apply_batch(s, [{"op": "commit_edit", "commitment": "spellbook", "days": "Mon/Tue/Wed/Sat",
                           "goal": None}], SAT, TZ, "t")[0]
    assert r["state"] == "applied" and c["days"] == [0, 1, 2, 5] and "goal_id" not in c
    assert r["old"]["days"] == [1, 2, 5]
    assert A.apply_batch(s, [{"op": "commit_edit", "commitment": c["id"], "kind": "weekly"}], SAT, TZ, "t")[0]["state"] == "rejected"
    c = CM.get(s, c["id"])  # a rejected command restores the save from a snapshot: fresh objects
    assert A.apply_batch(s, [{"op": "commit_pause", "commitment": c["id"], "until": "2026-12-27"}], SAT, TZ, "t")[0]["state"] == "applied"
    assert CM.paused(c, TUE.date())
    assert A.apply_batch(s, [{"op": "commit_resume", "commitment": c["id"]}], SAT, TZ, "t")[0]["state"] == "applied"
    assert not c.get("paused_until")
    assert A.apply_batch(s, [{"op": "commit_remove", "commitment": c["id"]}], SAT, TZ, "t")[0]["state"] == "applied"
    assert not CM.items(s)
    assert A.apply_batch(s, [{"op": "commit_edit", "commitment": c["id"], "active": True}], SAT, TZ, "t")[0]["state"] == "applied"
    r = A.apply_batch(s, [{"op": "commit_list"}], SAT, TZ, "t")[0]
    assert r["state"] == "read" and "Spellbook session" in r["summary"] and "this week" in r["summary"]


def test_status_lists_commitments_with_pace():
    s = fresh()
    add_spell(s)
    out = A.status(s, SAT, TZ)
    assert out["commitments"][0]["pace"].startswith("🎯 Spellbook session 0/3 this week")


# ── the to-do link ──
def test_todo_appears_on_session_days_only_and_leaves():
    s = fresh()
    c = add_spell(s, SAT - timedelta(days=7))  # added last week: stakes are live
    mon = TUE - timedelta(days=1)
    CM.sync_links(s, mon, bank, 1.0)
    assert not s["todos"]  # Monday isn't a session day
    CM.sync_links(s, TUE, bank, 1.0)
    assert [x["title"] for x in s["todos"]] == ["🎯 Spellbook session"] and s["todos"][0]["minutes"] == 45
    CM.sync_links(s, TUE, bank, 1.0)
    assert len(s["todos"]) == 1  # not twice
    CM.sync_links(s, TUE + timedelta(days=1), bank, 1.0)  # Wednesday: yesterday's leaves, today's comes
    assert [x["commit_day"] for x in s["todos"]] == ["2026-12-23"]
    CM.sync_links(s, TUE + timedelta(days=2), bank, 1.0)  # Thursday: not a session day, nothing open
    assert not s["todos"]
    assert s["coins"] == 100  # an undone to-do costs nothing by itself (the quota settles the week)


def test_ticking_the_todo_counts_the_visit():
    s = fresh()
    c = add_spell(s)
    CM.sync_links(s, TUE, bank, 1.0)
    s["todos"][0].update(done=True, done_at=(TUE + timedelta(hours=2)).isoformat())
    msgs = CM.sync_links(s, TUE + timedelta(hours=2), bank, 1.0)
    assert CM.rec(s, c["id"], TUE.date())["status"] == "visit" and s["coins"] == 130 and msgs
    CM.sync_links(s, TUE + timedelta(hours=3), bank, 1.0)
    assert s["coins"] == 130  # counted once
    assert CM.quota_week(s, c, TUE.date())[0] == 1


def test_task_or_focus_block_from_the_todo_counts_and_gets_the_goal():
    s = fresh()
    c = add_spell(s)
    CM.sync_links(s, TUE, bank, 1.0)
    d_ = s["todos"].pop(0)
    t = {"id": "t1", "title": d_["title"], "deadline": (TUE + timedelta(hours=13)).isoformat(), "status": "open",
         "from_todo": dict(d_, pos=0), "todo_block": True, "goal_id": None}
    s["tasks"].append(t)
    CM.sync_links(s, TUE + timedelta(minutes=5), bank, 1.0)
    assert t["goal_id"] == "g1" and not s["todos"]  # no second to-do while the block is open
    t.update(status="done", completed_at=(TUE + timedelta(hours=1)).isoformat())
    msgs = CM.sync_links(s, TUE + timedelta(hours=1), bank, 1.0)
    assert CM.rec(s, c["id"], TUE.date())["how"] == "focus block" and "focus block" in msgs[0]


def test_direct_check_in_removes_the_todo():
    s = fresh()
    c = add_spell(s)
    CM.sync_links(s, TUE, bank, 1.0)
    CM.check_in(s, c, TUE, "tick", None, bank, 1.0)
    CM.sync_links(s, TUE, bank, 1.0)
    assert not s["todos"]


def test_no_todo_when_week_is_met_paused_or_link_off():
    s = fresh()
    c = add_spell(s)
    c["todo"] = False
    CM.sync_links(s, TUE, bank, 1.0)
    assert not s["todos"]
    c["todo"], c["paused_until"] = True, "2026-12-31"
    CM.sync_links(s, TUE, bank, 1.0)
    assert not s["todos"]
    c.pop("paused_until")
    c["per_week"] = 1
    CM._set(s, c["id"], TUE.date() - timedelta(days=1), status="visit")  # met on Monday
    CM.sync_links(s, TUE, bank, 1.0)
    assert not s["todos"]


# ── the Pit Wall line the morning brief reads ──
def test_pace_on_the_pit_wall():
    s = fresh()
    c = add_spell(s, SAT - timedelta(days=7))
    CM._set(s, c["id"], TUE.date(), status="visit")
    assert CM.pace_line(s, c, TUE.date()) == "🎯 Spellbook session 1/3 this week · ⚠️ 2 left, 2 days to go: every one counts · ✅ today counted"
    body = dashboard_content(s, TZ, now=TUE)
    assert any("Spellbook session 1/3" in x["text"]["content"] for x in body["rich_text"])


def test_links_shown_on_goal():
    s = fresh()
    c = add_spell(s)
    assert CM.for_goal(s, "g1") == [c] and CM.link_label(s, c) == "🗺️ Learn Python (Spellbook) · 📝 to-do on session days"


def test_commit_checkin_backdates_a_quota_visit_and_a_weekly_session():
    s = fresh()
    A.apply_batch(s, [{"op": "commit_add", "name": "Gym /physical activity", "kind": "quota", "per_week": 4,
                       "days": [0, 1, 2, 3, 4, 5, 6], "stay": 30, "stakes": "yellow"},
                      {"op": "commit_add", "name": "Taekwondo", "kind": "weekly", "days": "Thu", "time": "19:00",
                       "minutes": 60, "stakes": "red"}], SAT - timedelta(days=14), TZ, "t")
    fri = SAT - timedelta(days=1)
    r = A.apply_batch(s, [{"op": "commit_checkin", "commitment": "gym", "date": fri.date().isoformat(),
                           "note": "forgot to tick it"}], SAT, TZ, "t")[0]
    gym = CM.items(s)[0]
    assert r["state"] == "applied" and CM.rec(s, gym["id"], fri.date())["status"] == "visit", r
    assert s["coins"] == 130 and "forgot to tick it" in s["ledger"][0]["reason"]
    again = A.apply_batch(s, [{"op": "commit_checkin", "commitment": "gym", "date": fri.date().isoformat(),
                               "note": "x"}], SAT, TZ, "t")[0]
    assert again["state"] == "rejected" and "already" in again["summary"]
    assert A.apply_batch(s, [{"op": "commit_checkin", "commitment": "gym", "date": "2026-12-01", "note": "x"}],
                         SAT, TZ, "t")[0]["state"] == "rejected"  # more than 7 days back
    assert A.apply_batch(s, [{"op": "commit_checkin", "commitment": "gym", "note": ""}], SAT, TZ, "t")[0]["state"] == "rejected"
    thu = (SAT - timedelta(days=2)).date().isoformat()
    r = A.apply_batch(s, [{"op": "commit_checkin", "commitment": "Taekwondo", "date": thu, "note": "went"}], SAT, TZ, "t")[0]
    assert r["state"] == "applied" and "attended" in r["summary"]
    r = A.apply_batch(s, [{"op": "commit_checkin", "commitment": "Taekwondo", "date": fri.date().isoformat(),
                           "note": "x"}], SAT, TZ, "t")[0]
    assert r["state"] == "rejected" and "wasn't on" in r["summary"]


def test_pace_credits_days_off_like_settle():
    s = fresh()
    c = add_spell(s, SAT - timedelta(days=14))
    s["vacations"] = [{"start": "2026-12-21", "end": "2026-12-23", "kind": "holiday"}]  # Mon-Wed off
    assert CM.week_need(s, c, TUE.date()) == (0, 1, 1, 1)  # 3 - round(3*3/7) = 2, but Sat is the only day it can happen
    assert "today counts" not in CM.pace_line(s, c, TUE.date())
    CM.sync_links(s, TUE, bank, 1.0)
    assert not s["todos"]  # no session to-do on a day off


def test_removed_commitments_are_not_settled():
    s = fresh()
    A.apply_batch(s, [{"op": "commit_add", "name": "Office old", "kind": "quota", "per_week": 3, "days": "Mon/Tue/Wed/Thu/Fri",
                       "stakes": "red"},
                      {"op": "commit_add", "name": "Shift", "kind": "weekly", "days": "Sat", "time": "18:00", "stakes": "red"}],
                  SAT - timedelta(days=21), TZ, "t")
    for c in CM.items(s):
        c["active"] = False
    s["commit_settled"] = (SAT - timedelta(days=6)).isoformat()
    before = s["coins"]
    assert CM.settle(s, SAT + timedelta(days=2), bank, 1.0) == [] and s["coins"] == before
