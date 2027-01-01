"""
⏰ Pre-scheduled phone alarms, delivered by ntfy's own server at exact times.

GitHub's cron drops most runs, so time-critical nags can't depend on it. Instead the app (and the nagger, as a backup)
works out every alarm for today and tomorrow, queues each on ntfy with a fixed sequence ID and a delivery time, and
cancels it the moment it stops applying (prayer logged, task finished, mission locked in, dailies done). Re-posting the
same sequence ID replaces the queued message, so the app and the nagger can both sync without double-buzzing.

  plan(save, now)            → every candidate alarm, each marked wanted or not
  sync(save, topic, now, M)  → posts/cancels the difference against M (seq → [ts, sig]); returns the updated M
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta

import dailies as DL
import commitments as C
import daily
import journal as J
import pomo as PM
import nudges as NU
import phone_log as PL
import prayers as PR
import voice as V
from notify import SERVER

MIN_LEAD = 20          # seconds: ntfy needs ≥10 s of delay; anything sooner is sent by the live nagger instead
HORIZON = timedelta(hours=47)
TASK_STAGES = [  # minutes before the deadline, priority, quiet-hours ok, title
    # 📈 they escalate: early ones arrive quietly (2 = no sound), only the last two are max (Time Sensitive on iOS)
    (6 * 60, 2, False, "🟡 6 hours left"),
    (2 * 60, 3, False, "🔴 2 HOURS LEFT"),
    (60, 4, False, "🔴 1 HOUR LEFT"),
    (30, 5, True, "☠️ 30 min. FINAL WARNING."),
    (10, 5, True, "☠️ 10 MIN"),
]
SOFT_BUDGET = 6  # 🎯 "nice to have" pushes a day (nudges, challenges, events, early task stages, journal…)
QUIET_AFTER_WORK = timedelta(minutes=45)  # no soft pushes this soon after a session ends
SOFT_KINDS = {"nudge", "ch", "ev", "qw", "qb", "lights"}  # (the journal has its own short ladder)
PRAYER_STAGES = [  # minutes before the window ends (None = when it opens), priority, title — 📈 escalating
    (None, 3, "🕌 {n} time"),
    (45, 3, "🕌 {n} ends in 45 min"),
    (20, 4, "⏳ {n} ends in 20 min"),
    (10, 5, "⏳ {n} ends in 10 min"),
    (0, 2, "🕌 {n} window closed"),
]
QUIET = (23, 7)
# 📓 Evening journal reminders, minutes after midnight of the day it's for (it locks at 4 AM the next morning):
# Priority stays ≤ 4 so a sleep Focus still
# silences the late ones.
# 🤫 Four a night, not fifteen: 9 PM, 11 PM, 1 AM, and the 3:45 last call (each only while it's still open).
JOURNAL_LADDER = [(21 * 60, 2), (23 * 60, 3), (25 * 60, 3), (27 * 60 + 45, 4)]


def _quiet(dt: datetime) -> bool:
    a, b = QUIET
    return dt.hour >= a or dt.hour < b


def _seq(*parts) -> str:
    return "dod" + hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:20]


def _hmin(minutes) -> str:
    """45 min · 1 h · 1 h 30 min (no decimal hours)."""
    m = int(round(minutes or 0))
    h, r = divmod(m, 60)
    return f"{r} min" if not h else f"{h} h" + (f" {r} min" if r else "")


def _hm(dt: datetime) -> str:
    return dt.strftime("%I:%M %p").lstrip("0")


# Tapping a notification opens the app on the section it's about (?to=…; see JUMPS in app.py)
TO = {"q": "mission", "qb": "mission", "qw": "mission", "z": "mission", "sl": "mission", "block": "mission",
      "task": "mission", "dl": "dailies", "pr": "dailies", "cm": "commit", "journal": "journal", "recap": "journal",
      "timer": "timer", "ch": "timer"}


def _alarm(key, at, title, msg, prio, tags, wanted, go=None, log=None):
    """go=(task id or 'new', minutes) adds a ▶️ Start button that opens the app with that timer running.
    log=[(label, line), …] adds buttons that log a daily right from the push (phone_log.py)."""
    return {"seq": _seq(*key), "at": at, "title": title, "message": msg, "priority": prio, "tags": tags,
            "wanted": bool(wanted), "go": go, "log": log or [], "to": TO.get(key[0]), "k": key[0],
            "stage": key[3] if key[0] == "task" and len(key) > 3 else None}


def _prayers(save: dict, d: date, now: datetime) -> list[dict]:
    hs = [h for h in DL.habits(save) if PR.is_prayer_daily(h) and DL.active_on(h, d)
          and (not h.get("end") or h["end"] > d.isoformat())]
    if not hs:
        return []
    h = hs[0]
    count = DL.count(save, h["id"], d)
    out = []
    for w in PR.windows(d, now.tzinfo, **PR.settings_of(save)):
        for mins, prio, title in PRAYER_STAGES:
            at = w["start"] if mins is None else w["end"] - timedelta(minutes=mins)
            if at < w["start"]:
                continue
            n = w["name"]
            if mins is None:
                msg = f"Window closes {_hm(w['end'])}. Prayer {w['i'] + 1} of {h['target']} today."
            elif mins == 0:
                msg = "It slipped. If you did pray, log it here or in the app so the streak math is right."
            else:
                msg = f"Not logged yet (prayer {w['i'] + 1} of {h['target']}). Pray now, then press and hold to log it."
            out.append(_alarm(("pr", d, n, mins), at, title.format(n=n), msg, prio, ["mosque"], count <= w["i"],
                              log=[("🕌 Prayed", PL.line(h["id"], "+1", d, f"pr-{n}"))]))  # once per prayer, any stage
    return out


def _daily_reminders(save: dict, d: date, now: datetime) -> list[dict]:
    """🔔 per-daily reminders. The i-th fires only if you've logged fewer than i+1 by then; +1 cancels it."""
    out, rest = [], "tasks" in save and daily.is_rest(save, d)
    for h in DL.habits(save):
        if PR.is_prayer_daily(h) or not DL.active_on(h, d) or (h.get("end") and h["end"] < d.isoformat()):
            continue
        times = DL.remind_times(h)
        if not times:
            continue
        count, n = DL.count(save, h["id"], d), int(h["target"])
        for i, hm in enumerate(times):
            hh, mm = (int(x) for x in hm.split(":"))
            at = datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=hh, minute=mm)
            k = min(i + 1, n)
            last = i == len(times) - 1
            msg = (("Last one for today — " if last else "") + f"#{k} of {n} should be done by now. Press and hold to log it."
                   if n > 1 else "Not done yet today. Press and hold to log it when it is.")
            out.append(_alarm(("rem", h["id"], d, hm), at, h["name"], msg, 3 if last else 2, ["bell"],  # 🤫 quiet
                              not rest and count < k,
                              log=[(f"{PL.emoji(h)} +1" if n > 1 else f"{PL.emoji(h)} Done",
                                    PL.line(h["id"], "+1", d, "r" + hm.replace(":", "")))]))
    return out


