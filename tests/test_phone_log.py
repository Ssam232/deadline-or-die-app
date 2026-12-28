"""📲 Dailies that fill up: logged from a notification's button, a Home Screen shortcut or chat, counted once, on the
right day, and never paying, charging or pinging any differently than a tap in the app."""
import copy
import json
import os
import sys
from datetime import date, datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import admin as A  # noqa: E402
import alarms as AL  # noqa: E402
import daily  # noqa: E402
import dailies as DL  # noqa: E402
import phone_log as PL  # noqa: E402
import vessels as VS  # noqa: E402
from tzfix import TZ  # noqa: E402

W, P = "b1cb237f", "55569ec6"
D = date(2027, 1, 12)  # a Tuesday


def at(h, m=0, d=D):
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ)


def game(**kw):
    s = {"coins": 100, "xp": 10, "ledger": [], "tasks": [], "settings": {}, "days": {}, "crew": [],
         "habits_settled": (D - timedelta(days=1)).isoformat(), "habit_log": {}, "habit_claims": [],
         "habits": [{"id": P, "name": "🕌 Prayers", "target": 5, "days": list(range(7)), "start": "2026-10-28", "end": None,
                     "streak": 2, "best": 11},
                    {"id": W, "name": "💧 Drink water (glasses)", "target": 8, "days": list(range(7)), "start": "2026-10-28",
                     "end": None, "streak": 3, "best": 16, "remind": "spread"}]}
    s.update(kw)
    return s


def tap(body, when, mid):
    return PL.parse({"id": mid, "time": int(when.timestamp()), "event": "message", "message": body})


def bank(s, delta, why):
    s["coins"] += delta


# ─────────────── the lines ───────────────
def test_lines_round_trip():
    t = tap(PL.line(W, "+1", D, "r0900"), at(9), "a")
    assert (t["hid"], t["set"], t["n"], t["d"], t["key"]) == (W, False, 1, "2027-01-12", "r0900")
    assert tap(PL.line(W, "=8", D, "dl20"), at(20), "b")["set"]
    u = tap("log b1cb237f +1", at(9), "c")
    assert u["d"] is None and u["key"] is None


@pytest.mark.parametrize("bad", ["", "snooze dod123 Task", "log b1cb237f", "log b1cb237f -3", "log b1cb237f +1 tomorrow x",
                                 "log b1cb237f +1 2027-13-40 r1", "log ../../x +1", "log b1cb237f +100", "log b1cb237f +1; rm"])
def test_anything_else_is_ignored(bad):
    assert tap(bad, at(9), "a") is None


def test_no_login_key_or_password_in_a_tap():
    s, sent = game(), []

    class R:
        status_code = 200
    import requests
    old, requests.post = requests.post, lambda url, json=None, timeout=0: (sent.append(json), R())[1]
    try:
        AL.send("topic", [a for a in AL.plan(s, at(8)) if a["wanted"]], [], "https://app.example/?k=SECRETKEY", "https://n")
    finally:
        requests.post = old
    logs = [a for b in sent for a in b.get("actions", []) if a.get("body", "").startswith("log ")]
    assert logs and all("SECRETKEY" not in json.dumps(a) and a["url"] == "https://n/topic-ack" for a in logs)
    assert all(len(b.get("actions", [])) <= 3 for b in sent)
    assert "SECRETKEY" not in PL.shortcut_url("topic", s["habits"][1])


# ─────────────── counting ───────────────
def test_each_push_counts_once_and_shortcuts_every_time():
    s = game()
    taps = [tap(PL.line(W, "+1", D, "r0900"), at(9, 5), "a"), tap(PL.line(W, "+1", D, "r0900"), at(9, 6), "a2"),
            tap(PL.line(W, "+1", D, "r1043"), at(10, 50), "b"), tap("log b1cb237f +1", at(11), "c"), tap("log b1cb237f +1", at(11), "d")]
    r = PL.apply(s, taps, at(12))
    assert DL.count(s, W, D) == 4 and r["new"] == 4
    assert PL.apply(s, taps, at(12, 5))["new"] == 0 and DL.count(s, W, D) == 4  # read again: nothing twice
    assert s["coins"] == 100 and s["xp"] == 10 and s["habit_claims"] == [] and s["habits"][1]["streak"] == 3


