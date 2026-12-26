from explorer.connectors.selection import selection_rows

TERM = "2026-2027-2"


def test_selection_requires_unambiguous_fields():
    table = {
        "heads": ["课程号", "课程名称", "教学班名称", "任课教师", "余量", "班容量", "是否可选"],
        "rows": [["EX102", "课程甲", "(2026-2027-2)-EX102-02", "沈老师", "3", "60", "否"]],
    }
    section = selection_rows([table], TERM, "elective").rows[0]
    assert section.remaining == 3 and section.capacity == 60 and section.eligibility == "no"
    assert selection_rows([table], "2025-2026-2", "elective") is None
    table["heads"][-3:] = ["选课人数", "可选人数", "备注"]
    assert selection_rows([table], TERM, "elective") is None
