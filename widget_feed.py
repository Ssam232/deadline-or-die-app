"""
📱 The Home Screen widget's feed: a small read-only summary of the game, so it shows without opening the app.

What's in it (and nothing else): coins, streaks, level, the car (condition, paint, outline), whether today is qualified
and the next few deadlines (title + time). Never the save, the journal, proof, consequences, goals or any key.

Where it goes: one ntfy topic of its own. Its name is an HMAC of NTFY_TOPIC, so
  • the app and the nagger can both work it out with the secret they already have (nothing new to store), and
  • the widget only ever holds this read-only-summary address. It can't be turned back into NTFY_TOPIC, whose pushes
    carry the login key in their links. (`-lock` and `-ack` are NTFY_TOPIC plus a suffix, so those names can't go on a
    widget.)
Keep the address private all the same: anyone who has it can read the summary.

Who sends it: the app shortly after something changes, the nagger on every run, the Admin workflow after a change.
ntfy keeps a message for 12 hours; the widget keeps its own copy of the last one it saw.

The countdowns tick on the phone, and the feed says what the next days look like (race day, weekend, vacation), so the
widget goes from "qualified" to "not qualified" at the turn of the day on its own, without a fresh feed.

No Streamlit imports: shared by app.py, nag.py and admin.py.
"""
from __future__ import annotations

import ast
import hashlib
import hmac
import json
import threading
import time
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import daily
from notify import SERVER

VERSION = 1
DAYS_AHEAD = 5          # today + 4: covers a weekend with a nagger that's having a slow one
NEXT = 4                # deadlines listed
TITLE_MAX = 60
MAX_BYTES = 3800        # ntfy turns a message over 4,096 bytes into an attachment
SCRIPT = Path(__file__).parent / "widget" / "dod_widget.js"


# ─────────────── the address ───────────────
def feed_topic(base: str | None) -> str | None:
    """The feed's own topic: one-way from the secret one."""
    if not base:
        return None
    return "dodw-" + hmac.new(base.encode(), b"deadline-or-die home screen widget v1", hashlib.sha256).hexdigest()[:40]


def feed_url(base: str | None, server: str = SERVER) -> str | None:
    t = feed_topic(base)
    return f"{server.rstrip('/')}/{t}/json?poll=1&since=latest" if t else None


def script(base: str | None, app_url: str | None) -> str:
    """The Scriptable script with this app's feed address filled in. The app link in it never carries the login key."""
    src = SCRIPT.read_text(encoding="utf-8")
    return (src.replace('const FEED = "";', f"const FEED = {json.dumps(feed_url(base) or '')};", 1)
            .replace('const APP = "";', f"const APP = {json.dumps((app_url or '').split('?')[0])};", 1))


