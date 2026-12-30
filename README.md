# 🏁 Deadline or Die

Prove it or pay for it. Every task has a deadline, a reward and a penalty.
Finish → submit proof → coins, XP, a pit crate → upgrade your car → race your procrastination rivals.
Miss → lose coins, wreck the car, lose your streak, feed the rivals, serve your real-world consequence.
Your phone won't let you forget.

```
app.py              Streamlit app (the game)
notion_store.py     Notion backend: save file + synced task table + proof uploads
nag.py              Phone nagger (GitHub Actions, every 10 min when GitHub obliges)
alarms.py           Exact-time alarms queued on ntfy (prayers, deadline countdowns, qualifying, last calls)
tracks.py           Real circuit outlines for the focus timer (bacinger/f1-circuits MIT; Nordschleife © OSM contributors, ODbL)
nudges.py           Work-hour focus nudges with a ▶️ Start-the-timer button
notify.py           ntfy push helper
wordbudget.py       Live words per section of a Notion page (read-only)
widget_feed.py      The Home Screen widget's small read-only summary (its own private ntfy address)
widget/             The widget itself, a Scriptable script (the app hands out a copy with the address filled in)
.github/workflows/nag.yml
```

## Setup (~15 min, once)

### 1. Notion (where everything lives)
1. Go to **notion.so/profile/integrations** → **New integration** → name it *Deadline or Die* → type **Internal** → save → copy the **Internal Integration Secret** (`NOTION_TOKEN`).
2. Make an empty Notion page called **Deadline or Die**.
3. On that page: `•••` (top right) → **Connections** → add *Deadline or Die*.
4. Copy the page link (`NOTION_PARENT_PAGE`).

On first launch the app creates three things inside that page:
- **🏁 Deadline or Die — Tasks**: a table synced both ways. Add a row with a **Due** date (and optionally Size + Consequence) and it joins the game. Ticking it Done, moving the date, or deleting the row in Notion gets reverted. Proof only happens in the app.
- **💾 Save file**: your coins, car, streak (don't edit).
- **📣 Nagger**: what's already been pushed to your phone (don't edit).

### 2. Phone (ntfy)
Install **ntfy** (iOS App Store / Google Play) → **+** → subscribe to your topic (`NTFY_TOPIC`).
Anyone who knows the topic name can read it, so keep it long and random.
Android: in ntfy's notification settings, let max-priority alerts pop over and bypass Do Not Disturb if you want it truly in your face.

### 3. GitHub
Push this folder to a **private** repo. Then **Settings → Secrets and variables → Actions → New repository secret** for each of:
`NOTION_TOKEN`, `NOTION_PARENT_PAGE`, `NTFY_TOPIC`, `APP_URL`.
**Actions** tab → *Nag* → **Run workflow** to test. After that it runs on its own every 10 min, but GitHub often skips scheduled runs for hours. So anything time-critical doesn't depend on it: the app queues those alarms on ntfy's server for their exact minute and cancels them the moment they stop applying (see *Exact-time alarms*).

### 4. Streamlit Community Cloud
1. **share.streamlit.io** → sign in with GitHub (allow private repo access) → **Create app** → pick the repo, branch `main`, file `app.py`.
2. **Advanced settings → Secrets**: paste your filled-in `.streamlit/secrets.toml.example`.
3. Deploy. Copy the app URL into the `APP_URL` secret (both on GitHub and in Streamlit secrets).
4. Optional: App settings → Sharing → make it private.
5. On your phone, open the app URL → Share → **Add to Home Screen**.

Note: free Streamlit apps sleep after a few days without visits. The first open after that takes ~30 seconds, and your data is safe in Notion.

### Run locally instead
```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # fill in, or leave Notion out to save to data/
streamlit run app.py
```

## The phone ladder
| When | Push | Priority |
|---|---|---|
| 8 AM daily | Briefing: next 48h, coins, streak, danger-day warning on Tue/Wed | normal |
| ≤ 24h | ⏱️ heads-up | normal |
| ≤ 6h | 🟡 "Open it. Work 10 minutes." | high |
| ≤ 2h | 🔴 Red zone: what you'll lose + your consequence. **Repeats hourly.** | max |
| ≤ 30m | ☠️ Final warning. **Repeats every 25 min.** Breaks quiet hours. | max |
| Missed | 💀 DNF + rival taunt + redemption window. Breaks quiet hours. | max |
| 8 PM | 🌙 "Nothing finished today" (only if true) | high |
| 2+ idle days | 🟫 "Your car is rusting" | high |
| You finish | 🏁 Checkered flag + crate result, sent by the app | normal / high on rare drops |

**⚡ Quick start (qpick.py).** Before you qualify, the top of the card offers one block: 60 min on the pick, with **Lock in and start now** (qualifies and starts the timer in one tap) or **Lock in, start later** (start time 30 min out). The pick is the block you chose last night in **Close the day → 🎯 Tomorrow's first focus block**, else the open task that matters most and is due soonest (no pit checks), else your top to-do. The same pick shows on the Notion Pit Wall (where the morning brief reads it) and in the phone's morning briefing. Everything else in the qualifying card works as before.

**📝 To-dos in Notion (todo_sync.py).** The to-do list is mirrored in the Deadline or Die Tasks table as rows with **no Due date** (App ID `todo:<id>`). Add a row with no date in Notion (or have Claude add one after a mail sweep) and it's on the to-do list the next time the app syncs; to-dos added in the app get a row. Tick or cancel on either side and the other follows; rename on either side; give the row a Due date in Notion and it becomes a real task on the same row. To-dos carry no coins, so a tick in Notion is trusted. Nothing gets cancelled without a record of you removing it, so an old open tab can't drop a real to-do.

