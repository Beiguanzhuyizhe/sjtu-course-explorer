import sqlite3

import pytest

from explorer.domain.advice import Pick
from explorer.domain.model import Meeting, Section, Snapshot
from explorer.services.catalog import replace_current
from explorer.services.workspace import list_courses, overview, set_pick
from explorer.storage.store import Store

TERM = "2026-2027-2"
PICK = Pick(kind="general", section="demo")
BASE = Section(
    term=TERM,
    kind="general",
    code="DEMO",
    section="demo",
    name="课程甲",
    teacher="甲",
    meetings=[Meeting(day=2, start=3, end=4, weeks=[1, 3])],
    remaining=3,
)


def save(store, **updates):
    row = BASE.model_copy(update=updates)
    replace_current(store, Snapshot(term=TERM, kind=row.kind, rows=[row], source="fixture"), None)


def test_legacy_and_changed_plans(tmp_path):
    store = Store(tmp_path)
    save(store)
    profile = store.profile(TERM)
    profile.planned = [PICK]
    store.put_profile(profile)
    assert overview(store, TERM)["plans"] == [BASE]
    save(store, location="教室二", credits=4, remaining=0, name="课程 甲")
    assert not overview(store, TERM)["pending"]
    save(store, teacher="乙")
    store = Store(tmp_path)
    pending = overview(store, TERM)
    assert "教师" in pending["pending"][0].reason and not pending["plans"]
    assert not list_courses(store, TERM, "general")[0].planned
    set_pick(store, TERM, PICK, True)
    assert list_courses(store, TERM, "general")[0].planned
    save(store, teacher="乙", meetings=[Meeting(day=2, start=3, end=4, weeks=[2])])
    assert "时段" in overview(store, TERM)["pending"][0].reason
    save(store, meetings=[])
    with pytest.raises(ValueError):
        set_pick(store, TERM, PICK, True)
    assert not overview(store, TERM)["plans"]
    save(store, section="other")
    assert overview(store, TERM)["pending"][0].row is None
    save(store, teacher="乙")
    assert not overview(store, TERM)["plans"]
    set_pick(store, TERM, PICK, False)
    assert not store.checks(TERM).entries
    assert not overview(store, TERM)["pending"]


def test_scope_and_rollback(tmp_path):
    store = Store(tmp_path)
    save(store)
    save(store, kind="elective")
    set_pick(store, TERM, PICK, True)
    set_pick(store, TERM, Pick(kind="elective", section=PICK.section), True)
    save(store, code="OTHER")
    assert [x.kind for x in overview(store, TERM)["plans"]] == ["elective"]
    version = store.version
    with store.connection() as db:
        db.execute(
            "CREATE TRIGGER fail_check BEFORE INSERT ON documents WHEN NEW.name='plan-checks' BEGIN SELECT RAISE(ABORT,'stop'); END;"
        )
    with pytest.raises(sqlite3.IntegrityError):
        save(store, teacher="new")
    assert store.version == version and store.pair(TERM, "general").current.rows[0].code == "OTHER"
    store.clear_term(TERM)
    assert not store.checks(TERM).entries and not store.profile(TERM).planned


def test_read_budget_and_single_period_expansion(tmp_path, monkeypatch):
    from collections import Counter

    from explorer.domain import advice

    store = Store(tmp_path)
    rows = [BASE.model_copy(update={"section": str(i), "name": str(i)}) for i in range(100)]
    replace_current(store, Snapshot(term=TERM, kind="general", rows=rows, source="test"), None)
    for row in rows[:10]:
        set_pick(store, TERM, Pick(kind=row.kind, section=row.section), True)
    tally = Counter()
    original = store._get
    entries = advice.as_entries

    def read(scope, name, typ):
        tally[name] += 1
        return original(scope, name, typ)

    def expand(row):
        tally["expand"] += 1
        return entries(row)

    monkeypatch.setattr(store, "_get", read)
    monkeypatch.setattr(advice, "as_entries", expand)
    result = list_courses(store, TERM, "general")
    assert tally == {"expand": 10, "profile": 1, "general": 1, "elective": 1, "plan-checks": 1}
    assert all(len(c.conflicts) == (9 if c.planned else 10) for c in result)
    tally.clear()
    overview(store, TERM)
    assert tally == {"profile": 1, "general": 1, "elective": 1, "plan-checks": 1}
