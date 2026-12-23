"""⚡ The morning's one-tap qualifying pick (qpick.py) and its Pit Wall line.  python -m pytest tests/test_qpick.py"""
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily  # noqa: E402
import qpick as QP  # noqa: E402
from tzfix import TZ  # noqa: E402

NOW = datetime(2026, 12, 23, 9, 5, tzinfo=TZ)
SEED = os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")


def task(i, title, days, mins=60, cat="deep", **kw):
    return dict(id=i, title=title, status="open", minutes=mins, category=cat, reward=50, penalty=40,
                deadline=(NOW + timedelta(days=days)).replace(hour=23, minute=59).isoformat(), **kw)


def save(tasks=(), todos=(), draft=None):
    return {"tasks": list(tasks), "todos": list(todos), "draft": draft, "days": {}, "xp": 2456, "settings": {}}


def test_soonest_must_wins_and_pit_checks_never_do():
    s = save([task("a", "Inbox zero", 0, 10, "pit"), task("b", "GAC: Proposal", 5, goal_id="g"),
              task("c", "Write statement", 2, goal_id="g")])
    p = QP.pick(s, NOW)
    assert p["item"]["id"] == "c" and p["minutes"] == 60 and p["why"] == "due Fri Dec 25"


def test_past_due_and_safety_car_are_skipped():
    s = save([task("a", "🚨 Safety car", 1), task("b", "Old one", -1), task("c", "Real one", 3)])
    assert QP.pick(s, NOW)["item"]["id"] == "c"


def test_last_nights_plan_beats_the_ranking():
    s = save([task("a", "Write statement", 1, goal_id="g"), task("b", "GAC: Proposal", 5)],
             todos=[{"id": "t1", "title": "Honours paper session"}],
             draft={"date": "2026-12-23", "items": [["gac proposal 45m", 45, "deep", False]]})
    p = QP.pick(s, NOW)
    assert p["item"]["id"] == "b" and p["why"] == "your plan from last night"
    s["draft"]["items"][0][0] = "honours paper"
    assert QP.pick(s, NOW)["item"]["id"] == "t1"
    s["draft"]["date"] = "2026-12-22"  # a stale plan doesn't count
    assert QP.pick(s, NOW)["item"]["id"] == "a"


def test_a_plan_that_names_nothing_falls_back():
    s = save([task("a", "Write statement", 1)], draft={"date": "2026-12-23", "items": [["call mom", 10, "life", 0]]})
    assert QP.pick(s, NOW)["item"]["id"] == "a"


def test_already_blocked_today_is_not_offered_again():
    s = save([task("a", "Write statement", 1), task("b", "Proposal", 4)])
    s["days"]["2026-12-23"] = {"slices": [{"tid": "a", "min": 60}]}
    assert QP.pick(s, NOW)["item"]["id"] == "b"


def test_todo_when_no_tasks_and_none_when_empty():
    assert QP.pick(save(todos=[{"id": "t1", "title": "Hellamaid"}, {"id": "t2", "title": "x", "done": True}]),
                   NOW)["kind"] == "todo"
    assert QP.pick(save(), NOW) is None and QP.pit_wall_line(save(), NOW) == ""


def test_short_tasks_only_when_nothing_bigger():
    s = save([task("a", "Expense claim", 0, 20, "admin"), task("b", "Proposal", 6, 60)])
    assert QP.pick(s, NOW)["item"]["id"] == "b"
    s = save([task("a", "Expense claim", 0, 20, "admin")])
    assert QP.pick(s, NOW)["item"]["id"] == "a"


def test_matches():
    assert QP.matches("GAC proposal 60m", "GAC: Proposal")
    assert QP.matches("finish the ISB abstract", "ISB 2027 abstract (due Jan 12)")
    assert not QP.matches("gym", "GAC: Proposal")
    assert not QP.matches("", "x")


def test_sixty_minutes_always_qualifies():
    lvl_need = daily.min_mission_minutes({"xp": 10 ** 6})
    assert QP.BLOCK_MIN >= daily.FOCUS_QUALIFY_MIN and QP.BLOCK_MIN >= lvl_need


def test_pit_wall_shows_the_pick_until_qualified():
    from notion_store import dashboard_content
    s = save([task("c", "Write statement", 2, goal_id="g")])
    s.update(coins=100, streak=3, car={"condition": 90}, ledger=[], focus_log=[], daily_since="2026-12-01")
    txt = "".join(x["text"]["content"] for x in dashboard_content(s, TZ, now=NOW)["rich_text"])
    assert "🎯 Qualify pick: Write statement · 60 min (due Fri Dec 25)" in txt
    s["days"][daily.gday(s, NOW).isoformat()] = {"qualified": True}
    txt = "".join(x["text"]["content"] for x in dashboard_content(s, TZ, now=NOW)["rich_text"])
    assert "Qualify pick" not in txt


