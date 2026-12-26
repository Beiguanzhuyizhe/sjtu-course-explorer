import pytest

from explorer.connectors.pdf_schedule import parse_items, parse_pdf
from explorer.domain.model import Commitment, Meeting
from explorer.domain.schedule import conflicts, overlap, parse_meetings, week_label, weeks_of


def test_real_notation():
    text = "星期一第9-10节{2-9周};星期四第9-10节{1-8周}|上院;上院|Monday Section|A"
    rows, uncertain = parse_meetings(text)
    assert not uncertain and len(rows) == 2
    assert rows[1].day == 4 and rows[1].weeks == list(range(1, 9))


def test_partial_and_parity():
    class_a = parse_meetings("星期四第7-8节{1-15周(单)}")[0][0]
    class_b = parse_meetings("星期四第8节{2-16周（双）}")[0][0]
    assert not overlap(class_a, class_b)
    assert parse_meetings("星期四第1-2节{待定}")[1]
    assert parse_meetings("")[1]
    assert week_label(class_a.weeks) == "1–15周单"
    assert weeks_of("1-3周,6周，8-12周(双)") == [1, 2, 3, 6, 8, 10, 12]
    assert weeks_of("1,3,7-9周") == [1, 3, 7, 8, 9]
    with pytest.raises(ValueError):
        weeks_of("1-99周")


def test_only_one_period_overlaps():
    trial = Meeting(day=2, start=6, end=9, weeks=list(range(8, 17)))
    fixed = Commitment(day=2, start=9, end=10, weeks=list(range(2, 10)), name="示例课")
    assert conflicts([trial], [fixed]) == ["示例课 · 周二第9节 · 8–9周"]


def test_pdf_headers_and_wrap():
    rows = [(1, 1, "2026-2027学年第2学期")] + [
        (x * 100, 40, "星期" + w) for x, w in enumerate("一二三四五六日")
    ]
    rows.extend([(171, 70, "示例课◇"), (171, 82, "(3-5节)1-13周(单)"), (171, 94, "/校区:闵行")])
    item = parse_items([rows])
    assert item.term == "2026-2027-2" and not item.warnings
    assert item.entries[0] == Commitment(
        name="示例课", day=3, start=3, end=5, weeks=[1, 3, 5, 7, 9, 11, 13]
    )
    with pytest.raises(ValueError):
        parse_pdf(b"not a PDF")
