"""⚡ Faster loads: the after-paint Notion reads run in parallel (and while the page draws) instead of one after
another under the loading cover; the journal import no longer opens the page of every day you journaled in the app;
the Admin page is looked up once per server, not once per visit."""
import os
import sys
import threading
import time
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import journal_notion as JN  # noqa: E402
import sync_prefetch as SP  # noqa: E402


def slow(x, wait=0.3):
    time.sleep(wait)
    return x


def test_reads_overlap_instead_of_adding_up():
    pf = SP.Prefetch()
    t0 = time.time()
    for name in ("rows", "journal", "admin"):
        pf.start(name, slow, name)
    got = [pf.take(n) for n in ("rows", "journal", "admin")]
    assert got == ["rows", "journal", "admin"]
    assert time.time() - t0 < 0.6  # three 0.3 s reads, together: well under the 0.9 s they took in a row


def test_take_is_exactly_an_inline_call():
    pf = SP.Prefetch()
    assert pf.take("rows", slow, [1, 2], 0) == [1, 2]  # nothing started: read inline, as before
    assert not pf.started("rows")

    def boom():
        raise RuntimeError("Notion 502")
    pf.start("rows", boom)
    with pytest.raises(RuntimeError, match="Notion 502"):  # its error reaches the same try/except as before
        pf.take("rows")
    assert not pf.started("rows")  # taken once; a second take would read inline again


