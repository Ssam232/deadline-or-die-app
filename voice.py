"""📣 How the phone pushes talk. Each kind of push has several ways to say it, picked by a stable seed (the same task,
stage and day always get the same line, so re-syncing the queue doesn't re-post it), and each one is built from what's
actually going on: how much time you've already logged on the task, how long it really takes, what's riding on it.

The cast speaks too: "Voice" Valenti (race-day announcer) calls the deadlines like a race, Marshal Pearl (dailies)
keeps it short and flat. Lines rotate by day so the same alarm doesn't read the same every time."""
from __future__ import annotations

import hashlib


def pick(options: list, *seed, step: int = 0) -> object:
    """One of `options`, the same one every time for the same seed. `step` walks on through the list, so the
    stages of one ladder (6 h, 2 h, 1 h…) never repeat a line back to back."""
    h = int(hashlib.sha1("|".join(map(str, seed)).encode()).hexdigest(), 16)
    return options[(h + step) % len(options)]


def hmin(m) -> str:
    m = int(round(m or 0))
    h, r = divmod(m, 60)
    return f"{r} min" if not h else f"{h} h" + (f" {r} min" if r else "")


# ── task deadlines: the title says which task and how long; the body says what to do about it ──
STAGE_ICON = {360: "🟡", 120: "🟠", 60: "🔴", 30: "☠️", 10: "☠️"}
STAGE_LEFT = {360: "6 h", 120: "2 h", 60: "1 h", 30: "30 min", 10: "10 min"}


def task_title(title: str, mins: int, n_more: int = 0) -> str:
    more = f" (+{n_more} more)" if n_more else ""
    return f"{STAGE_ICON.get(mins, '⏰')} {STAGE_LEFT.get(mins, hmin(mins))} · {title[:60]}{more}"


def task_body(t: dict, mins: int, day: str) -> str:
    need = int(t.get("minutes") or 30)
    done = int(float(t.get("focus_min") or 0))
    left = max(0, need - done)
    rew, pen = t.get("reward", 0), t.get("penalty", 0)
    seed = (t.get("id"), day)
    step = {360: 0, 120: 1, 60: 2, 30: 3, 10: 4}.get(mins, 0)
    if done >= need * 0.8:  # the work is (nearly) there: it's the proof that's missing
        line = pick([f"You've logged {hmin(done)} on it. That's the proof: submit it.",
                     f"{hmin(done)} on the timer already. Two taps and it's banked (+{rew}).",
                     f"The work's done ({hmin(done)} logged). Don't lose {pen} to paperwork."], *seed, step=step)
    elif done:
        line = pick([f"{hmin(done)} in, about {hmin(left)} to go.",
                     f"Halfway house: {hmin(done)} logged, {hmin(left)} left on it.",
                     f"You've started ({hmin(done)}). Finish the last {hmin(left)}."], *seed, step=step)
    elif mins >= 120:
        line = pick([f"It's a {hmin(need)} job and you've got {STAGE_LEFT.get(mins, hmin(mins))}. Plenty, if you start.",
                     f"{hmin(need)} of work. Start the timer for 10 and see where it goes.",
                     f"Nothing logged yet. The first 10 minutes are the hard part.",
                     f"Smallest next step, then the timer. {hmin(need)} total."], *seed, step=step)
    elif mins >= 60:
        line = pick([f"Still untouched, and it needs about {hmin(need)}. Now or never-ish.",
                     f"An hour out and nothing logged. Open it, timer on, go.",
                     f"Start it now and you finish with time to spare."], *seed, step=step)
    else:
        line = pick([f"Proof now, or −{pen}.", f"Whatever you've got, submit it. Partial beats a DNF.",
                     f"Last call: +{rew} or −{pen}. Your pick."], *seed, step=step)
    ext, rej = int(t.get("extensions") or 0), int(t.get("rejections") or 0)
    if ext or rej:  # 📊 its own history: harder to shrug off than any wording
        line += "\n" + " · ".join(x for x in (f"Extended {ext}× already" if ext else "",
                                                f"proof sent back {rej}×" if rej else "") if x) + "."
    stakes = f"+{rew} if you finish · −{pen} if you don't"
    miss = f"\nIf you miss: {t['consequence']}" if t.get("consequence") else ""
    return f"{line}\n{stakes}{miss}"