def test_all_done_button_fills_up_and_never_lowers():
    s = game(habit_log={D.isoformat(): {W: 5}})
    PL.apply(s, [tap(PL.line(W, "=8", D, "dl22"), at(22, 31), "a")], at(22, 40))
    assert DL.count(s, W, D) == 8
    s = game(habit_log={D.isoformat(): {W: 9}})
    PL.apply(s, [tap(PL.line(W, "=8", D, "dl22"), at(22, 31), "a")], at(22, 40))
    assert DL.count(s, W, D) == 9


def test_opened_next_morning_the_tap_still_beats_the_penalty():
    t = [tap(PL.line(W, "=8", D, "dl22"), at(22, 45), "a"), tap(PL.line(P, "=5", D, "dl22"), at(22, 46), "b")]
    morning = at(9, 0, D + timedelta(days=1))
    s = game()
    PL.apply(s, t, morning)
    DL.settle(s, morning.date(), bank, lambda *_: False)
    assert s["coins"] == 100 + 6 + 5 and [h["streak"] for h in s["habits"]] == [3, 4]
    s = game()  # without the taps: charged, as always
    DL.settle(s, morning.date(), bank, lambda *_: False)
    assert s["coins"] == 100 - 45 and [h["streak"] for h in s["habits"]] == [0, 0]


def test_after_midnight_goes_to_the_night_before_until_3():
    s, nx = game(), D + timedelta(days=1)
    PL.apply(s, [tap("log b1cb237f +1", at(1, 30, nx), "a"), tap("log b1cb237f +1", at(3, 30, nx), "b")], at(4, 0, nx))
    assert DL.count(s, W, D) == 1 and DL.count(s, W, nx) == 1


def test_a_closed_day_stays_closed():
    s, nx = game(habits_settled=D.isoformat()), D + timedelta(days=1)
    r = PL.apply(s, [tap(PL.line(W, "=8", D, "dl22"), at(9, 0, nx), "a")], at(9, 5, nx))
    assert r["late"] and DL.count(s, W, D) == 0 and "didn't count" in PL.summary(r, nx)
    s = game()  # not settled yet, but tapped after 3 AM: also too late
    assert PL.apply(s, [tap(PL.line(W, "=8", D, "dl22"), at(3, 30, nx), "a")], at(4, 0, nx))["late"]


def test_unknown_removed_or_future_dailies_change_nothing():
    s = game()
    s["habits"][1]["end"] = "2027-01-10"
    before = copy.deepcopy(s["habit_log"])
    PL.apply(s, [tap("log aaaaaaaa +1", at(9), "a"), tap("log b1cb237f +1", at(9), "b"),
                 tap(PL.line(P, "+1", D + timedelta(days=3), "x"), at(9), "c")], at(12))
    assert s["habit_log"] == before


def test_prayer_on_time_earns_its_crate_late_does_not():
    s = game()
    noon = next(w for w in __import__("prayers").windows(D, TZ) if w["name"] == "Dhuhr")
    s["habit_log"] = {D.isoformat(): {P: 1}}
    PL.apply(s, [tap(PL.line(P, "+1", D, "pr-Dhuhr"), noon["start"] + timedelta(minutes=5), "a")], at(20))
    assert [c["why"] for c in s["crates"]] == ["🕌 Dhuhr on time"] and DL.count(s, P, D) == 2
    s = game(habit_log={D.isoformat(): {P: 1}})
    PL.apply(s, [tap(PL.line(P, "+1", D, "pr-Dhuhr"), noon["end"] + timedelta(minutes=5), "a")], at(20))
    assert not s.get("crates") and DL.count(s, P, D) == 2


def test_taps_are_forgotten_only_well_after_ntfy_forgets_them():
    s = game()
    PL.apply(s, [tap("log b1cb237f +1", at(9), "a")], at(9, 1))
    PL.apply(s, [tap("log b1cb237f +1", at(9, 0, D + timedelta(days=1)), "b")], at(9, 1, D + timedelta(days=1)))
    assert set(s["phone_taps"]) == {"a", "b"}
    PL.apply(s, [tap("log b1cb237f +1", at(9, 0, D + timedelta(days=6)), "c")], at(9, 1, D + timedelta(days=6)))
    assert set(s["phone_taps"]) == {"c"}


