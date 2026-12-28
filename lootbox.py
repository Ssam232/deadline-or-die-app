"""🎁 Loot boxes: a reward you open, for the habits that don't pay much on their own.

Two tiers, both earned (never bought):
  🟨 Gold crate: closing the day in the journal. The good table: big coins, free parts, shields, 🔑 key fragments,
     a small chance of a whole car, and the odd 🧨 dud that costs a little (it keeps the opening tense).
  ⬜ Silver crate: each prayer logged inside its window. A gentler table: smaller wins, a sliver of a car, and no
     penalties (on time is on time).

The hooks, on purpose (Samad asked for them, for himself):
  · a reel that spins past the good stuff and often stops right next to the car (the near miss);
  · 🔑 five key fragments make a car (a collection to finish), and you start with one already in hand;
  · a pity counter: a rare is guaranteed after enough commons, and the meter shows how close it is;
  · 🍀 luck: a journal streak and the day's lucky hour both tilt the odds, so breaking either costs you;
  · crates wait to be opened (the opening is the fun part), but expire after 3 days.
The rolls are honest: what the reel lands on is what the table drew, and the odds are listed in the app."""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

FRAGMENTS_FOR_CAR = 5
EXPIRE_DAYS = 3
PITY = {"gold": 6, "silver": 10}  # commons in a row before a rare is forced

# (weight, kind) — rares are marked in RARE
TABLE = {
    "gold": [(26, "coins_s"), (18, "coins_m"), (10, "xp"), (8, "repair"), (7, "fragment"), (7, "part"), (6, "shield"),
             (5, "double"), (5, "dud"), (4, "upgrade"), (2.2, "jackpot"), (0.8, "car")],
    "silver": [(40, "coins_s"), (22, "xp"), (14, "repair_s"), (10, "coins_m"), (5, "fragment"), (3, "shield"),
               (3, "double"), (2.7, "part"), (0.3, "car")],
}
RARE = {"part", "shield", "double", "upgrade", "jackpot", "car", "fragment"}
LABEL = {  # icon, short name, colour for the reel
    "coins_s": ("🪙", "Coins", "#8b909c"), "coins_m": ("💰", "Coin bag", "#4cc9f0"), "xp": ("⭐", "XP", "#8b909c"),
    "repair": ("🔧", "Repair", "#4cc9f0"), "repair_s": ("🔧", "Touch-up", "#8b909c"), "fragment": ("🔑", "Key fragment", "#b388ff"),
    "part": ("⚙️", "Free part", "#b388ff"), "shield": ("🛡️", "Shield", "#b388ff"), "double": ("⚡", "2× token", "#b388ff"),
    "upgrade": ("🔩", "Upgrade token", "#b388ff"), "jackpot": ("💎", "Jackpot", "#ffd166"), "car": ("🏎️", "A CAR", "#ff4d6d"),
    "dud": ("🧨", "Dud", "#ff6a5c"),
}


def luck(save: dict, now: datetime) -> float:
    """🍀 Odds tilt: +3% a day of journal streak (to +30%), ×1.5 inside today's lucky hour."""
    j = min(10, int(save.get("journal_streak") or 0)) * 0.03
    return (1 + j) * (1.5 if lucky_hour(now.date()) == now.hour else 1.0)


def lucky_hour(d: date) -> int:
    """One hour a day (9 AM–10 PM) where crates roll luckier. Different every day, the same for the whole day."""
    return random.Random(f"lucky-{d.isoformat()}").randint(9, 22)


def grant(save: dict, tier: str, why: str, now: datetime) -> dict:
    c = {"id": f"{tier}-{now.timestamp():.0f}-{random.randint(100, 999)}", "tier": tier, "why": why, "at": now.isoformat()}
    save.setdefault("crates", []).append(c)
    save.setdefault("key_fragments", 1)  # 🔑 the first one's on the house (a collection already started)
    return c


def prayer_crate(save: dict, h: dict, count: int, d: date, at: datetime) -> str | None:
    """⬜ A prayer logged inside its window (at) earns a silver crate, once per prayer. `count` is the day's count after
    logging it. Returns the prayer's name if it earned one."""
    import daily
    import prayers as PR
    if not PR.is_prayer_daily(h) or d != daily.gday(save, at):
        return None
    cur = PR.status(count - 1, at, **PR.settings_of(save))["current"]
    done = save.setdefault("prayer_crates", {}).setdefault(d.isoformat(), [])
    if not cur or count != cur["i"] + 1 or cur["name"] in done:
        return None
    done.append(cur["name"])
    for k in [k for k in save["prayer_crates"] if k < (d - timedelta(days=7)).isoformat()]:
        save["prayer_crates"].pop(k)
    grant(save, "silver", f"🕌 {cur['name']} on time", at)
    return cur["name"]


def pending(save: dict, now: datetime) -> list[dict]:
    """Unopened crates, oldest first; ones older than EXPIRE_DAYS quietly go."""
    keep = [c for c in save.get("crates", []) if now - datetime.fromisoformat(c["at"]) < timedelta(days=EXPIRE_DAYS)]
    save["crates"] = keep
    return keep


def roll(save: dict, tier: str, now: datetime, rng: random.Random | None = None) -> str:
    rng = rng or random.Random()
    pity = save.setdefault("crate_pity", {}).get(tier, 0)
    table = TABLE[tier]
    if pity >= PITY[tier]:
        table = [(w, k) for w, k in table if k in RARE]
    lk = luck(save, now)
    weights = [w * (lk if k in RARE else 1.0) for w, k in table]
    kind = rng.choices([k for _, k in table], weights=weights)[0]
    save["crate_pity"][tier] = 0 if kind in RARE else pity + 1
    return kind


def reel(kind: str, tier: str, rng: random.Random | None = None) -> list[str]:
    """The strip the reel spins past: 40 random items, the result at index 32, and (half the time) the car one
    step past it — so it looks like it nearly stopped on the car."""
    rng = rng or random.Random()
    table = TABLE[tier]
    pool = [k for _, k in table]
    w = [max(3.0, wt) for wt, _ in table]  # the reel shows the good stuff more than the odds do (it's the show)
    strip = rng.choices(pool, weights=w, k=40)
    strip[32] = kind
    if kind != "car" and rng.random() < 0.5:
        strip[33] = "car"
    return strip


def odds_text(tier: str) -> str:
    tot = sum(w for w, _ in TABLE[tier])
    return " · ".join(f"{LABEL[k][0]} {LABEL[k][1]} {100 * w / tot:.1f}%" for w, k in TABLE[tier])
