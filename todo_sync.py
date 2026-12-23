"""
📝 The to-do list lives in Notion too (Notion is the storage base, DoD is the dashboard).

The Deadline or Die Tasks table in Notion holds the to-dos as rows with no Due date, linked by App ID "todo:<id>":

  Notion → DoD   a new row with no Due date (you on your phone, or Claude after a mail sweep) lands on the to-do list
                 ticking it Done in Notion ticks the to-do; Cancelled removes it
                 giving it a Due date in Notion makes it a real task (the same row becomes the task's row)
                 renaming it in Notion renames the to-do
  DoD → Notion   a to-do added in the app gets its row; ticked or removed in the app, the row says Done / Cancelled

A to-do carries no coins, so a tick in Notion is trusted (unlike a task, where proof happens in the app).
Nothing here deletes a row or a to-do it can't account for: a to-do missing from the save without a tombstone
(state["todo_gone"]) leaves its row alone, so a stale tab can never cancel something real.
Writes are capped per run (WRITE_BUDGET) so a first sync never slows a login much; the rest follow next time.
No Streamlit imports.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

PREFIX = "todo:"
WRITE_BUDGET = 6
GONE_KEEP = 200
OPEN = (None, "", "Open")


def tombstone(state: dict, tid: str, status: str) -> None:
    """Remember that a to-do was ticked ('Done') or removed ('Cancelled') in the app, so its row can follow."""
    g = state.setdefault("todo_gone", {})
    g[tid] = status
    if len(g) > GONE_KEEP:
        for k in list(g)[:len(g) - GONE_KEEP]:
            g.pop(k, None)


def _rt(s: str) -> list:
    return [{"type": "text", "text": {"content": (s or "")[:1900]}}]


def _props(d: dict, status: str = "Open") -> dict:
    p = {"Name": {"title": _rt(d["title"])}, "Status": {"select": {"name": status}},
         "App ID": {"rich_text": _rt(PREFIX + d["id"])}}
    if d.get("minutes"):
        p["Minutes"] = {"number": int(d["minutes"])}
    return p


def reconcile(n, db_id: str, rows: list[dict], state: dict, now: datetime, tz, to_task, due_to_dt) -> tuple[set, list, bool]:
    """Bring the to-do list and its Notion rows in line. `to_task(state, todo, due)` makes a to-do a task (app.py's
    todo_to_task); `due_to_dt(str, tz)` reads a Notion date. Returns (page ids handled here, messages, changed)."""
    todos = state.setdefault("todos", [])
    by_id = {d["id"]: d for d in todos}
    gone = state.get("todo_gone") or {}
    budget = [WRITE_BUDGET]
    handled, msgs, changed = set(), [], False

    def write(method: str, path: str, body: dict):
        if budget[0] <= 0:
            return None
        budget[0] -= 1
        try:
            return n.req(method, path, json=body)
        except Exception:  # noqa: BLE001 — Notion down: try again next sync
            return None

    for r in rows:
        aid, pid = (r.get("app_id") or "").strip(), r["page_id"]
        if aid.startswith(PREFIX):
            handled.add(pid)
            tid = aid[len(PREFIX):]
            d = by_id.get(tid)
            if d is not None and not d.get("done"):
                d["notion_page"] = pid
                st_ = r.get("status")
                if st_ == "Done":
                    d.update(done=True, done_at=now.isoformat())
                    tombstone(state, tid, "Done")
                    msgs.append(("info", f"📝 Ticked off **{d['title'][:60]}** (done in Notion)."))
                    changed = True
                elif st_ in ("Cancelled", "Failed"):
                    state["todos"] = todos = [x for x in todos if x["id"] != tid]
                    tombstone(state, tid, "Cancelled")
                    msgs.append(("info", f"📝 Took **{d['title'][:60]}** off the to-do list (cancelled in Notion)."))
                    changed = True
                elif r.get("due"):
                    dl = due_to_dt(r["due"], tz)
                    if dl > now + timedelta(minutes=5):
                        t = to_task(state, d, dl)
                        t["sync_page"] = pid  # the same Notion row carries on as the task's row
                        todos = state["todos"]
                        msgs.append(("info", f"📅 **{t['title'][:60]}** got a date in Notion: it's a task now, "
                                             f"due {dl:%a %b %d, %I:%M %p}."))
                        changed = True
                    else:
                        msgs.append(("warning", f"Notion to-do **{d['title'][:60]}** has a past due date. Give it a "
                                                "future one to make it a task, or clear the date."))
                else:
                    if r.get("title") and r["title"] != d.get("notion_title"):
                        if d.get("notion_title") is not None:  # renamed in Notion (not just our first look)
                            d["title"] = r["title"]
                        d["notion_title"] = r["title"]
                        changed = True
                    elif d["title"] != d.get("notion_title") and d.get("notion_title") is not None:
                        if write("PATCH", f"/pages/{pid}", {"properties": {"Name": {"title": _rt(d["title"])}}}) \
                                is not None:  # ✏️ renamed in the app
                            d["notion_title"] = d["title"]
                            changed = True
                    if r.get("minutes") and r["minutes"] != d.get("notion_min"):
                        if d.get("notion_min") is not None or not d.get("minutes"):
                            d["minutes"] = int(r["minutes"])
                        d["notion_min"] = r["minutes"]
                        changed = True
            else:
                want = "Done" if (d is not None and d.get("done")) or gone.get(tid) == "Done" else \
                    "Cancelled" if gone.get(tid) == "Cancelled" else None
                if want and r.get("status") != want:
                    write("PATCH", f"/pages/{pid}", {"properties": {"Status": {"select": {"name": want}}}})
            continue
        if aid or r.get("due") or r.get("status") not in OPEN:
            continue  # a task row (or a finished one): app.py's own sync handles those
        title = (r.get("title") or "").strip()
        if not title:
            continue
        handled.add(pid)
        d = next((x for x in todos if x.get("notion_page") == pid), None) \
            or next((x for x in todos if not x.get("done") and not x.get("notion_page")
                     and x["title"].strip().lower() == title.lower()), None)
        if d is None:  # 📥 new from Notion
            d = {"id": uuid.uuid4().hex[:8], "title": title, "minutes": int(r["minutes"]) if r.get("minutes") else None,
                 "created": r.get("created") or now.isoformat(), "source": "notion"}
            todos.append(d)
            msgs.append(("info", f"📥 **{title[:60]}** is on your to-do list (added in Notion)."))
        d.update(notion_page=pid, notion_title=title)
        if r.get("minutes"):
            d["notion_min"] = r["minutes"]
        changed = True
        write("PATCH", f"/pages/{pid}", {"properties": {"App ID": {"rich_text": _rt(PREFIX + d["id"])},
                                                        "Status": {"select": {"name": "Open"}}}})

    for d in [x for x in todos if not x.get("done") and not x.get("notion_page")]:  # DoD → Notion: new rows
        res = write("POST", "/pages", {"parent": {"database_id": db_id}, "properties": _props(d),
                                       "icon": {"type": "emoji", "emoji": "📝"}})
        if res and res.get("id"):
            d.update(notion_page=res["id"], notion_title=d["title"])
            changed = True
    return handled, msgs, changed
