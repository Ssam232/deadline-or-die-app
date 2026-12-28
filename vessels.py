"""
🥤 How a daily's day looks: a cup that fills for water, a ring that closes for everything else.

Plain SVG for st.markdown, no Streamlit imports. Motion follows the Design Elements doc: transform and opacity only, one
short move from the last level to the new one, nothing loops, and with reduced motion on the end state shows at once
(the CSS is in CSS below, injected with the design system).
"""
from __future__ import annotations

import math
import re

WATER_RX = re.compile(r"\b(water|hydrat\w*|drink|drinks)\b|💧|🚰|🥤", re.I)
_TICK = "<path class='dlv-tick' d='{d}' pathLength='1'/>"


def is_water(h: dict) -> bool:
    return bool(WATER_RX.search(h.get("name") or ""))


def _frac(n: int, target: int) -> float:
    return max(0.0, min(1.0, n / max(1, target)))


def cup(uid: str, n: int, target: int, was: int | None = None) -> str:
    """A glass, filled n/target of the way. `was`: the count it was last drawn with, so the water rises from there."""
    top, bottom = 8.0, 57.0                       # the water line when full, and the glass floor
    y = lambda k: bottom - (bottom - top) * _frac(k, target)  # noqa: E731
    lvl, old = y(n), y(n if was is None else was)
    done = n >= target
    marks = "".join(f"<path d='M{47.2 - (y(k) - 4) * .105:.1f} {y(k):.1f}h-4'/>" for k in range(1, target)) if 1 < target <= 12 else ""
    wave = "M-4 0q6-3 12 0t12 0t12 0t12 0t12 0V64H-4z"
    label = f"{n} of {target}"
    return (f"<svg class='dlv{' done' if done else ''}' viewBox='0 0 52 64' role='img' aria-label='{label}'>"
            f"<defs><clipPath id='cup{uid}'><path d='M5.6 5h40.8l-4.9 51.2a4 4 0 0 1-4 3.6H14.5a4 4 0 0 1-4-3.6z'/></clipPath></defs>"
            f"<path class='dlv-glass' d='M4 3h44l-5.3 54a5 5 0 0 1-5 4.5H14.3a5 5 0 0 1-5-4.5z'/>"
            f"<g clip-path='url(#cup{uid})'>"
            + (f"<g class='dlv-water' style='--a:{old:.1f}px;--b:{lvl:.1f}px'><path class='w2' d='{wave}' transform='translate(-6 -1.6)'/>"
               f"<path class='w1' d='{wave}'/></g>" if n or was else "")
            + f"</g><g class='dlv-marks'>{marks}</g><path class='dlv-shine' d='M11 10l3.6 40'/>"
            + (_TICK.format(d="M17 34l6.5 6.5L36 27") if done else f"<text x='26' y='39'>{n}</text>") + "</svg>")


def ring(uid: str, n: int, target: int, was: int | None = None) -> str:
    """A circle that closes as the day's count comes in, split into one arc per time (up to 12)."""
    r, c = 25.0, 2 * math.pi * 25.0
    done, old = n >= target, n if was is None else was
    if 1 < target <= 12:
        gap = 5.0
        seg = c / target - gap
        arcs = ""
        for k in range(target):
            on = k < n
            new = on and k >= old
            arcs += (f"<circle class='{'on' if on else 'off'}{' new' if new else ''}' cx='32' cy='32' r='{r}' "
                     f"stroke-dasharray='{seg:.2f} {c - seg:.2f}' stroke-dashoffset='{-(k * c / target + gap / 2):.2f}'/>")
    else:
        f = _frac(n, target)
        arcs = f"<circle class='off' cx='32' cy='32' r='{r}'/>" + (
            f"<circle class='on{' new' if n > old else ''}' cx='32' cy='32' r='{r}' stroke-dasharray='{c * f:.2f} {c:.2f}'/>" if f else "")
    mid = _TICK.format(d="M22 33l7 7 13.5-14.5") if done else f"<text x='32' y='38.5'>{n}</text>"
    return (f"<svg class='dlv ring{' done' if done else ''}' viewBox='0 0 64 64' role='img' aria-label='{n} of {target}'>"
            f"<g transform='rotate(-90 32 32)'>{arcs}</g>{mid}</svg>")


def draw(h: dict, n: int, was: int | None = None) -> str:
    return (cup if is_water(h) else ring)(re.sub(r"\W", "", str(h["id"])), int(n), int(h["target"]), was)


