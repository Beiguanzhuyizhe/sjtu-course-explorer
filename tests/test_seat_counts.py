"""Synthetic responses only. Never send traffic to the teaching portal."""

from explorer.connectors.seat_counts import SelectionCounts, attach_counts
from explorer.connectors.selection import selection_rows
from explorer.domain.model import Section, Snapshot
from explorer.domain.seats import estimate

TERM = "2026-2027-2"
GROUP = f"({TERM})-DEMO-01"
OTHER = f"({TERM})-DEMO-02"
SOURCE = "自主选课 · 教学班详情"


def roster():
    return Snapshot(
        term=TERM,
        kind="elective",
        source="上课课程查询",
        rows=[
            Section(
                term=TERM,
                kind="elective",
                section=s,
                code="DEMO",
                name="模型实验",
                enrolled=5,
            )
            for s in [GROUP, OTHER]
        ],
    )


def listing(**fields):
    return {
        "jxb_id": "same-id",
        "jxbmc": GROUP,
        "kch": "DEMO",
        "kcmc": "模型实验",
        "yxzrs": "31",
        "jxbrs": "200",
        "unrelated": "never-keep",
        **fields,
    }


def detail(**fields):
    return {"jxb_id": "same-id", "jxbrl": "40", "unrelated": "never-keep", **fields}


def pair(a=None, b=None):
    data = SelectionCounts()
    data.add("detail", [b or detail()], received=1)
    data.add("list", {"tmpList": [a or listing()]}, received=2)
    return data


def test_section_join_is_exact_order_independent_and_minimal():
    base = roster()
    counts = pair()
    hits = counts.read(3)
    assert len(hits) == 1
    assert "never-keep" not in repr(hits) and "same-id" not in repr(hits)
    extra = attach_counts(base, None, hits)
    assert [r.section for r in extra.rows] == [GROUP]
    r = extra.rows[0]
    assert (r.enrolled, r.capacity, r.source) == (31, 40, SOURCE)
    seats = estimate(r, [])
    assert (seats.basis, seats.free) == ("calculated", 9)
    assert base.rows[0].enrolled == 5 and base.rows[0].capacity is None
    counts.add("list", {"tmpList": [listing(yxzrs="40")]}, received=6)
    assert counts.read(7)[0].enrolled == 40
    assert not counts.read(3600)


def test_unverified_ids_stale_data_and_placeholder_capacity_do_not_make_vacancies():
    base = roster()
    for a, b in [
        (listing(jxb_id="x"), detail()),
        (listing(jxb_id=""), detail()),
        (listing(jxbmc=GROUP.replace(TERM, "2025-2026-2")), detail()),
        (listing(jxbmc="01"), detail()),
        (listing(), detail(jxbmc=OTHER)),
        (listing(kcmc="其他课程"), detail()),
        (listing(), detail(kch="OTHER")),
        (listing(), detail(jxbrl=0)),
        (listing(), detail(jxbrl="")),
        (listing(), detail(jxbrl="40.5")),
        (listing(yxzrs=False), detail()),
        (listing(yxzrs="已满"), detail()),
        (listing(yxzrs=None), detail()),
        (listing(yxzrs="2", jxbxzrs="55"), detail()),
    ]:
        assert attach_counts(base, None, pair(a, b).read(4)) is None
    blank = SelectionCounts()
    blank.add("list", {"tmpList": [listing(jxbrs=40)]}, received=1)
    assert not blank.read(2)
    blank.add("detail", [detail()], received=1000)
    assert not blank.read(1001)


def test_api_data_and_displayed_remaining_are_different_sources():
    base = roster()
    data = pair(listing(yxzrs=None, jxbxzrs=32))
    table = {
        "heads": ["教学班名称", "余量", "是否可选"],
        "rows": [[GROUP, "1", "否"]],
    }
    shown = selection_rows([table], TERM, "elective", base=base)
    extra = attach_counts(base, shown, data.read(3))
    assert extra.rows[0].remaining == 1 and extra.rows[0].eligibility == "no"
    assert estimate(extra.rows[0], []).basis == "official"
    only = attach_counts(base, None, data.read(3)).rows[0]
    assert only.enrolled == 32
    full = pair(listing(yxzrs="42"))
    assert estimate(attach_counts(base, None, full.read(3)).rows[0], []).free is None


def test_no_partial_change_on_ambiguous_or_invalid_rows():
    group = pair()
    group.add("list", {"tmpList": [listing(yxzrs=2), listing(yxzrs=3)]}, received=3)
    assert not group.read(4)
    group = pair()
    for bad in [None, [], {"tmpList": "无法查询"}, "网页内容", {"message": "当前不属于选课阶段"}]:
        group.add("list", bad, received=4)
    assert not group.read(5)
    group = pair()
    group.add("list", {"tmpList": [listing(jxb_id="another", yxzrs=0)]}, received=3)
    group.add("detail", [detail(jxb_id="another")], received=4)
    assert not attach_counts(roster(), None, group.read(5))


def test_late_payload_and_section_name_in_detail():
    counts = pair(listing(jxbmc=""), detail(jxbmc=GROUP))
    assert counts.read(3)[0].section == GROUP
    counts.add("list", {"tmpList": [listing(yxzrs=39)]}, received=6)
    counts.add("list", {"tmpList": [listing(yxzrs=25)]}, received=5)
    assert counts.read(7)[0].enrolled == 39
    counts.add("detail", None, received=8)
    counts.add("detail", [detail()], received=7)
    assert not counts.read(9)


def test_concurrent_replies_for_different_sections_are_kept():
    counts = SelectionCounts()
    rows = [listing(), listing(jxb_id="second", jxbmc=OTHER)]
    counts.add("list", {"tmpList": rows}, received=1)
    counts.add("detail", [detail(jxb_id="second")], received=3)
    counts.add("detail", [detail()], received=2)
    assert {c.section for c in counts.read(4)} == {GROUP, OTHER}
    counts.add("detail", None, received=2.5)
    assert [c.section for c in counts.read(5)] == [OTHER]
