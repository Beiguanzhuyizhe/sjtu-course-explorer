"""Synthetic authenticated sources: absence, change and cancellation have distinct outcomes."""

import asyncio
from types import SimpleNamespace

import pytest

from explorer.connectors.progress import Roll
from explorer.connectors.school import SourceError
from explorer.connectors.seat_counts import Counts
from explorer.connectors.seat_feed import SeatFeed
from explorer.domain.model import Listing, Review, now
from explorer.services import rosters
from explorer.services import sync as jobs
from explorer.services.workspace import list_courses
from explorer.storage.store import Store

TERM = "2026-2027-2"
PAST = "2025-2026-2"
ELECTIVE = "elective"
GENERAL = "general"


def entry(term, code, count, name="手工实验", teacher="甲老师", general=False):
    return {
        "教学班名称": f"({term})-{code}-01",
        "课程号": code,
        "课程名称": name,
        "是否通识课": "是" if general else "否",
        "选课人数": str(count),
        "任课教师": teacher,
        "上课时间": "星期二第9-10节{2-7周}",
        "通识课归属模块": "自然科学" if general else "",
    }


def general(term, count):
    return entry(term, "GE1001", count, "科学实验", general=True)


class Page:
    async def close(self):
        pass


class School:
    def __init__(self):
        self.current = [entry(TERM, "EX101", 6), general(TERM, 17)]
        self.past = [entry(PAST, "EX101", 58), general(PAST, 53)]
        self.autonomous = {}
        self.pages = []
        self.seats = SeatFeed()
        self.calls = []
        self.status = SimpleNamespace(community=True)
        self.ok = True
        self.drop_on_refresh = False
        self.has_roll = True

    def require(self, **kwargs):
        if not self.ok:
            raise SourceError("授权过期")
        return self

    async def refresh(self):
        if self.drop_on_refresh:
            self.ok = False

    async def new_page(self):
        return Page()

    async def progress(self, ctx):
        if not self.has_roll:
            raise SourceError("没有目录")
        return Page()

    async def public(self, page, term, callback):
        roll = Roll(term)
        for row in self.current:
            if row["课程号"].startswith("EX"):
                roll.add([[term[:-2], term[-1], "公共选修课", row["教学班名称"], row["课程名称"]]])
        return roll

    async def query(self, page, term, *, general_only, progress):
        self.calls.append((term, general_only))
        rows = self.current if term == TERM else self.past
        if isinstance(rows, Exception):
            raise rows
        return rows

    async def visible(self, page, kinds):
        return self.autonomous, ""

    async def opened(self, ctx):
        return self.autonomous.get(ELECTIVE, [])


@pytest.fixture()
def setup(tmp_path, monkeypatch):
    school = School()
    for name, method in [
        ("progress_page", school.progress),
        ("public_sections", school.public),
        ("query_timetable", school.query),
        ("visible_seats", school.visible),
        ("opened_tables", school.opened),
    ]:
        monkeypatch.setattr(rosters, name, method)
    storage = Store(tmp_path)
    return school, storage, jobs.Sync(storage, school)


async def go(sync, mode="numbers", kinds=(ELECTIVE, GENERAL)):
    sync.start(jobs.Request(term=TERM, kinds=list(kinds), mode=mode))
    await sync.task
    assert not sync.job.running
    return sync.job


def test_refresh_both_and_recheck_missing_history(setup):
    school, store, sync = setup

    async def run():
        assert not (await go(sync)).error
        assert school.calls == [(TERM, False), (PAST, False)]
        assert list_courses(store, TERM, GENERAL)[0].seats.free == 38
        assert list_courses(store, TERM, ELECTIVE)[0].seats.free == 54
        school.current[0]["选课人数"] = "60"
        await go(sync)
        assert len(school.calls) == 3
        assert list_courses(store, TERM, ELECTIVE)[0].status == "full"
        school.current.append(entry(TERM, "EX102", 9, "第二门课"))
        school.past.append(entry(PAST, "EX102", 53, "第二门课"))
        await go(sync)
        assert len(school.calls) == 5
        assert {c.row.code: c.seats.free for c in list_courses(store, TERM, ELECTIVE)} == {
            "EX101": 0,
            "EX102": 46,
        }
        assert not store.pair(PAST, ELECTIVE)
        assert not (await go(sync, kinds=(GENERAL,))).error
        assert school.calls[-1] == (TERM, True)

    asyncio.run(run())


