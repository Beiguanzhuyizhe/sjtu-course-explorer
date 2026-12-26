"""All course reads and exports are derived from the same profile and comparison pair."""

from __future__ import annotations

from hashlib import sha256

from ..domain.advice import Pick, build_advice, planned_sections
from ..domain.model import Kind, Section, Term
from ..domain.reviews import digest, relevant
from ..storage.store import Store


def plans(store: Store, term: Term):
    snapshots = [p.current for k in ("elective", "general") if (p := store.pair(term, k))]
    return planned_sections(snapshots, store.profile(term).planned)


def list_courses(store: Store, term: Term, kind: Kind):
    pair = store.pair(term, kind)
    if not pair:
        return []
    person = store.profile(term)
    return build_advice(
        pair.current,
        pair.history,
        person.schedule,
        plans(store, term),
        person.interests,
        store.listings(),
        set(pair.rating_status.results),
    )


def get_section(store: Store, term: Term, pick: Pick) -> Section:
    data = store.pair(term, pick.kind)
    if data:
        for row in data.current.rows:
            if row.section == pick.section:
                return row
    raise ValueError("此教学班已不在当前开课表中，请刷新。")


def set_pick(store: Store, term: Term, pick: Pick, enabled: bool):
    person = store.profile(term)
    if enabled:
        item = get_section(store, term, pick)
        if item.time_uncertain or not item.meetings:
            raise ValueError("上课时间未确认，暂时无法试排。")
        if pick not in person.planned:
            person.planned.append(pick)
    else:
        person.planned = [p for p in person.planned if p != pick]
    store.put_profile(person)


def summary_key(row: Section, focus: str, items):
    fields = [row.code, row.name, row.teacher, focus]
    for item in items:
        fields.extend([str(item.id), item.relation])
        for review in item.reviews:
            fields.extend([str(review.id), review.text])
    return sha256("\n".join(fields).encode()).hexdigest()


def detail(store: Store, term: Term, pick: Pick):
    row = get_section(store, term, pick)
    person = store.profile(term)
    options = relevant(row, store.listings())
    focus = person.interests.focus
    info = digest(options, focus)
    key = summary_key(row, focus, options)
    cached = store.summary(key)
    if cached and info.known >= 3:
        info.summary = cached.points
        info.source = "DeepSeek"
    pair = store.pair(term, pick.kind)
    reference = (
        [
            {
                "section": x.section,
                "teacher": x.teacher,
                "code": x.code,
                "enrolled": x.enrolled,
                "when": x.when,
            }
            for x in pair.history.rows
            if x.code == row.code and x.name == row.name
        ]
        if pair and pair.history
        else []
    )
    return {
        "listings": [x.model_dump(exclude={"reviews"}) for x in options],
        "digest": info,
        "reference": reference,
    }


def overview(store: Store, term: Term):
    person = store.profile(term)
    saved = plans(store, term)
    tables = {}
    for kind in ("elective", "general"):
        pair = store.pair(term, kind)
        if not pair:
            continue
        src = pair.current
        tables[kind] = {
            "count": len(src.rows),
            "observed": src.observed,
            "source": src.source,
            "complete": src.complete,
            "warnings": src.warnings,
            "history": len(pair.history.rows) if pair.history else None,
            "reviewed": len(pair.rating_status.results),
            "rating_complete": pair.rating_status.complete,
            "rated_at": pair.rating_status.observed if pair.rating_status.results else None,
        }
    return {
        "term": term,
        "saved_terms": store.terms(),
        "profile": person,
        "tables": tables,
        "plans": saved,
    }
