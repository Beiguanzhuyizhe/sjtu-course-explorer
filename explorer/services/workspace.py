"""All course reads and exports are derived from the same profile and comparison pair."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256

from ..connectors.deepseek import DEFAULT_MODEL
from ..domain.advice import Pick, build_advice
from ..domain.model import Kind, Section, Term, normalized
from ..domain.plans import ResolvedPlans, reference, resolve_plans
from ..domain.plans import key as plan_key
from ..domain.reviews import ReviewIndex, digest, evidence_sentence, relevant, review_evidence
from ..storage.store import Pair, Profile, Store


@dataclass
class TermData:
    person: Profile
    pairs: dict[Kind, Pair]
    plans: ResolvedPlans

    @classmethod
    def load(cls, store: Store, term: Term):
        person = store.profile(term)
        pairs = {k: p for k in ("elective", "general") if (p := store.pair(term, k))}
        plans = (
            resolve_plans([p.current for p in pairs.values()], person.planned, store.checks(term))
            if person.planned
            else ResolvedPlans()
        )
        return cls(person, pairs, plans)


def list_courses(store: Store, term: Term, kind: Kind, model=DEFAULT_MODEL):
    data = TermData.load(store, term)
    pair = data.pairs.get(kind)
    if not pair:
        return []
    person = data.person
    listings = ReviewIndex(store.listings())
    courses = build_advice(
        pair.current,
        pair.history,
        person.schedule,
        data.plans.active,
        person.interests,
        listings,
        set(pair.rating_status.results),
    )
    focus = person.focus_for(kind)
    keys = {}
    for candidate in courses:
        if not candidate.tags:
            continue
        row = candidate.row
        matches = listings.for_row(row)
        source = [m for m in matches if m.relation != "teacher" and m.reviews]
        if not source:
            continue
        keys[row.section] = summary_key(row, focus, matches, model)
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
    return _find(store.pair(term, pick.kind), pick)


def _find(data: Pair | None, pick: Pick) -> Section:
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


def summary_key(row: Section, focus: str, items, model=DEFAULT_MODEL):
    chosen = [(source.id, source.relation, r.id, r.text) for source, r in review_evidence(items)]
    fields = ["reviews-v2", model, row.code, row.name, row.teacher, focus, chosen]
    return sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def detail(store: Store, term: Term, pick: Pick, model=DEFAULT_MODEL):
    pair = store.pair(term, pick.kind)
    row = _find(pair, pick)
    person = store.profile(term)
    options = relevant(row, store.listings(row.teacher))
    focus = person.focus_for(pick.kind)
    info = digest(options, focus)
    key = summary_key(row, focus, options, model)
    cached = store.summary(key)
    if cached and info.known >= 3:
        info.summary = cached.points
        info.source = "DeepSeek"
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
    data = TermData.load(store, term)
    person = data.person
    saved = data.plans
    tables = {}
    for kind, pair in data.pairs.items():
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
