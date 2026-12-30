import type { Commitment, Meeting, Section } from "./types";

export type EventSlot = Commitment & { planned?: boolean; owner?: Section };
export const range = (n: number) => Array.from({ length: n }, (_, i) => i + 1);
export const intersects = (x: Meeting, y: Meeting) =>
  x.day === y.day &&
  x.start <= y.end &&
  y.start <= x.end &&
  x.weeks.some((w) => y.weeks.includes(w));

type Block = { start: number; end: number; group: EventSlot[] };

// Each occupied cell spans its actual periods. Free pairs stop at an occupied
// slot, so e.g. a 3–5 class leaves period 6 independently searchable.
export function calendarBlocks(
  events: EventSlot[],
  day: number,
  periods: number,
) {
  const blocks: Block[] = [];
  const today = events.filter((e) => e.day === day);
  for (const p of range(periods)) {
    const group = today.filter((e) => e.start <= p && p <= e.end);
    const prev = blocks[blocks.length - 1];
    if (
      prev &&
      prev.group.length === group.length &&
      (group.length ? group.every((e, i) => e === prev.group[i]) : p % 2 === 0)
    ) {
      prev.end = p;
    } else blocks.push({ start: p, end: p, group });
  }
  return blocks;
}
