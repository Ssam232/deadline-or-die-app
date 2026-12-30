"""📱 The Home Screen widget: what its feed says, what it never says, and that the script draws every state."""
import copy
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import widget_feed as WF  # noqa: E402
from tzfix import TZ  # noqa: E402

TOPIC = "dod-secret-topic"
MON = datetime(2027, 1, 4, 9, 0, tzinfo=TZ)  # a race day, qualifying open till 11


def task(i, due, **kw):
    return {"id": f"t{i}", "title": f"Task {i}", "deadline": due.isoformat(), "status": "open", "reward": 40, "penalty": 30,
            "minutes": 60, "consequence": "SECRET consequence", **kw}


def game(**kw):
    s = {"coins": 3392, "xp": 4000, "streak": 6, "day_streak": 12, "tasks": [], "days": {}, "vacations": [],
         "settings": {"qualify_by": 11, "escalate_email": "SECRET@mail"}, "goals": [{"id": "g", "title": "SECRET goal"}],
         "journal": {"2027-01-03": {"pm": {"win": "SECRET win"}}}, "penalty_box": [{"consequence": "SECRET box", "task": "x"}],
         "car": {"model": "tlx_aspec", "color": "#1c4fd8", "condition": 82, "name": "SECRET car name", "number": 28}}
    s.update(kw)
    return s


# ─────────────── the address ───────────────
def test_the_address_never_gives_the_secret_topic_away():
    a = WF.feed_topic(TOPIC)
    assert a == WF.feed_topic(TOPIC) != WF.feed_topic(TOPIC + "x")
    assert TOPIC not in a and len(a) <= 64 and a.replace("-", "").isalnum()
    src = WF.script(TOPIC, "https://x.streamlit.app/?k=LOGINKEY")
    assert a in src and TOPIC not in src and "LOGINKEY" not in src and "?k=" not in src
    assert WF.feed_topic(None) is None and WF.feed_topic("") is None


def test_the_copy_in_the_public_repo_has_no_address():
    src = WF.SCRIPT.read_text()
    assert 'const FEED = "";' in src and 'const APP = "";' in src and "dodw-" not in src


# ─────────────── what it says ───────────────
def test_only_the_summary_and_nothing_else():
    s = game(tasks=[task(i, MON + timedelta(days=i), proof={"text": "SECRET proof"}) for i in range(1, 8)])
    before = copy.deepcopy(s)
    f = WF.build(s, MON)
    assert s == before  # reads, never writes
    assert set(f) == {"v", "at", "coins", "streak", "day_streak", "level", "mission", "days", "next", "car"}
    assert "SECRET" not in WF.encode(f).decode()
    assert [set(x) for x in f["next"]] == [{"t", "d"}] * WF.NEXT and set(f["car"]) == {"pc", "paint", "art"}
    assert (f["coins"], f["day_streak"], f["level"]) == (3392, 12, 9)


def test_every_car_fits_in_one_ntfy_message():
    long = [task(i, MON + timedelta(days=i), title="Écriture 🏁 " * 20) for i in range(1, 8)]
    bodies = WF._bodies()
    assert len(bodies) > 30
    for m in bodies:
        f = WF.build(game(tasks=long, car={"model": m, "color": "#e63946", "condition": 100}), MON)
        assert "art" in f["car"] and len(WF.encode(f)) <= WF.MAX_BYTES


def test_days_ahead_and_vacation():
    s = game(vacations=[{"start": "2026-12-25", "end": "2027-01-03", "kind": "vacation"}],
             tasks=[task(1, datetime(2027, 1, 2, 12, tzinfo=TZ)), task(2, datetime(2027, 1, 4, 18, tzinfo=TZ)),
                    task(3, datetime(2027, 1, 4, 18, tzinfo=TZ), todo_block=True)])
    f = WF.build(s, datetime(2026, 12, 30, 5, tzinfo=TZ))
    assert [d["k"] for d in f["days"]] == ["away"] * 5
    assert f["back"] == datetime(2027, 1, 4, tzinfo=TZ).timestamp()
    assert [x["t"] for x in f["next"]] == ["Task 2", "Task 1"]  # due inside the vacation = end of the first day back
    assert f["next"][1]["d"] == datetime(2027, 1, 4, 23, 59, tzinfo=TZ).timestamp()
    f = WF.build(s, datetime(2027, 1, 3, 12, tzinfo=TZ))
    assert [d["k"] for d in f["days"]] == ["away", "race", "race", "race", "race"]
    assert f["days"][1]["c"] == datetime(2027, 1, 4, 11, tzinfo=TZ).timestamp()
    assert [d["k"] for d in WF.build(game(), datetime(2027, 1, 8, 9, tzinfo=TZ))["days"]] == ["race", "free", "free", "race", "race"]


