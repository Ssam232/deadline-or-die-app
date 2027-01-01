"""A working day on the timer card, from qualifying to closing the day: the whole app run on a made-up save."""
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tzfix import TZ  # noqa: E402


def _now(h=10, m=0):
    return datetime.now(TZ).replace(hour=h, minute=m, second=0, microsecond=0)


def _task(tid, title, due, **kw):
    t = {"id": tid, "title": title, "details": "", "consequence": "", "goal_id": None, "deadline": due.isoformat(),
         "created": (_now() - timedelta(days=3)).isoformat(), "difficulty": "Medium", "reward": 40, "penalty": 30, "xp": 30,
         "status": "open", "extensions": 0, "rejections": 0, "completed_at": None, "source": "manual", "category": "admin",
         "minutes": 60, "focus_min": 0}
    return {**t, **kw}


@pytest.fixture
def app(monkeypatch):
    """app(save, clock='10:00', all_tabs=False) → (the running app, a reader of what it saved)."""
    from streamlit.testing.v1 import AppTest
    tmp = tempfile.mkdtemp()
    for k in ("NOTION_TOKEN", "NOTION_PARENT_PAGE", "NTFY_TOPIC", "APP_PASSWORD", "DOD_ALL_TABS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DOD_DATA_DIR", tmp)

    def run(save, clock="10:00", all_tabs=False):
        today = _now().date()
        base = {"coins": 1000, "daily_since": today.isoformat(), "settings": {"qualify_by": 12}}
        with open(os.path.join(tmp, "state.json"), "w") as f:
            json.dump({**base, **save}, f)
        monkeypatch.setenv("DOD_TEST_CLOCK", clock)
        if all_tabs:
            monkeypatch.setenv("DOD_ALL_TABS", "1")
        at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=120)
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        return at, lambda: json.load(open(os.path.join(tmp, "state.json")))
    yield run
    shutil.rmtree(tmp, ignore_errors=True)


def _md(at):
    return " ".join(m.value for m in at.markdown)


def _btn(at, prefix):
    return next(b for b in at.button if b.key and b.key.startswith(prefix))


def test_commitments_open_the_day_after_a_pause_ends(app):
    """A pause that ran out yesterday used to crash the page: its date was older than the box allows."""
    gone = (_now() - timedelta(days=1)).date().isoformat()
    c = {"id": "c1", "name": "🏸 Coaching", "kind": "weekly", "stakes": "red", "days": [1], "time": "18:00", "minutes": 60,
         "date": None, "per_week": 3, "stay": 60, "travel": 20, "pin": None, "radius": 250, "active": True,
         "created": (_now() - timedelta(days=9)).isoformat(), "streak": 1, "best": 2, "paused_until": gone}
    at, saved = app({"commitments": [c]}, all_tabs=True)
    assert saved()["commitments"][0].get("paused_until") == gone  # looking changes nothing
    assert not any("is back on" in e.value for e in at.success) and not any(b.key == "cmres_c1" for b in at.button)
