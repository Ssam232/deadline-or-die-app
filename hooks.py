"""
🎮 Five extra payout hooks (Friday sprint, Dec 18 2026). Each one rewards a habit, never punishes,
and stacks with the existing early / danger-day / streak / token multipliers in compute_reward.

1. 🔁 Comeback Kid   finish any task within 24 h of a DNF: +30% on that finish (once per DNF).
2. 🏎️ Pole Position  your first finish of the day lands before 10:00: +15%.
3. 🎩 Hat-trick       your 3rd (and every later) finish of the same day: +20%.
4. 🧼 Clean Sheet     a Big or Boss task finished with no extensions and no proof rejected: +10%.
5. 🏆 Lap Record      first finish of a week that beats your best week so far: +100 coins, once per week.

Pure functions over the save-file dict, so the nagger, admin and tests can use them without Streamlit.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import daily  # 🌙 the game day: a 1 AM finish still counts for the day before

COMEBACK = 0.30
POLE = 0.15
POLE_HOUR = 10
HATTRICK = 0.20
CLEAN = 0.10
LAP_BONUS = 100


def _dt(s: str | None, tz) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None and tz is not None:
        d = d.replace(tzinfo=tz)
    return d.astimezone(tz) if tz is not None else d


def _finishes(state: dict, tz) -> list[tuple[dict, datetime]]:
    out = []
    for x in state.get("tasks", []):
        if x.get("status") not in ("done", "redeemed") or x.get("source") == "attempt":
            continue
        d = _dt(x.get("completed_at"), tz)
        if d:
            out.append((x, d))
    return out


def _week_start(d: datetime) -> str:
    return (d.date() - timedelta(days=d.weekday())).isoformat()


def bonus(state: dict, t: dict, at: datetime) -> tuple[float, list[str]]:
    """Additive bonus (0.3 = +30%) for finishing t at `at`, and the labels for the payout line.
    Call BEFORE t is marked done (compute_reward runs before t.update(status='done'))."""
    tz = at.tzinfo
    hk = state.setdefault("hooks", {})
    add, parts = 0.0, []
    others = [(x, d) for x, d in _finishes(state, tz) if x is not t and x.get("id") != t.get("id")]
    gd = daily.gday(state, at)
    today = [d for _, d in others if daily.gday(state, d) == gd]

    # 1. Comeback Kid
    used = set(hk.get("comeback_used", []))
    for x in state.get("tasks", []):
        f = _dt(x.get("failed_at"), tz)
        if x is t or x.get("id") == t.get("id"):  # redeeming the DNF itself isn't a comeback
            continue
        if x.get("status") == "failed" and f and timedelta(0) <= at - f <= timedelta(hours=24) and x.get("id") not in used:
            add += COMEBACK
            parts.append(f"+{int(COMEBACK * 100)}% 🔁 comeback")
            hk["comeback_used"] = (list(used) + [x.get("id")])[-50:]
            break

    # 2. Pole Position
    if not today and at.hour < POLE_HOUR:
        add += POLE
        parts.append(f"+{int(POLE * 100)}% 🏎️ pole")

    # 3. Hat-trick
    if len(today) >= 2:
        add += HATTRICK
        parts.append(f"+{int(HATTRICK * 100)}% 🎩 hat-trick")

    # 4. Clean Sheet
    if t.get("difficulty") in ("Big", "Boss") and not t.get("extensions") and not t.get("rejections"):
        add += CLEAN
        parts.append(f"+{int(CLEAN * 100)}% 🧼 clean sheet")
    return add, parts


def lap_record(state: dict, at: datetime) -> int:
    """Coins for beating your best week. Counts this finish (call before t is marked done). Once per week."""
    tz = at.tzinfo
    hk = state.setdefault("hooks", {})
    wk = _week_start(at)
    if hk.get("lap_paid_week") == wk:
        return 0
    counts: dict[str, int] = {}
    for _, d in _finishes(state, tz):
        k = _week_start(d)
        counts[k] = counts.get(k, 0) + 1
    this = counts.pop(wk, 0) + 1
    best = max(counts.values(), default=0)
    if best >= 3 and this > best:  # needs a real record to beat, not your first week
        hk["lap_paid_week"] = wk
        hk["lap_record"] = this
        return LAP_BONUS
    return 0


def describe() -> list[tuple[str, str]]:
    """For the How-it-works / odds panel."""
    return [
        ("🔁 Comeback Kid", f"Finish anything within 24 h of a DNF: +{int(COMEBACK * 100)}%, once per DNF."),
        ("🏎️ Pole Position", f"First finish of the day before {POLE_HOUR}:00: +{int(POLE * 100)}%."),
        ("🎩 Hat-trick", f"Third finish of the day and every one after: +{int(HATTRICK * 100)}%."),
        ("🧼 Clean Sheet", f"Big or Boss done with no extensions and no proof rejected: +{int(CLEAN * 100)}%."),
        ("🏆 Lap Record", f"Beat your best week (3+ finishes): +{LAP_BONUS} coins, once a week."),
    ]
