"""Join independently fetched semesters without deriving a class limit from current enrollment."""

from __future__ import annotations

from ..connectors.catalog import merge_updates, read_catalog
from ..connectors.progress import Roll, crosswalk
from ..domain.model import Kind, Section, Snapshot, normalized, prior
from ..storage.store import Pair, SearchStatus, Store


def comparative_rows(current: Snapshot, rows: list[dict]) -> Snapshot:
    term = prior(current.term)
    if current.kind == "general":
        return read_catalog(rows, term, "general", "上年同期 · 上课课程查询", allow_empty=True)
    # Retain only the courses relevant for this term. These are comparison
    # rows, never the authority for determining the current elective category.
    names = {normalized(s.name) for s in current.rows}
    data = [
        r
        for r in rows
        if r.get("是否通识课") == "否"
        and r.get("开课院系") != "研究生院"
        and normalized(r.get("课程名称", "")) in names
    ]
    return read_catalog(
        data, term, "elective", "上年同期 · 同名课程对照", scoped=True, allow_empty=True
    )


def general_catalog(rows: list[dict], term: str):
    return read_catalog(
        (r for r in rows if r.get("是否通识课") == "是"),
        term,
        "general",
        "上课课程查询 · 通识课",
        allow_empty=True,
    )


def make_current(
    kind: Kind, term: str, raw: list[dict], roll: Roll | None, selection: Snapshot | None
) -> Snapshot:
    if kind == "general":
        result = general_catalog(raw, term)
    elif roll and roll.term == term and roll.classes:
        result = crosswalk(roll, raw)
    elif selection and selection.rows:
        selection.complete = False
        selection.warnings.append("未获取教学进度目录，仅显示自主选课当前返回的教学班。")
        return selection
    else:
        raise ValueError("未获得本学期公共选修课目录。已保留原记录，可重新查询或导入通选课表。")
    if selection:
        result = merge_updates(result, selection)
    if not result.rows:
        raise ValueError("教务没有返回本学期的课程记录。已保留原记录，请检查学期或稍后再试。")
    return result


def signature(row: Section):
    return (row.code, row.name, row.teacher)


def replace_current(store: Store, current: Snapshot, history: Snapshot | None) -> Pair:
    old = store.pair(current.term, current.kind)
    state = SearchStatus()
    if old:
        state = old.rating_status
        valid = {signature(s) for s in current.rows if s.teacher}
        state.results = [k for k in state.results if k in valid]
        state.complete = bool(valid and valid.issubset(state.results))
    updated = Pair(current=current, history=history, rating_status=state)
    store.put_pair(updated)
    return updated


def import_snapshot(store: Store, term: str, snapshot: Snapshot, previous: bool) -> Pair:
    pair = store.pair(term, snapshot.kind)
    if previous:
        if not pair:
            raise ValueError("请先导入目标学期的开课表。")
        pair.history = snapshot
        store.put_pair(pair)
        return pair
    if term != snapshot.term:
        raise ValueError("开课表与选定学期不符")
    return replace_current(store, snapshot, pair.history if pair else None)
