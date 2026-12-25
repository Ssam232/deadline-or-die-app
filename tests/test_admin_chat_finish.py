"""🛠️ Logging finished work from chat: `task_add` (open, or already finished with proof), a proof picture by Notion
link or fingerprint, tasks that are still only a Notion row, "it counts from when you asked", and the look at the
queue right before a penalty."""
import copy
import hashlib
import os
import sys
from datetime import date, datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import admin as A  # noqa: E402
import commitments as CM  # noqa: E402
import daily  # noqa: E402
import valuation as V  # noqa: E402
from tzfix import TZ  # noqa: E402

NOW = datetime(2026, 12, 24, 21, 0, tzinfo=TZ)
SHA = hashlib.sha256(b"calligraphy").hexdigest()
NOTE = "Two and a half hours of calligraphy, photo of the finished sheets"


def save(**kw):
    s = {"coins": 100, "xp": 1000, "streak": 7, "best_streak": 9, "tasks": [], "todos": [], "goals": [], "ledger": [],
         "proof_hashes": [], "commitments": [], "attendance": {}, "settings": {"strict_proof": True},
         "car": {"condition": 90}, "days": {}, "daily_since": "2026-12-01", "rev": 5}
    s.update(kw)
    return s


def run(s, *cmds, now=NOW, early=False):
    cmds = [dict(c, id=c.get("id") or f"c{i}", block=f"b{i}") for i, c in enumerate(cmds)]
    return A.apply_batch(s, cmds, now, TZ, "test", early=early)


def one(s, now=NOW, **c):
    return run(s, c, now=now)[0]


# ─────────────── adding a task ───────────────
def test_add_open_task_is_priced_like_the_app():
    s = save(goals=[{"id": "g1", "title": "GAC"}])
    r = one(s, op="task_add", title="Draft the methods section", due="2026-12-26", minutes=90, goal="gac")
    t = s["tasks"][0]
    assert r["state"] == "applied" and r["changed"] == [t["id"]], r
    want = V.value("deep", 90)
    assert (t["status"], t["category"], t["reward"], t["penalty"], t["xp"], t["goal_id"], t["source"]) == \
        ("open", "deep", want["reward"], want["penalty"], want["xp"], "g1", "chat")
    assert t["deadline"].startswith("2026-12-26T23:59") and s["coins"] == 100 and s["streak"] == 7


def test_add_keeps_the_honest_minutes_rules():
    s = save()
    one(s, op="task_add", title="Check my inbox", due="2026-12-26", minutes=60)
    assert (s["tasks"][0]["category"], s["tasks"][0]["minutes"]) == ("pit", 10)


@pytest.mark.parametrize("bad,why", [
    (dict(title=""), "needs a title"),
    (dict(title="X"), "needs a due"),
    (dict(title="X", due="2026-12-23"), "not in the future"),
    (dict(title="X", due="2026-12-26", minutes=5000), "minutes must be"),
    (dict(title="X", due="2026-12-26", category="fun"), "category must be"),
    (dict(title="X", due="2026-12-26", goal="nope"), "no goal matches"),
    (dict(title="X", due="2026-12-26", done="yes"), "true or false"),
    (dict(title="X", done=True, note=NOTE), "needs minutes"),
])
def test_bad_adds_change_nothing(bad, why):
    s = save()
    before = copy.deepcopy(s)
    r = one(s, op="task_add", **bad)
    assert r["state"] == "rejected" and why in r["summary"], r
    assert {k: s[k] for k in before} == before


def test_day_end_moves_tonight():
    s = save(settings={"day_end": 2})
    one(s, op="task_add", title="Read a chapter", due="2026-12-24")
    assert s["tasks"][0]["deadline"].startswith("2026-12-25T01:59")


# ─────────────── already finished: pays what the app would, never more ───────────────
def test_finished_in_one_go_pays_the_apps_quarter():
    s = save()
    r = one(s, op="task_add", title="Korean calligraphy", done=True, minutes=150, category="life", note=NOTE, photo_sha256=SHA)
    t = s["tasks"][0]
    full = V.value("life", 150)
    assert r["state"] == "applied", r
    assert t["status"] == "done" and t["earned"] == round(full["reward"] * .25) and s["coins"] == 100 + t["earned"]
    assert s["xp"] == 1000 + round(full["xp"] * .25) and s["streak"] == 8 and s["best_streak"] == 9
    assert s["proof_hashes"] == [SHA] and t["proof_kind"] == "photo" and "logged-after-the-fact" in r["summary"]
    assert daily.finished_on(s, date(2026, 12, 24)) == [t]  # not a zero day


