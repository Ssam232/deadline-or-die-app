"""
📲 Log a daily without opening the app.

Reminders that already go out (water through the day, prayers, the 8 PM and 10:30 PM last calls) carry a button that
logs the thing they're about. The button posts one short line to the ack topic (the same one "😴 15 min" uses):

  log b1cb237f +1 2026-12-28 r0900     one more, for that day; the last word names the push, so it counts once
  log b1cb237f =8 2026-12-28 dl20      the whole day's count
  log b1cb237f +1                      a Home Screen shortcut: every tap counts, for the day it's tapped on

ntfy keeps those lines for 12 hours. Whoever looks first picks them up:
  • the app, when you open it (and right before it charges a missed daily), or
  • the nagger, which files them as one "daily_log" command on the 🛠️ Admin page, so they outlive ntfy's 12 hours.
A tap counts from when you tapped it. The save remembers which taps it has counted (phone_taps), so nothing counts twice.

No key or password travels in a tap: only the daily's id, a count and a date.
No Streamlit imports: shared by app.py, nag.py and admin.py.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta

import dailies as DL
import daily
from notify import SERVER

ACK_SUFFIX = "-ack"
SINCE = "12h"                      # as far back as ntfy.sh remembers
REMEMBER = timedelta(days=4)       # well past SINCE, and past any command still waiting on the Admin page
LINE = re.compile(r"log ([0-9a-f]{8}) ([+=])(\d{1,2})(?: (\d{4}-\d\d-\d\d) ([\w-]{1,24}))?")


# ─────────────── what a button sends ───────────────
def line(hid: str, how: str, d: date | None = None, key: str = "") -> str:
    return f"log {hid} {how}" + (f" {d.isoformat()} {key}" if d and key else "")


def emoji(h: dict) -> str:
    """The daily's own lead emoji, for its button."""
    lead = (h.get("name") or "").split(" ", 1)[0]
    return lead if lead and not re.search(r"\w", lead) else "🔁"


def shortcut_url(topic: str, h: dict, server: str = SERVER) -> str:
    """One address that logs one more when it's opened (for a Home Screen shortcut)."""
    return f"{server.rstrip('/')}/{topic}{ACK_SUFFIX}/publish?message=log%20{h['id']}%20%2B1"


# ─────────────── reading them ───────────────
def parse(m: dict) -> dict | None:
    if m.get("event", "message") != "message":
        return None
    hit = LINE.fullmatch(str(m.get("message") or "").strip())
    if not hit or not m.get("id"):
        return None
    hid, sign, n, d, key = hit.groups()
    if d:
        try:
            date.fromisoformat(d)
        except ValueError:
            return None
    return {"id": str(m["id"])[:40], "t": int(m.get("time") or 0), "hid": hid, "set": sign == "=", "n": int(n), "d": d, "key": key}


def read(topic: str | None, server: str = SERVER, timeout: float = 8) -> list[dict]:
    """Every tap ntfy still remembers, oldest first. Raises if ntfy can't be reached."""
    if not topic:
        return []
    import requests
    r = requests.get(f"{server.rstrip('/')}/{topic}{ACK_SUFFIX}/json", params={"poll": "1", "since": SINCE}, timeout=timeout)
    r.raise_for_status()
    out = []
    for x in r.text.splitlines():
        try:
            tap = parse(json.loads(x))
        except (ValueError, AttributeError, TypeError):
            continue
        if tap:
            out.append(tap)
    return sorted(out, key=lambda x: x["t"])


def _marks(tap: dict) -> list[str]:
    """What the save remembers a tap by: the message itself, and (for a push's button) the push it came from."""
    return [tap["id"]] + ([f"{tap['hid']}|{tap['d']}|{tap['key']}"] if tap.get("key") else [])


def unseen(save: dict, taps: list[dict]) -> list[dict]:
    seen = save.get("phone_taps") or {}
    return [x for x in taps if not any(m in seen for m in _marks(x))]