def _last_calls(save: dict, d: date, now: datetime) -> list[dict]:
    """🔁 8 PM and 10:30 PM, while a daily is open: what's missing, and a button per daily that fills in its day."""
    rest = daily.is_rest(save, d)
    stake, lines = DL.at_stake(save, d)
    open_ = [s["h"] for s in DL.today_status(save, d) if not s["done"]]
    out = []
    for hh, mm, prio, title in ((20, 0, 4, "🔁 Dailies still open"), (22, 30, 5, "🔁 LAST CALL on dailies")):
        out.append(_alarm(("dl", d, hh), datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=hh, minute=mm),
                          title, f"{' · '.join(lines)}\n−{stake} coins if they're not logged by 3 AM (log tonight's as you go).", prio,
                          ["repeat"], bool(stake) and not rest,
                          log=[(f"{PL.emoji(h)} All {h['target']}" if h["target"] > 1 else f"{PL.emoji(h)} Done",
                                PL.line(h["id"], f"={h['target']}", d, f"dl{hh}")) for h in open_[:2]]))
    return out


def daily_alarms(save: dict, now: datetime) -> list[dict]:
    """Every alarm that hangs on the dailies' counts, today and tomorrow (before vacation and other filters)."""
    out = []
    for d in (now.date(), now.date() + timedelta(days=1)):
        out += _prayers(save, d, now) + _daily_reminders(save, d, now) + (_last_calls(save, d, now) if "tasks" in save else [])
    return out


def _due_key(save: dict, t: dict, now: datetime) -> str:
    """The due time in an alarm's id. It's the one the app writes once you're back, so a push queued during a vacation
    keeps its id and isn't sent twice."""
    dl = daily.real_due(save, t, now)
    return t["deadline"] if dl == daily._dt(t["deadline"], now) else dl.isoformat()