def test_school_failure_never_replaces_prior_snapshot(setup):
    school, store, sync = setup

    async def run():
        await go(sync)
        original = store.pair(TERM, ELECTIVE)
        school.has_roll = False
        school.current[0]["选课人数"] = "70"
        result = await go(sync, kinds=(ELECTIVE,))
        assert result.error and store.pair(TERM, ELECTIVE) == original
        school.has_roll = True
        school.drop_on_refresh = True
        assert "授权过期" in (await go(sync)).error
        assert store.pair(TERM, ELECTIVE) == original
        school.drop_on_refresh = False
        school.ok = True
        school.current = []
        assert "没有返回" in (await go(sync)).error
        school.current = SourceError("分页不全")
        assert "分页不全" in (await go(sync, kinds=(GENERAL,))).error
        assert store.pair(TERM, ELECTIVE) == original
        school.current = [entry(TERM, "EX101", 11)]
        school.past = SourceError("历史暂不可用")
        school.status.community = False
        result = await go(sync, "all", (ELECTIVE,))
        assert not result.error and result.warnings
        assert store.pair(TERM, ELECTIVE).history == original.history
        assert list_courses(store, TERM, ELECTIVE)[0].seats.free == 49

    asyncio.run(run())


def test_visible_rows_update_only_exact_sections(setup):
    school, store, sync = setup

    async def run():
        await go(sync)
        retained = store.pair(TERM, GENERAL)
        before = store.pair(TERM, ELECTIVE).current.observed
        school.autonomous = {
            ELECTIVE: [
                {
                    "heads": ["教学班名称", "余量", "是否可选"],
                    "rows": [
                        [f"({TERM})-EX101-01", "13", "否"],
                        [f"({PAST})-EX101-01", "25", "是"],
                    ],
                }
            ]
        }
        result = await go(sync, "visible")
        assert not result.error and "1 个班" in result.message
        assert len(school.calls) == 2 and store.pair(TERM, GENERAL) == retained
        assert store.pair(TERM, ELECTIVE).current.observed == before
        row = list_courses(store, TERM, ELECTIVE)[0]
        assert row.seats.basis == "official" and row.seats.free == 13 and row.status == "blocked"
        school.autonomous = {}
        assert (await go(sync, "visible")).error
        assert list_courses(store, TERM, ELECTIVE)[0].seats.free == 13
        await go(sync)
        assert list_courses(store, TERM, ELECTIVE)[0].seats.basis == "historical"

    asyncio.run(run())


def test_joined_capacity_used_in_both_sync_paths(setup, monkeypatch):
    school, store, sync = setup
    observed = now()
    rows = [Counts(f"({TERM})-EX101-01", "EX101", "手工实验", 35, 40, observed)]

    async def read(pages):
        return rows

    monkeypatch.setattr(school.seats, "read", read)

    async def run():
        result = await go(sync)
        assert not result.error
        a = list_courses(store, TERM, ELECTIVE)[0]
        assert (a.seats.free, a.seats.basis) == (5, "calculated")
        assert a.row.source == "自主选课 · 教学班详情" and a.row.observed == observed
        assert a.seats.last_count == 58
        assert list_courses(store, TERM, GENERAL)[0].seats.basis == "historical"

        rows[:] = [Counts(f"({TERM})-EX101-01", "EX101", "手工实验", 40, 40, now())]
        manual = await go(sync, "visible")
        assert not manual.error and "1 个班" in manual.message
        assert list_courses(store, TERM, ELECTIVE)[0].status == "full"
        saved = store.pair(TERM, ELECTIVE)
        rows.clear()
        assert (await go(sync, "visible")).error
        assert store.pair(TERM, ELECTIVE) == saved

    asyncio.run(run())


