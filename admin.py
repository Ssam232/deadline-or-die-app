"""
🛠️ Admin: small, logged adjustments to the game save, sent from chat (Claude) instead of a browser tab.

How a change travels
  1. A command is queued as its own code block on the "🛠️ Deadline or Die — Admin" page in Notion
     (by the Admin workflow on GitHub, or by hand). One block per command, so two writers never clobber each other.
  2. Whoever holds the newest copy of the save applies it:
       • the app, on your next tap (it looks at the queue on load and every few minutes), or
       • the Admin workflow / the nagger, but only when the app has been quiet for COLD_MIN minutes, so an open tab
         can't save an older copy over the change.
     The app also looks at the queue right before it charges you for anything (a flake, a missed deadline, a zero
     day), so a change you asked for in time is never beaten by the penalty it was meant to prevent.
  3. The block is rewritten with the result (applied / rejected, what changed, old values) = the audit log.
     Before a batch is applied outside the app, a backup of the save goes to 🗄️ Backups (auto).

A finish or a check-in counts from when you asked for it (when Notion says the block was written), not from when the
app got round to it: asked at 9 PM, applied after midnight, it's still that evening's.

No Streamlit imports: shared by app.py, nag.py and admin_cli.py.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import uuid
from datetime import date, datetime, timedelta

import requests

import valuation as V
from notion_store import Notion, NotionError, clean_id, due_to_dt, plain, pull_rows, rt

ADMIN_PAGE_TITLE = "🛠️ Deadline or Die — Admin"
HEARTBEAT_MARK = "APP HEARTBEAT"
NAGGER_MARK = "NAGGER HEALTH"
RESULT_MARK = "ADMIN RESULT"   # the Admin workflow's last result (the repo is public, so its Action log must stay bare)
COLD_MIN = 20          # minutes without an app save or heartbeat before anyone but the app may write the save
REV_JUMP = 10          # an outside write lands well above any copy an open tab could still be holding
KEEP_LOG = 60          # applied/rejected command blocks kept on the page as the audit log
KEEP_TAPS = 6          # …and the blocks of dailies logged from the phone, which come in every day
REDEEM_WINDOW_H = 72   # same as the app
DONE_KEEP = 200        # ids of applied commands remembered in the save (so nothing applies twice)

COMMANDS = ("task_add", "complete", "redeem", "cancel", "move", "rename", "coins", "xp", "streak", "holiday", "holiday_off",
            "todo_add", "todo_done", "set", "get", "note",
            "commit_add", "commit_edit", "commit_pause", "commit_resume", "commit_remove", "commit_list",
            "commit_checkin", "daily_log")
READ_ONLY = ("get", "note", "commit_list")
SETTLES = ("task_add", "complete", "redeem", "cancel", "move", "holiday", "commit_checkin", "commit_pause",
           "commit_edit", "commit_remove", "daily_log")  # what a penalty can hinge on: these don't wait behind a held-up command
PHOTO_MAX = 20_000_000
PHOTO_TYPES = ("image", "file", "pdf")
MIN_NOTE = 15          # a proof note is a real sentence, like in the app


class Rejected(ValueError):
    pass


# ─────────────── small helpers ───────────────
def parse_dt(s: str, tz) -> datetime:
    d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=tz)


def parse_due(s: str, tz) -> datetime:
    """"2026-12-20" (11:59 PM), "2026-12-20 17:00", or a full ISO time → aware datetime in the app's zone."""
    s = str(s).strip()
    if len(s) == 10:
        return datetime.fromisoformat(s + "T23:59:00").replace(tzinfo=tz)
    return parse_dt(s.replace(" ", "T", 1), tz).astimezone(tz)


def asked_at(cmd: dict, now: datetime, tz) -> datetime:
    """When you asked for this: the time Notion stamped on the command's block (never a time typed into it)."""
    try:
        return min(now, parse_dt(cmd["_created"], tz).astimezone(now.tzinfo))
    except (KeyError, TypeError, ValueError):
        return now


def level_of(xp: int) -> int:  # same curve as the app
    def need(lvl):
        return 50 * (lvl - 1) ** 2 + (150 * (lvl - 10) ** 2 if lvl > 10 else 0)
    lvl = int(math.sqrt(max(xp, 0) / 50)) + 1
    while lvl > 1 and need(lvl) > xp:
        lvl -= 1
    while need(lvl + 1) <= xp:
        lvl += 1
    return lvl


def _ledger(save: dict, delta: int, reason: str, now: datetime) -> None:
    save["coins"] = int(save.get("coins", 0)) + int(delta)
    led = save.setdefault("ledger", [])
    led.insert(0, {"ts": now.isoformat(), "delta": int(delta), "reason": reason})
    del led[300:]
    c = save["coins"]  # ⬛ keep the debt episode honest, like the app's bank()
    if c < 0:
        save.setdefault("debt_since", now.isoformat())
        save["debt_peak"] = min(save.get("debt_peak", c), c)
    elif save.get("debt_since"):
        save.pop("debt_since", None)
        save.pop("debt_peak", None)
        save["debts_cleared"] = save.get("debts_cleared", 0) + 1


def find_task(save: dict, ref: str, statuses: tuple | None = None) -> dict:
    """By id, or by a title that matches exactly one task (exact title first, then a case-insensitive substring)."""
    ref = str(ref or "").strip()
    if not ref:
        raise Rejected("no task given")
    pool = [t for t in save.get("tasks", []) if statuses is None or t.get("status") in statuses]
    hit = [t for t in pool if t.get("id") == ref]
    if not hit:
        hit = [t for t in pool if t.get("title", "").strip().lower() == ref.lower()]
    if not hit:
        hit = [t for t in pool if ref.lower() in t.get("title", "").lower()]
    if len(hit) == 1:
        return hit[0]
    want = f" with status {'/'.join(statuses)}" if statuses else ""
    if not hit:
        raise Rejected(f"no task{want} matches {ref!r}")
    raise Rejected(f"{len(hit)} tasks{want} match {ref!r}: " +
                   "; ".join(f"{t['id']} {t['title'][:40]} ({t['status']}, due {t['deadline'][:16]})" for t in hit[:6]))


def _import_row(save: dict, row: dict, asked: datetime, tz) -> dict:
    """A row written in the Notion Tasks table joins the game, exactly as the app's own sync would bring it in."""
    due = due_to_dt(row["due"], tz)
    if due <= asked:
        raise Rejected(f"the Notion row {row['title']!r} was already past due ({due:%a %b %d %H:%M}) when this was asked")
    made = parse_dt(row["created"], tz).astimezone(tz) if row.get("created") else asked
    t = V.new_task(row["title"], "", due, made, row.get("size"), row.get("consequence") or "", None, "notion-sync",
                   row.get("category"), row.get("minutes"))
    t["sync_page"] = row["page_id"]
    save.setdefault("tasks", []).append(t)
    return t


def _open_task(save: dict, cmd: dict, asked: datetime, tz) -> dict:
    """The open task a command names; if it's still only a row in Notion (see resolve), it joins the game first."""
    try:
        return find_task(save, cmd.get("task"), ("open",))
    except Rejected:
        if not cmd.get("_row"):
            raise
        return _import_row(save, cmd["_row"], asked, tz)


def _fingerprint(save: dict, cmd: dict) -> str | None:
    """sha256 of the proof picture (from Notion, or given by chat for a file you sent there); each counts only once."""
    if cmd.get("photo"):
        if cmd.get("_photo_error"):
            raise Rejected(f"the photo couldn't be used: {cmd['_photo_error']}")
        h = (cmd.get("_photo") or {}).get("sha256")
        if not h:
            raise Rejected("the photo wasn't read from Notion")
    elif cmd.get("photo_sha256"):
        h = str(cmd["photo_sha256"]).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", h):
            raise Rejected("photo_sha256 must be the 64-character sha256 of the file you sent in chat")
    else:
        return None
    if h in save.get("proof_hashes", []):
        raise Rejected("that exact file was already used as proof for another task")
    return h