def _tasks(save: dict, now: datetime) -> list[dict]:
    """The deadline ladder for each task (6 h → 10 min). The title names the task and the time left; the body is
    about where you actually are with it (📣 voice.py). Open tasks due at the same moment share one push per stage
    (the first of them carries it), instead of a pile of near-identical ones."""
    out, due = [], {}
    for t in save.get("tasks", []):
        if t.get("todo_block"):  # 🎯 a focus block on a to-do: no real deadline, so no countdown
            continue
        try:
            dl = daily.real_due(save, t, now)  # 🏖️ one due during a vacation counts down to the first day back
        except (KeyError, TypeError, ValueError):
            continue
        if now - timedelta(hours=1) < dl < now + HORIZON:
            due.setdefault(dl, []).append(t)
    for dl, ts in due.items():
        live = [t for t in ts if t.get("status") == "open"]
        lead = live[0] if live else None
        for t in ts:
            for mins, prio, loud, _title in TASK_STAGES:
                at = dl - timedelta(minutes=mins)
                if _quiet(at) and not loud:
                    continue
                day = at.date().isoformat()
                if lead is t and len(live) > 1:
                    title, msg = V.task_title(t["title"], mins, len(live) - 1), V.bundle_body(live, mins, day)
                else:
                    title, msg = V.task_title(t["title"], mins), V.task_body(t, mins, day)
                left_ = int(min(50, max(10, int(t.get("minutes") or 30) - int(float(t.get("focus_min") or 0)))))
                out.append(_alarm(("task", t["id"], _due_key(save, t, now), mins), at, title, msg, prio, ["rotating_light"],
                                  t is lead, (t["id"], left_)))  # only the lead carries the stage; the rest fold into it
    return out + _blocks(save, now)


def _blocks(save: dict, now: datetime) -> list[dict]:
    """🗺️ Booked roadmap time: a heads-up 10 min before, then 'it's time' with a ▶️ Start button."""
    out = []
    goals = {g["id"]: g.get("title", "") for g in save.get("goals", [])}
    for t in save.get("tasks", []):
        b = t.get("block") or ({"minutes": t.get("minutes") or 30} if t.get("start_set") else None)
        if not b or not t.get("scheduled"):  # booked roadmap time, or a start time you set in ↕ Arrange
            continue
        at = datetime.fromisoformat(t["scheduled"])
        at = at if at.tzinfo else at.replace(tzinfo=now.tzinfo)
        if not (now - timedelta(minutes=15) < at < now + HORIZON):
            continue
        g = goals.get(t.get("goal_id"), "")
        live = t.get("status") == "open" and not t.get("focus_min")
        for lead, prio, title, msg in (
                (10, 3, f"{'🗺️' if t.get('block') else '⏰'} In 10 min: {t['title']}", f"{b['minutes']} min booked at {_hm(at)}" + (f" for {g}." if g else ".")),
                (0, 4, f"▶️ Now: {t['title']}", f"Your {b['minutes']}-min block" + (f" for {g}" if g else "") + " starts now. "
                                                 "Tap ▶️ and the timer runs.")):
            out.append(_alarm(("block", t["id"], t["scheduled"], lead), at - timedelta(minutes=lead), title, msg,
                              prio, ["world_map"], live, (t["id"], b["minutes"])))
    return out


def _close_word(save: dict, d: date, tz) -> str:
    """🌙 When day d scores: "midnight", or "2 AM" with the day ending at 2."""
    close = daily.day_close(save, d, tz) + timedelta(minutes=1)
    return "midnight" if close.hour == 0 else close.strftime("%I %p").lstrip("0")


def _left_until(save: dict, d: date, tz, hh: int, mm: int) -> str:
    """Time left from hh:mm on day d until the day scores, e.g. "4 hours" or "2.5 hours"."""
    at = datetime.combine(d, datetime.min.time(), tz).replace(hour=hh, minute=mm)
    h = round((daily.day_close(save, d, tz) + timedelta(minutes=1) - at).total_seconds() / 3600, 1)
    return f"{h:g} hour{'s' * (h != 1)}"


def _day_facts(save: dict, d: date, at: datetime, close: str) -> str:
    """📊 Your own numbers for a zero-day push: last week's same day by this hour, and the streak on the line."""
    wk = d - timedelta(days=7)
    n = 0
    for t in save.get("tasks", []):
        ca = t.get("completed_at")
        if t.get("status") in ("done", "redeemed") and ca:
            try:
                c_ = datetime.fromisoformat(ca)
            except ValueError:
                continue
            c_ = c_ if c_.tzinfo else c_.replace(tzinfo=at.tzinfo)
            c_ = c_.astimezone(at.tzinfo)
            if c_.date() == wk and c_.time() <= at.time():
                n += 1
    bits = []
    if n:
        bits.append(f"Last {wk:%A} you'd finished {n} by now.")
    ds = int(save.get("day_streak") or 0)
    if ds >= 2:
        bits.append(f"Your {ds}-day streak ends at {close}.")
    return " ".join(bits)


