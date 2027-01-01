"""
🚦 Daily qualifying — no empty days.

Every day needs a mission (1–3 things you'll finish today), locked in before the cutoff.
  • Lock it in on time → fuel coins.
  • Miss the cutoff → penalty, rivals get faster, and the SAFETY CAR assigns you a task.
  • Finish nothing by midnight → ZERO DAY: penalty, car damage, day streak dies.
  • One pit stop per week (sick / rest) exempts a day.

Pure functions on the save dict (no Streamlit) so the app and the nagger agree on the rules.
Only the app ever *applies* penalties; the nagger just reads and warns.
"""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta

import commitments as C
import shield as SH

DAILY_DEFAULTS = {
    "qualify_by": 11,          # hour (local) the mission must be locked in by
    "qualify_penalty": 20,
    "qualify_fuel": 15,
    "zero_day_penalty": 40,
    "zero_day_damage": 10,
    "safety_car_hour": 18,     # safety-car task due by this hour (or +3h if later)
    "pit_stops_per_week": 1,
    "rest_days": [],           # weekday numbers, 0 = Monday
    "day_end": 0,              # 🌙 hours past midnight your day really ends (0–3): night owls keep their late hours
}
DAY_END_MAX = 3
DAY_END_LOCK_DAYS = 7      # change it at most once a week (no "tonight ends later" every night)
WEEKEND = (5, 6)            # Sat/Sun: qualifying is optional (still pays fuel, never costs)
BAILOUTS_PER_WEEK = 1
BAIL_REASONS = ["🤒 Sick", "😵 Exhausted / burnt out", "🧠 Mental health", "🚨 Emergency", "🧳 Life got in the way",
                "✏️ Something else"]
SAFETY_CAR_TITLE = "🚨 Safety car: 30 min of focused work on anything real"
SETTLE_LOOKBACK_DAYS = 7
MAX_CHARGED_ZERO_DAYS = 3   # comeback rule: returning after a long absence shouldn't bury you


def level(save: dict) -> int:
    import math
    return int(math.sqrt(max(save.get("xp", 0), 0) / 50)) + 1


def level_factor(save: dict) -> float:
    """The game gets harder as you get better: penalties grow 10% per level, up to 2×."""
    return min(2.0, 1 + 0.1 * (level(save) - 1))


def min_mission_minutes(save: dict) -> int:
    return 30 if level(save) < 3 else 60


def cfg(save: dict) -> dict:
    s = save.get("settings", {})
    c = {k: s.get(k, v) for k, v in DAILY_DEFAULTS.items()}
    f = level_factor(save)
    c["qualify_penalty"] = round(c["qualify_penalty"] * f)
    c["zero_day_penalty"] = round(c["zero_day_penalty"] * f)
    return c


def day_end(save: dict) -> int:
    return max(0, min(DAY_END_MAX, int(cfg(save).get("day_end") or 0)))


def gday(save: dict, now: datetime) -> date:
    """🌙 The day you're on: with the day ending at 2 AM, 1:30 AM Saturday is still Friday."""
    return (now - timedelta(hours=day_end(save))).date()


def day_close(save: dict, d: date, tz) -> datetime:
    """When day d really ends: 11:59 PM, or 1:59 AM the next morning with the day ending at 2."""
    return datetime.combine(d, dtime(23, 59), tz) + timedelta(hours=day_end(save))


def _fin_day(save: dict, t: dict) -> str:
    if t.get("credit_day"):
        return t["credit_day"]
    c = t.get("completed_at") or ""
    if not c or not day_end(save):
        return c[:10]
    return (datetime.fromisoformat(c) - timedelta(hours=day_end(save))).date().isoformat()


def day(save: dict, d: date) -> dict:
    return save.setdefault("days", {}).setdefault(d.isoformat(), {})


def peek_day(save: dict, d: date) -> dict:
    return save.get("days", {}).get(d.isoformat(), {})


def finished_on(save: dict, d: date) -> list[dict]:
    key = d.isoformat()
    return [t for t in save.get("tasks", []) if t.get("status") in ("done", "redeemed")
            and _fin_day(save, t) == key]  # 🏁 a clutch counts for its own day; 🌙 1 AM counts for the night before


def mission(save: dict, d: date) -> list[dict]:
    key = d.isoformat()
    return [t for t in save.get("tasks", []) if t.get("mission_day") == key]


def booked(save: dict, d: date) -> list[dict]:
    """Roadmap blocks booked for day d (open or done), in time order."""
    iso = d.isoformat()
    return sorted((t for t in save.get("tasks", []) if (t.get("block") or {}).get("date") == iso
                   and t.get("status") in ("open", "done", "redeemed")), key=lambda t: t["block"]["start"])


# ⏱️ Slices: "45 min on Thesis chapter". Time into a big task that counts toward qualifying without pulling the
# task's deadline to today. Done when the focus timer logs that much on it that day (or the task is finished).
# Locked once committed: you can add, never shrink or remove; an unfinished slice costs its missing share at midnight.
SLICE_LENGTHS = [15, 30, 45, 60, 90, 120]
SLICE_PEN_PER_HOUR = 40       # × level factor, for the minutes you didn't log
SLICE_PEN_CAP = 120           # per day
SLICE_COUNTS_MIN = 10         # a slice with at least this much logged keeps the day from being a zero day
# 🎯 Focus blocks (a slice, by its game name) are the backbone of qualifying: estimated task minutes are a guess,
# timer minutes are real. Every first lock-in needs at least FOCUS_QUALIFY_MIN of them; one 60-min block qualifies
# on its own. A block the timer fills pays a clean-lap bonus once.
FOCUS_QUALIFY_MIN = 30
BLOCK_BONUS = 10              # × level factor
# 🤝 Or the task route: qualify on real tasks worth the mission minimum (no block needed). Tasks due today are already
# held by their own deadline. A task due on a later day that you qualify on is *promised* for today: finish it (proof,
# as always) by the end of the day, or log its minutes on the timer, else the missing minutes cost like an unfinished
# block (SLICE_PEN_PER_HOUR × level, sharing the same daily cap). So an estimate alone still can't buy a free day.


def slices(save: dict, d: date) -> list[dict]:
    return peek_day(save, d).get("slices", [])


