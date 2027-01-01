"""
🎯 The qualifying pick: the one focus block to lock in this morning, worked out from what's already in the game.
No Streamlit imports, so the app, the Pit Wall (and through it the morning brief) and the tests all agree.

Order of preference:
  1. 📓 last night's plan: the block picked in the evening journal, or else the first line of its "tomorrow" answer
     when that names an open task or to-do
  2. 🔥 the open task that matters most and is due soonest (rank.py's priority order), real work only
     (no pit checks, nothing under 30 min unless that's all there is)
  3. 📝 the first open to-do, when there are no tasks at all

The block is 60 min: it qualifies on its own at every level (daily.FOCUS_QUALIFY_MIN is the floor, and from level 3
the day also needs 60 min in total).
"""
from __future__ import annotations

import re
from datetime import datetime

import rank as RK

BLOCK_MIN = 60
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "and", "or", "to", "of", "on", "for", "in", "my", "do", "with", "at", "by", "it",
         "work", "start", "finish", "get", "more", "some", "next", "min", "m", "h", "hr", "mins"}


def _words(s: str) -> set[str]:
    return {w for w in _WORD.findall((s or "").lower()) if w not in _STOP and not w.isdigit()}


def matches(plan: str, title: str) -> bool:
    """Does a line you wrote ("GAC proposal 60m") name this task ("GAC: Proposal")? Most of the line's real words
    have to be in the title, or the other way round for a short title."""
    a, b = _words(plan), _words(title)
    if not a or not b:
        return False
    hit = len(a & b)
    return hit >= 1 and (hit / len(a) >= 0.6 or hit / len(b) >= 0.6)


def _open_tasks(save: dict, now: datetime, today_iso: str) -> list[dict]:
    have = {sl["tid"] for sl in ((save.get("days") or {}).get(today_iso) or {}).get("slices", [])}
    out = []
    for t in save.get("tasks", []):
        if t.get("status") != "open" or t["title"].startswith("🚨") or t["id"] in have:
            continue
        try:
            if datetime.fromisoformat(t["deadline"]) <= now:  # already past: it's settling, not a pick
                continue
        except (KeyError, TypeError, ValueError):
            continue
        out.append(t)
    return out


def plan_line(save: dict, today_iso: str) -> str:
    """The journal's line for today (it's saved as the draft for the next day), or ''."""
    d = save.get("draft") or {}
    if d.get("date") != today_iso:
        return ""
    items = d.get("items") or []
    return str(items[0][0]).strip() if items and items[0] else ""


def pick(save: dict, now: datetime, today_iso: str | None = None) -> dict | None:
    """{'kind': 'task'|'todo', 'item': the task or to-do, 'minutes': 60, 'why': one short line} or None."""
    today_iso = today_iso or now.date().isoformat()
    tasks = _open_tasks(save, now, today_iso)
    todos = [d for d in save.get("todos", []) if not d.get("done")]
    pn = save.get("plan_next") or {}
    if pn.get("date") == today_iso:  # 🎯 picked by name in last night's journal
        hit = next((t for t in tasks if t["id"] == pn.get("id")), None) if pn.get("kind") == "task" else \
            next((d for d in todos if d["id"] == pn.get("id")), None)
        if hit:
            return {"kind": pn["kind"], "item": hit, "minutes": BLOCK_MIN, "why": "your plan from last night"}
    line = plan_line(save, today_iso)
    if line:
        for t in RK.rank(tasks, "prio", now):
            if matches(line, t["title"]):
                return {"kind": "task", "item": t, "minutes": BLOCK_MIN, "why": "your plan from last night"}
        for d in todos:
            if matches(line, d["title"]):
                return {"kind": "todo", "item": d, "minutes": BLOCK_MIN, "why": "your plan from last night"}
    real = [t for t in tasks if t.get("category") != "pit" and int(t.get("minutes") or 30) >= 30]
    pool = RK.rank(real or [t for t in tasks if t.get("category") != "pit"], "prio", now)
    if pool:
        # many tasks are due at the same 11:59 PM: of those, the one worth most, not the quickest one
        level_ = [t for t in pool if RK.prio(t, now) == RK.prio(pool[0], now) and RK._due(t) == RK._due(pool[0])]
        t = max(level_, key=lambda t: t.get("reward") or 0)
        due = datetime.fromisoformat(t["deadline"]).astimezone(now.tzinfo) if now.tzinfo else \
            datetime.fromisoformat(t["deadline"])
        days = (due.date() - now.date()).days
        when = "today" if days <= 0 else "tomorrow" if days == 1 else f"{due:%a %b} {due.day}"
        return {"kind": "task", "item": t, "minutes": BLOCK_MIN, "why": f"due {when}"}
    if todos:
        return {"kind": "todo", "item": todos[0], "minutes": BLOCK_MIN, "why": "top of your to-do list"}
    return None


def pit_wall_line(save: dict, now: datetime, today_iso: str | None = None) -> str:
    """One line for the Notion Pit Wall, so the morning brief names the same block the app offers. '' when none."""
    p = pick(save, now, today_iso)
    if not p:
        return ""
    return f"🎯 Qualify pick: {p['item']['title'][:70]} · {p['minutes']} min ({p['why']})"


def plan_options(save: dict, now: datetime) -> list[tuple[str, str, str]]:
    """What the evening journal offers as tomorrow's first block: [(kind, id, label)], most important first."""
    tasks = [t for t in save.get("tasks", []) if t.get("status") == "open" and not t["title"].startswith("🚨")
             and t.get("category") != "pit" and not t.get("todo_block")]
    out = [("task", t["id"], t["title"][:70]) for t in RK.rank(tasks, "prio", now)[:12]]
    out += [("todo", d["id"], "📝 " + d["title"][:68]) for d in save.get("todos", []) if not d.get("done")][:12]
    return out
