"""
📍 Commitments: showing up for the things you said you'd be at. No Streamlit imports.

Three kinds:
  weekly  🔁  a fixed slot every week (Taekwondo Thu 7 PM). Check in from 20 min before to 15 min after the start;
              later than that (but before it ends) is a late check-in: half pay.
  quota   🎯  "the office 3× a week": any allowed day counts. Tap in, tap out once you've stayed long enough.
              Settled when the week (Mon–Sun) ends: each missing visit costs.
  oneoff  📌  one date and time (a club event, a hang out, a side quest). Settled once.

Stakes, per commitment:
  red     🔴  people count on me (coaching, volunteering): pays well, a flake costs 2× and adds rival heat
  yellow  🟡  normal: a flake costs 1×
  green   🟢  bonus only: coins if you go, nothing if you don't (fun plans never turn into chores)

Check-in, two ways (per commitment):
  tick  ✅  the default: a checklist. Tick "went · on time" or "went · late" any time from 20 min before it starts
            until your day ends (so you can tick it once you're home). Honour system.
  pin   📍  location or photo, as below.
Proof by pin: with a pin dropped at the venue, the phone's location is compared to it right then: only the
distance is kept, never your coordinates. No pin, or no location: a photo works. Cancelling 3+ h ahead with a reason
is free (3 a month); later than that costs half. A flake (no check-in, no notice) costs and resets the streak.
Everything that costs or pays scales with your level factor, so it never gets easier the better you get.

🔗 Links (optional, any kind; the to-do link is for quotas):
  goal_id   🗺️  the commitment belongs to a goal: its sessions show on the goal card, and a session task made from
               the to-do link (below) is filed under that goal.
  todo      📝  "put it on my to-do list on session days": on an allowed day while the week still needs visits, a
               to-do "🎯 <name>" appears (length = the stay). It's a normal to-do, so it's offered when you qualify
               and can be a focus block or a task. Finishing it (ticking it, finishing the task, or the focus block's
               timer) counts that day's visit by itself. Left undone as a to-do (or a focus block, which goes back to
               the to-do list), it just leaves at the end of the day: the quota settles the week as usual, so a skipped
               session doesn't cost twice. (Made into a task due tonight, it's a task like any other.)
"""
from __future__ import annotations

import copy
import math
import uuid
from datetime import date, datetime, timedelta

KINDS = {"weekly": "🔁 Every week", "quota": "🎯 Weekly quota", "oneoff": "📌 One-off"}
STAKES = {
    "red": {"label": "🔴 People count on me", "pay": 40, "flake": 80},
    "yellow": {"label": "🟡 Normal", "pay": 30, "flake": 40},
    "green": {"label": "🟢 Bonus only", "pay": 20, "flake": 0},
}
EARLY_MIN = 20            # check-in opens this long before the start
ON_TIME_MIN = 15          # up to this long after the start still counts as on time
CANCEL_AHEAD_H = 3        # cancel at least this far ahead (with a reason) and it's free
FREE_CANCELS_PER_MONTH = 3
LATE_FORGIVE_DAYS = 30    # one late check-in in this window keeps the streak
PIN_RADIUS_M = 250
STAY_DEFAULT = 120        # quota visits: minutes you have to stay (0 = the tap-in counts)
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
PROOF = {"tick": "✅ Just tick it", "pin": "📍 Location or photo"}


def proof(c: dict) -> str:
    return c.get("proof") if c.get("proof") in PROOF else "tick"


def closes(save: dict, c: dict, start: datetime) -> datetime:
    """When this slot can no longer be checked in (and a no-show settles): when it ends, or, for a ✅ tick commitment,
    when your day ends (midnight, or the 🌙 Day-ends-at hour)."""
    end = window(c, start)[2]
    if proof(c) != "tick":
        return end
    eod = datetime.combine(start.date() + timedelta(days=1), datetime.min.time(), start.tzinfo)
    return max(end, eod + timedelta(hours=max(0, min(3, int((save.get("settings") or {}).get("day_end") or 0)))))


def items(save: dict, active_only: bool = True) -> list[dict]:
    xs = save.setdefault("commitments", [])
    return [c for c in xs if c.get("active", True)] if active_only else xs