def slice_logged(save: dict, tid: str, d: date) -> float:
    key = d.isoformat()
    return sum(float(x.get("min", 0)) for x in save.get("focus_log", []) if x.get("task") == tid and x.get("date") == key)


def slice_done(save: dict, sl: dict, d: date) -> bool:
    t = next((t for t in save.get("tasks", []) if t["id"] == sl["tid"]), None)
    if t and t.get("status") in ("done", "redeemed") and _fin_day(save, t) == d.isoformat():
        return True
    return slice_logged(save, sl["tid"], d) >= sl["min"]


def add_slice(save: dict, d: date, task: dict, mins: int, next_step: str = "") -> dict:
    """Commit (more) time to a task for day d. Adding to an existing slice grows it; nothing ever shrinks it.
    next_step: where you start (kept on the task, so a multi-day job always says where to pick up)."""
    if next_step.strip():
        task["next_step"] = next_step.strip()[:160]
    e = day(save, d)
    sl = next((x for x in e.setdefault("slices", []) if x["tid"] == task["id"]), None)
    if sl:
        sl["min"] = int(sl["min"]) + int(mins)
    else:
        sl = {"tid": task["id"], "title": task["title"], "min": int(mins)}
        e["slices"].append(sl)
    return sl


def promised(save: dict, d: date) -> list[dict]:
    """🤝 Tasks due on later days that qualified day d by the task route."""
    return peek_day(save, d).get("promised", [])


def promise(save: dict, d: date, tasks: list[dict]) -> list[dict]:
    """Record tasks as promised for day d (the task route of qualifying). Returns the new entries."""
    e = day(save, d)
    have = {p["tid"] for p in e.setdefault("promised", [])}
    out = []
    for t in tasks:
        if t["id"] not in have:
            p = {"tid": t["id"], "title": t["title"], "min": int(t.get("minutes") or 30)}
            e["promised"].append(p)
            out.append(p)
    return out


def promise_missing(save: dict, p: dict, d: date) -> float:
    """Minutes of a promise still owed for day d: 0 once it's finished that day, sent back or extended off the
    mission, taken over by a focus block, or failed/removed (those carry their own cost)."""
    t = next((t for t in save.get("tasks", []) if t["id"] == p["tid"]), None)
    if not t or t.get("status") in ("cancelled", "failed"):
        return 0.0
    if t.get("status") in ("done", "redeemed") and _fin_day(save, t) == d.isoformat():
        return 0.0
    if t.get("status") == "open" and t.get("mission_day") != d.isoformat():
        return 0.0  # ↩️ sent back or extended: that has its own price
    if any(sl["tid"] == p["tid"] for sl in slices(save, d)):
        return 0.0  # a 🎯 block on it took over, and the block is judged instead
    return max(0.0, p["min"] - slice_logged(save, p["tid"], d))


def block_minutes(save: dict, d: date) -> int:
    """Minutes committed to 🎯 focus blocks on day d."""
    return sum(int(sl["min"]) for sl in slices(save, d))


def pay_block(save: dict, tid: str, d: date, bank) -> int:
    """🎯 Clean lap: a focus block the timer just filled pays its bonus, once. Returns what it paid."""
    for sl in slices(save, d):
        if sl["tid"] == tid and not sl.get("paid") and slice_done(save, sl, d):
            sl["paid"] = True
            pay = round(BLOCK_BONUS * level_factor(save))
            bank(save, pay, f"🎯 Focus block done: {sl['title'][:50]}")
            return pay
    return 0


def slice_worked(save: dict, d: date) -> bool:
    """Real time went into a slice today: counts as a working day for the streak."""
    return any(slice_done(save, sl, d) or slice_logged(save, sl["tid"], d) >= SLICE_COUNTS_MIN for sl in slices(save, d))


def slice_penalty(save: dict, d: date) -> tuple[int, list[str]]:
    """What day d's unfinished slices cost: the missing minutes at SLICE_PEN_PER_HOUR (× level), capped."""
    total, lines = 0, []
    for sl in slices(save, d):
        if slice_done(save, sl, d):
            continue
        miss = max(0.0, sl["min"] - slice_logged(save, sl["tid"], d))
        pen = round(SLICE_PEN_PER_HOUR * level_factor(save) * miss / 60)
        if pen:
            total += pen
            lines.append(f"{sl['title']}: {sl['min'] - miss:.0f}/{sl['min']} min → −{pen}")
    for p in promised(save, d):  # 🤝 task-route promises share the price and the cap
        miss = promise_missing(save, p, d)
        pen = round(SLICE_PEN_PER_HOUR * level_factor(save) * miss / 60)
        if pen:
            total += pen
            lines.append(f"🤝 {p['title']}: not finished, {p['min'] - miss:.0f}/{p['min']} min on the timer → −{pen}")
    return min(total, SLICE_PEN_CAP), lines


def qualified(save: dict, d: date) -> bool:
    """Locked in a mission, or booked roadmap time that day (booked work IS a plan for the day)."""
    return bool(peek_day(save, d).get("qualified")) or bool(booked(save, d))


def release_moved(save: dict) -> list[dict]:
    """A roadmap block you moved to another day leaves the mission of the day it was in (it joins its new day's
    mission when that day comes). Returns the blocks that moved off."""
    out = []
    for t in save.get("tasks", []):
        md, bk = t.get("mission_day"), t.get("block") or {}
        if md and bk.get("date") and t.get("status") == "open" and bk["date"] != md:
            t.pop("mission_day", None)
            out.append(t)
    return out


def auto_qualify(save: dict, now: datetime, bank) -> str | None:
    """Today's booked roadmap blocks become today's mission and count as qualifying (+fuel, once). Qualifying
    stays open: you can still lock in more. Blocks booked later in the day join the mission too."""
    today = gday(save, now)
    if is_rest(save, today):
        return None
    bl = [t for t in booked(save, today) if t.get("mission_day") != today.isoformat()]
    if not bl:
        return None
    e = day(save, today)
    if e.get("qualified"):
        for t in bl:
            t["mission_day"] = today.isoformat()
        return None
    lock_in(save, now, [t["id"] for t in bl], bl[0]["block"]["start"], bank)
    e["auto"] = "roadmap"
    c = cfg(save)
    return (f"🗺️ Your booked roadmap time is today's qualifying: {len(bl)} block{'s' * (len(bl) != 1)} locked in, "
            f"first at {datetime.strptime(bl[0]['block']['start'], '%H:%M'):%I:%M %p}".replace(" 0", " ")
            + f" · +{c['qualify_fuel']} fuel. You can still add more to today's mission.")


