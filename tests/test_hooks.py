"""python -m pytest tests/test_hooks.py  (or: python tests/test_hooks.py)"""
import sys, pathlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import hooks as HK  # noqa: E402

TZ = ZoneInfo("America/Edmonton")


def done(i, at, **kw):
    return dict(id=f"d{i}", status="done", completed_at=at.isoformat(), **kw)


def test_pole_and_hattrick():
    at = datetime(2026, 12, 18, 9, 30, tzinfo=TZ)
    st = {"tasks": []}
    add, parts = HK.bonus(st, {"id": "x", "difficulty": "Quick"}, at)
    assert abs(add - HK.POLE) < 1e-9 and "pole" in parts[0]
    st = {"tasks": [done(1, at - timedelta(hours=2)), done(2, at - timedelta(hours=1))]}
    add, parts = HK.bonus(st, {"id": "x", "difficulty": "Quick"}, at)
    assert abs(add - HK.HATTRICK) < 1e-9


def test_comeback_once_per_dnf():
    at = datetime(2026, 12, 18, 15, 0, tzinfo=TZ)
    st = {"tasks": [dict(id="f1", status="failed", failed_at=(at - timedelta(hours=3)).isoformat()),
                    done(1, at - timedelta(hours=5))]}
    add, _ = HK.bonus(st, {"id": "x", "difficulty": "Quick"}, at)
    assert abs(add - HK.COMEBACK) < 1e-9
    add, _ = HK.bonus(st, {"id": "y", "difficulty": "Quick"}, at + timedelta(minutes=5))
    assert add == 0


def test_comeback_not_on_the_dnf_itself():
    at = datetime(2026, 12, 18, 15, 0, tzinfo=TZ)
    f1 = dict(id="f1", status="failed", failed_at=(at - timedelta(hours=3)).isoformat(), difficulty="Quick")
    assert HK.bonus({"tasks": [f1]}, f1, at)[0] == 0


def test_late_night_finish_counts_for_the_day_before():
    at = datetime(2026, 12, 18, 9, 30, tzinfo=TZ)
    st = {"settings": {"day_end": 2},  # day ends at 2 AM
          "tasks": [done(1, datetime(2026, 12, 18, 0, 45, tzinfo=TZ))]}  # 12:45 AM: still Thursday
    add, parts = HK.bonus(st, {"id": "x", "difficulty": "Quick"}, at)
    assert abs(add - HK.POLE) < 1e-9, parts


def test_clean_sheet():
    at = datetime(2026, 12, 18, 15, 0, tzinfo=TZ)
    st = {"tasks": [done(1, at - timedelta(hours=5))]}
    assert HK.bonus(st, {"id": "x", "difficulty": "Boss"}, at)[0] == HK.CLEAN
    assert HK.bonus(st, {"id": "x", "difficulty": "Boss", "extensions": 1}, at)[0] == 0
    assert HK.bonus(st, {"id": "x", "difficulty": "Big", "rejections": 2}, at)[0] == 0


def test_lap_record():
    at = datetime(2026, 12, 18, 15, 0, tzinfo=TZ)  # Friday
    last_week = [done(i, at - timedelta(days=7, hours=i)) for i in range(3)]
    this_week = [done(10 + i, at - timedelta(hours=1 + i)) for i in range(3)]
    st = {"tasks": last_week + this_week}
    assert HK.lap_record(st, at) == HK.LAP_BONUS  # 4th finish beats last week's 3
    assert HK.lap_record(st, at + timedelta(hours=1)) == 0  # once a week
    assert HK.lap_record({"tasks": this_week}, at) == 0  # no record to beat yet


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("hooks ok")
