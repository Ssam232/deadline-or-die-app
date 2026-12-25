"""🛠️ The whole app, opened after midnight against a fake Notion: what you asked for in chat last evening goes in before
last evening's penalties do. Each test has its twin without the queued command, to show the penalty is real."""
import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import notion_store as NS  # noqa: E402
import valuation as V  # noqa: E402
from tzfix import TZ  # noqa: E402

SEED = os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")
pytestmark = pytest.mark.skipif(not os.path.exists(SEED), reason="needs a save to load")
PARENT = "0" * 32


class Resp:
    status_code, headers = 200, {}

    def __init__(self, body):
        self.body, self.content = body, b"1"

    def json(self):
        return self.body


def open_app(tmp_path, monkeypatch, cmds=(), rows=(), admin_down=False, clock="00:45", quiet=False, reads=None):
    """(app, saved state, Admin page blocks, Notion writes) after one login at 12:45 AM."""
    import requests
    from streamlit.testing.v1 import AppTest
    today = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    eve = today - timedelta(hours=2, minutes=24)  # 9:36 PM last evening
    s = json.load(open(SEED))
    s.update(vacations=[], timer=None, days={}, todos=[], held=[], habits=[], shields=0, day_streak=4, coins=1000,
             daily_since=eve.date().isoformat(), commit_settled=(eve - timedelta(hours=3)).isoformat(), attendance={},
             backup_day=today.date().isoformat(), admin_done=[])
    s["settings"].update(day_end=0, honest_v1=True)
    s["tasks"] = [t for t in s["tasks"] if t.get("status") != "open"]
    s["tasks"].append(dict(V.new_task("Write statement", "", eve.replace(hour=23, minute=0), eve - timedelta(days=2),
                                      minutes=60), id="stmt"))
    s["commitments"] = [{"id": "tkd", "name": "Taekwondo", "kind": "weekly", "stakes": "red", "days": [eve.weekday()],
                         "time": "19:00", "minutes": 60, "active": True, "streak": 3, "best": 3, "proof": "tick",
                         "created": (eve - timedelta(days=40)).isoformat()}]
    if quiet:  # last evening is already settled and nothing is overdue
        s["days"] = {eve.date().isoformat(): {"settled": "ok"}}
        s["tasks"].pop()
        s["commit_settled"] = today.isoformat()
    text = json.dumps(s, separators=(",", ":"))
    code = [{"id": "c0", "type": "code", "code": {"rich_text": [{"plain_text": text[j:j + 2000]}
                                                                for j in range(0, len(text), 2000)]}}]
    kids = [{"id": "tasksdb", "type": "child_database", "child_database": {"title": NS.TASKS_DB_TITLE}},
            {"id": "savepg", "type": "child_page", "child_page": {"title": NS.SAVE_PAGE_TITLE}},
            {"id": "nagpg", "type": "child_page", "child_page": {"title": NS.NAG_PAGE_TITLE}},
            {"id": "adminpg", "type": "child_page", "child_page": {"title": "🛠️ Deadline or Die — Admin"}},
            {"id": "dash", "type": "callout", "callout": {"rich_text": [{"plain_text": NS.DASHBOARD_MARK}]}}]
    stamp = eve.astimezone(datetime.now().astimezone().tzinfo).isoformat()
    admin = [{"id": f"blk{i}", "type": "code", "created_time": stamp,
              "code": {"rich_text": [{"plain_text": json.dumps(dict(c, state="queued"))}]}} for i, c in enumerate(cmds)]
    table = [{"id": f"row{i}", "created_time": (eve - timedelta(hours=6)).isoformat(), "properties": {
        "Name": {"title": [{"plain_text": t}]}, "Due": {"date": {"start": eve.replace(hour=23, minute=59).isoformat()}},
        "Status": {"select": {"name": "Open"}}, "Minutes": {"number": 60}, "App ID": {"rich_text": []}}}
        for i, t in enumerate(rows)]
    writes, lock = [], threading.Lock()

    def fake(self, method, url, **kw):
        if not str(url).startswith(NS.API):
            raise requests.ConnectionError("offline test")
        p, body = str(url)[len(NS.API):].split("?")[0], kw.get("json")
        if method == "GET" and reads is not None:
            reads.append(p)
        if method != "GET" and not p.endswith("/query"):
            with lock:
                writes.append((method, p, body))
        if method == "GET" and p == f"/blocks/{PARENT}/children":
            return Resp({"results": kids})
        if method == "GET" and p == "/blocks/savepg/children":
            return Resp({"results": code})
        if method == "GET" and p == "/blocks/adminpg/children":
            if admin_down:
                bad = Resp({"message": "nope"})
                bad.status_code = 400
                return bad
            return Resp({"results": admin})
        if method == "POST" and p == "/databases/tasksdb/query":
            return Resp({"results": table})
        if method == "GET" and p.startswith("/databases/"):
            return Resp({"id": p.split("/")[2], "title": [], "properties": {"Name": {"type": "title"}, "Date": {"type": "date"}}})
        return Resp({"id": "x", "results": []})

    monkeypatch.setattr(requests.Session, "request", fake)
    for k, v in dict(DOD_DATA_DIR=str(tmp_path), NOTION_TOKEN="fake", NOTION_PARENT_PAGE=PARENT, DOD_TEST_CLOCK=clock).items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    for k in ("_dod_admin_page", "_dod_latest", "_dod_beat_err"):
        sys.__dict__.pop(k, None)
    import streamlit as st
    st.cache_resource.clear()
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=240)
    at.run()
    assert not at.exception, at.exception
    time.sleep(0.3)  # the results go back to their blocks in the background
    for k in ("_dod_admin_page", "_dod_latest"):
        sys.__dict__.pop(k, None)
    return at, json.load(open(tmp_path / "state.json")), writes, eve


