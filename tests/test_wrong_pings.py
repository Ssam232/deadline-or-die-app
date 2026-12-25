"""The phone nagger, run for real against a made-up save: what it says has to match what the app would do."""
import json
import os
import sys
from datetime import date, datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import admin as A  # noqa: E402
import alarms as AL  # noqa: E402
import nag  # noqa: E402
import notion_store as NS  # noqa: E402
from test_two_writers import FakeNotion  # noqa: E402
from test_wrong_charges import VAC, dt, quota, save, task  # noqa: E402
from tzfix import TZ  # noqa: E402


@pytest.fixture
def nagger(monkeypatch):
    """nagger(save, now, rows) → the pushes it sent, as titles."""
    import requests

    class R:
        status_code, text = 200, ""
    for k in ("post", "get", "delete"):
        monkeypatch.setattr(requests, k, lambda *a, **kw: R())
    monkeypatch.setattr(nag, "suggestion_candidates", lambda *a: [])

    def go(s, now, rows=(), hook=None):
        fake = FakeNotion(dict(s, rev=s.get("rev", 1)))
        for i, r in enumerate(rows):
            fake.rows[f"r{i}"] = {"id": f"r{i}", "properties": r}
        monkeypatch.setattr(NS.Notion, "req", lambda self, m, p, **kw: fake.req(m, p, **kw))
        if hook:
            hook(fake)
        sent = []
        monkeypatch.setattr(nag, "push", lambda topic, title, *a, **kw: sent.append(title) or True)
        nag.run(NS.Notion("t"), "0" * 32, "topic", "https://x/", now)
        return sent
    return go


def lost(titles):
    return [t for t in titles if "DNF" in t]


MORNING = dt("2027-01-04T08:05")


def test_first_morning_back_nothing_is_called_lost(nagger):
    s = save(vacations=[VAC], tasks=[task(due="2027-01-03T23:59")], last_done_date="2026-12-24")
    assert not lost(nagger(s, MORNING))


def test_no_dnf_push_while_it_can_still_be_handed_in(nagger):
    s = save(tasks=[task(due="2026-12-21T20:00")], last_done_date="2026-12-21")
    assert not lost(nagger(s, dt("2026-12-21T20:10")))  # the 30-minute grace
    assert lost(nagger(s, dt("2026-12-21T20:31"))) == ["💀 DNF: Write statement"]
    s["timer"] = {"task_id": "t1", "start": dt("2026-12-21T19:30").isoformat(), "planned": 90}
    assert not lost(nagger(s, dt("2026-12-21T20:45")))  # still running on it: the deadline waits


def test_a_notion_row_the_app_never_brought_in_is_not_a_dnf(nagger):
    row = {"Name": {"title": [{"plain_text": "Old idea"}]}, "Due": {"date": {"start": dt("2026-12-21T17:00").isoformat()}},
           "Status": {"select": {"name": "Open"}}}
    assert not lost(nagger(save(last_done_date="2026-12-21"), dt("2026-12-21T19:00"), [row]))


def test_the_car_does_not_rust_over_a_break(nagger):
    s = save(vacations=[VAC], last_done_date="2026-12-24")
    assert not [t for t in nagger(s, MORNING) if "rusting" in t]


def test_dailies_keep_the_car_moving_for_the_nagger_too(nagger):
    s = save(last_done_date="2026-12-15", habit_log={"2026-12-20": {"water": 8}})
    assert not [t for t in nagger(s, dt("2026-12-21T12:00")) if "rusting" in t]
    s["habit_log"] = {}
    assert [t for t in nagger(s, dt("2026-12-21T12:00")) if "rusting" in t]


def test_no_pace_nag_for_a_paused_quota():
    s = save(commitments=[quota(5, [0, 1, 2, 3, 4], paused_until="2026-12-23")])
    now = dt("2026-12-21T06:00")
    pace = [a for a in AL._commitments(s, now) if a["k"] == "cm" and "left this week" in a["title"] and a["wanted"]]
    assert not [a for a in pace if a["at"].date() <= date(2026, 12, 23)]


def test_what_you_did_while_it_was_busy_is_not_nagged_about(nagger, monkeypatch):
    """The nagger reads the save, then does a minute of housekeeping. A task finished in that minute isn't lost."""
    s = save(tasks=[task(due="2026-12-21T20:00")], last_done_date="2026-12-21")

    def hook(fake):
        def tidy(*a, **kw):  # the housekeeping
            fake.put(dict(s, rev=2, tasks=[task(due="2026-12-21T20:00", status="done", completed_at=dt("2026-12-21T20:32").isoformat())]))
            return 0
        monkeypatch.setattr(nag, "tidy", tidy)
    assert not lost(nagger(s, dt("2026-12-21T20:33"), hook=hook))


def test_an_outside_change_never_lands_on_top_of_a_tap_you_just_made(monkeypatch):
    """The Admin workflow found the app quiet, then took half a minute to back up. You opened the app in that half
    minute: it has to wait, not write its older copy over yours."""
    import backups
    now = dt("2026-12-21T12:00")
    s = save(rev=100, saved_at=dt("2026-12-21T09:00").isoformat(), tasks=[task()])
    fake = FakeNotion(s)
    fake.queue({"op": "coins", "delta": 5, "note": "test", "id": "k1"})
    mine = json.loads(json.dumps(dict(s, rev=101, saved_at=now.isoformat(), coins=1234)))
    monkeypatch.setattr(backups, "snapshot", lambda *a: fake.put(mine))  # …and that's when you tapped
    monkeypatch.setattr(NS.Notion, "req", lambda self, m, p, **kw: fake.req(m, p, **kw))
    held, n = json.loads(json.dumps(s)), NS.Notion("t")
    rep = A.process_outside(n, "0" * 32, {"save_page": "savepg", "tasks_db": "tasksdb"}, held, now, TZ, "nagger")
    assert rep["waiting"] and not rep["applied"]
    assert fake.get()["coins"] == 1234 and held["coins"] == 1234
    assert [c["state"] for c in A.read_page(n, "adminpg")["commands"]] == ["queued"]
