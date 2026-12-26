"""Separate enrollment, capacity and personally selectable seats."""

from .model import Seats, Section, normalized, prior


def estimate(row: Section, history: list[Section]) -> Seats:
    pool = [
        b
        for b in history
        if b.term == prior(row.term)
        and b.kind == row.kind
        and normalized(b.name) == normalized(row.name)
        and row.teacher
        and normalized(b.teacher) == normalized(row.teacher)
    ]
    same_code = [b for b in pool if b.code == row.code]
    pool = same_code or pool
    if not same_code and len({b.code for b in pool}) > 1:
        pool = []
    # Parallel classes are not added up. A changed section number is not proof of class size.
    counts = {b.enrolled for b in pool}
    historic = next(iter(counts)) if len(counts) == 1 else None
    trace = {"last_count": historic, "matched": [b.section for b in pool]}
    if row.remaining is not None:
        return Seats(
            basis="official",
            free=row.remaining,
            limit=row.capacity,
            reason="系统明示余量，个人资格另核",
            **trace,
        )
    if row.enrolled is None:
        return Seats(basis="unknown", limit=row.capacity, reason="缺少当期已选人数", **trace)
    if row.capacity is not None:
        if row.capacity < row.enrolled:
            return Seats(
                basis="unknown", limit=row.capacity, reason="已选人数高于公布容量", **trace
            )
        return Seats(
            basis="calculated",
            limit=row.capacity,
            free=row.capacity - row.enrolled,
            reason="同一教学班的容量减已选，可能包含预留名额",
            **trace,
        )
    if not pool:
        return Seats(basis="unknown", reason="没有可靠的上年同期同课同师班级")
    if len(counts) > 1:
        return Seats(basis="unknown", reason="上年同师多个班人数不同", **trace)
    if not historic:
        return Seats(basis="unknown", reason="上年无有效人数", **trace)
    cap = ((historic + 4) // 5) * 5
    if cap < row.enrolled:
        return Seats(basis="unknown", reason="今年已超过上年推算容量", **trace)
    return Seats(
        basis="historical",
        limit=cap,
        free=cap - row.enrolled,
        reason=("同名同师旧课号，" if not same_code else "") + "上年已选人数向上取至 5 的倍数",
        **trace,
    )
