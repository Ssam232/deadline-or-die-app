"""Rules that used to take coins they shouldn't, replayed on made-up saves (no Notion, no Streamlit)."""
import copy
import os
import sys
from datetime import date, datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import admin as A  # noqa: E402
import commitments as C  # noqa: E402
import daily  # noqa: E402
import shield as SH  # noqa: E402
from tzfix import TZ  # noqa: E402

VAC = {"start": "2026-12-25", "end": "2027-01-03", "booked": "2026-12-24", "kind": "vacation"}


def dt(s):
    return datetime.fromisoformat(s).replace(tzinfo=TZ)


def save(**kw):
    s = {"coins": 1000, "xp": 0, "streak": 5, "day_streak": 5, "shields": 0, "rival_heat": 0, "tasks": [], "ledger": [],
         "days": {}, "settings": {}, "daily_since": "2026-12-21", "car": {"condition": 90}, "vacations": [],
         "commitments": [], "attendance": {}, "focus_log": [], "todos": [], "held": [], "habits": []}
    s.update(kw)
    return s


def task(tid="t1", due="2026-12-21T23:59", **kw):
    return {"id": tid, "title": "Write statement", "status": "open", "deadline": dt(due).isoformat(), "minutes": 60,
            "created": dt("2026-12-20T09:00").isoformat(), "reward": 60, "penalty": 40, "xp": 10, "difficulty": "Medium",
            **kw}


def settle_day(s, at):
    """daily.settle with a plain bank; returns the reasons that cost something."""
    out = []

    def bank(sv, d, r):
        sv["coins"] += d
        out.append((d, r))
    daily.settle(s, at, bank, lambda due: task("sc", title="sc"))
    return [r for d, r in out if d < 0]


def settle_commits(s, at):
    out = []
    C.settle(s, at, lambda sv, d, r: out.append((d, r)), 1.0)
    return [x for x in out if x[0] < 0]


def quota(per_week, days, **kw):
    return {"id": "q1", "name": "Spellbook session", "kind": "quota", "stakes": "yellow", "days": days, "per_week": per_week,
            "stay": 45, "active": True, "streak": 2, "best": 2, "created": dt("2026-11-02T09:00").isoformat(), **kw}


def visits(*days):
    return {f"q1|{d}": {"status": "visit"} for d in days}


# ── the 30 minutes after a deadline ──
def test_no_zero_day_while_the_grace_is_still_running():
    """Due 11:59 PM, handed in at 12:10 AM: the app credits it to its own day, so that day can't be judged at 12:05."""
    s = save(tasks=[task()], days={"2026-12-22": {"qualified": True}})
    assert not settle_day(s, dt("2026-12-22T00:05"))
    s["tasks"][0].update(status="done", completed_at=dt("2026-12-22T00:10").isoformat(), credit_day="2026-12-21")
    assert not settle_day(s, dt("2026-12-22T00:11"))
    assert s["days"]["2026-12-21"]["settled"] == "ok" and s["day_streak"] == 6


def test_no_zero_day_while_under_the_flag_proof_is_still_open():
    s = save(tasks=[task(clutch_until=dt("2026-12-22T01:10").isoformat())], days={"2026-12-22": {"qualified": True}})
    assert not settle_day(s, dt("2026-12-22T00:45"))
    assert not s["days"].get("2026-12-21", {}).get("settled")


def test_zero_day_still_lands_once_the_grace_is_over():
    s = save(tasks=[task()], days={"2026-12-22": {"qualified": True}})
    assert settle_day(s, dt("2026-12-22T00:31")) == ["💀 Zero day: Mon Dec 21"]


# ── held penalties and days off ──
def held(at, h=36):
    a = dt(at)
    return [{"amount": 19, "reason": "🔁 Missed daily: Prayers", "at": a.isoformat(), "until": (a + timedelta(hours=h)).isoformat()}]


@pytest.mark.parametrize("opened", ["2026-12-27T10:00", "2027-01-04T08:00"])
def test_a_held_penalty_does_not_land_on_or_right_after_a_vacation(opened):
    s = save(held=held("2026-12-24T22:00"), vacations=[VAC])
    SH.settle(s, dt(opened), None)
    assert s["coins"] == 1000 and s["held"], "36 h to win it back, and all of them were days off"


def test_it_lands_when_the_working_hours_really_are_up():
    s = save(held=held("2026-12-24T22:00"), vacations=[VAC])
    SH.settle(s, dt("2027-01-05T09:59"), None)
    assert s["coins"] == 1000
    SH.settle(s, dt("2027-01-05T10:01"), None)
    assert s["coins"] == 981 and not s["held"]