def test_chat_cannot_raise_its_own_pay():
    s = save()
    one(s, op="task_add", title="Korean calligraphy", done=True, minutes=150, category="life", note=NOTE,
        photo_sha256=SHA, reward=9999, xp=9999)
    assert s["coins"] - 100 == round(V.value("life", 150)["reward"] * .25) and s["xp"] < 1100
    s = save()  # nor by splitting it into an add and a finish
    r = run(s, dict(op="task_add", title="Korean calligraphy", due="2026-12-24", minutes=150, category="life"),
            dict(op="complete", task="Korean calligraphy", note=NOTE, photo_sha256=SHA, reward=9999))
    assert [x["state"] for x in r] == ["applied"] * 2 and s["coins"] - 100 == round(V.value("life", 150)["reward"] * .25)


def test_ten_hours_a_day_cap_holds():
    s = save()
    s["tasks"].append(dict(V.new_task("Big day", "", NOW, NOW - timedelta(hours=11), minutes=600), status="done",
                           completed_at=NOW.isoformat()))
    one(s, op="task_add", title="Laundry", done=True, minutes=40, note="Folded two loads of laundry")
    t = s["tasks"][-1]
    assert t["earned"] == round(t["reward"] * .25 * .25)


def test_proof_rules_match_the_apps_form():
    def go(s=None, **c):
        return one(s or save(), op="task_add", title="Gym session", done=True, **c)
    assert "real sentence" in go(minutes=30, note="did it")["summary"]
    assert "90+ min" in go(minutes=90, note=NOTE, link="https://x.org/a")["summary"]
    assert "over 45 min" in go(minutes=60, note=NOTE, link="https://x.org/a")["summary"]  # strict: a link isn't enough
    assert go(save(settings={"strict_proof": False}), minutes=60, note=NOTE, link="https://x.org/a")["state"] == "applied"
    assert go(minutes=60, note=NOTE, photo_sha256=SHA)["state"] == "applied"
    s = save()
    for i in range(3):  # short ones may be told, not shown, three times a day (shared with the app's allowance)
        assert one(s, id=f"e{i}", op="task_add", title=f"Errand {i}", done=True, minutes=20, note=NOTE)["state"] == "applied"
    assert "3 finishes without a picture" in one(s, op="task_add", title="Errand 4", done=True, minutes=20, note=NOTE)["summary"]


def test_a_picture_counts_once():
    s = save()
    a = dict(op="task_add", done=True, minutes=60, note=NOTE, photo_sha256=SHA.upper())
    assert one(s, title="First", **a)["state"] == "applied"
    r = one(s, title="Second", id="c9", **a)
    assert r["state"] == "rejected" and "already used" in r["summary"] and len(s["tasks"]) == 1
    assert "64-character" in one(s, title="Third", id="c10", **dict(a, photo_sha256="abc"))["summary"]


def test_no_doubles():
    s = save()
    one(s, op="task_add", title="Laundry", due="2026-12-26")
    assert "already an open task" in one(s, id="x1", op="task_add", title="laundry ", done=True, minutes=30, note=NOTE)["summary"]
    one(s, id="x2", op="task_add", title="Dishes", done=True, minutes=30, note=NOTE)
    again = dict(op="task_add", title="Dishes", done=True, minutes=30, note=NOTE)
    assert "already finished that day" in one(s, id="x3", **again)["summary"]
    assert one(s, id="x4", force=True, **again)["state"] == "applied"


def test_a_finish_cannot_be_credited_to_an_earlier_day():
    s = save()
    assert one(s, op="task_add", title="Laundry", done=True, minutes=30, note=NOTE, due="2026-12-20")["state"] == "applied"
    assert not daily.finished_on(s, date(2026, 12, 20)) and daily.finished_on(s, date(2026, 12, 24))


# ─────────────── complete ───────────────
def old_task(s, title="Write statement", hours=5, **kw):
    t = dict(V.new_task(title, "", NOW + timedelta(hours=2), NOW - timedelta(hours=hours), minutes=60), **kw)
    s["tasks"].append(t)
    return t