def get(save: dict, cid: str) -> dict | None:
    return next((c for c in items(save, False) if c["id"] == cid), None)


def add(save: dict, name: str, kind: str, stakes: str, now: datetime, *, days=None, time="19:00", minutes=90,
        on=None, per_week=3, stay=STAY_DEFAULT, travel=20, proof_=None, goal_id=None, todo=False) -> dict:
    c = {"id": uuid.uuid4().hex[:10], "name": name.strip()[:60], "kind": kind, "stakes": stakes,
         "days": sorted(days or ([0, 1, 2, 3, 4] if kind == "quota" else [])), "time": time, "minutes": int(minutes),
         "date": on.isoformat() if on else None, "per_week": int(per_week), "stay": int(stay), "travel": int(travel),
         "pin": None, "radius": PIN_RADIUS_M, "active": True, "created": now.isoformat(), "streak": 0, "best": 0}
    if proof_ in PROOF:
        c["proof"] = proof_
    if goal_id:
        c["goal_id"] = goal_id
    if todo and kind == "quota":
        c["todo"] = True
    items(save, False).append(c)
    return c


def _key(cid: str, d: date) -> str:
    return f"{cid}|{d.isoformat()}"


def rec(save: dict, cid: str, d: date) -> dict | None:
    return save.get("attendance", {}).get(_key(cid, d))


def _set(save: dict, cid: str, d: date, **kw) -> dict:
    r = save.setdefault("attendance", {}).setdefault(_key(cid, d), {})
    r.update(kw)
    return r


def paused(c: dict, d: date) -> bool:
    """⏸️ Paused through c['paused_until'] (a season break): no sessions, no flakes, no quota, streak kept."""
    return bool(c.get("paused_until")) and d.isoformat() <= c["paused_until"]


def start_on(c: dict, d: date, tz) -> datetime | None:
    """When a weekly / one-off commitment starts on day d (None if it doesn't happen that day, or it's ⏸️ paused)."""
    if paused(c, d):
        return None
    if c["kind"] == "weekly" and d.weekday() not in c["days"]:
        return None
    if c["kind"] == "oneoff" and c.get("date") != d.isoformat():
        return None
    if c["kind"] == "quota":
        return None
    hh, mm = (int(x) for x in c["time"].split(":"))
    return datetime.combine(d, datetime.min.time(), tz).replace(hour=hh, minute=mm)


def window(c: dict, start: datetime) -> tuple[datetime, datetime, datetime]:
    """(check-in opens, on-time cutoff, it's over)."""
    end = start + timedelta(minutes=max(15, int(c.get("minutes") or 60)))
    return start - timedelta(minutes=EARLY_MIN), start + timedelta(minutes=ON_TIME_MIN), max(end, start + timedelta(minutes=ON_TIME_MIN))


def counts_from(c: dict) -> date:
    """🌱 Warm-up: a commitment's stakes start the Monday after you add it (added on a Monday: that day).
    Before that, check-ins still pay and build the streak, but a miss costs nothing."""
    d = datetime.fromisoformat(c["created"]).date()
    return d + timedelta(days=(7 - d.weekday()) % 7)


def warming_up(c: dict, d: date) -> bool:
    return d < counts_from(c)


