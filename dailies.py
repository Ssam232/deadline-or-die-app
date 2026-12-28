"""
🔁 Dailies — small things that have to happen every day (water, prayers, brushing…). You set them up yourself.

Low gain, high penalty: hitting the day's count pays a little (and grows the daily's streak); missing it at midnight
costs a lot. Tap +1 each time. Honour system — no proof — which is exactly why the penalty is big.

Values are set by the game, not by you, from how many times a day it has to happen:
  once a day = smallest reward, biggest penalty (it's one thing — no excuse);
  many times a day = a bit more reward, smaller penalty (harder to land every single one).
  1×: +5 / −45 · 2×: +5 / −40 · 3×: +6 / −35 · 5×: +5 / −25 · 8×: +6 / −20
  Break-even sits at a ~90% hit rate (easing to ~76% for 8×-a-day): consistent = slowly richer, sloppy = poorer.
  Every 7 days in a row on one daily: +15 bonus. Missed dailies cost at most 60 in one day (no death spirals).
  The day you add a daily is free: it can pay you, but it can't charge you.

Dailies never touch your Notion boards.

Anti-dodge rules: removing or pausing a daily only takes effect tomorrow (today still counts), and you can't
lower today's target after the fact. Pit-stop days skip dailies. After a long absence at most
MAX_CHARGED_DAYS missed days are charged.
"""
from __future__ import annotations

import re

import uuid
from datetime import date, datetime, timedelta

PRESETS = [  # (name, times per day)
    ("💧 Drink water (glasses)", 8), ("🕌 Prayers", 5), ("🦷 Brush teeth", 2), ("🚶 10k steps", 1),
    ("📖 Read 10 pages", 1), ("🧘 Stretch", 1), ("🛏️ In bed by midnight", 1),
]


MAX_CHARGED_DAYS = 3
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
STREAK_BONUS_EVERY, STREAK_BONUS = 7, 15   # every 7 days in a row on one daily: +15
DAILY_PENALTY_CAP = 60                      # most the dailies can cost you in one day, however many you miss
# 🧊 Freezes: bought, not earned (your 🛡️ shields stay for the day streak). Hold up to 2. At settle each one saves the
# streak of a missed daily, longest streak first, but the miss is still charged: the penalty is about the day, the
# streak is about the habit. Price follows the longest streak you'd be protecting.
FREEZE_MAX, FREEZE_BASE, FREEZE_PER_DAY, FREEZE_TOP = 2, 30, 4, 250


def freeze_price(save: dict) -> int:
    top = max((h.get("streak", 0) for h in habits(save)), default=0)
    return min(FREEZE_TOP, FREEZE_BASE + FREEZE_PER_DAY * top)


def buy_freeze(save: dict, bank) -> tuple[bool, str]:
    if save.get("daily_freezes", 0) >= FREEZE_MAX:
        return False, f"You're holding {FREEZE_MAX} already."
    p = freeze_price(save)
    if save.get("coins", 0) < p:
        return False, f"A freeze costs {p} 🪙."
    bank(save, -p, "🧊 Daily freeze")
    save["daily_freezes"] = save.get("daily_freezes", 0) + 1
    return True, f"🧊 Freeze bought ({save['daily_freezes']}/{FREEZE_MAX}). If a daily misses, it saves that streak (longest first)."


def _n(h_or_target) -> int:
    return h_or_target["target"] if isinstance(h_or_target, dict) else int(h_or_target)


def penalty(h_or_target) -> int:
    """Once a day = biggest hit; many times a day = smaller (harder to land every single one)."""
    return max(20, 50 - 5 * _n(h_or_target))


def breakeven(h_or_target) -> float:
    """Hit rate at which a daily pays for itself: 90% for once-a-day, easing to 76% for 8×."""
    return max(0.76, 0.90 - 0.02 * (_n(h_or_target) - 1))


def reward(h_or_target) -> int:
    """Small — but set so that hitting it ~90% of the time comes out ahead, not behind."""
    be = breakeven(h_or_target)
    return max(2, round(penalty(h_or_target) * (1 - be) / be))


