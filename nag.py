"""
📣 The phone nagger. GitHub Actions runs this every 10 minutes (when GitHub feels like it).

Exact-time alarms (prayers, deadline countdowns, qualifying, dailies/zero-day last calls) are queued on ntfy by
alarms.py; this script re-syncs them as a backup and handles everything else.

It reads your save from Notion and pushes to your phone through ntfy:
  ≤24h  ⏱️ heads-up                         (normal)
  ≤6h   🟡 "start for 10 minutes"           (high)
  ≤2h   🔴 red zone — repeats every hour    (max)
  ≤30m  ☠️ final warning — repeats          (max, breaks quiet hours)
  miss  💀 DNF + rival taunt                 (max, breaks quiet hours)
plus a morning briefing, an evening "nothing finished today" check, and rust warnings.
It remembers what it already sent in the "📣 Deadline or Die — Nagger" Notion page.

Env: NOTION_TOKEN, NOTION_PARENT_PAGE, NTFY_TOPIC, [APP_URL, DOD_TZ, QUIET_HOURS=23-7, BRIEF_HOUR=8, EVENING_HOUR=20]
"""
from __future__ import annotations

import json
import os
import random
import sys
from datetime import date, datetime, timedelta

import commitments as C
import daily
import voice as V
import dailies as DL
import alarms as AL
import events as EV
import insights as I
import locks as LK
from notify import push
from notion_store import Notion, NotionError, due_to_dt, ensure_workspace, load_json, save_shape, tidy, pull_rows, save_json, update_dashboard

from tzfix import TZ  # Alberta: UTC-6 all year (safe against stale tz data on a server)
QUIET_HOURS = os.getenv("QUIET_HOURS", "23-7")
BRIEF_HOUR = int(os.getenv("BRIEF_HOUR", "8"))
EVENING_HOUR = int(os.getenv("EVENING_HOUR", "20"))
DANGER_DAYS = {1, 2}  # Tue/Wed

STAGES = [(24 * 60, 1), (6 * 60, 2), (2 * 60, 3), (30, 4)]  # minutes left → stage
REPEAT_EVERY = {3: 55, 4: 25}                                # minutes between repeats in the red zone
STALE_MISS = timedelta(hours=12)                             # don't announce ancient misses

RIVALS = ["Tomorrow Tom", "Doomscroll Dan", "Snooze Button", "Night-Before Nate", "Just-One-Episode"]
TAUNTS = [
    "Tomorrow Tom: \"There's always tomorrow, right {name}?\"",
    "Doomscroll Dan just lapped you. He didn't even look up from his phone.",
    "Night-Before Nate is pocketing your coins. Thanks for the fuel.",
    "Just-One-Episode: \"Told you we had time.\"",
    "Snooze Button: \"Five more minutes. Then five more. Then the deadline.\"",
]
REPEATS = [
    "This will keep buzzing. You know exactly how to make it stop.",
    "Still not started? Doomscroll Dan is lapping you.",
    "Ten minutes. Start a timer. Go.",
    "Reading notifications instead of working. Bold strategy.",
    "Every buzz is Tomorrow Tom laughing.",
    "Future you is going to be so annoyed at present you.",
]


def stage_of(mins_left: float) -> int:
    if mins_left < 0:
        return 5
    s = 0
    for limit, stage in STAGES:
        if mins_left <= limit:
            s = stage
    return s


def in_quiet(hour: int) -> bool:
    a, b = (int(x) for x in QUIET_HOURS.split("-"))
    return (hour >= a or hour < b) if a > b else (a <= hour < b)


def fmt_left(mins: float) -> str:
    mins = int(mins)
    if mins >= 60:
        h, m = divmod(mins, 60)
        return f"{h}h {m:02d}m"
    return f"{mins} min"


def parse_dt(s: str) -> datetime:
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=TZ)


def collect(save: dict, rows: list[dict], now: datetime | None = None) -> list[dict]:
    """Open tasks (and rows still only in Notion). "dnf": would the app really fail it right now? A task in its grace,
    held by a timer or due during a vacation isn't lost, and a row the app never brought in can't be."""
    out = []
    for t in save.get("tasks", []):
        if t.get("status") == "open" and not t.get("todo_block"):  # 🎯 to-do blocks have no real deadline
            out.append({"key": t["id"], "title": t["title"], "deadline": parse_dt(t["deadline"]),
                        "reward": t["reward"], "penalty": t["penalty"], "consequence": t.get("consequence", ""),
                        "unsynced": False, "dnf": daily.fails_now(save, t, now) if now else True})
    known = {t.get("sync_page") for t in save.get("tasks", [])}
    for r in rows:  # rows added in Notion that the app hasn't pulled in yet still count
        if not r["app_id"] and r["page_id"] not in known and r["due"] and r["status"] in (None, "Open"):
            out.append({"key": r["page_id"], "title": r["title"] or "(untitled)", "deadline": due_to_dt(r["due"], TZ),
                        "reward": 45, "penalty": 35, "consequence": r["consequence"], "unsynced": True, "dnf": False})
    return out