def _dt(s: str, now: datetime) -> datetime:
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return (d if d.tzinfo else d.replace(tzinfo=now.tzinfo)).astimezone(now.tzinfo)


TIMER_MAX_H = 5  # an older timer is a forgotten one: it holds no deadline and no day


def _grace(save: dict) -> timedelta:
    return timedelta(minutes=int((save.get("settings") or {}).get("grace_minutes", 30)))


def is_safety_car(save: dict, t: dict, now: datetime) -> bool:
    """Is this the safety car of the day it was made on? (Any timer time that day counts toward it.)"""
    return bool(t.get("created")) and peek_day(save, gday(save, _dt(t["created"], now))).get("safety_car") == t.get("id")


def under_the_flag(save: dict, t: dict, now: datetime) -> bool:
    """🏁 A timer you started on this task before its deadline is still running (or paused): the deadline waits for it,
    like a car that crossed the line before the flag gets to finish its lap. After you stop, there's a short window to
    prove it (clutch_until). A safety car waits for a timer on any task, since any timer time that day clears it."""
    tm = save.get("timer") or {}
    if tm.get("start"):
        start = _dt(tm["start"], now)
        if now - start < timedelta(hours=TIMER_MAX_H) and start < _dt(t["deadline"], now) + _grace(save) and (
                tm.get("task_id") == t["id"]
                or is_safety_car(save, t, now) and gday(save, start) == gday(save, _dt(t["created"], now))):
            return True
    return bool(t.get("clutch_until")) and now < _dt(t["clutch_until"], now)


def real_due(save: dict, t: dict, now: datetime) -> datetime:
    """When this open task is really due. A deadline inside a vacation waits for the end of the first day back (or of
    today, if you're back already and the app hasn't been opened yet); process_overdue() in app.py then writes it."""
    dl = _dt(t["deadline"], now)
    d = gday(save, dl)
    if t.get("status", "open") != "open" or not on_vacation(save, d):
        return dl
    while on_vacation(save, d):
        d += timedelta(days=1)
    return day_close(save, max(d, gday(save, now)), now.tzinfo)


def back_on(save: dict, d: date) -> tuple[date, date] | None:
    """(last day off, first day back) when d is a vacation day, else None."""
    if not on_vacation(save, d):
        return None
    while on_vacation(save, d):
        d += timedelta(days=1)
    return d - timedelta(days=1), d


def fails_now(save: dict, t: dict, now: datetime) -> bool:
    """Would the app fail this open task if it looked right now? Past the deadline and its grace, with no timer or
    proof window holding it, on a day that isn't a vacation day (nor was the deadline's: that one waits)."""
    dl = _dt(t["deadline"], now)
    return (t.get("status") == "open" and not t.get("todo_block") and now > dl + _grace(save)
            and not under_the_flag(save, t, now) and not on_vacation(save, gday(save, now))
            and not on_vacation(save, gday(save, dl)))


def proof_window(save: dict, d: date, now: datetime) -> bool:
    """Can something due on day d still be handed in on time (its grace, or the window after a timer)? It would count
    for day d, so d isn't judged yet."""
    return any(t.get("status") == "open" and not t.get("todo_block") and gday(save, _dt(t["deadline"], now)) == d
               and (now <= _dt(t["deadline"], now) + _grace(save) or under_the_flag(save, t, now))
               for t in save.get("tasks", []) if t.get("deadline"))


def last_active(save: dict, today: date) -> date:
    """The last day you did ANYTHING real: finished a task, logged a focus session, claimed a daily, or journaled."""
    days = [save.get("last_done_date") or "2000-01-01"]
    days += [x.get("date", "") for x in save.get("focus_log", [])[-50:]]
    days += [c.split("#", 1)[0] for c in save.get("habit_claims", [])[-60:]]
    days += [d for d, lg in (save.get("habit_log") or {}).items() if any(int(v or 0) > 0 for v in lg.values())]
    days += [k for k, e in (save.get("journal") or {}).items() if e.get("pm") or e.get("am")]
    return date.fromisoformat(max(d for d in days if d and d <= today.isoformat()))


def idle_days(save: dict, today: date) -> int:
    """🟫 Days since anything real, for the rust: vacation days don't count."""
    idle = (today - last_active(save, today)).days
    return idle - sum(1 for i in range(1, idle + 1) if on_vacation(save, today - timedelta(days=i)))


def pit_stops_used(save: dict, d: date) -> int:
    y, w, _ = d.isocalendar()
    return sum(1 for k, v in save.get("days", {}).items()
               if v.get("pit_stop") and date.fromisoformat(k).isocalendar()[:2] == (y, w))


def is_rest(save: dict, d: date) -> bool:
    e = peek_day(save, d)
    return (d.weekday() in cfg(save)["rest_days"] or bool(e.get("pit_stop")) or bool(e.get("bailout"))
            or on_vacation(save, d))


# 🏖️ Vacation: whole days off, booked ahead from a yearly allowance. On those days everything stands still: no
# qualifying, no zero days, dailies and commitments don't charge, streaks hold, the car doesn't rust, game pushes
# stop (prayers and your own reminders still come), and deadlines that fall inside wait for your first day back.
VACATION_DAYS_A_YEAR = 21
VACATION_NOTICE_DAYS = 1  # book it at least the day before (no dodging today's mission)


def vacations(save: dict) -> list[dict]:
    return save.setdefault("vacations", [])


def on_vacation(save: dict, d: date) -> bool:
    """🏖️ A full vacation day: everything stands still."""
    return any(v["start"] <= d.isoformat() <= v["end"] and not v.get("cancelled") and v.get("kind", "vacation") == "vacation"
               for v in save.get("vacations", []))


