"""Reconcile a partial observation without manufacturing a new vacancy."""

from dataclasses import dataclass

from .model import Section, Snapshot, normalized


@dataclass
class Totals:
    seats: int = 0
    eligibility: int = 0
    incomplete: int = 0

    def describe(self):
        parts = [f"核实余量 {self.seats} 个班"]
        if self.eligibility:
            parts.append(f"核对资格 {self.eligibility} 个班")
        if self.incomplete:
            parts.append(f"{self.incomplete} 个班人数信息不足或矛盾，未核实余量")
        return "，".join(parts)


def _numbers(old: Section, new: Section, stats: Totals):
    """None is missing. Zero is a measured value, including an explicit full notice."""
    supplied = {
        k: getattr(new, k)
        for k in ("remaining", "capacity", "enrolled")
        if getattr(new, k) is not None
    }
    if not supplied:
        return {}
    if new.remaining is not None:
        stats.seats += 1
    elif new.enrolled is not None and new.capacity is not None:
        supplied["remaining"] = None
        if new.capacity < new.enrolled:
            stats.incomplete += 1
        else:
            stats.seats += 1
    else:
        stats.incomplete += 1
        changed = any(getattr(old, k) not in (None, v) for k, v in supplied.items())
        incompatible = (
            new.capacity is not None and old.enrolled is not None and new.capacity < old.enrolled
        ) or (new.enrolled is not None and old.capacity is not None and new.enrolled > old.capacity)
        if (changed or incompatible) and old.remaining != 0:
            # A contradictory partial report cannot substantiate a previous positive estimate.
            return {"enrolled": None, "capacity": None, "remaining": None}
        return {}
    return {**supplied, "source": new.source, "observed": new.observed}


def _patch(item: Section, other: Section, stats: Totals):
    if (
        item.code != other.code
        or normalized(item.name) != normalized(other.name)
        or (
            item.teacher and other.teacher and normalized(item.teacher) != normalized(other.teacher)
        )
    ):
        raise ValueError("教学班标识与课程或教师不匹配，请核对数据来源")
    updates = _numbers(item, other, stats)
    if other.eligibility != "unknown":
        stats.eligibility += 1
        updates["eligibility"] = other.eligibility
    if not item.teacher and other.teacher:
        updates["teacher"] = other.teacher
    if not item.meetings and other.meetings:
        updates.update(
            when=other.when, meetings=other.meetings, time_uncertain=other.time_uncertain
        )
    if not item.location and other.location:
        updates["location"] = other.location
    if other.note and other.note not in item.note:
        updates["note"] = "；".join(filter(None, (item.note, other.note)))
    return item.model_copy(update=updates)


def merge_updates(base: Snapshot, fresh: Snapshot, stats: Totals | None = None) -> Snapshot:
    if (base.term, base.kind) != (fresh.term, fresh.kind):
        raise ValueError("不能跨学期或跨课程类型合并")
    stats = stats or Totals()
    patches = {r.section: r for r in fresh.rows}
    rows = [
        _patch(row, patches[row.section], stats) if row.section in patches else row
        for row in base.rows
    ]
    return base.model_copy(
        update={
            "rows": rows,
            "warnings": list(dict.fromkeys(base.warnings + fresh.warnings)),
            "complete": base.complete and fresh.complete,
        }
    )
