"""
🏎️ Race replays: a little animated track, a commentary ticker, and an honest "why".
Pure functions — the app runs the race, this turns it into a replay + narration + explanation.
"""
from __future__ import annotations

import html
import json
import random

TRACK_SHAPES = {
    "Parking Lot Sprint": "M60,40 L260,40 A55,55 0 0 1 260,150 L60,150 A55,55 0 0 1 60,40 Z",
    "Bow River Circuit": "M40,95 C40,30 120,25 160,55 C200,85 230,20 280,45 C320,65 300,150 250,155 "
                         "C190,160 170,120 120,150 C70,180 40,150 40,95 Z",
    "Foothills Grand Prix": "M30,160 L270,160 C305,160 305,110 270,108 L180,104 C150,102 145,60 175,52 L270,40 "
                            "C302,36 300,12 268,12 L70,14 C25,16 15,70 40,95 C55,112 15,128 30,160 Z",
    "Rockies 6 Hours": "M50,160 C10,120 30,40 90,30 C140,22 150,70 190,60 C240,48 250,20 290,40 C320,60 300,110 "
                       "270,120 C230,135 250,170 200,172 C140,175 90,190 50,160 Z",
    "Thesis Defense Ring": "M40,40 L150,40 L170,70 L280,60 C305,58 305,100 280,110 L220,120 L240,160 L60,165 "
                           "C30,165 25,130 45,120 L90,100 L40,80 Z",
    "Prairie 12 Hours": "M30,150 L230,150 C300,150 300,96 250,90 L200,84 C170,80 175,46 205,40 L280,30 "
                        "C300,28 300,12 280,12 L60,14 C20,16 14,60 36,80 L70,108 C82,120 20,118 30,150 Z",
    "Kananaskis Night Stage": "M30,120 C30,60 70,30 120,40 L170,50 C200,56 210,30 240,24 C290,14 306,60 280,84 "
                              "L240,118 C222,134 260,150 250,166 C238,184 180,170 150,160 L80,150 C50,146 30,140 30,120 Z",
    "Icefields Endurance": "M40,170 L280,170 C306,170 306,130 280,128 L120,120 C96,118 96,96 120,94 L280,86 "
                           "C306,84 306,40 280,38 L220,36 C190,34 200,12 170,12 L60,14 C24,16 16,60 34,80 "
                           "C50,98 16,110 20,140 C22,160 28,170 40,170 Z",
}
# The top track changes layout every season (seasons.py); same name, new corners to learn.
TOP_TRACK = "Defense Day 24"
TOP_LAYOUTS = [
    ("Grand Circuit", "M40,160 L250,160 C300,160 305,120 270,112 L200,98 C170,92 180,60 210,56 L270,50 "
                      "C305,46 300,14 266,14 L120,16 C80,18 90,52 60,60 C30,68 20,100 30,130 C34,146 30,156 40,160 Z"),
    ("Esses Layout", "M30,100 C30,40 80,20 130,40 C160,52 170,20 210,22 C260,24 300,40 296,80 C292,110 250,104 236,126 "
                     "C222,150 270,170 220,172 L90,172 C50,172 60,140 46,128 C34,118 30,112 30,100 Z"),
    ("Night Configuration", "M50,30 L270,30 C300,30 300,70 270,72 L150,80 C130,82 130,104 150,106 L270,114 "
                            "C302,116 300,170 266,170 L60,170 C26,170 20,130 40,118 L80,96 C96,86 30,84 28,56 "
                            "C26,40 34,30 50,30 Z"),
]
SEASON = 1  # set by the app each run


def layout_name(track: str) -> str:
    return TOP_LAYOUTS[(SEASON - 1) % len(TOP_LAYOUTS)][0] if track == TOP_TRACK else ""

# What each track rewards (parts get a 30% bonus there) — and how to say it.
TRACK_CHARACTER = {
    "Parking Lot Sprint": (["tires", "brakes", "weight"], "tight, twisty and all about braking and grip"),
    "Bow River Circuit": (["aero", "tires"], "fast and flowing — grip and downforce through the sweepers"),
    "Foothills Grand Prix": (["engine", "turbo"], "long straights — straight-line speed wins it"),
    "Rockies 6 Hours": (["brakes", "weight", "engine"], "an endurance race — brakes that survive the heat and a light car"),
    "Thesis Defense Ring": (["engine", "aero", "tires"], "brutal everywhere — power, downforce and grip"),
    "Prairie 12 Hours": (["turbo", "engine", "weight"], "endless prairie straights and a twelve-hour night — power that lasts"),
    "Defense Day 24": (["aero", "brakes", "tires"], "twenty-four hours against the best — downforce, brakes and tyres that survive"),
    "Kananaskis Night Stage": (["tires", "brakes", "aero"], "a mountain road in the dark — grip, brakes and nerve"),
    "Icefields Endurance": (["engine", "weight", "turbo"], "glacier straights at altitude — power that doesn't fade"),
}
RIVAL_COLORS = ["#4cc9f0", "#f72585", "#90be6d", "#f9c74f", "#b5179e", "#577590", "#f3722c"]
PASS_PHRASES = ["late on the brakes into the hairpin", "around the outside of turn 3", "with a better exit onto the straight",
                "in the slipstream down the back straight", "after a lock-up ahead", "through the fast chicane"]
