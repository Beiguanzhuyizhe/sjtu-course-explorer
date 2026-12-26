"""Cancellable, read-only jobs. Only commit a coherent pair of semesters per category."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from typing import Literal

from playwright.async_api import BrowserContext, Error
from pydantic import Field

from ..connectors.community import Community
from ..connectors.progress import progress_page, public_sections
from ..connectors.school import SourceError, query_timetable
from ..connectors.selection import visible_seats
from ..domain.model import Kind, Record, Term, now, prior
from ..domain.reviews import relevant
from ..storage.store import SearchStatus, Store
from .catalog import comparative_rows, make_current, replace_current, signature
from .connection import Connection


class Request(Record):
    term: Term
    kinds: list[Kind] = Field(min_length=1, max_length=2)
    mode: Literal["all", "numbers", "ratings", "resume"] = "all"


class Job(Record):
    running: bool = False
    term: str = ""
    message: str = ""
    warnings: list[str] = Field(default_factory=list)
    error: str = ""
    revision: int = 0


@asynccontextmanager
async def reader(ctx: BrowserContext):
    page = await ctx.new_page()
    try:
        yield page
    finally:
        with suppress(Error):
            await page.close()


class Sync:
    def __init__(self, store: Store, connection: Connection):
        self.store = store
        self.connection = connection
        self.job = Job()
        self.task: asyncio.Task | None = None
        self.review_lock = asyncio.Lock()

    async def message(self, text: str):
        self.job.message = text

    def warn(self, text: str):
        if text not in self.job.warnings:
            self.job.warnings.append(text)

    def start(self, req: Request):
        if self.job.running:
            raise ValueError("已有查询在进行中。")
        req.kinds = list(dict.fromkeys(req.kinds))
        self.connection.require(
            school=req.mode in ("all", "numbers"), community=req.mode in ("resume", "ratings")
        )
        self.job = Job(
            running=True, term=req.term, message="正在准备查询", revision=self.job.revision + 1
        )
        self.task = asyncio.create_task(self.run(req))

    async def cancel(self):
        if self.task and not self.task.done():
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        self.job.running = False

    async def run(self, req: Request):
        try:
            if req.mode in ("all", "numbers"):
                await self.numbers(req)
            if req.mode in ("all", "ratings", "resume"):
                if self.connection.status.community:
                    await self.ratings(req)
                else:
                    self.warn("尚未登录选课社区，可在连接后单独更新评分。")
            self.job.message = "查询完成"
        except asyncio.CancelledError:
            self.job.message = "已停止查询，已完成的数据仍保留。"
            raise
        except (SourceError, ValueError, RuntimeError) as exc:
            self.job.error = (
                str(exc)[:165]
                if isinstance(exc, (SourceError, ValueError)) and len(str(exc)) < 165
                else "连接未能完成，请检查独立登录窗口和网络。"
            )
        except Error:
            self.job.error = "站点未能响应，请检查登录窗口并重试。"
        except (OSError, LookupError, TypeError):
            self.job.error = "本次查询未完成，保留了已核对的记录。"
        finally:
            self.job.running = False
            self.job.revision += 1

    async def numbers(self, req: Request):
        ctx = self.connection.require(school=True)
        await self.message("核对自主选课中的余量")
        seats = {}
        try:
            async with reader(ctx) as pg:
                seats, note = await visible_seats(pg, req.term, req.kinds)
                self.warn(note)
        except (Error, RuntimeError, ValueError):
            self.warn("自主选课页暂不可读，继续核对开课表。")
        roll = None
        if "elective" in req.kinds:
            await self.message("核对教学进度中的公共选修课")
            try:
                page = await progress_page(ctx)
                try:
                    roll = await public_sections(page, req.term, self.message)
                finally:
                    with suppress(Error):
                        await page.close()
            except (SourceError, Error):
                self.warn("未获取公共选修课目录。")
        general_only = "elective" not in req.kinds
        async with reader(ctx) as pg:
            raw = await query_timetable(
                pg, req.term, general_only=general_only, progress=self.message
            )
        past = []
        if req.mode != "numbers" or any(
            not (p := self.store.pair(req.term, k)) or not p.history for k in req.kinds
        ):
            try:
                async with reader(ctx) as pg:
                    past = await query_timetable(
                        pg, prior(req.term), general_only=general_only, progress=self.message
                    )
                if not past:
                    self.warn("上年同期没有可用数据。")
            except (RuntimeError, Error):
                self.warn("本次未取到上年同期数据。已有历史对照将保留。")
        updated = 0
        await self.connection.refresh()
        self.connection.require(school=True)
        for kind in req.kinds:
            try:
                current = make_current(kind, req.term, raw, roll, seats.get(kind))
                previous = self.store.pair(req.term, kind)
                history = (
                    comparative_rows(current, past)
                    if past
                    else (previous.history if previous else None)
                )
                if not history:
                    current.warnings.append("无上年同期数据，未作历史估算。")
                replace_current(self.store, current, history)
                self.job.revision += 1
                updated += 1
            except ValueError as e:
                self.warn(str(e)[:132])
        if not updated:
            raise SourceError(
                self.job.warnings[-1] if self.job.warnings else "本学期没有可用记录。"
            )

    async def ratings(self, req: Request):
        ctx = self.connection.require(community=True)
        saved = {x.id: x for x in self.store.listings()}
        async with reader(ctx) as page:
            client = Community(page)
            for kind in req.kinds:
                pair = self.store.pair(req.term, kind)
                if not pair:
                    self.warn("请先获取该学期的开课表。")
                    continue
                status = pair.rating_status if req.mode == "resume" else SearchStatus()
                checked = set(status.results)
                rows = {signature(x): x for x in pair.current.rows if x.teacher}
                try:
                    for i, (key, row) in enumerate(rows.items(), 1):
                        if key in checked:
                            continue
                        self.connection.require(community=True)
                        await self.message(f"核对社区评分 {i} / {len(rows)}　{row.name}")
                        async with self.review_lock:
                            items = await client.match(row)
                            for item in items:
                                old = saved.get(item.id)
                                if old and not item.reviews and old.count == item.count:
                                    item.reviews = old.reviews
                            self.store.save_listings(items)
                        checked.add(key)
                        if i % 5 == 0:
                            status.results = list(checked)
                            status.observed = now()
                            pair.rating_status = status
                            self.store.put_pair(pair)
                            self.job.revision += 1
                finally:
                    status.results = list(checked)
                    status.complete = bool(rows) and set(rows).issubset(checked)
                    status.observed = now()
                    pair.rating_status = status
                    self.store.put_pair(pair)
                    self.job.revision += 1

    async def read_reviews(self, row, force: bool = False):
        ctx = self.connection.require(community=True)
        async with self.review_lock, reader(ctx) as page:
            catalog = self.store.listings()
            items = relevant(row, catalog)
            client = Community(page)
            if not items or force:
                items = await client.match(row)
                self.store.save_listings(items)
            for item in items:
                if item.count and (force or len(item.reviews) < item.count):
                    self.connection.require(community=True)
                    result = await client.details(item)
                    self.store.save_listings([result])
