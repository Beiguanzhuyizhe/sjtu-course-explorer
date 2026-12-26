"""Reconcile counts returned by the teaching portal's *candidate* section views.

The selected-course display is a different data set. No personal data, raw response
or internal section identifiers should leave the in-memory join.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from ..domain.model import Section, Snapshot, normalized, now
from .catalog import SECTION_TERM

ResponseKind = Literal["list", "detail"]
SOURCE = "自主选课 · 教学班详情"
MAX_AGE = 120  # seconds, both halves must be fresh on the same open page


def text(value: object) -> str:
    return str(value).strip() if type(value) in (int, str) else ""


def integer(value: object) -> int | None:
    v = text(value)
    return int(v) if re.fullmatch("[0-9]{1,5}", v) else None


@dataclass(frozen=True)
class _Half:
    section: str
    code: str
    name: str
    value: int
    received: float
    observed: str


@dataclass(frozen=True)
class Counts:
    section: str
    code: str
    name: str
    enrolled: int
    capacity: int
    observed: str


def _parse(kind: ResponseKind, record: dict, received: float, stamp: str) -> _Half | None:
    if kind == "detail":
        # jxbrs in old scripts is ambiguous. Zero limits are sometimes placeholders.
        value = integer(record.get("jxbrl"))
        if not value:
            return None
    else:
        figures = {
            integer(record[key])
            for key in ("yxzrs", "jxbxzrs")
            if record.get(key) not in (None, "")
        }
        if len(figures) != 1 or None in figures:
            return None
        value = figures.pop()
    section = text(record.get("jxbmc"))
    code = text(record.get("kch")).upper()
    name = text(record.get("kcmc"))
    if len(section) > 200 or len(code) > 64 or len(name) > 180:
        return None
    return _Half(section, code, name, value, received, stamp)


class SelectionCounts:
    """One instance per open selection frame. Pair only within one section ID."""

    def __init__(self):
        self._halves: dict[ResponseKind, dict[str, _Half]] = {"list": {}, "detail": {}}
        self._invalid_before: dict[ResponseKind, float] = {}

    def add(self, kind: ResponseKind, data: object, *, received: float) -> None:
        # Response bodies finish asynchronously. A delayed old reply must never
        # replace newer counts or resurrect a previous query after an error.
        if received < self._invalid_before.get(kind, 0):
            return
        if kind == "list" and isinstance(data, dict):
            data = data.get("tmpList")
        target = self._halves[kind]
        if not isinstance(data, list) or not data or len(data) > 10000:
            self._invalidate(kind, received)
            return
        stamp = now()
        batch: dict[str, _Half | None] = {}
        for row in data:
            if not isinstance(row, dict):
                continue
            key = text(row.get("jxb_id"))
            if not key or len(key) > 200:
                continue
            item = _parse(kind, row, received, stamp)
            if key in batch and batch[key] != item:
                item = None
            batch[key] = item
        self._expire(received)
        if not batch or len(target) + len(batch) > 20000:
            self._invalidate(kind, received)
            return
        for key, item in batch.items():
            if key in target and target[key].received > received:
                continue
            if item:
                target[key] = item
            else:
                target.pop(key, None)

    def _invalidate(self, kind: ResponseKind, received: float):
        self._invalid_before[kind] = received
        self._halves[kind] = {
            k: item for k, item in self._halves[kind].items() if item.received > received
        }

    def _expire(self, current: float):
        for group in self._halves.values():
            stale = [k for k, v in group.items() if current - v.received > MAX_AGE]
            for key in stale:
                del group[key]

    def read(self, current: float) -> list[Counts]:
        self._expire(current)
        result = []
        for key, a in self._halves["list"].items():
            b = self._halves["detail"].get(key)
            if not b or (a.section and b.section and a.section != b.section):
                continue
            section = a.section or b.section
            if not SECTION_TERM.search(section):
                continue
            if (a.code and b.code and a.code != b.code) or (
                a.name and b.name and normalized(a.name) != normalized(b.name)
            ):
                continue
            result.append(
                Counts(section, a.code or b.code, a.name or b.name, a.value, b.value, a.observed)
            )
        return result


def attach_counts(base: Snapshot, shown: Snapshot | None, counts: list[Counts]) -> Snapshot | None:
    """Supplement only sections in this term's roster. Explicit remaining seats take priority."""
    if shown and (shown.term, shown.kind) != (base.term, base.kind):
        raise ValueError("同一学期、同一类别的教学班才能核对人数")
    if not counts:
        return shown
    by_section = defaultdict(list)
    for item in counts:
        by_section[item.section].append(item)
    rows = {s.section: s for s in shown.rows} if shown else {}
    for ref in base.rows:
        matches = by_section.get(ref.section, [])
        if len(matches) != 1:
            continue
        found = matches[0]
        stamp = SECTION_TERM.search(found.section)
        if not stamp or stamp[0] != base.term:
            continue
        if (found.code and ref.code != found.code) or (
            found.name and normalized(ref.name) != normalized(found.name)
        ):
            continue
        prior = rows.get(ref.section)
        if prior and (
            prior.remaining is not None
            or prior.capacity not in (None, found.capacity)
            or prior.enrolled not in (None, found.enrolled)
        ):
            continue
        section = prior or Section(
            term=base.term, kind=base.kind, section=ref.section, code=ref.code, name=ref.name
        )
        rows[ref.section] = section.model_copy(
            update={
                "capacity": found.capacity,
                "enrolled": found.enrolled,
                "observed": found.observed,
                "source": SOURCE,
            }
        )
    if not rows:
        return None
    return Snapshot(
        term=base.term,
        kind=base.kind,
        rows=list(rows.values()),
        source=shown.source if shown else SOURCE,
    )
