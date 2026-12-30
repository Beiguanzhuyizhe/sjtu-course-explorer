"""Match ratings by course and teacher, then select evidence for a readable detail view."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

from pydantic import Field

from .model import Listing, Record, Review, Section, normalized

TAGS = {
    "讲授": r"讲解|举例|讲(得|的)|讲授|深入浅出|课堂|授课|条理|启发|生动|故事|思路|讨论|讲课|照本宣科|板书|案例|反馈",
    "收获": r"学到|收获|理解|认识|视野|入门|掌握|训练|学会|思考|受益|启发|有用|成长|读懂|锻炼|基础知识|有趣",
    "实践": r"实操|实践|实作|作品|自己做|制作|实验|动手|上台|演示|上机|展示|项目|工作坊|调研|工坊|实习|练习|汇报",
    "负担": r"每周|作业|时间|小时|工作量|任务|点名|签到|考勤|轻松|压力|论文|课后|耗时|pre\b|大作业|随堂",
    "考核": r"给分|成绩|分数|考试|开卷|闭卷|考核|平时分|期末|测验|百分|优秀|评分|[6789]\d\s*分|[89]0\+",
    "提醒": r"注意|不适合|劝退|慎选|不推荐|缺点|遗憾|避雷|门槛|基础要求|失望|枯燥|听不懂|不建议|学不到|水课",
}
PATTERNS = {key: re.compile(pattern, re.IGNORECASE) for key, pattern in TAGS.items()}
Focus = Literal["learning", "workload", "balanced"]
PREFERRED = {
    "learning": ("讲授", "收获", "实践"),
    "workload": ("负担", "考核"),
    "balanced": tuple(TAGS),
}


def relate(row: Section, item: Listing) -> Listing:
    if not row.teacher or normalized(item.teacher) != normalized(row.teacher):
        value = "different"
    elif normalized(item.title) != normalized(row.name):
        value = "teacher"
    elif normalized(item.code) == normalized(row.code):
        value = "exact"
    else:
        value = "legacy"
    return item.model_copy(update={"relation": value})


def relevant(row: Section, catalog: Iterable[Listing]) -> list[Listing]:
    options = {
        i.id: relate(row, i)
        for i in catalog
        if i.teacher and normalized(i.teacher) == normalized(row.teacher)
    }
    direct = [i for i in options.values() if i.relation in ("exact", "legacy")]

    # Do not fill an unrelated course's score into the rating column.
    def key(i):
        return (i.relation == "exact", i.count, i.rating or 0, i.id)

    result = sorted(direct, key=key, reverse=True)
    if not any(item.count or item.reviews for item in result):
        other = [i for i in options.values() if i.relation == "teacher" and (i.count or i.reviews)]
        result.extend(sorted(other, key=key, reverse=True))
    return result


class ReviewIndex:
    """One request's teacher index and matches shared by scoring and excerpts."""

    def __init__(self, catalog: Iterable[Listing]):
        self.by_teacher: dict[str, list[Listing]] = {}
        self.matches: dict[tuple[str, str, str], list[Listing]] = {}
        for listing in catalog:
            self.by_teacher.setdefault(normalized(listing.teacher), []).append(listing)

    def for_row(self, row: Section) -> list[Listing]:
        if not row.teacher or not self.by_teacher:
            return []
        key = (row.code, row.name, row.teacher)
        if key not in self.matches:
            self.matches[key] = relevant(row, self.by_teacher.get(normalized(row.teacher), []))
        return self.matches[key]


def primary(options: list[Listing]) -> Listing | None:
    direct = [i for i in options if i.relation in ("exact", "legacy")]
    return next((i for i in direct if i.rating is not None), next(iter(direct), None))


class Excerpt(Record):
    review: Review
    listing_id: int
    themes: list[str]


class Digest(Record):
    total: int = 0
    known: int = 0
    from_other_courses: bool = False
    highlights: list[Excerpt] = Field(default_factory=list)
    summary: list[str] = Field(default_factory=list)
    source: str = "本地统计"


