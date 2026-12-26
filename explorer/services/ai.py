"""An optional language layer. Deterministic eligibility and time rules remain local."""

from __future__ import annotations

import asyncio

from pydantic import Field

from ..connectors.deepseek import AIError, DeepSeek
from ..domain.advice import Pick
from ..domain.interests import parse_interests
from ..domain.model import Kind, Record, Term
from ..domain.reviews import Focus, relevant
from ..storage.store import Store, Summary
from .workspace import get_section, summary_key


class InterestInput(Record):
    text: str = Field(max_length=1200)
    kind: Kind = "elective"
    focus: Focus = "learning"
    assist: bool = False


async def save_interests(store: Store, term: Term, ai: DeepSeek, request: InterestInput):
    notice = ""
    keywords = []
    if request.assist and request.text.strip():
        try:
            keywords = await asyncio.to_thread(ai.keywords, request.text)
        except AIError as exc:
            notice = str(exc) + "，已使用本机匹配。"
    profile = store.profile(term)
    if request.kind == "general":
        profile.general_focus = request.focus
    elective_focus = request.focus if request.kind == "elective" else profile.interests.focus
    prefs = parse_interests(request.text, elective_focus, keywords)
    profile.interests = prefs
    store.put_profile(profile)
    return {"interests": prefs, "notice": notice}


async def summarize(store: Store, term: Term, pick: Pick, client: DeepSeek):
    row = get_section(store, term, pick)
    focus = store.profile(term).focus_for(pick.kind)
    items = relevant(row, store.listings())
    usable = [i for i in items if i.relation != "teacher" and i.reviews]
    if not usable:
        usable = [i for i in items if i.relation == "teacher"]
    reviews = {r.id: r.text for i in usable for r in i.reviews if r.text.strip()}
    if len(reviews) < 3:
        return
    ref = summary_key(row, focus, items)
    if not store.summary(ref):
        brief = await asyncio.to_thread(client.summarize, list(reviews.values()), focus)
        store.save_summary(ref, Summary(points=brief, fingerprint=ref))