# ─────────────── pushes: same times, same number, now with a button ───────────────
def test_the_same_pushes_as_before_no_extra_ones():
    s = game()
    w = [a for a in AL.plan(s, at(0, 5)) if a["wanted"] and a["at"].date() == D]
    assert sum(a["k"] == "rem" for a in w) == 8 and sum(a["k"] == "dl" for a in w) == 2 and sum(a["k"] == "pr" for a in w) == 25
    assert all(a["log"] for a in w if a["k"] in ("rem", "dl", "pr")) and not any(a["log"] for a in w if a["k"] not in ("rem", "dl", "pr"))


def test_vacation_stays_quiet():
    s = game(vacations=[{"start": D.isoformat(), "end": (D + timedelta(days=2)).isoformat(), "booked": "2027-01-10", "kind": "vacation"}])
    kinds = {a["k"] for a in AL.plan(s, at(0, 5)) if a["wanted"]}
    assert "rem" not in kinds and "dl" not in kinds
    PL.apply(s, [tap("log b1cb237f +1", at(9), "a")], at(9, 1))  # a tap still counts, a miss still costs nothing
    DL.settle(s, D + timedelta(days=1), bank, daily.is_rest)
    assert s["coins"] == 100 and s["habits"][1]["streak"] == 3


def test_what_you_logged_stops_buzzing_and_the_save_is_untouched():
    s, noon = game(habit_log={D.isoformat(): {P: 1}}), at(13)
    before = json.dumps(s, sort_keys=True)
    gone = PL.quieted(s, [tap(PL.line(P, "+1", D, "pr-Dhuhr"), noon, "a"), tap(PL.line(W, "=8", D, "dl20"), noon, "b")], noon)
    assert {(a["k"], a["title"].split()[1]) for a in gone if a["k"] == "pr"} == {("pr", "Dhuhr")}
    assert sum(a["k"] == "rem" for a in gone) == 5 and not [a for a in gone if a["at"].date() != D]
    assert json.dumps(s, sort_keys=True) == before
    assert PL.quieted(s, [], noon) == []


# ─────────────── the Admin page ───────────────
def run(s, cmd, when, **kw):
    return A.apply_batch(s, [dict(cmd, id=cmd.get("id", "c1"), _created=when.isoformat())], when, TZ, "test", **kw)[0]


def test_the_nagger_files_taps_and_they_count_once_wherever_they_land():
    s, t = game(), [tap(PL.line(W, "+1", D, "r0900"), at(9), "a"), tap("log b1cb237f +1", at(10), "b")]
    c = PL.command(t)
    assert c == PL.command(list(reversed(t))) | {"taps": t}
    r = run(s, c, at(14))
    assert r["state"] == "applied" and r["phone"] and DL.count(s, W, D) == 2 and s["admin_log"] == []
    s2 = game()
    PL.apply(s2, t, at(12))  # the app got there first
    assert run(s2, c, at(14))["state"] == "rejected" and DL.count(s2, W, D) == 2


def test_logging_from_chat():
    s = game()
    assert "2/8" in run(s, {"op": "daily_log", "daily": "water", "add": 2}, at(12))["summary"]
    assert run(s, {"op": "daily_log", "daily": W, "set": 8, "id": "c2"}, at(13))["state"] == "applied"
    DL.claim(s, W, D, bank)
    r = run(s, {"op": "daily_log", "daily": "water", "set": 6, "id": "c3"}, at(14))
    assert "claim undone" in r["summary"] and s["coins"] == 100 and s["habits"][1]["streak"] == 3
    assert "already closed" in run(s, {"op": "daily_log", "daily": "water", "date": "2027-01-10", "id": "c4"}, at(15))["summary"]
    assert run(s, {"op": "daily_log", "daily": "gym", "id": "c5"}, at(15))["state"] == "rejected"
    # asked at 11 PM, applied the next morning before the day is settled: it's still that evening's
    nx = at(9, 0, D + timedelta(days=1))
    s = game()
    A.apply_batch(s, [{"op": "daily_log", "daily": "water", "set": 8, "id": "e", "_created": at(23).isoformat()}], nx, TZ, "app", early=True)
    assert DL.count(s, W, D) == 8


def test_file_taps(monkeypatch):
    s, posted = game(), []
    taps = [tap("log b1cb237f +1", at(9), "a"), tap("log b1cb237f +1", at(10), "b")]
    monkeypatch.setattr(PL, "read", lambda topic: taps)
    monkeypatch.setattr(A, "ensure_page", lambda n, p: "pg")
    monkeypatch.setattr(A, "enqueue", lambda n, pg, cmds, by, now: posted.append(cmds))
    monkeypatch.setattr(A, "read_page", lambda n, pg: {"commands": [{"op": "daily_log", "state": "queued", "taps": [taps[0]]}]})
    assert A.file_taps(None, "p", s, "t", at(12)) == 1 and [t["id"] for t in posted[0][0]["taps"]] == ["b"]
    PL.apply(s, taps, at(12))
    assert A.file_taps(None, "p", s, "t", at(12)) == 0 and len(posted) == 1


