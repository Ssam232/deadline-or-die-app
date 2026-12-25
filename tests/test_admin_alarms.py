"""⏰ A change applied by the Admin workflow brings the phone's queued alarms with it. Before, only the app and the
nagger synced ntfy, so a task cancelled from chat while the app was closed still buzzed its countdown."""
import copy
import json
import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import admin as A  # noqa: E402
import admin_cli  # noqa: E402
import alarms as AL  # noqa: E402
import backups  # noqa: E402
import notion_store as NS  # noqa: E402
import valuation as V  # noqa: E402
from test_admin_chat_finish import FakeNotion, save  # noqa: E402
from tzfix import TZ  # noqa: E402

NOW = datetime(2026, 12, 24, 22, 43, tzinfo=TZ)
DUE = NOW.replace(hour=23, minute=59)
TOPIC = "secret-topic"


class Ntfy:
    """ntfy's side of it: what it's holding, and a switch to make it fail."""
    def __init__(self, monkeypatch):
        import requests
        self.held, self.calls, self.fail = {}, [], 0
        for k in ("post", "delete", "get"):
            monkeypatch.setattr(requests, k, getattr(self, k))

    class R:
        def __init__(self, code=200, text=""):
            self.status_code, self.text = code, text

    def _down(self):
        if self.fail:
            self.fail -= 1
            raise ConnectionError(f"https://ntfy.sh/{TOPIC} refused")

    def post(self, url, json=None, timeout=None):
        self.calls.append("post")
        self._down()
        self.held[json["sequence_id"]] = json
        return self.R()

    def delete(self, url, timeout=None):
        self.calls.append("delete")
        self._down()
        self.held.pop(url.rsplit("/", 1)[1], None)
        return self.R()

    def get(self, url, params=None, timeout=None):
        self._down()
        return self.R(text="\n".join(json.dumps({"event": "message", "sequence_id": k, "time": int(v["delay"])})
                                     for k, v in self.held.items()))

    def titles(self, word):
        return sorted(datetime.fromtimestamp(int(v["delay"]), TZ).strftime("%a %H:%M")
                      for v in self.held.values() if word in v["title"])


@pytest.fixture
def world(monkeypatch):
    """A save whose alarms are queued, as the app leaves them, with a safety car due at 11:59 PM."""
    monkeypatch.setattr(A, "ensure_page", lambda n_, p: "adminpg")
    monkeypatch.setattr(backups, "snapshot", lambda *a: "bk")
    monkeypatch.setattr(AL, "FAILED", set())
    s, ntfy, kept = save(), Ntfy(monkeypatch), []
    s["tasks"] = [dict(V.new_task("Safety car", "", DUE, NOW, minutes=30), id="sc"),
                  dict(V.new_task("Read a chapter", "", DUE.replace(minute=50), NOW, minutes=30), id="other")]
    s["alarms"] = AL.sync(s, TOPIC, NOW, {}, prof=None)[0]
    monkeypatch.setattr(NS, "save_json", lambda n_, p, d, budget=None: kept.append(copy.deepcopy(d)))
    ntfy.calls.clear()

    def go(*cmds, **kw):
        n = FakeNotion(cmds=[dict(c, id=f"k{i}") for i, c in enumerate(cmds)])
        return A.process_outside(n, "parent", {"tasks_db": "db", "save_page": "sv"}, s, NOW, TZ, "admin workflow", **kw)
    return s, ntfy, kept, go


CANCEL = dict(op="cancel", task="sc", note="his yes")


def test_cancelling_a_task_takes_back_its_countdown(world):
    s, ntfy, kept, go = world
    assert ntfy.titles("Safety car") == ["Thu 22:59", "Thu 23:29", "Thu 23:49"]
    other = ntfy.titles("Read a chapter")
    rep = go(CANCEL, topic=TOPIC)
    assert rep["applied"][0]["state"] == "applied" and rep["alarms"]["cancelled"] >= 2 and not rep["alarms"]["failed"], rep
    assert ntfy.titles("Safety car") == [] and other and ntfy.titles("Read a chapter") == other
    again = AL.diff(AL.plan(kept[0], NOW, A.plan_alarms(copy.deepcopy(kept[0]), NOW, TZ)[2]), kept[0]["alarms"], NOW)
    assert again[:2] == ([], [])  # the saved map matches, so the app has nothing to redo