def on_holiday(save: dict, d: date) -> bool:
    """🎄 A holiday day: qualifying is optional (like a weekend); dailies, commitments and deadlines run as usual."""
    return any(v["start"] <= d.isoformat() <= v["end"] and not v.get("cancelled") and v.get("kind") == "holiday"
               for v in save.get("vacations", []))


def vacation_days_used(save: dict, year: int) -> int:
    """Full vacation days booked in `year` (🎄 holiday days don't use the allowance)."""
    n = 0
    for v in save.get("vacations", []):
        if v.get("cancelled") or v.get("kind") == "holiday":
            continue
        s, e = date.fromisoformat(v["start"]), date.fromisoformat(v["end"])
        n += sum(1 for i in range((e - s).days + 1) if (s + timedelta(days=i)).year == year)
    return n


def book_vacation(save: dict, start: date, end: date, today: date, kind: str = "vacation") -> tuple[bool, str]:
    if end < start:
        return False, "The last day is before the first."
    if start < today or (kind == "vacation" and start < today + timedelta(days=VACATION_NOTICE_DAYS)):
        return False, "Book a vacation at least a day ahead: today still counts."
    if kind == "holiday" and start == today and (qualified(save, today) or peek_day(save, today).get("q_missed")):
        return False, "Today's qualifying is already settled, so a holiday can start tomorrow."
    if any(on_vacation(save, start + timedelta(days=i)) or on_holiday(save, start + timedelta(days=i))
           for i in range((end - start).days + 1)):
        return False, "That overlaps days off you've already booked."
    need = (end - start).days + 1
    left = VACATION_DAYS_A_YEAR - vacation_days_used(save, start.year)
    if kind == "vacation" and need > left:
        return False, f"That's {need} days and you have {left} left for {start.year}."
    vacations(save).append({"start": start.isoformat(), "end": end.isoformat(), "booked": today.isoformat(), "kind": kind})
    icon = "🎄 Holiday" if kind == "holiday" else "🏖️ Vacation"
    return True, f"{icon} booked: {start:%a %b} {start.day} to {end:%a %b} {end.day} ({need} day{'s' * (need != 1)})."


def end_days_off(v: dict, today: date) -> str:
    """End one booking of days off. One that's running stops AFTER today: today keeps its days-off rules, so turning
    it off mid-day (even after qualifying closed) never charges today; qualifying is back tomorrow. One that hasn't
    started is cancelled (its days go back to the allowance)."""
    t = today.isoformat()
    what = "Holiday" if v.get("kind") == "holiday" else "Vacation"
    if v.get("cancelled") or v["end"] < t:
        return ""
    if v["start"] > t:
        v["cancelled"] = True
        return f"Cancelled; those days are back{' in your allowance' * (what == 'Vacation')}."
    if v["end"] == t:
        return f"🏁 Your {what.lower()} already ends today. Qualifying is back tomorrow."
    v["end"] = t
    return f"🏁 {what} ends after today: today still counts as a day off, qualifying is back tomorrow."


def end_vacation_today(save: dict, today: date) -> str:
    """Back early: the days off that are running stop after today (today stays off, so ending them after qualifying
    closed can't fine you); with nothing running, the next booking is cancelled. Unused days return to the allowance."""
    for v in save.get("vacations", []):
        if not v.get("cancelled") and v["start"] <= today.isoformat() <= v["end"]:
            return end_days_off(v, today)
    for v in save.get("vacations", []):  # one that hasn't started: cancel it
        if not v.get("cancelled") and v["start"] > today.isoformat():
            return end_days_off(v, today)
    return ""


def qualify_optional(d: date, save: dict | None = None) -> bool:
    """Weekends (and 🎄 holiday days): sleep in. Locking in still pays fuel; not locking in costs nothing."""
    return d.weekday() in WEEKEND or bool(save and on_holiday(save, d))


def bailouts_used(save: dict, d: date) -> int:
    y, w, _ = d.isocalendar()
    return sum(1 for k, v in save.get("days", {}).items()
               if v.get("bailout") and date.fromisoformat(k).isocalendar()[:2] == (y, w))


def bailouts_left(save: dict, d: date) -> int:
    return max(0, BAILOUTS_PER_WEEK - bailouts_used(save, d))


def bail_preview(save: dict, now: datetime) -> list[dict]:
    """Open tasks due today that a bailout would push to tomorrow (the safety car is simply cancelled)."""
    out = []
    for t in save.get("tasks", []):
        if t.get("status") != "open":
            continue
        dl = datetime.fromisoformat(t["deadline"])
        dl = dl if dl.tzinfo else dl.replace(tzinfo=now.tzinfo)
        if dl <= day_close(save, gday(save, now), now.tzinfo):
            out.append(t)
    return out


def bail_out(save: dict, now: datetime, reason: str, why: str) -> dict | None:
    """🪂 Pull the cord on today, any time of day. Today stops counting: no zero-day, dailies aren't charged, the
    day streak is frozen (not broken, not grown), today's open work moves to tomorrow at the same time (the
    safety car is cancelled). Once a week. Penalties already taken today stay taken."""
    today = gday(save, now)
    if bailouts_left(save, today) <= 0 or peek_day(save, today).get("bailout"):
        return None
    moved, cancelled = [], []
    for t in bail_preview(save, now):
        if t.get("title", "").startswith("🚨 Safety car"):
            t.update(status="cancelled", cancelled_at=now.isoformat())
            cancelled.append(t["title"])
            continue
        dl = datetime.fromisoformat(t["deadline"])
        dl = dl if dl.tzinfo else dl.replace(tzinfo=now.tzinfo)
        new = max(dl + timedelta(days=1), datetime.combine(today + timedelta(days=1), dtime(12, 0), now.tzinfo))
        t["deadline"] = min(new, day_close(save, today + timedelta(days=1), now.tzinfo)).isoformat()
        t["bailed_from"] = today.isoformat()
        if t.get("mission_day") == today.isoformat():
            t.pop("mission_day", None)
        moved.append(t["title"])
    e = day(save, today)
    e["bailout"] = {"reason": reason, "why": why.strip(), "at": now.isoformat(), "moved": moved}
    return {"moved": moved, "cancelled": cancelled}


