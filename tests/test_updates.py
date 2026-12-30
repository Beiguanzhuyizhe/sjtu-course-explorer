import csv
import io

import pytest

from explorer.connectors.catalog import merge_updates
from explorer.connectors.selection import selection_rows
from explorer.domain.model import Meeting, Section, Snapshot
from explorer.services.catalog import replace_current
from explorer.services.export import to_csv
from explorer.services.workspace import list_courses
from explorer.storage.store import Store

TERM = "2026-2027-2"
GROUP = f"({TERM})-DEMO-01"


@pytest.mark.parametrize(
    "fields,free,basis,status",
    [
        ({"教学班容量": "40"}, 0, "official", "full"),
        ({"教学班容量": "50"}, 0, "official", "full"),
        ({"教学班容量": "40", "已选人数": "37"}, 3, "calculated", "available"),
        ({"教学班容量": "40", "已选人数": "36", "余量": "0"}, 0, "official", "full"),
        ({"是否可选": "否"}, 0, "official", "blocked"),
        ({"余量": "3"}, 3, "official", "available"),
        ({"教学班容量": "40", "已选人数": "41"}, None, "unknown", "uncertain"),
    ],
)
def test_patch_to_csv(tmp_path, fields, free, basis, status):
    r = Section(
        term=TERM,
        kind="general",
        code="DEMO",
        name="样本",
        section=GROUP,
        teacher="甲",
        meetings=[Meeting(day=2, start=3, end=4, weeks=[1, 3])],
        enrolled=36,
        capacity=40,
        remaining=0,
        observed="old",
        source="old",
    )
    original = Snapshot(term=TERM, kind=r.kind, source="test", rows=[r])
    patch = selection_rows(
        [{"heads": ["教学班名称", *fields], "rows": [[GROUP, *fields.values()]]}],
        TERM,
        r.kind,
        base=original,
    )
    updated = merge_updates(original, patch)
    store = Store(tmp_path)
    replace_current(store, updated, None)
    (item,) = list_courses(store, TERM, r.kind)
    assert (item.seats.free, item.seats.basis, item.status) == (free, basis, status)
    if "余量" not in fields and "已选人数" not in fields:
        assert item.row.observed == "old" and item.row.source == "old" and item.row.capacity == 40
    (row,) = csv.DictReader(io.StringIO(to_csv([item]).decode("utf-8-sig")))
    assert row["余量或估余"] == ("" if free is None else str(free))


def test_empty_and_unmatched_numbers():
    r = Section(
        term=TERM, kind="general", code="DEMO", name="样本", section=GROUP, enrolled=25, capacity=40
    )
    base = Snapshot(term=TERM, kind=r.kind, source="demo", rows=[r])

    def patch(value):
        return selection_rows(
            [{"heads": ["教学班名称", "教学班容量"], "rows": [[GROUP, value]]}],
            TERM,
            r.kind,
            base=base,
        )

    assert patch("") is None
    row = merge_updates(base, patch("30")).rows[0]
    assert row.enrolled is None and row.remaining is None
    assert merge_updates(base, patch("40")).observed == base.observed


def test_partial_capacity_below_enrollment_invalidates_history():
    from explorer.domain.seats import estimate

    old = Section(
        term=TERM,
        kind="general",
        code="DEMO",
        name="样本",
        teacher="甲",
        section=GROUP,
        enrolled=36,
    )
    previous = old.model_copy(update={"term": "2025-2026-2", "enrolled": 59})
    assert estimate(old, [previous]).free == 24
    base = Snapshot(term=TERM, kind=old.kind, source="demo", rows=[old])
    extra = selection_rows(
        [{"heads": ["教学班名称", "教学班容量"], "rows": [[GROUP, "30"]]}],
        TERM,
        old.kind,
        base=base,
    )
    row = merge_updates(base, extra).rows[0]
    assert estimate(row, [previous]).free is None
