"""Ending days off mid-day never fines that day; tasks due today can be a focus block; admin results with emoji fit
Notion's limit."""
import json
import os
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import admin as A  # noqa: E402
import daily  # noqa: E402
from tzfix import TZ  # noqa: E402

FRI = date(2026, 12, 18)


def _save():
    return {"coins": 1000, "xp": 0, "streak": 5, "rival_heat": 0, "tasks": [], "ledger": [], "days": {},
            "settings": {"daily": {"qualify_by": 12}}, "daily_since": "2026-12-18",
            "car": {"condition": 90}, "vacations": [{"start": "2026-12-15", "end": "2027-01-04",
                                                     "booked": "2026-12-15", "kind": "holiday"}]}


def _settle(save, at):
    calls = []

    def bank(s, d, r):
        s["coins"] += d
        calls.append((d, r))
    msgs = daily.settle(save, at, bank, lambda due: {"id": "sc", "title": "🚨 Safety car", "status": "open"})
    return calls, msgs


def test_holiday_turned_off_after_cutoff_keeps_today_off():
    s = _save()
    msg = daily.end_vacation_today(s, FRI)
    assert s["vacations"][0]["end"] == "2026-12-18" and not s["vacations"][0].get("cancelled")
    assert "tomorrow" in msg
    calls, msgs = _settle(s, datetime(2026, 12, 18, 15, 0, tzinfo=TZ))
    assert not [c for c in calls if "qualifying" in c[1]] and not any("MISSED" in m for m in msgs)
    assert daily.qualify_optional(FRI, s)
    assert not daily.qualify_optional(FRI + timedelta(days=3), s)  # Mon Dec 21: qualifying is back


def test_holiday_turned_off_before_cutoff_also_waits_for_tomorrow():
    s = _save()
    daily.end_vacation_today(s, FRI)
    calls, _ = _settle(s, datetime(2026, 12, 18, 12, 30, tzinfo=TZ))
    assert not calls
    assert daily.qualify_optional(FRI, s)


def test_holiday_starting_today_ended_stays_one_day_not_cancelled():
    s = _save()
    s["vacations"] = [{"start": "2026-12-18", "end": "2026-12-20", "kind": "holiday"}]
    daily.end_vacation_today(s, FRI)
    assert s["vacations"][0] == {"start": "2026-12-18", "end": "2026-12-18", "kind": "holiday"}
    assert daily.on_holiday(s, FRI) and not daily.on_holiday(s, FRI + timedelta(days=1))


def test_vacation_ended_mid_day_keeps_today_still():
    s = _save()
    s["vacations"] = [{"start": "2026-12-16", "end": "2026-12-22", "kind": "vacation"}]
    daily.end_vacation_today(s, FRI)
    assert s["vacations"][0]["end"] == "2026-12-18"
    assert daily.is_rest(s, FRI) and not daily.is_rest(s, FRI + timedelta(days=3))


def test_future_booking_is_cancelled_and_second_tap_is_harmless():
    s = _save()
    s["vacations"] = [{"start": "2026-12-15", "end": "2026-12-18", "kind": "holiday"},
                      {"start": "2026-12-19", "end": "2026-12-21", "kind": "holiday"}]
    assert "already ends today" in daily.end_days_off(s["vacations"][0], FRI)
    assert s["vacations"][0]["end"] == "2026-12-18"
    daily.end_days_off(s["vacations"][1], FRI)
    assert s["vacations"][1]["cancelled"]


def test_admin_holiday_off_keeps_today():
    s = _save()
    res = A.apply_batch(s, [{"op": "holiday_off", "id": "x1"}], datetime(2026, 12, 18, 15, 0, tzinfo=TZ), TZ, "test")
    assert res[0]["state"] == "applied", res
    assert s["vacations"][0]["end"] == "2026-12-18"


def test_chunks_fit_notions_utf16_limit():
    txt = ("🚦 Missed qualifying " * 400)
    parts = A._chunks(txt, 190000)
    assert "".join(p["text"]["content"] for p in parts) == txt
    assert all(len(p["text"]["content"].encode("utf-16-le")) // 2 <= 2000 for p in parts)


def test_task_due_today_is_offered_as_focus_block():
    from streamlit.testing.v1 import AppTest
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp()
    try:
        seed = json.load(open(os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")))
        today = datetime.now(TZ).date()
        seed["vacations"], seed["days"], seed["draft"] = [], {}, {}
        tpl = dict(next(t for t in seed["tasks"] if t.get("status") == "done" and "extensions" in t))
        for k in [k for k in tpl if k.startswith(("completed", "proof", "earned", "mission", "block", "slice"))]:
            tpl.pop(k)
        seed["tasks"] = [t for t in seed["tasks"] if t.get("status") != "open"]
        due = datetime.combine(today, datetime.min.time(), TZ).replace(hour=23, minute=55)
        tpl.update(id="vet1", title="GAC Vetting", status="open", deadline=due.isoformat(),
                   created=datetime.now(TZ).isoformat(), minutes=60, extensions=0, goal_id=None)
        seed["tasks"].append(tpl)
        json.dump(seed, open(os.path.join(tmp, "state.json"), "w"))
        os.environ.update(DOD_DATA_DIR=tmp, DOD_TEST_CLOCK="15:00")
        for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE"):
            os.environ.pop(k, None)
        at = AppTest.from_file(os.path.join(root, "app.py"), default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        boxes = [b for b in at.selectbox if b.placeholder == "What will you work on?"]
        assert boxes, "focus block picker not drawn"
        assert "vet1" in boxes[0].options or any("GAC Vetting" in str(o) for o in boxes[0].options), boxes[0].options
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_open_focus_block_is_not_mission_complete():
    """A day whose only plan is a 🎯 block with 0 min logged must not say "Mission complete"."""
    from streamlit.testing.v1 import AppTest
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp()
    try:
        seed = json.load(open(os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")))
        now_ = datetime.now(TZ).replace(hour=15, minute=0)
        today = now_.date()
        tpl = dict(next(t for t in seed["tasks"] if t.get("status") == "done" and "extensions" in t))
        for k in [k for k in tpl if k.startswith(("completed", "proof", "earned", "mission", "block", "slice"))]:
            tpl.pop(k)
        seed["tasks"] = [t for t in seed["tasks"] if t.get("status") != "open"]
        tpl.update(id="vet1", title="GAC Vetting", status="open", minutes=60, extensions=0, goal_id=None,
                   deadline=now_.replace(hour=23, minute=55).isoformat(), created=now_.isoformat())
        seed["tasks"].append(tpl)
        seed["vacations"], seed["draft"], seed["timer"] = [], {}, None
        seed["days"] = {today.isoformat(): {"qualified": True, "set_at": now_.isoformat(), "start_at": "15:50",
                                            "slices": [{"tid": "vet1", "title": "GAC Vetting", "min": 60}]}}
        json.dump(seed, open(os.path.join(tmp, "state.json"), "w"))
        os.environ.update(DOD_DATA_DIR=tmp, DOD_TEST_CLOCK="15:00")
        for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE"):
            os.environ.pop(k, None)
        at = AppTest.from_file(os.path.join(root, "app.py"), default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        md = " ".join(m.value for m in at.markdown)
        assert "Everything you planned today is done" not in md
        assert "Up next" in md and "GAC Vetting" in md
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
