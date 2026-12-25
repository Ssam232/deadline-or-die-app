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

Output: the result goes to the 🛠️ Deadline or Die — Admin page in Notion, as one code block that starts
"ADMIN RESULT · run <run id> · <mode> · <time>" (replaced each run). The repo is public, so its Action logs are too:
the log only says "ADMIN-RESULT written to Notion (run <id>, ok|error)" and never shows game data.
Mode and commands are read from the run's event file, not the environment, because a step's env shows in the log.
To keep the commands themselves out of GitHub, queue them as code blocks on the Admin page and run mode "process".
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


_SINK: dict = {}  # set once the Notion page is known: {"n", "page", "info", "mode"}


def emit(obj) -> None:
    """Write the result to the Admin page in Notion; the public log gets one bare line."""
    run = os.getenv("GITHUB_RUN_ID") or "local"
    ok = not (isinstance(obj, dict) and obj.get("error"))
    if not _SINK:  # no Notion yet (bad input or missing secrets): these errors hold no game data
        print(f"ADMIN-RESULT not written to Notion (run {run}): " + (str(obj.get("error"))[:200] if isinstance(obj, dict) else "error"))
        return
    try:
        A.write_result(_SINK["n"], _SINK["page"], _SINK["info"],
                       f"run {run} · {_SINK['mode']} · {datetime.now(TZ).isoformat(timespec='seconds')}", obj)
        print(f"ADMIN-RESULT written to Notion (run {run}, {'ok' if ok else 'error'})")
    except Exception as e:  # noqa: BLE001  never print the result or Notion's reply here
        print(f"ADMIN-RESULT not written to Notion (run {run}): {type(e).__name__}")


def _inputs() -> tuple[str, str]:
    """(mode, commands) from the dispatch event file; env vars for local runs."""
    p = os.getenv("GITHUB_EVENT_PATH")
    if p and os.path.exists(p):
        try:
            ins = (json.load(open(p)).get("inputs") or {})
            return str(ins.get("mode") or "status"), str(ins.get("commands") or "")
        except (ValueError, OSError):
            pass
    return os.getenv("ADMIN_MODE") or "status", os.getenv("ADMIN_COMMANDS") or ""


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True)
    mode, raw = _inputs()
    mode, raw = mode.strip().lower(), raw.strip()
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
    _SINK.update(n=n, page=page, info=info, mode=mode)

    if mode == "status":
        emit({"mode": mode, "status": A.status(save, now, TZ, info),
              "app_quiet_min": round(A.app_quiet_min(save, info, now, TZ), 1)})
        return 0
    if mode == "dry":
        trial = copy.deepcopy(save)
        A.resolve(n, ids.get("tasks_db"), trial, cmds)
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
    rep = A.process_outside(n, parent, ids, save, now, TZ, "admin workflow", force_cold=(mode == "force"),
                            topic=os.getenv("NTFY_TOPIC") or None, click=os.getenv("APP_URL") or None)
    if rep.get("applied") and not os.getenv("NTFY_TOPIC"):
        rep["alarms"] = {"error": "NTFY_TOPIC is empty in the GitHub secrets, so phone alarms weren't synced"}
    if rep.get("waiting"):
        rep["note"] = (f"The app was active {rep['app_quiet_min']} min ago, so the command(s) wait: the app applies "
                       f"them on its next tap, or the nagger does once it's been quiet {A.COLD_MIN} min.")
    emit({"mode": mode, **rep})
    return 0 if not rep.get("error") else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001  a traceback could quote game data into the public log
        emit({"error": f"{type(e).__name__}: {e}"[:600]})
        print(f"Admin run failed: {type(e).__name__}")
        sys.exit(1)