def _proof_kind(save: dict, note: str, link: str, photo: bool, minutes: int, timed: float, at: datetime, tz) -> str:
    """The app's own proof rules (its proof form), for work that's logged after the fact from chat."""
    if len(note) < MIN_NOTE:
        raise Rejected("the proof note must be a real sentence about what was done")
    if photo:
        return "photo"
    if timed >= max(5, round(0.8 * minutes)):
        return "timer"
    if minutes >= V.FILE_REQUIRED_FROM:
        raise Rejected(f"{V.FILE_REQUIRED_FROM}+ min needs a picture or file as proof (photo or photo_sha256)")
    if link and not (save.get("settings") or {}).get("strict_proof", True):
        return "link"
    if minutes > V.OFFSCREEN_MAX_MIN:
        raise Rejected(f"over {V.OFFSCREEN_MAX_MIN} min needs a picture or file as proof (photo or photo_sha256)")
    used = sum(1 for x in save.get("tasks", []) if x.get("proof_kind") == "offscreen" and x.get("completed_at")
               and parse_dt(x["completed_at"], tz).astimezone(tz).date() == at.date())
    if used >= V.OFFSCREEN_PER_DAY:
        raise Rejected(f"that's {V.OFFSCREEN_PER_DAY} finishes without a picture that day already (photo or photo_sha256)")
    return "offscreen"


def _pay_rate(save: dict, t: dict, at: datetime, tz) -> tuple[float, list[str]]:
    """The app's anti-farming cuts (logged within 10 min of being added, over 10 h claimed that day). Never above 1:
    chat pays no early, streak, timer or token extras."""
    paid = sum(x.get("minutes") or 60 for x in save.get("tasks", []) if x.get("status") == "done"
               and (x.get("completed_at") or "")[:10] == at.date().isoformat())
    mult, why = V.payout(int(t.get("reward", 0)), t, parse_dt(t["created"], tz), at, paid, t.get("focus_min") or 0)
    return min(1.0, mult), [w for w in why if w.startswith("−")]


def _finish(save: dict, t: dict, cmd: dict, note: str, now: datetime, at: datetime, tz) -> str:
    """Finish an open task from chat, as of `at`. Returns the summary. Your own tasks pay their listed reward, on
    chat's word that there was proof. A task chat added itself pays what the app would after its own cuts, whatever
    reward the command asks for; added and finished within minutes, it also needs the proof the app's form would."""
    link = str(cmd.get("link") or "").strip()
    if link and not re.match(r"https?://", link):
        raise Rejected("link must be a web address")
    sha = _fingerprint(save, cmd)
    kind, why = "admin", []
    reward, xp_gain = int(t.get("reward", 0)), int(t.get("xp", 0))
    from_chat = t.get("source") == "chat"
    if from_chat:
        if (at - parse_dt(t["created"], tz)).total_seconds() < V.INSTANT_WINDOW_MIN * 60:
            kind = _proof_kind(save, note, link, bool(sha), int(t.get("minutes") or 30), float(t.get("focus_min") or 0),
                               at, tz)
        rate, why = _pay_rate(save, t, at, tz)
        reward, xp_gain = round(reward * rate), max(1, round(xp_gain * rate))
    for key, listed in (("reward", reward), ("xp", xp_gain)):
        if cmd.get(key) is not None:
            v = min(int(cmd[key]), listed) if from_chat else int(cmd[key])
            reward, xp_gain = (v, xp_gain) if key == "reward" else (reward, v)
    photo = cmd.get("_photo") or {}
    t.update(completed_at=at.isoformat(), proof_note=f"{note} (logged from chat)", proof_link=link or photo.get("url") or "",
             proof_file=None, verdict={"approved": True, "comment": "Logged from chat by Claude"}, proof_kind=kind)
    if sha:
        t["proof_sha256"] = sha
        save.setdefault("proof_hashes", []).append(sha)
    if at > parse_dt(t["deadline"], tz):
        t.update(credit_day=parse_dt(t["deadline"], tz).date().isoformat(), clutch=True)
    t.pop("clutch_until", None)
    _ledger(save, reward, f"🏁 Done: {t['title']} (🛠️ from chat)", now)
    save["xp"] = int(save.get("xp", 0)) + xp_gain
    save["streak"] = int(save.get("streak", 0)) + 1
    save["best_streak"] = max(int(save.get("best_streak", 0)), save["streak"])
    t["status"], t["earned"] = "done", reward
    save["last_done_date"] = max(save.get("last_done_date") or "", at.date().isoformat())
    save["rust_days"] = 0
    freed = _free_held(save, at)
    return (f"done: {t['title']} · +{reward} coins, +{xp_gain} XP, streak {save['streak']} ("
            + ("; ".join(why) + "; " if why else "listed reward; ") + "no pit crate)"
            + (f" · proof: {photo.get('name') or 'photo'}" if sha else "") + freed)


def _free_held(save: dict, at: datetime) -> str:
    """🛡️ A finish cancels the penalties still held at that moment, like in the app. Returns the bit for the summary."""
    import shield as SH
    n = SH.cancel_held(save, at)
    return f" · {n} in held penalties cancelled" if n else ""


def _task_add(save: dict, cmd: dict, note: str, now: datetime, at: datetime, tz) -> tuple[dict, str]:
    title = str(cmd.get("title") or "").strip()[:200]
    if not title:
        raise Rejected("task_add needs a title")
    done = cmd.get("done", False)
    if not isinstance(done, bool):
        raise Rejected("done must be true or false")
    same = [t for t in save.get("tasks", []) if t.get("title", "").strip().lower() == title.lower()]
    dup = next((t for t in same if t.get("status") == "open"), None)
    if dup:
        raise Rejected(f"{title!r} is already an open task ({dup['id']}): use complete or move on it")
    import daily
    if done and not cmd.get("force") and any(t.get("status") == "done" and t.get("completed_at") and daily.gday(
            save, parse_dt(t["completed_at"], tz).astimezone(tz)) == daily.gday(save, at) for t in same):
        raise Rejected(f"{title!r} was already finished that day (send force: true if it really happened twice)")
    if cmd.get("minutes") is not None or done:
        if cmd.get("minutes") is None:
            raise Rejected("a finished task needs minutes (how long it honestly took)")
        minutes = _int(cmd, "minutes", 5, V.DAILY_PAID_MINUTES)
    else:
        minutes = None
    cat = str(cmd.get("category") or "").strip().lower()
    if cat and cat not in V.CATEGORIES:
        raise Rejected(f"category must be one of: {', '.join(V.CATEGORIES)}")
    if done:  # always the day you asked: a due date here could credit the finish to some earlier day
        due = daily.day_close(save, daily.gday(save, at), tz)
    elif cmd.get("due"):
        due = parse_due(cmd["due"], tz)
    else:
        raise Rejected("task_add needs a due (2026-12-20, or 2026-12-20 17:00), or done: true")
    if not done and due <= now + timedelta(minutes=5):
        raise Rejected(f"due {due:%a %b %d %H:%M} is not in the future")
    t = V.new_task(title, str(cmd.get("details") or "")[:1000], due, at, None, str(cmd.get("consequence") or "")[:200],
                   _goal_id(save, cmd["goal"]) if cmd.get("goal") else None, "chat", cat or None, minutes,
                   0 if done else daily.day_end(save))
    save.setdefault("tasks", []).append(t)
    if done:
        return t, "added and " + _finish(save, t, cmd, note, now, at, tz)
    when = parse_dt(t["deadline"], tz)
    return t, (f"task added: {title} · due {when:%a %b %d %I:%M %p} · {t['minutes']} min · +{t['reward']}/−{t['penalty']}"
               f" · id {t['id']}")


def _path_get(save: dict, path: str):
    cur = save
    for part in [p for p in str(path).split(".") if p]:
        if isinstance(cur, list):
            if part.lstrip("-").isdigit():
                cur = cur[int(part)]
            else:  # tasks.<id>.field, todos.<id>.field, goals.<id>.field
                hit = [x for x in cur if isinstance(x, dict) and x.get("id") == part]
                if len(hit) != 1:
                    raise Rejected(f"{path}: no item with id {part!r}")
                cur = hit[0]
        elif isinstance(cur, dict):
            if part not in cur:
                raise Rejected(f"{path}: no key {part!r}")
            cur = cur[part]
        else:
            raise Rejected(f"{path}: {part!r} is inside a {type(cur).__name__}")
    return cur