@pytest.mark.parametrize("cmd", [
    {"op": "complete", "task": "t1", "note": "sent it off"},
    {"op": "redeem", "task": "f1", "note": "sent it off late"},
    {"op": "task_add", "title": "Calligraphy", "done": True, "minutes": 30, "note": "lettered three jar ribbons"}])
def test_a_finish_logged_from_chat_cancels_held_penalties(cmd):
    now = dt("2026-12-21T21:00")
    s = save(tasks=[task(), task("f1", status="failed", title="Old", failed_at=dt("2026-12-21T01:00").isoformat())],
             held=held("2026-12-20T12:00"), proof_hashes=[])
    r = A.apply_batch(s, [dict(cmd, id="k")], now, TZ, "test")
    assert r[0]["state"] == "applied", r
    assert not s["held"] and "held" in r[0]["summary"]


def test_a_finish_from_chat_after_the_hold_ran_out_does_not_cancel_it():
    s = save(tasks=[task()], held=held("2026-12-20T06:00"))  # ran out 6 PM on the 21st
    A.apply_batch(s, [{"op": "complete", "task": "t1", "note": "sent it off", "id": "k"}], dt("2026-12-21T21:00"), TZ, "t")
    assert s["held"]


# ── weekly quotas ──
def test_a_quota_never_asks_for_more_visits_than_the_days_it_had():
    """3 a week on Mon/Tue/Wed/Sat, away Mon to Wed: only Saturday was left, so one visit is a full week."""
    v = dict(VAC, start="2026-12-14", end="2026-12-16")
    s = save(commitments=[quota(3, [0, 1, 2, 5])], attendance=visits("2026-12-19"), vacations=[v],
             commit_settled=dt("2026-12-20T12:00").isoformat())
    assert C.week_need(s, s["commitments"][0], date(2026, 12, 19))[2] == 0
    assert not settle_commits(s, dt("2026-12-21T09:00"))
    assert s["commitments"][0]["streak"] == 3


def test_a_once_a_week_quota_whose_only_day_was_paused_costs_nothing():
    c = quota(1, [0], paused_until="2026-12-14")
    s = save(commitments=[c], commit_settled=dt("2026-12-20T12:00").isoformat())
    assert not settle_commits(s, dt("2026-12-21T09:00"))


def test_a_normal_short_week_still_costs():
    s = save(commitments=[quota(3, [0, 1, 2, 5])], attendance=visits("2026-12-19"),
             commit_settled=dt("2026-12-20T12:00").isoformat())
    assert settle_commits(s, dt("2026-12-21T09:00")) == [(-40, "📍 Spellbook session: 1/3 for the week of Dec 14")]


def test_pace_nag_counts_days_off():
    """Settled week: 1 a week, away from Thursday. The pace the phone nags about has to match what's charged."""
    s = save(commitments=[quota(4, list(range(7)))], attendance=visits("2026-12-21", "2026-12-22"), vacations=[VAC])
    assert C.quota_pace(s, s["commitments"][0], date(2026, 12, 24)) == (0, 1)


# ── the break itself ──
def test_a_vacation_asked_for_in_time_but_applied_after_midnight_is_booked():
    c = {"op": "holiday", "kind": "vacation", "start": "2026-12-25", "end": "2027-01-03", "id": "ice"}
    late = dt("2026-12-25T00:20")
    s = save()
    assert A.apply_batch(s, [dict(c, _created=dt("2026-12-24T22:07").isoformat())], late, TZ, "t")[0]["state"] == "applied"
    assert daily.on_vacation(s, date(2026, 12, 25))
    s = save()  # asked after midnight: today still counts, as in the app
    assert A.apply_batch(s, [dict(c, _created=late.isoformat())], late, TZ, "t")[0]["state"] == "rejected"


def test_a_good_day_before_a_long_break_still_counts():
    """Worked on Thu Dec 24, app next opened on Mon Jan 4: that day is past the 7-day look-back."""
    s = save(daily_since="2026-12-01", vacations=[VAC], tasks=[task(status="done", completed_at=dt("2026-12-24T20:00").isoformat())],
             days={**{f"2026-12-{d}": {"settled": "ok"} for d in range(1, 24)}, "2027-01-04": {"qualified": True}})
    assert not settle_day(s, dt("2027-01-04T09:00"))
    assert s["day_streak"] == 6 and s["days"]["2026-12-24"]["settled"] == "ok"
