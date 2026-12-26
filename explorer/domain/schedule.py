"""Read period/week notation independently of any website or timetable layout."""

import itertools
import re
import unicodedata
from collections.abc import Iterable

from .model import Commitment, Meeting

DAYS = "一二三四五六日"
DAY_INDEX = {ch: i + 1 for i, ch in enumerate(DAYS)} | {"天": 7}
DAY = re.compile(r"(?:星期|周|礼拜)([一二三四五六日天1-7])")
SLOT = re.compile(r"第?(\d{1,2})(?:[-~至](\d{1,2}))?节")
GROUP = re.compile(r"第?(\d{1,2})(?:[-~至](\d{1,2}))?周?(?:\(?([单双])周?\)?)?")


def clean(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", "", t).translate(str.maketrans("—–－～、﹣", "---~,-"))


def weeks_of(text: str) -> list[int]:
    spec = clean(text).strip("{}[];")
    result = set()
    for part in spec.split(","):
        m = GROUP.fullmatch(part)
        if not m:
            raise ValueError("无法识别周次 " + text[:100])
        a, b, parity = m.groups()
        start, end = int(a), int(b or a)
        if not 1 <= start <= end <= 32:
            raise ValueError("周次范围不合理")
        result.update(
            w for w in range(start, end + 1) if not parity or (w % 2 == 1) == (parity == "单")
        )
    if not result:
        raise ValueError("没有有效教学周")
    return sorted(result)


def parse_meetings(text: str) -> tuple[list[Meeting], bool]:
    """Accept only complete Chinese fragments; keep partially parsed rows marked uncertain."""
    value = clean(text)
    matches = list(DAY.finditer(value))
    meetings = []
    uncertain = not matches
    for i, m in enumerate(matches):
        part = value[m.end() : matches[i + 1].start() if i + 1 < len(matches) else None]
        part = part.split("|", 1)[0].strip(";,")
        slot = SLOT.search(part)
        if not slot:
            uncertain = True
            continue
        raw = part[slot.end() :].lstrip("):")
        spec = re.match(r"\{([^{}]+)\}", raw)
        weeks = spec[1] if spec else raw.split(";", 1)[0].split("/", 1)[0]
        try:
            day = DAY_INDEX.get(m[1]) or int(m[1])
            item = Meeting(
                day=day, start=int(slot[1]), end=int(slot[2] or slot[1]), weeks=weeks_of(weeks)
            )
            if item not in meetings:
                meetings.append(item)
            if len(SLOT.findall(part)) > 1 or "待定" in part:
                uncertain = True
        except ValueError:
            uncertain = True
    return meetings, uncertain or not meetings


def week_label(weeks: Iterable[int]) -> str:
    values = sorted(set(weeks))
    if not values:
        return ""
    if len(values) > 2 and all(b - a == 2 for a, b in itertools.pairwise(values)):
        return f"{values[0]}–{values[-1]}周" + ("单" if values[0] % 2 else "双")
    out = []
    start = last = values[0]
    for w in values[1:] + [values[-1] + 2]:
        if w > last + 1:
            out.append(str(start) if start == last else f"{start}–{last}")
            start = w
        last = w
    return "、".join(out) + "周"


def overlap(a: Meeting, b: Meeting) -> Meeting | None:
    if a.day != b.day or a.end < b.start or b.end < a.start:
        return None
    common = sorted(set(a.weeks).intersection(b.weeks))
    if not common:
        return None
    return Meeting(day=a.day, start=max(a.start, b.start), end=min(a.end, b.end), weeks=common)


def conflicts(meetings: list[Meeting], schedule: list[Commitment]) -> list[str]:
    result = []
    for a in meetings:
        for b in schedule:
            c = overlap(a, b)
            if c:
                span = str(c.start) if c.start == c.end else f"{c.start}–{c.end}"
                result.append(f"{b.name} · 周{DAYS[c.day - 1]}第{span}节 · {week_label(c.weeks)}")
    return list(dict.fromkeys(result))
