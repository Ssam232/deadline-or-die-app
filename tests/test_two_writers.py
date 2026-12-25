"""Phone and laptop open at once, and changes made from chat while a tab sits idle: nobody's save may overwrite a newer
one. The whole app runs against a small in-memory Notion that really stores what's written to it."""
import copy
import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
pytest.importorskip("streamlit")
import notion_store as NS  # noqa: E402
import valuation as V  # noqa: E402
from tzfix import TZ  # noqa: E402

PARENT = "0" * 32


class FakeNotion:
    """Blocks, pages and one database, kept in memory."""

    def __init__(self, save: dict):
        self.lock, self.kids, self.blocks, self.rows, self.n = threading.RLock(), {}, {}, {}, 0
        for bid, typ, body in (("tasksdb", "child_database", {"title": NS.TASKS_DB_TITLE}),
                               ("savepg", "child_page", {"title": NS.SAVE_PAGE_TITLE}),
                               ("nagpg", "child_page", {"title": NS.NAG_PAGE_TITLE}),
                               ("adminpg", "child_page", {"title": "🛠️ Deadline or Die — Admin"}),
                               ("bakpg", "child_page", {"title": "🗄️ Backups (auto)"}),
                               ("dash", "callout", {"rich_text": [{"plain_text": NS.DASHBOARD_MARK}]})):
            self.add(PARENT, {"id": bid, "type": typ, typ: body})
        self.put(save)

    def add(self, parent, b):
        self.n += 1
        b = dict(b, id=b.get("id") or f"b{self.n}", created_time=datetime.now(TZ).isoformat())
        self.blocks[b["id"]] = b
        self.kids.setdefault(parent, []).append(b["id"])
        return b

    def put(self, save):
        """Write the save the way an outside writer (the Admin workflow) does."""
        NS._save_json(self, "savepg", save)

    def get(self) -> dict:
        return NS.load_json(self, "savepg")

    def queue(self, cmd, minutes_ago=0):
        b = self.add("adminpg", {"type": "code", "code": {"rich_text": [{"plain_text": json.dumps(dict(cmd, state="queued"))}]}})
        b["created_time"] = (datetime.now(TZ) - timedelta(minutes=minutes_ago)).isoformat()

    def req(self, method, path, json=None, **_):
        with self.lock:
            p, _, q = path.partition("?")
            seg = p.strip("/").split("/")
            if seg[0] == "blocks" and seg[-1] == "children":
                if method == "PATCH":
                    return {"results": [self.add(seg[1], dict(c)) for c in json["children"]]}
                ids, size = self.kids.get(seg[1], []), int(dict(x.split("=") for x in q.split("&") if x).get("page_size", 100))
                at = next((i for i, k in enumerate(ids) if f"start_cursor={k}" in q), 0)
                page = ids[at:at + size]
                more = at + size < len(ids)
                return {"results": [copy.deepcopy(self.blocks[i]) for i in page], "has_more": more,
                        "next_cursor": ids[at + size] if more else None}
            if seg[0] == "blocks":
                if method == "DELETE":
                    for k in self.kids.values():
                        if seg[1] in k:
                            k.remove(seg[1])
                elif method == "PATCH":
                    self.blocks[seg[1]].update(json)
                return copy.deepcopy(self.blocks.get(seg[1], {"id": seg[1]}))
            if seg[0] == "databases" and seg[-1] == "query":
                return {"results": [copy.deepcopy(r) for r in self.rows.values()] if seg[1] == "tasksdb" else []}
            if seg[0] == "pages" and method == "POST":
                self.n += 1
                pg = {"id": f"p{self.n}", "properties": json.get("properties", {}), "created_time": datetime.now(TZ).isoformat()}
                if (json.get("parent") or {}).get("database_id") == "tasksdb":
                    self.rows[pg["id"]] = pg
                return pg
            if seg[0] == "pages" and method == "PATCH" and seg[1] in self.rows:
                self.rows[seg[1]]["properties"].update(json.get("properties", {}))
            return {"id": seg[1] if len(seg) > 1 else "x", "title": [], "results": [],
                    "properties": {"Name": {"type": "title"}, "Date": {"type": "date"}}}


def clock() -> datetime:
    return datetime.now(TZ).replace(hour=14, minute=0)  # DOD_TEST_CLOCK: well past the qualifying cut-off