def _short(v, n: int = 160) -> str:
    s = json.dumps(v, default=str, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "…"


# ─────────────── 📍 commitments ───────────────
_KIND_ALIASES = {"quota": "quota", "weekly quota": "quota", "🎯": "quota", "weekly": "weekly", "every week": "weekly",
                 "🔁": "weekly", "oneoff": "oneoff", "one-off": "oneoff", "one off": "oneoff", "📌": "oneoff"}
_STAKE_ALIASES = {"red": "red", "🔴": "red", "yellow": "yellow", "normal": "yellow", "🟡": "yellow",
                  "green": "green", "bonus": "green", "🟢": "green"}
COMMIT_FIELDS = ("name", "stakes", "days", "time", "minutes", "date", "per_week", "stay", "travel", "proof", "goal",
                 "todo", "counts")


def find_commitment(save: dict, ref, active_only: bool = True) -> dict:
    """By id, or by a name that matches exactly one commitment (exact first, then a case-insensitive substring)."""
    import commitments as CM
    ref = str(ref or "").strip()
    if not ref:
        raise Rejected("no commitment given")
    pool = CM.items(save, active_only)
    hit = [c for c in pool if c.get("id") == ref] or [c for c in pool if c.get("name", "").strip().lower() == ref.lower()] \
        or [c for c in pool if ref.lower() in c.get("name", "").lower()]
    if len(hit) == 1:
        return hit[0]
    if not hit:
        raise Rejected(f"no {'active ' if active_only else ''}commitment matches {ref!r}")
    raise Rejected(f"{len(hit)} commitments match {ref!r}: " + "; ".join(f"{c['id']} {c['name']}" for c in hit[:6]))


def _days(v) -> list[int]:
    import commitments as CM
    if v is None:
        return []
    if isinstance(v, str):
        v = [x for x in v.replace("/", ",").replace(" ", ",").split(",") if x]
    out = []
    for x in v:
        if isinstance(x, bool):
            raise Rejected(f"bad day {x!r}")
        if isinstance(x, int):
            if not 0 <= x <= 6:
                raise Rejected(f"day {x} is not 0 (Mon) to 6 (Sun)")
            out.append(x)
            continue
        k = str(x).strip()[:3].title()
        if k not in CM.WD:
            raise Rejected(f"bad day {x!r} (use Mon Tue Wed Thu Fri Sat Sun)")
        out.append(CM.WD.index(k))
    return sorted(set(out))


def _goal_id(save: dict, ref) -> str | None:
    """A goal by id or by a title that matches exactly one goal; "" or null clears the link."""
    if ref in (None, "", False):
        return None
    ref = str(ref).strip()
    gs = [g for g in save.get("goals", []) if not g.get("archived")] or save.get("goals", [])
    hit = [g for g in gs if g.get("id") == ref] or [g for g in gs if g.get("title", "").strip().lower() == ref.lower()] \
        or [g for g in gs if ref.lower() in g.get("title", "").lower()]
    if len(hit) == 1:
        return hit[0]["id"]
    if not hit:
        raise Rejected(f"no goal matches {ref!r}")
    raise Rejected(f"{len(hit)} goals match {ref!r}: " + "; ".join(f"{g['id']} {g.get('title', '')[:40]}" for g in hit[:6]))


def _int(cmd: dict, k: str, lo: int, hi: int) -> int:
    try:
        v = int(cmd[k])
    except (TypeError, ValueError):
        raise Rejected(f"{k} must be a whole number") from None
    if not lo <= v <= hi:
        raise Rejected(f"{k} must be {lo} to {hi}")
    return v


def _commit_fields(save: dict, cmd: dict, kind: str) -> dict:
    """The commitment fields present in cmd, checked and normalised to the save's shape."""
    import commitments as CM
    f = {}
    if "name" in cmd:
        name = str(cmd.get("name") or "").strip()
        if not name:
            raise Rejected("name can't be empty")
        f["name"] = name[:60]
    if "stakes" in cmd:
        st_ = _STAKE_ALIASES.get(str(cmd["stakes"]).strip().lower())
        if not st_:
            raise Rejected("stakes must be red, yellow or green")
        f["stakes"] = st_
    if "days" in cmd:
        f["days"] = _days(cmd["days"])
    if "time" in cmd:
        try:
            hh, mm = (int(x) for x in str(cmd["time"]).split(":"))
            assert 0 <= hh < 24 and 0 <= mm < 60
        except (ValueError, AssertionError):
            raise Rejected("time must be HH:MM (24 h)") from None
        f["time"] = f"{hh:02d}:{mm:02d}"
    if "minutes" in cmd:
        f["minutes"] = _int(cmd, "minutes", 15, 720)
    if "date" in cmd:
        try:
            f["date"] = date.fromisoformat(str(cmd["date"])).isoformat()
        except ValueError:
            raise Rejected("date must be YYYY-MM-DD") from None
    if "per_week" in cmd:
        f["per_week"] = _int(cmd, "per_week", 1, 7)
    if "stay" in cmd:
        f["stay"] = _int(cmd, "stay", 0, 720)
    if "travel" in cmd:
        f["travel"] = _int(cmd, "travel", 0, 240)
    if "proof" in cmd:
        pf = {"tick": "tick", "✅": "tick", "pin": "pin", "location": "pin", "photo": "pin", "📍": "pin"}.get(
            str(cmd["proof"]).strip().lower())
        if not pf:
            raise Rejected("proof must be tick or pin")
        f["proof"] = pf
    if "goal" in cmd:
        f["goal_id"] = _goal_id(save, cmd["goal"])
    for k in ("todo", "counts"):
        if k in cmd:
            if not isinstance(cmd[k], bool):
                raise Rejected(f"{k} must be true or false")
            f[k] = cmd[k]
    if f.get("todo") and kind != "quota":
        raise Rejected("todo (a to-do on session days) is for 🎯 weekly quotas only")
    return f


def _commit_check(c: dict) -> None:
    if c["kind"] == "weekly" and not c.get("days"):
        raise Rejected("a weekly commitment needs days")
    if c["kind"] == "oneoff" and not c.get("date"):
        raise Rejected("a one-off needs a date (YYYY-MM-DD)")
    if c["kind"] == "quota" and c.get("days") and int(c.get("per_week") or 1) > len(c["days"]):
        raise Rejected(f"{c['per_week']} a week can't fit on {len(c['days'])} allowed day(s)")


def _commit_view(save: dict, c: dict, today: date) -> dict:
    import commitments as CM
    v = {"id": c["id"], "name": c["name"], "kind": c["kind"], "stakes": c["stakes"], "proof": CM.proof(c),
         "days": [CM.WD[i] for i in c.get("days") or []], "active": c.get("active", True),
         "warmup_until": CM.counts_from(c).isoformat() if CM.warming_up(c, today) else None,
         "paused_until": c.get("paused_until"), "streak": c.get("streak", 0), "links": CM.link_label(save, c) or None}
    if c["kind"] == "quota":
        v.update(per_week=c.get("per_week"), stay=c.get("stay"), pace=CM.pace_line(save, c, today))
    else:
        v.update(time=c.get("time"), minutes=c.get("minutes"), date=c.get("date"))
    return v


# ─────────────── the commands ───────────────
def is_taps(cmd: dict) -> bool:
    """Dailies logged from phone notifications, filed by the nagger (not something asked for in chat)."""
    return cmd.get("op") == "daily_log" and isinstance(cmd.get("taps"), list)


def _daily_log(save: dict, cmd: dict, now: datetime, at: datetime, tz) -> dict:
    """🔁 Log a daily. From chat: daily (id, or part of its name), add (default 1) or set, and date (default: the day
    the Dailies card was on when it was asked for). From the phone: taps, a list phone_log.py read off ntfy."""
    import dailies as DL
    import phone_log as PL
    if is_taps(cmd):
        taps = [t for t in cmd["taps"] if isinstance(t, dict) and t.get("id") and isinstance(t.get("t"), int)]
        res = PL.apply(save, taps, now)
        if not res["new"]:
            raise Rejected("already counted")
        return {"summary": "logged from the phone: " + (PL.summary(res, PL.day_of(save, now)) or "nothing new"),
                "old": {}, "phone": True}
    d = date.fromisoformat(str(cmd["date"])) if cmd.get("date") else PL.day_of(save, at)
    if d > at.astimezone(tz).date():
        raise Rejected("that day hasn't started yet")
    if d.isoformat() <= (save.get("habits_settled") or ""):
        raise Rejected(f"{d:%a %b %d} is already closed (settled), so its dailies can't change")
    ref = str(cmd.get("daily") or "").strip().lower()
    on = [h for h in DL.habits(save) if DL.active_on(h, d)]
    hit = [h for h in on if h["id"] == ref] or [h for h in on if ref and ref in h["name"].lower()]
    if len(hit) != 1:
        raise Rejected(f"{len(hit)} dailies match {ref!r} on {d:%a %b %d}: " + ", ".join(f"{h['id']} {h['name']}" for h in on))
    h, have = hit[0], DL.count(save, hit[0]["id"], d)
    n = DL.put(save, h["id"], d, _int(cmd, "set", 0, 60) if cmd.get("set") is not None
               else have + (_int(cmd, "add", -60, 60) if cmd.get("add") is not None else 1))
    back = DL.unclaim(save, h["id"], d, lambda s, delta, why: _ledger(s, delta, why, now)) \
        if n < h["target"] and DL.claimed(save, h["id"], d) else 0
    return {"summary": f"{h['name']} {n}/{h['target']} for {d:%a %b %d} (was {have})"
                       + (f" · claim undone, −{back} coins" if back else ""), "old": {"count": have}}


def apply_one(save: dict, cmd: dict, now: datetime, tz) -> dict:
    """Apply one command to `save` in place. Returns {"ok", "summary", "changed": [...], "old": {...}}.
    Raises Rejected (with a reason) if it can't be applied; apply_batch then puts the save back as it was."""
    op = str(cmd.get("op") or "").strip().lower()
    if op not in COMMANDS:
        raise Rejected(f"unknown op {op!r} (known: {', '.join(COMMANDS)})")
    note = str(cmd.get("note") or "").strip()[:300]
    at = asked_at(cmd, now, tz)
    out = {"op": op, "changed": [], "old": {}}

    if op == "get":
        out["summary"] = f"{cmd.get('path', '')} = {_short(_path_get(save, cmd.get('path', '')), 1500)}"
        return out
    if op == "note":
        out["summary"] = f"noted: {note}"
        return out

    if op == "daily_log":
        out.update(_daily_log(save, cmd, now, at, tz))
        return out

    if op == "commit_list":
        import commitments as CM
        cs = CM.items(save, not cmd.get("all"))
        out["summary"] = _short([_commit_view(save, c, now.date()) for c in cs], 6000)
        return out

    if op == "commit_add":
        import commitments as CM
        kind = _KIND_ALIASES.get(str(cmd.get("kind") or "").strip().lower())
        if not kind:
            raise Rejected("kind must be quota, weekly or oneoff")
        f = _commit_fields(save, cmd, kind)
        if not f.get("name"):
            raise Rejected("commit_add needs a name")
        if any(c.get("name", "").strip().lower() == f["name"].lower() for c in CM.items(save)):
            raise Rejected(f"there's already an active commitment called {f['name']!r} (use commit_edit)")
        if "stakes" not in f:
            raise Rejected("commit_add needs stakes (red, yellow or green)")
        c = CM.add(save, f["name"], kind, f["stakes"], now, days=f.get("days"), time=f.get("time", "19:00"),
                   minutes=f.get("minutes", 90), on=date.fromisoformat(f["date"]) if f.get("date") else None,
                   per_week=f.get("per_week", 3), stay=f.get("stay", CM.STAY_DEFAULT), travel=f.get("travel", 20),
                   proof_=f.get("proof"), goal_id=f.get("goal_id"), todo=f.get("todo", False))
        if "counts" in f:
            c["counts"] = f["counts"]
        try:
            _commit_check(c)
        except Rejected:
            save["commitments"].remove(c)
            raise
        out["changed_commitments"] = [c["id"]]
        out["summary"] = (f"commitment added: {c['name']} ({CM.KINDS[kind]}, {CM.STAKES[c['stakes']]['label']}) · id "
                          f"{c['id']} · stakes count from {CM.counts_from(c):%a %b} {CM.counts_from(c).day}"
                          + (f" · {CM.link_label(save, c)}" if CM.link_label(save, c) else ""))
        return out

    if op == "commit_edit":
        import commitments as CM
        c = find_commitment(save, cmd.get("commitment"), active_only=not cmd.get("active"))
        if "kind" in cmd and _KIND_ALIASES.get(str(cmd["kind"]).strip().lower()) != c["kind"]:
            raise Rejected("a commitment's kind can't change (commit_remove it and commit_add a new one)")
        f = _commit_fields(save, cmd, c["kind"])
        if "active" in cmd:
            if cmd["active"] is not True:
                raise Rejected("active: true restores a removed commitment (use commit_remove to remove one)")
            f["active"] = True
        if not f:
            raise Rejected(f"nothing to change (fields: {', '.join(COMMIT_FIELDS)}, active)")
        if "name" in f and any(x is not c and x.get("name", "").strip().lower() == f["name"].lower()
                               for x in CM.items(save)):
            raise Rejected(f"there's already an active commitment called {f['name']!r}")
        old = {k: copy.deepcopy(c.get(k)) for k in f}
        c.update(f)
        if c.get("goal_id") is None:
            c.pop("goal_id", None)
        _commit_check(c)
        out["old"] = old
        out["changed_commitments"] = [c["id"]]
        out["summary"] = f"commitment {c['name']} ({c['id']}): " + "; ".join(
            f"{k} {_short(old[k], 40)} → {_short(c.get(k), 40)}" for k in f)
        return out

    if op == "commit_checkin":
        import commitments as CM
        import daily
        c = find_commitment(save, cmd.get("commitment"))
        if not note:
            raise Rejected("commit_checkin needs a note (what happened, e.g. 'forgot to tick it')")
        try:
            d = date.fromisoformat(str(cmd.get("date") or at.date().isoformat()))
        except ValueError:
            raise Rejected("date must be YYYY-MM-DD") from None
        if d > now.date() or (now.date() - d).days > 7:
            raise Rejected("a check-in can be logged for today or up to 7 days back")
        r = CM.rec(save, c["id"], d) or {}
        if r.get("status") in ("attended", "late", "visit"):
            raise Rejected(f"{c['name']} already has a check-in on {d} ({r['status']})")
        if r.get("status") and not cmd.get("force"):
            raise Rejected(f"{c['name']} on {d} is already settled as {r['status']!r} (send force: true to replace it; "
                           "a flake's cost is not refunded by this, use coins for that)")
        lf = daily.level_factor(save)
        bank = lambda sv, delta, why: _ledger(sv, delta, f"{why} (🛠️ from chat: {note})"[:120], now)  # noqa: E731
        out["old"] = {"attendance": r or None, "coins": save.get("coins"), "streak": c.get("streak")}
        if c["kind"] == "quota":
            if c.get("days") and d.weekday() not in c["days"]:
                raise Rejected(f"{c['name']} only counts on {', '.join(CM.WD[i] for i in c['days'])}")
            if r.get("status"):
                save["attendance"].pop(CM._key(c["id"], d), None)
            msg = CM._count_visit(save, c, d, at, "chat", bank, lf, "admin")
            done, target, _, _ = CM.quota_week(save, c, d)
            out["summary"] = f"{c['name']} visit logged for {d:%a %b} {d.day} ({done}/{target} that week) · " \
                             f"+{CM.rec(save, c['id'], d)['paid']} coins" if msg else f"{c['name']}: nothing to log"
        else:
            start = CM.start_on(c, d, now.tzinfo)
            if not start:
                raise Rejected(f"{c['name']} wasn't on {d}")
            status_ = "late" if cmd.get("late") else "attended"
            pay = round(CM.STAKES[c["stakes"]]["pay"] * lf * (1 if status_ == "attended" else 0.5))
            CM._set(save, c["id"], d, status=status_, at=at.isoformat(), how="chat", dist=None, paid=pay)
            CM._streak_after(c, status_, now)
            bank(save, pay, f"📍 {c['name']}" + (" (late)" if status_ == "late" else ""))
            out["summary"] = f"{c['name']} {status_} logged for {d:%a %b} {d.day} · +{pay} coins · streak {c['streak']}"
        return out

    if op == "commit_pause":
        c = find_commitment(save, cmd.get("commitment"))
        try:
            until = date.fromisoformat(str(cmd.get("until") or ""))
        except ValueError:
            raise Rejected("commit_pause needs until: YYYY-MM-DD (the last paused day)") from None
        if until < now.date():
            raise Rejected(f"{until} is in the past")
        out["old"] = {"paused_until": c.get("paused_until")}
        c["paused_until"] = until.isoformat()
        out["summary"] = f"⏸️ {c['name']} paused through {until:%a %b} {until.day} (no sessions, no flakes, streak kept)"
        return out

    if op == "commit_resume":
        c = find_commitment(save, cmd.get("commitment"))
        if not c.get("paused_until"):
            raise Rejected(f"{c['name']} isn't paused")
        out["old"] = {"paused_until": c.pop("paused_until")}
        out["summary"] = f"▶️ {c['name']} is back on"
        return out

    if op == "commit_remove":
        c = find_commitment(save, cmd.get("commitment"))
        out["old"] = {"active": True}
        c["active"] = False
        out["summary"] = (f"removed {c['name']} ({c['id']}); its history stays in the stats "
                          "(commit_edit with active: true brings it back)")
        return out

    if op == "task_add":
        out["old"] = {k: save.get(k) for k in ("coins", "xp", "streak")}
        t, out["summary"] = _task_add(save, cmd, note, now, at, tz)
        out["changed"] = [t["id"]]
        return out

    if op == "complete":
        if not note:
            raise Rejected("complete needs a note saying what the proof is")
        t = _open_task(save, cmd, at, tz)
        out["old"] = {"status": t["status"], "coins": save.get("coins"), "xp": save.get("xp"), "streak": save.get("streak")}
        out["summary"] = _finish(save, t, cmd, note, now, at, tz)
        out["changed"] = [t["id"]]
        return out

    if op == "redeem":
        t = find_task(save, cmd.get("task"), ("failed",))
        if not note:
            raise Rejected("redeem needs a note saying what the proof is")
        if t.get("failed_at") and not cmd.get("force"):
            left = parse_dt(t["failed_at"], tz) + timedelta(hours=REDEEM_WINDOW_H) - at
            if left.total_seconds() < 0:
                raise Rejected(f"the {REDEEM_WINDOW_H} h redeem window closed {-left} ago (send force: true to override)")
        refund = int(t.get("penalty", 0)) // 2
        out["old"] = {"status": t["status"], "coins": save.get("coins"), "xp": save.get("xp")}
        t.update(completed_at=at.isoformat(), proof_note=f"{note} (logged from chat)", proof_kind="admin",
                 verdict={"approved": True, "comment": "Logged from chat by Claude"})
        _ledger(save, refund, f"🩹 Redeemed: {t['title']} (🛠️ from chat)", now)
        save["xp"] = int(save.get("xp", 0)) + int(t.get("xp", 0)) // 2
        t["status"], t["earned"] = "redeemed", refund
        for p in save.get("penalty_box", []):
            if p.get("task_id") == t["id"] and not p.get("served"):
                p.update(served=True, served_at=now.isoformat(), how="redeemed")
        save["last_done_date"] = now.date().isoformat()
        save["rust_days"] = 0
        out["changed"] = [t["id"]]
        out["summary"] = (f"redeemed: {t['title']} · +{refund} coins, +{int(t.get('xp', 0)) // 2} XP"
                          + _free_held(save, at))
        return out

    if op == "cancel":
        t = _open_task(save, cmd, at, tz)
        out["old"] = {"status": t["status"]}
        t.update(status="cancelled", cancelled_at=now.isoformat(), cancel_reason=f"🛠️ from chat: {note}".strip(": "))
        t.pop("mission_day", None)
        save.setdefault("removals", []).append({"at": now.isoformat(), "title": t["title"][:80], "reason": "from chat",
                                                "note": note[:200]})
        del save["removals"][:-50]
        _ledger(save, 0, f"🗑️ Removed: {t['title'][:50]} (from chat{': ' + note[:60] if note else ''})", now)
        out["changed"] = [t["id"]]
        out["summary"] = f"cancelled (no penalty): {t['title']}"
        return out

    if op == "move":
        t = _open_task(save, cmd, at, tz)
        new = parse_due(cmd.get("due"), tz)
        if new <= now + timedelta(minutes=5):
            raise Rejected(f"new due {new:%a %b %d %H:%M} is not in the future")
        out["old"] = {"deadline": t["deadline"]}
        t.update(deadline=new.isoformat(), moved_from=t["deadline"])
        t.pop("_sig", None)  # its Notion row and calendar card re-sync with the new date
        out["changed"] = [t["id"]]
        out["summary"] = f"moved: {t['title']} · {out['old']['deadline'][:16]} → {new:%a %b %d %I:%M %p}"
        return out

    if op == "rename":
        t = find_task(save, cmd.get("task"))
        title = str(cmd.get("title") or "").strip()
        if not title:
            raise Rejected("rename needs a title")
        out["old"] = {"title": t["title"]}
        t["title"] = title[:200]
        t.pop("_sig", None)
        out["changed"] = [t["id"]]
        out["summary"] = f"renamed: {out['old']['title']} → {title}"
        return out

    if op == "coins":
        delta = int(cmd.get("delta", 0))
        if not delta or not note:
            raise Rejected("coins needs a non-zero delta and a note (the reason goes in the ledger)")
        if abs(delta) > 5000 and not cmd.get("force"):
            raise Rejected(f"{delta} is a big jump (send force: true if you mean it)")
        out["old"] = {"coins": save.get("coins")}
        _ledger(save, delta, f"🛠️ Adjusted from chat: {note}"[:120], now)
        out["summary"] = f"coins {out['old']['coins']} → {save['coins']} ({delta:+})"
        return out

    if op == "xp":
        delta = int(cmd.get("delta", 0))
        if not delta or not note:
            raise Rejected("xp needs a non-zero delta and a note")
        out["old"] = {"xp": save.get("xp")}
        save["xp"] = max(0, int(save.get("xp", 0)) + delta)
        out["summary"] = f"xp {out['old']['xp']} → {save['xp']} (level {level_of(save['xp'])})"
        return out

    if op == "streak":
        val = int(cmd.get("value", -1))
        if val < 0 or not note:
            raise Rejected("streak needs value ≥ 0 and a note")
        out["old"] = {"streak": save.get("streak")}
        save["streak"] = val
        save["best_streak"] = max(int(save.get("best_streak", 0)), val)
        out["summary"] = f"streak {out['old']['streak']} → {val}"
        return out

    if op == "holiday":
        import daily
        start = date.fromisoformat(str(cmd.get("start") or now.date().isoformat()))
        end = date.fromisoformat(str(cmd.get("end") or ""))
        before = copy.deepcopy(save.get("vacations", []))
        # a day's notice counts from when you asked: asked at 10 PM, applied after midnight, tomorrow is still tomorrow
        ok, msg = daily.book_vacation(save, start, end, at.date(), str(cmd.get("kind") or "holiday"))
        if not ok:
            raise Rejected(msg)
        out["old"] = {"vacations": before}
        out["summary"] = msg
        return out

    if op == "holiday_off":
        today = now.date().isoformat()
        before = copy.deepcopy(save.get("vacations", []))
        for v in save.get("vacations", []):
            if v.get("cancelled") or v.get("kind") != str(cmd.get("kind") or "holiday"):
                continue
            if v["start"] <= today <= v["end"]:
                import daily
                daily.end_days_off(v, now.date())  # stops after today: today stays off, qualifying is back tomorrow
                out["old"] = {"vacations": before}
                out["summary"] = f"holiday ended: it now runs {v['start']} to {v['end']}{' (cancelled)' if v.get('cancelled') else ''}"
                return out
        raise Rejected("no holiday running today")

    if op == "todo_add":
        title = str(cmd.get("title") or "").strip()
        if not title:
            raise Rejected("todo_add needs a title")
        todos = save.setdefault("todos", [])
        if any(not x.get("done") and x.get("title", "").strip().lower() == title.lower() for x in todos):
            raise Rejected(f"already on the to-do list: {title}")
        d_ = {"id": uuid.uuid4().hex[:8], "title": title[:200],
              "minutes": int(cmd["minutes"]) if cmd.get("minutes") else None, "created": now.isoformat()}
        open_ = [x for x in todos if not x.get("done")]
        todos.insert(len(open_), d_)  # after the open ones, before any kept done ones
        out["summary"] = f"to-do added: {title}" + (f" ({d_['minutes']} min)" if d_["minutes"] else "")
        return out

    if op == "todo_done":
        ref = str(cmd.get("todo") or "").strip().lower()
        todos = save.get("todos", [])
        hit = [x for x in todos if x.get("id") == ref] or [x for x in todos if ref and ref in x.get("title", "").lower()]
        if len(hit) != 1:
            raise Rejected(f"{len(hit)} to-dos match {ref!r}: " + "; ".join(f"{x['id']} {x['title'][:40]}" for x in hit[:6]))
        save["todos"] = [x for x in todos if x is not hit[0]]
        import todo_sync as TS
        TS.tombstone(save, hit[0]["id"], "Done")  # 📝 its Notion row says Done on the next sync
        out["old"] = {"todo": hit[0]}
        out["summary"] = f"to-do removed: {hit[0]['title']}"
        return out

    if op == "set":
        path = str(cmd.get("path") or "")
        parts = [p for p in path.split(".") if p]
        if not parts or parts[0] in ("tasks", "ledger", "journal", "rev", "todos") and len(parts) == 1:
            raise Rejected("set needs a path below the top level for tasks/ledger/journal/todos (and never rev)")
        if parts[0] == "rev":
            raise Rejected("rev is managed by the app")
        if not note:
            raise Rejected("set needs a note")
        parent = _path_get(save, ".".join(parts[:-1]))
        key = parts[-1]
        if isinstance(parent, list):
            if not key.lstrip("-").isdigit():
                raise Rejected(f"{path}: the last part must be an index into a list")
            key = int(key)
            if not -len(parent) <= key < len(parent):
                raise Rejected(f"{path}: index out of range")
            old = parent[key]
        elif isinstance(parent, dict):
            if key not in parent and not cmd.get("create"):
                raise Rejected(f"{path}: no such key (send create: true to add it)")
            old = parent.get(key)
        else:
            raise Rejected(f"{path}: parent is a {type(parent).__name__}")
        new = cmd.get("value")
        if old is not None and new is not None and type(old) is not type(new) and not (
                isinstance(old, (int, float)) and isinstance(new, (int, float)) and not isinstance(new, bool)) \
                and not cmd.get("force"):
            raise Rejected(f"{path}: was a {type(old).__name__}, got a {type(new).__name__} (send force: true)")
        parent[key] = new
        out["old"] = {path: old}
        out["summary"] = f"set {path}: {_short(old)} → {_short(new)}"
        return out

    raise Rejected(f"{op} not handled")


def file_taps(n: Notion, parent: str, save: dict, topic: str | None, now: datetime) -> int:
    """📲 The nagger's part of logging from the phone: put taps ntfy still holds (it forgets them after 12 h) on the
    Admin page as one command, unless the save or a waiting command already has them. Returns how many were filed."""
    import phone_log as PL
    taps = PL.unseen(save, PL.read(topic))
    if not taps:
        return 0
    page = ensure_page(n, parent)
    waiting = {t.get("id") for c in read_page(n, page)["commands"] if c.get("state") == "queued" and is_taps(c)
               for t in c["taps"] if isinstance(t, dict)}
    taps = [t for t in taps if t["id"] not in waiting]
    if taps:
        enqueue(n, page, [PL.command(taps)], "phone", now)
    return len(taps)


def apply_batch(save: dict, cmds: list[dict], now: datetime, tz, by: str, early: bool = False) -> list[dict]:
    """Apply queued commands in order. Each one is all-or-nothing (a rejected command leaves the save as it was).
    Returns one result per command it dealt with; skips ids the save says were already applied. A command whose photo
    Notion couldn't hand over just now stays queued (no result).

    early: the app's look at the queue right before it charges anything. Your Notion rows aren't synced yet at that
    point, so a command that doesn't fit is left queued for the normal pass instead of being rejected; from then on
    only commands a penalty can hinge on (SETTLES) go ahead of it, the rest keep their place behind it."""
    results, held_up = [], False
    for c in cmds:
        cid = c.get("id") or uuid.uuid4().hex[:10]
        if cid in save.setdefault("admin_done", []):
            before = next((x.get("summary") for x in reversed(save.get("admin_log", [])) if x.get("id") == cid
                           and x.get("state") == "applied"), None)
            results.append({"id": cid, "state": "applied", "summary": before or "already applied earlier", "by": by,
                            "at": now.isoformat(), "block": c.get("block"), "again": True})
            continue
        op = str(c.get("op") or "").strip().lower()
        if c.get("_wait") or early and (op in READ_ONLY or held_up and op not in SETTLES):
            held_up = held_up or op not in READ_ONLY
            continue
        snap = copy.deepcopy(save)
        try:
            r = apply_one(save, c, now, tz)
            state_ = "read" if r["op"] in READ_ONLY else "applied"
            results.append({"id": cid, "state": state_, "summary": r["summary"], "old": r.get("old") or {},
                            "changed": r.get("changed") or [], "by": by, "at": now.isoformat(), "block": c.get("block"),
                            **({"phone": True} if r.get("phone") else {})})
            if state_ == "applied":
                save["admin_done"].append(cid)
                del save["admin_done"][:-DONE_KEEP]
        except (Rejected, KeyError, ValueError, TypeError, IndexError, AttributeError) as e:
            save.clear()
            save.update(snap)
            if early:
                held_up = True
                continue
            results.append({"id": cid, "state": "rejected", "summary": f"{type(e).__name__}: {e}"[:600], "by": by,
                            "at": now.isoformat(), "block": c.get("block")})
    log = save.setdefault("admin_log", [])
    log.extend({k: r[k] for k in ("id", "state", "summary", "by", "at")} for r in results
               if not r.get("again") and not r.get("phone"))
    del log[:-50]
    return results


# ─────────────── what a command points at in Notion ───────────────
class _Later(Exception):
    """Notion (or its file store) didn't answer: try this command again on the next pass."""


def _ask(n: Notion, path: str) -> dict:
    try:
        return n.req("GET", path)
    except NotionError as e:
        if re.match(r"Notion 4\d\d", str(e)):
            raise Rejected("Notion can't open that link (is it inside the Deadline or Die page?)") from None
        raise _Later(str(e)) from None


def fetch_photo(n: Notion, ref: str) -> dict:
    """The picture (or PDF) a Notion link points at: {"sha256", "name", "url"}. `ref` is a link or id of the picture
    itself, or of a page holding it, like the task's own row; on a page the newest one counts."""
    ref = str(ref or "").strip()
    frag = clean_id(ref.split("#", 1)[1]) if "#" in ref else ""
    rid = frag if re.fullmatch(r"[0-9a-fA-F]{32}", frag) else clean_id(ref)
    if not re.fullmatch(r"[0-9a-fA-F]{32}", rid):
        raise Rejected("photo must be a Notion link: the picture, or the page it's on")
    b = _ask(n, f"/blocks/{rid}")
    found = [b] if b.get("type") in PHOTO_TYPES else []
    if not found:
        try:
            kids = n.children(rid)
        except NotionError as e:
            raise _Later(str(e)) from None
        found = sorted((k for k in kids if k.get("type") in PHOTO_TYPES), key=lambda k: k.get("created_time") or "")
    f, name = None, ""
    if found:
        f = found[-1][found[-1]["type"]]
        name = f.get("name") or ""
    elif b.get("type") == "child_page":
        props = _ask(n, f"/pages/{rid}").get("properties", {})
        f = ((props.get("Proof file") or {}).get("files") or [None])[-1]
        name = (f or {}).get("name") or ""
    if not f:
        raise Rejected("there's no picture or file there")
    url = (f.get("file") or {}).get("url") if f.get("type") == "file" else None
    if not str(url or "").startswith("https://"):
        raise Rejected("the picture has to be uploaded into Notion, not linked from another site")
    try:
        r = n.s.get(url, timeout=60)
    except requests.RequestException as e:
        raise _Later(type(e).__name__) from None
    if r.status_code >= 500:
        raise _Later(f"file {r.status_code}")
    if r.status_code >= 400:
        raise Rejected(f"Notion's file link didn't open ({r.status_code})")
    if not r.content or len(r.content) > PHOTO_MAX:
        raise Rejected("the file is empty or over 20 MB")
    return {"sha256": hashlib.sha256(r.content).hexdigest(), "name": name[:60], "url": f"https://www.notion.so/{rid}"}


def resolve(n: Notion, tasks_db: str | None, save: dict, cmds: list[dict]) -> None:
    """Read what queued commands point at in Notion, before any of them is applied: a proof picture ("photo"), or a
    task that's still only a row in the Tasks table because the app hasn't been opened since it was written there.
    Notes what it found on the command itself (keys starting with _, never written back)."""
    rows = None
    for c in cmds:
        for k in ("_photo", "_photo_error", "_row", "_wait"):  # from an earlier look: ask again
            c.pop(k, None)
        if c.get("id") in save.get("admin_done", []):
            continue
        op = str(c.get("op") or "").strip().lower()
        if c.get("photo") and op in ("task_add", "complete"):
            try:
                c["_photo"] = fetch_photo(n, c["photo"])
            except Rejected as e:
                c["_photo_error"] = str(e)
            except _Later:
                c["_wait"] = True
        ref = str(c.get("task") or "").strip().lower()
        if op not in ("complete", "cancel", "move") or not ref or not tasks_db:
            continue
        if any(t.get("status") == "open" and (t.get("id") == ref or ref in t.get("title", "").lower())
               for t in save.get("tasks", [])):
            continue
        if rows is None:
            try:
                mine = {str(t.get("sync_page") or "").replace("-", "") for t in save.get("tasks", [])}
                rows = [r for r in pull_rows(n, tasks_db) if r["title"] and r["due"] and not r["app_id"]
                        and r["status"] in (None, "", "Open") and r["page_id"].replace("-", "") not in mine]
            except NotionError:
                c["_wait"] = True
                continue
        page = clean_id(ref)
        hit = [r for r in rows if r["page_id"].replace("-", "") == page] \
            or [r for r in rows if r["title"].lower() == ref] or [r for r in rows if ref in r["title"].lower()]
        if len(hit) == 1:
            c["_row"] = hit[0]


# ─────────────── a status read for chat ───────────────
def _lands(save: dict, h: dict, tz):
    import shield as SH
    try:
        return SH.lands_at(save, h, tz).isoformat()
    except (KeyError, ValueError):
        return h.get("until")


def status(save: dict, now: datetime, tz, admin: dict | None = None) -> dict:
    """Everything chat needs to answer "where am I at?", compact and in local time."""
    def local(s):
        try:
            return parse_dt(s, tz).astimezone(tz).strftime("%a %b %d %I:%M %p")
        except Exception:  # noqa: BLE001
            return s
    tasks = save.get("tasks", [])
    open_ = sorted((t for t in tasks if t.get("status") == "open"), key=lambda t: t.get("deadline", ""))
    redeem = [t for t in tasks if t.get("status") == "failed" and t.get("failed_at")
              and now - parse_dt(t["failed_at"], tz) < timedelta(hours=REDEEM_WINDOW_H)]
    today = now.date().isoformat()
    out = {
        "now": now.strftime("%a %b %d %I:%M %p"),
        "rev": save.get("rev"), "saved_at": local(save["saved_at"]) if save.get("saved_at") else None,
        "coins": save.get("coins"), "streak": save.get("streak"), "best_streak": save.get("best_streak"),
        "xp": save.get("xp"), "level": level_of(int(save.get("xp", 0))),
        "car": (save.get("car") or {}).get("condition"), "rival_heat": save.get("rival_heat"),
        "shields": save.get("shields"), "held": [{"amount": h.get("amount"), "reason": h.get("reason"),
                                                  "until": local(_lands(save, h, tz))} for h in save.get("held", [])],
        "debt_since": save.get("debt_since"),
        "open_tasks": [{"id": t["id"], "title": t["title"], "due": local(t["deadline"]), "reward": t.get("reward"),
                        "penalty": t.get("penalty"), "todo_block": bool(t.get("todo_block")),
                        "mission_day": t.get("mission_day")} for t in open_[:25]],
        "redeemable": [{"id": t["id"], "title": t["title"], "missed": local(t["failed_at"]),
                        "closes": local((parse_dt(t["failed_at"], tz) + timedelta(hours=REDEEM_WINDOW_H)).isoformat())}
                       for t in redeem],
        "penalty_box": [p.get("consequence") for p in save.get("penalty_box", []) if not p.get("served")],
        "todos": [{"id": x["id"], "title": x["title"], "minutes": x.get("minutes")}
                  for x in save.get("todos", []) if not x.get("done")],
        "days_off": [v for v in save.get("vacations", []) if not v.get("cancelled") and v.get("end", "") >= today],
        "commitments": [_commit_view(save, c, now.date()) for c in save.get("commitments", []) if c.get("active", True)],
        "ledger": [f"{x.get('ts', '')[5:16]} {x.get('delta'):+} {x.get('reason', '')[:60]}"
                   for x in save.get("ledger", [])[:8]],
        "admin_log": save.get("admin_log", [])[-6:],
    }
    try:
        import daily
        stt = daily.status(save, now)
        out["today"] = {"qualified": stt.get("qualified"), "missed": stt.get("missed"), "rest": stt.get("rest"),
                        "mission": len(stt.get("mission") or []), "mission_done": len(stt.get("mission_done") or []),
                        "cutoff": f"{stt['deadline']:%I:%M %p}" if stt.get("deadline") else None,
                        "day_streak": stt.get("day_streak")}
    except Exception as e:  # noqa: BLE001
        out["today"] = f"couldn't read ({type(e).__name__}: {e})"[:200]
    if admin:
        out["app_heartbeat"] = admin.get("heartbeat")
        out["nagger"] = admin.get("nagger")
        out["queued"] = [c for c in admin.get("commands", []) if c.get("state") == "queued"]
    return out


# ─────────────── the Admin page in Notion ───────────────
def ensure_page(n: Notion, parent: str) -> str:
    for b in n.children(clean_id(parent)):
        if b.get("type") == "child_page" and (b.get("child_page") or {}).get("title") == ADMIN_PAGE_TITLE:
            return b["id"]
    return n.req("POST", "/pages", json={
        "parent": {"type": "page_id", "page_id": clean_id(parent)}, "icon": {"type": "emoji", "emoji": "🛠️"},
        "properties": {"title": {"title": rt(ADMIN_PAGE_TITLE)}},
        "children": [
            {"object": "block", "type": "callout", "callout": {
                "rich_text": rt("Chat → app adjustments. Each code block below is one command and, once run, its "
                                "result (the audit log). Add one with the Admin workflow on GitHub. The app applies "
                                "queued ones on your next tap; when the app's been quiet, the workflow or the nagger "
                                "does, after backing up the save."), "icon": {"type": "emoji", "emoji": "ℹ️"}}},
            {"object": "block", "type": "callout", "callout": {
                "rich_text": rt(f"{HEARTBEAT_MARK} · never"), "icon": {"type": "emoji", "emoji": "💓"}}},
            {"object": "block", "type": "callout", "callout": {
                "rich_text": rt(f"{NAGGER_MARK} · never"), "icon": {"type": "emoji", "emoji": "📣"}}},
        ]})["id"]


def read_page(n: Notion, page_id: str) -> dict:
    """{"heartbeat": {...}|None, "nagger": {...}|None, "commands": [cmd + {"block": id}], "blocks": {...}}"""
    out = {"heartbeat": None, "nagger": None, "commands": [], "hb_block": None, "nag_block": None, "result_block": None}
    for b in n.children(page_id):
        t = b.get("type")
        if t == "callout":
            txt = plain(b["callout"].get("rich_text"))
            for mark, key in ((HEARTBEAT_MARK, "heartbeat"), (NAGGER_MARK, "nagger")):
                if txt.startswith(mark):
                    out["hb_block" if key == "heartbeat" else "nag_block"] = b["id"]
                    body = txt[len(mark):].lstrip(" ·")
                    try:
                        out[key] = json.loads(body)
                    except ValueError:
                        out[key] = None
        elif t == "code":
            if plain(b["code"]["rich_text"]).startswith(RESULT_MARK):
                out["result_block"] = b["id"]
                continue
            try:
                c = json.loads(plain(b["code"]["rich_text"]))
            except ValueError:
                c = {"state": "rejected", "summary": "not valid JSON"}
            if isinstance(c, dict):
                c["block"] = b["id"]
                c.setdefault("state", "queued")
                c["id"] = c.get("id") or b["id"].replace("-", "")  # typed in by hand: still never applied twice
                c["_created"] = b.get("created_time")
                out["commands"].append(c)
    return out


def _chunks(txt: str, cap_chars: int) -> list[dict]:
    """Rich-text pieces of at most 2000 UTF-16 units each (Notion's limit counts emoji as 2, so 2000 characters of a
    result with emoji in it used to be refused), at most 100 pieces, no more than cap_chars characters in all."""
    out, cur, n = [], [], 0
    for ch in txt[:cap_chars]:
        w = 2 if ord(ch) > 0xFFFF else 1
        if n + w > 2000:
            out.append("".join(cur))
            cur, n = [], 0
        cur.append(ch)
        n += w
    if cur:
        out.append("".join(cur))
    return [{"type": "text", "text": {"content": c}} for c in out[:100]]


def _code(obj: dict) -> dict:
    txt = json.dumps({k: v for k, v in obj.items() if k != "block" and not k.startswith("_")}, ensure_ascii=False, default=str)
    return {"rich_text": _chunks(txt, 18000), "language": "json"}


def enqueue(n: Notion, page_id: str, cmds: list[dict], by: str, now: datetime) -> list[dict]:
    out = []
    for c in cmds:
        if str(c.get("op", "")).lower() not in COMMANDS:
            raise Rejected(f"unknown op {c.get('op')!r}")
        c = dict(c, id=c.get("id") or uuid.uuid4().hex[:10], state="queued", queued_by=by, queued_at=now.isoformat())
        r = n.req("PATCH", f"/blocks/{page_id}/children",
                  json={"children": [{"object": "block", "type": "code", "code": _code(c)}]})
        c["block"] = r["results"][0]["id"]
        out.append(c)
    return out


def record(n: Notion, cmd: dict, result: dict) -> None:
    """Rewrite a queued command's block with its outcome."""
    merged = {k: v for k, v in cmd.items() if k != "block"}
    merged.update({k: v for k, v in result.items() if k not in ("id", "again")})
    n.req("PATCH", f"/blocks/{cmd['block']}", json={"code": _code(merged)})


def prune(n: Notion, info: dict) -> int:
    done = [c for c in info["commands"] if c.get("state") != "queued"]
    gone = 0
    taps = [c for c in done if is_taps(c)]
    done = [c for c in done if not is_taps(c)]
    for c in taps[:-KEEP_TAPS] + done[:-KEEP_LOG]:
        try:
            n.req("DELETE", f"/blocks/{c['block']}")
            gone += 1
        except NotionError:
            pass
    return gone


def write_result(n: Notion, page_id: str, info: dict | None, header: str, obj) -> None:
    """Put the Admin workflow's result on the Admin page: one code block, "ADMIN RESULT · <header>" then the JSON,
    replaced on every run (chat reads it there; the public Action log only says it was written)."""
    txt = f"{RESULT_MARK} · {header}\n" + json.dumps(obj, ensure_ascii=False, default=str, indent=1)
    code = {"rich_text": _chunks(txt, 190000), "language": "json"}
    blk = (info or {}).get("result_block")
    if blk:
        try:
            n.req("PATCH", f"/blocks/{blk}", json={"code": code})
            return
        except NotionError:
            pass  # deleted by hand: add a new one
    n.req("PATCH", f"/blocks/{page_id}/children", json={"children": [{"object": "block", "type": "code", "code": code}]})


def beat(n: Notion, page_id: str, info: dict, key: str, data: dict) -> None:
    mark, blk = (HEARTBEAT_MARK, info.get("hb_block")) if key == "heartbeat" else (NAGGER_MARK, info.get("nag_block"))
    body = {"rich_text": rt(f"{mark} · {json.dumps(data, default=str)}")}
    if blk:
        n.req("PATCH", f"/blocks/{blk}", json={"callout": body})
    else:
        n.req("PATCH", f"/blocks/{page_id}/children", json={"children": [{"object": "block", "type": "callout",
               "callout": dict(body, icon={"type": "emoji", "emoji": "💓" if key == "heartbeat" else "📣"})}]})


def app_quiet_min(save: dict, info: dict, now: datetime, tz) -> float:
    """Minutes since the app last saved or checked in (whichever is later)."""
    stamps = [save.get("saved_at"), (info.get("heartbeat") or {}).get("at")]
    seen = [parse_dt(s, tz) for s in stamps if s]
    return (now - max(seen)).total_seconds() / 60 if seen else 1e9


# ─────────────── applying the queue outside the app (workflow / nagger) ───────────────
def plan_alarms(save: dict, now: datetime, tz) -> tuple | None:
    """⏰ What the phone's queued alarms need after these changes: (to post, to cancel, profile). Updates the save's own
    map of what's queued, like the app does. None if it can't be worked out (the change itself still goes through)."""
    try:
        import alarms as AL
        import insights as I
        prof = I.profile(save, now.date(), tz)  # same profile as the app and the nagger → the same plan
        post, cancel, save["alarms"] = AL.diff(AL.plan(save, now, prof), save.get("alarms", {}), now)
        return post, cancel, prof
    except Exception:  # noqa: BLE001 — alarms are best-effort, the nagger re-syncs them later
        return None


def send_alarms(save: dict, topic: str, now: datetime, todo: tuple | None, click: str | None) -> dict:
    """Queue/cancel them on ntfy (one retry), then sweep out anything still held that the plan doesn't want.
    Counts and error types only: an error's own text could quote the secret topic."""
    if todo is None:
        return {"error": "couldn't work out the alarms; the nagger re-syncs them on its next run"}
    import alarms as AL
    post, cancel, prof = todo
    out = {"queued": len(post), "cancelled": len(cancel)}
    try:
        bad = set(AL.send(topic, post, cancel, click))
        if bad:
            bad = AL.send(topic, [a for a in post if a["seq"] in bad], [a for a in cancel if a["seq"] in bad], click)
        out["failed"] = len(bad)
        out["swept"] = len(AL.reconcile(save, topic, now, prof, ghosts_only=True)[1])
    except Exception as e:  # noqa: BLE001
        out["error"] = type(e).__name__
    return out


def process_outside(n: Notion, parent: str, ids: dict, save: dict, now: datetime, tz, by: str,
                    force_cold: bool = False, topic: str | None = None, click: str | None = None) -> dict:
    """Apply queued commands straight to the Notion save, but only when the app is cold. Backs up first, bumps the
    rev well past any open tab's copy, pushes the touched task rows, rewrites each block with its result.
    topic: the ntfy topic, to bring the phone's queued alarms in line too (the nagger leaves it out: it syncs its own
    right after)."""
    from notion_store import save_json, upsert_task, update_dashboard
    page = ensure_page(n, parent)
    info = read_page(n, page)
    queued = [c for c in info["commands"] if c.get("state") == "queued"]
    quiet = app_quiet_min(save, info, now, tz)
    rep = {"queued": len(queued), "app_quiet_min": round(quiet, 1), "applied": [], "waiting": False}
    if not queued:
        prune(n, info)
        return rep
    if quiet < COLD_MIN and not force_cold:
        rep["waiting"] = True
        return rep
    if not save or save.get("tasks") is None:
        rep["error"] = "no save to apply to"
        return rep
    import backups as BK
    try:
        if not all(is_taps(c) for c in queued):  # glasses of water don't push the daily backups off the shelf
            BK.snapshot(n, parent, json.dumps(save, default=str), f"before admin ({len(queued)} command(s))", now)
    except Exception as e:  # noqa: BLE001 — no backup, no write
        rep["error"] = f"backup failed, nothing applied: {e}"
        return rep
    resolve(n, ids.get("tasks_db"), save, queued)
    rev0, snap = int(save.get("rev", 0)), copy.deepcopy(save)
    results = apply_batch(save, queued, now, tz, by)
    if any(r["state"] == "applied" for r in results) and not force_cold:
        from notion_store import load_json
        try:  # the backup and lookups took a while: did you open the app meanwhile?
            fresh = load_json(n, ids["save_page"])
            busy = bool(fresh) and (int(fresh.get("rev", 0)) != rev0
                                    or app_quiet_min(fresh, read_page(n, page), now, tz) < COLD_MIN)
        except ValueError:  # half-written: the app is saving right now
            fresh, busy = None, True
        except NotionError:  # can't check: go by the look we had, as before
            fresh, busy = None, False
        if busy:
            save.clear()
            save.update(fresh or snap)
            rep["waiting"] = True  # still queued: the app applies them, on top of what you just did
            return rep
    if any(r["state"] == "applied" for r in results):
        save["rev"] = int(save.get("rev", 0)) + REV_JUMP
        save["saved_at"] = now.isoformat()
        goals = {g["id"]: g.get("title", "") for g in save.get("goals", [])}
        touched = [(r, t) for r in results for tid in r.get("changed", [])
                   for t in save.get("tasks", []) if t.get("id") == tid]

        def push_rows(pairs: list) -> None:
            for r, t in pairs:
                try:
                    upsert_task(n, ids["tasks_db"], t, goals.get(t.get("goal_id"), ""))
                except Exception as e:  # noqa: BLE001 — the app re-pushes rows on its next save anyway
                    r["summary"] += f" (Notion row not updated: {e})"[:120]
        had_row = [x for x in touched if x[1].get("sync_page")]
        alarms = plan_alarms(save, now, tz) if topic else None
        push_rows([x for x in touched if not x[1].get("sync_page")])  # a new task gets its row before the save is
        save_json(n, ids["save_page"], save, budget=30)               # written, so the app never adds a second one
        if topic:  # ⏰ only once the save is written: a cancelled task's countdown must not still buzz
            rep["alarms"] = send_alarms(save, topic, now, alarms, click or save.get("settings", {}).get("app_url"))
            import widget_feed as WF
            WF.publish(topic, save, now)  # 📱 the Home Screen widget shows it too
        push_rows(had_row)
        if ids.get("dashboard"):
            try:
                update_dashboard(n, ids["dashboard"], save, tz, save.get("settings", {}).get("app_url"))
            except NotionError:
                pass
    by_block = {c["block"]: c for c in queued}
    for r in results:
        record(n, by_block[r["block"]], r)
    rep["applied"] = results
    if len(results) < len(queued):
        rep["left_queued"] = len(queued) - len(results)
    rep["rev"] = save.get("rev")
    prune(n, read_page(n, page))
    return rep