def created_before(c: dict, when: datetime) -> bool:
    return datetime.fromisoformat(c["created"]) <= when


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Haversine, metres."""
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def verify(c: dict, fix: dict | None, photo: bool) -> tuple[bool, str, float | None]:
    """Is this check-in proven? A location fix near the pin, or a photo. Returns (ok, how, distance)."""
    if fix and c.get("pin") and fix.get("lat") is not None:
        d = distance_m((fix["lat"], fix["lon"]), (c["pin"]["lat"], c["pin"]["lon"]))
        slack = min(float(fix.get("acc") or 0), 150.0)
        if d <= c.get("radius", PIN_RADIUS_M) + slack:
            return True, "location", round(d)
        if photo:
            return True, "photo", round(d)
        return False, f"you're {d / 1000:.1f} km from the pin" if d >= 1000 else f"you're {d:.0f} m from the pin", round(d)
    if photo:
        return True, "photo", None
    if not c.get("pin"):
        return False, "no pin for this place yet: add a photo (or drop a pin once you're there)", None
    return False, "couldn't get your location: add a photo instead", None


def _streak_after(c: dict, status: str, when: datetime) -> None:
    if status == "attended":
        c["streak"] = int(c.get("streak", 0)) + 1
    elif status == "late":
        last = c.get("last_late")
        if last and (when - datetime.fromisoformat(last)).days < LATE_FORGIVE_DAYS:
            c["streak"] = 0
        else:
            c["streak"] = int(c.get("streak", 0)) + 1
        c["last_late"] = when.isoformat()
    elif status == "flaked":
        c["streak"] = 0
    c["best"] = max(int(c.get("best", 0)), int(c.get("streak", 0)))


def check_in(save: dict, c: dict, now: datetime, how: str, dist: float | None, bank, lf: float,
             late: bool | None = None, day: date | None = None) -> tuple[bool, str]:
    """📍 For weekly / one-off: on time or late (half pay). For quotas: tap in (and the stay clock starts).
    ✅ A tick says itself whether you were on time (late=…), and can be for a slot earlier today (day=…)."""
    d = day or now.date()
    if c["kind"] == "quota":
        r = rec(save, c["id"], d) or {}
        if r.get("status") in ("in", "visit"):
            return False, "Already checked in today."
        if c.get("days") and d.weekday() not in c["days"]:
            return False, f"{c['name']} only counts on {', '.join(WD[i] for i in c['days'])}."
        _set(save, c["id"], d, status="in", at=now.isoformat(), how=how, dist=dist)
        if not int(c.get("stay") or 0) or how == "tick":  # ✅ a tick counts the visit straight away
            return check_out(save, c, now, bank, lf)
        return True, f"📍 Checked in at {c['name']}. Stay {c['stay']} min and tap out to count the visit."
    start = start_on(c, d, now.tzinfo)
    if not start:
        return False, f"{c['name']} isn't on today."
    opens, on_time, end = window(c, start)
    r = rec(save, c["id"], d) or {}
    if r.get("status"):
        return False, f"Already {r['status']} for today."
    if now < opens:
        return False, f"Check-in opens at {opens:%I:%M %p}".replace(" 0", " ") + "."
    if now > closes(save, c, start):
        return False, "It's over: too late to check in."
    status = ("late" if late else "attended") if late is not None else "attended" if now <= on_time else "late"
    pay = round(STAKES[c["stakes"]]["pay"] * lf * (1 if status == "attended" else 0.5))
    _set(save, c["id"], d, status=status, at=now.isoformat(), how=how, dist=dist, paid=pay)
    _streak_after(c, status, now)
    bank(save, pay, f"📍 {c['name']}" + (" (late)" if status == "late" else ""))
    if status == "attended":
        return True, f"📍 **{c['name']}**: you showed up. +{pay} · 🔥 {c['streak']} in a row."
    return True, f"📍 **{c['name']}**: late, but here. +{pay} (half)." + (
        " Streak kept (once a month)." if c["streak"] else " That's the second late this month: streak reset.")


def check_out(save: dict, c: dict, now: datetime, bank, lf: float) -> tuple[bool, str]:
    """🎯 Quota visits: tap out; the visit counts once you've stayed long enough."""
    d = now.date()
    r = rec(save, c["id"], d) or {}
    if r.get("status") != "in":
        return False, "Not checked in."
    stayed = (now - datetime.fromisoformat(r["at"])).total_seconds() / 60
    need = 0 if r.get("how") == "tick" else int(c.get("stay") or 0)
    if stayed < need:
        return False, f"{stayed:.0f} of {need} min so far: stay a bit longer for it to count."
    pay = round(STAKES[c["stakes"]]["pay"] * lf)
    _set(save, c["id"], d, status="visit", out=now.isoformat(), stay=round(stayed), paid=pay)
    bank(save, pay, f"📍 {c['name']} visit")
    done, target, _, _ = quota_week(save, c, d)
    return True, f"📍 **{c['name']}** visit counted ({done}/{target} this week). +{pay}"


