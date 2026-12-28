"""
🏎️ Pit Wall design system (Dec 2026 redesign). One token set and one component layer, injected right after the base
CSS and before the kit/paint CSS, so every kit keeps its own colours and fonts and inherits the structure.

Tokens follow the Design Elements doc: about 5 text sizes on a 1.25 ratio, an 8 px spacing scale, tinted neutrals,
one accent (the kit or paint colour, --y), text at 4.5:1 or more, tabular figures for every number, motion only on
transform and opacity, 120-250 ms feedback, reduced motion respected. No Streamlit imports.
"""
from __future__ import annotations

FONTS = ("https://fonts.googleapis.com/css2?family=Titillium+Web:ital,wght@0,400;0,600;0,700;0,900;1,700;1,900"
         "&family=Inter:wght@400;500;600&display=swap")

TOKENS = """
:root{
  /* type: 1.25 ratio, body 16 px */
  --fs-xs:.8rem;--fs-s:.875rem;--fs-m:1rem;--fs-l:1.25rem;--fs-xl:1.563rem;--fs-2xl:1.953rem;--fs-3xl:2.441rem;
  --lh-body:1.55;--lh-head:1.12;
  --f-display:'Titillium Web','Saira Semi Condensed',system-ui,sans-serif;
  --f-body:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;
  /* space: 8 px steps (4 for hairline gaps) */
  --s-1:4px;--s-2:8px;--s-3:12px;--s-4:16px;--s-5:24px;--s-6:32px;--s-7:48px;
  /* shape */
  --r-s:8px;--r-m:12px;--r-l:16px;--r-pill:999px;
  /* neutrals tinted toward the cool track blue (kits override --panel --card --deep --line --muted) */
  --ink:#eef0f4;--ink-2:#c3c8d2;--muted:#9aa2b1;--cap:#a7aebb;
  --hair:rgba(255,255,255,.06);--hair-2:rgba(255,255,255,.10);
  /* depth: three steps, each with a top highlight like a lit panel */
  --e-1:inset 0 1px 0 rgba(255,255,255,.04),0 1px 2px rgba(0,0,0,.35);
  --e-2:inset 0 1px 0 rgba(255,255,255,.05),0 6px 18px -6px rgba(0,0,0,.55),0 1px 2px rgba(0,0,0,.4);
  --e-3:inset 0 1px 0 rgba(255,255,255,.06),0 18px 40px -12px rgba(0,0,0,.7),0 2px 6px rgba(0,0,0,.45);
  /* motion */
  --ease:cubic-bezier(.2,.7,.2,1);--t-fast:140ms;--t-mid:220ms;--t-reveal:420ms;
  /* racing details */
  --stripe:repeating-linear-gradient(90deg,var(--y) 0 18px,transparent 18px 26px);
  --checker:conic-gradient(#fff 0 25%,#000 0 50%,#fff 0 75%,#000 0) 0 0/8px 8px;
}
"""