def habits(save: dict) -> list[dict]:
    return save.setdefault("habits", [])


def add(save: dict, name: str, target: int, days: list[int], today: date) -> dict:
    h = {"id": uuid.uuid4().hex[:8], "name": name.strip(), "target": max(1, int(target)),
         "days": sorted(days) or list(range(7)), "start": today.isoformat(), "end": None, "streak": 0, "best": 0}
    habits(save).append(h)
    return h


def remove(save: dict, hid: str, today: date) -> None:
    """Takes effect tomorrow: today still counts (no dodging tonight's penalty)."""
    for h in habits(save):
        if h["id"] == hid:
            if h["start"] > today.isoformat():
                save["habits"] = [x for x in habits(save) if x["id"] != hid]
            else:
                h["end"] = today.isoformat()


def days_on(h: dict, d: date) -> list[int]:
    """The weekdays a daily runs on, as of day d (a change of days applies from the day after it was made)."""
    nx = h.get("days_next")
    return nx["days"] if nx and d.isoformat() >= nx["from"] else h["days"]


def set_days(save: dict, hid: str, days: list[int], today: date) -> str:
    """Change which weekdays a daily runs on. Takes effect tomorrow, so today can't be dodged."""
    h = next(x for x in habits(save) if x["id"] == hid)
    nx = h.get("days_next")
    if nx and nx["from"] <= today.isoformat():
        h["days"] = nx["days"]  # an earlier change already in force: make it the base
    days = sorted(set(days))
    if days == h["days"]:
        h.pop("days_next", None)
        return "Back to the days it had: nothing changes."
    h["days_next"] = {"from": (today + timedelta(days=1)).isoformat(), "days": days}
    names = "every day" if len(days) == 7 else " ".join(WEEKDAYS[i] for i in days)
    return f"🗓️ **{h['name']}** runs {names} from tomorrow. Today still counts as it was."


def active_on(h: dict, d: date) -> bool:
    iso = d.isoformat()
    return h["start"] <= iso and (not h.get("end") or iso <= h["end"]) and d.weekday() in days_on(h, d)


def log(save: dict, d: date) -> dict:
    return save.setdefault("habit_log", {}).setdefault(d.isoformat(), {})


def count(save: dict, hid: str, d: date) -> int:
    return int(save.get("habit_log", {}).get(d.isoformat(), {}).get(hid, 0))


def tap(save: dict, hid: str, d: date, delta: int = 1) -> int:
    lg = log(save, d)
    h = next(x for x in habits(save) if x["id"] == hid)
    lg[hid] = max(0, min(h["target"] * 3, int(lg.get(hid, 0)) + delta))
    return lg[hid]


def put(save: dict, hid: str, d: date, n: int) -> int:
    """Set the day's count outright (catching up in one go instead of tapping +1 eight times)."""
    return tap(save, hid, d, int(n) - count(save, hid, d))


def claimed(save: dict, hid: str, d: date) -> bool:
    return f"{d.isoformat()}#{hid}" in save.get("habit_claims", [])


def claim(save: dict, hid: str, d: date, bank, why: str = "") -> int:
    """Pay the day's (small) reward once the count is hit. Returns coins paid (0 if not eligible)."""
    h = next(x for x in habits(save) if x["id"] == hid)
    if claimed(save, hid, d) or count(save, hid, d) < h["target"]:
        return 0
    save.setdefault("habit_claims", []).append(f"{d.isoformat()}#{hid}")
    del save["habit_claims"][:-400]
    h["streak"] = h.get("streak", 0) + 1
    h["best"] = max(h.get("best", 0), h["streak"])
    paid = round(reward(h) * (1.25 if "chef" in save.get("crew", []) else 1))  # 🍲 Inês keeps the basics fed
    bank(save, paid, f"🔁 {h['name']}{why}")
    if h["streak"] % STREAK_BONUS_EVERY == 0:
        bank(save, STREAK_BONUS, f"🔥 {h['streak']}-day streak: {h['name']}")
        paid += STREAK_BONUS
    save["xp"] = save.get("xp", 0) + 2
    return paid


