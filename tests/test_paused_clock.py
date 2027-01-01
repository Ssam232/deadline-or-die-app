"""⏸️ Pausing freezes the clock: every timer face (the big ring, and the shared clock behind the mini bar, the pop-out
and the tab title) keeps the number it showed the moment before the pause. A paused flow session used to jump to the
time left to its 4-hour ceiling on the big ring (63 min in read 176:17)."""
import json
import os

import pytest

from test_live_notification import MIN, NODE, NOW, ROOT, _js, _node, _state

pytestmark = pytest.mark.skipif(not NODE, reason="needs node")
FLOW = dict(FL=True, CHK=75, W=0, B=0, T=240, WALL=240)
CASES = {
    "flow": (_state(**FLOW, S=NOW - 63 * MIN - 43_000), "63:43"),
    "plain 60-min block": (_state(W=0, B=0, T=60, WALL=60, S=NOW - 20 * MIN), "40:00"),
    "stint": (_state(), "15:00"),
    "break": (_state(S=NOW - 27 * MIN, SK=-2 * MIN, PI=1), "05:00"),
    "waiting to pit in": (_state(S=NOW - 27 * MIN), "+02:00"),
    "waiting to pit out": (_state(S=NOW - 33 * MIN, SK=-2 * MIN, PI=1), "+01:00"),
    "overtime": (_state(S=NOW - 57 * MIN, PI=1, PO=1), "+02:00"),
}
PAUSE = 7_000


def _paused(s):  # the same session, paused 7 seconds ago at the same point
    return {**s, "S": s["S"] - PAUSE, "PA": NOW - PAUSE}


def _ring_js():
    """The big ring's own clock code, from its source, with the drawing parts stubbed out."""
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    a = src.index("function mmss(ms){{")
    b = src.index("requestAnimationFrame(frame);}}", a)
    body = src[a:b].replace("{TIMER_FACE_JS}", "").replace("{OT_ROLL}", "10")
    return body.replace("{{", "{").replace("}}", "}") + "}"


def _ring(s):
    names = {k: s[k] for k in ("S", "PT", "SK", "PA", "W", "B", "T", "WALL", "ACC", "FL", "CHK", "GT", "PI", "PO")}
    stub = ("const el=()=>({style:{},setAttribute(){},textContent:'',className:''}),E_={};"
            "const document={getElementById:i=>E_[i]=E_[i]||el()};Date.now=()=>" + str(NOW) + ";"
            "const OFF=0,LIM=20,OUT=0,BANK=0,OUTS='',EXT=0,TICKS=[],ST=false,L=100,E=5,trail=el(),w=el(),pl=el(),car=el();"
            "let shown=-1,last=null;const lq=()=>[0,0,0],ptd=()=>[0,0,0];function finish(){}")
    face, = _js("TIMER_FACE_JS")
    consts = "".join(f"const {k}={json.dumps(v)};" for k, v in names.items())
    return _node(stub + consts + face + _ring_js() + ";frame();console.log(JSON.stringify([E_.t.textContent,E_.s.textContent]));")


@pytest.mark.parametrize("name", CASES)
def test_pausing_keeps_the_number_on_the_big_ring(name):
    s, want = CASES[name]
    assert _ring(s)[0] == want
    face, line = _ring(_paused(s))
    assert face == want and line == "Paused 00:07 · retires the car at 20:00"


@pytest.mark.parametrize("name", CASES)
def test_pausing_keeps_the_number_on_the_other_clocks(name):
    s, want = CASES[name]
    core, = _js("TIMER_CORE_JS")
    run, held = _node(core + f"console.log(JSON.stringify({json.dumps([s, _paused(s)])}.map(s=>dodTick(s,{NOW}).time)));")
    assert run == held == want


def test_the_label_says_paused_while_paused():
    """The timer's header, the Today buttons and the lock card said "running" through a pause."""
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    a = src.index("def timer_word(")
    env = {}
    exec("from __future__ import annotations\n" + src[a:src.index("\ndef ", a + 5)], env)  # noqa: S102  the app's own code
    word = env["timer_word"]
    assert word(None) == "" and word({"start": "x"}) == "running" and word({"paused_at": None}) == "running"
    assert word({"paused_at": "2026-12-28T19:02:00-06:00"}) == "paused"
