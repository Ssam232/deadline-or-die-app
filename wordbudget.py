"""
✍️ Word budget: how many words each section of a Notion page holds, while you write it.

Read-only. It asks Notion for the page as markdown (one request per refresh, however long the page is), splits it
into sections (toggles, toggle headings and plain headings) and counts the words inside each. It never writes to
Notion and never touches the game's save. Targets live in your browser (components/words). No Streamlit imports.

What counts as a word: anything between spaces, the way Word counts (so a dash standing alone is one). Section titles
don't count: they're your scaffolding, not the text you paste. Neither do image captions or linked sub-pages.
"""
from __future__ import annotations

import html
import re
import threading
import time

import requests

from notion_store import API, clean_id

MD_VERSION = "2026-03-11"  # the markdown endpoint's version; the rest of the app stays on its own
FRESH = 3.0                # two tabs asking within this many seconds share one request
TIMEOUT = 12

_HEAD = re.compile(r"^(#{1,6})[ \t]+(.*)$")
_ATTRS = re.compile(r"(?<!\\)\{((?:[a-z_-]+=\"[^\"]*\"\s*)+)\}\s*$")
_FENCE = re.compile(r"^(`{3,})")
_ESC = re.compile(r"\\([\\*~`$\[\]<>{}|^_#+\-.!()])")
_SKIP_LINE = re.compile(r"^(?:<(?:empty-block|table_of_contents|unknown|page|database|data-source|image|video|audio|file|"
                        r"pdf)\b.*|!\[.*\]\(.*\)|---+)$")
_MARKER = re.compile(r"^(?:[-*+] (?:\[[ xX]\] )?|\d+[.)] |> ?)")


def words_in(text: str) -> int:
    """Words in one line of Notion markdown, formatting taken off first."""
    s = text.strip()
    if not s or _SKIP_LINE.match(s):
        return 0
    s = _ATTRS.sub("", _MARKER.sub("", s))
    kept: list[str] = []

    def hold(m):  # an escaped * or < is a real character in your text, not formatting
        kept.append(m.group(1))
        return f"\ue000{len(kept) - 1}\ue001"
    s = _ESC.sub(hold, s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"\[\^[^\]]*\]", "", s)                       # footnote marks
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)           # links keep their words
    s = re.sub(r"</?(?:br|td|tr|th|p|div)\b[^>]*>", " ", s)  # these separate words; a bold or coloured half doesn't
    s = re.sub(r"</?[a-zA-Z][^>]*>", "", s)
    s = re.sub(r"\*+|~~|`+|\$(?=\S)|(?<=\S)\$", "", s)
    s = re.sub("\ue000(\\d+)\ue001", lambda m: kept[int(m.group(1))], html.unescape(s))
    return len(re.sub("[\u200b\u2060\ufeff]", "", s).split())


def title_of(raw: str) -> str:
    s = _ATTRS.sub("", raw)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"</?[a-zA-Z][^>]*>", "", s)
    s = re.sub(r"(?<!\\)(?:\*+|~~|`+)", "", s)
    return " ".join(html.unescape(_ESC.sub(r"\1", s)).split())


def _node(title: str, kind: str, indent: int, level: int = 0) -> dict:
    return {"title": title, "kind": kind, "indent": indent, "level": level, "own": 0, "kids": []}


def parse(md: str) -> dict:
    """The page as a tree of sections. kind: 'toggle' (<details>), 'fold' (a toggle heading: what's indented under it)
    or 'head' (a plain heading: everything after it, up to the next heading as big)."""
    root = _node("", "root", -1)
    stack, fence = [root], ""

    def add(n: dict) -> None:
        stack[-1]["kids"].append(n)
        stack.append(n)

    for line in (md or "").split("\n"):
        body = line.lstrip("\t")
        indent, s = len(line) - len(body), body.strip()
        if fence:
            if s.startswith(fence) and not s.strip("`"):
                fence = ""
            else:
                stack[-1]["own"] += len(s.split())
            continue
        if not s:
            continue
        if s == "</details>":
            while len(stack) > 1:
                if stack.pop()["kind"] == "toggle":
                    break
            continue
        # leaving a heading's part of the page
        while stack[-1]["kind"] in ("fold", "head") and (
                indent < stack[-1]["indent"] or (stack[-1]["kind"] == "fold" and indent == stack[-1]["indent"])):
            stack.pop()
        m = _FENCE.match(s)
        if m:
            fence = m.group(1)
            continue
        if re.match(r"<details\b", s):
            add(_node("", "toggle", indent))
            if "<summary>" not in s:
                continue
        m = re.search(r"<summary>(.*?)</summary>", s)
        if m and stack[-1]["kind"] == "toggle":
            stack[-1]["title"] = title_of(m.group(1))
            continue
        m = _HEAD.match(s)
        if m:
            level, attrs = len(m.group(1)), _ATTRS.search(m.group(2))
            while stack[-1]["kind"] == "head" and stack[-1]["level"] >= level:
                stack.pop()
            fold = bool(attrs and 'toggle="true"' in attrs.group(1))
            title = title_of(m.group(2))
            if title or fold:
                add(_node(title, "fold" if fold else "head", indent, level))
            continue
        stack[-1]["own"] += words_in(s)
    return root