def test_complete_on_a_planned_task_is_unchanged():
    s = save()
    t = old_task(s)
    r = one(s, op="complete", task="statement", note="sent it")  # chat's word is still enough for a real plan
    assert r["state"] == "applied" and t["proof_kind"] == "admin"
    assert t["earned"] == V.value("deep", 60)["reward"] and s["streak"] == 8


def test_complete_takes_a_reward_override_only_on_your_own_tasks():
    s = save()
    t = old_task(s)
    one(s, op="complete", task=t["id"], note="sent it", reward=12, xp=3)
    assert t["earned"] == 12 and s["xp"] == 1003


def test_only_chats_own_tasks_get_the_logged_after_the_fact_cut():
    s = save()
    t = old_task(s, hours=0.05)
    one(s, op="complete", task=t["id"], note="sent it")
    assert t["earned"] == t["reward"]  # your own task: exactly what complete paid before
    s = save()
    one(s, op="task_add", title="Write statement", due="2026-12-24", minutes=60)
    one(s, op="complete", id="later", task="statement", note="sent it", now=NOW + timedelta(minutes=30))
    assert s["tasks"][0]["earned"] == s["tasks"][0]["reward"]  # added first, done later: a real plan, full pay


# ─────────────── it counts from when you asked ───────────────
def test_finish_asked_before_midnight_counts_for_that_day():
    s, after = save(), datetime(2026, 12, 25, 0, 45, tzinfo=TZ)
    asked = datetime(2026, 12, 25, 3, 40, tzinfo=TZ).astimezone(TZ).replace(day=24, hour=21, minute=40)
    c = dict(op="task_add", title="Korean calligraphy", done=True, minutes=60, note=NOTE, photo_sha256=SHA,
             _created=asked.isoformat())
    assert run(s, c, now=after)[0]["state"] == "applied"
    assert daily.finished_on(s, date(2026, 12, 24)) and not daily.finished_on(s, date(2026, 12, 25))
    msgs = daily.settle(s, after, lambda sv, d, why: sv.update(coins=sv["coins"] + d), None)
    assert not any("ZERO DAY" in m and "Dec 24" in m for m in msgs) and s["days"]["2026-12-24"]["settled"] == "ok"


def test_checkin_asked_before_midnight_is_for_that_day():
    s, after = save(), datetime(2026, 12, 25, 0, 45, tzinfo=TZ)
    c = CM.add(s, "Taekwondo", "weekly", "red", datetime(2026, 12, 1, tzinfo=TZ), days=[3], time="19:00", minutes=60)
    r = run(s, dict(op="commit_checkin", commitment="taekwondo", note="was at class", _created="2026-12-25T04:00:00Z"),
            now=after)[0]
    assert r["state"] == "applied" and CM.rec(s, c["id"], date(2026, 12, 24))["status"] == "attended", r


def test_asked_never_comes_from_the_command_text_or_the_future():
    assert A.asked_at({"queued_at": "2020-01-01T00:00:00Z"}, NOW, TZ) == NOW
    assert A.asked_at({"_created": "2030-01-01T00:00:00Z"}, NOW, TZ) == NOW
    assert A.asked_at({"_created": "junk"}, NOW, TZ) == NOW


# ─────────────── the look before a charge ───────────────
def test_charge_due_sees_a_flake_and_touches_nothing():
    s = save(commit_settled="2026-12-24T18:00:00-06:00")
    CM.add(s, "Taekwondo", "weekly", "red", datetime(2026, 12, 1, tzinfo=TZ), days=[3], time="19:00", minutes=60)
    before = copy.deepcopy(s)
    assert not CM.charge_due(s, NOW)  # a tick commitment stays open until the day ends
    late = datetime(2026, 12, 25, 0, 30, tzinfo=TZ)
    assert CM.charge_due(s, late) and s == before
    run(s, dict(op="commit_checkin", commitment="taekwondo", note="was there", date="2026-12-24"), now=late)
    assert not CM.charge_due(s, late)


def test_charge_due_sees_a_missed_qualifying_once():
    s, noon = save(), datetime(2026, 12, 23, 12, 0, tzinfo=TZ)
    assert not daily.qualify_charge_due(s, noon.replace(hour=9)) and daily.qualify_charge_due(s, noon)
    daily.settle(s, noon, lambda *a: None, lambda due: {"id": "sc", "status": "open"})
    assert s["days"]["2026-12-23"]["q_missed"] and not daily.qualify_charge_due(s, noon)


