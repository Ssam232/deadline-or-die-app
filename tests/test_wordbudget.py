"""✍️ Word budget: words per section of a Notion page, read-only and apart from the game."""
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import wordbudget as W  # noqa: E402

PAGE = """# Notes {toggle="true"}
	not part of it
	#### Drafts {toggle="true"}
		old words
# Proposal  {toggle="true"}
	#### Introduction  {toggle="true"}
		<details>
		<summary>What is the issue </summary>
			One **two** three.  Four
			- five six
				- seven
		</details>
		<details>
		<summary>What has been done/ found</summary>
			<empty-block/>
		</details>
		loose here
	#### Method {toggle="true" color="blue"}
		<details color="gray">
		<summary>**Plan** — *how*</summary>
			eight<br>nine
		</details>
<empty-block/>
after the piece
"""


class Resp:
    def __init__(self, code=200, md="", headers=None):
        self.status_code, self.md, self.headers = code, md, headers or {}

    def json(self):
        return {"markdown": self.md, "truncated": False}


class Net:
    """Notion stand-in: only a GET exists, so any write would blow up the test."""
    def __init__(self, *resps):
        self.resps, self.urls = list(resps), []

    def get(self, url, **kw):
        self.urls.append((url, kw["headers"]["Notion-Version"]))
        return self.resps.pop(0)


def flat(t):
    out = {t["k"]: (t["w"], t["own"])}
    for c in t["kids"]:
        out.update(flat(c))
    return out


def ask(net, **kw):
    W._cache.clear()
    return W.answer("tok", {"t": "1", "page": "a" * 32, **kw}, net)


def test_formatting_is_not_words():
    for text, n in [("plain words here", 3), ("**bo**ld and *it*alic", 3), ("a [linked phrase](https://x.y/z_w) end", 4),
                    ("- [ ] a to-do", 2), ("1. first item", 2), ("> quoted text", 2), ("<empty-block/>", 0), ("---", 0),
                    ("![a caption](https://x.y)", 0), ("one<br>two", 2), ('<span color="red">ob</span>esity rises', 2),
                    ("p \\< 0.05 and 2 \\* 3", 7), ("expected — mean", 3), ('Coloured line {color="blue"}', 2),
                    ("mass is $E=mc^2$ today", 4), ("cited work[^https://x.y/z] here", 3), ("&lt;tag&gt; text", 2),
                    ("<td>one</td><td>two</td>", 2), ("", 0), ('<page url="https://x">Sub page</page>', 0)]:
        assert W.words_in(text) == n, text


def test_sections_of_the_real_layout():
    t = W.outline(W.parse(PAGE))
    p = flat(W.rebase(W.find(t, "Proposal")))
    assert p[""] == (11, 0)                                   # titles aren't counted, nor text after the piece
    assert p["introduction"] == (9, 2)                        # 7 in its sections + 2 loose words
    assert p["introduction›what is the issue"] == (7, 7)
    assert p["introduction›what has been done/ found"] == (0, 0)
    assert p["method›plan — how"] == (2, 2)
    assert t["own"] == 3                                      # "after the piece" belongs to the page itself


def test_plain_headings_hold_what_follows_them():
    t = flat(W.outline(W.parse("# A\none two\n## A1\nthree\n## A2\nfour five\n# B\nsix\n```js\n# not a heading\n</details>\n```\nseven")))
    assert t["a"] == (5, 2) and t["a›a1"][0] == 1 and t["a›a2"][0] == 2
    assert t["b"][0] == 7 and "not a heading" not in str(t)


def test_two_sections_with_one_name_stay_apart():
    t = W.outline(W.parse("# Draft\na\n# Draft\nb c"))
    assert [(k["k"], k["w"]) for k in t["kids"]] == [("draft", 1), ("draft~2", 2)]


def test_links():
    pg, bl = "418c921f07ac801eb924fddf584f0b8a", "3f2c921f07ac805784a0c76b9c1a952c"
    assert W.parse_link(f"https://app.notion.com/p/My-Page-{pg}?pvs=204") == (pg, "")
    assert W.parse_link(f"https://www.notion.so/x/{pg}?pvs=4#{bl}") == (pg, bl)
    assert W.parse_link(f"https://www.notion.so/{'c' * 32}?v={'d' * 32}&p={pg}") == (pg, "")
    assert W.parse_link("nonsense") == ("", "")


def test_one_request_per_refresh_and_shared_between_tabs():
    net = Net(Resp(md=PAGE))
    a = ask(net, section="Proposal")
    b = W.answer("tok", {"t": "2", "page": "a" * 32, "section": "proposal"}, net)
    assert a["ok"] and b["ok"] and a["tree"]["w"] == b["tree"]["w"] == 11 and b["t"] == "2"
    assert net.urls == [(f"https://api.notion.com/v1/pages/{'a' * 32}/markdown", W.MD_VERSION)]


def test_a_link_to_one_heading_tracks_that_heading():
    md = PAGE.split("# Proposal")[1].split("<empty-block/>\nafter")[0]
    r = ask(Net(Resp(md="# Proposal" + md)), block="b" * 32)
    assert r["tree"]["t"] == "Proposal" and r["tree"]["k"] == "" and r["tree"]["w"] == 11
    assert [c["k"] for c in r["tree"]["kids"]] == ["introduction", "method"]


def test_errors_say_what_happened_and_never_retry_on_the_spot():
    for resp, code in [(Resp(404), "access"), (Resp(401), "token"), (Resp(503), "slow"), (Resp(429, headers={"Retry-After": "30"}), "busy")]:
        net = Net(resp)
        r = ask(net)
        assert (r["ok"], r["error"], len(net.urls)) == (False, code, 1)
    assert r["wait"] == 30
    assert ask(Net(Resp(md=PAGE)), section="Gone")["error"] == "section"
    assert ask(Net(), page="../users")["error"] == "link"
    assert W.answer(None, {"t": "1"})["error"] == "no_token"
    assert W.answer("tok", None) is None and W.answer("tok", "x") is None


def test_the_page_stops_before_the_save_is_loaded():
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    gate, page, load = src.index("if key_matches(st.query_params"), src.index('if st.query_params.get("words"):'), src.index("state = load_state()\nDAY_END")
    assert gate < page < load and "st.stop()" in src[page:load]
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "words_page")
    used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
    assert not used & {"state", "save_state", "load_state", "bank", "notion_ctx"}


def test_this_module_can_only_read():
    src = open(os.path.join(ROOT, "wordbudget.py"), encoding="utf-8").read()
    assert not any(x in src for x in (".post(", ".patch(", ".put(", ".delete(", ".request("))