CHECKIN = {"op": "commit_checkin", "commitment": "tkd", "note": "was at class", "id": "k1"}
DONE = {"op": "complete", "task": "Write statement", "note": "sent it", "id": "k2"}


def results(writes, i):
    out = [b for m, p, b in writes if m == "PATCH" and p == f"/blocks/blk{i}"]
    return [json.loads("".join(x["text"]["content"] for x in b["code"]["rich_text"])) for b in out]


def reasons(s):
    return [e["reason"] for e in s["ledger"][:12]]


def test_without_a_command_the_evening_is_charged(tmp_path, monkeypatch):
    at, s, _, eve = open_app(tmp_path, monkeypatch)
    assert s["attendance"][f"tkd|{eve.date()}"]["status"] == "flaked"
    assert next(t for t in s["tasks"] if t["id"] == "stmt")["status"] == "failed"
    assert s["days"][eve.date().isoformat()]["settled"] == "zero" and s["day_streak"] == 0 and s["streak"] == 0


def test_asked_last_evening_beats_the_penalty(tmp_path, monkeypatch):
    at, s, writes, eve = open_app(tmp_path, monkeypatch, [CHECKIN, DONE])
    seed_streak = json.load(open(SEED))["streak"]
    t = next(t for t in s["tasks"] if t["id"] == "stmt")
    assert s["attendance"][f"tkd|{eve.date()}"]["status"] == "attended" and s["commitments"][0]["streak"] == 4
    assert t["status"] == "done" and t["completed_at"][:16] == eve.isoformat()[:16] and t["earned"] == t["reward"]
    assert s["days"][eve.date().isoformat()]["settled"] == "ok" and s["day_streak"] == 5 and s["streak"] == seed_streak + 1
    assert not any(r.startswith(("💀", "📍 Flaked")) for r in reasons(s)), reasons(s)
    assert s["admin_done"] == ["k1", "k2"]
    for i in (0, 1):  # each result written once, by the early look, and not picked up again by the normal pass
        assert [r["state"] for r in results(writes, i)] == ["applied"]
    assert sum("Write statement" in r for r in reasons(s)) == 1 and sum(r.startswith("📍 Taekwondo (🛠️") for r in reasons(s)) == 1


def test_a_row_the_app_never_saw_is_finished_too(tmp_path, monkeypatch):
    c = {"op": "complete", "task": "Korean calligraphy", "note": "photo in chat", "id": "k3"}
    at, s, writes, eve = open_app(tmp_path, monkeypatch, [CHECKIN, DONE, c], rows=["Korean calligraphy practice"])
    t = [t for t in s["tasks"] if t["title"] == "Korean calligraphy practice"]
    assert len(t) == 1 and t[0]["status"] == "done" and t[0]["sync_page"] == "row0", t
    assert t[0]["completed_at"][:10] == eve.date().isoformat()
    assert not [w for w in writes if w[:2] == ("POST", "/pages") and "Korean" in json.dumps(w[2], ensure_ascii=False)
                and "database_id" in (w[2].get("parent") or {})]


def test_what_does_not_fit_is_left_for_the_normal_pass(tmp_path, monkeypatch):
    bad = {"op": "complete", "task": "no such thing", "note": "x", "id": "k4"}
    at, s, writes, eve = open_app(tmp_path, monkeypatch, [bad, CHECKIN])
    assert s["attendance"][f"tkd|{eve.date()}"]["status"] == "attended"  # not held up by the one before it
    assert [r["state"] for r in results(writes, 0)] == ["rejected"] and [r["state"] for r in results(writes, 1)] == ["applied"]


def test_admin_page_unreadable_settles_as_before(tmp_path, monkeypatch):
    at, s, _, eve = open_app(tmp_path, monkeypatch, [CHECKIN], admin_down=True)
    assert s["attendance"][f"tkd|{eve.date()}"]["status"] == "flaked"


def test_nothing_due_means_no_early_look(tmp_path, monkeypatch):
    """With nothing about to be charged, the login doesn't wait on the queue: one read, after the page is drawn."""
    reads = []
    at, s, writes, eve = open_app(tmp_path, monkeypatch, [dict(CHECKIN, date=None)], quiet=True, reads=reads)
    assert s["admin_done"] == ["k1"] and reads.count("/blocks/adminpg/children") == 1
    assert "_admin_checked" not in at.session_state