def test_qualified_shows():
    s = game(days={"2027-01-04": {"qualified": True}}, tasks=[task(1, MON, status="done", mission_day="2027-01-04"),
                                                              task(2, MON + timedelta(hours=9), mission_day="2027-01-04")])
    f = WF.build(s, MON)
    assert f["days"][0]["q"] == 1 and f["days"][1]["q"] == 0 and f["mission"] == [1, 2]


# ─────────────── how often it's sent ───────────────
class Bench:
    def __init__(self):
        self.t, self.sent, self.timers, self.ok = 1_800_000_000.0, [], [], True
        self.s = WF.Sender(post=self.post, clock=lambda: self.t, timer=self.timer)

    def post(self, base, feed):
        self.sent.append(feed)
        return self.ok

    def timer(self, delay, fn):
        self.timers.append((self.t + delay, fn))
        return type("T", (), {"start": lambda s: None})()

    def run(self):
        while self.timers:
            at, fn = self.timers.pop(0)
            self.t = max(self.t, at)
            fn()

    def save(self, coins):
        self.s.offer(TOPIC, lambda: {"at": self.t, "coins": coins})


def test_a_burst_is_one_message_with_the_newest_numbers():
    b = Bench()
    for c in range(5):
        b.save(c)
    b.run()
    assert [f["coins"] for f in b.sent] == [4]
    b.save(4)
    b.run()
    assert len(b.sent) == 1  # nothing new, nothing sent
    t0 = b.sent[-1]["at"]
    b.save(9)
    b.run()
    assert len(b.sent) == 2 and b.t - t0 >= b.s.MIN_GAP
    b.t += b.s.REFRESH + 1  # same numbers, but ntfy forgets after 12 h: kept fresh
    b.save(9)
    b.run()
    assert len(b.sent) == 3


def test_a_failed_send_is_retried_and_the_day_is_capped():
    b = Bench()
    b.ok = False
    b.save(1)
    b.run()
    b.ok = True
    b.save(1)
    b.run()
    assert len(b.sent) == 2
    for c in range(200):
        b.save(100 + c)
        b.run()
    assert b.s.A_DAY <= len(b.sent) <= 2 * b.s.A_DAY + 2  # (200 changes 45 s apart can cross one midnight)


def test_no_topic_no_feed_and_a_broken_summary_is_silent():
    b = Bench()
    b.s.offer(None, lambda: 1 / 0)
    assert not b.timers
    b.s.offer(TOPIC, lambda: 1 / 0)
    b.run()
    b.save(1)
    b.run()
    assert len(b.sent) == 1
    assert WF.publish(TOPIC, {"tasks": "nonsense"}, MON) is False


# ─────────────── the script itself ───────────────
def show(feed, now, family="medium", offline=False, cached=None, topic=TOPIC):
    line = json.dumps({"id": "x", "event": "message", "message": WF.encode(feed).decode()}) + "\n" if feed else ""
    r = subprocess.run(["node", os.path.join(ROOT, "tests", "widget_harness.mjs")], capture_output=True, text=True, timeout=30,
                       env={**os.environ, "TZ": "Etc/GMT+6"},  # Alberta's clock, whatever the tz data here says
                       input=json.dumps({"src": WF.script(topic, "https://x.streamlit.app"), "family": family,
                                         "now": now.timestamp(), "reply": None if offline else line, "cached": cached}))
    assert r.returncode == 0, r.stderr[-1500:]
    out = json.loads(r.stdout)
    assert out["done"] and out["shown"]
    out["texts"] = [x for x in _texts(out["shown"])]
    out["bg"] = out["shown"]["backgroundGradient"]["colors"][0]["hex"]
    return out


