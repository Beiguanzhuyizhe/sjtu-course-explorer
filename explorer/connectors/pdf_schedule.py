"""Parse SJTU's text PDF by weekday column and row, without saving the document."""

from __future__ import annotations

import io
import re
from collections import defaultdict
from statistics import median

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from ..domain.model import Commitment, Schedule
from ..domain.schedule import DAY_INDEX, clean, weeks_of

TERM = re.compile(r"(20\d{2})-(20\d{2})学年(?:第)?([123])学期")
TIMES = re.compile(r"\((\d{1,2})(?:[-~至](\d{1,2}))?节\)([^/|]{1,90})")
SYMBOLS = "◇○★☆▲●◆"
MAX_SIZE = 5_000_000


def parse_pdf(content: bytes) -> Schedule:
    if len(content) > MAX_SIZE or not content.startswith(b"%PDF-"):
        raise ValueError("请上传 5 MB 以内的教务系统课表 PDF")
    try:
        pdf = PdfReader(io.BytesIO(content))
        if pdf.is_encrypted or len(pdf.pages) > 10:
            raise ValueError("请上传未加密、10 页以内的课表")
        pages = [_page_items(p) for p in pdf.pages]
    except (PdfReadError, KeyError, IndexError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("无法读取课表 PDF，请重新从教务系统导出") from exc
    return parse_items(pages)


def _page_items(page):
    parts = []

    def visit(text, cm, tm, font, size):
        if not text.strip():
            return
        # Text origin in page coordinates, transformed to a top-left display origin.
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        left, top = {0: (x, -y), 90: (y, x), 180: (-x, y), 270: (-y, -x)}[page.rotation % 360]
        parts.append((float(left), float(top), clean(text)))

    page.extract_text(visitor_text=visit)
    return parts


def parse_items(pages):
    entries = []
    warnings = []
    terms = set()
    for number, parts in enumerate(pages, 1):
        head = "".join(t for x, y, t in parts[:20])
        terms.update("-".join(match) for match in TERM.findall(head))
        cols = {
            DAY_INDEX[t[-1]]: (x, y)
            for x, y, t in parts
            if re.fullmatch(r"(?:星期|周)[一二三四五六日天]", t)
        }
        if len(cols) < 5:
            warnings.append(f"第 {number} 页未找到星期列，请核对课表")
            continue
        span = median(
            (cols[j][0] - cols[i][0]) / (j - i) for i, j in zip(sorted(cols), sorted(cols)[1:])
        )
        if span <= 0:
            raise ValueError("无法确定课表的星期列，请检查版式")
        by_day = defaultdict(list)
        for x, y, t in parts:
            day = min(cols, key=lambda d: abs(cols[d][0] - x))
            if y > cols[day][1] + 1 and abs(cols[day][0] - x) < span * 0.51:
                by_day[day].append((y, x, t))
        for day, column in by_day.items():
            ordered = [t for _, _, t in sorted(column)]
            for i, t in enumerate(ordered):
                if not re.search(r"\(\d+(?:[-~至]\d+)?节\)", t):
                    continue
                block = "".join(ordered[i : i + 5])
                m = TIMES.search(block)
                if not m:
                    warnings.append(f"周{day}有未识别的上课时间")
                    continue
                name = t.split("(")[0] if m.start() > 0 else (ordered[i - 1] if i else "")
                name = name.rstrip(SYMBOLS) or "已选课程"
                try:
                    weeks = weeks_of(m[3].split("校区")[0])
                    entry = Commitment(
                        day=day,
                        start=int(m[1]),
                        end=int(m[2] or m[1]),
                        weeks=weeks,
                        name=name[:128],
                    )
                    if entry not in entries:
                        entries.append(entry)
                except ValueError:
                    warnings.append(f"周{day} {name[:35]} 的教学周需要手动校对")
    if len(terms) != 1:
        raise ValueError("学期不明确，请上传单一学期的教务课表 PDF")
    if not entries:
        raise ValueError("未识别到上课时段，请上传教务系统原始 PDF 或手动添加")
    return Schedule(
        term=terms.pop(), entries=sorted(entries, key=lambda x: (x.day, x.start)), warnings=warnings
    )
