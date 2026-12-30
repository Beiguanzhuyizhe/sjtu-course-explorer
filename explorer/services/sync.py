"""Cancellable, read-only jobs. Only commit a coherent pair of semesters per category."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import suppress
from typing import Literal

from playwright.async_api import Error
from pydantic import Field

from ..connectors.community import Community
from ..connectors.school import SourceError
from ..connectors.session import reader
from ..domain.model import Kind, Record, Section, Term, now
from ..domain.reviews import relevant
from ..storage.store import Pair, SearchStatus, Store
from .catalog import signature
from .connection import Connection
from .rosters import refresh_catalogs, update_opened


class Request(Record):
    term: Term
    kinds: list[Kind] = Field(min_length=1, max_length=2)
    mode: Literal["all", "numbers", "ratings", "resume", "visible"] = "all"


class Job(Record):
    running: bool = False
    term: str = ""
    message: str = ""
    warnings: list[str] = Field(default_factory=list)
    error: str = ""
    revision: int = 0

    def finish(self, *, cancelled: bool = False):
        if not self.running:
            return
        if self.error:
            self.message = "查询未完成"
        elif cancelled:
            self.message = "已停止查询，已完成的数据仍保留。"
        self.running = False
        self.revision += 1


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
        if self.job.running or self.review_lock.locked():
            raise ValueError("已有查询在进行中。")
        req = req.model_copy(update={"kinds": list(dict.fromkeys(req.kinds))})
        self.connection.require(
            school=req.mode in ("all", "numbers", "visible"),
            community=req.mode in ("resume", "ratings"),
        )
        self.job = Job(
            running=True, term=req.term, message="正在准备查询", revision=self.job.revision + 1
        )
        self.task = asyncio.create_task(self.run(req))

    async def cancel(self):
        task, job = self.task, self.job
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        # Cancelling a task before its first step skips the coroutine's finally.
        job.finish(cancelled=True)

    async def run(self, req: Request):
        try:
            if req.mode == "visible":
                totals = await update_opened(self.connection, self.store, req.term, req.kinds)
                self.job.message = "自主选课页面" + totals.describe() + "。其余班级保持原记录。"
                return
            if req.mode in ("all", "numbers"):
                req.kinds = await refresh_catalogs(
                    self.connection,
                    self.store,
                    req.term,
                    req.kinds,
                    reuse=req.mode == "numbers",
                    report=self.message,
                    warn=self.warn,
                )
                self.job.revision += 1
            if req.mode in ("all", "ratings", "resume"):
                if self.connection.status.community:
                    await self.ratings(req)
                else:
                    self.warn("尚未登录选课社区，可在连接后单独更新评分。")
            self.job.message = "查询完成"
        except asyncio.CancelledError:
            self.job.finish(cancelled=True)
            raise
        except (SourceError, ValueError, RuntimeError) as exc:
            self.job.error = (
                str(exc)[:165]
                if isinstance(exc, (SourceError, ValueError)) and len(str(exc)) < 165
                else "连接未能完成，请检查独立登录窗口和网络。"
            )
        except Error:
            self.job.error = "站点未能响应，请检查登录窗口并重试。"
        except (OSError, LookupError, TypeError, sqlite3.Error):
            self.job.error = "本次查询未完成，保留了已核对的记录。"
        finally:
            self.job.finish()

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
                await self._rate_pair(client, pair, saved, resume=req.mode == "resume")

    async def _rate_pair(self, client: Community, pair: Pair, saved: dict, *, resume: bool):
        rows = {signature(r): r for r in pair.current.rows if r.teacher}
        checked = set(pair.rating_status.results).intersection(rows) if resume else set()
        last_saved = None

        def checkpoint():
            nonlocal last_saved
            if last_saved == len(checked):
                return
            pair.rating_status = SearchStatus(
                results=sorted(checked), complete=bool(rows) and len(checked) == len(rows)
            )
            self.store.put_pair(pair)
            self.job.revision += 1
            last_saved = len(checked)

        try:
            for i, (key, row) in enumerate(rows.items(), 1):
                if key in checked:
                    continue
                await self.message(f"核对社区评分 {i} / {len(rows)}　{row.name}")
                await self._match(client, row, saved)
                checked.add(key)
                if i % 5 == 0:
                    checkpoint()
        finally:
            checkpoint()

    async def _match(self, client: Community, row: Section, saved: dict):
        self.connection.require(community=True)
        async with self.review_lock:
            items = await client.match(row)
            self.connection.require(community=True)
            for item in items:
                old = saved.get(item.id)
                if (
                    old
                    and not item.reviews
                    and old.count <= item.count
                    and (item.title, item.teacher) == (old.title, old.teacher)
                ):
                    item.reviews = old.reviews
                saved[item.id] = item
            self.store.save_listings(items)

    async def read_reviews(self, row: Section, force: bool = False):
        if not row.teacher:
            raise ValueError("教务尚未提供任课教师，无法核对点评。")
        if self.job.running or self.review_lock.locked():
            raise ValueError("正在读取其他课程，请稍后重试。")
        ctx = self.connection.require(community=True)
        async with self.review_lock, reader(ctx) as page:
            catalog = self.store.listings(row.teacher)
            known = relevant(row, catalog)
            client = Community(page)
            pair = self.store.pair(row.term, row.kind)
            key = signature(row)
            searched = bool(pair and key in pair.rating_status.results)
            lookup = force or not known or not searched
            items = await client.match(row) if lookup else known
            if not items and known:
                raise SourceError("本次没有找到原先的社区课程，已保留原有点评。")
            # A failed second page or listing must not erase the previous reviews.
            ready = []
            for item in items:
                if item.count and (force or len(item.reviews) < item.count):
                    self.connection.require(community=True)
                    item = await client.details(item)
                    if len(item.reviews) < item.count:
                        raise SourceError("社区点评尚未读取完整，请稍后重试。")
                ready.append(item)
            self.connection.require(community=True)
            self.store.save_listings(ready)
            if lookup and pair and not searched:
                status = pair.rating_status
                status.results.append(key)
                status.observed = now()
                status.complete = {signature(x) for x in pair.current.rows if x.teacher}.issubset(
                    status.results
                )
                self.store.put_pair(pair)
