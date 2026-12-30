import pytest

from explorer.connectors.catalog import merge_updates, read_catalog
from explorer.connectors.files import read_export


def record(**kw):
    return {
        "课程号": "CAT100",
        "教学班名称": "(2026-2027-2)-CAT100-02",
        "任课教师": "56199|一老师",
        "课程名称": "名作导读",
        "学分": "2.0",
        "课程安排": "星期二第11-12节{2-17周}|测试教室",
        "选课人数": "52",
        "是否通识课": "否",
        **kw,
    }


def test_negative_general_not_public():
    with pytest.raises(ValueError):
        read_catalog([record()], "2026-2027-2", "elective", "全部")
    assert len(read_catalog([record()], "2026-2027-2", "elective", "通选课", scoped=True).rows) == 1


def test_fields_and_modules():
    src = record(
        是否通识课="是", 通识课归属模块="人文学科,艺术修养（2022）,自然科学（致远）", 可选人数="99"
    )
    snap = read_catalog([src, src], "2026-2027-2", "general", "demo")
    assert len(snap.rows) == 1
    row = snap.rows[0]
    assert row.modules == ["人文"] and row.teacher == "一老师" and row.credits == 2
    assert row.enrolled == 52 and row.capacity is None and row.remaining is None
    assert not row.time_uncertain and row.meetings[0].day == 2
    with pytest.raises(ValueError):
        read_catalog([src], "2025-2026-2", "general", "demo")


def test_strict_headers():
    src = record(课程性质="通选课", 班容量="55")
    first = read_catalog([src], "2026-2027-2", "elective", "demo")
    newer = read_catalog(
        [record(课程性质="通选课", 余量="0")], "2026-2027-2", "elective", "第二来源"
    )
    assert merge_updates(first, newer).rows[0].remaining == 0
    with pytest.raises(ValueError):
        read_catalog(
            [src, record(课程性质="通选课", 选课人数="33")], "2026-2027-2", "elective", "demo"
        )


def test_file_import():
    data = "开课表\n课程号,课程名称,班号,课程性质,已选人数,容量,余量,任课教师\nA001,设计,2,通选课,32,36,1,张老师"
    row = read_export(data.encode("gb18030"), "a.csv", "2026-2027-2", "elective").rows[0]
    assert row.section == "(2026-2027-2)-A001-02" and row.remaining == 1 and row.capacity == 36
    assert row.time_uncertain


def test_excluded_and_unknown_categories_are_distinct():
    result = read_catalog(
        [record(课程性质="公共选修课"), record(课程性质="必修课"), record()],
        "2026-2027-2",
        "elective",
        "synthetic",
    )
    assert result.complete
    assert result.warnings == ["未纳入其他类型 1 行", "未能识别类别 1 行"]
