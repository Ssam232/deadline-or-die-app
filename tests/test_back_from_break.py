"""The first day back from a vacation: what the phone, the Pit Wall and the first load say, on made-up saves."""
import copy
import os
import re
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alarms as AL  # noqa: E402
import daily  # noqa: E402
import nag  # noqa: E402
import notion_store as NS  # noqa: E402
import qpick  # noqa: E402
from test_focus_day import _now, _task, app  # noqa: E402,F401
from tzfix import TZ  # noqa: E402

VAC = {"start": "2026-12-25", "end": "2027-01-03", "booked": "2026-12-24", "kind": "vacation"}


def dt(s):
    return datetime.fromisoformat(s).replace(tzinfo=TZ)


def save(**kw):
    s = {"coins": 100, "xp": 0, "streak": 5, "day_streak": 5, "tasks": [], "days": {}, "settings": {}, "car": {"condition": 90},
         "daily_since": "2026-12-01", "vacations": [VAC], "commitments": [], "focus_log": [], "habits": [], "todos": []}
    return {**s, **kw}


def test_a_deadline_inside_the_break_is_due_on_the_first_day_back():
    s, t = save(), _task("a", "Ask referees", dt("2026-12-31T20:00"))
    assert daily.real_due(s, t, dt("2027-01-01T09:00")) == dt("2027-01-04T23:59")
    assert daily.real_due(s, t, dt("2027-01-06T09:00")) == dt("2027-01-06T23:59")  # app first opened on Wednesday
    late = _task("b", "Form", dt("2027-01-05T12:00"))
    assert daily.real_due(s, late, dt("2027-01-01T09:00")) == dt("2027-01-05T12:00")
    s["vacations"][0] = dict(VAC, cancelled=True)
    assert daily.real_due(s, t, dt("2027-01-01T09:00")) == dt("2026-12-31T20:00")


def _wall(s, at):
    return "".join(x["text"]["content"] for x in NS.dashboard_content(s, TZ, now=at)["rich_text"])


def test_the_pit_wall_says_when_you_are_back_and_calls_nothing_overdue():
    gym = {"id": "g", "name": "Gym", "kind": "quota", "stakes": "yellow", "days": list(range(7)), "per_week": 4, "stay": 30,
           "active": True, "streak": 0, "best": 0, "created": dt("2026-11-02T09:00").isoformat()}
    s = save(tasks=[_task("a", "Ask referees", dt("2026-12-31T20:00"))], commitments=[gym])
    txt = _wall(s, dt("2027-01-01T09:00"))
    assert "off through Sun Jan 3, back Mon Jan 4" in txt and "overdue" not in txt and "Gym" not in txt
    assert "Pit stop day" in txt  # the Home Screen widget looks for these words
    row = next(x for x in txt.split("\n") if "Ask referees" in x)
    assert re.match(r"^\S+\s+(.+)\s+—\s+\w{3} (\w{3}) (\d+), (\d+):(\d+) ([AP]M)\s+·.*?\+(\d+) / \D*(\d+)", row)  # its parser
    assert "Mon Jan 04, 11:59 PM" in row
    assert "Gym" in _wall(s, dt("2027-01-04T09:00"))


def test_the_phone_counts_down_to_the_real_time_and_never_twice():
    s = save(tasks=[_task("a", "Ask referees", dt("2026-12-31T20:00"))])
    mine = lambda sv, at: {a["seq"]: a["at"] for a in AL.plan(sv, at) if a["k"] == "task" and a["wanted"]}  # noqa: E731
    before = mine(s, dt("2027-01-03T20:00"))
    assert dt("2027-01-04T23:29") in before.values()
    moved = copy.deepcopy(s)  # what the app writes on the first load back
    moved["tasks"][0]["deadline"] = daily.day_close(s, dt("2027-01-04T08:00").date(), TZ).isoformat()
    after = mine(moved, dt("2027-01-04T08:00"))
    assert after and after.items() <= before.items()  # same ids, same times: replaced in place, not sent again
    got = nag.collect(s, [], dt("2027-01-04T08:00"))[0]
    assert got["deadline"] == dt("2027-01-04T23:59") and not got["dnf"]


def test_a_refused_cancel_is_tried_again(monkeypatch):
    import requests

    class R:
        status_code = 429
    monkeypatch.setattr(requests, "delete", lambda *a, **k: R)
    assert AL.send("t", [], [{"seq": "dodx"}]) == ["dodx"]
    R.status_code = 404  # already gone: nothing to retry
    assert AL.send("t", [], [{"seq": "dodx"}]) == []


def test_first_load_back_is_one_calm_note_not_a_crash(app):  # noqa: F811
    today = _now().date()
    vac = {"start": (today - timedelta(days=9)).isoformat(), "end": (today - timedelta(days=1)).isoformat(),
           "booked": (today - timedelta(days=10)).isoformat(), "kind": "vacation"}
    due = _now(20) - timedelta(days=2)
    at, saved = app({"vacations": [vac], "tasks": [_task("a", "Ask referees", due), _task("b", "Read three papers", due)]}, "08:00")
    assert not [e.value for e in at.error]
    note = [i.value for i in at.info if "Welcome back" in i.value]
    assert len(note) == 1 and "Ask referees" in note[0] and "Read three papers" in note[0]
    s = saved()
    assert all(t["status"] == "open" and t["deadline"].startswith(f"{today}T23:59") for t in s["tasks"][:2])
    assert s["coins"] == 1000


def test_quick_start_offers_the_one_worth_more_when_all_are_due_tonight():
    n = dt("2027-01-04T08:00")
    s = save(tasks=[_task("e", "Errand", dt("2027-01-04T23:59"), minutes=30, reward=11, category="life", difficulty="Quick"),
                    _task("p", "Proposal", dt("2027-01-04T23:59"), minutes=90, reward=68)])
    assert qpick.pick(s, n)["item"]["id"] == "p"
    s["tasks"][0]["deadline"] = dt("2027-01-04T12:00").isoformat()  # due sooner still wins
    assert qpick.pick(s, n)["item"]["id"] == "e"


def test_up_next_starts_the_rest_of_the_block(app):  # noqa: F811
    today = _now().date()
    n = _now(10)
    s = {"tasks": [_task("a", "Email form", n + timedelta(days=2), minutes=30)],
         "days": {today.isoformat(): {"qualified": True, "set_at": n.isoformat(), "slices": [{"tid": "a", "title": "Email form", "min": 60}]}}}
    at, _ = app(s, "10:30")
    assert any(b.key == "upn_go" and "60 min" in b.label for b in at.button), [b.label for b in at.button]