def qualify_deadline(save: dict, d: date, tz) -> datetime:
    return datetime.combine(d, dtime(int(cfg(save)["qualify_by"]), 0), tz)


def status(save: dict, now: datetime) -> dict:
    """Read-only view of today, shared by the app, the nagger and the Notion Pit Wall."""
    today = gday(save, now)
    e = peek_day(save, today)
    done_today = finished_on(save, today)
    m = mission(save, today)
    return {
        "rest": is_rest(save, today),
        "bailout": e.get("bailout"),
        "optional": qualify_optional(today, save),
        "bailouts_left": bailouts_left(save, today),
        "qualified": qualified(save, today),
        "booked": booked(save, today),
        "missed": bool(e.get("q_missed")) or (not qualified(save, today) and not qualify_optional(today, save)
                                               and now >= qualify_deadline(save, today, now.tzinfo)),
        "deadline": qualify_deadline(save, today, now.tzinfo),
        "start_at": e.get("start_at"),
        "mission": m,
        "mission_done": [t for t in m if t.get("status") in ("done", "redeemed")],
        "done_today": len(done_today),
        "day_streak": save.get("day_streak", 0),
        "pit_stops_left": max(0, cfg(save)["pit_stops_per_week"] - pit_stops_used(save, today)),
    }


def qualify_charge_due(save: dict, now: datetime) -> bool:
    """Would settle() charge for a missed qualifying right now? (Read only.)"""
    today = gday(save, now)
    return (not is_rest(save, today) and not qualify_optional(today, save) and not qualified(save, today)
            and not peek_day(save, today).get("q_missed") and now >= qualify_deadline(save, today, now.tzinfo))


def _good_day(save: dict, d: date) -> bool:
    return bool(finished_on(save, d) or slice_worked(save, d) or C.attended_on(save, d))  # 📍 showing up counts


def _credit(save: dict, d: date) -> list[str]:
    """Day d counted: the streak grows, and every 7th day earns a shield."""
    save["day_streak"] = save.get("day_streak", 0) + 1
    save["best_day_streak"] = max(save.get("best_day_streak", 0), save["day_streak"])
    day(save, d)["settled"] = "ok"
    if SH.earn_shield(save):
        return [f"🛡️ {save['day_streak']}-day streak → you earned a **streak shield** "
                f"({save['shields']}/{SH.SHIELD_MAX}). It saves the streak from one zero day."]
    return []


def _credit_before_break(save: dict, d: date, since: date) -> list[str]:
    """Back from a vacation longer than the look-back: the good days just before it still count for the streak
    (nothing that old is ever charged)."""
    msgs, first = [], d
    while on_vacation(save, first - timedelta(days=1)):
        first -= timedelta(days=1)
    if first == d:
        return msgs
    for i in range(SETTLE_LOOKBACK_DAYS, 0, -1):
        x = first - timedelta(days=i)
        if x >= since and not peek_day(save, x).get("settled") and not is_rest(save, x) and _good_day(save, x):
            msgs += _credit(save, x)
    return msgs


def settle(save: dict, now: datetime, bank, make_safety_car) -> list[str]:
    """Apply zero-day and missed-qualifying consequences. Idempotent: safe to call on every load.

    bank(state, delta, reason) and make_safety_car(due: datetime) -> task are supplied by the app.
    """
    c, msgs = cfg(save), []
    today = gday(save, now)
    since = date.fromisoformat(save.setdefault("daily_since", today.isoformat()))
    d = max(since, today - timedelta(days=SETTLE_LOOKBACK_DAYS))
    charged, forgiven = 0, 0
    tm = save.get("timer")
    msgs += _credit_before_break(save, d, since)
    while d < today:
        if (tm and tm.get("start") and gday(save, datetime.fromisoformat(tm["start"])) <= d
                and now - datetime.fromisoformat(tm["start"]) < timedelta(hours=TIMER_MAX_H)):  # a forgotten timer holds nothing
            break  # 🏁 a session that started that day is still running: the day settles once it's logged
        if proof_window(save, d, now):
            break  # 🏁 something due that day can still be handed in on time, and would count for it
        e = day(save, d)
        if not e.get("settled"):
            if not is_rest(save, d) and not e.get("slices_settled") and (slices(save, d) or promised(save, d)):
                pen, lines = slice_penalty(save, d)
                e["slices_settled"] = True
                if pen:
                    bank(save, -pen, f"⏱️ Unfinished slices: {d:%a %b %d}")
                    msgs.append(f"### ⏱️ Blocks and promises not finished — {d:%A %b %d}\n" + "\n".join(f"- {x}" for x in lines)
                                + (f"\n\nTotal −{pen} (capped)" if pen == SLICE_PEN_CAP else ""))
            if is_rest(save, d):
                e["settled"] = "rest"
            elif _good_day(save, d):
                msgs += _credit(save, d)
            elif d.weekday() in WEEKEND or on_holiday(save, d):  # weekends and 🎄 holidays: an empty one costs nothing
                e["settled"] = "weekend"
            elif charged >= MAX_CHARGED_ZERO_DAYS:
                e["settled"] = "forgiven"
                forgiven += 1
            else:
                charged += 1
                shielded = SH.use_shield(save)
                lost = 0 if shielded else save.get("day_streak", 0)
                if not shielded:
                    save["day_streak"] = 0
                bank(save, -c["zero_day_penalty"], f"💀 Zero day: {d:%a %b %d}")
                save["car"]["condition"] = max(0, save["car"]["condition"] - c["zero_day_damage"])
                save["rival_heat"] = save.get("rival_heat", 0) + 1
                e["settled"] = "zero"
                msgs.append(f"### 💀 ZERO DAY — {d:%A %b %d}\nNothing finished. −{c['zero_day_penalty']} coins, "
                            f"−{c['zero_day_damage']}% car, rivals faster."
                            + (f" Your **{lost}-day streak is dead.**" if lost else "")
                            + (f" 🛡️ A **streak shield** saved your {save.get('day_streak', 0)}-day streak "
                               f"({save.get('shields', 0)} left)." if shielded else ""))
        d += timedelta(days=1)
    if forgiven:
        msgs.append(f"👋 Welcome back. {forgiven} more empty day(s) were forgiven — the comeback starts with "
                    "one small mission today.")

    e = day(save, today)
    if qualify_charge_due(save, now):
        e["q_missed"] = True
        bank(save, -c["qualify_penalty"], "🚦 Missed qualifying")
        save["rival_heat"] = save.get("rival_heat", 0) + 1
        due = max(datetime.combine(today, dtime(int(c["safety_car_hour"]), 0), now.tzinfo),
                  now + timedelta(hours=3))
        due = min(due, day_close(save, today, now.tzinfo))
        t = make_safety_car(due)
        t["mission_day"] = today.isoformat()
        save["tasks"].append(t)
        e["safety_car"] = t["id"]
        msgs.append(f"### 🚦 MISSED QUALIFYING\nNo mission by {c['qualify_by']}:00. −{c['qualify_penalty']} coins, "
                    f"rivals faster.\n\n🚨 **Safety car deployed:** 30 min of focused work by {due:%I:%M %p}. Timer time on "
                    f"anything counts, pit checks too, so your own mission (add it below) brings it in.")
    return msgs


