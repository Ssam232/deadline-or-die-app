"""📌 Live timer in the Windows notification panel: the text it shows for each phase of a session (work, the pit in
call, the break, the pit out call, done, paused, flow), and that it replaces itself quietly, pops up only on a phase
change while you're away, presses Pit in only if that's still the call, and clears when the session ends."""
import ast
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="needs node")


def _js(*names):
    """The app's JS constants, read straight from app.py's source (no Streamlit import)."""
    env = {}
    for node in ast.parse(open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            n = node.targets[0].id
            if n in ("TIMER_FACE_JS", "TIMER_CORE_JS", "LIVE_VIEW_JS", "LIVE_JS", "ALERTS_JS"):
                env[n] = eval(compile(ast.Expression(node.value), "app.py", "eval"), {}, env)
    return [env[n] for n in names]


def _node(script):
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


NOW = 1_800_000_000_000
MIN = 60_000


def _state(**kw):
    s = {"S": NOW - 10 * MIN, "PT": 0, "SK": 0, "PA": 0, "W": 25, "B": 5, "T": 50, "WALL": 55, "FL": False,
         "CHK": 0, "ACC": "#f5c518", "title": "GAC Vetting", "GT": True, "PI": 0, "PO": 0, "OFF": 0}
    s.update(kw)
    return s


def _views(states):
    core, view = _js("TIMER_CORE_JS", "LIVE_VIEW_JS")
    return _node(core + view + f"console.log(JSON.stringify({json.dumps(states)}.map(function(s){{return dodLiveView(s,{NOW});}})));")


def test_each_phase_reads_right():
    work, pitin, brk, pitout, done, paused, flow, chk = _views([
        _state(),                                                  # 10 min into a 25+5 x2 session
        _state(S=NOW - 27 * MIN),                                  # stint 1 up 2 min ago, no pit in yet
        _state(S=NOW - 27 * MIN, SK=-2 * MIN, PI=1),               # just pitted in: the 5-min break runs from now
        _state(S=NOW - 33 * MIN, SK=-2 * MIN, PI=1),               # break up 1 min ago, no pit out yet
        _state(S=NOW - 70 * MIN, PI=1, PO=1),                      # past the flag
        _state(PA=NOW - 3 * MIN),                                  # paused 3 min
        _state(FL=True, CHK=25, W=0, B=0, T=240, S=NOW - 12 * MIN),
        _state(FL=True, CHK=25, W=0, B=0, T=240, S=NOW - 26 * MIN),
    ])
    assert work["phase"] == "work" and work["title"].startswith("⏱️ 15 min left · stint 1 of 2")
    assert "GAC Vetting" in work["body"] and "10 of 50 min · pit at" in work["body"] and not work.get("act")
    assert pitin["phase"] == "pitin" and "Box, box" in pitin["title"] and pitin["act"] == "tm_pitin"
    assert "Stint 1 of 2 done, 2 min over" in pitin["body"] and pitin["sticky"]
    assert brk["phase"] == "break" and brk["title"] == "🔧 Break · 5 min left" and brk["body"].startswith("Pit out at ")
    assert pitout["phase"] == "pitout" and pitout["act"] == "tm_pitout" and "start stint 2 of 2" in pitout["body"]
    assert done["phase"] == "done" and done["sticky"] and not done.get("act")
    assert paused["phase"] == "pause" and paused["title"] == "🟡 Paused · 3 min" and not paused.get("loud")
    assert flow["phase"] == "flow" and flow["title"] == "🌊 Flow · 12 min in"
    assert chk["phase"] == "chk" and chk["sticky"]


def test_last_stint_counts_down_to_the_flag():
    (v,) = _views([_state(S=NOW - 40 * MIN, SK=-2 * MIN, PI=1, PO=1)])
    assert v["phase"] == "work" and "stint 2 of 2" in v["title"] and "flag at" in v["body"]


HARNESS = r"""
var posted=[],closed=0,away=true,store={dodLive:'1'};
function N(title,o){this.title=title;this.o=o;posted.push(this);}N.prototype.close=function(){closed++;};
N.permission='granted';N.requestPermission=function(){return Promise.resolve('granted');};
var window={localStorage:{getItem:function(k){return store[k]||null;},setItem:function(k,v){store[k]=v;}},
 addEventListener:function(){},focus:function(){},Notification:N};
var document={get hidden(){return away;},hasFocus:function(){return !away;}};
var Notification=N,URL={createObjectURL:function(){return '';}},Blob=function(){};
function Worker(){}  // ticks are driven by hand below
var _now=__NOW__;Date.now=function(){return _now;};
"""


def test_replaces_quietly_and_pops_only_on_a_phase_change():
    (live,) = _js("LIVE_JS")
    s = json.dumps(_state())
    script = HARNESS.replace("__NOW__", str(NOW)) + live + f"""
var W=window;W.__dodTimer={s};var acts=[];W.__dodAct=function(k){{acts.push(k);}};
W.__dodLive();var a=posted.length;
W.__dodLive();var b=posted.length;                 // same minute: nothing new
_now+=60000;W.__dodLive();var c=posted.length;     // next minute: replaced, quietly
var quiet=posted[c-1].o;
_now+=15*60000;W.__dodLive();                       // stint 1 is up: the pit in call, loud
var call=posted[posted.length-1];
call.onclick();                                     // still the call: presses Pit in
W.__dodTimer.PI=1;W.__dodTimer.SK=-60000;           // pitted in (the app moved on)
call.onclick();                                     // stale click: presses nothing
W.__dodTimer=null;W.__dodLive();
console.log(JSON.stringify({{a:a,b:b,c:c,quiet:quiet,first:posted[0].o,call:{{t:call.title,o:call.o}},acts:acts,closed:closed}}));"""
    r = _node(script)
    assert (r["a"], r["b"], r["c"]) == (1, 1, 2)
    assert r["first"]["tag"] == "dod-live" and r["first"]["renotify"] is False
    assert r["quiet"]["renotify"] is False and r["quiet"]["silent"] is True
    assert "Box, box" in r["call"]["t"] and r["call"]["o"]["renotify"] is True and r["call"]["o"]["requireInteraction"]
    assert r["acts"] == ["tm_pitin"]
    assert r["closed"] == 1


def test_no_pop_up_while_you_are_looking_and_off_means_off():
    (live,) = _js("LIVE_JS")
    script = HARNESS.replace("__NOW__", str(NOW)) + live + f"""
var W=window;away=false;W.__dodTimer={json.dumps(_state(S=NOW - 24 * MIN))};W.__dodLive();
_now+=2*60000;W.__dodLive();var call=posted[posted.length-1].o;
store.dodLive='0';_now+=60000;var n=posted.length;W.__dodLive();
console.log(JSON.stringify({{renotify:call.renotify,more:posted.length-n,closed:closed,on:W.__dodLiveOn()}}));"""
    r = _node(script)
    assert r["renotify"] is False  # in front of the app, its own splash says it
    assert r["more"] == 0 and r["closed"] == 1 and r["on"] is False


def test_alerts_step_aside_when_live_is_on():
    (alerts,) = _js("ALERTS_JS")
    assert "!(W.__dodLiveOn&&W.__dodLiveOn())" in alerts
    _node(f"new Function({json.dumps(alerts)});console.log('1')")