def bundle_body(ts: list[dict], mins: int, day: str) -> str:
    """Several tasks due at the same moment: one push for all of them, not one each."""
    need = sum(int(t.get("minutes") or 30) for t in ts)
    pen = sum(int(t.get("penalty") or 0) for t in ts)
    lines = "\n".join(f"• {t['title'][:50]}" + (f" ({hmin(t.get('focus_min'))} logged)" if t.get("focus_min") else "")
                      for t in ts[:5])
    tail = pick([f"About {hmin(need)} of work between them. −{pen} if none get done.",
                 f"Pick the quickest one and bank it. −{pen} on the line.",
                 f"{len(ts)} tasks, one deadline. Start with whichever you'd hate least."], ts[0].get("id"), mins, day)
    return f"{lines}\n{tail}"


# ── qualifying ──
def qualify(mins: int, deadline: str, fuel: int, pen: int, day: str) -> tuple[str, str]:
    if mins >= 60:
        return pick([("🚦 1 hour to qualify", f"Lock in 1–3 things before {deadline} for +{fuel} fuel."),
                     ("🎙️ Valenti: grid forming", f"Qualifying closes {deadline}. What are you running today? +{fuel} fuel."),
                     ("🚦 Qualifying: 60 min", f"Pick today's mission before {deadline}. Thirty seconds of planning, a day of "
                                              f"knowing what to do.")], "q", mins, day)
    if mins >= 30:
        return pick([("🚦 30 MIN TO QUALIFY", f"No mission locked in. At {deadline}: −{pen} and the safety car comes out."),
                     ("🎙️ Valenti: half an hour!", f"The pit lane closes at {deadline} and you're not on the grid. −{pen} if "
                                                  "you miss it."),
                     ("🚦 Still not qualified", f"{deadline} is the cut-off. One task is enough to lock in.")],
                    "q", mins, day)
    return pick([("🚦 10 MIN TO QUALIFY", "Open the app and lock in today's mission. Now."),
                 ("🎙️ Valenti: TEN MINUTES", "Lights out soon and your car's still in the garage. Lock it in."),
                 ("🚦 Last chance to qualify", f"Ten minutes. Pick anything. −{pen} if you don't.")], "q", mins, day)


# ── zero-day ladder ──
def zero_day(stage: int, close: str, left: str, pen: int, day: str, facts: str = "") -> tuple[str, str]:
    title, msg = _zero_day(stage, close, left, pen, day)
    return title, msg + (f"\n{facts}" if facts else "")


def _zero_day(stage: int, close: str, left: str, pen: int, day: str) -> tuple[str, str]:
    if stage == 0:
        return pick([("⚠️ Zero finishes today", f"6 PM and nothing done. At {close}: −{pen} and the day streak dies. "
                                               "Smallest task, now (a pit check counts)."),
                     ("⚠️ Nothing on the board yet", f"Clear your inbox, send one email, anything with proof. At {close} it's "
                                                    f"−{pen}."),
                     ("🎙️ Valenti: no laps on the board", f"Six PM and you haven't crossed the line once. −{pen} at "
                                                          f"{close} if that holds.")], "z", stage, day)
    if stage == 1:
        return pick([("🔴 ZERO-DAY WARNING", f"Still nothing. {left} left. One proof-backed finish saves the day."),
                     ("🔴 Zero day incoming", f"{left} to go. A 10-minute pit check is enough to save it."),
                     ("🔴 The streak's on the line", f"{left} left and no finishes. Pick the easiest thing you've got.")],
                    "z", stage, day)
    return pick([("☠️ LAST CALL", f"{left} to {close}. One finish saves the streak and {pen} coins."),
                 ("☠️ Last lap", f"{left} left. Inbox, dishes-level easy, anything with proof."),
                 ("☠️ Final call before the day closes", f"{close} locks it in. −{pen} unless something's done.")],
                "z", stage, day)