class Catalog:
    def __init__(self, page):
        self.failed = False
        self.started = asyncio.Event()
        self.block = False
        self.seen = []

    async def match(self, row):
        self.seen.append(row.code)
        if self.block and len(self.seen) == 2:
            self.started.set()
            await asyncio.Event().wait()
        return [
            Listing(
                id=int(row.code[2:]),
                code=row.code,
                title=row.name,
                teacher=row.teacher,
                count=1,
                rating=5,
            )
        ]

    async def details(self, item):
        if self.failed:
            raise SourceError("社区暂不可用")
        return item.model_copy(update={"reviews": [Review(id=1, text="授课内容很丰富")]})


def test_cancel_resume_and_retain_details_on_error(setup, monkeypatch):
    _, store, sync = setup

    async def run():
        await go(sync)
        source = Catalog(None)
        source.block = True
        monkeypatch.setattr(jobs, "Community", lambda _: source)
        req = jobs.Request(term=TERM, kinds=[ELECTIVE, GENERAL], mode="ratings")
        sync.start(req)
        with pytest.raises(ValueError):
            sync.start(req)
        await asyncio.wait_for(source.started.wait(), timeout=4)
        await sync.cancel()
        assert not sync.job.running and "已停止" in sync.job.message
        assert store.pair(TERM, ELECTIVE).rating_status.complete
        assert not store.pair(TERM, GENERAL).rating_status.complete
        source.block = False
        source.seen.clear()
        await go(sync, "resume")
        assert source.seen == ["GE1001"]
        item = list_courses(store, TERM, ELECTIVE)[0]
        assert item.rating == 5 and item.checked
        await sync.read_reviews(item.row)
        assert any(x.reviews for x in store.listings("甲老师"))
        source.failed = True
        with pytest.raises(SourceError):
            await sync.read_reviews(item.row, True)
        assert any(x.reviews for x in store.listings())
        store.clear()
        assert not store.listings("甲老师")

    asyncio.run(run())


def test_cancel_before_task_starts_is_terminal_and_idempotent(setup):
    school, _, sync = setup

    async def run():
        sync.start(jobs.Request(term=TERM, kinds=[GENERAL], mode="numbers"))
        await sync.cancel()
        assert not sync.job.running and "已停止" in sync.job.message
        assert sync.job.revision == 2 and school.calls == []
        await sync.cancel()
        assert sync.job.revision == 2
        await go(sync)
        done = sync.job.model_copy(deep=True)
        await sync.cancel()
        assert sync.job == done and done.message == "查询完成"

    asyncio.run(run())


@pytest.mark.parametrize("completed", [1, 4, 5, 6])
def test_resume_after_checkpoint(setup, monkeypatch, completed):
    school, store, sync = setup
    school.current = [entry(TERM, f"EX{200 + i}", 10, f"样例{i}") for i in range(7)]
    seen = []

    async def run():
        await go(sync, kinds=[ELECTIVE])
        blocked = asyncio.Event()

        async def match(row):
            if len(seen) == completed and not blocked.is_set():
                blocked.set()
                await asyncio.Event().wait()
            seen.append(row.code)
            return []

        monkeypatch.setattr(jobs, "Community", lambda _: SimpleNamespace(match=match))
        sync.start(jobs.Request(term=TERM, kinds=[ELECTIVE], mode="ratings"))
        await asyncio.wait_for(blocked.wait(), 3)
        await sync.cancel()
        saved = store.pair(TERM, ELECTIVE).rating_status
        assert len(saved.results) == completed and not saved.complete
        await go(sync, "resume", [ELECTIVE])
        assert len(set(seen)) == len(seen) == 7
        assert store.pair(TERM, ELECTIVE).rating_status.complete

    asyncio.run(run())
