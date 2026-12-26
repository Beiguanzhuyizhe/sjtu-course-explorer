"""Collect section rosters, reconcile the paired term, and prefer explicit school figures."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress

from playwright.async_api import Error

from ..connectors.catalog import merge_updates
from ..connectors.progress import Roll, progress_page, public_sections
from ..connectors.school import Progress, SourceError, query_timetable
from ..connectors.seat_counts import attach_counts
from ..connectors.selection import opened_tables, selection_rows, visible_seats
from ..connectors.session import reader
from ..domain.model import Kind, Snapshot, Term, prior
from ..storage.store import Pair, Store
from .catalog import comparative_rows, make_current, replace_current
from .connection import Connection

Warn = Callable[[str], None]


def need_history(pair: Pair | None, roll: Roll | None) -> bool:
    if not pair or not pair.history or not pair.history.rows:
        return True
    # Elective history is scoped to the classes offered this term.
    return bool(
        roll
        and pair.current.kind == "elective"
        and not set(roll.classes.values()).issubset({r.name for r in pair.current.rows})
    )


def history_for(
    current: Snapshot, previous: Pair | None, past: list[dict], warn: Warn
) -> Snapshot | None:
    saved = previous.history if previous else None
    if past:
        try:
            snapshot = comparative_rows(current, past)
            if snapshot.rows and snapshot.complete:
                return snapshot
        except ValueError:
            pass
        warn("上年同期没有可用的完整对照，已保留原有记录。")
    if not saved or not saved.rows:
        current.warnings.append("无上年同期数据，未作历史估算。")
    return saved


async def refresh_catalogs(
    connection: Connection,
    store: Store,
    term: Term,
    kinds: list[Kind],
    *,
    reuse: bool,
    report: Progress,
    warn: Warn,
):
    ctx = connection.require(school=True)
    roll = None
    if "elective" in kinds:
        await report("核对教学进度中的公共选修课")
        try:
            page = await progress_page(ctx)
            try:
                roll = await public_sections(page, term, report)
            finally:
                with suppress(Error):
                    await page.close()
        except (SourceError, Error):
            warn("未获取公共选修课目录。")
    general_only = "elective" not in kinds
    async with reader(ctx) as pg:
        raw = await query_timetable(pg, term, general_only=general_only, progress=report)
    if not raw:
        raise SourceError("教务没有返回该学期的开课表，已保留本机记录。")
    previous = {k: store.pair(term, k) for k in kinds}
    past = []
    if not reuse or any(need_history(p, roll) for p in previous.values()):
        try:
            async with reader(ctx) as pg:
                past = await query_timetable(
                    pg, prior(term), general_only=general_only, progress=report
                )
            if not past:
                warn("上年同期没有可用数据。")
        except (RuntimeError, Error):
            warn("本次未取到上年同期数据，已有历史对照将保留。")

    # Read the most time-sensitive figures last and match only within this term.
    await report("核对自主选课中的余量")
    tables = {}
    counts = []
    try:
        async with reader(ctx) as pg:
            tables, note = await visible_seats(pg, kinds)
            counts = await connection.seats.read([pg])
            if note and not counts:
                warn(note)
    except (Error, RuntimeError, ValueError):
        warn("自主选课页暂不可读，使用开课表和上年同期数据。")
    await connection.refresh()
    connection.require(school=True)
    updated = []
    last_error = ""
    for kind in kinds:
        try:
            current = make_current(kind, term, raw, roll)
        except ValueError as e:
            last_error = str(e)[:132]
            warn(last_error)
            continue
        if tables.get(kind) or counts:
            try:
                shown = selection_rows(tables.get(kind, []), term, kind, base=current)
                extra = attach_counts(current, shown, counts)
                if extra:
                    current = merge_updates(current, extra)
                    warn(f"自主选课核对了 {len(extra.rows)} 个班，未匹配班级仍按开课表计算。")
                else:
                    warn("自主选课页没有可按本学期完整班号核对的余量。")
            except ValueError:
                warn("自主选课表内有冲突数据，本类余量按开课表计算。")
        history = history_for(current, previous[kind], past, warn)
        replace_current(store, current, history)
        updated.append(kind)
    if not updated:
        raise SourceError(last_error or "本学期没有可用记录。")
    return updated


async def update_opened(connection: Connection, store: Store, term: Term, kinds: list[Kind]):
    ctx = connection.require(school=True)
    tables = await opened_tables(ctx)
    counts = await connection.seats.read(ctx.pages)
    if not tables and not counts:
        raise SourceError("请在专用窗口打开自主选课，点查询、展开教学班，再于两分钟内核对。")
    changes = []
    count = 0
    for kind in kinds:
        pair = store.pair(term, kind)
        if not pair:
            continue
        shown = selection_rows(tables, term, kind, base=pair.current)
        extra = attach_counts(pair.current, shown, counts)
        if not extra:
            continue
        fresh = merge_updates(pair.current, extra)
        # An update to a few rows must never change the age of the whole catalog.
        fresh.observed = pair.current.observed
        fresh.source = pair.current.source
        changes.append((fresh, pair.history))
        count += len(extra.rows)
    if not count:
        raise SourceError("已打开的表格未匹配本学期教学班或没有明确余量字段，原记录已保留。")
    await connection.refresh()
    connection.require(school=True)
    for fresh, history in changes:
        replace_current(store, fresh, history)
    return count