SYNC_LOSS_DAYS = {"2026-10-31"}  # days a sync bug threw away your ticks: undone once, see make_good()


def make_good(save: dict, bank, DL) -> list[str]:
    """One-shot repair for a day whose ticks/journal were lost by a sync bug (the app showed an older copy of
    your save and settled the day from it). Refunds that day's penalties, restores the streaks and car, marks
    the dailies done (paid as normal) and lets you re-write that evening's journal for full coins."""
    msgs = []
    done = save.setdefault("made_good", [])
    for iso in SYNC_LOSS_DAYS:
        if iso in done:
            continue
        d = date.fromisoformat(iso)
        e = save.get("days", {}).get(iso)
        if not e or not e.get("settled"):
            continue  # not settled yet: nothing to undo (and today's fixes keep it from happening)
        done.append(iso)
        back, notes = 0, []
        tag_zero, tag_daily = f"💀 Zero day: {d:%a %b %d}", f"({d:%a})"
        for x in save.get("ledger", []):
            r = x.get("reason", "")
            if x.get("delta", 0) < 0 and (r == tag_zero or (r.startswith("🔁 Missed daily") and r.endswith(tag_daily))):
                back -= x["delta"]
                x["refunded"] = True  # no longer counts toward today's damage cap
        save["held"] = [h for h in save.get("held", []) if not (h.get("reason") == tag_zero or (
            h.get("reason", "").startswith("🔁 Missed daily") and h.get("reason", "").endswith(tag_daily)))]
        if e.get("settled") == "zero":
            save["car"]["condition"] = min(100, save["car"]["condition"] + cfg(save)["zero_day_damage"])
            save["rival_heat"] = max(0, save.get("rival_heat", 0) - 1)
            if not save.get("day_streak"):
                save["day_streak"] = save.get("best_day_streak", 0)
            notes += ["car repaired", f"day streak back to {save['day_streak']}"]
        e["settled"] = "weekend" if d.weekday() in WEEKEND else "ok"
        if back:
            bank(save, back, f"🛠️ Refund: sync bug lost {d:%a %b %d}")
        fixed = []
        for h in DL.habits(save):
            if DL.active_on(h, d) and DL.count(save, h["id"], d) < h["target"]:
                prior, k = 0, d - timedelta(days=1)  # the streak it had going in (from the days you claimed)
                while DL.claimed(save, h["id"], k) or (not DL.active_on(h, k) and k >= date.fromisoformat(h["start"])):
                    prior += DL.claimed(save, h["id"], k)
                    k -= timedelta(days=1)
                h["streak"] = max(h.get("streak", 0), prior)
                DL.log(save, d)[h["id"]] = h["target"]
                DL.claim(save, h["id"], d, bank, " (restored)")
                fixed.append(h["name"])
        save.setdefault("late_journal_ok", []).append(iso)
        msgs.append(f"🛠️ Sorry: a sync bug lost your {d:%A} ticks and then charged you for them. "
                    + ", ".join([f"+{back} refunded"] * bool(back) + notes + ([f"{', '.join(fixed)} marked done"]
                                                                              if fixed else []))
                    + f". Your {d:%A} journal didn't survive: write it again in Log → Journal (it pays in full).")
    return msgs


OUTAGE_DAYS = {"2026-10-28"}  # days the APP was down at the qualifying deadline — the player isn't charged for those


def excuse_outages(save: dict, bank) -> list[str]:
    """Undo a missed-qualifying charge on a day the app itself was unreachable. One-shot per day."""
    msgs = []
    for iso in OUTAGE_DAYS:
        e = save.get("days", {}).get(iso)
        if not e or not e.get("q_missed") or e.get("excused"):
            continue
        e["excused"] = True
        bank(save, cfg(save)["qualify_penalty"], "🛠️ Refund: app was down at qualifying")
        save["rival_heat"] = max(0, save.get("rival_heat", 0) - 1)
        sc = e.get("safety_car")
        save["tasks"] = [t for t in save["tasks"] if not (t["id"] == sc and t["status"] == "open")]
        msgs.append("🛠️ The app was down at the qualifying deadline. That's on the app, not you: the −"
                    f"{cfg(save)['qualify_penalty']} is refunded, the safety car is gone, and locking in still pays "
                    f"+{cfg(save)['qualify_fuel']}.")
    return msgs


def lock_in(save: dict, now: datetime, task_ids: list[str], start_at: str | None, bank) -> str:
    c, today = cfg(save), gday(save, now)
    e = day(save, today)
    first = not e.get("qualified")
    e.update({"qualified": True, "set_at": now.isoformat(), "start_at": start_at or e.get("start_at")})
    for t in save["tasks"]:
        if t["id"] in task_ids:
            t["mission_day"] = today.isoformat()
    if first and (not e.get("q_missed") or e.get("excused")):
        bank(save, c["qualify_fuel"], "⛽ Qualified on time")
        return f"🚦 **Qualified.** +{c['qualify_fuel']} fuel coins. Now go finish it."
    return "🚦 Mission locked in."


