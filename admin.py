"""
🛠️ Admin: small, logged adjustments to the game save, sent from chat (Claude) instead of a browser tab.

How a change travels
  1. A command is queued as its own code block on the "🛠️ Deadline or Die — Admin" page in Notion
     (by the Admin workflow on GitHub, or by hand). One block per command, so two writers never clobber each other.
  2. Whoever holds the newest copy of the save applies it:
       • the app, on your next tap (it looks at the queue on load and every few minutes), or
       • the Admin workflow / the nagger, but only when the app has been quiet for COLD_MIN minutes, so an open tab
         can't save an older copy over the change.
  3. The block is rewritten with the result (applied / rejected, what changed, old values) = the audit log.
     Before a batch is applied outside the app, a backup of the save goes to 🗄️ Backups (auto).

No Streamlit imports: shared by app.py, nag.py and admin_cli.py.
"""
from __future__ import annotations

import copy
import json
import math
import uuid
from datetime import date, datetime, timedelta

from notion_store import Notion, NotionError, clean_id, plain, rt

ADMIN_PAGE_TITLE = "🛠️ Deadline or Die — Admin"
HEARTBEAT_MARK = "APP HEARTBEAT"
NAGGER_MARK = "NAGGER HEALTH"
RESULT_MARK = "ADMIN RESULT"   # the Admin workflow's last result (the repo is public, so its Action log must stay bare)
COLD_MIN = 20          # minutes without an app save or heartbeat before anyone but the app may write the save
REV_JUMP = 10          # an outside write lands well above any copy an open tab could still be holding
KEEP_LOG = 60          # applied/rejected command blocks kept on the page as the audit log
REDEEM_WINDOW_H = 72   # same as the app
DONE_KEEP = 200        # ids of applied commands remembered in the save (so nothing applies twice)

COMMANDS = ("complete", "redeem", "cancel", "move", "rename", "coins", "xp", "streak", "holiday", "holiday_off",
            "todo_add", "todo_done", "set", "get", "note")
READ_ONLY = ("get", "note")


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