def made_up(**kw) -> dict:
    n = clock()
    today = n.date().isoformat()
    s = {"rev": 100, "coins": 1000, "xp": 0, "streak": 4, "day_streak": 4, "daily_since": today, "commit_settled": n.isoformat(),
         "habits_settled": (n.date() - timedelta(days=1)).isoformat(), "backup_day": today, "saved_at": n.isoformat(),
         "days": {today: {"qualified": True}}, "settings": {"honest_v1": True, "qualify_by": 11, "nudge_every": 0},
         "habits": [{"id": "water", "name": "Drink water", "target": 8, "days": list(range(7)), "start": "2026-01-01",
                     "end": None, "streak": 3, "best": 3}],
         "tasks": [dict(V.new_task("Write statement", "", n + timedelta(days=3), n - timedelta(days=1), minutes=60), id="stmt")]}
    for k in ("inv_reversed_2026_12", "tkd_fix_2026_12", "spark_fix_2026_12", "spark_tkd_fix2_2026_12",
              "holiday_fix_2026_12_15", "ymca_pause_2026", "claude_rows_todo_2026_12_17", "paint_refund_v1"):
        s[k] = True
    s.update(kw)
    return s


@pytest.fixture
def world(tmp_path, monkeypatch):
    """world(save) → (Notion, open_tab)."""
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    def make(save):
        fake = FakeNotion(save)
        monkeypatch.setattr(NS.Notion, "req", lambda self, m, p, **kw: fake.req(m, p, **kw))
        for k, v in dict(DOD_DATA_DIR=str(tmp_path), NOTION_TOKEN="fake", NOTION_PARENT_PAGE=PARENT, DOD_TEST_CLOCK="14:00").items():
            monkeypatch.setenv(k, v)
        monkeypatch.delenv("NTFY_TOPIC", raising=False)

        def tab():
            at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=120)
            return run(at)
        return fake, tab
    clean(st)
    yield make
    time.sleep(0.5)
    clean(st)


def clean(st):
    for k in ("_dod_admin_page", "_dod_latest", "_dod_beat_err", "_dod_goals_sync"):
        sys.__dict__.pop(k, None)
    st.cache_resource.clear()
    st.cache_data.clear()


def run(at):
    at.run()
    assert not at.exception, at.exception
    landed()
    return at


def landed(t=15):
    """Wait until the background save has reached Notion."""
    import gc
    end = time.time() + t
    while time.time() < end:
        if not any(o.pending() for o in gc.get_objects() if type(o).__name__ == "_Saver"):
            return
        time.sleep(0.05)
    raise AssertionError("a save never landed")


def add_water(at):
    at.button(key="dl_tap_water").click()
    return run(at)


def water(s):
    return s.get("habit_log", {}).get(datetime.now(TZ).date().isoformat(), {}).get("water", 0)


def test_a_tap_on_the_laptop_keeps_what_the_phone_just_did(world):
    notion, tab = world(made_up())
    laptop = tab()
    phone = tab()
    for _ in range(3):
        add_water(phone)
    assert water(notion.get()) == 3
    add_water(laptop)  # its page was drawn before any of the phone's taps
    assert water(notion.get()) == 4


def test_a_tap_in_an_idle_tab_keeps_a_change_made_from_chat(world):
    """The Admin workflow cancels a task once the app has been quiet 20 minutes. The first tap back in the tab that
    stayed open used to save its old copy over that, and the cancelled task was live again."""
    long_ago = (clock() - timedelta(minutes=30)).isoformat()
    notion, tab = world(made_up())
    laptop = tab()
    live = sys._dod_latest[1]
    live["saved_at"] = long_ago
    s = notion.get()
    next(t for t in s["tasks"] if t["id"] == "stmt")["status"] = "cancelled"
    s.update(rev=int(live["rev"]) + 10, saved_at=long_ago)
    notion.put(s)
    add_water(laptop)
    s = notion.get()
    assert water(s) == 1 and next(t for t in s["tasks"] if t["id"] == "stmt")["status"] == "cancelled"


def test_a_visit_never_shows_an_older_copy_than_the_server_has(world):
    """A save that didn't reach Notion is still on the server: a new visit has to start from it."""
    notion, tab = world(made_up())
    phone = tab()
    add_water(phone)
    old = notion.get()
    add_water(phone)
    notion.put(dict(old, saved_at=old["saved_at"]))  # as if the last write had never landed
    laptop = tab()
    add_water(laptop)
    assert water(notion.get()) == 3


