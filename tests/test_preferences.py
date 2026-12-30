"""Regression checks for the two course types, source labels and learning preferences."""

import asyncio

from explorer.connectors.catalog import read_catalog
from explorer.connectors.deepseek import DeepSeek
from explorer.connectors.progress import Roll, crosswalk
from explorer.domain.advice import Pick
from explorer.domain.interests import matches, parse_interests
from explorer.domain.model import Listing, Review
from explorer.domain.reviews import evidence_sentence
from explorer.services.ai import InterestInput, save_interests
from explorer.services.workspace import detail, list_courses, summary_key
from explorer.storage.store import Pair, Store, Summary

TERM = "2026-2027-2"


def course(**changes):
    return {
        "课程号": "EX1001",
        "课程名称": "机器人实验",
        "教学班名称": f"({TERM})-EX1001-01",
        "任课教师": "AB170000001|陈老师",
        "选课备注": "通过动手制作，理解机器人原理。",
        "是否通识课": "是",
        "通识课归属模块": "工程科学与技术,艺术修养（2022）",
        **changes,
    }


def test_module_and_faculty():
    s = read_catalog([course()], TERM, "general", "校务")
    row = s.rows[0]
    assert row.teacher == "陈老师"
    assert row.modules == ["工程"]
    assert "艺术修养（2022）" in row.module_labels
    other = read_catalog(
        [course(通识课归属模块="艺术修养（2022）,艺术修养（专项）")], TERM, "general", "测试"
    )
    assert other.rows[0].modules == []
    t = read_catalog(
        [course(课程名称="表达训练", 选课备注="安排学生上台发言，作演讲训练。")],
        TERM,
        "general",
        "测试",
    )
    assert matches(t.rows[0], parse_interests("演讲与沟通")) == ["演讲沟通"]


def test_offering_without_time_still_has_credits():
    roll = Roll(TERM)
    roll.add([["2026-2027", "2", "公共选修课", f"({TERM})-EX201-02", "实作专题", "3.0"]])
    row = crosswalk(roll, []).rows[0]
    assert row.credits == 3 and row.time_uncertain and row.enrolled is None


def test_focus_and_saved_evidence(tmp_path):
    store = Store(tmp_path)
    snap = read_catalog([course()], TERM, "general", "测试")
    store.put_pair(Pair(current=snap))
    row = snap.rows[0]
    listing = Listing(
        id=42,
        title=row.name,
        code=row.code,
        teacher=row.teacher,
        count=3,
        reviews=[
            Review(
                id=i + 1,
                text=f"老师讲解特别有条理，现场做的实践项目有收获。每周的作业需要{i}小时。",
            )
            for i in range(3)
        ],
    )
    store.save_listings([listing])
    assert "讲解" in evidence_sentence([listing], "learning")
    assert "作业" in evidence_sentence([listing], "workload")
    assert not evidence_sentence([listing.model_copy(update={"relation": "teacher"})], "learning")

    def save(kind, focus):
        asyncio.run(
            save_interests(
                store, TERM, DeepSeek(), InterestInput(kind=kind, focus=focus, text="机器人")
            )
        )

    save("elective", "learning")
    assert store.profile(TERM).focus_for("general") == "workload"
    assert "作业" in list_courses(store, TERM, "general")[0].reason
    k = summary_key(row, "workload", [listing])
    store.save_summary(k, Summary(points=["这项作业平均要花一定时间。"], fingerprint=k))
    assert "平均" in list_courses(store, TERM, "general")[0].reason
    pick = Pick(kind="general", section=row.section)
    assert detail(store, TERM, pick)["digest"].source == "DeepSeek"
    save("general", "balanced")
    assert store.profile(TERM).focus_for("elective") == "learning"
    assert store.profile(TERM).focus_for("general") == "balanced"
    assert detail(store, TERM, pick)["digest"].source == "本地统计"


def test_conflicting_review_bodies_use_same_source_for_summary_and_excerpt(tmp_path):
    from types import SimpleNamespace

    from explorer.domain.reviews import digest, relevant
    from explorer.services.ai import summarize

    store = Store(tmp_path)
    snap = read_catalog([course()], TERM, "general", "fixture")
    store.put_pair(Pair(current=snap))
    row = snap.rows[0]
    pick = Pick(kind=row.kind, section=row.section)

    def item(i, code, ids):
        return Listing(
            id=i,
            code=code,
            title=row.name,
            teacher=row.teacher,
            count=len(ids),
            reviews=[Review(id=n, text=f"作业要求明确，合成版本{i}，示例{n}") for n in ids],
        )

    direct = item(8, row.code, [1, 2])
    older = item(1, "OTHER", [3, 1])
    store.save_listings([older, direct])
    options = relevant(row, [older, direct])
    calls = []
    client = SimpleNamespace(
        model="test-v1", summarize=lambda texts, focus: calls.append(texts) or ["合成结果"]
    )
    asyncio.run(summarize(store, TERM, pick, client))
    assert calls == [[direct.reviews[0].text, direct.reviews[1].text, older.reviews[0].text]]
    assert {e.review.text for e in digest(options).highlights} == set(calls[0])
    assert detail(store, TERM, pick, client.model)["digest"].summary == ["合成结果"]
    assert detail(store, TERM, pick, "test-v2")["digest"].source == "本地统计"
    key = summary_key(row, "workload", options)
    direct.reviews.reverse()
    store.save_listings([direct])
    asyncio.run(summarize(store, TERM, pick, client))
    assert len(calls) == 1
    assert summary_key(row, "workload", list(reversed(options))) == key
    direct.reviews[0].text = "不同的正文"
    assert summary_key(row, "workload", options) != key