**🎁 Crates (lootbox.py).** Closing the day in the journal earns a 🟨 gold crate; logging a prayer inside its window earns a ⬜ silver one. They wait on Today until you open them (3 days), and opening spins a reel that stops on what you won. Gold: coins, coin bags, XP, repairs, free parts, shields, 2× and upgrade tokens, 🔑 key fragments, a 2.5% jackpot, a 0.8% car, and a 5% 🧨 dud (−15). Silver: smaller coins and repairs, XP, the odd fragment or part, a 0.3% car, no penalties. Five 🔑 fragments make a car (the cheapest step up you don't own; you start with one). A rare is guaranteed after 6 gold / 10 silver commons, and 🍀 luck boosts the rare rows: +3% per day of journal streak (to +30%) and ×1.5 in the day's lucky hour (in the morning brief). The reel likes to stop just before the car. Odds are listed under the crates.

**🎮 Payout hooks (hooks.py).** Five bonuses stack onto a finish's payout and show in its breakdown line: 🔁 **Comeback Kid** (finish anything within 24 h of a DNF: +30%, once per DNF), 🏎️ **Pole Position** (first finish of the day before 10:00: +15%), 🎩 **Hat-trick** (3rd finish of the day and every one after: +20%), 🧼 **Clean Sheet** (Big or Boss done with no extensions and no proof rejected: +10%), 🏆 **Lap Record** (beat your best week, 3+ finishes: +100 coins, once a week). Tests: `python tests/test_hooks.py`.

**🎯 Fewer, sharper pushes.** Routine ones arrive quietly (priority 2–3: no sound), and only the last stages are loud: a task's last 30 and 10 minutes, qualifying at T-10, the zero-day last call, a prayer's last 10 minutes. The 'nice to have' pushes (focus nudges, challenges, events, the 6-hour heads-up, weekend offers) share a budget of 6 a day, the most urgent first, and stand down while a timer runs and for 45 minutes after a session. The journal reminds you 4 times a night, not 15. Zero-day pushes quote your own numbers ("Last Tuesday you'd finished 3 by now", "Your 9-day streak ends at midnight"), and a task's pushes say if it's been extended or had proof sent back. **😴 Snooze:** last-hour, qualifying and zero-day pushes carry a 15-min button (3 a day; the nagger re-sends it). **📧 Last-resort email** (Settings → Phone & locks): a task in its last 30 minutes with no timer time in 3 hours, or a zero day at 9:30 PM, also comes by email, once each, through ntfy.

**🔔 Desktop alerts (for the computer, not the phone).** Tap **🔔 Alerts** under the big timer once and allow notifications. From then on, when the app isn't the window in front of you (another app on top, a different tab, minimised), the timer's moments pop up as a system notification with a chime and a flashing tab title: ☕ break time, 🏁 back to work, 🌊 flow check-ins and 🏁 session done (that one stays until you click it, and clicking brings the app back). They're timed in a background worker so a hidden tab doesn't hold them back. On Windows, Focus Assist / Do Not Disturb hides them, so let your browser through.

**📣 How they talk (voice.py).** Every push has several ways to say it, picked per day so the same alarm reads differently from one day to the next but doesn't change (and re-post) when the queue re-syncs. Deadline pushes put the task and the time left in the title ("🔴 1 h · Email Barbara") and the body is about where you are with it: nothing logged, part done, or the work done and only the proof missing. Tasks due at the same moment share one push per stage ("+2 more") instead of one each. Valenti the announcer calls some of them. On iPhone, tapping a push always opens the ntfy app for a moment before the link: iOS hands the tap to the app that owns the notification.

Quiet hours are 11 PM–7 AM (`QUIET_HOURS` in the workflow). Only final warnings and DNFs break through.

## 🚦 Daily qualifying (no empty days)
| | |
|---|---|
| Mission | Every day, lock in 1–3 things you'll finish **today** before the cutoff (default 11 AM, Settings). On time = +15 fuel. |
| Two ways in | **🎯 Focus block:** 30+ timer minutes on one real task (a 60-min block qualifies on its own). **🤝 Tasks:** skip the block and lock in real tasks worth the mission minimum that you'll finish today with proof. A task due on a later day that you qualify on is *promised* for today: finish it with proof, or log its minutes on the timer, by the end of the day; minutes still owed cost 40/h × level (same daily cap as blocks). Tasks due today are already held by their own deadline. |
| Start time | You say when you'll start; the phone fires "LIGHTS OUT" at that time if nothing's done. |
| Missed cutoff | −20 coins, rivals faster, and the **safety car** assigns: 30 min focused work by 6 PM. Timer time on any task that game day counts, pit checks included, adding up across sessions (time from before it came out too), so your own work brings it in by itself, checked on every load. A timer started that day and still running at the deadline holds it, past midnight too. |
| Zero day | Nothing finished by midnight → −40 coins, −10% car, day streak dies. |
| Pit stop | 1 per week for sick/rest days, plus any standing rest weekdays you set. |
| Comeback rule | Back after a long gap? At most 3 zero days are charged; the rest are forgiven. |

## ⚡ Zero-friction entry
- **Quick add** (top of the app): type it like a text — `email walter re surgery dates 15m by 3pm`, `write discussion 1.5h tomorrow`, `gym 60m tonight`. Time, deadline and category are worked out for you.
- **Templates:** one tap for inbox, 300 words, a paper, data analysis, gym, an errand.
- **🎲 Just tell me what to do:** picks your best next task (mission → soonest due → quick wins) and starts the focus timer on it.

## 🎡 Picking times
Every time field is a scroll wheel (hour · minute · AM/PM, like an iPhone alarm). Start times are one tap: **I'll start in Now · 30m · 1h · 2h · 3h**, or 🎡 to pick an exact time. The start time is what lands your task on the output board (Fortuna).

## 🔁 Dailies (low gain, high penalty)
Self-entered habits that must happen every day: 💧 water ×8, 🕌 prayers ×5, 🦷 brushing ×2, or your own. Tap **+1** each time (↩ undoes). Hit the count → **🏆 Claim** a small reward and grow its 🔥 streak; every 7 days in a row pays a +15 bonus. Miss it → a **big penalty at midnight**. The game sets the values from how many times a day it has to happen: 1× +5/−45 · 2× +5/−40 · 3× +6/−35 · 5× +5/−25 · 8× +6/−20. They break even around a 90% hit rate (easing to ~76% for 8×), so consistent = slowly richer, sloppy = poorer. Missed dailies cost at most 60 in one day, and the day you add one is free. Dailies never touch your Notion boards. Rules: removing a daily only takes effect tomorrow (today still counts), pit-stop days skip them, and after a long absence at most 3 days are charged. Your phone nags at 8 PM and 10:30 PM if any are still open.

**🥤 They fill up (vessels.py).** Water is a cup that fills glass by glass; every other daily is a ring that closes one arc at a time. The cup or ring is itself a +1 button. ✏️ next to it sets the count outright, for the nights you log everything at once (and it's the undo). Only the look changed: counts, values, streaks and claims work as before.

**📲 Log it without opening the app (phone_log.py).** The reminders that already go out carry a log button: 💧 +1 on the water ones, 🕌 Prayed on the prayer ones, and "All 8" / "All 5" on the 8 PM and 10:30 PM last calls. Press and hold the push on an iPhone to see it. No extra pushes. ⚙️ Manage dailies → **Log it without opening the app** also gives an address for a Home Screen shortcut (one tap = one more). A tap counts from when you tapped it, once per push, and goes in before a missed daily is ever charged; it shows when you next open the app. Under the hood it's a line on the `-ack` topic, which ntfy keeps for 12 h; the nagger files it on the 🛠️ Admin page (`daily_log`) in case you don't open the app by then. While the app's server is awake it also takes back the reminders a tap made pointless, within about a minute. Taps carry no login key. From chat: `{"op":"daily_log","daily":"water","add":1}` (or `"set":8`, `"date":"2026-12-28"` while that day is still open).

**📱 Home Screen widget (widget_feed.py, widget/dod_widget.js).** The game without opening it: qualifying state, a countdown that ticks by itself, the next deadlines, coins, day streak, level and your car, on a background whose colour says how you're doing (orange not qualified, red in the last hour, the red zone or after a miss, green qualified, blue on optional days, teal on days off). It runs in the free Scriptable app; the script and the steps are in Settings → Phone & locks. Under the hood the app (a few seconds after a change, 60 a day at most) and the nagger post a small summary to an ntfy address of its own. That address is an HMAC of `NTFY_TOPIC`: whoever has it can read the summary and nothing else, and can't work back to the topic whose pushes carry the login key. No save, journal, proof or consequence is ever in it. iOS decides when a widget refreshes (often every 15 minutes or so); the countdown and the turn of the day don't need a refresh from the app.

**⏰ Exact-time alarms.** Whenever something changes, the app works out every alarm for today and tomorrow and queues it on ntfy with a delivery time: deadline countdowns (6h, 2h, 1h, 30 min, 10 min; the early ones skip quiet hours), qualifying (60/30/10 min before cutoff), the zero-day ladder (6 PM, 8 PM, 9:30 PM), dailies last calls (8 PM, 10:30 PM) and prayers. Finish the task, lock in, log the prayer or finish your dailies and the queued alarms are cancelled before they buzz. The nagger re-syncs the same alarms as a backup, and a repeat queue just replaces the old one, so nothing double-buzzes.

**🔧 Pit checks (honest time).** Quick items — inbox, emails, replies, texts, a call, booking, paying, printing, RSVPs — are pit checks: 10 min by default, checking your inbox/email is capped at 10, and anything else quick that you deliberately size past 15 min is filed as admin instead. They pay like any minute of admin, but they **don't count toward the mission's minimum** (you can't qualify on three inbox clears). The first word decides the type: *book / pay / call / reply* → pit check, *prep / plan* → admin, *read / write / draft* → deep work. Time chips start unpicked = the honest estimate; the ▶ timer runs for the task's own minutes.

**📸 Scrapbook.** Log → 📸 Scrapbook shows everything you've proven, by week: the photo (from your Notion task page if the app has restarted), what you wrote, the link, the time and the timer badge. **📋 Recap to paste** turns the week into a plain list grouped by type, ready for a supervisor meeting or your thesis log.

**Suggested, not decided.** When you add a task without picking a time, the app guesses its type and time and shows the guess on the queued task as a chip with a **?** (e.g. 🔧 Pit · 10m ?). Tap it to change either before you lock in; the ? goes away once you've set it.

**📓 Journal.** A one-tap ☀️ morning check-in (mood + energy, +2) shows on Today until you answer or until 3 PM. From 5 PM, **Close the day** asks how it went, the win, what got in the way, tomorrow's one thing (it lands in tomorrow's mission queue), tomorrow's first 🎯 block (tomorrow's Quick start) and anything else: +3 for the taps, +2 per real answer, up to +9, once a day. Log → 📓 Journal shows the **weekly recap** (focus hours by day with your mood on top, wins, a paste-ready summary) and one card per day to look back on. If you haven't journaled, your phone keeps reminding you until it locks at 4 AM: 8 and 9 PM, then every 30 minutes from 10 PM, and a last call at 3:45. Everything after midnight stays at normal priority so a sleep Focus still silences it, and journaling (even at 1 AM) cancels the rest. The recap comes Sunday at 7 PM.

**🛡️ Damage limiter (bad days sting, they don't spiral).** Penalties you didn't choose (missed tasks, zero days, missed qualifying, missed dailies) are capped at 60 in any 24 hours (+10 per level, max 100). Anything over the cap is **held**, not taken: finish one proof-backed task within 36 hours (in the app or logged from chat; vacation days don't count toward the 36) and it's cancelled; ignore it and it lands later (still capped, the rest forgiven). The day after a bad day (40+ lost) is a **comeback day**: your first finish wins back half of it (up to 40). While you're in debt, finishes pay **+25% recovery fuel**. Every 7-day streak earns a **streak shield** (max 2) that saves the streak from one zero day. Spending you choose (upgrades, races, the Lounge, extensions, pauses) is never capped. A strip on Today shows what's held or on offer.

**⚡ Speed.** Collapsed sections aren't built at all (opening one fills it in), so a page only costs what you can see. Slow lookups (Notion boards, the journal database, Zotero) are stale-while-revalidate: an expired cache answers instantly with what it had and refreshes in the background, so only the very first call ever waits.

**↪️ Straight there.** The 🚦 Lock in bar on any tab opens Today, unfolds the mission card and scrolls to it. Phone notifications open the app on the section they're about (mission, dailies, commitments, timer, journal). On first load the start-lights screen stays up until the page is built and synced with Notion (never more than 20 s), so nothing shifts around once you're in.

**📍 Commitments.** The things you said you'd show up for, on Today. Three kinds: **🔁 every week** (Taekwondo Thu 7 PM), **🎯 weekly quota** (the office 3× a week: tap in, tap out once you've stayed long enough) and **📌 one-off** (a club event, a hang out). Each has stakes: 🔴 people count on me (pays 40, a flake costs 80 and adds rival heat), 🟡 normal (30 / 40), 🟢 bonus only (20 if you go, nothing if you don't). All of it scales with your level factor. Check in with **📍 I'm here** from 20 min before to 15 min after the start (later = half pay, and the streak survives one late a month). Drop a 📌 pin the first time you're there: check-ins are then verified by comparing your phone's location to it (only the distance is kept), with a photo as the fallback. Cancel 3+ h ahead with a reason for free (3 a month); later costs half a flake. No check-in and no notice = flake. Your phone nags 2 h before (🎒), at leave-by time (🚗) and 5 min in (📍); quotas get an 8:30 AM pace nag when you're behind. Showing up counts as a finish for the day streak, but not toward qualifying.

**🗓️ Changing a daily's days.** In ⚙️ Manage dailies, open a daily's ⋯ menu, pick the days, Save days. It applies from tomorrow (today still counts as it was), the same anti-dodge rule as removing one.

**⏸️ Pause a commitment** (open it under Commitments → "Pause through"): for a season break. Until that date there are no sessions, no flakes, no quota and no pushes for it, and its streak is kept; ▶️ Resume brings it back early.

**🎄 Holiday days** (Settings → Driver → Days off): treated like a weekend (qualifying optional, an empty day costs nothing, no qualifying, zero-day, nudge or challenge pushes), while dailies, commitments and deadlines run as usual. They don't use the vacation allowance.

**🏖️ Vacation mode** (same place). Book whole days off from a yearly allowance of 21, at least a day ahead. On those days nothing is scored: no qualifying or safety car, no zero days, dailies and commitments don't charge (commitments show as cancelled with notice, and weekly quotas shrink by the days you're away, never asking for more visits than the days you had left), streaks hold, the car doesn't rust, and only prayers, your own reminders, the journal and a running timer still ping (no last-resort emails either). Tasks whose deadline falls inside the vacation don't fail: they're due at the end of your first day back. A day's notice counts from when you asked, also when chat books it and it's applied after midnight. "I'm back" ends one early and returns the unused days.

**↩️ Reclaim window.** Every day's dailies stay open until 3 AM, so after a night where you couldn't log (presenting, driving, out), you can still tick yesterday's off after midnight and it counts in full; the card says it's the reclaim window and how long is left. Misses are only charged after 3 AM (4 AM after a 🪂 bailout).

**🧊 Daily freezes.** Your 🛡️ shields protect the day streak only. For dailies, buy a 🧊 freeze on the Dailies card (hold up to 2; the price follows your longest daily streak: 30 + 4 per day, max 250). At settle, each freeze saves the streak of a missed daily, longest streak first. The miss is still charged: the penalty is for the day, the streak is your history. There's no late claim: dailies close when your day ends.

**🏁 How a race finishes.** The leader sets the distance. Everyone else finishes the next time they cross the line, so nobody stops mid-track: cars on the lead lap race to the flag, lapped cars are classified "+1 lap". Places are most laps first, then the order across the line.

**🏷️ Classes and matchmaking.** Every car is in a class: 🚗 Street (Civic Si to Prelude, MX-5, GR86) · 🏁 Sport (Legend, S2000 to TLX Type S, WRX, Evo, Z, Supra) · ⚡ Super (NSX family, GT-R, Z06, 911 GT3 RS) · 🏆 Race (TCR and GT3 cars) · 🔺 Prototype. You only race your own class. The grid runs within ±6% of the track's pace, so racing is close and nobody gets lapped twice. Rivals only get faster from your results at a track (📈: wins +1, podiums +½, up to +21%) and your 🔥 heat, never from your car, so upgrades and repairs are yours to keep. Outclass a lower track while a harder one is open and its prizes shrink.

**🏎️ What the rivals drive.** Every rival is in a named car (Honda, Acura, or one of 13 others: MX-5, GR86, WRX STI, Evo IX, Nissan Z, GR Supra, GT-R, Corvette Z06, 911 GT3 RS, M4 GT3, 911 GT3 R, Cadillac V-Series.R, Porsche 963) with a tune: tired · stock · Stage 1–3 · overtuned. The car is always one that can really run that pace under the garage's own rules (base + parts up to the chassis cap), so a small car only beats a bigger one by being built harder. Those 13 cars are in the Showroom too, priced and levelled by where they sit in the order. ⭐ Prestige still needs only the Honda/Acura ladder.

**🃏 Lounge hands are saved.** A blackjack hand in play is kept in your save, so a refresh or a sleeping phone brings back the same cards instead of losing the bet. With under 10 coins the bet is simply 5.

**🏆 Season counting.** Race history keeps 400 races (a full 8-week season fits), and a logged 🔁 try isn't a season finish.

**💡 Car art.** Bodywork is lit as a rounded 3D surface (SVG lighting filters over the silhouette) with soft ground shadows, instead of flat painted gradients. Shapes are originals informed by how each kind of car is laid out (engine position, hood length, roof type, wing), the way GTA does it, not copies of any model: three extra body types (rally sedan, long-hood GT, rear-engine fastback) cover the non-Honda cars. No badges.

**📱 Phone navigation and feel.** On a phone the tabs are a bottom bar that stays under your thumb (swipe it sideways for the later tabs). Buttons respond to presses, numbers don't jitter as they change, and a pile of updates after time away shows as two toasts plus one "🔔 more updates" list instead of a stack.

**⚡ Notion pacing.** This server is the only writer of your save, so the full re-read from Notion happens every 15 min (it was every 90 s and stalled a tap each time), and new Notion tasks are pulled every 5 min, after the page is drawn.

**🏃 Activity vs attendance.** Each commitment has a "Counts as an activity" switch (Add & manage). On (the default for sessions like a shift, coaching, taekwondo, the gym): showing up keeps the day from being a zero day, and Today says so. Off (the default for quotas like the office): it's attendance only, and the day still needs real work. Neither counts toward qualifying.

**✅ Ticking commitments off.** By default a commitment is a checklist: tick ✅ Went · on time or ⏰ Went · late any time from 20 min before it starts until your day ends, so you can do it once you're home (honour system). Quotas like the office take one ✅ Went today. A miss only settles when the day ends. The phone nudges you at the start and 45 min before the day closes. Want proof instead? Switch a commitment to 📍 Location or photo under Add & manage.

**🔖 Papers over two sittings.** On a reading task, once you've put 20+ timer minutes into it today, **🔖 Stop here, continue tomorrow** asks where you stopped. Today's minutes count today (as a finished slice: toward the hour, and no zero day), the task moves to tomorrow with no fee and no reward cut, and its timer minutes carry over, so the timer-as-proof threshold counts both sittings. The task and the timer show where to pick up. Once a day, up to 3 times per task. Bookmarking also marks its paper **Reading** in Zotero, and the Reading list shows where you stopped.

**⏱️ Slices.** Qualifying needs an hour of real work, but your real work is often one big task due next week. Instead of pulling its deadline to today or padding the mission with filler, lock in a **slice**: "45 min on Thesis chapter" (⏱️ Or put time into something bigger, in the lock-in form). It counts toward the hour like a task, and the task keeps its own deadline. The **focus timer** finishes it, not a button. Once locked in, a slice can grow but never shrink. At midnight, any minutes you didn't log cost 40/h (× your level factor, capped at 120 a day), and your phone nags at 8 and 10:30 PM while one is short. Any real time on a slice (10+ min) keeps the day from being a zero day. Rest, pit stop and bailout days waive slices.

**🏎️ Never OP.** The grid learns you: every win (+1) or podium (+½) at a track in your last 8 races there makes its rivals faster (up to +21%), so the way to keep earning is to move up. The track picker starts on the **highest track you can actually win**. Racing has **⛽ running costs** that grow with the car (fuel, tyres, pads per lap). **Tickets carry over** (up to 6 banked; still 3 races a day). Every **Sunday there's a 🏁 Grand Prix**: your best track, 1.5× the laps, double entry, 2.2× purse and **double season points**, plus a trophy for a win. Two new tiers sit above Defense Day 24: Kananaskis Night Stage (level 17) and Icefields Endurance (level 20).

**🪙 Spending, so coins stay worth something.** When you're sitting on more than 1,000 coins, the **🎟️ Invitational** calls once a week (a field built around your pace, about 13% to win, costs more than it pays on average: it's for glory) and the **🛒 dealer** puts one thing on offer every 48 h (a car 20% off, a crew member 15% off, or paint 30% off). Before a race you can load **🧪 Nitro** (+6) or a **🔧 Setup tune** (+4) for that race only. **⚡ Turbo a goal** (300 × level factor): its tasks pay ×1.25 for 7 days. Three new paints (Valencia Red, Long Beach Blue, Sonic Gray).

**🏷️ Priority, difficulty, order.** Tag any task by tapping, no numbers: priority **🔥 Must · 📌 Should · 🌱 Could** and difficulty (how hard it feels to start) **🪶 Easy · 🧱 Medium · 🏔️ Hard**. Set them when you add a task, or inside any task row. The tags show at the front of the row. Pick the order your tasks are shown in, on the mission card or the Tasks tab: **✨ Start here** (the default: anything due within 3 h first, then by priority, and inside each priority the quickest, easiest one on top so the first move is a small win), ⏱️ Quickest, 🪶 Easiest, 🔥 Priority, ⏰ Due, or ✋ My order (your ↕ Arrange order). The top pick gets a **👉 Start here** line saying why it's first. Once you've finished something today it turns into momentum instead (🔥 Keep it going · 💪 Tuff. Next up · 🚀 On a roll…, and 🏁 Last one when one's left), counting what you've already done. Up next follows the same order.

**⏱️ Timer bar.** While a timer runs it's pinned to the top of every tab: time left, phase, a progress line, ⧉ pop-out and a jump to the full timer. It hides whenever any of the full timer is on screen (one clock at a time). When the time's up it turns red and shows just 🌊 (keep going: +15 min, or the next flow check-in) and ⏹️ (stop & log), and those work from any tab.

**👑 Team principal.** In 💬 Get to know your crew, make one of them team principal: they become the voice at the top of the app (with a 👑), instead of the crew taking turns. Crew only ever mention people you've actually hired.

**🎙️ The regulars.** Two characters who aren't crew (you don't hire them; they're always around):
- **"Voice" Valenti**, the race-day announcer, calls the 🔥 focus challenges in the timer card: hype while one is live, a meltdown of joy when you claim it. The plain challenge details sit under his line.
- **Marshal Pearl**, a retired hall monitor turned dailies marshal, sits atop the 🔁 Dailies card with a quip about where you stand: clean clipboard in the morning, a gold star when everything's ticked, the whistle after 9 PM with dailies left, a warning when a long streak is about to reset, and a crossword on rest and bailout days. The midnight stake or bailout countdown stays right under her line.

**↩️ Send it back.** Each open mission row has a ↩️: it takes the task off today's mission (a to-do goes back to its spot in the to-do list; anything else keeps its own deadline). Free for 30 min after you lock in, then it costs half the task's penalty, 2 a day. Never if the mission would drop under the qualifying hour, never once you've logged timer time on it, and not after 6 PM. You give a reason each time.

**🧑‍🔧 Crew.** Hire them in the Garage and they stay: Mags (crew chief, +5% race prizes), Rook (tyres, −30% running costs), Dot (engineer, −30% wear), Ash (strategist, +3 rating every race), Noor (team medic and marathoner, −25% repairs), Kai (radio and beat-maker, +1 race a day), Inês (team cook, dailies +25%), Yuki (livery artist, −25% paint and kits) and Mateo (spotter, climber and birdwatcher, +10% XP). The one talking shows up in the header on every tab. Each has a face, a backstory, a quirk and a voice of their own, and lives on Today with something to say about your day: they notice your races, flakes, check-ins, streaks and long stints, and their lines change through the day. When two of them are hired they talk to each other. They also react to the moment: a bailout or rest day, the first minutes of a timer, mid-stint, the last five minutes, a break, a pause (a new line every few minutes while the clock runs), and about one line in five is just them being themselves (jokes, stories from the paddock). The longer they're with you, the deeper the bond (New → Trusts you → In your corner → Ride or die → Family), and each bond level unlocks one of their stories (💬 Get to know your crew). A quote about persistence sits under the greeting, from public-domain writers (Seneca, Marcus Aurelius, Epictetus, Douglass, Franklin and others).

**🌙 Day ends at** (Settings → Rules). For night owls: set your day to end at 1, 2 or 3 AM instead of midnight. "Tonight" deadlines become 1:59 AM (shown as "tonight"), and finishes, focus time, dailies and the zero-day check all count toward the day you're on until then. Qualifying stays at its usual time. Assignments from your course calendar keep their real deadlines. When you change it, your open tasks due at the old end of the day move with it. Once every 7 days at most, so it can't become "tonight ends later" every night.

**📄 Paper links.** A reading task links straight to its paper(s): under the paper picker in the task, and as a 📄 Open the paper button on the running timer.

**🏁 Under the flag.** If you started a timer on a task before its deadline, the deadline waits for it: while that timer runs (or is paused) the task can't be marked missed, like a car that crossed the line before the flag gets to finish its lap. When you stop, you have 30 min to hand in proof, and the finish counts as on time, for the deadline's own day (a midnight clutch keeps yesterday's streak and mission). The day's zero-day check waits until that session is logged. A timer started after the deadline doesn't count.

**📋 Paste a screenshot as proof.** Copy a screenshot, then tap **📋 Paste screenshot from clipboard** under the proof file box and it's attached, as if you'd picked the file (your browser may ask once to allow clipboard access). Ctrl/⌘+V with a proof form open works too.

**⏹️ Forgotten timers end themselves.** A timed session that runs an hour past its finish, a flow past its 4 h ceiling, a pause past its limit, or any timer older than 5 hours ends on the next load. It logs what a stop without confirming overtime gives (the planned time plus 15 min), earns no clutch, and stops holding the deadline or the day's settle, so a timer left running can't keep a task safe forever. The app tells you when it happens.

**🏎️ Outings.** Each timer session on a task is an outing. From the second one on, the track label says OUTING 2 (3, …), the line under the clock shows what's already banked ("+4 banked in outing 1"), and the proof form and its note read "17 min on the focus timer over 2 outings (4 + 13)". Stints are still the laps between pit stops inside one outing.

**🏁 Overtime.** When the timer hits the chequered flag it keeps counting (the car keeps lapping), the same way pit stops wait for you. Up to 15 min past the flag counts on its own (finishing a thought). Past that, Stop & log asks whether you were still working the whole time: ✅ Yes logs it all (up to an hour over), 🤚 No keeps just the first 15 min.

**🔧 Pit lane.** When a focus session has breaks, each stint is one lap of the circuit that ends at the start/finish line. Near the end of a stint the car peels off into the pit lane (drawn beside the start/finish straight, on whichever side has room), sits in the box for the break, and pulls back out onto the track for the next stint. The last stint crosses the line for the chequered flag. Sessions without breaks are still one lap for the whole session, and flow mode is still a lap every 25 min.

**🛌 Pit stop vs 🪂 Bailout.** Two different outs. A **pit stop** is for pulling out *before qualifying* (sick, too tired to start): one tap, once a week, shown until the 11 AM cutoff. A **bailout** is for when the day falls apart *any time*: 🪂 Rough day? at the bottom of the mission card opens a four-step check (what's going on → could you do 10 minutes instead → one honest sentence → type BAIL OUT). It's once a week. Today stops counting: no zero-day, your day streak is frozen (not broken), and the dailies stay open until 4 AM: anything you finish still claims and grows its streak, and a miss costs nothing and keeps its streak (the same goes for rest and pit stop days). Also, today's open tasks move to tomorrow at the same time, and the safety car is cancelled. Penalties already taken stay taken, and the weekly recap lists it.

**Weekends.** Qualifying is optional on Saturday and Sunday: no 11 AM deadline, no penalty, no safety car, no countdown. Two friendly pushes (11:30 AM and 2:30 PM) offer the +15 fuel for locking in, and stop once you do. Dailies, prayers and task deadlines work exactly as on weekdays.

**🚦 Focus nudges.** In your work hours (default 9 AM–6 PM, weekdays, every ~90 min, slightly irregular so they don't fade into the background) your phone names one task and a stint length, with a **▶️ Start** button that opens the app with that timer already running. They skip while a timer runs and for 40 min after a session, stop once you hit your daily focus goal (default 3h), skip rest days, and get louder the more you ignore them. The tone rotates: progress toward the goal, rivals pulling away, the zero-day penalty, your peak hour (from Log → Stats). A **🚦 LIGHTS OUT** buzz fires at the start time you promised when locking in. Settings → Phone & locks → Focus nudges sets how often, the hours, the goal and weekends.

**⚡ Quick add & presets.** Type a quick add (or tap a preset like 📨 Clear inbox or 📄 Read a paper) and it opens a small editor first: name, time, type and when it's due, with what it pays, before ✅ Add task.

**🔈 Sounds** mix with your music on iPhone (iOS 17+) instead of pausing it.

**🔔 Daily reminders.** Each daily can have reminders: **Spread out** (once a day → 7 PM, twice → 8:30 AM & 9:30 PM, more → evenly 9 AM–9 PM) or **Pick hours** (tap the hours you want, 6 AM–11 PM). The reminder for #3 of 8 only buzzes if you're still under 3 by then, and tapping +1 cancels the ones you've caught up on. New dailies start with Spread out; change it under Add / manage dailies.

**🕌 Prayer times.** A daily with "pray" in its name (the 🕌 Prayers preset) follows the real prayer windows, computed in the app (no API): Fajr → sunrise, Dhuhr → Asr, Asr → Maghrib, Maghrib → Isha, Isha → 11:30 PM. Its row shows the current prayer and when it ends, and the manage panel shows today's timetable plus the method (ISNA default) and Asr school (Standard / Hanafi). Each +1 counts as the next prayer in order, so 1/5 at Asr means you're behind. Until it's logged, each prayer has alarms queued: when the window opens, 45 min left, then max priority at 20 and 10 min left, and a "window closed" ping. They fire on the minute, ignore quiet hours on purpose, and are cancelled as soon as you tap +1 (↩ brings them back).

## 💰 What tasks are worth
Value = **honest minutes × category**: 🧠 Deep work ×1.5 · 📨 Academic admin ×1.0 · 💪 Health ×0.8 · 🧺 Life admin ×0.5 · 🪑 Showing up ×0.3.
Anti-inflation: tasks finished within 10 min of creating pay 25% · over 10 claimed hours/day pays 25% · 90+ min tasks need a real file · ⏱️ timer-verified work pays +15%.

## ⏱️ Focus timer · 📜 Weekly contracts · 🎰 Paddock Lounge
- Timer: pick a task, 25/50/60/90/120 min of work, log it. Counts toward contracts and the +15% verified bonus.
- Start a timer on any open task, or pick **✏️ New task…** and type what you're doing (blank = "Focus session"): it becomes a task due tonight and the timer is its proof.
- **🌊 In the zone?** In the last 10 minutes of a session (or once it's done) a button adds +15 min, up to +60. Minutes you actually work past the original plan pay a small flow bonus (+1 per 3 min, max +20), and the whole thing logs as one block, so 50 + 15 counts as the Lounge's 1-hour block.
- Running timer: **your own car** (same paint, number and body as the Garage, wing once aero is upgraded) laps a **real circuit**: the 2026 F1 calendar plus WEC venues (Monaco, Suzuka, Spa, Monza, Baku, the Nürburgring…) and the full Nordschleife, a different one most sessions, with the name and length in small print. The trail is time done, teal marks are pit windows; on breaks the car pulls into the pits beside the start line; a pause is a 🟡 yellow flag. When the session's done you can't miss it: your phone buzzes at the exact finish time (and at each pomodoro break / back-to-work), and the open app pulses a chequered frame round the whole screen, sweeps a flag across, and blinks the tab title until you come back. Circuit outlines from [bacinger/f1-circuits](https://github.com/bacinger/f1-circuits) (MIT); Nordschleife © OpenStreetMap contributors (ODbL 1.0) via [jaeruiLab/nurburgringML](https://github.com/jaeruiLab/nurburgringML). Unofficial.
- 🍅 Breaks: pick **25/5 pomodoro**, **50/10**, or a custom *break at N min* interval (remembered). The clock turns blue on breaks and beeps at each switch; only work minutes are logged, so breaks never pad the receipt.
- Contracts: 3 rotating weekly challenges, big payouts.
- Lounge: blackjack + snake eyes. Opens after you finish a task worth 1h+ or run a single 1h focus block that day — and all day on weekends; max bet 50, 15 hands/day, closes at +200 or −300. House edge ~6% (blackjack) / ~17% (dice).

## 🎉 Live events
0–2 random events a day (10 AM–8 PM), pushed to your phone: ⚡ double coins & XP (3h) · 🎁 supply drop (free crate, 2h) · 🎯 bounty (+75 for a deep-work finish, 4h) · 🔧 pit crew (free +30% repair).

## 🗓️ Your DECK 12 boards (input + output)
Settings → 🔎 Find my boards, then pick a role for each:
- **📥 Input** (e.g. Assignments): **strictly read-only** — nothing is ever written to it. Cards from today + the next 7 days (recurring weekday cards marked 🔁) become one-tap mission suggestions, and one-off events can be turned into goals.
- **📤 Output** (e.g. Fortuna, your daily schedule): **write-only**. Every task lands on it as a 🏁 card on the day/time it's *set to happen* — a board card's time, your mission laid out from "I'll START at", "gym **at** 6pm" in quick add, a prep step's day, or when you actually start the timer — and, if none of those, **when it was assigned**. Cards move if rescheduled, turn ✅ when done, and go to Notion's trash once their day is over. Nothing is ever read back from the output board, so anything else you put there stays out of the game.

## 🗓️ Events → goals (conference, talk, exam, submission)
🎯 Goals → *Prep for an upcoming event*: pick anything on your board in the next 60 days (or type one). It becomes a goal with a prep plan worked **backwards from the date** — e.g. a conference poster: story → figures → draft → supervisor feedback → revise → order print → practice pitch → pack. Squeezed automatically if the event is close; edit or untick any step. Each step is a real deadline (proof, coins, penalties) that fills the goal's bar, lands on your board as a 🏁 card within 7 days, and shows as a countdown on the Today card and in the morning push ("behind!" if prep is lagging). Or let the prep **feed into a bigger goal** you already have.

## 📊 Log → Stats: the engine
The 📒 Log tab's 📊 Stats view shows finishes, on-time rate, focus hours, hours by category, finishes per week, minutes by hour of day and a weekday × hour heatmap. From your history (up to yesterday, after 5 active days) the engine works out your **peak hours** and **dead zones** (inside your working day, but no work happening) and uses them:
- ⏱️ focus challenges and ⚡ live events are up to 4× likelier to land in dead zones, and 💡 phone suggestions aim there too;
- ☀️ the morning briefing lands an hour before you usually start;
- 🎲 *Just tell me what to do* hands you deep work in peak hours and quick wins outside them.

## 🔒 Consequences that actually bite
Pick **🔒 Games locked on PC + phone until it's done** as a task's consequence (it's the default). Miss it and you're LOCKED until you finish it late (🩹 redeem) or 24h pass. A running focus session also locks (toggle in Settings). 🆘 Emergency unlock in the app: 1 hour for 100 coins (more at higher levels).

The lock state is broadcast to your ntfy topic + `-lock`. Two things read it:

**PC enforcer** (closes Overwatch, sim racing titles, etc. while locked)
```
pip install requests psutil
python enforcer/enforcer.py --setup     # paste your NTFY_TOPIC, review the blocklist
python enforcer/enforcer.py --status    # sanity check
python enforcer/enforcer.py --install   # runs silently at every login
```
**iPhone Shortcut** (kicks you out of a game app while locked) — Shortcuts → Automation → + → **App** → pick the game(s) → **Is Opened** → **Run Immediately**, then add these actions:
1. **Get Contents of URL** → `https://ntfy.sh/<YOUR_NTFY_TOPIC>-lock/raw?poll=1&since=3h`
2. **Split Text** by *New Lines* → **Get Item from List** → *Last Item*
3. **If** *Item from List* **begins with** `LOCKED` →
   **Show Alert** (*Item from List*) → **Go to Home Screen** → **Open URLs** (your app link)
4. **End If**

## 📄 Zotero reading list
Settings → add `ZOTERO_USER_ID` + `ZOTERO_API_KEY` (zotero.org/settings/keys; give the key write access so finished papers get tagged `read`). Papers in your "To Read" collection show up as one-tap 45-min deep-work tasks, and in the 2 daily 🎯 suggestion pushes. Add the same two values as GitHub Actions secrets for the pushes.

The 📚 Reading list tab shows papers in read order, each set to To read, Reading, Read or Dropped. The status is saved in Zotero as a tag (`reading`, `read`, `dropped`), and the paper moves to the matching folder (To Read, Read or Dropped) under LCR HCR CVxR. Read or dropped papers leave the suggestions. Ticking a paper only tracks it; coins still come from finishing its task with proof. Log → Stats counts papers read, in progress, still to read and dropped. Each paper shows its tags: click one to filter by it, and click it again to take the filter off. Sort and filter lets you sort by read order, year, title, author, question or subject, filter by question, subject, species, sex, type or year, and search. These come from Zotero tags such as `question:Q3 How does diet change muscle?`, and from the item's date. The read order comes from a `Read order: B07` line in the item's Extra field (A foundational, B core, C specialized, D niche).

## ✍️ Word budget
**Today → Word budget** (or `?words=1`) opens a small page to keep beside Notion while you write. It shows how many words each section holds against its share of the limit, and which section you're in.
- Paste a page link and pick the part your limit is for, or paste a *Copy link to block* link to one heading. Sections are toggles, toggle headings and plain headings. The words inside count; the titles don't.
- The limit is shared evenly. Click a target to set your own and the rest share what's left. The eye leaves a section out of the count (notes, references).
- It asks Notion every 5 s while the words are moving, every 15 s after 2 quiet minutes, and not at all while its tab is hidden. That's one request each time, however long the page is (Notion allows about 3 a second).
- Read-only: it never writes to Notion, and it stops before the game's save is loaded. Pages and targets are remembered in that browser. A link can carry a setup: `?words=1&p=<page id>&s=<section>&cap=<limit>&n=<name>`.

## 📱 No password every time
Log in once per browser and it remembers the device (a year-long key in a cookie + local storage), so any link, a notification tap or the app waking from sleep goes straight in. A Home Screen web app counts as its own browser on iPhone, so log in there once too. Changing `APP_PASSWORD` logs every device out. Notifications sent by the app already carry the `?k=…` key; for the GitHub nagger's taps, put the Settings → 📱 Remember-me link in its `APP_URL` secret.

## ⏱️ Focus challenges & session loot
**⏱️ Focus challenges:** 1–3 a day, e.g. *start a 60-min session in the next 2 hours → this session counts ⚡ double* — the task you focused on pays 2× coins & XP when you finish it (90-min challenges add a crate). They're a surprise: no schedule anywhere — your phone pings the moment a window opens (seeded from your private topic, so even the code can't spoil it). Plus every full 25+ min session rolls a small random drop (3/day). As you level up, penalties grow (up to 2×) and your daily mission must total 30 → 60 minutes.

## 🏎️ Racing (earned, not farmed)
Races need **tickets**: 1 per proof-backed finish of a 30+ min task + 1 per 25 minutes of focus on the timer (a long session earns several, even if you stop before its planned end), max **3 races a day**. Tickets are for the day you earn them and reset at midnight. It scales: the **Rivals** range on the race card is the grid you'll actually face, including what it's learned from your results there (📈 up to +21%) and your rival heat. Prizes only shrink (down to ×0.3) when a harder track is already open to you: staying down is then a choice. On the top track you've unlocked there's nowhere to go, so prizes stay full. Simulated best-case race income per day: ≈+45 (maxed Civic) → ≈+80 (S2000) → ≈+170 (NSX) → ≈+210 (maxed NSX GT3) → ≈+130–200 through the Acura ladder (the two endurance tracks, **Prairie 12 Hours** from level 11 and **Defense Day 24** from level 14, are sized for the GT3 Evo22 and ARX-06, and even their best-matched sweet spot pays less than the Thesis Ring's), versus ≈+5,200/day under the old prize table. A race plays out at about a second a lap (6 s for a 3-lap sprint, 14 s for 10 laps, 20 s max). The result, prize and "why" show the moment the field is home, or straight away with ⏭ Skip; the "why" lists every car's pace on the day, yours included.

## ⏱️ The timer is proof
Time you log on a task with the focus timer fills its proof note automatically. Once it reaches **80% of the task's honest time**, the timer alone counts as proof: no file or link needed (even in strict mode). Task rows show progress like ⏱️ 32/60m.

**Under target still counts, pro-rated.** With 5+ minutes logged, the timer is proof on its own and the reward (coins and XP) pays exactly its share: 18 of the 36 minutes needed pays ×0.50. Attach a file or link instead to get the full reward. When the timer isn't your proof, the form asks for the **actual time taken** (optional). It scales the reward too: finishing under your estimate pays its share (never under ×0.5), running over pays +25% per extra estimate's worth, capped at ×1.75. It also feeds the ⏳ estimate-accuracy line in Log → Stats (median actual ÷ planned, overall and per category).

## 🏢 The Honda & Acura ladder
One ladder in rough real-world performance order: Civic Si → Acura TSX → Acura RSX Type-S → Integra Type R → S2000 → Acura Integra Type S → Civic Type R → Acura TLX Type S → NSX (NA1) → Acura NSX (NC1) → NSX Type S (NC1) → NSX GT3 Evo (NC1) → **Acura NSX GT3 Evo22 (NC1)** (level 12) → **Acura ARX-06** prototype (level 16, the final unlock). Each needs a driver level and coins (Garage → Showroom), and each comes with a 💡 chassis lesson. The cars are drawn to one scale from each real car's length, height, wheelbase, overhangs, tyre size and roofline: original illustrations with no badges or logos. Six upgrade paths (engine, wheels & tires, aero, brakes, forced induction, weight), each with real part names, a 💡 lesson and a visible change on the car. Every chassis has a tuning level that climbs with the ladder: L3 for the small street cars (Civic Si, CRX, RSX…), L4 for the Integra R, S2000, Prelude and friends, L5 for the turbo sport cars (Civic Type R, Supra, TLX Type S, WRX, Evo), L6 for the NSX-era supercars, L7 for the GT3 race cars, L8 for the GT3 Evo22 and the prototypes. The top tiers of every part (dry-sump, hybrid boost, venturi tunnels, carbon-carbon brakes, hot-V turbos, a carbon tub, and at L8 a works engine, development tyres, works aero and an electrically assisted turbo) only fit the cars that can take them, and pit-crate drops stop at L5. **Parts pay more in a better chassis** (×(base/50)^0.4: a Civic 0.91, an Integra R 1.0, a Supra 1.18, an NSX 1.24, a GT3 car 1.42, a prototype ~1.7), so the same parts in a better car are worth more and a fully built small car can't catch a bigger one. **Every car has a character**: two parts it's strong at (×1.25, and they tune one level past the chassis limit) and one it's weak at (×0.8, one level short), from how it's built (an AWD turbo puts power down, a featherweight brakes late), so different cars suit different tracks; the garage and showroom say which. Past level 10 the XP curve steepens (level 16 = 16,650 XP), so the ARX-06 is a months-long goal.

## 🏆 Seasons
Eight-week championships (season 1 started Mon Nov 9, 2026). Points: **2 per finished task**, 10/6/4 for a race win/2nd/3rd, and 3 per day of your best streak that season. The Today rail shows the week, the countdown, your points and the title you're on course for. When a season ends you get a trophy and a title (🏆 Champion 400+ · 🥈 Title Contender 250+ · 🥉 Podium Regular 120+ · 🏁 Full-Season Finisher 40+ · 🎖️ Rookie Season), rival heat resets to 0, and the top track (Defense Day 24) switches to a new layout. Cars, paint, parts and coins all carry over.

## ⭐ Prestige
Once you own all 14 cars and every part is at L7, Garage → ⭐ Prestige lets you retire the build: all parts go back to stock, you keep every car, your paint and your coins, and you get a permanent ⭐ badge plus +5% coins on every task (stacks to +20% over four prestiges).

## 🛠️ Adjusting the game from chat (Admin)

Small fixes no longer need a code change or a reloaded tab. Claude (or you, from GitHub → Actions → **Admin** → Run
workflow) queues a command; it's applied by whoever holds the newest copy of the save:

- **the app**, on your next tap (it checks the queue on load, every 5 min, and right before it charges you for
  anything, so a check-in you asked for in time is never beaten by the flake it was meant to prevent), or
- **the Admin workflow / the nagger**, but only once the app has been quiet for 20 min, so an open tab can't save an
  older copy over the change. They back up the save first (🗄️ Backups (auto)).

Whoever applies it also brings your phone's queued alarms in line, so cancelling a task from chat takes back its
countdown and moving one moves it. The run's result says how many (`alarms`: counts only).

A finish or a check-in counts from when you asked (the time Notion stamped on the command), not from when the app got
to it: asked at 9 PM and applied after midnight, it's still that evening's.

Every command and its result (what changed, the old values) stays as a code block on the **🛠️ Deadline or Die — Admin**
page in Notion: that's the audit log. The page also shows the app's last check-in and the nagger's last run.

Modes: `status` (read only), `dry` (try on a copy), `run`, `process`, `force` (apply even if the app looks active).

**Where results go:** the repo is public, so its Action logs are public too. The Admin workflow writes each run's result
to the Admin page in Notion, as one code block starting `ADMIN RESULT · run <run id> · <mode> · <time>` (replaced every
run), and the log only says `ADMIN-RESULT written to Notion (run <id>, ok|error)`. Read the result from that block,
matching the run id. Commands passed as workflow inputs are read from the run's event file (not shown in the log),
but to keep them out of GitHub entirely, add them as code blocks on the Admin page and run mode `process`.

| op | fields | does |
|---|---|---|
| `task_add` | `title`, `due` (+ `minutes`, `category`, `goal`, `details`, `consequence`) | adds a task, priced like one added in the app |
| `task_add` with `done: true` | `title`, `minutes`, `note`, proof (+ `category`, `goal`, `link`) | logs something already finished: see below |
| `complete` | `task`, `note` (+ `link`, proof) | finishes an open task, pays its listed reward + XP, streak +1 (no pit crate). Works on a row that's still only in the Notion Tasks table |
| `redeem` | `task`, `note` | a miss within 72 h: half the penalty back, half the XP, penalty served |
| `cancel` | `task`, `note` | takes an open task off the board, no penalty |
| `move` | `task`, `due` | new deadline (`2026-12-20` = 11:59 PM, or `2026-12-20 17:00`) |
| `rename` | `task`, `title` | |
| `coins` / `xp` | `delta`, `note` | ledger entry "🛠️ Adjusted from chat" |
| `streak` | `value`, `note` | |
| `holiday` / `holiday_off` | `start`, `end` | books / ends a 🎄 holiday |
| `todo_add` / `todo_done` | `title` (+`minutes`) / `todo` | |
| `set` | `path`, `value`, `note` | any field, e.g. `settings.grace_minutes` or `tasks.<id>.minutes` (type-checked) |
| `get` | `path` | read one field |
| `commit_add` | `name`, `kind` (quota/weekly/oneoff), `stakes` (red/yellow/green) + `per_week`, `days`, `stay`, `time`, `minutes`, `date`, `travel`, `proof` (tick/pin), `goal`, `todo`, `counts` | adds a 📍 commitment (stakes start the Monday after) |
| `commit_edit` | `commitment` + any field above (`goal: null` unlinks; `active: true` restores a removed one) | kind can't change |
| `commit_pause` / `commit_resume` | `commitment`, `until` (last paused day) | ⏸️ season break: no sessions, no flakes |
| `commit_remove` | `commitment` | off the list, history kept |
| `commit_checkin` | `commitment`, `date` (up to 7 days back), `note` (+`late` for weekly) | logs a forgotten check-in or quota visit, paid as usual |
| `commit_list` | (`all: true` for removed ones too) | read only: each commitment with its links and this week's pace |

`task` is an id or a title that matches exactly one task; `commitment` likewise (id or name), `goal` likewise (id or title).
`days` takes `["Tue","Wed","Sat"]`, `"Tue/Wed/Sat"` or `[1,2,5]` (0 = Mon).

**✅ Logging something you already did.** One command, no need to open the app first:

```json
{"op": "task_add", "title": "Korean calligraphy", "done": true, "minutes": 150, "category": "life",
 "note": "Lettered the ribbons on three snowman jars", "photo_sha256": "<sha256 of the file you sent in chat>"}
```

- **Proof** follows the app's own form: a note of a real sentence, plus a picture. `photo_sha256` is the fingerprint of
  a file you sent in chat (`sha256sum <file>`); `photo` is a Notion link to the picture, or to a page inside the
  Deadline or Die page that holds it. Either way a file counts once. Up to 45 min can go without a picture, 3 times a
  day (the 📞 off-screen allowance). A `link` alone is enough only under 90 min with strict proof off.
- **Pay** is what the app pays for work logged after the fact: a quarter of the listed reward, less again past 10
  claimed hours that day, streak +1, no crate, no bonuses. A task chat added itself is always held to that, whatever
  `reward` a command asks for. Added first and finished 10+ minutes later, it pays in full.
- **Doubles** are refused: an open task with the same title, or one finished the same day (`force: true` if it really
  happened twice).

**🔗 Linked quotas.** A commitment can belong to a goal (`goal`): it shows on the goal card. A 🎯 quota with `todo: true`
puts "🎯 <name>" on your to-do list on each allowed day while the week still needs visits, so it's offered when you
qualify and can be a focus block. Finishing it (tick, task or focus block) counts that day's visit by itself; left
undone, it leaves at the end of the day and the quota settles the week as usual. The Pit Wall in Notion shows each
quota's pace ("🎯 Spellbook session 1/3 this week · 2 left, 3 days to go"), which is where the morning brief reads it.

## The rules
| Mechanic | What it does |
|---|---|
| Proof | Note + file/link required. Same file can never be reused. Claude steward can reject it. Proof files upload to the Notion row. |
| Rewards | +25% if 24h early (+10% if 6h), +20% on danger days (Tue/Wed), ×streak up to ×2 |
| Pit crate | Every approved proof: coins, free part, streak shield, repair, or 3× jackpot. Rare guaranteed after 6 commons. |
| Miss | −penalty coins, −15% car, streak reset, rival heat +1, your consequence goes to the penalty box |
| Black flag | No racing while in debt, with unserved penalties, or car under 20% |
| Rust | Nothing finished for 2+ days → car loses 4%/day |
| Rival heat | Each miss makes every rival +3 faster. Each finish takes 1 back. |
| Redemption | Finish a missed task within 72h for half the penalty back |
| Extensions | Cost a share of your **bank**: 5% for the first on a task, 10% for the second (never less than 30% of the task's penalty, never more than its penalty + reward, so extending never costs more than giving up would), and cut the reward 15% (max 2). An extended task leaves today's mission, unless that would drop the mission under the qualifying hour. The only way a deadline moves. |
| 🔁 Tried, but blocked | For tasks you can't finish alone (a payment that bounced, no reply, office closed). Write what you did and what it's waiting on, pick a retry day (tomorrow up to a week): the try counts today as a small finished item (a quarter of the reward, counts for the mission and day streak) and the task comes back on that day, no fee. Once a day per task, 3 tries per task. |
| ↩️ Late try | Just missed a task you'd been blocked on (or the app was too slow to log the try)? Within 2 h of the miss, log the try from the 🩹 Missed box on Tasks: the miss is reversed in full (coins, car, streak, rival heat) and the task comes back on your retry day. Once a week. |
| Abandon | = taking the penalty (free only for 10 min after creating, for typos) |

Tune the numbers at the top of `app.py` and `nag.py`.