class FakeJournal:
    """Notion journal: one page per day; counts the page bodies opened."""
    def __init__(self, days):
        self.days, self.opened = days, []

    def req(self, method, path, json=None):
        assert method == "POST" and path.endswith("/query")
        return {"results": [{"id": f"p{d}", "last_edited_time": "e", "created_time": "c",
                             "properties": {"Date": {"date": {"start": d}}}} for d in self.days]}

    def children(self, pid):
        self.opened.append(pid)
        return [{"type": "heading_3", "heading_3": {"rich_text": [{"plain_text": "What Happened Today?"}]}},
                {"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "Wrote it straight into Notion."}]}}]


M = {"db": "j", "date": "Date", "mood": None, "mood_type": None, "title": "Name"}


def test_days_journaled_in_the_app_are_not_opened():
    n = FakeJournal(["2026-12-20", "2026-12-21", "2026-12-22"])
    out = JN.read_entries(n, M, date(2026, 12, 16), {}, frozenset({"2026-12-20", "2026-12-22"}))
    assert n.opened == ["p2026-12-21"]  # the two app days aren't fetched at all
    assert [str(x["date"]) for x in out] == ["2026-12-21"]


def test_without_skip_days_nothing_changes():
    n = FakeJournal(["2026-12-20", "2026-12-21"])
    out = JN.read_entries(n, M, date(2026, 12, 16), {"p2026-12-20": "e"})  # old call shape still works
    assert n.opened == ["p2026-12-21"] and len(out) == 1


def test_one_pool_per_process():
    assert SP.pool() is SP.pool()
    names = []
    pf = SP.Prefetch()
    pf.start("x", lambda: names.append(threading.current_thread().name))
    pf.take("x")
    assert names[0].startswith("dod-prefetch")


SEED = os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")


@pytest.mark.skipif(not os.path.exists(SEED), reason="needs a save to load")
def test_whole_app_login_with_a_slow_notion(tmp_path, monkeypatch):
    """A real first visit against a fake Notion (0.1 s a request): the page builds without errors, the sync's
    reads come from the background threads, app-journaled days aren't opened, and a second visit doesn't look the
    Admin page up again."""
    import json
    import re
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    import notion_store as NS
    from streamlit.testing.v1 import AppTest

    seed = json.load(open(SEED))
    today = datetime.now(ZoneInfo("America/Edmonton")).date()
    for i in range(7):
        d = (today - timedelta(days=i)).isoformat()
        seed["journal"].setdefault(d, {})["pm"] = {"mood": 3, "at": f"{d}T21:00:00-07:00", "notion_sig": "s"}
    (tmp_path / "state.json").write_text(json.dumps(seed))
    parent = "0" * 32
    monkeypatch.setenv("DOD_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NOTION_TOKEN", "fake")
    monkeypatch.setenv("NOTION_PARENT_PAGE", parent)
    text = json.dumps(seed, separators=(",", ":"))
    code = [{"id": "c0", "type": "code", "code": {"rich_text": [{"plain_text": text[j:j + 2000]}
                                                                 for j in range(0, len(text), 2000)]}}]
    kids = [{"id": "tasksdb", "type": "child_database", "child_database": {"title": NS.TASKS_DB_TITLE}},
            {"id": "savepg", "type": "child_page", "child_page": {"title": NS.SAVE_PAGE_TITLE}},
            {"id": "nagpg", "type": "child_page", "child_page": {"title": NS.NAG_PAGE_TITLE}},
            {"id": "adminpg", "type": "child_page", "child_page": {"title": "🛠️ Deadline or Die — Admin"}},
            {"id": "dash", "type": "callout", "callout": {"rich_text": [{"plain_text": NS.DASHBOARD_MARK}]}}]
    log, lock = [], threading.Lock()

    def answer(method, path, **kw):
        time.sleep(0.1)
        p = path.split("?")[0]
        with lock:
            log.append((method, p, threading.current_thread().name))
        if method == "GET" and p == f"/blocks/{parent}/children":
            return {"results": kids}
        if method == "GET" and p == "/blocks/savepg/children":
            return {"results": code}
        if method == "GET" and p.startswith("/databases/"):
            return {"id": p.split("/")[2], "title": [], "properties": {"Name": {"type": "title"},
                                                                       "Date": {"type": "date"}}}
        if method == "POST" and "/query" in p and "2aec921f" in p.replace("-", ""):
            return {"results": [{"id": f"jr{i}", "last_edited_time": "e", "created_time": "c", "properties": {
                "Date": {"date": {"start": (today - timedelta(days=i)).isoformat()}}}} for i in range(7)]}
        if method == "POST" and p.endswith("/query"):
            return {"results": []}
        return {"id": "x", "results": []}
    import requests

    class Resp:
        status_code, headers = 200, {}

        def __init__(self, body):
            self.body, self.content = body, b"1"

        def json(self):
            return self.body

    def fake(self, method, url, **kw):  # at the HTTP layer, so it holds even if the app re-imports its modules
        if not str(url).startswith(NS.API):
            raise requests.ConnectionError("offline test")
        kw.pop("headers", None), kw.pop("timeout", None)
        return Resp(answer(method, str(url)[len(NS.API):], **kw))
    monkeypatch.setattr(requests.Session, "request", fake)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import sys as _sys
    _sys.__dict__.pop("_dod_admin_page", None)

    at = AppTest.from_file(os.path.join(root, "app.py"), default_timeout=240)
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["_booted"]
    on = lambda pat: [x for x in log if re.fullmatch(pat, x[1])]  # noqa: E731
    assert not on(r"/blocks/jr\d/children")  # the 7 app-journaled days: their pages weren't opened
    assert all(x[2].startswith("dod-prefetch") for x in on(r"/databases/tasksdb/query")
               + [y for y in on(r"/blocks/adminpg/children") if y[0] == "GET"])  # (the heartbeat's write is a thread too)
    # cold server: the page's own thread only waits on finding the workspace and reading the save; the boards, the
    # journal table and the Tasks table's column check run on background threads
    page_calls = [x for x in log if "scriptThread" in x[2] and x[0] == "GET"]  # (writes: the sync's own repairs)
    assert [(m, p) for m, p, _ in page_calls] == [("GET", f"/blocks/{parent}/children"), ("GET", "/blocks/savepg/children")]
    assert any(m == "PATCH" and p == "/databases/tasksdb" for m, p, _ in log)  # the column check still happens
    pl = at.session_state["_state"]["perf_log"][-1]
    assert "sync" in pl and pl["to_page"] >= 0  # the after-paint check is timed separately from the page
    finds = [x for x in on(rf"/blocks/{parent}/children") if x[2].startswith("dod-prefetch")]
    assert len(finds) == 1  # the first visit on this server finds the Admin page

    at2 = AppTest.from_file(os.path.join(root, "app.py"), default_timeout=240)  # a second visit, same server
    at2.run()
    assert not at2.exception, at2.exception
    again = [x for x in on(rf"/blocks/{parent}/children") if x[2].startswith("dod-prefetch")]
    assert again == finds  # the second visit doesn't look the Admin page up again
    assert len([x for x in on(r"/blocks/adminpg/children") if x[0] == "GET"]) == 2  # it does read the queue, once a visit
    _sys.__dict__.pop("_dod_admin_page", None)


def test_workspace_column_check_can_be_handed_off():
    import notion_store as NS
    calls = []

    class N:
        def children(self, pid):
            return [{"id": "t", "type": "child_database", "child_database": {"title": NS.TASKS_DB_TITLE}},
                    {"id": "s", "type": "child_page", "child_page": {"title": NS.SAVE_PAGE_TITLE}},
                    {"id": "g", "type": "child_page", "child_page": {"title": NS.NAG_PAGE_TITLE}},
                    {"id": "d", "type": "callout", "callout": {"rich_text": [{"plain_text": NS.DASHBOARD_MARK}]}}]

        def req(self, method, path, json=None):
            calls.append((method, path))
            return {}
    handed = []
    ids = NS.ensure_workspace(N(), "0" * 32, dress=lambda n, db: handed.append(db))
    assert ids["tasks_db"] == "t" and handed == ["t"] and calls == []  # nothing written on the caller's thread
    NS.ensure_workspace(N(), "0" * 32)
    assert calls == [("PATCH", "/databases/t")]  # the nagger and admin still check columns inline, as before
