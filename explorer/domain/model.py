from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

Kind = Literal["elective", "general"]
Module = Literal["艺术", "人文", "社科", "自科", "工程"]
SHANGHAI = timezone(timedelta(hours=8))


def now() -> str:
    return datetime.now(SHANGHAI).isoformat(timespec="seconds")


def check_term(t: str) -> str:
    if not re.fullmatch(r"20\d{2}-20\d{2}-[123]", t) or int(t[5:9]) != int(t[:4]) + 1:
        raise ValueError("请使用 2026-2027-2 形式的连续学年和学期")
    return t


Term = Annotated[str, AfterValidator(check_term)]


def prior(term: str) -> str:
    y, _, part = check_term(term).split("-")
    return f"{int(y) - 1}-{y}-{part}"


def normalized(s: str) -> str:
    return re.sub(r'[\s·:：,，、\-—“”"「」]', "", unicodedata.normalize("NFKC", s)).casefold()


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Meeting(Record):
    day: int = Field(ge=1, le=7)
    start: int = Field(ge=1, le=20)
    end: int = Field(ge=1, le=20)
    weeks: list[Annotated[int, Field(ge=1, le=32)]] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def check(self):
        if self.end < self.start:
            raise ValueError("结束节次不能早于开始节次")
        self.weeks = sorted(set(self.weeks))
        return self


class Commitment(Meeting):
    name: str = Field(min_length=1, max_length=128)


class Schedule(Record):
    term: Term
    entries: list[Commitment] = Field(default_factory=list, max_length=600)
    warnings: list[str] = Field(default_factory=list)


class Section(Record):
    term: Term
    kind: Kind
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=180)
    section: str = Field(min_length=1, max_length=200)
    teacher: str = Field(default="", max_length=120)
    team: list[str] = Field(default_factory=list)
    modules: list[Module] = Field(default_factory=list)
    module_labels: str = ""
    department: str = ""
    credits: float | None = Field(default=None, ge=0, le=100)
    meetings: list[Meeting] = Field(default_factory=list)
    when: str = ""
    time_uncertain: bool = False
    location: str = ""
    language: str = ""
    note: str = ""
    enrolled: int | None = Field(default=None, ge=0)
    capacity: int | None = Field(default=None, ge=0)
    remaining: int | None = Field(default=None, ge=0)
    eligibility: Literal["yes", "no", "unknown"] = "unknown"
    source: str = ""
    observed: str = Field(default_factory=now)

    @field_validator("code")
    @classmethod
    def canonical_code(cls, code):
        return code.upper()


class Seats(Record):
    basis: Literal["official", "calculated", "historical", "unknown"]
    free: int | None = None
    limit: int | None = None
    last_count: int | None = None
    matched: list[str] = Field(default_factory=list)
    reason: str = ""


class Review(Record):
    id: int = Field(gt=0)
    text: str = Field(max_length=40000)
    term: str = ""
    likes: int = Field(default=0, ge=0)


class Listing(Record):
    id: int = Field(gt=0)
    code: str
    title: str
    teacher: str
    rating: float | None = Field(default=None, ge=0, le=5)
    count: int = Field(default=0, ge=0)
    department: str = ""
    relation: Literal["exact", "legacy", "teacher", "different"] = "exact"
    reviews: list[Review] = Field(default_factory=list)
    observed: str = Field(default_factory=now)


class Snapshot(Record):
    term: Term
    kind: Kind
    rows: list[Section]
    source: str
    observed: str = Field(default_factory=now)
    complete: bool = True
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistent(self):
        seen = set()
        for row in self.rows:
            if row.term != self.term or row.kind != self.kind:
                raise ValueError("批次中含有其他学期或类型的班级")
            if row.section in seen:
                raise ValueError(f"重复的教学班 {row.section}")
            seen.add(row.section)
        return self