# ↩️ Sending a task back off today's mission. Plans change; procrastination shouldn't get a free exit:
#  - the mission can never drop under the qualifying hour (swap something in, or add a slice, first)
#  - free for SEND_BACK_GRACE min after you lock in (fixing a plan you just made), then it costs half the task's
#    penalty and you get SEND_BACK_MAX a day
#  - nothing you've already logged timer time on today, and nothing after SEND_BACK_CUTOFF (the evening is for finishing)
SEND_BACK_GRACE, SEND_BACK_MAX, SEND_BACK_CUTOFF = 30, 2, 18


def mission_minutes(save: dict, d: date, without: str | None = None) -> int:
    tasks = sum(int(t.get("minutes") or 30) for t in mission(save, d) if t["id"] != without
                and t.get("status") in ("open", "done", "redeemed"))
    return tasks + sum(int(s_["min"]) for s_ in slices(save, d))


def send_back_check(save: dict, t: dict, now: datetime) -> tuple[bool, str, int]:
    """(allowed, why not / what it'll cost, cost)."""
    d = gday(save, now)
    e = peek_day(save, d)
    if t.get("mission_day") != d.isoformat() or t.get("status") != "open":
        return False, "Not in today's open mission.", 0
    if any(x.get("task") == t["id"] and x.get("date") == d.isoformat() for x in save.get("focus_log", [])):
        return False, "You've already put timer time into it today: finish it.", 0
    need = min_mission_minutes(save)
    if e.get("qualified") and mission_minutes(save, d, without=t["id"]) < need:
        return False, f"Without it the mission drops under {need} min. Add something (or a ⏱️ slice) first.", 0
    set_at = datetime.fromisoformat(e["set_at"]) if e.get("set_at") else now
    if (now - set_at).total_seconds() <= SEND_BACK_GRACE * 60:
        return True, f"Free: you locked in under {SEND_BACK_GRACE} min ago.", 0
    if now.hour >= SEND_BACK_CUTOFF:
        return False, f"After {SEND_BACK_CUTOFF % 12 or 12} PM the mission is locked: finish it or let it ride.", 0
    used = int(e.get("sent_back", 0))
    if used >= SEND_BACK_MAX:
        return False, f"You've already sent {SEND_BACK_MAX} back today.", 0
    cost = max(5, round(int(t.get("penalty") or 20) * 0.5))
    return True, f"Costs {cost} (half its penalty) · {SEND_BACK_MAX - used - 1} more allowed today.", cost


def send_back(save: dict, t: dict, now: datetime, reason: str, bank) -> tuple[bool, str]:
    ok, why, cost = send_back_check(save, t, now)
    if not ok:
        return False, why
    if not reason.strip():
        return False, "Say why (one line)."
    e = day(save, gday(save, now))
    if cost:
        bank(save, -cost, f"↩️ Sent back: {t['title']}")
        e["sent_back"] = int(e.get("sent_back", 0)) + 1
    e.setdefault("sent_back_log", []).append({"title": t["title"][:80], "why": reason.strip()[:120], "cost": cost,
                                             "at": now.isoformat()})
    t.pop("mission_day", None)
    return True, f"↩️ **{t['title']}** is off today's mission" + (f" (−{cost})." if cost else " (free).")


# ⏳ Extensions cost a share of your bank, not of the task: 5% for the first on a task, 10% for the second… so it
# stings whatever you're sitting on. Floor: the old price (30% of the task's penalty). Cap: what giving up would cost
# you (its penalty + the reward you'd lose), so extending is never a worse deal than abandoning. An extended task
# leaves today's mission (it isn't today's anymore), as long as the mission keeps its qualifying hour.
EXT_BANK_PCT = 0.05