def _day(save: dict, d: date, now: datetime) -> list[dict]:
    if "tasks" not in save:
        return []
    out, rest = [], daily.is_rest(save, d)
    c = daily.cfg(save)
    qd = daily.qualify_deadline(save, d, now.tzinfo)
    mid = _close_word(save, d, now.tzinfo)  # 🌙 when the day scores
    for mins, prio in ((60, 3), (30, 4), (10, 5)):
        title, msg = V.qualify(mins, _hm(qd), c["qualify_fuel"], c["qualify_penalty"], d.isoformat())
        out.append(_alarm(("q", d, mins), qd - timedelta(minutes=mins), title, msg, prio, ["vertical_traffic_light"],
                          not rest and not daily.qualified(save, d) and not daily.qualify_optional(d, save)))
    # 🗺️ booked roadmap time already qualifies you; still nudge to add the rest of the day (cancelled once you do)
    bk = daily.booked(save, d)
    extra = [t for t in daily.mission(save, d) if not t.get("block")]
    if bk:
        first = datetime.strptime(bk[0]["block"]["start"], "%H:%M").strftime("%I:%M %p").lstrip("0")
        for mins, title, msg in (
                (60, f"🚦 Booked: {len(bk)} block{'s' * (len(bk) != 1)} today", f"First at {first}. You're qualified, but "
                 f"is that the whole day? Add anything else to today's mission before {_hm(qd)}."),
                (15, "🚦 Anything else today?", "Your roadmap blocks are locked in. 30 seconds to add the rest of "
                                                "today's mission (emails, errands, the small stuff).")):
            out.append(_alarm(("qb", d, mins), qd - timedelta(minutes=mins), title, msg, 3, ["vertical_traffic_light"],
                              not rest and not extra))
    if daily.qualify_optional(d, save):  # weekends: no countdown, just two friendly offers (cancelled once you lock in)
        for hh, mm, title, msg in (
                (11, 30, "🚦 Weekend mission?", f"No deadline today: one 🎯 focus block any time pays +{c['qualify_fuel']} "
                                                "fuel and grows your streak."),
                (14, 30, "🚦 Still time for a weekend block", f"30 to 60 min on the timer and the +{c['qualify_fuel']} "
                                                              "fuel is yours. Skip it and your streak stands still.")):
            out.append(_alarm(("qw", d, hh), datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=hh, minute=mm),
                              title, msg, 3, ["vertical_traffic_light"],
                              not rest and not daily.qualified(save, d) and not daily.on_holiday(save, d)))  # 🎄 quiet
    zero = (not rest and d.weekday() not in daily.WEEKEND and not daily.finished_on(save, d)
            and not daily.slice_worked(save, d) and not C.attended_on(save, d))  # weekends optional; slices/showing up count
    for stage, (hh, mm, prio) in enumerate(((18, 0, 3), (20, 0, 4), (21, 30, 5))):
        at_ = datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=hh, minute=mm)
        title, msg = V.zero_day(stage, mid, _left_until(save, d, now.tzinfo, hh, mm), c["zero_day_penalty"], d.isoformat(),
                                _day_facts(save, d, at_, mid))
        out.append(_alarm(("z", d, hh), datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=hh, minute=mm),
                          title, msg, prio, ["warning"], zero))
    out += _last_calls(save, d, now)
    # ⏱️ committed slices still short: 8 PM and 10:30 PM, cancelled as soon as the timer covers them
    pen, lines = daily.slice_penalty(save, d)
    for hh, mm, prio, title in ((20, 0, 4, "⏱️ Blocks / promises still open"), (22, 30, 5, "⏱️ LAST CALL on blocks / promises")):
        out.append(_alarm(("sl", d, hh), datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=hh, minute=mm),
                          title, "\n".join(lines[:3]) + f"\n−{pen} coins at {mid} for the minutes you don't log.",
                          prio, ["stopwatch"], bool(pen) and not rest))
    # 🗓️ Sunday-evening weekly recap
    if d.weekday() == J.RECAP_DAY:
        r = J.recap(save, J.week_start(d), now.tzinfo, through=now.date())
        rat = datetime.combine(d, datetime.min.time(), now.tzinfo).replace(hour=J.RECAP_HOUR)
        out.append(_alarm(("recap", d), rat, "🗓️ Your week",
                          f"{_hmin(r['focus_min'])} focused · {r['done']} done · mood {J.mood_face(r['mood_avg'])}. "
                          "Log → Journal for the full recap.", 3, ["calendar"], True))
    return out


TIMER_SLOTS = 6  # pomodoro transitions queued ahead (break / back to work)