def test_moving_a_task_moves_its_countdown(world):
    s, ntfy, kept, go = world
    go(dict(op="move", task="sc", due="2026-12-25", note="tomorrow"), topic=TOPIC)
    t = ntfy.titles("Safety car")
    assert t and all(x.startswith("Fri") for x in t) and "Fri 23:49" in t


def test_a_new_task_gets_its_countdown(world):
    s, ntfy, kept, go = world
    go(dict(op="task_add", title="Laundry", due="2026-12-25", minutes=30), topic=TOPIC)
    assert "Fri 23:49" in ntfy.titles("Laundry")


def test_an_alarm_only_the_nagger_queued_goes_too(world):
    s, ntfy, kept, go = world
    s["alarms"] = {}  # the app's map never knew about them
    go(CANCEL, topic=TOPIC)
    assert ntfy.titles("Safety car") == []


def test_without_a_topic_nothing_is_sent(world):
    s, ntfy, kept, go = world
    assert "alarms" not in go(CANCEL) and ntfy.calls == []  # the nagger's own sync follows


def test_a_rejected_command_leaves_the_phone_alone(world):
    s, ntfy, kept, go = world
    assert "alarms" not in go(dict(CANCEL, task="nope"), topic=TOPIC) and ntfy.calls == []


def test_nothing_is_taken_back_if_the_save_did_not_land(world, monkeypatch):
    s, ntfy, kept, go = world

    def boom(*a, **k):
        raise NS.NotionError("Notion didn't answer")
    monkeypatch.setattr(NS, "save_json", boom)
    with pytest.raises(NS.NotionError):
        go(CANCEL, topic=TOPIC)
    assert ntfy.calls == [] and ntfy.titles("Safety car")


def test_one_failed_call_is_tried_again(world):
    s, ntfy, kept, go = world
    ntfy.fail = 1
    assert go(CANCEL, topic=TOPIC)["alarms"]["failed"] == 0 and ntfy.titles("Safety car") == []


def test_ntfy_down_never_blocks_the_change_or_shows_the_topic(world):
    s, ntfy, kept, go = world
    ntfy.fail = 10 ** 6
    rep = go(CANCEL, topic=TOPIC)
    assert rep["applied"][0]["state"] == "applied" and kept[0]["tasks"][0]["status"] == "cancelled"
    assert rep["alarms"]["failed"] >= 1 and rep["alarms"]["error"] == "ConnectionError" and TOPIC not in json.dumps(rep)


@pytest.mark.parametrize("topic", [TOPIC, ""])
def test_the_workflow_hands_over_the_topic(monkeypatch, topic):
    seen, out = {}, []
    for k, v in dict(NOTION_TOKEN="t", NOTION_PARENT_PAGE="p", NTFY_TOPIC=topic, APP_URL="https://app.example",
                     ADMIN_MODE="process").items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    monkeypatch.setattr(admin_cli, "ensure_workspace", lambda *a: {"save_page": "sv"})
    monkeypatch.setattr(admin_cli, "load_json", lambda *a: save())
    monkeypatch.setattr(A, "ensure_page", lambda *a: "adminpg")
    monkeypatch.setattr(A, "read_page", lambda *a: {"commands": []})
    monkeypatch.setattr(A, "process_outside", lambda *a, **k: seen.update(k) or {"applied": [{"state": "applied"}]})
    monkeypatch.setattr(admin_cli, "emit", out.append)
    assert admin_cli.main() == 0 and seen["topic"] == (topic or None) and seen["click"] == "https://app.example"
    assert ("error" in out[0].get("alarms", {})) == (not topic)
    wf = open(os.path.join(os.path.dirname(A.__file__), ".github/workflows/admin.yml")).read()
    assert "NTFY_TOPIC: ${{ secrets.NTFY_TOPIC }}" in wf and "APP_URL: ${{ secrets.APP_URL }}" in wf