def _texts(n):
    if n["type"] == "text":
        yield n["text"]
    if n["type"] == "date":
        yield f"@{n['date']:.0f}"
    for k in n.get("kids", []):
        yield from _texts(k)


needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node isn't installed")
ORANGE, RED, GREEN, BLUE, TEAL, GREY = "#c2410c", "#dc2626", "#15803d", "#2563eb", "#0e7490", "#4b5563"


@needs_node
@pytest.mark.parametrize("family", ["small", "medium", "large", None])
def test_not_qualified_counts_down(family):
    f = WF.build(game(tasks=[task(1, MON + timedelta(days=2))]), MON)
    o = show(f, MON, family)
    cut = MON.replace(hour=11)
    assert o["bg"] == ORANGE and "NOT QUALIFIED" in o["texts"] and f"@{cut.timestamp():.0f}" in o["texts"]
    assert "Lock in by 11 AM" in o["texts"] and "Task 1" in o["texts"] and "🪙 3392" in o["texts"]
    assert o["requests"] == [WF.feed_url(TOPIC)] and o["shown"]["url"] == "https://x.streamlit.app?to=mission"


@needs_node
def test_the_day_moves_on_without_a_new_feed():
    s = game(days={"2027-01-04": {"qualified": True}}, tasks=[task(1, MON + timedelta(days=9))])
    f = WF.build(s, MON)
    assert (o := show(f, MON))["bg"] == GREEN and "Qualified" in o["texts"]
    tue = MON + timedelta(days=1)
    assert (o := show(f, tue))["bg"] == ORANGE and "NOT QUALIFIED" in o["texts"]
    assert show(f, tue.replace(hour=10, minute=20))["bg"] == RED
    assert "SAFETY CAR IS OUT" in show(f, tue.replace(hour=13))["texts"]
    assert "Free practice" in show(WF.build(game(), MON + timedelta(days=4)), MON + timedelta(days=5))["texts"]
    o = show(f, MON + timedelta(days=6))  # past what the feed covers: says so instead of guessing
    assert o["bg"] == GREY and "Open the app" in o["texts"]


@needs_node
def test_red_zone_and_vacation():
    s = game(days={"2027-01-04": {"qualified": True}}, tasks=[task(1, MON + timedelta(minutes=90)), task(2, MON + timedelta(hours=9))])
    o = show(WF.build(s, MON), MON)
    assert o["bg"] == RED and o["texts"][:3] == ["RED ZONE", f"@{(MON + timedelta(minutes=90)).timestamp():.0f}", "Task 1"]
    assert "Task 2" in o["texts"] and "9h 0m" in o["texts"]
    s = game(vacations=[{"start": "2026-12-25", "end": "2027-01-03", "kind": "vacation"}])
    wed = datetime(2026, 12, 30, 5, tzinfo=TZ)
    o = show(WF.build(s, wed), wed)
    assert o["bg"] == TEAL and "Vacation" in o["texts"] and "Back on the grid Mon" in o["texts"]


@needs_node
def test_offline_uses_its_own_copy():
    f = WF.build(game(), MON)
    assert "Qualifying" not in show(None, MON, offline=True)["texts"] and show(None, MON, offline=True)["bg"] == GREY
    o = show(None, MON + timedelta(minutes=30), offline=True, cached=WF.encode(f).decode())
    assert o["bg"] == ORANGE and "🪙 3392" in o["texts"]
    assert "NOT QUALIFIED" in show(None, MON, cached=WF.encode(f).decode())["texts"]  # ntfy has forgotten it
    assert "Not set up" in show(None, MON, topic=None)["texts"]


@needs_node
def test_every_car_draws():
    for m in list(WF._bodies())[::6]:
        f = WF.build(game(car={"model": m, "color": "#101114", "condition": 100}), MON)
        assert "<ellipse" in json.dumps(show(f, MON)["shown"])