def _timer(save: dict, now: datetime) -> list[dict]:
    """⏱️ Buzz the phone when a running focus session ends, and at each pomodoro break / back-to-work, so you
    notice without looking at the screen or wearing headphones. Fixed slots: re-posting moves them; no running timer
    (or a pause) cancels them."""
    tm = save.get("timer")
    task = next((t for t in save.get("tasks", []) if tm and t.get("id") == tm.get("task_id")), None)
    title = (task or {}).get("title", "your session")
    park = now + timedelta(hours=40)  # where idle slots "live" so they stay inside the planning window
    end_a = _alarm(("timer", "end"), park, "🏁 Session done", "", 4, ["checkered_flag"], False)
    slots = [_alarm(("timer", "t", i), park, "☕ Break", "", 3, ["coffee"], False) for i in range(TIMER_SLOTS)]
    if not tm or tm.get("paused_at"):
        return [end_a] + slots
    work, brk = tm.get("work"), tm.get("brk")
    eff = PM.effective_elapsed(tm, now.timestamp())  # minutes on the clock so far
    if tm.get("flow"):  # 🌊 no finish line: one buzz at the check-in
        chk = now + timedelta(minutes=tm.get("check", 90) - eff)
        if chk > now:
            end_a.update(at=chk, wanted=True, title="🌊 Still flowing?",
                         message=f"{title}: {int(tm.get('check', 90))} min in. Tap 'keep going' in the app, or it logs up to here.")
        return [end_a] + slots
    wall = PM.wall_minutes(tm["planned"], work, brk)
    end = now + timedelta(minutes=wall - eff)
    if end > now:
        end_a.update(at=end, wanted=True, message=f"{title}: {tm['planned']} min done. Stop & log it — that's proof.")
    if work and brk:
        c, i, k = work + brk, 0, 0
        while i < TIMER_SLOTS and k < 40:
            gated = "pins" in tm  # breaks wait for a Pit in / Pit out tap in the app
            for off, ttl, msg in ((k * c + work, "🔧 Box, box" if gated else "☕ Break time",
                                   f"{work} min in. Tap Pit in when you're ready." if gated
                                   else f"{work} min in. Stand up, water, no phone."),
                                  ((k + 1) * c, "🟢 Pit out?" if gated else "🟢 Back to work",
                                   "Break's up. Tap Pit out to rejoin." if gated else "Break's over. Phone face-down, back to it.")):
                at = now + timedelta(minutes=off - eff)
                if now < at < end - timedelta(minutes=1) and i < TIMER_SLOTS:
                    slots[i].update(at=at, wanted=True, title=ttl, message=f"{title}: {msg}",
                                    tags=["coffee" if ("Break" in ttl or "Box" in ttl) else "green_circle"])
                    i += 1
            k += 1
    return [end_a] + slots


def _live(save: dict, now: datetime, prof: dict | None) -> list[dict]:
    """🎉 Live events and ⏱️ focus challenges, pushed the minute they start (not whenever the cron wakes up)."""
    import events as EV
    EV.set_profile(prof)  # same profile as the app and the nagger → the same schedule
    out, tz = [], now.tzinfo
    ev_claims, ch_claims = set(save.get("event_claims", [])), set(save.get("challenge_claims", []))
    for d in (now.date(), now.date() + timedelta(days=1)):
        for e in EV.todays(d, tz):
            out.append(_alarm(("ev", e["id"]), e["start"], f"🎉 {e['title']}", EV.push_text(e, e["start"]), 4,
                              ["tada"], e["id"] not in ev_claims))
        for ch in EV.focus_challenges(d, tz):
            out.append(_alarm(("ch", ch["id"]), ch["start"], "⏱️ FOCUS CHALLENGE — window open",
                              f"Start a {ch['minutes']}-min session before {_hm(ch['end'])} → "
                              f"{EV.prize_label(ch['kind'], ch['val'])}. Open the app, pick a task, hit Start.", 3,
                              ["stopwatch"], ch["id"] not in ch_claims, ("new", ch["minutes"])))
    return out