def extension_cost(save: dict, t: dict) -> tuple[int, int]:
    """(coins, percent of your bank)."""
    pct = round(EXT_BANK_PCT * 100 * (int(t.get("extensions") or 0) + 1))
    pen, rew = int(t.get("penalty") or 20), int(t.get("reward") or 0)
    floor, cap = -(-pen * 3 // 10), pen + rew
    return max(floor, min(cap, round(max(0, save.get("coins", 0)) * pct / 100))), pct


def activity_minutes(save: dict, d: date) -> int:
    """🏃 Minutes of real sessions you showed up for on d (commitments that count as an activity: coaching, a shift,
    training). They count toward the day's hour, so a day of showing up isn't a zero day for want of desk work."""
    return sum(int(c.get("minutes") or 60) for c in C.active_on(save, d))


def extension_holds(save: dict, t: dict, now: datetime) -> bool:
    """Is this task holding up today's hour (60 min)? Then an extension moves its deadline but not its place. Sessions
    you showed up for today count toward that hour."""
    d = gday(save, now)
    return (t.get("mission_day") == d.isoformat() and bool(peek_day(save, d).get("qualified"))
            and mission_minutes(save, d, without=t["id"]) + activity_minutes(save, d) < min_mission_minutes(save))


def extension_check(save: dict, t: dict, now: datetime) -> tuple[bool, str]:
    """You can always buy time. (Kept for callers: never refuses now.)"""
    return True, ""


def extend(save: dict, t: dict, now: datetime, hours: int, bank) -> tuple[bool, str]:
    ok, why = extension_check(save, t, now)
    if not ok:
        return False, why
    cost, pct = extension_cost(save, t)
    if save.get("coins", 0) < cost:
        return False, "Can't afford it. Guess you're doing it on time."
    bank(save, -cost, f"⏳ Extension: {t['title']}")
    dl = datetime.fromisoformat(t["deadline"])
    dl = dl if dl.tzinfo else dl.replace(tzinfo=now.tzinfo)
    t["deadline"] = (dl + timedelta(hours=hours)).isoformat()
    t["extensions"] = int(t.get("extensions") or 0) + 1
    held = extension_holds(save, t, now)  # checked before anything moves
    off = t.get("mission_day") == gday(save, now).isoformat() and not held
    if off:
        t.pop("mission_day", None)
    return True, (f"⏳ Extended to {datetime.fromisoformat(t['deadline']):%a %b %d, %I:%M %p} for {cost} 🪙. "
                  "Reward cut 15%." + (" It's off today's mission." if off else
                                       " It stays on today's mission: it's holding up your hour." if held else ""))


# 🔖 Bookmark: a paper can take more than one sitting. Stop partway and today's timer minutes on it count today (as a
# finished slice: they go toward the hour and keep the day from being a zero day), and the task moves to tomorrow with
# no fee and no reward cut. Its timer minutes carry over, so tomorrow picks up where you stopped. Guards: real time
# first (BOOKMARK_MIN today), once a day, BOOKMARK_MAX times per task.
BOOKMARK_MIN, BOOKMARK_MAX = 20, 3


def bookmark_check(save: dict, t: dict, now: datetime) -> tuple[bool, str]:
    if t.get("status") != "open":
        return False, "Only open tasks."
    d = gday(save, now)
    if d.isoformat() in (t.get("bookmarks") or []):
        return False, "Already bookmarked today. It's on tomorrow."
    if len(t.get("bookmarks") or []) >= BOOKMARK_MAX:
        return False, f"Bookmarked {BOOKMARK_MAX} times already: this sitting finishes it."
    got = slice_logged(save, t["id"], d)
    if got < BOOKMARK_MIN:
        return False, f"Put {BOOKMARK_MIN} min on the timer on it today first ({got:.0f} so far)."
    return True, f"{got:.0f} min today count toward today."


def bookmark(save: dict, t: dict, now: datetime, where: str) -> tuple[bool, str]:
    ok, why = bookmark_check(save, t, now)
    if not ok:
        return False, why
    d = gday(save, now)
    got = int(slice_logged(save, t["id"], d))
    sl = next((x for x in peek_day(save, d).get("slices", []) if x["tid"] == t["id"]), None)
    if not sl:  # today's minutes become a slice already met (an existing slice keeps its own size)
        add_slice(save, d, t, got)
    if t.get("mission_day") == d.isoformat():
        t.pop("mission_day", None)
    tomorrow = day_close(save, d + timedelta(days=1), now.tzinfo)
    if datetime.fromisoformat(t["deadline"]) < tomorrow:
        t["deadline"] = tomorrow.isoformat()
    t.setdefault("bookmarks", []).append(d.isoformat())
    t["bookmark"] = where.strip()[:160]
    left = max(0, int((t.get("minutes") or 60) - float(t.get("focus_min") or 0)))
    return True, (f"🔖 **Bookmarked.** {got} min count today; it's due tomorrow by {tomorrow:%I:%M %p}, no fee. "
                  f"Your {int(float(t.get('focus_min') or 0))} min carry over" + (f", about {left} to go." if left else "."))


# 🔁 Tried, but it's blocked: things you can't finish alone (a reply, a payment that bounced, an office that was
# closed). You did your part, so the attempt counts today as a small finished item (a quarter of the reward, keeps
# the mission and the day streak honest), and the task comes back on a retry day of your choosing with no fee.
# Guards: you write what you did and what it's waiting on, once a day per task, 3 tries per task, a week out at most.
BLOCK_MAX, BLOCK_CREDIT, BLOCK_DAYS = 3, 0.25, 7


def blocked_check(save: dict, t: dict, now: datetime) -> tuple[bool, str]:
    if t.get("status") != "open":
        return False, "Only open tasks."
    if t.get("tried_on") == gday(save, now).isoformat():
        return False, "Already logged a try today. Retry on the day you picked."
    if int(t.get("retries") or 0) >= BLOCK_MAX:
        return False, f"Tried {BLOCK_MAX} times already. Finish it, extend it, or remove it with a reason."
    return True, f"{BLOCK_MAX - int(t.get('retries') or 0)} tries left on this task."


def tried_blocked(save: dict, t: dict, now: datetime, did: str, waiting: str, retry: date, bank,
                  new_id: str) -> tuple[bool, str]:
    ok, why = blocked_check(save, t, now)
    if not ok:
        return False, why
    if len(did.strip()) < 10 or len(waiting.strip()) < 3:
        return False, "Say what you did (10+ characters) and what it's waiting on."
    today = gday(save, now)
    if not today < retry <= today + timedelta(days=BLOCK_DAYS):
        return False, f"Pick a retry day from tomorrow to {BLOCK_DAYS} days out."
    credit = max(1, round(int(t.get("reward") or 0) * BLOCK_CREDIT))
    on_mission = t.get("mission_day") == today.isoformat()
    save.setdefault("tasks", []).append({
        "id": new_id, "title": f"🔁 Tried: {t['title']}", "details": f"Waiting on: {waiting.strip()}", "goal_id": None,
        "deadline": now.isoformat(), "created": now.isoformat(), "completed_at": now.isoformat(),
        "difficulty": t.get("difficulty", "Quick"), "reward": credit, "earned": credit, "penalty": 0, "xp": 2,
        "consequence": "", "status": "done", "extensions": 0, "rejections": 0, "source": "attempt",
        "category": t.get("category"), "minutes": min(int(t.get("minutes") or 15), 15), "attempt_of": t["id"],
        "proof_note": did.strip(), "proof_kind": "attempt", "proof_detail": waiting.strip(),
        **({"mission_day": today.isoformat()} if on_mission else {})})
    bank(save, credit, f"🔁 Tried (blocked): {t['title']}")
    save["xp"] = save.get("xp", 0) + 2
    dl = datetime.fromisoformat(t["deadline"])
    dl = dl if dl.tzinfo else dl.replace(tzinfo=now.tzinfo)
    t["deadline"] = max(dl, day_close(save, retry, now.tzinfo)).isoformat()
    t["retries"] = int(t.get("retries") or 0) + 1
    t["tried_on"] = today.isoformat()
    t.setdefault("attempts", []).append({"at": now.isoformat(), "did": did.strip()[:200], "waiting": waiting.strip()[:120]})
    if on_mission:
        t.pop("mission_day", None)
    return True, (f"🔁 Logged the try on **{t['title']}** (+{credit} 🪙). It's back {retry:%a %b} {retry.day}"
                  f"{' and off today' + chr(39) + 's mission' if on_mission else ''}.")


def pit_stop(save: dict, now: datetime) -> bool:
    today = gday(save, now)
    if is_rest(save, today) or pit_stops_used(save, today) >= cfg(save)["pit_stops_per_week"]:
        return False
    day(save, today)["pit_stop"] = True
    return True