def message(stage: int, t: dict, mins: float, ctx: dict, repeat: bool) -> tuple[str, str, int, list[str]]:
    name, streak = ctx["name"], ctx["streak"]
    cons = f"\nIf you miss: {t['consequence']}" if t["consequence"] else ""
    lock = "\n(Added in Notion — open the app to lock it in.)" if t["unsynced"] else ""
    if stage == 1:
        return (f"⏱️ Due in {fmt_left(mins)}",
                f"{t['title']}\n+{t['reward']} coins on the table. Finish 6h+ early for a bonus.{lock}",
                3, ["stopwatch"])
    if stage == 2:
        return ("🟡 6 hours left",
                f"{t['title']}\nOpen it. Work 10 minutes. That's all. Your {streak}-streak is riding on it.{lock}",
                4, ["warning"])
    if stage == 3:
        extra = f"\n{random.choice(REPEATS)}" if repeat else ""
        return (f"🔴 {fmt_left(mins)} LEFT",
                f"{t['title']}\n−{t['penalty']} coins · −15% car · streak {streak} gone.{cons}{extra}{lock}",
                5, ["rotating_light"])
    if stage == 4:
        extra = f"\n{random.choice(REPEATS)}" if repeat else ""
        return (f"☠️ {fmt_left(mins)}. FINAL WARNING.",
                f"{t['title']}\nSubmit proof NOW or {random.choice(RIVALS)} takes your coins.{cons}{extra}",
                5, ["skull"])
    return (f"💀 DNF: {t['title']}",
            f"−{t['penalty']} coins. −15% car. Streak reset.\n{random.choice(TAUNTS).format(name=name)}{cons}\n"
            f"Finish it within 72h to claw back half.",
            5, ["skull"])


def daily_nags(save: dict, mem: dict, now: datetime, quiet: bool) -> list[tuple]:
    """Hunt empty days: qualifying countdown, missed qualifying, lights-out at the promised start, zero-day ladder."""
    if not save or "tasks" not in save:
        return []
    stt, c = daily.status(save, now), daily.cfg(save)
    if stt["rest"]:
        return []
    dm = mem.setdefault("day", {})
    if dm.get("date") != now.date().isoformat():
        dm.clear()
        dm["date"] = now.date().isoformat()
    out = []
    if not stt["qualified"] and not stt["optional"]:
        left = (stt["deadline"] - now).total_seconds() / 60  # (the 60/30/10-min countdown is queued on ntfy: alarms.py)
        if left <= 0 and not dm.get("qmiss") and not quiet:
            dm["qmiss"] = True
            gd_ = daily.gday(save, now)  # when the safety car is due: the same rule the app uses when it deploys it
            sc_due = min(max(datetime.combine(gd_, datetime.min.time(), now.tzinfo).replace(hour=int(c["safety_car_hour"])),
                             now + timedelta(hours=3)), daily.day_close(save, gd_, now.tzinfo))
            out.append(("🚨 Missed qualifying — safety car out",
                        f"−{c['qualify_penalty']} coins, rivals faster. The safety car wants 30 min of timer time on "
                        f"anything (pit checks count, sessions add up) by {sc_due:%I:%M %p}. Start small: even clearing "
                        "your inbox gets you moving.", 5, ["rotating_light"]))
    elif stt["start_at"] and not dm.get("lights") and not stt["done_today"]:
        h, m = (int(x) for x in stt["start_at"].split(":"))
        start = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if start <= now < start + timedelta(hours=3):
            dm["lights"] = True
            out.append(("🚦 LIGHTS OUT",
                        f"You said you'd start at {start:%I:%M %p}. It's {now:%I:%M %p}. "
                        "Open the first mission task and work 10 minutes. Go.", 5, ["checkered_flag"]))
    gd = daily.gday(save, now)  # 🌙 the day you're on (your day may end after midnight)
    stake, lines = DL.at_stake(save, gd)
    if daily.is_rest(save, gd):  # rest / pit stop / 🪂 bailout: misses are free, nothing to nag about
        stake = 0
    hour_f = now.hour + now.minute / 60
    for key, at_h, prio, title in (("h2230", 22.5, 5, "🔁 LAST CALL on dailies"), ("h20", 20, 4, "🔁 Dailies still open")):
        if stake and hour_f >= at_h and not dm.get(key):
            dm["h20"] = dm[key] = True
            out.append((title, f"{' · '.join(lines)}\n−{stake} coins if they're not logged by 3 AM.", prio, ["repeat"]))
            break
    if not stt["done_today"] and not daily.slice_worked(save, gd) and not C.attended_on(save, gd) \
            and not quiet and not daily.on_holiday(save, gd) and gd.weekday() not in daily.WEEKEND:
        hour = now.hour + now.minute / 60
        ladder = [("z18", 18, 4, "⚠️ Zero finishes today",
                   f"6 PM and nothing done. Midnight = −{c['zero_day_penalty']} coins and your "
                   f"{stt['day_streak']}-day streak dies. Smallest task, now."),
                  ("z20", 20, 5, "🔴 ZERO-DAY WARNING",
                   "Still nothing. 4 hours left. Tomorrow you'll wish you'd done one thing tonight."),
                  ("z2130", 21.5, 5, "☠️ LAST CALL",
                   f"2.5 hours to midnight. One proof-backed finish saves the day streak "
                   f"({stt['day_streak']}) and {c['zero_day_penalty']} coins. Tomorrow Tom is already celebrating.")]
        due = [x for x in ladder if hour >= x[1] and not dm.get(x[0])]
        if due:
            for x in due:
                dm[x[0]] = True
            key, _, prio, title, body = due[-1]
            out.append((title, body, prio, ["warning"]))
    return out


