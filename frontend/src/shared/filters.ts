import type { Candidate, Filters } from "./types";
export function inModule({ row }: Candidate, module: string) {
  return (
    !module ||
    row.kind !== "general" ||
    (module === "unlisted"
      ? !row.modules.length
      : row.modules.some((m) => m === module))
  );
}

function matchesSeats(item: Candidate, { seat, compatible }: Filters) {
  const { row, seats, conflicts } = item;
  const unknownTime = row.time_uncertain || !row.meetings.length;
  if (compatible && (conflicts.length || (seat !== "uncertain" && unknownTime)))
    return false;
  switch (seat) {
    case "available":
    case "official":
    case "calculated":
    case "historical":
      return (
        (seats.free ?? 0) > 0 &&
        row.eligibility !== "no" &&
        (seat === "available" || seats.basis === seat)
      );
    case "uncertain":
      return (
        row.eligibility !== "no" &&
        seats.free !== 0 &&
        (seats.free === null || unknownTime)
      );
    case "full":
      return seats.free === 0;
    case "planned":
      return item.planned;
    default:
      return true;
  }
}

function matchesInterest(item: Candidate, f: Filters) {
  return (
    item.tags.length > 0 &&
    (!f.topic || item.tags.includes(f.topic)) &&
    (f.interestMode === "all" || item.status === f.interestMode)
  );
}

function search(item: Candidate, q: string[]) {
  const r = item.row;
  const haystack = [
    r.code,
    r.section,
    r.name,
    r.teacher,
    r.team.join(" "),
    r.department,
    r.location,
    ...item.tags,
  ]
    .join(" ")
    .toLowerCase();
  return q.every((s) => haystack.includes(s));
}
export function filterItems(rows: Candidate[], f: Filters, interest = false) {
  if (interest) return rows.filter((item) => matchesInterest(item, f));
  const q = f.query.toLowerCase().trim().split(/\s+/);
  const [start, end = start] = f.period.split("-").map(Number);
  const selected = rows.filter((item) => {
    const r = item.row;
    if (!inModule(item, f.module) || !matchesSeats(item, f)) return false;
    if (f.credit && String(r.credits) !== f.credit) return false;
    if (
      (f.day || f.period || f.week) &&
      !r.meetings.some(
        (m) =>
          (!f.day || m.day === Number(f.day)) &&
          (!f.week || m.weeks.includes(f.week)) &&
          (!f.period || (m.start <= end && m.end >= start)),
      )
    )
      return false;

    return search(item, q);
  });
  if (f.sort === "remaining")
    selected.sort((a, b) => (b.seats.free ?? -1) - (a.seats.free ?? -1));
  if (f.sort === "count") selected.sort((a, b) => b.count - a.count);
  return selected;
}
