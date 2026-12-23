"""📝 To-dos mirrored as no-date rows in the Notion Tasks table (todo_sync.py).  python -m pytest tests/test_todo_sync.py"""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import todo_sync as TS  # noqa: E402
from notion_store import due_to_dt  # noqa: E402
from tzfix import TZ  # noqa: E402

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=TZ)


class FakeNotion:
    def __init__(self, fail=False):
        self.calls, self.fail, self.n = [], fail, 0

    def req(self, method, path, json=None):
        if self.fail:
            raise RuntimeError("down")
        self.calls.append((method, path, json))
        self.n += 1
        return {"id": f"new{self.n}"} if method == "POST" else {}


def row(pid, title, status=None, app_id="", due=None, minutes=None):
    return {"page_id": pid, "title": title, "status": status, "app_id": app_id, "due": due, "minutes": minutes,
            "created": "2026-12-23T15:00:00.000Z"}


def to_task(state, d, due):
    state["todos"] = [x for x in state["todos"] if x["id"] != d["id"]]
    t = {"id": "T" + d["id"], "title": d["title"], "status": "open", "deadline": due.isoformat()}
    if d.get("notion_page"):
        t["sync_page"] = d["notion_page"]
    state.setdefault("tasks", []).append(t)
    return t


def run(state, rows, n=None):
    n = n or FakeNotion()
    return (*TS.reconcile(n, "db", rows, state, NOW, TZ, to_task, due_to_dt), n)


def test_a_row_added_in_notion_lands_on_the_todo_list_and_gets_linked():
    s = {"todos": []}
    h, msgs, ch, n = run(s, [row("p1", "Reply to Eli", minutes=10)])
    d = s["todos"][0]
    assert h == {"p1"} and ch and d["title"] == "Reply to Eli" and d["minutes"] == 10 and d["notion_page"] == "p1"
    assert n.calls[0][0] == "PATCH" and n.calls[0][2]["properties"]["App ID"]["rich_text"][0]["text"]["content"] == \
        "todo:" + d["id"]
    # next sync: the row now carries the link, nothing new is added
    h, msgs, ch, n = run(s, [row("p1", "Reply to Eli", "Open", "todo:" + d["id"], minutes=10)])
    assert len(s["todos"]) == 1 and not n.calls and not msgs


def test_a_failed_link_write_never_duplicates():
    s = {"todos": []}
    run(s, [row("p1", "Reply to Eli")], FakeNotion(fail=True))
    run(s, [row("p1", "Reply to Eli")])
    assert len(s["todos"]) == 1


def test_same_title_links_instead_of_duplicating():
    s = {"todos": [{"id": "a1", "title": "Hellamaid scholarship"}]}
    run(s, [row("p9", "hellamaid scholarship")])
    assert len(s["todos"]) == 1 and s["todos"][0]["notion_page"] == "p9"


def test_app_todos_get_rows_within_the_write_budget():
    s = {"todos": [{"id": f"x{i}", "title": f"thing {i}", "minutes": 15} for i in range(9)]}
    h, msgs, ch, n = run(s, [])
    posts = [c for c in n.calls if c[0] == "POST"]
    assert len(posts) == TS.WRITE_BUDGET and ch
    assert posts[0][2]["properties"]["App ID"]["rich_text"][0]["text"]["content"] == "todo:x0"
    assert "Due" not in posts[0][2]["properties"]
    assert sum(1 for d in s["todos"] if d.get("notion_page")) == TS.WRITE_BUDGET


def test_ticked_in_notion_ticks_it_here_cancelled_removes_it():
    s = {"todos": [{"id": "a1", "title": "A", "notion_page": "p1"}, {"id": "b2", "title": "B", "notion_page": "p2"}]}
    h, msgs, ch, n = run(s, [row("p1", "A", "Done", "todo:a1"), row("p2", "B", "Cancelled", "todo:b2")])
    assert s["todos"] == [dict(id="a1", title="A", notion_page="p1", done=True, done_at=NOW.isoformat())]
    assert s["todo_gone"] == {"a1": "Done", "b2": "Cancelled"} and not n.calls


def test_ticked_or_removed_here_updates_the_row_once():
    s = {"todos": [{"id": "a1", "title": "A", "notion_page": "p1", "done": True}]}
    TS.tombstone(s, "b2", "Cancelled")
    h, msgs, ch, n = run(s, [row("p1", "A", "Open", "todo:a1"), row("p2", "B", "Open", "todo:b2")])
    assert [(c[1], c[2]["properties"]["Status"]["select"]["name"]) for c in n.calls] == \
        [("/pages/p1", "Done"), ("/pages/p2", "Cancelled")]
    h, msgs, ch, n = run(s, [row("p1", "A", "Done", "todo:a1"), row("p2", "B", "Cancelled", "todo:b2")])
    assert not n.calls


def test_missing_without_a_tombstone_is_left_alone():
    s = {"todos": []}  # e.g. an old tab's save: never cancel something real
    h, msgs, ch, n = run(s, [row("p1", "A", "Open", "todo:zz")])
    assert not n.calls and not s["todos"] and h == {"p1"}


def test_a_date_in_notion_makes_it_a_task_on_the_same_row():
    s = {"todos": [{"id": "a1", "title": "ISB abstract", "notion_page": "p1"}], "tasks": []}
    due = (NOW + timedelta(days=3)).date().isoformat()
    h, msgs, ch, n = run(s, [row("p1", "ISB abstract", "Open", "todo:a1", due=due)])
    assert not s["todos"] and s["tasks"][0]["sync_page"] == "p1" and "task now" in msgs[0][1]
    past = (NOW - timedelta(days=1)).date().isoformat()
    s = {"todos": [{"id": "a1", "title": "ISB abstract", "notion_page": "p1"}], "tasks": []}
    h, msgs, ch, n = run(s, [row("p1", "ISB abstract", "Open", "todo:a1", due=past)])
    assert s["todos"] and not s["tasks"] and msgs[0][0] == "warning"


def test_renames_go_both_ways():
    s = {"todos": [{"id": "a1", "title": "Old", "notion_page": "p1", "notion_title": "Old"}]}
    run(s, [row("p1", "New from Notion", "Open", "todo:a1")])
    assert s["todos"][0]["title"] == "New from Notion"
    s["todos"][0]["title"] = "Edited in app"
    h, msgs, ch, n = run(s, [row("p1", "New from Notion", "Open", "todo:a1")])
    assert n.calls[0][2]["properties"]["Name"]["title"][0]["text"]["content"] == "Edited in app"
    assert s["todos"][0]["notion_title"] == "Edited in app"


def test_task_rows_and_finished_rows_are_not_touched():
    s = {"todos": []}
    h, msgs, ch, n = run(s, [row("p1", "A task", "Open", "abc123", due="2026-12-30"),
                             row("p2", "Dated, no app id", "Open", due="2026-12-30"), row("p3", "Old", "Done")])
    assert not h and not s["todos"] and not n.calls


def test_tombstones_are_capped():
    s = {}
    for i in range(TS.GONE_KEEP + 30):
        TS.tombstone(s, f"t{i}", "Done")
    assert len(s["todo_gone"]) == TS.GONE_KEEP and f"t{TS.GONE_KEEP + 29}" in s["todo_gone"]
