"""Shared synthetic cases for the course list, browser filters and spreadsheet export."""

import csv
import io
import json
from pathlib import Path

import pytest

from explorer.api import create_app
from explorer.domain.advice import build_advice
from explorer.domain.interests import Preferences
from explorer.domain.model import Meeting, Schedule, Section, Snapshot, prior
from explorer.services.export import to_csv

TERM = "2026-2027-2"


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf8"))


def test_public_contract(tmp_path):
    app = create_app(tmp_path, tmp_path / "empty")
    routes = {
        f"{method} {r.path}"
        for r in app.routes
        if r.path.startswith("/api/")
        for method in r.methods
    }
    contract = fixture("contracts.json")
    assert routes == set(contract["routes"])
    examples = (Path(__file__).parents[1] / "docs/api-examples.md").read_text(encoding="utf8")
    assert all(f"| {route} |" in examples for route in routes)
    assert next(csv.reader(io.StringIO(to_csv([]).decode("utf-8-sig")))) == contract["columns"]


@pytest.mark.parametrize("case", fixture("seats.json"), ids=lambda x: x["basis"])
def test_candidate_contract(case):
    row = Section(
        term=TERM,
        kind="general",
        section="DEMO-1",
        code="DEMO",
        name=case["name"],
        teacher="示例",
        meetings=[Meeting(day=2, start=3, end=4, weeks=[1, 3])],
        **{k: case[k] for k in ("capacity", "enrolled", "remaining")},
    )
    current = Snapshot(term=TERM, kind=row.kind, source="fixture", rows=[row])
    past = None
    if "last" in case:
        old = row.model_copy(update={"term": prior(TERM), "enrolled": case["last"]})
        past = Snapshot(term=old.term, kind=old.kind, rows=[old], source="fixture")
    (c,) = build_advice(current, past, Schedule(term=TERM), [], Preferences(), [])
    assert (c.seats.free, c.seats.basis, c.status) == (case["free"], case["basis"], case["status"])
    line = next(csv.DictReader(io.StringIO(to_csv([c]).decode("utf-8-sig"))))
    assert line["余量或估余"] == ("" if c.seats.free is None else str(c.seats.free))


@pytest.mark.parametrize("running", [False, True])
def test_redirected_banner_uses_utf8(monkeypatch, running):
    import sys

    from explorer.__main__ import show

    pipe = io.BytesIO()
    output = io.TextIOWrapper(pipe, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", output)
    show(12345, browser=False, running=running)
    banner = pipe.getvalue().decode("utf8")
    assert "课海" in banner and "http://127.0.0.1:12345/" in banner
    assert ("Ctrl+C" in banner) is not running
