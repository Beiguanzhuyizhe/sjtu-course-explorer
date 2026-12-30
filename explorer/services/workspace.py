"""All course reads and exports are derived from the same profile and comparison pair."""

from __future__ import annotations

from collections import defaultdict
from hashlib import sha256

from ..domain.advice import Pick, build_advice
from ..domain.model import Kind, Section, Term, normalized
from ..domain.plans import key as plan_key
from ..domain.plans import reference, resolve_plans
from ..domain.reviews import digest, evidence_sentence, relevant
from ..storage.store import Store


def plans(store: Store, term: Term):
    snapshots = [p.current for k in ("elective", "general") if (p := store.pair(term, k))]
    return resolve_plans(snapshots, store.profile(term).planned, store.checks(term))


def list_courses(store: Store, term: Term, kind: Kind):
    pair = store.pair(term, kind)
    if not pair:
        return []
    person = store.profile(term)
    listings = store.listings()
    courses = build_advice(
        pair.current,
        pair.history,
        person.schedule,
        plans(store, term).active,
        person.interests,
        listings,
        set(pair.rating_status.results),
    )
    focus = person.focus_for(kind)
    teachers = defaultdict(list)
    for item in listings:
        teachers[normalized(item.teacher)].append(item)
    keys = {}
    for candidate in courses:
        if not candidate.tags:
            continue
        row = candidate.row
        matches = relevant(row, teachers[normalized(row.teacher)])
        source = [m for m in matches if m.relation != "teacher" and m.reviews]
        if not source:
            continue
        keys[row.section] = summary_key(row, focus, matches)
        sentence = evidence_sentence(source, focus)
        if sentence:
            candidate.reason = f"同课原评 · 「{sentence}」"
    cached = store.summaries(keys.values())
    for candidate in courses:
        summary = cached.get(keys.get(candidate.row.section, ""))
        if summary and summary.points:
            candidate.reason = "点评摘要 · " + summary.points[0]
    return courses


def get_section(store: Store, term: Term, pick: Pick) -> Section:
    data = store.pair(term, pick.kind)
    if data:
        for row in data.current.rows:
            if row.section == pick.section:
                return row
    raise ValueError("此教学班已不在当前开课表中，请刷新。")


def set_pick(store: Store, term: Term, pick: Pick, enabled: bool):
    person = store.profile(term)
    checks = store.checks(term)
    if enabled:
        item = get_section(store, term, pick)
        if item.time_uncertain or not item.meetings:
            raise ValueError("上课时间未确认，暂时无法试排。")
        checks.entries[plan_key(pick)] = reference(item)
        if pick not in person.planned:
            person.planned.append(pick)
    else:
        checks.entries.pop(plan_key(pick), None)
        person.planned = [p for p in person.planned if p != pick]
    store.put_profile(person, checks)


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
    options = relevant(row, store.listings(row.teacher))
    focus = person.focus_for(pick.kind)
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
            if normalized(x.name) == normalized(row.name)
            and (
                x.code == row.code
                or (row.teacher and normalized(row.teacher) == normalized(x.teacher))
            )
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
        "plans": saved.active,
        "pending": saved.pending,
        "version": store.version,
    }