def test_early_look_defers_what_does_not_fit_and_keeps_order():
    s = save()
    old_task(s, "Write statement")
    cmds = [dict(op="complete", task="not here yet", note="x"), dict(op="streak", value=50, note="y"),
            dict(op="complete", task="statement", note="z"), dict(op="get", path="coins")]
    r = run(s, *cmds, early=True)
    assert [(x["id"], x["state"]) for x in r] == [("c2", "applied")]  # the setter waits its turn behind the held-up one
    assert s["streak"] == 8 and s["admin_done"] == ["c2"]
    r = run(s, *cmds)  # the normal pass finishes the rest, and nothing runs twice
    assert [x["state"] for x in r] == ["rejected", "applied", "applied", "read"] and r[2].get("again")
    assert "Write statement" in r[2]["summary"] and s["streak"] == 50
    assert sum("Write statement" in e["reason"] for e in s["ledger"]) == 1


# ─────────────── what a command points at in Notion ───────────────
PAGE, ROW, PIC = "a" * 32, "b" * 32, "c" * 32


class Resp:
    def __init__(self, content=b"", code=200):
        self.content, self.status_code = content, code


class FakeNotion:
    """The Admin page, one Tasks row, and a page with pictures on it."""
    def __init__(self, cmds=(), rows=(), pics=(), down=()):
        self.h, self.s, self.log, self.down = {}, self, [], set(down)
        self.rows, self.files = list(rows), {}
        self.kids = {"adminpg": [], PAGE: []}
        import json
        for i, c in enumerate(cmds):
            self.kids["adminpg"].append({"id": f"blk{i}", "type": "code", "created_time": "2026-12-25T03:00:00.000Z",
                                         "code": {"rich_text": [{"plain_text": json.dumps(c)}]}})
        for i, body in enumerate(pics):
            self.files[f"https://files.notion/{i}"] = body
            self.kids[PAGE].append({"id": f"pic{i}", "type": "image", "created_time": f"2026-12-24T0{i}:00:00Z",
                                    "image": {"type": "file", "file": {"url": f"https://files.notion/{i}"}}})

    def get(self, url, timeout=None):
        return Resp(self.files[url]) if url not in self.down else Resp(code=503)

    def children(self, bid):
        return self.kids.get(bid, [])

    def query(self, db, body=None):
        if "rows" in self.down:
            raise A.NotionError("Notion didn't answer")
        return self.rows

    def req(self, method, path, json=None):
        self.log.append((method, path, json))
        bid = path.strip("/").split("/")[1] if path.count("/") > 1 else ""
        if method == "GET" and path == f"/blocks/{PAGE}":
            return {"id": PAGE, "type": "child_page"}
        if method == "GET" and path == f"/blocks/{PIC}":
            return self.kids[PAGE][0]
        if method == "GET" and path == f"/pages/{PAGE}":
            return {"id": PAGE, "properties": {}}
        if method == "GET":
            raise A.NotionError("Notion 404: no such block")
        if method == "PATCH" and path.startswith("/blocks/blk"):
            next(b for b in self.kids["adminpg"] if b["id"] == bid).update(json)
        if method == "POST" and path == "/pages":
            return {"id": "newrow"}
        return {"id": "x", "results": [{"id": "x"}]}


def row(title="Korean calligraphy practice", due="2026-12-24T23:59:00.000-06:00", created="2026-12-24T20:00:00.000Z", **kw):
    p = {"Name": {"title": [{"plain_text": title}]}, "Due": {"date": {"start": due}},
         "Status": {"select": {"name": "Open"}}, "Minutes": {"number": 150},
         "Category": {"select": {"name": "🧺 Life admin"}}, "App ID": {"rich_text": []}}
    p.update(kw)
    return {"id": ROW, "created_time": created, "properties": p}


def test_photo_from_a_notion_page_takes_the_newest():
    n = FakeNotion(pics=[b"old", b"new"])
    p = A.fetch_photo(n, f"https://www.notion.so/My-row-{PAGE}")
    assert p["sha256"] == hashlib.sha256(b"new").hexdigest() and PAGE in p["url"]
    assert A.fetch_photo(n, f"https://www.notion.so/My-row-{PAGE}#{PIC}")["sha256"] == hashlib.sha256(b"old").hexdigest()