def themes(text: str) -> list[str]:
    return [name for name, rx in PATTERNS.items() if rx.search(text)]


def _quality(entry: Excerpt, focus: Focus) -> float:
    body = entry.review.text
    relevant_count = len(set(entry.themes) & set(PREFERRED[focus]))
    detail = min(len(re.sub(r"[\W_]", "", body)), 850) / 110
    return (
        relevant_count * 2.6 + len(entry.themes) * 1.4 + detail + min(entry.review.likes, 10) * 0.12
    )


def sources(options: list[Listing]) -> list[Listing]:
    direct = [i for i in options if i.relation in ("exact", "legacy") and (i.count or i.reviews)]
    return direct or [i for i in options if i.relation == "teacher"]


def review_evidence(options: list[Listing]) -> list[tuple[Listing, Review]]:
    """Current course first, then use stable provenance, even on conflicting duplicate IDs."""
    chosen = {}
    ordered = sorted(sources(options), key=lambda i: (i.relation != "exact", i.id))
    for listing in ordered:
        for review in sorted(listing.reviews, key=lambda r: (r.id, r.text)):
            if review.text.strip():
                chosen.setdefault(review.id, (listing, review))
    return [chosen[k] for k in sorted(chosen)]


def evidence_sentence(source: list[Listing], focus: Focus) -> str:
    """Return a whole, attributed sentence without turning one review into a consensus."""
    priority = PREFERRED[focus]
    choices = []
    for listing, review in review_evidence(source):
        if listing.relation not in ("exact", "legacy"):
            continue
        for raw in re.split(r"(?<=[。！!?？])|\n+", review.text):
            text = raw.strip()
            if not 10 <= len(text) <= 94 or re.search(r"https?://|\d{7}", text):
                continue
            matched = sum(bool(PATTERNS[k].search(text)) for k in priority)
            if matched:
                score = (matched, listing.relation == "exact", min(len(text), 47))
                choices.append((score, text))
    return max(choices)[1] if choices else ""


def digest(options: list[Listing], focus: Focus = "learning") -> Digest:
    listings = sources(options)
    population = [
        Excerpt(review=review, listing_id=source.id, themes=themes(review.text))
        for source, review in review_evidence(listings)
    ]
    pool = sorted(population, key=lambda e: _quality(e, focus), reverse=True)
    picks = []
    while pool and len(picks) < 3:
        seen = {t for item in picks for t in item.themes}
        winner = max(pool, key=lambda e: _quality(e, focus) + len(set(e.themes) - seen) * 1.3)
        picks.append(winner)
        pool.remove(winner)
    result = Digest(
        total=sum(max(x.count, len(x.reviews)) for x in listings),
        known=len(population),
        highlights=picks,
        from_other_courses=bool(listings and listings[0].relation == "teacher"),
    )
    if len(population) < 3:
        return result
    result.summary = _summarize_themes(population, focus)
    return result


def _summarize_themes(population: list[Excerpt], focus: Focus):
    summary = []
    # Count reviews, not mentions, and use original sentences as evidence.
    # This also avoids assigning sentiment to an entire class from one quote.
    ordered = dict.fromkeys((*PREFERRED[focus], "提醒", *TAGS))
    used = set()
    for theme in ordered:
        tagged = [x for x in population if theme in x.themes]
        if not tagged:
            continue
        sentences = []
        for entry in tagged:
            for s in re.split(r"(?<=[。！!?？])|\n+", entry.review.text):
                text = s.strip()
                if 9 <= len(text) <= 109 and text not in used and PATTERNS[theme].search(text):
                    sentences.append((len(themes(text)) + min(65, len(text)) / 40, text))
        if sentences:
            sentence = max(sentences)[1]
            summary.append(f"{theme} · {len(tagged)}/{len(population)} 条提及　「{sentence}」")
            used.add(sentence)
        if len(used) >= 4:
            break
    if not summary:
        summary = [
            " · ".join(
                f"{key} {sum(key in item.themes for item in population)} 条"
                for key in PREFERRED[focus]
            )
        ]
    return summary
