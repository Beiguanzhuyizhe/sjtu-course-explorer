import pytest

from explorer.domain.model import Section, prior
from explorer.domain.seats import estimate


def sample(n, term="2025-2026-2", **kw):
    fields = {
        "term": term,
        "kind": "elective",
        "code": "EX100",
        "section": "EX100-01",
        "name": "测试课",
        "teacher": "甲",
        "enrolled": n,
    }
    fields.update(kw)
    return Section(**fields)


@pytest.mark.parametrize(
    "old,new,expected",
    [
        (58, 50, 10),
        (59, 44, 16),
        (52, 12, 43),
        (55, 50, 5),
        (0, 2, None),
        (40, 41, None),
        (72, 60, 15),
        (60, 60, 0),
    ],
)
def test_historical(old, new, expected):
    result = estimate(sample(new, "2026-2027-2"), [sample(old)])
    assert result.free == expected


def test_priority_and_mismatch():
    x = sample(50, "2026-2027-2", capacity=75, remaining=0)
    assert estimate(x, [sample(100)]).free == 0
    x.remaining = None
    assert estimate(x, [sample(100)]).free == 25
    x.capacity = None
    assert estimate(x, [sample(100, teacher="乙")]).free is None
    assert estimate(x, [sample(100), sample(90, section="EX100-02")]).free is None
    assert estimate(x, [sample(98, code="OLD")]).free == 50
    assert estimate(x, [sample(100, "2025-2026-1")]).free is None
    assert prior("2026-2027-2") == "2025-2026-2"