CSS = """
/* ── dailies: the cup / ring is itself the +1 button ── */
.dlv{display:block;width:52px;height:60px;overflow:visible}
.dlv.ring{height:52px}
.dlv text{font-family:var(--f-display);font-weight:800;font-size:19px;text-anchor:middle;fill:var(--ink);
  font-variant-numeric:tabular-nums;paint-order:stroke;stroke:rgba(10,14,20,.55);stroke-width:3px;stroke-linejoin:round}
.dlv-glass{fill:rgba(255,255,255,.035);stroke:#8fa6bd;stroke-width:2;stroke-linejoin:round}
.dlv-water .w1{fill:#2f8fe0}.dlv-water .w2{fill:#7cc4ff;opacity:.55}
.dlv-water{transform:translateY(var(--b))}
.dlv-marks path{stroke:#c9d8e6;stroke-width:1.4;stroke-linecap:round;opacity:.5}
.dlv-shine{stroke:#fff;stroke-width:2;stroke-linecap:round;opacity:.2;fill:none}
.dlv.ring circle{fill:none;stroke-width:7}
.dlv.ring .off{stroke:rgba(255,255,255,.13)}.dlv.ring .on{stroke:var(--y)}
.dlv.done.ring .on{stroke:var(--t,#2ec4b6)}
.dlv-tick{fill:none;stroke:#fff;stroke-width:5;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1}
.dlv.ring .dlv-tick{stroke:var(--t,#2ec4b6)}
@media (prefers-reduced-motion:no-preference){
  .dlv-water{animation:dlvRise 420ms var(--ease) both}
  .dlv.ring .new{animation:dlvIn 240ms var(--ease) both}
}
@keyframes dlvRise{from{transform:translateY(var(--a))}to{transform:translateY(var(--b))}}
@keyframes dlvIn{from{opacity:0}to{opacity:1}}

[class*="st-key-dlrow_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important;gap:var(--s-2)!important}
[class*="st-key-dlrow_"] [data-testid="stColumn"]{min-width:0!important}
[class*="st-key-dlrow_"] [data-testid="stColumn"]:nth-child(1){flex:0 0 52px!important;width:52px!important}
[class*="st-key-dlrow_"] [data-testid="stColumn"]:nth-child(3){flex:0 0 44px!important;width:44px!important}
[class*="st-key-dlrow_"] [data-testid="stColumn"]:nth-child(4){flex:0 0 56px!important;width:56px!important}
[class*="st-key-dlrow_claim_"] [data-testid="stColumn"]:nth-child(4){flex:0 0 92px!important;width:92px!important}
[class*="st-key-dlrow_done_"] [data-testid="stColumn"]:nth-child(4){display:none}
[class*="st-key-dlrow_"] button{min-height:44px;padding-left:var(--s-1)!important;padding-right:var(--s-1)!important}
[class*="st-key-dlrow_"] [data-testid="stPopoverButton"]>div>[aria-hidden="true"]{display:none}
[class*="st-key-dlrow_"]{padding:var(--s-1) 0 var(--s-2)}
/* a narrow column (tablets): the cup is the +1, so its twin steps aside and a claim gets its own line */
[class*="st-key-dlrow_"]{container-type:inline-size;width:100%}
@container (max-width:260px){
  [class*="st-key-dlrow_"]:not([class*="_claim_"]) [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(4){display:none}
  [class*="st-key-dlrow_claim_"] [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important}
  [class*="st-key-dlrow_claim_"] [data-testid="stColumn"]:nth-child(2){flex:1 1 40px!important;width:auto!important}
  [class*="st-key-dlrow_claim_"] [data-testid="stColumn"]:nth-child(4){flex:1 0 100%!important;width:100%!important;margin-top:var(--s-3)}
}
.dlv-n{line-height:1.25;overflow-wrap:anywhere}.dlv-n b{font-weight:600}
.dlv-n small{display:block;color:var(--cap);font-size:var(--fs-s);font-variant-numeric:tabular-nums;margin-top:2px}
[class*="st-key-dlvs_"]{position:relative!important;width:52px}
[class*="st-key-dl_cup_"]{position:absolute!important;inset:0;width:100%!important;margin:0}
[class*="st-key-dl_cup_"] button{position:absolute!important;inset:0;width:100%!important;height:100%!important;margin:0;
  opacity:0;cursor:pointer}
[class*="st-key-dlvs_"]:has(button:focus-visible){outline:2px solid var(--y);outline-offset:3px;border-radius:var(--r-s)}
[class*="st-key-dlvs_"] svg{transition:transform var(--t-fast) var(--ease)}
[class*="st-key-dlvs_"]:has(button:active) svg{transform:scale(.94)}
"""