def unclaim(save: dict, hid: str, d: date, bank) -> int:
    """Undo a claim when you tap ↩ below the target after claiming: the day's coins (and a streak bonus, if that
    claim earned one) are billed back, the streak steps back. Returns coins billed."""
    key = f"{d.isoformat()}#{hid}"
    h = next((x for x in habits(save) if x["id"] == hid), None)
    if not h or key not in save.get("habit_claims", []):
        return 0
    save["habit_claims"].remove(key)
    back = reward(h) + (STREAK_BONUS if h.get("streak", 0) and h["streak"] % STREAK_BONUS_EVERY == 0 else 0)
    if h.get("best") == h.get("streak"):
        h["best"] = max(0, h["best"] - 1)
    h["streak"] = max(0, h.get("streak", 0) - 1)
    bank(save, -back, f"↩️ Unclaimed: {h['name']}")
    save["xp"] = max(0, save.get("xp", 0) - 2)
    return back


def fix_claims(save: dict, d: date, bank) -> list[str]:
    """Claimed but no longer at the target (an undo from before this rule existed): bill it back now."""
    out = []
    for h in habits(save):
        if claimed(save, h["id"], d) and count(save, h["id"], d) < h["target"]:
            out.append(f"↩️ {h['name']} is back under target, so its claim was undone (−{unclaim(save, h['id'], d, bank)}).")
    return out


def today_status(save: dict, d: date) -> list[dict]:
    out = []
    for h in habits(save):
        if active_on(h, d):
            c = count(save, h["id"], d)
            out.append({"h": h, "count": c, "done": c >= h["target"], "claimed": claimed(save, h["id"], d)})
    return out


BAIL_GRACE_HOURS = 4  # a bailout day's dailies stay open until 4 AM
RECLAIM_HOURS = 3     # ↩️ every day's dailies stay open until 3 AM: log yesterday's water after a night you couldn't


def day_for(now: datetime, bailed, end: int = 0) -> date:
    """Which day the dailies are on. The calendar day, until your day ends (🌙 1–3 AM if you've set it); after a 🪂
    bailout that day stays open until 4 AM. bailed(d) → True if d was a bailout day."""
    y = now.date() - timedelta(days=1)
    return y if now.hour < max(end, RECLAIM_HOURS, BAIL_GRACE_HOURS if bailed(y) else 0) else now.date()


def closes_at(d: date, tz, bailed, end: int = 0) -> datetime:
    """When day d's dailies lock: when your day ends (midnight by default), or 4 AM the next morning on a bailout day."""
    end_ = datetime.combine(d + timedelta(days=1), datetime.min.time(), tz)
    return end_ + timedelta(hours=max(end, RECLAIM_HOURS, BAIL_GRACE_HOURS if bailed(d) else 0))


