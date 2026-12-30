"""Separate the user's saved choices from courses that still fit those choices."""

from pydantic import Field

from .advice import Pick
from .model import Record, Section, Snapshot, normalized


class Reference(Record):
    code: str
    name: str
    teacher: str
    slots: list[tuple[int, int, int, tuple[int, ...]]]


def reference(row: Section | None) -> Reference | None:
    if row is None or row.time_uncertain or not row.meetings:
        return None
    return Reference(
        code=row.code,
        name=normalized(row.name),
        teacher=normalized(row.teacher),
        slots=sorted({(m.day, m.start, m.end, tuple(m.weeks)) for m in row.meetings}),
    )


def key(pick: Pick | Section):
    return f"{pick.kind}/{pick.section}"


class PlanChecks(Record):
    entries: dict[str, Reference | None] = Field(default_factory=dict)

    def before_replace(self, picks: list[Pick], old: Snapshot | None, new: Snapshot):
        # Legacy profiles have no references. Capture the old row before it disappears.
        previous = {r.section: r for r in old.rows} if old else {}
        present = {r.section for r in new.rows}
        for pick in picks:
            if pick.kind != new.kind:
                continue
            if pick.section not in present:
                self.entries[key(pick)] = None
            else:
                self.entries.setdefault(key(pick), reference(previous.get(pick.section)))


class Pending(Pick):
    reason: str
    row: Section | None


class ResolvedPlans(Record):
    active: list[Section] = Field(default_factory=list)
    pending: list[Pending] = Field(default_factory=list)


def _reason(row, ref, current):
    if row is None:
        return "已不在开课表"
    if current is None:
        return "上课时间尚未确认"
    if ref is None:
        return "班级重新出现或缺少原安排，请核对"
    labels = {"code": "课号", "name": "课名", "teacher": "教师", "slots": "上课时段"}
    changed = [
        name for field, name in labels.items() if getattr(ref, field) != getattr(current, field)
    ]
    return "、".join(changed) + "有变化" if changed else ""


def resolve_plans(
    snapshots: list[Snapshot], picks: list[Pick], checks: PlanChecks
) -> ResolvedPlans:
    result = ResolvedPlans()
    lookup = {key(r): r for snap in snapshots for r in snap.rows}
    for pick in picks:
        row = lookup.get(key(pick))
        current = reference(row)
        reason = _reason(row, checks.entries.get(key(pick), current), current)
        if reason:
            result.pending.append(Pending(**pick.model_dump(), row=row, reason=reason))
        else:
            result.active.append(row)
    return result