# ─────────────── counting them ───────────────
def day_of(save: dict, at: datetime) -> date:
    """The day an undated tap belongs to: the one the Dailies card was on at that moment."""
    return DL.day_for(at, lambda d: bool(daily.peek_day(save, d).get("bailout")), daily.day_end(save))


def _closed(save: dict, d: date, at: datetime) -> bool:
    """Has day d been settled already, or was the tap itself past its closing time?"""
    return d.isoformat() <= (save.get("habits_settled") or "") or at > DL.closes_at(
        d, at.tzinfo, lambda x: bool(daily.peek_day(save, x).get("bailout")), daily.day_end(save))


def apply(save: dict, taps: list[dict], now: datetime) -> dict:
    """Count the taps this save hasn't counted yet. Only ever adds: a tap never lowers a count and never pays or
    charges by itself (you claim in the app, or the day's settle does it, exactly as with a tap in the app).
    Returns {"new": taps dealt with, "logged": [(daily, day, count)], "late": [names], "crates": [prayers]}."""
    import lootbox as LB
    out = {"new": 0, "logged": [], "late": [], "crates": []}
    seen = save.get("phone_taps") or {}
    last: dict = {}
    for x in sorted(taps, key=lambda x: x["t"]):
        if any(m in seen for m in _marks(x)):
            continue
        at = min(now, datetime.fromtimestamp(x["t"], now.tzinfo))
        seen.update({m: x["t"] for m in _marks(x)})
        out["new"] += 1
        h = next((h for h in DL.habits(save) if h["id"] == x["hid"]), None)
        d = date.fromisoformat(x["d"]) if x.get("d") else day_of(save, at)
        if not h or d > at.date() or not DL.active_on(h, d):
            continue
        if _closed(save, d, at):
            if DL.count(save, h["id"], d) < h["target"]:
                out["late"].append(f"{h['name']} ({d:%A})")
            continue
        have = DL.count(save, h["id"], d)
        n = DL.tap(save, h["id"], d, max(0, min(x["n"], h["target"]) - have) if x["set"] else min(x["n"], h["target"]))
        if n == have:
            continue
        last[(h["id"], d)] = (h, d, n)
        if not x["set"]:
            got = LB.prayer_crate(save, h, n, d, at)
            if got:
                out["crates"].append(got)
    out["logged"] = list(last.values())
    if out["new"]:
        cut = (now - REMEMBER).timestamp()
        save["phone_taps"] = {k: t for k, t in seen.items() if t > cut}
    return out


def summary(res: dict, today: date) -> str:
    """'💧 Drink water 5/8 · 🕌 Prayers 2/5 (Sunday)'."""
    bits = [f"{h['name']} {n}/{h['target']}" + ("" if d == today else f" ({d:%A})") for h, d, n in res["logged"]]
    bits += [f"⬜ silver crate for {p}" for p in res["crates"]]
    bits += [f"{x}: tapped after that day closed, so it didn't count" for x in dict.fromkeys(res["late"])]
    return " · ".join(bits)


def command(taps: list[dict]) -> dict:
    """The one Admin command the nagger files for these taps."""
    ids = "|".join(sorted(x["id"] for x in taps))
    return {"op": "daily_log", "id": "tap" + hashlib.sha1(ids.encode()).hexdigest()[:9], "taps": taps}


# ─────────────── ⏰ a logged thing stops buzzing ───────────────
def quieted(save: dict, taps: list[dict], now: datetime) -> list[dict]:
    """Queued reminders these taps make pointless (that prayer's later stages, a finished daily's last calls). Works on
    a copy: the save itself isn't touched."""
    import copy
    import alarms as AL
    if not unseen(save, taps):
        return []
    after = copy.deepcopy(save)
    before = {a["seq"] for a in AL.daily_alarms(after, now) if a["wanted"]}
    apply(after, taps, now)
    return [a for a in AL.daily_alarms(after, now) if a["seq"] in before and not a["wanted"] and a["at"] > now]