def test_phone_blocks_dont_push_the_audit_log_off_the_page():
    calls = []

    class N:
        def req(self, m, p, **k):
            calls.append(p)
    cmds = [{"op": "daily_log", "taps": [{}], "state": "applied", "block": f"t{i}"} for i in range(20)] \
        + [{"op": "coins", "state": "applied", "block": f"c{i}"} for i in range(A.KEEP_LOG)]
    assert A.prune(N(), {"commands": cmds}) == 20 - A.KEEP_TAPS and all("/blocks/t" in c for c in calls)


# ─────────────── the drawings ───────────────
def test_water_gets_a_cup_the_rest_a_ring():
    s = game()
    assert "cup" in VS.draw(s["habits"][1], 3) and "ring" in VS.draw(s["habits"][0], 3)
    assert VS.is_water({"name": "Hydrate"}) and not VS.is_water({"name": "🚶 10k steps"})


@pytest.mark.parametrize("target", [1, 5, 8, 20])
def test_drawings_say_where_you_are(target):
    for f in (VS.cup, VS.ring):
        for n in (0, 1, target, target + 2):
            svg = f("x", n, target, 0)
            assert f"aria-label='{n} of {target}'" in svg and ("dlv-tick" in svg) == (n >= target)
            __import__("xml.dom.minidom").dom.minidom.parseString(svg)


# ─────────────── the real app: opened the morning after, taps go in before the day is charged ───────────────
SEED = os.environ.get("DOD_SEED", "/mnt/project-files/dod-qualifying/save-backup-rev2181.json")


@pytest.mark.skipif(not os.path.exists(SEED), reason="needs a save to load")
@pytest.mark.parametrize("tapped", [True, False])
def test_the_app_counts_last_nights_taps_before_charging(tmp_path, monkeypatch, tapped):
    pytest.importorskip("streamlit")
    import requests
    from streamlit.testing.v1 import AppTest
    today = datetime.now(TZ).date()
    y = today - timedelta(days=1)
    s = json.load(open(SEED))
    s.update(vacations=[], commitments=[], habits_settled=(y - timedelta(days=1)).isoformat(), habit_log={y.isoformat(): {W: 3, P: 5}},
             daily_since=today.isoformat(), alarms={})
    s["tasks"] = [t for t in s["tasks"] if t["status"] != "open"]
    s["habits"] = [h for h in s["habits"] if h["id"] in (W, P)]
    json.dump(s, open(tmp_path / "state.json", "w"))
    late = datetime(y.year, y.month, y.day, 22, 45, tzinfo=TZ)

    class R:
        status_code, text = 200, json.dumps({"id": "z1", "time": int(late.timestamp()), "event": "message",
                                              "message": PL.line(W, "=8", y, "dl22")}) if tapped else ""

        def raise_for_status(self):
            pass

        def json(self):
            return {}

    def net(self, method, url, **kw):
        if "ntfy.test" not in str(url):
            raise requests.ConnectionError("offline test")
        return R()
    monkeypatch.setattr(requests.Session, "request", net)
    for k, v in dict(DOD_DATA_DIR=str(tmp_path), DOD_TEST_CLOCK="09:30", NTFY_TOPIC="t").items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("NOTION_TOKEN", raising=False)
    import notify
    for m in (PL, AL, notify):
        monkeypatch.setattr(m, "SERVER", "https://ntfy.test")
    monkeypatch.setattr(PL.read, "__defaults__", ("https://ntfy.test", 8))
    sys.__dict__.pop("_dod_latest", None)
    sys._dod_phone_watch = "off"
    at_ = AppTest.from_file(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py"), default_timeout=120)
    at_.run()
    sys._dod_phone_watch = "off"  # its watcher thread stops at its next look
    assert not at_.exception, at_.exception
    out = json.load(open(tmp_path / "state.json"))
    assert out["habit_log"][y.isoformat()][W] == (8 if tapped else 3)
    why = [e["reason"] for e in out["ledger"][:8]]
    assert any(r.startswith("🔁 Missed daily: 💧") for r in why) != tapped, why