def cancel(save: dict, c: dict, d: date, now: datetime, reason: str, bank, lf: float) -> tuple[bool, str]:
    """Cancel one occurrence. 3+ h ahead with a reason: free (FREE_CANCELS_PER_MONTH a month). Later: half a flake."""
    start = start_on(c, d, now.tzinfo)
    if not start or (rec(save, c["id"], d) or {}).get("status"):
        return False, "Nothing to cancel."
    if not reason.strip():
        return False, "Say why (one line)."
    month = now.strftime("%Y-%m")
    used = sum(1 for k, r in save.get("attendance", {}).items()
               if r.get("status") == "cancelled" and r.get("free") and (r.get("at") or "")[:7] == month)
    ahead = (start - now).total_seconds() / 3600
    free = (ahead >= CANCEL_AHEAD_H and used < FREE_CANCELS_PER_MONTH) or warming_up(c, d)
    cost = 0 if free else round(STAKES[c["stakes"]]["flake"] * lf * 0.5)
    _set(save, c["id"], d, status="cancelled", at=now.isoformat(), reason=reason.strip()[:120], free=free, cost=cost)
    if cost:
        bank(save, -cost, f"📍 Late cancel: {c['name']}")
    if free:
        return True, f"Cancelled {c['name']} ({FREE_CANCELS_PER_MONTH - used - 1} free cancels left this month). Streak kept."
    why = "under 3 h before" if ahead < CANCEL_AHEAD_H else "free cancels used up this month"
    return True, f"Cancelled {c['name']}, {why}: −{cost}. Streak kept, since you said so instead of flaking."


def week_of(d: date) -> tuple[date, date]:
    s = d - timedelta(days=d.weekday())
    return s, s + timedelta(days=6)


def quota_week(save: dict, c: dict, d: date) -> tuple[int, int, date, date]:
    s, e = week_of(d)
    done = sum(1 for i in range(7) if (rec(save, c["id"], s + timedelta(days=i)) or {}).get("status") == "visit")
    return done, int(c.get("per_week") or 1), s, e


def quota_pace(save: dict, c: dict, d: date) -> tuple[int, int]:
    """(visits still needed this week, allowed days left including today)."""
    done, target, s, e = quota_week(save, c, d)
    days_left = sum(1 for i in range((e - d).days + 1) if not c.get("days") or (d + timedelta(days=i)).weekday() in c["days"])
    if (rec(save, c["id"], d) or {}).get("status") == "visit":
        days_left -= 1
    return max(0, target - done), max(0, days_left)


def _away(save: dict, d) -> bool:
    """🏖️ On vacation that day (a booked range in save['vacations'])."""
    iso = d.isoformat()
    return any(v["start"] <= iso <= v["end"] and not v.get("cancelled") for v in save.get("vacations", []))