def settle(save: dict, today: date, bank, is_rest) -> list[str]:
    """Close out past days: auto-claim days you hit, charge the penalty for days you missed. Idempotent."""
    msgs = []
    last = save.get("habits_settled")
    starts = [date.fromisoformat(h["start"]) for h in habits(save)]
    if not starts:
        return msgs
    d = date.fromisoformat(last) + timedelta(days=1) if last else min(starts)
    d = max(d, today - timedelta(days=7))
    charged = 0
    while d < today:
        rest = is_rest(save, d)
        if habits(save):  # every day settles; rest / bailout days just waive the misses
            missed, day_total = [], 0
            to_charge = [h for h in habits(save) if active_on(h, d) and count(save, h["id"], d) < h["target"]
                         and not rest and h["start"] != d.isoformat() and charged < MAX_CHARGED_DAYS]
            frozen = set()
            for h in sorted(to_charge, key=lambda x: -x.get("streak", 0)):  # 🧊 longest streak first
                if save.get("daily_freezes", 0) > 0 and h.get("streak", 0) > 0:
                    save["daily_freezes"] -= 1
                    frozen.add(h["id"])
            for h in habits(save):
                if not active_on(h, d):
                    continue
                if count(save, h["id"], d) >= h["target"]:
                    claim(save, h["id"], d, bank, " (auto-claimed)")
                elif rest or h["start"] == d.isoformat():
                    pass  # rest / pit stop / 🪂 bailout days and the day you added it: a miss is free, streak kept
                elif charged < MAX_CHARGED_DAYS:
                    lost = 0 if h["id"] in frozen else h.get("streak", 0)
                    if h["id"] not in frozen:
                        h["streak"] = 0
                    hit = min(penalty(h), DAILY_PENALTY_CAP - day_total)
                    if hit > 0:
                        day_total += hit
                        bank(save, -hit, f"🔁 Missed daily: {h['name']} ({d:%a})")
                    missed.append(f"{h['name']} {count(save, h['id'], d)}/{h['target']} → **−{max(hit, 0)}**"
                                  + (f" (streak {lost} lost)" if lost else "")
                                  + (f" (🧊 freeze saved the {h.get('streak', 0)}-day streak)" if h["id"] in frozen else "")
                                  + (" (capped)" if hit < penalty(h) else ""))
                else:
                    h["streak"] = 0
            if missed:
                charged += 1
                msgs.append(f"### 🔁 Dailies missed — {d:%A %b %d}\n" + "\n".join(f"- {m}" for m in missed))
        save["habits_settled"] = d.isoformat()
        d += timedelta(days=1)
    # prune old logs
    cutoff = (today - timedelta(days=60)).isoformat()
    save["habit_log"] = {k: v for k, v in save.get("habit_log", {}).items() if k >= cutoff}
    return msgs


def at_stake(save: dict, d: date) -> tuple[int, list[str]]:
    """Coins on the line at midnight + 'Water 3/8' style lines, for nags (first day free, daily cap applied)."""
    total, lines = 0, []
    for s in today_status(save, d):
        if not s["done"]:
            lines.append(f"{s['h']['name']} {s['count']}/{s['h']['target']}")
            if s["h"]["start"] != d.isoformat():
                total += penalty(s["h"])
    return min(total, DAILY_PENALTY_CAP), lines


def hit_rate(save: dict, today: date, days: int = 28) -> float | None:
    hit = tot = 0
    for k in range(1, days + 1):
        d = today - timedelta(days=k)
        for h in habits(save):
            if active_on(h, d):
                tot += 1
                hit += count(save, h["id"], d) >= h["target"]
    return hit / tot if tot else None


# ── 🔔 reminders: "off", "spread" (evenly through the day) or a list of "HH:MM" ──
REMIND_OPTS = {"off": "🔕 Off", "spread": "🔔 Spread out", "times": "⏰ Pick hours"}


def remind_mode(h: dict) -> str:
    r = h.get("remind")
    return "times" if isinstance(r, list) else (r if r in REMIND_OPTS else "off")


def remind_times(h: dict) -> list[str]:
    """When each of the day's reminders goes off ('HH:MM'). Reminder i only fires if you're still under i+1."""
    r = h.get("remind")
    if isinstance(r, list):
        return sorted(x for x in r if re.fullmatch(r"\d{2}:\d{2}", x))[:20]
    if r != "spread":
        return []
    n = int(h.get("target", 1))
    if n == 1:
        return ["19:00"]
    if n == 2:
        return ["08:30", "21:30"]
    a, b = 9 * 60, 21 * 60  # 9 AM → 9 PM
    return [f"{(a + round(i * (b - a) / (n - 1))) // 60:02d}:{(a + round(i * (b - a) / (n - 1))) % 60:02d}"
            for i in range(n)]


def parse_times(txt: str) -> list[str]:
    """'8, 1pm, 21:30' → ['08:00', '13:00', '21:30']."""
    out = []
    for part in re.split(r"[,;/ ]+", txt or ""):
        m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", part.strip(), re.I)
        if not m:
            continue
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
        if ap == "pm" and h < 12:
            h += 12
        elif ap == "am" and h == 12:
            h = 0
        if h < 24 and mi < 60:
            out.append(f"{h:02d}:{mi:02d}")
    return sorted(set(out))