# ─────────────── the summary ───────────────
@lru_cache(maxsize=1)
def _bodies() -> dict:
    """Car model → body shape, read from the one list in app.py (which the nagger can't import)."""
    try:
        tree = ast.parse((Path(__file__).parent / "app.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "CARS":
                return {c["id"]: c["body"] for c in ast.literal_eval(node.value)}
    except (OSError, SyntaxError, ValueError, KeyError):
        pass
    return {}


def _cm(pts) -> list[int]:
    return [round(v * 100) for p in pts for v in p[:2]]


def car_art(model: str | None) -> dict | None:
    """The car's side outline in centimetres from its front bumper: enough for the widget to draw it."""
    import carart
    p = carart.PROFILES.get(_bodies().get(model or "civic_si", ""))
    if not p:
        return None
    return {"o": _cm(p["OUT"]), "k": [i for i, q in enumerate(p["OUT"]) if len(q) > 2], "g": _cm(p["DLO"]),
            "w": _cm([(p["FO"], p["WB"]), (p["TD"], p["SILL"]), (p["L"], p["H"])])}


def _epoch(d: datetime) -> int:
    return int(d.timestamp())


def _due(save: dict, t: dict, now: datetime) -> datetime:
    """When a task is really due: one that falls inside a vacation waits for the end of the first day back."""
    dl = datetime.fromisoformat(t["deadline"].replace("Z", "+00:00"))
    dl = dl if dl.tzinfo else dl.replace(tzinfo=now.tzinfo)
    d = daily.gday(save, dl.astimezone(now.tzinfo))
    if not daily.on_vacation(save, d):
        return dl
    while daily.on_vacation(save, d):
        d += timedelta(days=1)
    return daily.day_close(save, d, now.tzinfo)


def _days(save: dict, now: datetime) -> list[dict]:
    """Today and the next few days: when each starts, what kind it is, and when qualifying closes.
    kind: race (qualify or pay) · free (weekend or holiday, optional) · rest (pit stop, bailout) · away (vacation)."""
    out, today = [], daily.gday(save, now)
    for i in range(DAYS_AHEAD):
        d = today + timedelta(days=i)
        kind = ("away" if daily.on_vacation(save, d) else "rest" if daily.is_rest(save, d)
                else "free" if daily.qualify_optional(d, save) else "race")
        out.append({"s": _epoch(daily.day_close(save, d - timedelta(days=1), now.tzinfo)) + 60, "k": kind,
                    "c": _epoch(daily.qualify_deadline(save, d, now.tzinfo)),
                    "q": int(daily.qualified(save, d))})
    return out


def build(save: dict, now: datetime) -> dict:
    """The whole feed. Reads the save, never changes it."""
    stt = daily.status(save, now)
    car = save.get("car") or {}
    todo = sorted(((_due(save, t, now), t) for t in save.get("tasks", [])
                   if t.get("status") == "open" and not t.get("todo_block") and t.get("deadline")), key=lambda x: x[0])
    out = {"v": VERSION, "at": _epoch(now),
           "coins": int(save.get("coins", 0)), "streak": int(save.get("streak", 0)),
           "day_streak": int(save.get("day_streak", 0)), "level": daily.level(save),
           "mission": [len(stt["mission_done"]), len(stt["mission"])],
           "days": _days(save, now),
           "next": [{"t": " ".join(str(t.get("title") or "").split())[:TITLE_MAX], "d": _epoch(d)} for d, t in todo[:NEXT]],
           "car": {"pc": int(car.get("condition", 100)), "paint": str(car.get("color") or "#e63946")[:7]}}
    if out["days"][0]["k"] == "away":
        d = daily.gday(save, now)
        while daily.on_vacation(save, d):
            d += timedelta(days=1)
        out["back"] = _epoch(daily.day_close(save, d - timedelta(days=1), now.tzinfo)) + 60
    try:
        art = car_art(car.get("model"))
    except Exception:  # noqa: BLE001 — a drawing never costs you the numbers
        art = None
    if art:
        out["car"]["art"] = art
        if len(encode(out)) > MAX_BYTES:
            del out["car"]["art"]
    return out


def encode(feed: dict) -> bytes:
    return json.dumps(feed, ensure_ascii=False, separators=(",", ":")).encode()


def signature(feed: dict) -> str:
    """Changes when anything but the clock does."""
    return hashlib.md5(encode({k: v for k, v in feed.items() if k != "at"})).hexdigest()


# ─────────────── sending it ───────────────
def send(base: str | None, feed: dict, server: str = SERVER) -> bool:
    t = feed_topic(base)
    if not t:
        return False
    import requests
    try:
        return requests.post(f"{server.rstrip('/')}/{t}", data=encode(feed), timeout=10).status_code < 300
    except requests.RequestException:  # (its text would quote the address: callers only ever learn yes or no)
        return False


def publish(base: str | None, save: dict, now: datetime) -> bool:
    """One-shot, for the nagger and the Admin workflow."""
    try:
        return send(base, build(save, now))
    except Exception:  # noqa: BLE001 — the widget never gets in the way of the game
        return False


class Sender:
    """The app's side: a few seconds after the last save, only if the summary says something new, at most one every
    MIN_GAP and never more than A_DAY, so it can't eat into the free ntfy allowance your alarms need. The work happens
    off the page's thread. One per server process."""
    SETTLE, MIN_GAP, REFRESH, A_DAY = 4, 45, 3 * 3600, 60

    def __init__(self, post=send, clock=time.time, timer=threading.Timer):
        self.post, self.clock, self.timer = post, clock, timer
        self.lock = threading.Lock()
        self.sig, self.last, self.job = None, 0.0, None
        self.day, self.n = 0, 0

    def offer(self, base: str | None, make) -> None:
        """make() builds the summary, later and in the background; the newest one offered wins."""
        if not base:
            return
        with self.lock:
            waiting, self.job = self.job is not None, (base, make)
            if waiting:
                return
            th = self.timer(max(self.SETTLE, self.last + self.MIN_GAP - self.clock()), self._go)
            th.daemon = True
        th.start()

    def _go(self) -> None:
        with self.lock:
            (base, make), self.job = self.job, None
        try:
            feed = make()
        except Exception:  # noqa: BLE001 — the widget never gets in the way of the game
            return
        sig, t = signature(feed), self.clock()
        with self.lock:
            if int(t // 86400) != self.day:
                self.day, self.n = int(t // 86400), 0
            if self.n >= self.A_DAY or (sig == self.sig and t - self.last < self.REFRESH):
                return
            self.n, self.last = self.n + 1, t
        ok = self.post(base, feed)
        with self.lock:
            self.sig = sig if ok else None  # didn't land: the next save tries again


SENDER = Sender()