def test_a_quota_session_finished_from_chat_counts_before_the_week_is_judged(world):
    """Saturday's Spellbook session, logged in chat, app next opened on Monday: the visit has to count first."""
    n = datetime.now(TZ)
    wk = n.date() - timedelta(days=n.weekday())  # this Monday; last week is the one being judged
    done = wk - timedelta(days=2)
    notion, tab = world(made_up(
        commit_settled=datetime.combine(done, datetime.min.time(), TZ).isoformat(),
        commitments=[{"id": "q1", "name": "Spellbook session", "kind": "quota", "stakes": "yellow", "days": [done.weekday()],
                      "per_week": 1, "stay": 45, "active": True, "todo": True, "streak": 2, "best": 2,
                      "created": (n - timedelta(days=60)).isoformat()}],
        todos=[{"id": "td1", "title": "🎯 Spellbook session", "minutes": 45, "commit_id": "q1", "commit_day": done.isoformat(),
                "done": True, "done_at": datetime.combine(done, datetime.min.time(), TZ).replace(hour=20).isoformat()}]))
    tab()
    s = notion.get()
    assert s["attendance"][f"q1|{done}"]["status"] == "visit"
    assert not [x for x in s["ledger"] if x["delta"] < 0], s["ledger"]
    assert s["commitments"][0]["streak"] == 3


# ── around midnight, in the whole app ──
def last_night(h, m):
    return (clock() - timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)


def after_midnight(monkeypatch, **kw):
    """A save from last evening, opened at 12:10 AM."""
    eve = last_night(22, 0)
    monkeypatch.setenv("DOD_TEST_CLOCK", "00:10")
    return made_up(daily_since=eve.date().isoformat(), days={eve.date().isoformat(): {"qualified": True}, clock().date().isoformat(): {"qualified": True}},
                   habits=[], saved_at=eve.isoformat(), commit_settled=eve.isoformat(), **kw)


def test_a_timer_that_ran_past_midnight_brings_the_safety_car_in(world, monkeypatch):
    """Out at 10 PM, due 11:59 PM, and you worked 11:20 PM to 12:10 AM on something else: that's the 30 minutes."""
    out = last_night(22, 0)
    notion, tab = world(made_up())
    s = after_midnight(monkeypatch)
    s["days"][out.date().isoformat()] = {"q_missed": True, "safety_car": "sc"}
    s["tasks"].append(dict(V.new_task("🚨 Safety car: 30 min of focused work", "", last_night(23, 59), out, minutes=30), id="sc"))
    s["timer"] = {"pins": 0, "pouts": 0, "task_id": "stmt", "start": last_night(23, 20).isoformat(), "planned": 60,
                  "work": None, "brk": None}
    notion.put(s)
    at = tab()
    at.button(key="tm_stop").click()
    run(at)
    s = notion.get()
    sc = next(t for t in s["tasks"] if t["id"] == "sc")
    assert sc["status"] == "done", sc
    assert not [x for x in s["ledger"] if x["delta"] < 0], s["ledger"]
    assert s["days"][out.date().isoformat()].get("settled") in (None, "ok")


def test_the_safety_car_still_fails_without_the_minutes(world, monkeypatch):
    out = last_night(22, 0)
    notion, tab = world(made_up())
    s = after_midnight(monkeypatch)
    monkeypatch.setenv("DOD_TEST_CLOCK", "00:31")
    s["days"][out.date().isoformat()] = {"q_missed": True, "safety_car": "sc"}
    s["tasks"].append(dict(V.new_task("🚨 Safety car: 30 min of focused work", "", last_night(23, 59), out, minutes=30), id="sc"))
    notion.put(s)
    tab()
    assert next(t for t in notion.get()["tasks"] if t["id"] == "sc")["status"] == "failed"


def test_opening_the_app_in_the_grace_does_not_cost_the_day(world, monkeypatch):
    notion, tab = world(made_up())
    s = after_midnight(monkeypatch)
    s["tasks"].append(dict(V.new_task("Due tonight", "", last_night(23, 59), last_night(9, 0), minutes=30), id="due"))
    notion.put(s)
    tab()
    s = notion.get()
    assert not [x for x in s.get("ledger", []) if x["delta"] < 0] and s["day_streak"] == 4


def test_back_from_a_vacation_the_move_is_not_blamed_on_you(world):
    """The app moves a deadline that fell inside the break to tonight; the Notion row still shows the old date for a
    moment, and that used to read as you moving it."""
    n = clock()
    off = {"start": (n - timedelta(days=9)).date().isoformat(), "end": (n - timedelta(days=1)).date().isoformat(), "kind": "vacation"}
    t = dict(V.new_task("Ask referees", "", (n - timedelta(days=4)).replace(hour=23, minute=59), n - timedelta(days=12), minutes=30),
             id="ref", sync_page="row1")
    notion, tab = world(made_up(vacations=[off], tasks=[t]))
    notion.rows["row1"] = {"id": "row1", "created_time": n.isoformat(), "properties": json.loads(json.dumps(NS.task_props(t)))}
    at = tab()
    s = notion.get()
    assert s["tasks"][0]["status"] == "open" and s["tasks"][0]["deadline"][:10] == n.date().isoformat()
    assert not [w.value for w in at.warning if "date in Notion doesn't count" in w.value]