def settle(save: dict, now: datetime, bank, lf: float) -> list[str]:
    """Close what's over: flakes for missed weekly / one-off slots, quota weeks that ended short.
    Looks back from the last settle (never before a commitment was created). Returns messages."""
    msgs = []
    last = datetime.fromisoformat(save["commit_settled"]) if save.get("commit_settled") else now - timedelta(days=1)
    last = max(last, now - timedelta(days=21))
    for c in items(save, False):
        if not c.get("active", True) and c["kind"] != "oneoff":
            continue  # 🗑️ removed: it stops counting (a removed quota used to be charged every Sunday)
        made = datetime.fromisoformat(c["created"])
        if c["kind"] in ("weekly", "oneoff"):
            d = max(last, made).date()
            while d <= now.date():
                st_ = start_on(c, d, now.tzinfo)
                if st_ and st_ >= made:
                    end = closes(save, c, st_)  # ✅ tick commitments stay open until your day ends
                    if last < end <= now and not (rec(save, c["id"], d) or {}).get("status") and _away(save, d):
                        _set(save, c["id"], d, status="cancelled", at=end.isoformat(), why="🏖️ vacation")
                    elif last < end <= now and not (rec(save, c["id"], d) or {}).get("status") and warming_up(c, d):
                        _set(save, c["id"], d, status="warmup", at=end.isoformat())  # 🌱 doesn't count yet
                    elif last < end <= now and not (rec(save, c["id"], d) or {}).get("status"):
                        cost = round(STAKES[c["stakes"]]["flake"] * lf)
                        _set(save, c["id"], d, status="flaked", at=end.isoformat(), cost=cost)
                        _streak_after(c, "flaked", end)
                        if cost:
                            bank(save, -cost, f"📍 Flaked: {c['name']} ({d:%a %b} {d.day})")
                            save["rival_heat"] = save.get("rival_heat", 0) + 1
                            msgs.append(f"📍 **Flaked on {c['name']}** ({d:%a}): no check-in, no notice. −{cost}, "
                                        "streak reset, rivals +1 heat.")
                        else:
                            msgs.append(f"📍 Skipped {c['name']} ({d:%a}). Bonus only, so no cost.")
                    if c["kind"] == "oneoff" and end <= now:
                        c["active"] = False  # done with: drops off the list
                d += timedelta(days=1)
        else:  # quota: weeks that ended (Sunday 23:59) since the last settle
            s, e = week_of(max(last, made).date())
            while True:
                end = datetime.combine(e + timedelta(days=1), datetime.min.time(), now.tzinfo)
                if end > now:
                    break
                if last < end and end > made:
                    done, target, _, _ = quota_week(save, c, s)
                    miss = max(0, target - done)
                    first_week = counts_from(c) > s  # 🌱 the week it was added in doesn't count
                    away = sum(1 for i in range(7) if _away(save, s + timedelta(days=i))
                               or paused(c, s + timedelta(days=i)))  # 🏖️/⏸️ fewer days, fewer visits
                    miss = max(0, target - done - round(target * away / 7)) if away else miss
                    if miss and not first_week:
                        cost = round(STAKES[c["stakes"]]["flake"] * lf * 0.5 * miss)
                        c["streak"] = 0
                        if cost:
                            bank(save, -cost, f"📍 {c['name']}: {done}/{target} for the week of {s:%b} {s.day}")
                            msgs.append(f"📍 **{c['name']}**: {done}/{target} visits last week. −{cost}, streak reset.")
                    elif not miss:
                        c["streak"] = int(c.get("streak", 0)) + 1
                        c["best"] = max(int(c.get("best", 0)), c["streak"])
                s, e = s + timedelta(days=7), e + timedelta(days=7)
    save["commit_settled"] = now.isoformat()
    return msgs


def charge_due(save: dict, now: datetime) -> bool:
    """Would settle() flake a slot or close a short quota week right now? Tried on a copy; the save isn't touched."""
    trial = dict(save, commitments=copy.deepcopy(save.get("commitments", [])),
                 attendance=copy.deepcopy(save.get("attendance", {})))
    return bool(settle(trial, now, lambda *a: None, 1.0))


def counts(c: dict) -> bool:
    """🏃 Does showing up count as an activity for the day (keeps it from being a zero day)? Real sessions do by
    default (a shift, coaching, taekwondo, the gym); a weekly quota like "the office 3×" doesn't: being at a desk
    means nothing until actual work happens. Switchable per commitment."""
    return bool(c["counts"]) if "counts" in c else c.get("kind") != "quota"


def active_on(save: dict, d: date) -> list[dict]:
    """The commitments you showed up for on d that count as an activity."""
    iso, by = d.isoformat(), {c["id"]: c for c in save.get("commitments", [])}
    return [by[k.split("|")[0]] for k, r in save.get("attendance", {}).items()
            if k.endswith("|" + iso) and r.get("status") in ("attended", "late", "visit")
            and k.split("|")[0] in by and counts(by[k.split("|")[0]])]


def attended_on(save: dict, d: date) -> bool:
    """Showing up (for a commitment that counts as an activity) is a finish for the day streak (not toward qualifying)."""
    return bool(active_on(save, d))