def test_real_save_gives_a_sensible_pick():
    if not os.path.exists(SEED):
        return
    s = json.load(open(SEED))
    at = datetime(2026, 12, 21, 9, 0, tzinfo=TZ)  # the backup is from Dec 21-22
    p = QP.pick(s, at)
    assert p and p["item"]["title"].startswith("GAC") and p["minutes"] == 60, p


def _run_app(plan=None, offset=3):
    import shutil  # noqa: F401
    import tempfile
    from streamlit.testing.v1 import AppTest
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp()
    seed = json.load(open(SEED))
    now_ = datetime.now(TZ).replace(hour=10, minute=0, second=0, microsecond=0)
    tpl = dict(next(t for t in seed["tasks"] if t.get("status") == "done" and "extensions" in t))
    for k in [k for k in tpl if k.startswith(("completed", "proof", "earned", "mission", "block", "slice"))]:
        tpl.pop(k)
    seed["tasks"] = [t for t in seed["tasks"] if t.get("status") != "open"]
    tpl.update(id="vet1", title="GAC Vetting", status="open", minutes=60, extensions=0, goal_id=None, category="deep",
               deadline=(now_.replace(hour=23, minute=55) + timedelta(days=offset)).isoformat(),
               created=now_.isoformat())
    seed["tasks"].append(tpl)
    seed["vacations"], seed["timer"], seed["days"] = [], None, {}
    seed["todos"] = [{"id": "td1", "title": "Honours paper session", "minutes": 45}]
    seed["draft"] = {"date": now_.date().isoformat(), "items": [[plan, 45, "deep", False]]} if plan else {}
    json.dump(seed, open(os.path.join(tmp, "state.json"), "w"))
    os.environ.update(DOD_DATA_DIR=tmp, DOD_TEST_CLOCK="10:00")
    for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE"):
        os.environ.pop(k, None)
    at = AppTest.from_file(os.path.join(root, "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at, tmp, now_.date()


def _btn(at, prefix):
    return next(b for b in at.button if b.key and b.key.startswith(prefix))


def test_app_quick_start_locks_in_and_starts_the_timer():
    import shutil
    at, tmp, today = _run_app()
    try:
        assert "GAC Vetting" in " ".join(m.value for m in at.markdown)
        _btn(at, "qx_now").click().run()
        assert not at.exception, at.exception
        s = json.load(open(os.path.join(tmp, "state.json")))
        e = s["days"][today.isoformat()]
        assert e.get("qualified") and [x["tid"] for x in e["slices"]] == ["vet1"] and e["slices"][0]["min"] == 60
        assert (s.get("timer") or {}).get("task_id") == "vet1"
        assert not any(b.key and b.key.startswith("qx_") for b in at.button)  # gone once qualified
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_app_quick_start_later_uses_last_nights_todo_plan():
    import shutil
    at, tmp, today = _run_app(plan="honours paper")
    try:
        _btn(at, "qx_later").click().run()
        assert not at.exception, at.exception
        s = json.load(open(os.path.join(tmp, "state.json")))
        e = s["days"][today.isoformat()]
        t = next(t for t in s["tasks"] if t["id"] == e["slices"][0]["tid"])
        assert e.get("qualified") and t["title"] == "Honours paper session" and t.get("todo_block")
        assert not s.get("timer") and not s.get("draft") and e.get("start_at") == "10:30"
        assert not any(d["id"] == "td1" for d in s.get("todos", []))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_block_picked_in_the_journal_wins():
    s = save([task("a", "Write statement", 1, goal_id="g"), task("b", "GAC: Proposal", 5)],
             todos=[{"id": "t1", "title": "Honours paper session"}])
    s["plan_next"] = {"date": "2026-12-23", "kind": "todo", "id": "t1"}
    p = QP.pick(s, NOW)
    assert p["item"]["id"] == "t1" and p["why"] == "your plan from last night"
    s["plan_next"] = {"date": "2026-12-23", "kind": "task", "id": "gone"}  # finished since: fall back
    assert QP.pick(s, NOW)["item"]["id"] == "a"
    opts = QP.plan_options(s, NOW)
    assert opts[0][:2] == ("task", "a") and ("todo", "t1", "📝 Honours paper session") in opts


def test_app_journal_picks_tomorrows_block():
    import shutil
    import journal as J
    orig = os.environ.update

    def at_night(**kw):
        orig(**dict(kw, DOD_TEST_CLOCK="21:00"))
    os.environ.update = at_night
    try:
        at, tmp, today = _run_app()
    finally:
        os.environ.update = orig
    try:
        sb = next(s for s in at.selectbox if s.key == "cd_plan")
        sb.select(sb.options[0])
        at.button_group(key="cd_mood").set_value(list(J.MOODS)[2])
        at.button_group(key="cd_energy").set_value(list(J.ENERGY)[2])
        next(b for b in at.button if "Save the day" in (b.label or "")).click().run()
        assert not at.exception, at.exception
        s = json.load(open(os.path.join(tmp, "state.json")))
        assert s["plan_next"] == {"date": (today + timedelta(days=1)).isoformat(), "kind": "task", "id": "vet1"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