SEP = "›"  # between titles in a section's path (titles do hold slashes: "done/ found")


def _norm(t: str) -> str:
    return " ".join(t.replace(SEP, " ").lower().split())


def outline(node: dict, key: str = "") -> dict:
    """What the panel gets: {k, t, w (all words inside), own (words outside its sub-sections), kids}. A section's key
    is its path of titles, so moving text around or editing it never loses a target."""
    kids, seen = [], {}
    for c in node["kids"]:
        n = _norm(c["title"])
        seen[n] = seen.get(n, 0) + 1
        k = n + (f"~{seen[n]}" if seen[n] > 1 else "")
        kids.append(outline(c, f"{key}{SEP}{k}" if key else k))
    return {"k": key, "t": node["title"], "own": node["own"], "w": node["own"] + sum(c["w"] for c in kids), "kids": kids}


def find(tree: dict, key: str) -> dict | None:
    """The section with this path; a bare title works too when it's the first one of that name (page order)."""
    want = SEP.join(_norm(p) for p in key.split(SEP))
    todo, by_title = [tree], None
    while todo:
        n = todo.pop(0)
        if n["k"] and n["k"] == want:
            return n
        if by_title is None and n["k"] and _norm(n["t"]) == want:
            by_title = n
        todo = n["kids"] + todo
    return by_title


def rebase(n: dict) -> dict:
    """The same section with keys starting from itself, so a target survives its parents being renamed."""
    cut = len(n["k"]) + 1 if n["k"] else 0

    def go(x: dict, top: bool) -> dict:
        return {**x, "k": "" if top else x["k"][cut:], "kids": [go(c, False) for c in x["kids"]]}
    return go(n, True)


def parse_link(link: str) -> tuple[str, str]:
    """(page id, block id) from a Notion link; the block id is there when it's a 'Copy link to block' link."""
    link = (link or "").strip()
    hexes = lambda s: clean_id(s) if re.fullmatch(r"[0-9a-fA-F]{32}", clean_id(s)) else ""  # noqa: E731
    page, _, frag = link.partition("#")
    peek = re.search(r"[?&]p=([0-9a-fA-F]{32})", page)  # a page opened in a side peek
    return (peek.group(1) if peek else hexes(page)), hexes(frag)


# ─────────────── reading Notion ───────────────
class ReadError(RuntimeError):
    def __init__(self, code: str, wait: float = 0):
        super().__init__(code)
        self.code, self.wait = code, wait


_cache: dict[str, tuple[float, str, bool]] = {}
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def fetch(token: str, block: str, session=None) -> tuple[str, bool]:
    """(markdown, was it cut short). One try: the panel asks again in a few seconds anyway, and piling retries on a
    busy Notion would slow the game's own saves."""
    with _guard:
        lock = _locks.setdefault(block, threading.Lock())
    with lock:
        hit = _cache.get(block)
        if hit and time.time() - hit[0] < FRESH:
            return hit[1], hit[2]
        try:
            r = (session or requests).get(f"{API}/pages/{block}/markdown", timeout=TIMEOUT, headers={
                "Authorization": f"Bearer {token}", "Notion-Version": MD_VERSION})
        except requests.RequestException as e:
            raise ReadError("slow") from e
        if r.status_code == 429:
            try:
                wait = float(r.headers.get("Retry-After") or 10)
            except ValueError:
                wait = 10
            raise ReadError("busy", min(max(wait, 5), 120))
        if r.status_code in (401, 403):
            raise ReadError("token")
        if r.status_code in (400, 404):
            raise ReadError("access")
        if r.status_code >= 400:
            raise ReadError("slow")
        d = r.json()
        if len(_cache) > 20:
            _cache.clear()
        _cache[block] = (time.time(), d.get("markdown") or "", bool(d.get("truncated")))
        return _cache[block][1], _cache[block][2]


def answer(token: str | None, ask, session=None) -> dict | None:
    """The panel's question {t, page, block?, section?, any?} → {t, ok, tree, …} or {t, ok: False, error, wait}."""
    if not isinstance(ask, dict) or not ask.get("t"):
        return None
    out = {"t": ask["t"], "doc": str(ask.get("doc") or "")}
    if not token:
        return {**out, "ok": False, "error": "no_token"}
    page, block = clean_id(str(ask.get("page") or "")), clean_id(str(ask.get("block") or ""))
    if not re.fullmatch(r"[0-9a-fA-F]{32}", block or page):
        return {**out, "ok": False, "error": "link"}
    try:
        md, cut = fetch(token, block or page, session)
    except ReadError as e:
        return {**out, "ok": False, "error": e.code, "wait": e.wait}
    tree = outline(parse(md))
    if block and tree["own"] == 0 and len(tree["kids"]) == 1:
        tree = tree["kids"][0]  # a link to one heading: that heading is the piece
    section = str(ask.get("section") or "")
    if section:
        hit = find(tree, section)
        if hit is None:
            return {**out, "ok": False, "error": "section", "tree": tree}
        tree = hit
    return {**out, "ok": True, "tree": rebase(tree), "cut": cut}
