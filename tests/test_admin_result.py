"""The Admin workflow's result goes to Notion, never to the (public) Action log."""
import io
import json
import os
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import admin as A  # noqa: E402
import admin_cli as CLI  # noqa: E402


class FakeNotion:
    def __init__(self):
        self.blocks = {"page": []}
        self.n = 0

    def children(self, bid):
        return self.blocks.get(bid, [])

    def req(self, method, path, json=None):
        parts = path.strip("/").split("/")
        if method == "PATCH" and parts[-1] == "children":
            out = []
            for ch in json["children"]:
                self.n += 1
                b = dict(ch, id=f"b{self.n}")
                self.blocks[parts[1]].append(b)
                out.append(b)
            return {"results": out}
        if method == "PATCH":
            for b in self.blocks["page"]:
                if b["id"] == parts[1]:
                    b.update(json)
                    return b
        raise AssertionError(path)


def text(b):
    return "".join(x["text"]["content"] for x in b["code"]["rich_text"])


def test_result_written_and_replaced():
    n = FakeNotion()
    n.blocks["page"].append({"id": "q1", "type": "code", "code": {"rich_text": [{"type": "text", "plain_text": '{"op":"note","state":"queued"}', "text": {"content": '{"op":"note","state":"queued"}'}}]}})
    CLI._SINK.clear()
    CLI._SINK.update(n=n, page="page", info=A.read_page(n, "page"), mode="status")
    secret = {"status": {"open_tasks": ["Respond to Greg"], "coins": 1234}}
    buf = io.StringIO()
    with redirect_stdout(buf):
        CLI.emit(secret)
    log = buf.getvalue()
    assert "written to Notion" in log and "Greg" not in log and "1234" not in log, log
    res = [b for b in n.blocks["page"] if text(b).startswith(A.RESULT_MARK)]
    assert len(res) == 1 and "Respond to Greg" in text(res[0])
    # a second run replaces the same block, and the result block is never read as a command
    for b in n.blocks["page"]:
        for x in b["code"]["rich_text"]:
            x["plain_text"] = x["text"]["content"]
    info = A.read_page(n, "page")
    assert info["result_block"] == res[0]["id"] and [c["op"] for c in info["commands"]] == ["note"]
    CLI._SINK.update(info=info)
    with redirect_stdout(io.StringIO()):
        CLI.emit({"mode": "status", "status": {"coins": 5}})
    res = [b for b in n.blocks["page"] if text(b).startswith(A.RESULT_MARK)]
    assert len(res) == 1 and '"coins": 5' in text(res[0])


def test_notion_failure_stays_quiet():
    class Broken(FakeNotion):
        def req(self, *a, **k):
            raise RuntimeError("Notion 500: body with Respond to Greg")
    CLI._SINK.clear()
    CLI._SINK.update(n=Broken(), page="page", info=None, mode="status")
    buf = io.StringIO()
    with redirect_stdout(buf):
        CLI.emit({"status": {"open_tasks": ["Respond to Greg"]}})
    assert "not written" in buf.getvalue() and "Greg" not in buf.getvalue()


if __name__ == "__main__":
    test_result_written_and_replaced()
    test_notion_failure_stays_quiet()
    print("admin result ok")