def ad_slots(d, prof: dict | None = None) -> list[datetime]:
    """Two suggestion pushes a day, aimed at your dead zones once the engine has enough history."""
    rng = random.Random(f"ads-{d.isoformat()}")
    opts = list(range(12 * 60, 19 * 60 + 31, 15))
    w = [I.hour_weight(prof, m // 60) for m in opts]
    mins = []
    for _ in range(2):
        k = rng.choices(range(len(opts)), weights=w)[0]
        mins.append(opts.pop(k))
        w.pop(k)
    mins.sort()
    return [datetime.combine(d, datetime.min.time(), TZ) + timedelta(minutes=m) for m in mins]


def suggestion_candidates(n: Notion, save: dict, now: datetime) -> list[tuple[str, str]]:
    """'Ads' for your own life: quick wins, today's board cards, unread papers."""
    out = []
    open_t = sorted((t for t in save.get("tasks", []) if t.get("status") == "open"),
                    key=lambda t: ((t.get("minutes") or 60) > 30, t["deadline"]))
    if open_t:
        t = open_t[0]
        out.append(("🎯 Quick win available",
                    f"{t['title']} — {t.get('minutes') or 60} min → +{t['reward']}. Knock it out and the lounge opens."))
    db = save.get("settings", {}).get("board_db")
    if db:
        try:
            import board as B
            items = [i for i in B.pull_day(n, B.detect(n, db), now.date())
                     if not B.already_have(i, save.get("tasks", []), now.date()) and not B.passed(i, now)]
            if items:
                i = random.choice(items)
                out.append(("📅 On your board today", f"{i['title']}{' · ' + i['when'] if i['when'] else ''} — "
                                                     "add it to today's mission so it counts."))
        except Exception as e:
            print(f"board suggestion skipped: {e}")
    zu, zk = os.getenv("ZOTERO_USER_ID"), os.getenv("ZOTERO_API_KEY")
    if zu and zk:
        try:
            import zotero as Z
            papers = Z.to_read(zu, zk, save.get("settings", {}).get("zotero_collection") or "To Read")
            if papers:
                p = random.choice(papers[:10])
                out.append(("📄 From your reading list", f"{Z.label(p)}: one deep-work session. "
                                                        "Open the app and add it to today."))
        except Exception as e:
            print(f"zotero suggestion skipped: {e}")
    return out


def snoozes(topic: str, mem: dict, now: datetime, app_url: str | None) -> None:
    """😴 Taps on a push's "15 min" button arrive on the ack topic: each comes back once, 15 min after the tap
    (up to SNOOZES_A_DAY a day; past that, a push says so)."""
    import requests as _rq
    since = int(mem.get("ack_since") or (now.timestamp() - 3600))
    r = _rq.get(f"{AL.SERVER}/{topic}{AL.ACK_SUFFIX}/json", params={"poll": "1", "since": str(since)}, timeout=15)
    day = mem.setdefault("snz", {})
    today_ = now.date().isoformat()
    n_ok = n_over = 0
    for line in r.text.splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("event", "message") != "message":
            continue
        parts = (m.get("message") or "").split(" ", 2)
        if len(parts) < 2 or parts[0] != "snooze":
            continue
        seq, title = parts[1], parts[2] if len(parts) > 2 else "Reminder"
        if day.get("date") != today_:
            day.clear()
            day.update(date=today_, n=0, seqs=[])
        if seq in day["seqs"]:
            continue
        day["seqs"].append(seq)
        if day["n"] >= AL.SNOOZES_A_DAY:
            push(topic, "😴 No snoozes left today", f"{title}\nThat was snooze #{day['n'] + 1}. This one's now.", 4,
                 ["alarm_clock"], click=app_url)
            n_over += 1
            continue
        day["n"] += 1
        push(topic, f"⏰ Back: {title}", f"You snoozed this 15 min ago ({AL.SNOOZES_A_DAY - day['n']} snoozes left today). "
             "Now's the time.", 4, ["alarm_clock"], click=app_url, delay=int(m.get("time", now.timestamp())) + 15 * 60)
        n_ok += 1
    mem["ack_since"] = int(now.timestamp())
    if n_ok or n_over:
        print(f"::notice title=snooze::{n_ok} snoozed, {n_over} over the daily limit")


ESCALATE_LEAD = timedelta(minutes=30)  # a deadline this close with nothing logged lately → email
ESCALATE_IDLE = timedelta(hours=3)


def escalate(save: dict, mem: dict, now: datetime, topic: str, app_url: str | None) -> None:
    """📧 The last measure: an email, when the phone pushes didn't work. A task inside its last 30 min with no timer
    time on it in the last 3 hours, or a zero day at 9:30 PM. Each once. Off unless you've set an address in
    Settings. (The address and titles never reach the public log.)"""
    addr = (save.get("settings") or {}).get("escalate_email")
    if not addr or not topic or daily.on_vacation(save, now.date()):  # 🏖️ no emails on vacation
        return
    sent_ = mem.setdefault("emailed", {})
    log = save.get("focus_log") or []
    tm = save.get("timer") or {}
    n_sent = 0
    for t in save.get("tasks", []):
        if t.get("status") != "open":
            continue
        try:
            dl = datetime.fromisoformat(t["deadline"]).astimezone(TZ)
        except (KeyError, TypeError, ValueError):
            continue
        key = f"t:{t['id']}:{t['deadline']}"
        if not (now < dl <= now + ESCALATE_LEAD) or key in sent_ or tm.get("task_id") == t["id"]:
            continue
        recent = any(x.get("task") == t["id"] and x.get("start")
                     and now - datetime.fromisoformat(x["start"]).astimezone(TZ) < ESCALATE_IDLE for x in log)
        if recent:
            continue
        sent_[key] = now.isoformat()
        left = int((dl - now).total_seconds() // 60)
        push(topic, f"📧 Last call: {t['title'][:70]}",
             f"Due {dl:%I:%M %p}".replace(" 0", " ") + f" ({left} min). No time on it in the last 3 hours and the phone "
             f"pushes didn't land, so this one's by email.\n+{t.get('reward', 0)} if you finish · −{t.get('penalty', 0)} "
             f"if you don't." + (f"\nIf you miss: {t['consequence']}" if t.get("consequence") else ""),
             5, ["rotating_light"], click=app_url, email=addr)
        n_sent += 1
    d = now.date()
    zkey = f"z:{d.isoformat()}"
    if (save.get("tasks") is not None and now.hour * 60 + now.minute >= 21 * 60 + 30 and zkey not in sent_
            and not daily.is_rest(save, d) and d.weekday() not in daily.WEEKEND and not daily.on_holiday(save, d) and not daily.finished_on(save, d)
            and not daily.slice_worked(save, d) and not C.attended_on(save, d)):
        sent_[zkey] = now.isoformat()
        pen = daily.cfg(save)["zero_day_penalty"]
        push(topic, "📧 Zero day, last call", f"Nothing finished today, and the phone didn't get through. One proof-backed "
             f"finish before the day closes saves {pen} coins and your day streak. A 10-minute pit check counts.",
             5, ["warning"], click=app_url, email=addr)
        n_sent += 1
    for k in [k for k, v in sent_.items() if now - datetime.fromisoformat(v) > timedelta(days=3)]:
        sent_.pop(k, None)
    if n_sent:
        print(f"::notice title=escalation::{n_sent} email(s) sent")


def run(n: Notion, parent: str, topic: str, app_url: str | None, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(TZ)
    ids = ensure_workspace(n, parent)
    save = load_json(n, ids["save_page"]) or {}
    # repair: journal entries once carried a nested copy of their own signature ("sig_for") that doubled the save
    # on every write (Nov 2026). Strip it and write the save back at its real size.
    bad = [k for k, e in (save.get("journal") or {}).items() if isinstance(e, dict) and isinstance(e.get("pm"), dict)
           and ("sig_for" in e["pm"] or len(str(e["pm"].get("notion_sig") or "")) > 200_000)]
    if bad:
        for k in bad:
            save["journal"][k]["pm"].pop("sig_for", None)
            if len(str(save["journal"][k]["pm"].get("notion_sig") or "")) > 200_000:
                save["journal"][k]["pm"].pop("notion_sig", None)
        save_json(n, ids["save_page"], save, budget=45)  # same rev: the app's own newer copy still wins  # leftover blocks are ignored on load; next run tidies more
        print(f"::notice title=save repair::removed nested journal signatures from {len(bad)} day(s)")
    try:  # 📲 dailies logged from notifications: onto the Admin page, where they outlive ntfy's 12 hours
        import admin as ADM
        n_taps = ADM.file_taps(n, parent, save, topic, now) if save else 0
        if n_taps:
            print(f"::notice title=phone log::{n_taps} tap(s) filed")
    except Exception as e_:  # noqa: BLE001 — logging from the phone never stops the nags
        print(f"::notice title=phone log::failed ({type(e_).__name__})")
    admin_rep = None
    try:  # 🛠️ changes queued from chat: applied here only when the app has been quiet (else the app does it)
        import admin as ADM
        admin_rep = ADM.process_outside(n, parent, ids, save, now, TZ, "nagger")
        if admin_rep.get("applied") or admin_rep.get("waiting") or admin_rep.get("error"):
            print(f"::notice title=admin queue::{json.dumps({k: admin_rep.get(k) for k in ('queued', 'waiting', 'app_quiet_min', 'error')})}"
                  + "".join(f" | {r['state']}" for r in admin_rep.get("applied", [])))  # public log: never the summary
    except Exception as e_:  # noqa: BLE001 — the queue never stops the nags
        admin_rep = {"error": f"{type(e_).__name__}: {e_}"[:200]}
        print(f"::warning title=admin queue::{admin_rep['error']}")
    if os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch":  # manual run = a full Zotero check too
        zu, zk = os.getenv("ZOTERO_USER_ID"), os.getenv("ZOTERO_API_KEY")
        if not (zu and zk):
            print(f"::notice title=zotero::{'ZOTERO_USER_ID' if not zu else 'ZOTERO_API_KEY'} is empty in the GitHub secrets")
        else:
            try:
                import zotero as Z
                print(f"::notice title=zotero::{Z.health(zu, zk, save.get('settings', {}).get('zotero_collection') or 'To Read')}")
            except Exception as e:  # noqa: BLE001
                print(f"::notice title=zotero::check failed ({type(e).__name__})")
    try:  # is the app's saving landing? (counts and times only)
        led = save.get("ledger") or []
        last = max((x.get("at", "") for x in led if isinstance(x, dict)), default="")
        dl_today = (save.get("habit_log") or {}).get(now.date().isoformat())
        print(f"::notice title=save freshness::rev {save.get('rev')} · folds {len(save.get('folds') or {})} · "
              f"last ledger {last[:16]} · coins {save.get('coins')} · dailies today {json.dumps(dl_today)[:80] if dl_today else '-'}")
        tm_ = save.get("timer")
        if tm_:
            print(f"::notice title=timer::start {str(tm_.get('start'))[:19]} · planned {tm_.get('planned')} · work/brk "
                  f"{tm_.get('work')}/{tm_.get('brk')} · skipped {round(tm_.get('skipped', 0) / 60, 1)}m · paused "
                  f"{round(tm_.get('paused_total', 0) / 60, 1)}m{' (now)' if tm_.get('paused_at') else ''} · ext {tm_.get('ext', 0)}")
        pl = (save.get("perf_log") or [])[-4:]
        if pl:
            print("::notice title=login speed::" + " | ".join(
                f"{x.get('at', '')[5:]} {'cold ' if x.get('cold') else ''}data {x.get('to_data')}s page {x.get('to_page')}s"
                + (f" sync {x['sync']}s" if x.get("sync") is not None else "")
                for x in pl))
    except Exception as e_:  # noqa: BLE001
        print(f"::notice title=save freshness::failed ({type(e_).__name__})")
    try:  # where the weight is: field names and sizes only
        def _sz(v):
            return len(json.dumps(v, default=str))
        heavy = sorted(((f"journal.{k}.{sec}.{f}", _sz(v)) for k, e in (save.get("journal") or {}).items()
                        if isinstance(e, dict) for sec, d in e.items() if isinstance(d, dict) for f, v in d.items()),
                       key=lambda x: -x[1])[:5]
        print(f"::notice title=save weight::top-level {sorted(((k, _sz(v)) for k, v in save.items()), key=lambda x: -x[1])[:4]}"
              f" · journal fields {heavy}")
    except Exception as e_:  # noqa: BLE001
        print(f"::notice title=save weight::failed ({type(e_).__name__})")
    try:
        gone = tidy(n, ids["save_page"], budget=60)
        if gone:
            print(f"::notice title=save repair::deleted {gone} leftover block(s)")
    except Exception as e_:  # noqa: BLE001
        print(f"::notice title=save repair::tidy failed ({type(e_).__name__})")
    try:
        print(f"::notice title=save size::{save_shape(n, ids['save_page'])[:300]}")
    except Exception as e_:  # noqa: BLE001
        print(f"::notice title=save size::check failed ({type(e_).__name__})")
    app_url = app_url or save.get("settings", {}).get("app_url")  # tap a push → open the app
    prof = I.profile(save, now.date(), TZ) if save else None  # same history-before-today profile as the app
    EV.set_profile(prof)
    brief_at = I.brief_hour(prof, BRIEF_HOUR)
    mem = load_json(n, ids["nag_page"]) or {}
    mem.setdefault("tasks", {})
    rows = pull_rows(n, ids["tasks_db"])
    try:  # the housekeeping above takes a while: what you did in the app meanwhile must not be nagged about
        newer = load_json(n, ids["save_page"])
        if newer and int(newer.get("rev", 0)) >= int(save.get("rev", 0)):
            save = newer
    except (NotionError, ValueError):  # mid-write or unreachable: the copy from a minute ago will do
        pass
    ctx = {"name": save.get("settings", {}).get("player_name") or "driver", "streak": save.get("streak", 0)}
    quiet, today, sent = in_quiet(now.hour), now.date().isoformat(), []

    away_ = bool(save) and daily.on_vacation(save, daily.gday(save, now))

    def send(title, msg, prio, tags):
        if away_ and "🕌" not in title:  # 🏖️ on vacation the nagger only speaks for prayers
            return
        to = "dailies" if "🔁" in title or "🕌" in title else "timer" if "⏱️" in title else "mission"
        push(topic, title, msg, prio, tags,
             click=f"{app_url}{'&' if '?' in app_url else '?'}to={to}" if app_url else app_url)  # lands on that section
        sent.append(title)

    tasks = collect(save, rows, now)
    for t in tasks:
        mins = (t["deadline"] - now).total_seconds() / 60
        stg = stage_of(mins)
        m = mem["tasks"].get(t["key"], {"stage": 0, "last": None})
        if stg == 0 or (stg == 5 and (m["stage"] >= 5 or not t["dnf"])):
            continue
        if stg == 5 and now - t["deadline"] > STALE_MISS:
            mem["tasks"][t["key"]] = {"stage": 5, "last": now.isoformat()}
            continue
        last = parse_dt(m["last"]) if m.get("last") else None
        new_stage = stg > m["stage"]
        repeat = (not new_stage and stg in REPEAT_EVERY and last is not None
                  and (now - last).total_seconds() / 60 >= REPEAT_EVERY[stg])
        if not (new_stage or repeat) or (quiet and stg < 4):
            continue
        if 2 <= stg <= 4 and not t["unsynced"]:  # queued on ntfy as exact-time alarms (see alarms.py)
            mem["tasks"][t["key"]] = {"stage": stg, "last": now.isoformat()}
            continue
        send(*message(stg, t, mins, ctx, repeat))
        mem["tasks"][t["key"]] = {"stage": stg, "last": now.isoformat()}

    covered = {"🔁 LAST CALL on dailies", "🔁 Dailies still open", "⚠️ Zero finishes today", "🔴 ZERO-DAY WARNING",
               "☠️ LAST CALL", "🚦 LIGHTS OUT"}  # these are queued on ntfy at their exact times (alarms.py)
    for msg in daily_nags(save, mem, now, quiet):
        if msg[0] not in covered:
            send(*msg)

    if save:  # backup sync of the exact-time alarms (the app does this on every change)
        mem["alarms"], made, fails = AL.sync(save, topic, now, mem.get("alarms", {}), click=app_url, prof=prof)
        print(f"::notice title=alarms::{made} queued/cancelled, {fails} failed")
        try:  # sweep vestigial alerts: whatever ntfy holds that the plan doesn't want goes
            n_held, stale, n_ids = AL.reconcile(save, topic, now, prof)
            if stale:  # a wanted alarm that sat at the wrong time was just removed: forget it so it's re-posted right
                for q in stale:
                    mem["alarms"].pop(q, None)
                mem["alarms"], _m2, _f2 = AL.sync(save, topic, now, mem["alarms"], click=app_url, prof=prof)
            print(f"::notice title=sweep::{n_held} held ({n_ids} ours) · {len(stale)} vestigial removed")
        except Exception as e_:  # noqa: BLE001
            print(f"::notice title=sweep::failed ({type(e_).__name__})")
        try:  # health check (public log, so times + kinds only): which reminders ntfy is actually holding
            import json as _j, requests as _rq
            r_ = _rq.get(f"{AL.SERVER}/{topic}/json", params={"poll": "1", "sched": "1"}, timeout=15)
            held = [_j.loads(x) for x in r_.text.splitlines() if x.strip()]
            fut = [h for h in held if h.get("time", 0) > now.timestamp()]
            jr = sorted(datetime.fromtimestamp(h["time"], TZ).strftime("%a %H:%M") for h in fut
                        if "notebook" in (h.get("tags") or []))
            bl = sorted(datetime.fromtimestamp(h["time"], TZ).strftime("%a %H:%M") for h in fut
                        if "world_map" in (h.get("tags") or []))
            want = sorted(a["at"].strftime("%a %H:%M") for a in AL.plan(save, now, prof)
                          if "world_map" in a["tags"] and a["wanted"])
            nb = sum(1 for t in save.get("tasks", []) if t.get("block") and t.get("status") == "open")
            print(f"::notice title=ntfy holds::{len(fut)} scheduled · journal: {f"{len(jr)} ({jr[0]} → {jr[-1]})" if jr else 'NONE'}"
                  f" · roadmap blocks: {', '.join(bl) or 'none'} (planned: {', '.join(want) or 'none'}; "
                  f"{nb} open blocks)")
        except Exception as e_:  # noqa: BLE001
            print(f"::notice title=ntfy holds::check failed ({type(e_).__name__})")

    try:
        snoozes(topic, mem, now, app_url)
    except Exception as e_:  # noqa: BLE001
        print(f"::notice title=snooze::failed ({type(e_).__name__})")
    try:
        escalate(save, mem, now, topic, app_url)
    except Exception as e_:  # noqa: BLE001
        print(f"::notice title=escalation::failed ({type(e_).__name__})")

    day_mem = mem.setdefault("day", {})
    if save and not quiet and not (save.get("tasks") is not None and daily.status(save, now)["rest"]):
        for i, slot in enumerate(ad_slots(now.date(), prof)):
            key = f"ad{i}"
            if slot <= now < slot + timedelta(hours=2) and not day_mem.get(key):
                day_mem[key] = True
                cands = suggestion_candidates(n, save, now)
                if cands:
                    title, body = cands[(i + now.day) % len(cands)]
                    send(title, body, 3, ["bulb"])

    queued = set((mem.get("alarms") or {}).keys())  # events/challenges already queued on ntfy at their start time
    sent_ch = mem.setdefault("challenges", [])
    claimed = set((save or {}).get("challenge_claims", []))
    for ch in EV.focus_challenges(now.date(), TZ):  # ping when a challenge window opens
        if ch["start"] <= now < ch["end"] and ch["id"] not in sent_ch and ch["id"] not in claimed and not quiet \
                and AL._seq("ch", ch["id"]) not in queued:
            sent_ch.append(ch["id"])
            send("⏱️ FOCUS CHALLENGE — window open",
                 f"Start a {ch['minutes']}-min session before {ch['end']:%I:%M %p} → {EV.prize_label(ch['kind'], ch['val'])}. "
                 "Open the app, pick a task, hit Start.", 3, ["stopwatch"])
    del sent_ch[:-30]

    sent_ev = mem.setdefault("events", [])
    for e in EV.active(now):  # random live events — the reason to open the app right now
        if e["id"] not in sent_ev and not quiet and AL._seq("ev", e["id"]) not in queued:
            sent_ev.append(e["id"])
            send(f"🎉 {e['title']}", EV.push_text(e, now), 3, ["tada"])
    del sent_ev[:-30]

    open_keys = {t["key"] for t in tasks}
    mem["tasks"] = {k: v for k, v in mem["tasks"].items() if k in open_keys}

    if not quiet and now.hour >= brief_at and mem.get("brief") != today:
        mem["brief"] = today
        upcoming = sorted((t for t in tasks if timedelta(0) < t["deadline"] - now < timedelta(hours=48)),
                          key=lambda t: t["deadline"])
        lines = [f"• {t['deadline']:%a %I:%M %p} — {t['title']}" for t in upcoming[:6]]
        body = ("Next 48h:\n" + "\n".join(lines)) if lines else (
            "Nothing on the board. Add one deadline — the car needs fuel." if not tasks
            else "Nothing due in the next 48h. Get ahead: early finishes pay +25%.")
        body += (f"\n\n🪙 {save.get('coins', 0)} · 🔥 streak {ctx['streak']} · "
                 f"🔧 car {save.get('car', {}).get('condition', 100)}%")
        if save.get("tasks") is not None:
            stt = daily.status(save, now)
            if stt["rest"]:
                body += ("\n\n🪂 Bailed out today. Rest, reset." if stt.get("bailout") else "\n\n🛌 Pit stop day. Rest.")
            elif not stt["qualified"] and stt["optional"]:
                body += ("\n\n🎄 Holiday" if daily.on_holiday(save, now.date()) else "\n\n🚦 Weekend") + ": qualifying is optional. Lock in any time today for +15 fuel."
            elif not stt["qualified"]:
                body += f"\n\n🚦 Qualifying closes {stt['deadline']:%I:%M %p} — lock in today's mission."
            if not stt["rest"] and not stt["qualified"]:
                try:  # ⚡ the same pick as the app's Quick start and the Pit Wall: one tap in the app locks it in
                    import qpick as QP
                    p_ = QP.pick(save, now, daily.gday(save, now).isoformat())
                    if p_:
                        body += (f"\n⚡ Quick start: {p_['minutes']} min on {p_['item']['title'][:60]} "
                                 f"({p_['why']}). One tap in the app.")
                except Exception:  # noqa: BLE001 — never lose the briefing over a pick
                    pass
            body += f"\n📅 Day streak: {stt['day_streak']}"
            import shield as SH
            _off = SH.comeback_offer(save, now)
            if _off:
                body += f"\n🔥 Comeback day: your first finish wins back +{_off} of yesterday."
            if save.get("coins", 0) < 0:
                body += (f"\n⬛ Black flag: {save['coins']} coins. Racing and the Lounge are locked; "
                         "finishes pay +25% until you're out.")
            if SH.held_total(save):
                body += f"\n🛡️ {SH.held_total(save)} held — finish one task and it's cancelled."
            import lootbox as LB_
            lh_ = LB_.lucky_hour(now.date())
            n_cr = len(save.get("crates", []))
            body += (f"\n🍀 Lucky hour today: {lh_ % 12 or 12} {'AM' if lh_ < 12 else 'PM'} (crates roll luckier)"
                     + (f" · 🎁 {n_cr} crate{'s' * (n_cr != 1)} waiting" if n_cr else ""))
            body += "\n" + V.pick(["⏱️ Focus challenges can drop any time today. Keep your phone close.",
                                   "🎙️ Valenti: 'The grid's set, the lights are warm. Make it count.'",
                                   "🧑‍🔧 Pit wall: one honest session before lunch sets up the whole day.",
                                   "📻 Radio check: start with the task you'd most like to have done.",
                                   "🏁 Small finishes count. Bank one early."], today)
            for g in save.get("goals", []):
                if not g.get("event_kind") or g.get("claimed"):
                    continue
                left = (date.fromisoformat(g["target"]) - now.date()).days
                if 0 <= left <= 21:
                    gt = [t for t in save["tasks"] if t.get("goal_id") == g["id"]]
                    done = sum(t.get("status") in ("done", "redeemed") for t in gt)
                    body += (f"\n🗓️ {g['title']}: {'TODAY' if left == 0 else f'{left} days'} · prep {done}/{len(gt)}"
                             + (" — behind!" if gt and done / len(gt) < 1 - left / 21 else ""))
        if now.weekday() in DANGER_DAYS:
            body += "\n\n⚠️ Danger day. No one's watching you today — that's exactly why it counts. +20% on everything."
        send(V.pick([f"🏁 Morning, {ctx['name']}", f"☀️ Grid's forming, {ctx['name']}", f"🏎️ Race day, {ctx['name']}",
                     f"📋 Today's run sheet, {ctx['name']}", f"🟢 Good morning, {ctx['name']}"], today),
             body, 3, ["checkered_flag"])

    if save.get("last_done_date") and not quiet and not away_ and mem.get("rust") != today:
        idle = daily.idle_days(save, now.date())  # the app's own count: dailies and the journal keep it moving too
        if idle >= 2:
            mem["rust"] = today
            send("🟫 Your car is rusting",
                 f"{idle} days with nothing logged. −4% condition a day until you do anything real. "
                 f"Rival heat: {save.get('rival_heat', 0)}.", 4, ["wrench"])

    if save:  # keep-alive so the PC enforcer / iPhone Shortcut always have a fresh lock state
        LK.publish(topic, LK.status(save, now))
    save_json(n, ids["nag_page"], mem)
    try:  # 🩺 one line chat can read: when the nagger last ran and how it went
        import admin as ADM
        pg = ADM.ensure_page(n, parent)
        ADM.beat(n, pg, ADM.read_page(n, pg), "nagger", {
            "at": now.isoformat(), "rev": save.get("rev"), "sent": len(sent),
            "open_tasks": sum(t.get("status") == "open" for t in save.get("tasks", [])),
            "admin": {k: (admin_rep or {}).get(k) for k in ("queued", "waiting", "error")},
            "run": os.getenv("GITHUB_RUN_ID")})
    except Exception as e_:  # noqa: BLE001
        print(f"::warning title=nagger health::{type(e_).__name__}: {e_}"[:200])
    if ids.get("dashboard") and save:
        try:  # keeps the Notion countdowns fresh even when the app isn't opened
            update_dashboard(n, ids["dashboard"], save, TZ, app_url)
        except NotionError as e:
            print(f"Dashboard update failed: {e}")
    if save:  # 📱 the same for the Home Screen widget (public log: only whether it went)
        import widget_feed as WF
        print(f"::notice title=widget::{'sent' if WF.publish(topic, save, now) else 'failed'}")
    return sent


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True)  # notes reach the log even if a run is cut off
    missing = [k for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE", "NTFY_TOPIC") if not os.getenv(k)]
    if missing:
        print(f"Missing secrets: {', '.join(missing)}")
        return 1
    sent = run(Notion(os.environ["NOTION_TOKEN"]), os.environ["NOTION_PARENT_PAGE"], os.environ["NTFY_TOPIC"],
               os.getenv("APP_URL") or None)  # (run() falls back to the address the app saved)
    print(f"Sent {len(sent)} push(es)")  # count only: the repo is public, so its Action logs are too (no task names)
    return 0


if __name__ == "__main__":
    sys.exit(main())