def _commitments(save: dict, now: datetime) -> list[dict]:
    """📍 Pack your bag 2 h before, leave on time, check in once it starts; quota pace in the morning."""
    out = []
    for d in (now.date(), now.date() + timedelta(days=1)):
        rest = daily.is_rest(save, d)
        for c in C.items(save):
            st_ = C.start_on(c, d, now.tzinfo)
            if st_:
                r = C.rec(save, c["id"], d) or {}
                open_ = not r.get("status")
                t12 = f"{st_:%I:%M %p}".lstrip("0")
                stakes = c["stakes"]
                lose = ("" if stakes == "green" or C.warming_up(c, d) else
                        f" No check-in, no notice = flake (−{round(C.STAKES[stakes]['flake'] * daily.level_factor(save))}).")
                out.append(_alarm(("cm", c["id"], d, "pack"), st_ - timedelta(hours=2), f"🎒 {c['name']} at {t12}",
                                  f"Two hours out. Get your stuff together.{lose}", 3, ["round_pushpin"], open_))
                lv = st_ - timedelta(minutes=int(c.get("travel") or 0))
                if c.get("travel"):
                    out.append(_alarm(("cm", c["id"], d, "leave"), lv, f"🚗 Leave now: {c['name']}",
                                      f"It starts at {t12}. {c['travel']} min to get there.", 4, ["red_car"], open_))
                if C.proof(c) == "tick":  # ✅ a checklist: a nudge at the start, and one before the day closes
                    out.append(_alarm(("cm", c["id"], d, "in"), st_ + timedelta(minutes=5), f"✅ {c['name']}",
                                      "There? Tick it off in the app while you remember.", 4, ["white_check_mark"], open_))
                    cl = C.closes(save, c, st_) - timedelta(minutes=45)
                    if cl > st_ + timedelta(minutes=30):
                        out.append(_alarm(("cm", c["id"], d, "tick"), cl, f"✅ Did you go to {c['name']}?",
                                          "Tick it before your day ends, or it counts as a no-show.",
                                          5 if stakes == "red" else 4, ["white_check_mark"], open_))
                else:
                    out.append(_alarm(("cm", c["id"], d, "in"), st_ + timedelta(minutes=5), f"📍 Check in: {c['name']}",
                                      f"Tap “I'm here” in the app. On time until {st_ + timedelta(minutes=C.ON_TIME_MIN):%I:%M %p}."
                                      .replace(" 0", " "), 5 if stakes == "red" else 4, ["round_pushpin"], open_))
            elif c["kind"] == "quota" and not rest and (not c.get("days") or d.weekday() in c["days"]):
                need, left = C.quota_pace(save, c, d)
                behind = need > 0 and need >= left
                out.append(_alarm(("cm", c["id"], d, "pace"), datetime.combine(d, datetime.min.time(), now.tzinfo)
                                  .replace(hour=8, minute=30), f"🎯 {c['name']}: {need} left this week",
                                  f"{left} day{'s' * (left != 1)} left to do it. Today's a good one.", 4, ["dart"],
                                  behind and not C.paused(c, d)
                                  and (C.rec(save, c["id"], d) or {}).get("status") not in ("in", "visit")))
    return out


def _journal(save: dict, d: date, now: datetime) -> list[dict]:
    """📓 The evening journal for day d keeps nudging until it locks at 4 AM the next morning; every one is
    cancelled once you've closed the day (yesterday's night is planned too, so a 1 AM entry cancels the rest)."""
    out = []
    # 📓 evening journal: keeps nudging until it closes at 4 AM; all of it cancelled once you've closed the day
    open_ = not J.peek(save, d).get("pm")
    base = datetime.combine(d, datetime.min.time(), now.tzinfo)
    close = base + timedelta(days=1, hours=J.PM_CLOSES)
    for off, prio in JOURNAL_LADDER:
        jat = base + timedelta(minutes=off)
        left = close - jat
        if off < 23 * 60:
            title, msg = "📓 Close the day", (f"Two taps, what you're grateful for, the win, tomorrow's one thing. "
                                              f"Up to +{J.PM_MAX}.")
        elif left > timedelta(minutes=30):
            title, msg = "📓 Journal still open", f"Closes at {J.PM_CLOSES} AM ({_hmin(left.total_seconds() / 60)} left). " \
                                                  f"Two minutes before bed, up to +{J.PM_MAX}."
        else:
            title, msg = "⏳ Journal closes soon", f"{_hmin(left.total_seconds() / 60)} until it locks for the day."
        key = ("journal", d) if off == 23 * 60 else ("journal", d, off)  # 11 PM keeps its old slot
        out.append(_alarm(key, jat, title, msg, prio, ["notebook"], open_))
    return out


def plan(save: dict, now: datetime, prof: dict | None = None) -> list[dict]:
    """Every alarm that could fire in the next ~2 days, wanted or not (unwanted ones get cancelled)."""
    if not save:
        return []
    out = _tasks(save, now) + NU.build(save, now, prof, _alarm) + _timer(save, now) + _live(save, now, prof)
    for d in (now.date(), now.date() + timedelta(days=1)):
        out += _prayers(save, d, now) + _day(save, d, now) + _daily_reminders(save, d, now)
    for d in (now.date() - timedelta(days=1), now.date(), now.date() + timedelta(days=1)):
        out += _journal(save, d, now)
    out += _commitments(save, now)
    _quiet_while_working(save, now, out)
    for a in out:  # 🏖️ on vacation only prayers, your own reminders, the journal and a running timer still ring
        if not a["wanted"]:
            continue
        d_ = daily.gday(save, a["at"])
        if a.get("k") not in ("pr", "rem", "timer", "journal") and daily.on_vacation(save, d_):
            a["wanted"] = False
        elif a.get("k") in ("z", "nudge", "ch", "qw", "q", "qb") and daily.on_holiday(save, d_):
            a["wanted"] = False  # 🎄 holiday: no qualifying, no zero-day ladder, no nudges or challenges
    _budget(out)
    lo, hi = now + timedelta(seconds=MIN_LEAD), now + HORIZON
    return [a for a in out if lo <= a["at"] <= hi]


def _soft(a: dict) -> bool:
    """Nice-to-have pushes: the ones a daily budget and your focus can silence. Deadline stages from 1 h in,
    qualifying, the zero-day ladder, commitments, prayers, your own reminders and the timer always go (quietly,
    where they're routine)."""
    return a.get("k") in SOFT_KINDS or (a.get("k") == "task" and (a.get("stage") or 0) >= 360)