def upcoming(save: dict, now: datetime, days: int = 7) -> list[tuple[dict, datetime]]:
    """Weekly / one-off slots from now on, soonest first (today's still-open ones included)."""
    out = []
    for c in items(save):
        for i in range(days + 1):
            d = now.date() + timedelta(days=i)
            st_ = start_on(c, d, now.tzinfo)
            if st_ and closes(save, c, st_) >= now:
                out.append((c, st_))
    return sorted(out, key=lambda x: x[1])


def rate(save: dict, c: dict, today: date, weeks: int = 8) -> tuple[int, int]:
    """(showed up, counted) over the last `weeks` weeks: cancellations don't count either way."""
    since = today - timedelta(weeks=weeks)
    got = tot = 0
    for k, r in save.get("attendance", {}).items():
        cid, iso = k.split("|")
        if cid != c["id"] or iso < since.isoformat():
            continue
        if r.get("status") in ("attended", "late", "visit"):
            got += 1
            tot += 1
        elif r.get("status") == "flaked":
            tot += 1
    return got, tot


# ─────────────── 🔗 links: a goal, and the to-do on session days ───────────────
TODO_MARK = "🎯 "


def goal_of(save: dict, c: dict) -> dict | None:
    gid = c.get("goal_id")
    return next((g for g in save.get("goals", []) if g.get("id") == gid), None) if gid else None


def link_label(save: dict, c: dict) -> str:
    """"🗺️ GAC · 📝 to-do on session days", or "" with no links."""
    parts = []
    g = goal_of(save, c)
    if g:
        parts.append(f"🗺️ {g.get('title', '')[:40]}")
    elif c.get("goal_id"):
        parts.append("🗺️ (goal gone)")
    if c.get("todo") and c.get("kind") == "quota":
        parts.append("📝 to-do on session days")
    return " · ".join(parts)


def sessions(save: dict, c: dict) -> int:
    """Visits / check-ins ever counted for c (for the goal card)."""
    pre = c["id"] + "|"
    return sum(1 for k, r in save.get("attendance", {}).items()
               if k.startswith(pre) and r.get("status") in ("attended", "late", "visit"))


def for_goal(save: dict, gid: str) -> list[dict]:
    return [c for c in items(save) if c.get("goal_id") == gid]


def _linked_cid(x: dict) -> tuple[str | None, str | None]:
    """(commitment id, day) a to-do or task stands for, or (None, None)."""
    src = x if x.get("commit_id") else (x.get("from_todo") or {})
    return src.get("commit_id"), src.get("commit_day")


def _count_visit(save: dict, c: dict, d: date, at: datetime, how: str, bank, lf: float, src: str) -> str | None:
    """Count a quota visit for day d (paid like a tap-out). None if that day already has one."""
    if (rec(save, c["id"], d) or {}).get("status") == "visit":
        return None
    pay = round(STAKES[c["stakes"]]["pay"] * lf)
    _set(save, c["id"], d, status="visit", at=at.isoformat(), out=at.isoformat(), how=how, src=src, paid=pay)
    bank(save, pay, f"📍 {c['name']} visit")
    done, target, _, _ = quota_week(save, c, d)
    return f"📍 **{c['name']}** counted from your {how} ({done}/{target} this week). +{pay}"


