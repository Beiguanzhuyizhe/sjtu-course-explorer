import pytest

from explorer.connectors.community import parse_card, parse_review
from explorer.connectors.progress import Roll, crosswalk
from explorer.connectors.school import record_count
from explorer.domain.advice import build_advice
from explorer.domain.interests import matches, parse_interests
from explorer.domain.model import Commitment, Listing, Meeting, Review, Schedule, Section, Snapshot
from explorer.domain.reviews import digest, primary, relevant
from explorer.domain.seats import estimate

TERM = "2026-2027-2"
PRIOR = "2025-2026-2"


def row(**kw):
    base = {
        "term": TERM,
        "kind": "elective",
        "teacher": "乙",
        "section": "EX11-01",
        "code": "EX11",
        "name": "创意机器人实践",
        "enrolled": 3,
        "capacity": 20,
        "meetings": [Meeting(day=2, start=1, end=2, weeks=[1, 3])],
    }
    return Section(**(base | kw))


def info(**kw):
    return Listing(
        **(
            {
                "id": 1,
                "title": "创意机器人实践",
                "code": "EX11",
                "teacher": "乙",
                "rating": 4.5,
                "count": 5,
            }
            | kw
        )
    )


def test_evidence():
    course = row()
    source = [info(teacher="甲"), info(id=2, title="其他课", rating=5)]
    assert primary(relevant(course, source)) is None
    assert relevant(course, source)[0].relation == "teacher"
    source.append(info(id=3, code="OLD"))
    assert primary(relevant(course, source)).relation == "legacy"
    source.append(info(id=4, rating=4.3))
    assert primary(relevant(course, source)).rating == 4.3
    assert len(relevant(course, source)) == 2
    assert not relevant(row(teacher=""), source)


def test_quality():
    reviews = [
        Review(
            id=i, text="课程中每周有项目练习，老师讲解有条理，我自己动手制作了一个作品。" + str(i)
        )
        for i in range(1, 5)
    ]
    result = digest([info(reviews=reviews)])
    assert result.known == 4 and result.total == 5 and len(result.highlights) == 3
    assert "4/4" in str(result.summary)
    assert not digest([info(reviews=reviews[:2])]).summary
    assert digest([info(relation="teacher", reviews=reviews)]).from_other_courses


def test_interest():
    prefs = parse_interests(
        "想练习公开表达，看懂美术和哲学，还想动手做点东西，老师讲得好，给分无所谓。"
    )
    assert set(prefs.include) == {"美术", "哲学", "演讲沟通", "工程实践"}
    assert matches(row(), prefs) == ["工程实践"]
    assert not matches(row(), parse_interests("工程实践，不要机器人"))
    assert matches(row(name="大学生演讲与沟通"), parse_interests("UTJS")) == ["演讲沟通"]
    assert matches(row(name="日语（2）"), parse_interests("外语")) == ["语言"]
    assert matches(row(name="微观经济分析"), parse_interests("想学微观经济")) == ["微观经济"]


def test_no_truncation_and_two_people():
    rows = [row(section=f"EX11-{i}") for i in range(20)] + [row(section="X", teacher="无人评价")]
    catalog = Snapshot(term=TERM, kind="elective", rows=rows, source="tests")

    def generate(schedule, text):
        return build_advice(catalog, None, schedule, [], parse_interests(text), [info()])

    a = generate(
        Schedule(term=TERM, entries=[Commitment(day=2, start=2, end=3, weeks=[3], name="占用")]),
        "文学",
    )
    b = generate(Schedule(term=TERM), "机器人")
    assert len(a) == len(b) == 21 and a[0].status == "conflict" and not a[0].tags
    assert b[0].status == "available" and b[0].tags and b[-1].rating is None
    with pytest.raises(ValueError):
        generate(Schedule(term=PRIOR), "艺术")


def test_match_each_slot():
    a = row(term=PRIOR, capacity=None, enrolled=18)
    b = row(
        term=PRIOR,
        section="EX11-02",
        meetings=[Meeting(day=4, start=3, end=4, weeks=[2])],
        enrolled=35,
    )
    assert estimate(row(capacity=None, section="EX11-02"), [a, b]).last_count == 18


def test_official_crosswalk():
    x = Roll(TERM)
    x.add([["2026-2027", "2", "公共选修课", "EX11-01", "测试课"]] * 2)
    res = crosswalk(
        x,
        [
            {
                "课程号": "EX11",
                "教学班名称": "EX11-01",
                "课程名称": "测试课",
                "是否通识课": "否",
                "选课人数": 9,
            }
        ],
    )
    assert x.records == 2 and len(res.rows) == 1 and res.rows[0].enrolled == 9
    assert not crosswalk(x, []).complete
    with pytest.raises(RuntimeError):
        x.add([["2025-2026", "2", "公共选修课", "EX11-01", "测试课"]])
    assert record_count("1 - 15 共 4,564 条") == 4564
    assert record_count("1-15共194条") == 194
    assert record_count("加载中") is None


def test_cards():
    parsed = parse_card("/course/457", "EX11\n乙\n作品分析\n某学院\n2 学分\n通选\n4.8\n12 条点评")
    assert parsed.count == 12 and parsed.rating == 4.8
    assert parse_review("/review/623", "2025-2026-2", "文字", "3").id == 623
    assert parse_review("/account/44", "2024", "文字", "3") is None
