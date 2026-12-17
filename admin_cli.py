"""
🛠️ The Admin workflow's script: Claude (or you) runs it from GitHub → Actions → Admin, or with the API:

  gh api -X POST repos/<owner>/<repo>/actions/workflows/admin.yml/dispatches -f ref=main \
     -f inputs[mode]=status
  gh api -X POST …/dispatches -f ref=main -f inputs[mode]=run \
     -f 'inputs[commands]=[{"op":"redeem","task":"Respond to Greg","note":"reply sent Dec 17 with résumé"}]'

Modes
  status   read only: prints the game state (coins, streak, open tasks, redeemables, today, the admin log) as JSON
  run      queues the commands, then applies them now if the app has been quiet COLD_MIN minutes; otherwise they
           wait for the app (next tap) or the nagger (once the app goes quiet)
  dry      applies the commands to a copy of the save and prints the result; nothing is written
  process  applies anything already queued, if the app is quiet (the nagger does this every run too)
  force    like run, but applies even if the app looks active (only when you know no tab is open)

Output: one line "ADMIN-RESULT <json>" that Claude reads back from the run's log.
"""
from __future__ import annotations

import copy
import json
import os
import sys
from datetime import datetime

import admin as A
from notion_store import Notion, ensure_workspace, load_json
from tzfix import TZ


def emit(obj) -> None:
    print("ADMIN-RESULT " + json.dumps(obj, ensure_ascii=False, default=str))


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True)
    mode = (os.getenv("ADMIN_MODE") or "status").strip().lower()
    raw = (os.getenv("ADMIN_COMMANDS") or "").strip()
    try:
        cmds = json.loads(raw) if raw else []
        cmds = [cmds] if isinstance(cmds, dict) else cmds
        assert isinstance(cmds, list) and all(isinstance(c, dict) for c in cmds)
    except (ValueError, AssertionError):
        emit({"error": "commands must be a JSON object or a list of objects"})
        return 1
    missing = [k for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE") if not os.getenv(k)]
    if missing:
        emit({"error": f"missing secrets: {', '.join(missing)}"})
        return 1
    n, parent = Notion(os.environ["NOTION_TOKEN"]), os.environ["NOTION_PARENT_PAGE"]
    now = datetime.now(TZ)
    ids = ensure_workspace(n, parent)
    save = load_json(n, ids["save_page"]) or {}
    page = A.ensure_page(n, parent)
    info = A.read_page(n, page)

    if mode == "status":
        emit({"mode": mode, "status": A.status(save, now, TZ, info),
              "app_quiet_min": round(A.app_quiet_min(save, info, now, TZ), 1)})
        return 0
    if mode == "dry":
        trial = copy.deepcopy(save)
        res = A.apply_batch(trial, cmds, now, TZ, "dry run")
        emit({"mode": mode, "results": res, "after": {k: trial.get(k) for k in ("coins", "xp", "streak")}})
        return 0
    if mode in ("run", "force") and cmds:
        bad = [c for c in cmds if str(c.get("op", "")).lower() not in A.COMMANDS]
        if bad:
            emit({"error": f"unknown op(s): {[c.get('op') for c in bad]}", "known": A.COMMANDS})
            return 1
        A.enqueue(n, page, cmds, "admin workflow", now)
    if mode not in ("run", "force", "process"):
        emit({"error": f"unknown mode {mode!r}"})
        return 1
    rep = A.process_outside(n, parent, ids, save, now, TZ, "admin workflow", force_cold=(mode == "force"))
    if rep.get("waiting"):
        rep["note"] = (f"The app was active {rep['app_quiet_min']} min ago, so the command(s) wait: the app applies "
                       f"them on its next tap, or the nagger does once it's been quiet {A.COLD_MIN} min.")
    emit({"mode": mode, **rep})
    return 0 if not rep.get("error") else 1


if __name__ == "__main__":
    sys.exit(main())
