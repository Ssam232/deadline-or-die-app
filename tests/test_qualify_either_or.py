"""Qualifying is either-or: a 🎯 focus block (30+ timer min) OR real tasks worth the mission minimum. A task due on a
later day that qualifies the day is promised: finish it that day (or log its minutes) or the missing minutes cost."""
import json
import os
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily  # noqa: E402
from tzfix import TZ  # noqa: E402

TUE = date(2026, 12, 22)
SEED = os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")


def _save(status="open", **task):
    t = {"id": "vet1", "title": "GAC Vetting", "status": status, "minutes": 60, "mission_day": TUE.isoformat(),
         "deadline": datetime(2026, 12, 28, 23, 59, tzinfo=TZ).isoformat()}
    t.update(task)
    return {"coins": 1000, "xp": 0, "rival_heat": 0, "tasks": [t], "ledger": [], "focus_log": [],
            "settings": {}, "daily_since": TUE.isoformat(), "car": {"condition": 90},
            "days": {TUE.isoformat(): {"qualified": True, "promised": [{"tid": "vet1", "title": "GAC Vetting",
                                                                        "min": 60}]}}}


def _settle(s, at):
    calls = []

    def bank(s_, d, r):
        s_["coins"] += d
        calls.append((d, r))
    daily.settle(s, at, bank, lambda due: {"id": "sc", "title": "🚨 Safety car", "status": "open"})
    return calls


WED_9AM = datetime(2026, 12, 23, 9, 0, tzinfo=TZ)


def test_unfinished_promise_costs_like_a_block():
    s = _save()
    pen, lines = daily.slice_penalty(s, TUE)
    assert pen == round(daily.SLICE_PEN_PER_HOUR * daily.level_factor(s)) and "GAC Vetting" in lines[0]
    calls = _settle(s, WED_9AM)
    assert any(c[0] == -pen for c in calls), calls
    assert _settle(s, WED_9AM) == []  # settles once


def test_promise_finished_that_day_is_free():
    s = _save(status="done", completed_at=datetime(2026, 12, 22, 20, 0, tzinfo=TZ).isoformat())
    assert daily.slice_penalty(s, TUE)[0] == 0
    assert not [c for c in _settle(s, WED_9AM) if c[0] < 0]


def test_timer_minutes_pay_down_a_promise():
    s = _save()
    s["focus_log"] = [{"task": "vet1", "date": TUE.isoformat(), "min": 45}]
    full = round(daily.SLICE_PEN_PER_HOUR * daily.level_factor(s))
    assert 0 < daily.slice_penalty(s, TUE)[0] < full
    s["focus_log"][0]["min"] = 60
    assert daily.slice_penalty(s, TUE)[0] == 0


def test_sent_back_or_removed_promise_is_not_charged_twice():
    s = _save()
    s["tasks"][0].pop("mission_day")  # ↩️ sent back (that has its own price)
    assert daily.slice_penalty(s, TUE)[0] == 0
    s = _save(status="cancelled")
    assert daily.slice_penalty(s, TUE)[0] == 0


def test_promise_records_once():
    s = _save()
    s["days"] = {}
    t = s["tasks"][0]
    assert len(daily.promise(s, TUE, [t])) == 1 and daily.promise(s, TUE, [t]) == []


def _run_app(deadline_day_offset: int):
    from streamlit.testing.v1 import AppTest
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp()
    seed = json.load(open(SEED))
    now_ = datetime.now(TZ).replace(hour=15, minute=0, second=0, microsecond=0)
    today = now_.date()
    tpl = dict(next(t for t in seed["tasks"] if t.get("status") == "done" and "extensions" in t))
    for k in [k for k in tpl if k.startswith(("completed", "proof", "earned", "mission", "block", "slice"))]:
        tpl.pop(k)
    seed["tasks"] = [t for t in seed["tasks"] if t.get("status") != "open"]
    tpl.update(id="vet1", title="GAC Vetting", status="open", minutes=60, extensions=0, goal_id=None, category="deep",
               deadline=(now_.replace(hour=23, minute=55) + timedelta(days=deadline_day_offset)).isoformat(),
               created=now_.isoformat())
    seed["tasks"].append(tpl)
    seed["vacations"], seed["draft"], seed["timer"], seed["days"], seed["todos"] = [], {}, None, {}, []
    json.dump(seed, open(os.path.join(tmp, "state.json"), "w"))
    os.environ.update(DOD_DATA_DIR=tmp, DOD_TEST_CLOCK="15:00")
    for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE"):
        os.environ.pop(k, None)
    at = AppTest.from_file(os.path.join(root, "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at, tmp, today


def _lock(at):
    btn = next(b for b in at.button if b.key and b.key.startswith("q_lock"))
    btn.click().run()
    assert not at.exception, at.exception


def _state(tmp):
    return json.load(open(os.path.join(tmp, "state.json")))


def test_lock_in_on_a_task_due_today_without_a_block():
    at, tmp, today = _run_app(0)
    try:
        _lock(at)
        errs = " ".join(e.value for e in at.error)
        assert "focus block first" not in errs and "Pick a way in" not in errs, errs
        s = _state(tmp)
        assert s["days"][today.isoformat()].get("qualified")
        assert next(t for t in s["tasks"] if t["id"] == "vet1").get("mission_day") == today.isoformat()
        assert not s["days"][today.isoformat()].get("promised")  # its own deadline already holds it
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_lock_in_on_a_later_task_promises_it():
    at, tmp, today = _run_app(6)
    try:
        pills = at.get_by_key("q_pick_t0")
        pills.set_value(["t:vet1"]).run()
        assert "Riding along" in " ".join(m.value for m in at.markdown)
        _lock(at)
        errs = " ".join(e.value for e in at.error)
        assert not errs, errs
        s = _state(tmp)
        e = s["days"][today.isoformat()]
        assert e.get("qualified") and [p["tid"] for p in e.get("promised", [])] == ["vet1"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_nothing_picked_still_refuses():
    at, tmp, today = _run_app(6)
    try:
        _lock(at)
        assert "Nothing to lock in" in " ".join(e.value for e in at.error)
        assert not _state(tmp)["days"].get(today.isoformat(), {}).get("qualified")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
