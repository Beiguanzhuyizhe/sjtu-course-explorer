"""One calculation pipeline for the website, CLI and exported tables."""

from __future__ import annotations

from collections import defaultdict
from typing import Literal

from pydantic import Field

from .interests import Preferences, evidence, matches
from .model import (
    Commitment,
    Listing,
    Record,
    Schedule,
    Seats,
    Section,
    Snapshot,
    normalized,
    prior,
)
from .reviews import ReviewIndex, primary
from .schedule import conflicts
from .seats import estimate

Status = Literal["available", "full", "conflict", "uncertain", "blocked"]


class Pick(Record):
    kind: Literal["general", "elective"]
    section: str = Field(min_length=1, max_length=200)


class Candidate(Record):
    row: Section
    seats: Seats
    status: Status
    conflicts: list[str]
    rating: float | None
    count: int
    listing: int | None
    relation: str
    tags: list[str]
    reason: str
    planned: bool
    checked: bool


def as_entries(s: Section) -> list[Commitment]:
    return [Commitment(name=s.name, **slot.model_dump()) for slot in s.meetings]


def classify(row: Section, seats: Seats, blocks: list[str]) -> Status:
    if row.eligibility == "no":
        return "blocked"
    if blocks:
        return "conflict"
    if seats.free == 0:
        return "full"
    if row.time_uncertain or not row.meetings or seats.free is None:
        return "uncertain"
    return "available"


def build_advice(
    current: Snapshot,
    history: Snapshot | None,
    schedule: Schedule,
    planned: list[Section],
    prefs: Preferences,
    catalog: list[Listing] | ReviewIndex,
    searched: set[tuple[str, str, str]] | None = None,
) -> list[Candidate]:
    if current.term != schedule.term or any(s.term != current.term for s in planned):
        raise ValueError("课表或试排的学期与课程学期不一致")
    if history and (history.term != prior(current.term) or history.kind != current.kind):
        raise ValueError("对照表必须为上年同期同一类别")
    by_name = defaultdict(list)
    for h in history.rows if history else []:
        by_name[normalized(h.name)].append(h)
    reviews = catalog if isinstance(catalog, ReviewIndex) else ReviewIndex(catalog)
    # Expand each teaching period once. Only a planned row needs the self exclusion.
    slots = {(p.kind, p.section): as_entries(p) for p in planned}
    all_entries = schedule.entries + [slot for group in slots.values() for slot in group]
    built = []
    for row in current.rows:
        seats = estimate(row, by_name[normalized(row.name)])
        key = (row.kind, row.section)
        kept = key in slots
        entries = all_entries
        if kept:
            entries = schedule.entries + [
                slot for owner, group in slots.items() if owner != key for slot in group
            ]
        blocks = conflicts(row.meetings, entries)
        options = reviews.for_row(row)
        item = primary(options)
        tags = matches(row, prefs)
        built.append(
            Candidate(
                row=row,
                seats=seats,
                conflicts=blocks,
                rating=item.rating if item else None,
                count=item.count if item else 0,
                listing=item.id if item else None,
                relation=item.relation if item else ("teacher" if options else "none"),
                status=classify(row, seats, blocks),
                tags=tags,
                reason=evidence(row, tags),
                planned=kept,
                checked=bool(item) or (row.code, row.name, row.teacher) in (searched or set()),
            )
        )
    return sorted(
        built,
        key=lambda item: (
            item.rating is None,
            -(item.rating or 0),
            -item.count,
            -(item.seats.free or 0),
            item.row.name,
            item.row.section,
        ),
    )