def _quiet_while_working(save: dict, now: datetime, out: list[dict]) -> None:
    """🤫 While a timer runs, and for a while after a session, the soft pushes stand down; so does the deadline
    ladder of the task you're timing (except its last 10 minutes)."""
    busy = NU.timer_busy_until(save, now)
    tm = save.get("timer") or {}
    log = [x for x in save.get("focus_log", []) if x.get("start")]
    ends = []
    for x in log[-30:]:
        try:
            st_ = datetime.fromisoformat(x["start"])
            ends.append((st_ if st_.tzinfo else st_.replace(tzinfo=now.tzinfo)) + timedelta(minutes=float(x.get("min") or 0)))
        except (TypeError, ValueError):
            continue
    for a in out:
        if not a["wanted"]:
            continue
        if busy and a["at"] < busy and (_soft(a) or (a.get("k") == "task" and tm.get("task_id")
                                                     and a["seq"] in _task_seqs(tm["task_id"], save, now) and a.get("stage") != 10)):
            a["wanted"] = False
        elif _soft(a) and any(e <= a["at"] < e + QUIET_AFTER_WORK for e in ends):
            a["wanted"] = False


def _task_seqs(tid: str, save: dict, now: datetime) -> set:
    t = next((x for x in save.get("tasks", []) if x.get("id") == tid), None)
    return {_seq("task", tid, _due_key(save, t, now), m) for m, *_ in TASK_STAGES} if t else set()


def _budget(out: list[dict]) -> None:
    """🎯 At most SOFT_BUDGET soft pushes a day: the most urgent win, ties to the earlier one. Judged on the whole day
    (past ones included), so the pick doesn't shift as the day goes on."""
    by_day: dict = {}
    for a in out:
        if a["wanted"] and _soft(a):
            by_day.setdefault(a["at"].date(), []).append(a)
    for day_ in by_day.values():
        for a in sorted(day_, key=lambda a: (-a["priority"], a["at"]))[SOFT_BUDGET:]:
            a["wanted"] = False


def _sig(a: dict) -> str:
    return hashlib.sha1(f"{a['at'].isoformat()}|{a['title']}|{a['message']}|{a['priority']}|{a.get('go')}"
                        f"{a['log'] if a.get('log') else ''}".encode()).hexdigest()[:12]


def diff(alarms: list[dict], posted: dict, now: datetime) -> tuple[list[dict], list[dict], dict]:
    """(to post, to cancel, the new posted-map). posted: seq → [unix ts, sig or 'x' for cancelled]."""
    cutoff = now.timestamp()
    m = {k: v for k, v in (posted or {}).items() if v[0] > cutoff}
    post, cancel = [], []
    for a in alarms:
        cur = m.get(a["seq"])
        if a["wanted"]:
            sig = _sig(a)
            if not cur or cur[1] != sig:
                post.append(a)
                m[a["seq"]] = [a["at"].timestamp(), sig]
        elif cur is None or cur[1] != "x":
            # cancel even if we never posted it: the other syncer (app ↔ nagger) might have
            cancel.append(a)
            m[a["seq"]] = [a["at"].timestamp(), "x"]
    # alarms we queued that aren't in the plan any more (a block or deadline was MOVED, so its alarm got a new id):
    # take the old ones back too, or they still go off at the old time
    planned = {a["seq"] for a in alarms}
    soon = now.timestamp() + MIN_LEAD + 5  # too close to call back reliably / not planned because it's imminent
    for seq, v in list(m.items()):
        if seq not in planned and v[1] != "x" and v[0] > soon:
            cancel.append({"seq": seq, "at": datetime.fromtimestamp(v[0], now.tzinfo), "title": "", "message": ""})
            m[seq] = [v[0], "x"]
    return post, cancel, m


FAILED: set[str] = set()  # seqs whose last send failed (e.g. rate-limited) — the app drops them from its map to retry


ACK_SUFFIX = PL.ACK_SUFFIX  # 😴 taps on "15 min" and 📲 logged dailies land here (a second topic, never shown)
SNOOZES_A_DAY = 3


def snoozable(a: dict) -> bool:
    """The pushes worth answering: a deadline in its last hour, qualifying, the zero-day ladder."""
    return (a.get("k") == "task" and (a.get("stage") or 999) <= 60) or a.get("k") in ("q", "z")