LOSE_PHRASES = ["on the brakes into turn 1", "with more traction out of the hairpin", "using the slipstream",
                "after you ran wide", "around the outside — bold", "with a better run through the esses"]


def narrate(history: list[list[float]], names: list[str], you_idx: int, laps: int, track: str,
            dnf_tick: int | None, rng: random.Random, ticks: int | None = None,
            fin: list | None = None) -> list[tuple[int, str]]:
    """ticks = the scheduled race length (the leader crosses the line on its last tick); the history may run a little
    longer while the rest of the field comes home. fin = when each car crossed (None = didn't)."""
    total = len(history)
    ticks = ticks or total
    fin = fin or [None] * len(names)
    per_lap = max(1, ticks // laps)
    out = [(0, f"🚦 Lights out at {track}! {len(names)} cars, {laps} laps.")]

    def order(i):  # by distance; cars already home keep the order they crossed in
        return sorted(range(len(names)), key=lambda k: (-history[i][k], fin[k] if fin[k] is not None else 1e9))

    first = order(0)
    p = first.index(you_idx) + 1
    out.append((1, f"Great launch — P{p} into turn 1!" if p <= 2 else f"Bogged the start — P{p} after turn 1."))
    prev, prev_leader, lines, flag, home = first, first[0], [], None, []
    for i in range(1, total):
        if dnf_tick is not None and i == dnf_tick:
            out.append((i, f"💥 Lap {i // per_lap + 1}: smoke pouring from your car — it's over."))
            break
        cur = order(i)
        lap = min(laps, i // per_lap + 1)
        if i == ticks - 1:
            w = "YOU" if cur[0] == you_idx else names[cur[0]]
            flag = (i, f"🏁 {w} take{'s' if w != 'YOU' else ''} the checkered flag!")
        if i >= ticks:  # the winner's home: the rest are racing to the line
            if fin[you_idx] is not None and i - 1 < fin[you_idx] <= i and cur[0] != you_idx:
                home.append((i, f"🏁 You cross the line P{cur.index(you_idx) + 1}."))
            prev = cur
            continue
        if cur[0] != prev_leader:
            who = "YOU take" if cur[0] == you_idx else f"{names[cur[0]]} takes"
            lines.append((i, f"Lap {lap}: {who} the lead!"))
            prev_leader = cur[0]
        a, b = prev.index(you_idx), cur.index(you_idx)
        if b < a:
            lines.append((i, f"Lap {lap}: you get past {names[cur[b + 1]]} {rng.choice(PASS_PHRASES)}."))
        elif b > a:
            lines.append((i, f"Lap {lap}: {names[cur[b - 1]]} gets by you {rng.choice(LOSE_PHRASES)}."))
        if i == ticks - per_lap:
            lines.append((i, "🏁 Final lap!"))
        prev = cur
    if len(lines) > 9:
        keep = sorted(rng.sample(range(len(lines)), 9))
        lines = [lines[k] for k in keep]
    out += lines
    if flag:
        out.append(flag)
    out += home
    return out


def explain(pos: int | str, gap: float, track: str, cond: int, heat: int, eff: dict, cap: int,
            parts_info: dict, installed, next_up) -> str:
    focus, vibe = TRACK_CHARACTER.get(track, ([], ""))
    lines = []
    if pos == "DNF":
        lines.append("**Why you DNF'd:** your car was below 40% condition — damaged cars break. Repair in the Garage first.")
    elif pos == 1:
        lines.append(f"**Why you won:** {track} is {vibe}, and your car had the pace.")
    else:
        lines.append(f"**Why P{pos}:** {track} is {vibe}. You were **{gap:.1f}s** off the win.")
    if cond < 90:
        lines.append(f"- 🔧 Condition {cond}% cost you ~{round((1 - (0.55 + 0.45 * cond / 100)) * 100)}% pace.")
    if heat:
        lines.append(f"- 🌡️ Rival heat {heat} (from missed deadlines) gave every rival +{3 * heat} pace.")
    upgradable = [k for k in focus if eff.get(k, 0) < (cap.get(k, 0) if isinstance(cap, dict) else cap)]
    if upgradable:
        k = min(upgradable, key=lambda x: eff.get(x, 0))
        label, icon = parts_info[k][0], parts_info[k][1]
        nxt = next_up(k, eff.get(k, 0))
        lines.append(f"- {icon} This track rewards **{label}** — yours: *{installed(k, eff.get(k, 0))}*."
                     + (f" Next: **{nxt[0]}**." if nxt else ""))
    elif focus:
        lines.append("- 🏢 Your chassis is maxed for what this track rewards — time to move up to a faster car.")
    if pos not in (1, "DNF") and gap < 1.0:
        lines.append("- 🎲 Under a second — that one came down to luck. Run it back.")
    return "\n".join(lines)


def replay_html(track: str, history: list[list[float]], names: list[str], colors: list[str], you_idx: int,
                laps: int, ticker: list[tuple[int, str]], dnf_tick: int | None, seconds: float = 10,
                start_ms: int | None = None, fin: list | None = None, sched: int | None = None,
                cars: list[str] | None = None, down: list[int] | None = None) -> str:
    """The race plays against the wall clock from `start_ms`, so a page refresh resumes it (or shows the finish)
    instead of starting over."""
    finish = max(max(row) for row in history) or 1
    data = {"h": [[round(d / finish, 4) for d in row] for row in history], "names": names, "colors": colors,
            "you": you_idx, "laps": laps, "ticker": ticker, "dnf": dnf_tick, "ms": int(seconds * 1000),
            "fin": fin or [None] * len(names), "down": down or [0] * len(names), "sched": (sched or len(history)) - 1, "cars": cars or [""] * len(names),
            "start": int(start_ms) if start_ms else None, "srv": int(__import__("time").time() // 60 * 60000)}
    path = (TOP_LAYOUTS[(SEASON - 1) % len(TOP_LAYOUTS)][1] if track == TOP_TRACK
            else TRACK_SHAPES.get(track, TRACK_SHAPES["Parking Lot Sprint"]))
    return f"""<div style="font-family:system-ui,sans-serif;color:#eee;background:#0d0f14;border-radius:12px;padding:8px">
<div style="display:flex;gap:8px;align-items:flex-start;flex-wrap:wrap">
<svg id="trk" viewBox="0 0 320 190" style="flex:1 1 260px;max-width:420px">
  <path d="{path}" fill="none" stroke="#2b2e36" stroke-width="16" stroke-linejoin="round"/>
  <path id="line" d="{path}" fill="none" stroke="#555a66" stroke-width="1.2" stroke-dasharray="4 5"/>
  <g id="sf"></g>
  <g id="cars"></g>
  <g font-family="system-ui,sans-serif" paint-order="stroke" stroke="#0d0f14" stroke-width="4" stroke-linejoin="round">
    <text id="hudlap" x="314" y="20" text-anchor="end" font-size="17" font-weight="800" fill="#f2efe8">LAP 1/{laps}</text>
    <text id="hudpos" x="314" y="35" text-anchor="end" font-size="10.5" font-weight="700" fill="#f5c518"></text>
  </g>
</svg>
<div style="flex:1 1 170px;min-width:150px;font-size:12px">
  <div id="lap" style="font-weight:700;margin-bottom:4px">LAP 1/{laps}</div><ol id="board" style="margin:0;padding-left:18px"></ol>
</div></div>
<div id="tick" style="font-size:12.5px;line-height:1.45;margin-top:6px;max-height:120px;overflow:auto"></div>
<a id="again" href="#" style="display:none;font-size:12px;color:#8b909c;margin-top:4px">↻ Watch again</a></div>
<script>
const D={json.dumps(data)};
const line=document.getElementById('line'),L=line.getTotalLength(),g=document.getElementById('cars');
const ns='http://www.w3.org/2000/svg',dots=[];
D.names.forEach((n,i)=>{{const c=document.createElementNS(ns,'circle');c.setAttribute('r',i===D.you?6:4.2);
c.setAttribute('fill',D.colors[i]);c.setAttribute('stroke',i===D.you?'#fff':'#111');c.setAttribute('stroke-width',i===D.you?2:1);
g.appendChild(c);dots.push(c);}});
// chequered start/finish line across the track where the lap counter ticks over
(function(){{const a=line.getPointAtLength(0),b=line.getPointAtLength(1),ang=Math.atan2(b.y-a.y,b.x-a.x)*180/Math.PI;
 const sf=document.getElementById('sf');sf.setAttribute('transform','translate('+a.x+','+a.y+') rotate('+ang+')');
 const bd=document.createElementNS(ns,'rect');bd.setAttribute('x',-5.5);bd.setAttribute('y',-10);bd.setAttribute('width',11);
 bd.setAttribute('height',20);bd.setAttribute('fill','#f2efe8');bd.setAttribute('rx',1);sf.appendChild(bd);
 for(let r=-3;r<3;r++)for(let c=0;c<3;c++){{const q=document.createElementNS(ns,'rect');q.setAttribute('x',-4.5+c*3);
  q.setAttribute('y',r*3);q.setAttribute('width',3);q.setAttribute('height',3);
  q.setAttribute('fill',(r+c)%2?'#f2efe8':'#111318');sf.appendChild(q);}}
 const lb=document.createElementNS(ns,'text');lb.setAttribute('x',0);lb.setAttribute('y',-14);lb.setAttribute('font-size','8');
 lb.setAttribute('font-weight','800');lb.setAttribute('fill','#f2efe8');lb.setAttribute('paint-order','stroke');
 lb.setAttribute('stroke','#0e1117');lb.setAttribute('stroke-width','3');lb.setAttribute('text-anchor','middle');
 lb.setAttribute('transform','rotate('+(-ang)+')');lb.textContent='🏁 FINISH';sf.appendChild(lb);}})();
const T=D.h.length-1;let shown=0;const tk=document.getElementById('tick');
function frame(t){{const f=Math.max(0,Math.min(1,(t-st)/D.ms)),x=f*T,i=Math.floor(x),a=x-i,j=Math.min(T,i+1);
 const prog=D.names.map((_,k)=>D.h[i][k]+(D.h[j][k]-D.h[i][k])*a);
 const home=k=>D.fin[k]!==null&&x>=D.fin[k];  // crossed the line
 const ord=prog.map((p,k)=>[home(k)?1-D.down[k]/D.laps:Math.min(p,.99999),k]).sort((u,v)=>v[0]-u[0]||(D.fin[u[1]]??1e9)-(D.fin[v[1]]??1e9));
 ord.forEach(([p,k],r)=>{{  // finished cars park just past the line, in the order they came home
  const pt=line.getPointAtLength(home(k)?(8+r*9)%L:((p*D.laps)%1)*L);dots[k].setAttribute('cx',pt.x);dots[k].setAttribute('cy',pt.y);}});
 if(D.dnf!==null&&i>=D.dnf){{dots[D.you].setAttribute('fill','#555');}}
 document.getElementById('board').innerHTML=ord.map(([p,k])=>`<li style="color:${{D.colors[k]}};font-weight:${{k===D.you?800:400}};margin-bottom:3px">${{home(k)?'🏁 ':''}}${{D.names[k]}}${{home(k)&&D.down[k]?` <span style="color:#8b909c;font-weight:400">+${{D.down[k]}} lap${{D.down[k]>1?'s':''}}</span>`:''}}`+
  (D.cars[k]?`<div style="color:#8b909c;font-weight:400;font-size:10.5px;line-height:1.25">${{D.cars[k]}}</div>`:'')+`</li>`).join('');
 const led=x>=D.sched,out=D.dnf!==null&&i>=D.dnf,me=home(D.you);
 const myPos=ord.findIndex(o=>o[1]===D.you)+1,myLap=Math.min(D.laps,Math.floor(prog[D.you]*D.laps)+1);
 const lapTxt=f>=1?'🏁 FINISH':led?'🏁 Leader home':`LAP ${{Math.min(D.laps,Math.floor(prog[ord[0][1]]*D.laps)+1)}}/${{D.laps}}`;
 document.getElementById('lap').textContent=lapTxt;
 document.getElementById('hudlap').textContent=out?'OUT':me?'🏁 FINISHED':`LAP ${{myLap}}/${{D.laps}}`;
 document.getElementById('hudpos').textContent=out?'YOU: OUT':me?`YOU: P${{myPos}}`:`YOU: P${{myPos}}`+(led?' · racing to the line':'');
 while(shown<D.ticker.length&&D.ticker[shown][0]<=x){{const d=document.createElement('div');d.textContent=D.ticker[shown][1];
  tk.prepend(d);shown++;}}
 if(f<1)requestAnimationFrame(frame);else document.getElementById('again').style.display='inline-block';}}
// wall-clock start: a refresh picks up where the race is, a finished race shows the finish
const OFF=D.srv?(d=>Math.abs(d)>120000?Math.round(d/900000)*900000:0)(D.srv-Date.now()):0;let st=performance.now()-(D.start?Math.max(0,Date.now()+OFF-D.start):0);requestAnimationFrame(frame);
document.getElementById('again').onclick=e=>{{e.preventDefault();tk.innerHTML='';shown=0;
 document.getElementById('again').style.display='none';st=performance.now();requestAnimationFrame(frame);}};
</script>"""


def esc(s: str) -> str:
    return html.escape(s)