# ─────────────── the commands ───────────────
def apply_one(save: dict, cmd: dict, now: datetime, tz) -> dict:
    """Apply one command to `save` in place. Returns {"ok", "summary", "changed": [...], "old": {...}}.
    Raises Rejected (with a reason) if it can't be applied; the save is then untouched."""
    op = str(cmd.get("op") or "").strip().lower()
    if op not in COMMANDS:
        raise Rejected(f"unknown op {op!r} (known: {', '.join(COMMANDS)})")
    note = str(cmd.get("note") or "").strip()[:300]
    tag = "🛠️ from chat" + (f": {note}" if note else "")
    out = {"op": op, "changed": [], "old": {}}

    if op == "get":
        out["summary"] = f"{cmd.get('path', '')} = {_short(_path_get(save, cmd.get('path', '')), 1500)}"
        return out
    if op == "note":
        out["summary"] = f"noted: {note}"
        return out

    if op == "complete":
        t = find_task(save, cmd.get("task"), ("open",))
        if not note:
            raise Rejected("complete needs a note saying what the proof is")
        reward = int(cmd["reward"]) if cmd.get("reward") is not None else int(t.get("reward", 0))
        xp_gain = int(cmd["xp"]) if cmd.get("xp") is not None else int(t.get("xp", 0))
        out["old"] = {"status": t["status"], "coins": save.get("coins"), "xp": save.get("xp"), "streak": save.get("streak")}
        t.update(completed_at=now.isoformat(), proof_note=f"{note} (logged from chat)", proof_link=cmd.get("link") or "",
                 proof_file=None, verdict={"approved": True, "comment": "Logged from chat by Claude"},
                 proof_kind="admin")
        if now > parse_dt(t["deadline"], tz):
            t.update(credit_day=parse_dt(t["deadline"], tz).date().isoformat(), clutch=True)
        t.pop("clutch_until", None)
        _ledger(save, reward, f"🏁 Done: {t['title']} (🛠️ from chat)", now)
        save["xp"] = int(save.get("xp", 0)) + xp_gain
        save["streak"] = int(save.get("streak", 0)) + 1
        save["best_streak"] = max(int(save.get("best_streak", 0)), save["streak"])
        t["status"], t["earned"] = "done", reward
        save["last_done_date"] = now.date().isoformat()
        save["rust_days"] = 0
        out["changed"] = [t["id"]]
        out["summary"] = (f"done: {t['title']} · +{reward} coins, +{xp_gain} XP, streak {save['streak']} "
                          f"(listed reward; no pit crate)")
        return out

    if op == "redeem":
        t = find_task(save, cmd.get("task"), ("failed",))
        if not note:
            raise Rejected("redeem needs a note saying what the proof is")
        if t.get("failed_at") and not cmd.get("force"):
            left = parse_dt(t["failed_at"], tz) + timedelta(hours=REDEEM_WINDOW_H) - now
            if left.total_seconds() < 0:
                raise Rejected(f"the {REDEEM_WINDOW_H} h redeem window closed {-left} ago (send force: true to override)")
        refund = int(t.get("penalty", 0)) // 2
        out["old"] = {"status": t["status"], "coins": save.get("coins"), "xp": save.get("xp")}
        t.update(completed_at=now.isoformat(), proof_note=f"{note} (logged from chat)", proof_kind="admin",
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
        out["summary"] = f"redeemed: {t['title']} · +{refund} coins, +{int(t.get('xp', 0)) // 2} XP"
        return out

    if op == "cancel":
        t = find_task(save, cmd.get("task"), ("open",))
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
        t = find_task(save, cmd.get("task"), ("open",))
        new = parse_due(cmd.get("due"), tz)
        if new <= now + timedelta(minutes=5):
            raise Rejected(f"new due {new:%a %b %d %H:%M} is not in the future")
        out["old"] = {"deadline": t["deadline"]}
        t["deadline"] = new.isoformat()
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
        ok, msg = daily.book_vacation(save, start, end, now.date(), str(cmd.get("kind") or "holiday"))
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


def apply_batch(save: dict, cmds: list[dict], now: datetime, tz, by: str) -> list[dict]:
    """Apply queued commands in order. Each one is all-or-nothing (a rejected command leaves the save as it was).
    Returns one result per command; skips ids the save says were already applied."""
    results = []
    for c in cmds:
        cid = c.get("id") or uuid.uuid4().hex[:10]
        if cid in save.setdefault("admin_done", []):
            results.append({"id": cid, "state": "applied", "summary": "already applied earlier", "by": by,
                            "at": now.isoformat()})
            continue
        snap = copy.deepcopy(save)
        try:
            r = apply_one(save, c, now, tz)
            state_ = "read" if r["op"] in READ_ONLY else "applied"
            results.append({"id": cid, "state": state_, "summary": r["summary"], "old": r.get("old") or {},
                            "changed": r.get("changed") or [], "by": by, "at": now.isoformat()})
            if state_ == "applied":
                save["admin_done"].append(cid)
                del save["admin_done"][:-DONE_KEEP]
        except (Rejected, KeyError, ValueError, TypeError, IndexError) as e:
            save.clear()
            save.update(snap)
            results.append({"id": cid, "state": "rejected", "summary": f"{type(e).__name__}: {e}"[:600], "by": by,
                            "at": now.isoformat()})
    log = save.setdefault("admin_log", [])
    log.extend({k: r[k] for k in ("id", "state", "summary", "by", "at")} for r in results)
    del log[:-50]
    return results


# ─────────────── a status read for chat ───────────────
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
                                                  "until": local(h.get("until"))} for h in save.get("held", [])],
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
    txt = json.dumps({k: v for k, v in obj.items() if k != "block"}, ensure_ascii=False, default=str)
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
    merged.update({k: v for k, v in result.items() if k != "id"})
    n.req("PATCH", f"/blocks/{cmd['block']}", json={"code": _code(merged)})


def prune(n: Notion, info: dict) -> int:
    done = [c for c in info["commands"] if c.get("state") != "queued"]
    gone = 0
    for c in done[:-KEEP_LOG]:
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
def process_outside(n: Notion, parent: str, ids: dict, save: dict, now: datetime, tz, by: str,
                    force_cold: bool = False) -> dict:
    """Apply queued commands straight to the Notion save, but only when the app is cold. Backs up first, bumps the
    rev well past any open tab's copy, pushes the touched task rows, rewrites each block with its result."""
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
        BK.snapshot(n, parent, json.dumps(save, default=str), f"before admin ({len(queued)} command(s))", now)
    except Exception as e:  # noqa: BLE001 — no backup, no write
        rep["error"] = f"backup failed, nothing applied: {e}"
        return rep
    results = apply_batch(save, queued, now, tz, by)
    if any(r["state"] == "applied" for r in results):
        save["rev"] = int(save.get("rev", 0)) + REV_JUMP
        save["saved_at"] = now.isoformat()
        save_json(n, ids["save_page"], save, budget=30)
        goals = {g["id"]: g.get("title", "") for g in save.get("goals", [])}
        for r in results:
            for tid in r.get("changed", []):
                t = next((x for x in save.get("tasks", []) if x.get("id") == tid), None)
                if t:
                    try:
                        upsert_task(n, ids["tasks_db"], t, goals.get(t.get("goal_id"), ""))
                    except Exception as e:  # noqa: BLE001 — the app re-pushes rows on its next save anyway
                        r["summary"] += f" (Notion row not updated: {e})"[:120]
        if ids.get("dashboard"):
            try:
                update_dashboard(n, ids["dashboard"], save, tz, save.get("settings", {}).get("app_url"))
            except NotionError:
                pass
    for c, r in zip(queued, results):
        record(n, c, r)
    rep["applied"] = results
    rep["rev"] = save.get("rev")
    prune(n, read_page(n, page))
    return rep
