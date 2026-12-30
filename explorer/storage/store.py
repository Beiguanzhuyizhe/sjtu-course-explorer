"""Per-installation storage. Snapshots and comparisons are distinct, atomically written records."""

from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, Field

from ..domain.advice import Pick
from ..domain.interests import Preferences
from ..domain.model import Kind, Listing, Record, Schedule, Snapshot, Term, normalized, now, prior
from ..domain.plans import PlanChecks
from ..domain.reviews import Focus


class Profile(Record):
    term: Term
    schedule: Schedule
    interests: Preferences = Field(default_factory=Preferences)
    general_focus: Focus = "workload"
    planned: list[Pick] = Field(default_factory=list)

    def focus_for(self, kind: Kind) -> Focus:
        return self.general_focus if kind == "general" else self.interests.focus


class SearchStatus(Record):
    results: list[tuple[str, str, str]] = Field(default_factory=list)
    observed: str = Field(default_factory=now)
    complete: bool = False


class Pair(Record):
    current: Snapshot
    history: Snapshot | None = None
    rating_status: SearchStatus = Field(default_factory=SearchStatus)


class Summary(Record):
    points: list[str]
    fingerprint: str


class Owner(Record):
    identity: str


T = TypeVar("T", bound=BaseModel)


class Store:
    """The application owns this directory. Never place it in the public static root."""

    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.generation = secrets.token_hex(8)
        self.version = 0
        self._ratings: dict[str, list[Listing]] | None = None
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.folder / "courses.db"
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS documents (
                scope TEXT NOT NULL, name TEXT NOT NULL, value BLOB NOT NULL,
                PRIMARY KEY (scope, name))""")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("此工作区由较新版本保存，请升级课海。")
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _get(self, scope: str, name: str, typ: type[T]) -> T | None:
        with self.connection() as db:
            item = db.execute(
                "SELECT value FROM documents WHERE scope=? AND name=?", (scope, name)
            ).fetchone()
        return typ.model_validate_json(item[0]) if item else None

    def _write(self, items: Iterable[tuple[str, str, BaseModel]]):
        with self.connection() as db:
            db.executemany(
                "INSERT OR REPLACE INTO documents VALUES (?,?,?)",
                ((scope, key, obj.model_dump_json().encode()) for scope, key, obj in items),
            )

        self.version += 1

    def terms(self) -> list[str]:
        with self.connection() as db:
            return [
                s
                for (s,) in db.execute(
                    "SELECT DISTINCT scope FROM documents WHERE scope LIKE '20__-20__-_' ORDER BY scope DESC"
                )
            ]

    def profile(self, term: Term) -> Profile:
        return self._get(term, "profile", Profile) or Profile(
            term=term, schedule=Schedule(term=term)
        )

    def checks(self, term: Term) -> PlanChecks:
        return self._get(term, "plan-checks", PlanChecks) or PlanChecks()

    def _save_with_checks(self, term: Term, name: str, value: Record, checks: PlanChecks | None):
        records = [(term, name, value)]
        if checks is not None:
            records.append((term, "plan-checks", checks))
        self._write(records)

    def put_profile(self, p: Profile, checks: PlanChecks | None = None):
        if p.term != p.schedule.term:
            raise ValueError("课表与当前学期不符")
        self._save_with_checks(p.term, "profile", p, checks)

    def pair(self, term: Term, kind: Kind) -> Pair | None:
        return self._get(term, kind, Pair)

    def put_pair(self, pair: Pair, checks: PlanChecks | None = None):
        cur, old = pair.current, pair.history
        if old and (old.term != prior(cur.term) or old.kind != cur.kind):
            raise ValueError("上年同期的学期或课程性质不匹配")
        self._save_with_checks(cur.term, cur.kind, pair, checks)

    def save_listings(self, items: Iterable[Listing]):
        items = list(items)
        if items:
            self._write(("ratings", str(x.id), x) for x in items)
            self._ratings = None

    def listings(self, teacher: str | None = None) -> list[Listing]:
        """The single local writer invalidates this read model on every score change."""
        if self._ratings is None:
            index: dict[str, list[Listing]] = {}
            with self.connection() as db:
                for (value,) in db.execute("SELECT value FROM documents WHERE scope='ratings'"):
                    item = Listing.model_validate_json(value)
                    index.setdefault(normalized(item.teacher), []).append(item)
            self._ratings = index
        if teacher is None:
            return [item for group in self._ratings.values() for item in group]
        return list(self._ratings.get(normalized(teacher), ()))

    def owner(self) -> str:
        identity = self._get("local", "owner", Owner)
        return identity.identity if identity else ""

    def bind(self, identity: str):
        if identity and self.owner() and self.owner() != identity:
            raise ValueError("当前教务账号与本机记录不符，请先切换用户。")
        if identity:
            self._write([("local", "owner", Owner(identity=identity))])

    def summary(self, key: str) -> Summary | None:
        return self._get("digest", key, Summary)

    def summaries(self, keys: Iterable[str]) -> dict[str, Summary]:
        names = list(set(keys))
        found = {}
        with self.connection() as db:
            for start in range(0, len(names), 400):
                batch = names[start : start + 400]
                placeholders = ",".join("?" for _ in batch)
                rows = db.execute(
                    f"SELECT name,value FROM documents WHERE scope='digest' AND name IN ({placeholders})",
                    batch,
                )
                found.update({key: Summary.model_validate_json(value) for key, value in rows})
        return found

    def save_summary(self, key: str, data: Summary):
        self._write([("digest", key, data)])

    def clear_term(self, term: Term):
        with self.connection() as db:
            db.execute("DELETE FROM documents WHERE scope=?", (term,))
        self.version += 1

    def clear(self):
        with self.connection() as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM documents")
        self._ratings = None
        self.generation = secrets.token_hex(8)
        self.version += 1