COMPONENTS = """
/* ── base type ── */
[data-testid=stApp]{font-family:var(--f-body);color:var(--ink);font-feature-settings:"cv11","ss01";
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
[data-testid=stApp] p,[data-testid=stApp] li{line-height:var(--lh-body)}
[data-testid=stMarkdownContainer] p{font-size:var(--fs-m)}
h1,h2,h3,h4,.dod-hero h1,.dod-mt,.dod-sec,.dod-next .t,[data-baseweb=tab] p,[data-testid=stMetricValue],.dod-v,
.dod-load-title{font-family:var(--f-display);line-height:var(--lh-head);letter-spacing:-.005em}
h1{font-size:var(--fs-3xl)!important;font-weight:900}h2{font-size:var(--fs-2xl)!important;font-weight:700}
h3{font-size:var(--fs-xl)!important;font-weight:700}h4{font-size:var(--fs-l)!important;font-weight:700}
[data-testid=stCaptionContainer],[data-testid=stCaptionContainer] p{font-size:var(--fs-s)!important;color:var(--cap)!important;
  line-height:1.5}
.dod-v,.dod-mb,.dod-pills,.dod-meter,[data-testid=stMetricValue],[class*=st-key-tm_] p,.dod-k,.dod-s{font-variant-numeric:tabular-nums}

/* ── page frame: a pit-lane stripe under the header, generous gutters ── */
.block-container{max-width:1240px;padding:var(--s-7) var(--s-5) var(--s-7)!important}
@media (max-width:640px){.block-container{padding:var(--s-6) var(--s-4) 96px!important}}
[data-testid=stApp]::before{content:"";position:fixed;left:0;right:0;top:0;height:3px;z-index:999989;
  background:linear-gradient(90deg,var(--y),rgba(var(--y-rgb),.25) 55%,transparent);pointer-events:none}

.block-container{position:relative;isolation:isolate}
.block-container::before{content:"";position:absolute;left:-10%;right:-10%;top:0;height:620px;z-index:-1;pointer-events:none;
  background:radial-gradient(55% 70% at 20% 0,rgba(var(--y-rgb),.09),transparent 70%),
             radial-gradient(40% 60% at 95% 10%,rgba(225,6,0,.06),transparent 70%)}

/* ── hero: the title with a chequered-flag tab ── */
.dod-hero{gap:var(--s-4);margin-bottom:var(--s-4);align-items:center}
.dod-hero h1{font-size:var(--fs-3xl)!important;font-weight:900!important;font-style:italic;text-transform:uppercase;
  letter-spacing:.01em;display:flex;align-items:center;gap:var(--s-3)}
.dod-hero h1::before{content:"";width:22px;height:22px;flex:none;border-radius:4px;background:var(--checker);
  box-shadow:0 0 0 2px rgba(255,255,255,.08);transform:skewX(-12deg)}
.dod-hero p{font-size:var(--fs-s);color:var(--muted)}

/* ── telemetry strip (the cluster) ── */
.dod-cluster{border-radius:var(--r-l)!important;border:1px solid var(--line);box-shadow:var(--e-2);margin-bottom:var(--s-5)!important;
  background:linear-gradient(180deg,rgba(255,255,255,.025),transparent 40%),var(--deep,#0f1218)}
.dod-cell{padding:var(--s-3) var(--s-4) var(--s-2)!important;position:relative}
.dod-k{font-size:var(--fs-xs)!important;text-transform:uppercase;letter-spacing:.08em;font-weight:600;color:var(--muted)}
.dod-v{font-size:var(--fs-2xl)!important;font-weight:700!important;letter-spacing:-.01em}
.dod-s{font-size:var(--fs-xs)!important}
.dod-xp{padding:var(--s-2) var(--s-4)!important;font-size:var(--fs-xs)!important}
.dod-bar{height:6px!important;border-radius:var(--r-pill)!important}
.dod-bar i{border-radius:var(--r-pill);background:linear-gradient(90deg,rgba(var(--y-rgb),.65),var(--y))!important;
  box-shadow:0 0 12px rgba(var(--y-rgb),.45)}

/* ── cards (every fold): one surface, a lit top edge, a clear header ── */
[data-testid=stExpander] details{border-radius:var(--r-l)!important;border:1px solid var(--line)!important;
  box-shadow:var(--e-1);transition:box-shadow var(--t-mid) var(--ease),border-color var(--t-mid) var(--ease)}
[data-testid=stExpander] details[open]{box-shadow:var(--e-2)}
[data-testid=stExpander] summary{padding:var(--s-3) var(--s-4)!important;min-height:52px}
[data-testid=stExpander] summary p{font-size:var(--fs-m)}
[class*="st-key-card_"] [data-testid=stExpander] summary p strong{font-family:var(--f-display);font-weight:700;
  font-size:var(--fs-l)!important;letter-spacing:.01em}
[data-testid=stExpanderDetails]{padding:var(--s-3) var(--s-4) var(--s-4)!important}
[data-testid=stExpander] summary{background:linear-gradient(180deg,rgba(255,255,255,.035),transparent)}
.st-key-card_live_card > [data-testid=stExpander] > details{border-left:1px solid var(--line)!important;position:relative;
  box-shadow:var(--e-3)!important;background:linear-gradient(180deg,rgba(var(--y-rgb),.07),transparent 120px),var(--card,#12151c)!important}
.st-key-card_live_card > [data-testid=stExpander] > details::before{content:"";position:absolute;left:0;right:0;top:0;height:3px;
  border-radius:var(--r-l) var(--r-l) 0 0;background:var(--stripe);opacity:.9}

/* ── qualifying: the countdown header and its meter ── */
.dod-mh{margin:var(--s-1) 0 var(--s-3)!important;align-items:flex-end}
.dod-mt{font-size:var(--fs-2xl)!important;font-weight:900!important;font-style:italic;text-transform:uppercase;letter-spacing:.01em}
.dod-mb{font-size:var(--fs-s)!important;font-weight:600}
.dod-pills{gap:var(--s-2)!important;margin-bottom:var(--s-4)!important}
.dod-pills span{font-size:var(--fs-xs)!important;padding:var(--s-1) var(--s-3)!important;border-color:var(--hair-2)!important;
  background:rgba(255,255,255,.03)!important}
.dod-seg{gap:var(--s-1)!important}.dod-seg i{height:6px!important;border-radius:var(--r-pill)!important}
.dod-seg i.ok{box-shadow:0 0 10px rgba(var(--y-rgb),.5)}
.dod-step{font-size:var(--fs-m)!important;margin:var(--s-2) 0 var(--s-2)!important;gap:var(--s-2)!important}
.dod-step b{width:24px!important;height:24px!important;font-size:var(--fs-xs)!important;font-family:var(--f-display);font-weight:900}
.dod-meter{font-size:var(--fs-s)!important;padding:var(--s-2) var(--s-3)!important;border-radius:var(--r-m)!important}

/* ⚡ Quick start: the hero of the morning. No box inside the box: a lit rail, five start lights, a big pick */
[class*="st-key-q_express"]{position:relative;border:none!important;border-radius:var(--r-m)!important;
  padding:var(--s-4) var(--s-4) var(--s-4) var(--s-5)!important;margin:var(--s-2) 0 var(--s-3);box-shadow:none!important;
  background:linear-gradient(100deg,rgba(var(--y-rgb),.10),rgba(var(--y-rgb),.02) 60%,transparent)!important;overflow:hidden}
[class*="st-key-q_express"]::after{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--y);
  box-shadow:0 0 14px rgba(var(--y-rgb),.6)}
[class*="st-key-q_express"]::before{content:"";position:absolute;right:var(--s-4);top:var(--s-4);width:78px;height:14px;
  background:radial-gradient(circle at 7px 7px,#e10600 5px,transparent 5.5px) 0 0/16px 14px repeat-x;
  filter:drop-shadow(0 0 6px rgba(225,6,0,.7));opacity:.9}
.dod-qx-k{font-family:var(--f-body);font-size:var(--fs-xs);font-weight:600;text-transform:uppercase;letter-spacing:.12em;
  color:var(--y);padding-right:96px}
.dod-qx-k span{color:var(--cap);text-transform:none;letter-spacing:0;font-weight:400}
.dod-qx-t{font-family:var(--f-display);font-size:var(--fs-2xl);font-weight:800;line-height:1.1;margin:var(--s-2) 0 var(--s-1);
  color:var(--ink);letter-spacing:-.005em}
.dod-qx-t b{color:var(--y);font-weight:900}.dod-qx-t span{font-size:var(--fs-s);color:var(--cap);font-weight:400}
.dod-qx-why{font-size:var(--fs-s);color:var(--cap);margin-bottom:var(--s-3)}
@media (prefers-reduced-motion:no-preference){
  [class*="st-key-q_express"]::before{animation:dodLights 2.4s steps(1) 1 both}}
@keyframes dodLights{0%{clip-path:inset(0 100% 0 0)}20%{clip-path:inset(0 80% 0 0)}40%{clip-path:inset(0 60% 0 0)}
  60%{clip-path:inset(0 40% 0 0)}80%{clip-path:inset(0 20% 0 0)}100%{clip-path:inset(0 0 0 0)}}
@media (max-width:640px){.dod-qx-t{font-size:var(--fs-xl)}}

/* the build-your-own block sits flat under the pick, split by a hairline (no card inside the card) */
[class*="st-key-q_block"]{border:none!important;background:transparent!important;box-shadow:none!important;border-radius:0!important;
  padding:var(--s-4) 0 0!important;border-top:1px solid var(--hair-2)!important}
.dod-step{font-family:var(--f-display);font-weight:700!important;font-size:var(--fs-l)!important}
.dod-step span{font-family:var(--f-body);font-size:var(--fs-s);letter-spacing:0}

/* a fold inside a card is a row, not another card */
[data-testid=stExpanderDetails] [data-testid=stExpander] details{border:none!important;border-top:1px solid var(--hair-2)!important;
  border-radius:0!important;box-shadow:none!important;background:transparent!important}
[data-testid=stExpanderDetails] [data-testid=stExpander] summary{background:none;padding-left:0!important;min-height:44px}
[data-testid=stExpanderDetails] [data-testid=stExpanderDetails]{padding-left:0!important;padding-right:0!important}

/* card headers: strong display type, the count quiet */
[data-testid=stExpander] summary [data-testid=stIconMaterial]{color:var(--y);font-size:1.35em!important;opacity:.95}
[class*="st-key-card_"] > [data-testid=stExpander] > details > summary p{color:var(--cap)}
[class*="st-key-card_"] > [data-testid=stExpander] > details > summary p strong{color:var(--ink);font-weight:800!important;
  font-size:var(--fs-xl)!important;letter-spacing:.015em}
.dod-mt{font-size:var(--fs-3xl)!important}

/* the right column: calmer. Flat cards, quiet headers, the announcer as a rail, not an alarm box */
@media (min-width:641px){
  .st-key-today_grid [data-testid=stColumn]:last-child [data-testid=stExpander] details{box-shadow:none!important;
    background:rgba(255,255,255,.015)!important;border-color:var(--hair-2)!important}
  .st-key-today_grid [data-testid=stColumn]:last-child [data-testid=stExpander] summary{background:none}
  .st-key-today_grid [data-testid=stColumn]:last-child [class*="st-key-card_"] > [data-testid=stExpander] > details > summary p strong{
    font-size:var(--fs-l)!important}
}
.dod-cast{border:none!important;border-left:3px solid var(--hair-2)!important;border-radius:0 var(--r-s) var(--r-s) 0!important;
  background:rgba(255,255,255,.025)!important;padding:var(--s-2) var(--s-3)!important}
.dod-cast.live{border-left-color:#e10600!important;background:linear-gradient(90deg,rgba(225,6,0,.10),transparent 80%)!important}
.dod-cast.won{border-left-color:var(--t,#2ec4b6)!important}

/* inline Material Symbols in HTML */
.dod-ms{font-family:'Material Symbols Rounded';font-style:normal;font-weight:400;font-size:1.15em;line-height:1;
  vertical-align:-.2em;display:inline-block;letter-spacing:normal;text-transform:none;white-space:nowrap;
  font-feature-settings:'liga';-webkit-font-feature-settings:'liga';opacity:.9}

/* ── mission rows and the next-up banner ── */
.dod-mrow{border-radius:var(--r-m)!important;padding:var(--s-3) var(--s-4)!important;margin-bottom:var(--s-2)!important;
  background:rgba(255,255,255,.02);border-color:var(--hair-2)!important;font-size:var(--fs-m)}
.dod-mrow .m{font-size:var(--fs-s)!important}
.dod-start{border-radius:var(--r-m)!important;padding:var(--s-3) var(--s-4)!important;margin:var(--s-1) 0 var(--s-3)!important;
  font-size:var(--fs-m);background:linear-gradient(90deg,rgba(var(--y-rgb),.12),transparent 70%)!important}
.dod-start span{font-size:var(--fs-s)!important;color:var(--ink-2)!important}
.dod-next{border-radius:var(--r-l)!important;padding:var(--s-4) var(--s-5)!important;box-shadow:var(--e-2)}
.dod-next .k{font-size:var(--fs-xs)!important;letter-spacing:.1em!important}
.dod-next .t{font-size:var(--fs-2xl)!important;font-weight:700!important}
.dod-next .m{font-size:var(--fs-s)!important}
.dod-sec{font-size:var(--fs-l)!important;margin-bottom:var(--s-2)!important}
.dod-sec span{font-size:var(--fs-s)!important}

/* ── buttons: 44 px targets, a lit primary, quiet secondaries ── */
[data-testid^=stBaseButton]{min-height:44px;border-radius:var(--r-m)!important;font-family:var(--f-body);font-weight:600;
  font-size:var(--fs-s);letter-spacing:.005em;
  transition:transform var(--t-fast) var(--ease),filter var(--t-fast) var(--ease),background-color var(--t-mid) var(--ease),
             box-shadow var(--t-mid) var(--ease)!important}
[data-testid^=stBaseButton-primary]{box-shadow:inset 0 1px 0 rgba(255,255,255,.35),0 6px 16px -6px rgba(var(--y-rgb),.65)!important;
  background-image:linear-gradient(180deg,rgba(255,255,255,.18),rgba(255,255,255,0) 55%)!important}
[data-testid^=stBaseButton-primary]:hover{box-shadow:inset 0 1px 0 rgba(255,255,255,.4),0 10px 22px -8px rgba(var(--y-rgb),.8)!important}
[data-testid^=stBaseButton-secondary]{box-shadow:var(--e-1)}
[data-testid^=stBaseButton-secondary]:hover{border-color:rgba(var(--y-rgb),.55)!important}
[data-testid^=stBaseButton-tertiary]{min-height:36px}
[data-testid^=stBaseButton]:focus-visible{outline:2px solid var(--y)!important;outline-offset:2px}
[data-testid^=stBaseButton] [data-testid=stIconMaterial]{font-size:1.15em;margin-right:2px}

/* ── tabs: a pit board on desktop (the phone keeps its bottom bar), the active tab lit ── */
@media (min-width:641px){
  .st-key-nav > div > [role=tablist]{gap:var(--s-1)!important;padding:var(--s-1)!important;border:1px solid var(--line)!important;
    border-radius:var(--r-m);background:linear-gradient(180deg,rgba(255,255,255,.03),transparent),var(--deep,#0f1218);
    box-shadow:var(--e-1);margin-bottom:var(--s-4)!important}
  .st-key-nav > div > [role=tablist] [role=tab]{border-radius:var(--r-s);padding:var(--s-2) var(--s-3)!important;min-height:40px;
    transition:background-color var(--t-mid) var(--ease),color var(--t-mid) var(--ease)}
  .st-key-nav > div > [role=tablist] [role=tab] p{font-family:var(--f-display);font-size:var(--fs-s)!important;font-weight:700!important;
    text-transform:uppercase;letter-spacing:.06em}
  .st-key-nav > div > [role=tablist] [role=tab]:hover{background:rgba(255,255,255,.04)}
  .st-key-nav > div > [role=tablist] [role=tab][aria-selected=true]{background:rgba(var(--y-rgb),.14);
    box-shadow:inset 0 -2px 0 var(--y)}
  .st-key-nav > div > [role=tablist] .react-aria-SelectionIndicator{display:none!important}
}

/* ── fields: labels above, calm surfaces, a lit focus ── */
[data-baseweb=input],[data-baseweb=textarea],[data-baseweb=select]>div,[data-testid=stNumberInputContainer]{
  border-radius:var(--r-m)!important;min-height:44px;transition:border-color var(--t-fast) var(--ease),box-shadow var(--t-fast) var(--ease)}
[data-baseweb=input]:focus-within,[data-baseweb=textarea]:focus-within,[data-baseweb=select]>div:focus-within{
  border-color:var(--y)!important;box-shadow:0 0 0 3px rgba(var(--y-rgb),.18)!important}
[data-testid=stWidgetLabel] p{font-size:var(--fs-s)!important;font-weight:600;color:var(--ink-2)}
[data-testid=stButtonGroup] button{min-height:40px;border-radius:var(--r-pill)!important}
[data-testid=stButtonGroup] button p{font-size:var(--fs-s)}

/* ── popovers and menus: lifted ── */
[data-baseweb=popover]>div{border-radius:var(--r-m)!important;box-shadow:var(--e-3)!important;border:1px solid var(--line)}

/* ── alerts and toasts ── */
[data-testid=stAlert]{border-radius:var(--r-m)!important}
[data-testid=stToast]{border-radius:var(--r-m)!important;box-shadow:var(--e-3)!important;border:1px solid var(--line)}

/* ── phone tab bar: all nine fit, icon over a short label ── */
@media (max-width:640px){
  .st-key-nav > div > [role=tablist]{justify-content:space-between!important;gap:0!important;padding:4px 2px calc(4px + env(safe-area-inset-bottom))!important;
    background:rgba(10,10,12,.92)!important;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-top:1px solid var(--hair-2)}
  .st-key-nav > div > [role=tablist] [role=tab]{flex:1 1 0!important;min-width:0!important;height:52px!important;padding:0 1px!important;
    border-radius:var(--r-s)!important}
  .st-key-nav > div > [role=tablist] [role=tab] p{display:flex;flex-direction:column;align-items:center;gap:1px;
    font-size:10px!important;font-weight:600;letter-spacing:0;line-height:1.1;max-width:100%;overflow:hidden}
  .st-key-nav > div > [role=tablist] [role=tab] p [role=img]{font-size:22px!important;vertical-align:0!important}
  .st-key-nav > div > [role=tablist] [role=tab][aria-selected=true] p{color:var(--y)}
}

/* ── phone: thumb-sized everything ── */
@media (max-width:640px){
  .dod-hero h1{font-size:var(--fs-2xl)!important}
  .dod-v{font-size:var(--fs-xl)!important}
  .dod-mt{font-size:var(--fs-xl)!important}
  .dod-next .t{font-size:var(--fs-xl)!important}
  [data-baseweb=tab] p{font-size:var(--fs-s)!important}
}
@media (prefers-reduced-motion:reduce){
  [data-testid^=stBaseButton],[data-testid=stExpander] details,[data-baseweb=tab]{transition:none!important}
}
"""