def send(topic: str, post: list[dict], cancel: list[dict], click: str | None = None, server: str = SERVER) -> list[str]:
    """Fire the HTTP calls (in parallel). Returns the sequence IDs that failed (also added to FAILED)."""
    import requests
    from concurrent.futures import ThreadPoolExecutor
    base = server.rstrip("/")

    def do_post(a):
        body = {"topic": topic, "title": a["title"], "message": a["message"], "priority": a["priority"],
                "tags": a["tags"], "sequence_id": a["seq"], "delay": str(int(a["at"].timestamp()))}
        if click:
            here = f"{click}{'&' if '?' in click else '?'}to={a['to']}" if a.get("to") else click
            body["click"] = here
            body["actions"] = [{"action": "view", "label": "Open Deadline or Die", "url": here, "clear": True}]
            if a.get("go"):
                tid, mins = a["go"]
                go = f"{click}{'&' if '?' in click else '?'}go={tid}&m={int(mins)}"
                body["actions"] = [{"action": "view", "label": f"▶️ Start {int(mins)} min", "url": go, "clear": True},
                                   {"action": "view", "label": "Open app", "url": click, "clear": True}]
        if a.get("log"):  # 📲 log it right here; opening the app stays the last button
            acts = [{"action": "http", "label": lab, "url": f"{base}/{topic}{ACK_SUFFIX}", "method": "POST", "body": ln,
                     "clear": True} for lab, ln in a["log"]]
            body["actions"] = (acts + body.get("actions", []))[:3]
        if snoozable(a):  # 😴 answer it: snoozing comes back in 15 min (the nagger reads the ack topic)
            body.setdefault("actions", []).append(
                {"action": "http", "label": "😴 15 min", "url": f"{base}/{topic}{ACK_SUFFIX}", "method": "POST",
                 "body": f"snooze {a['seq']} {a['title'][:80]}", "clear": True})
            body["actions"] = body["actions"][-3:]  # ntfy shows at most 3
        return requests.post(base, json=body, timeout=10).status_code < 300

    def do_cancel(a):
        code = requests.delete(f"{base}/{topic}/{a['seq']}", timeout=10).status_code
        return code < 500 and code != 429  # 429 = told to slow down: it's still queued, so the next sync tries again

    def safe(fn, a):
        try:
            return fn(a)
        except Exception:  # noqa: BLE001
            return False

    jobs = [(do_post, a) for a in post] + [(do_cancel, a) for a in cancel]
    if not jobs or not topic:
        return []
    with ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(lambda j: safe(*j), jobs))
    bad = [a["seq"] for (_, a), ok in zip(jobs, res) if not ok]
    FAILED.update(bad)
    return bad


def sync(save: dict, topic: str | None, now: datetime, posted: dict, click: str | None = None,
         prof: dict | None = None) -> tuple[dict, int, int]:
    """Plan → diff → send. Returns (new posted-map, posts+cancels made, failures). Failed posts are forgotten so the
    next sync retries them."""
    if not topic:
        return posted or {}, 0, 0
    post, cancel, m = diff(plan(save, now, prof), posted, now)
    bad = send(topic, post, cancel, click)
    for q in bad:  # forget them so the next sync retries
        m.pop(q, None)
    return m, len(post) + len(cancel), len(bad)


def held(topic: str, server: str = SERVER) -> list[dict]:
    """What ntfy is actually holding for us right now (scheduled, not yet delivered)."""
    import json as _j
    import requests
    r = requests.get(f"{server.rstrip('/')}/{topic}/json", params={"poll": "1", "sched": "1"}, timeout=15)
    out = []
    for line in r.text.splitlines():
        try:
            m = _j.loads(line)
        except ValueError:
            continue
        if m.get("event", "message") == "message":
            out.append(m)
    return out


def reconcile(save: dict, topic: str | None, now: datetime, prof: dict | None = None,
              server: str = SERVER, ghosts_only: bool = False) -> tuple[int, list[str], int]:
    """Sweep out vestigial alerts: anything ntfy is holding for us that today's plan doesn't want (a task that was
    moved, renamed, finished or deleted; a block that was dropped; an alert type an update removed; anything a lost
    or rolled-back posted-map no longer remembers). The plan is the truth.
    Returns (held, the sequence ids taken back, how many held ones carried an id we could check)."""
    if not topic:
        return 0, [], 0
    wanted = {a["seq"]: a for a in plan(save, now, prof) if a["wanted"]}
    soon = now.timestamp() + MIN_LEAD + 5
    stale = []
    msgs = held(topic, server)
    for m in msgs:
        seq = m.get("sequence_id") or ""
        if not seq.startswith("dod") or m.get("time", 0) <= soon:
            continue  # not one of our queued alarms, or about to fire anyway
        a = wanted.get(seq)
        if a is None or (not ghosts_only and abs(a["at"].timestamp() - m.get("time", 0)) > 90):
            stale.append({"seq": seq, "at": datetime.fromtimestamp(m.get("time", 0), now.tzinfo),
                          "title": "", "message": ""})
    if stale:
        send(topic, [], stale, None, server)
    return len(msgs), [x["seq"] for x in stale], sum(1 for m in msgs if (m.get("sequence_id") or "").startswith("dod"))