@pytest.mark.parametrize("ref,why", [("https://example.com/cat.jpg", "Notion link"), (ROW, "can't open"), (PAGE, "no picture")])
def test_photo_problems_say_why(ref, why):
    c = dict(op="task_add", title="T", done=True, minutes=60, note=NOTE, photo=ref)
    A.resolve(FakeNotion(), "db", save(), [c])
    r = one(save(), **c)
    assert r["state"] == "rejected" and why in r["summary"], r


def test_outside_link_on_a_page_is_refused():
    n = FakeNotion(pics=[b"x"])
    n.kids[PAGE][0]["image"] = {"type": "external", "external": {"url": "https://evil.example/x.jpg"}}
    with pytest.raises(A.Rejected, match="uploaded into Notion"):
        A.fetch_photo(n, PAGE)


def test_photo_waits_when_notion_is_down():
    n = FakeNotion(pics=[b"x"], down=["https://files.notion/0"])
    c = dict(op="task_add", title="T", done=True, minutes=60, note=NOTE, photo=PAGE)
    A.resolve(n, "db", save(), [c])
    s = save()
    assert run(s, c) == [] and not s["tasks"]  # still queued, nothing changed


def outside(monkeypatch, n, s, now=NOW, **kw):
    import backups
    import notion_store as NS
    kept = []
    monkeypatch.setattr(A, "ensure_page", lambda n_, p: "adminpg")
    monkeypatch.setattr(backups, "snapshot", lambda *a: "bk")
    monkeypatch.setattr(NS, "save_json", lambda n_, p, d, budget=None: kept.append(copy.deepcopy(d)))
    rep = A.process_outside(n, "parent", {"tasks_db": "db", "save_page": "sv"}, s, now, TZ, "nagger", **kw)
    return rep, kept


def test_complete_works_on_a_row_the_app_never_saw(monkeypatch):
    s = save()
    n = FakeNotion(cmds=[dict(op="complete", task="Korean calligraphy practice", note=NOTE, id="k1")], rows=[row()])
    rep, kept = outside(monkeypatch, n, s, now=datetime(2026, 12, 25, 1, 0, tzinfo=TZ))  # past the row's own due time
    t = kept[0]["tasks"][0]
    assert rep["applied"][0]["state"] == "applied", rep
    assert t["sync_page"] == ROW and t["status"] == "done" and t["completed_at"].startswith("2026-12-24T21:00")
    assert not t.get("clutch") and t["earned"] == V.value("life", 150)["reward"]  # planned at 2 PM, done by 9: full pay
    assert not [x for x in n.log if x[:2] == ("POST", "/pages")]  # its own row is used, no second one
    assert kept[0]["rev"] == 5 + A.REV_JUMP


def test_new_task_from_outside_saves_with_its_row(monkeypatch):
    s = save()
    n = FakeNotion(cmds=[dict(op="task_add", title="Laundry", due="2026-12-27")])  # no id: typed in by hand
    rep, kept = outside(monkeypatch, n, s)
    assert kept[0]["tasks"][0]["sync_page"] == "newrow" and kept[0]["admin_done"] == ["blk0"]
    assert '"state": "applied"' in "".join(x["text"]["content"] for x in n.kids["adminpg"][0]["code"]["rich_text"])
    assert '"_' not in str(n.log)  # working notes on a command never reach the page


def test_an_open_tab_still_keeps_everyone_else_off_the_save(monkeypatch):
    s = save(saved_at=(NOW - timedelta(minutes=5)).isoformat())
    n = FakeNotion(cmds=[dict(op="task_add", title="Laundry", due="2026-12-27", id="q")])
    rep, kept = outside(monkeypatch, n, s)
    assert rep["waiting"] and not kept and not n.log and not s["tasks"]


def test_command_left_queued_when_notion_is_down(monkeypatch):
    n = FakeNotion(cmds=[dict(op="complete", task="calligraphy", note=NOTE, id="k1")], rows=[row()], down=["rows"])
    rep, kept = outside(monkeypatch, n, save())
    assert rep["left_queued"] == 1 and rep["applied"] == [] and not kept


def test_nagger_never_prints_titles():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nag.py")).read()
    line = src[src.index("title=admin queue"):][:400]
    assert "summary'" not in line