# Emoji that open a label → the Material Symbol that replaces it on screen (the stored text keeps its emoji).
EMOJI_ICON = {
    "🏁": "sports_score", "✅": "task_alt", "📚": "local_library", "🎯": "track_changes", "📒": "menu_book",
    "🔧": "build", "🏎️": "sports_motorsports", "🎰": "casino", "⚙️": "settings", "📋": "list_alt", "➕": "add_circle",
    "🧑‍🔧": "engineering", "🗺️": "flag", "🔎": "search", "🎨": "palette", "🩹": "healing", "🧾": "receipt_long",
    "🚨": "emergency", "🕘": "schedule", "🔁": "repeat", "📥": "inbox", "📝": "edit_note", "📜": "history",
    "📖": "auto_stories", "📓": "book_5", "💰": "payments", "💬": "forum", "🏢": "apartment", "🏆": "emoji_events",
    "⭐": "star", "☀️": "wb_sunny", "⏱️": "timer", "⏰": "alarm", "🚦": "traffic", "📍": "location_on", "👥": "groups",
    "🧑‍✈️": "groups", "💀": "skull", "🔔": "notifications", "✏️": "edit", "📌": "push_pin", "🛡️": "shield",
    "📨": "mail", "🧠": "psychology", "📄": "description", "📊": "monitoring", "💪": "fitness_center",
    "🧺": "local_laundry_service", "⛽": "local_gas_station", "🗓️": "calendar_month", "📦": "inventory_2",
    "👑": "workspace_premium", "🎲": "casino", "🃏": "playing_cards", "🔥": "local_fire_department",
}
_BY_LEN = sorted(EMOJI_ICON, key=len, reverse=True)


def split_icon(label: str) -> tuple[str, str | None]:
    """'📋 **Open tasks**' → ('**Open tasks**', ':material/list_alt:'). Labels with no mapped lead emoji pass through."""
    for e in _BY_LEN:
        for lead in (e, e.replace("\ufe0f", "")):
            if lead and label.startswith(lead + " "):
                return label[len(lead) + 1:], f":material/{EMOJI_ICON[e]}:"
    return label, None


def icon_label(label: str) -> str:
    """For pills, tabs and buttons: the lead emoji becomes a Material icon in the label itself."""
    rest, icon = split_icon(str(label))
    return f"{icon} {rest}" if icon else str(label)


def ms(name: str) -> str:
    """A Material Symbol inside HTML (the font Streamlit already loads for :material: icons)."""
    return f"<i class='dod-ms' aria-hidden='true'>{name}</i>"


def css(more: str = "") -> str:
    """more: component CSS that lives next to its drawing code (vessels.py)."""
    return f"<style>@import url('{FONTS}');{TOKENS}{COMPONENTS}{more}</style>"