def sync_links(save: dict, now: datetime, bank, lf: float, today: date | None = None) -> list[str]:
    """🔗 Run with the other settles. (1) Linked to-dos you ticked, and tasks / focus blocks made from them that you
    finished, count that day's quota visit. (2) Session tasks get the commitment's goal. (3) Today's to-do appears on
    an allowed day while the week still needs visits, and leaves once the day's counted, the week's met, or the day's
    over. Returns messages."""
    today = today or now.date()
    msgs = []
    by = {c["id"]: c for c in items(save, False)}
    todos = save.setdefault("todos", [])
    for x in list(todos) + list(save.get("tasks", [])):  # (1) finished linked work counts
        cid, day = _linked_cid(x)
        c = by.get(cid or "")
        if not c or x.get("commit_counted") or c.get("kind") != "quota":
            continue
        is_task = "deadline" in x
        if is_task:
            if not x.get("goal_id") and c.get("goal_id") and x.get("status") == "open":  # (2)
                x["goal_id"] = c["goal_id"]
            if x.get("status") != "done":
                continue
            at = datetime.fromisoformat(x.get("completed_at") or now.isoformat())
            how = "focus block" if x.get("todo_block") else "task"
        else:
            if not x.get("done"):
                continue
            at = datetime.fromisoformat(x.get("done_at") or now.isoformat())
            how = "to-do"
        x["commit_counted"] = True
        d = date.fromisoformat(day) if day else at.date()
        m = _count_visit(save, c, d, at, how, bank, lf, x.get("id", ""))
        if m:
            msgs.append(m)
    keep = []
    for x in todos:  # (3a) stale or no-longer-needed linked to-dos leave (done ones stay as the record)
        cid, day = _linked_cid(x)
        c = by.get(cid or "")
        if cid and not x.get("done"):
            need = week_need(save, c, today)[2] if c and c.get("active", True) and c.get("todo") else 0
            counted = c and (rec(save, c["id"], today) or {}).get("status") in ("in", "visit")
            if day != today.isoformat() or not need or counted:
                continue
        keep.append(x)
    todos[:] = keep
    for c in items(save):  # (3b) today's to-do
        if c.get("kind") != "quota" or not c.get("todo") or paused(c, today) or _away(save, today):
            continue
        if c.get("days") and today.weekday() not in c["days"]:
            continue
        if not week_need(save, c, today)[2] or (rec(save, c["id"], today) or {}).get("status") in ("in", "visit"):
            continue
        have = [x for x in todos + [t for t in save.get("tasks", []) if t.get("status") in ("open", "done")]
                if _linked_cid(x) == (c["id"], today.isoformat())]
        if have:
            continue
        open_ = [x for x in todos if not x.get("done")]
        todos.insert(len(open_), {"id": uuid.uuid4().hex[:8], "title": f"{TODO_MARK}{c['name']}",
                                  "minutes": int(c.get("stay") or 0) or 45, "created": now.isoformat(),
                                  "commit_id": c["id"], "commit_day": today.isoformat()})
    return msgs


def week_need(save: dict, c: dict, d: date) -> tuple[int, int, int, int]:
    """(done, target after 🏖️/⏸️ days off, still needed, allowed days left incl. today that aren't days off), matching
    how settle() judges the week."""
    done, target, s, e = quota_week(save, c, d)
    off = sum(1 for i in range(7) if _away(save, s + timedelta(days=i)) or paused(c, s + timedelta(days=i)))
    eff = max(0, target - round(target * off / 7)) if off else target
    left = 0
    for i in range((e - d).days + 1):
        x = d + timedelta(days=i)
        if (not c.get("days") or x.weekday() in c["days"]) and not _away(save, x) and not paused(c, x):
            left += 1
    if (rec(save, c["id"], d) or {}).get("status") == "visit" and left:
        left -= 1
    return done, eff, max(0, eff - done), left


def pace_line(save: dict, c: dict, d: date) -> str:
    """"🎯 Spellbook session 1/3 this week · 2 left, 3 days to go" (for the Pit Wall and the brief)."""
    done, target, need, left = week_need(save, c, d)
    allowed = not c.get("days") or d.weekday() in c["days"]
    today = (rec(save, c["id"], d) or {}).get("status")
    if not need:
        tail = "✅ week done"
    elif warming_up(c, d):
        tail = f"🌱 warm-up week (stakes from {counts_from(c):%a %b} {counts_from(c).day})"
    elif need > left:
        tail = f"🔴 {need} left, only {left} day{'s' * (left != 1)} to go"
    elif need == left:
        tail = f"⚠️ {need} left, {left} day{'s' * (left != 1)} to go: every one counts"
    else:
        tail = f"{need} left · {left} days to go"
    if today == "visit":
        tail += " · ✅ today counted"
    elif allowed and need and today not in ("in",) and not _away(save, d):
        tail += " · today counts"
    return f"🎯 {c['name']} {done}/{target} this week · {tail}"


def pace_lines(save: dict, d: date) -> list[str]:
    return [pace_line(save, c, d) for c in items(save) if c.get("kind") == "quota" and not paused(c, d)]
