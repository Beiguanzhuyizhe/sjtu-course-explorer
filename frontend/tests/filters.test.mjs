import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { availability } from "../src/shared/format.ts";
import { filterItems } from "../src/shared/filters.ts";
import { initialFilters } from "../src/shared/types.ts";

const inputs = JSON.parse(
  readFileSync(
    new URL("../../tests/fixtures/seats.json", import.meta.url),
    "utf8",
  ),
);
function candidate({ name, status, free, basis }) {
  return {
    row: {
      name,
      kind: "general",
      team: [],
      modules: ["艺术"],
      eligibility: "unknown",
      meetings: [
        { day: 2, start: 3, end: 4, weeks: [1, 3] },
        { day: 3, start: 5, end: 6, weeks: [2] },
      ],
    },
    seats: { free, basis },
    status,
    conflicts: [],
    tags: [],
  };
}
const rows = inputs.map(candidate);
const select = (filters = {}, items = rows) =>
  filterItems(items, { ...initialFilters, ...filters }).map((c) => c.row.name);
test("default, evidence and empty values", () => {
  assert.deepEqual(select(), ["明示有余", "按容量", "往届估计"]);
  for (const [seat, name] of [
    ["full", "明示已满"],
    ["uncertain", "缺少依据"],
    ["official", "明示有余"],
    ["calculated", "按容量"],
    ["historical", "往届估计"],
  ])
    assert.deepEqual(select({ seat }), [name]);
  assert.equal(availability(rows[4]), "约 38 人");
  assert.equal(availability(rows[0]), "0 人");
});
test("day, period and week must describe the same meeting", () => {
  assert.deepEqual(select({ day: "2", period: "5-6", week: 2 }), []);
  assert.deepEqual(select({ day: "2", period: "4-5", week: 3 }), select());
});
test("eligibility and compatibility are separate from free seats", () => {
  const c = candidate(inputs[1]);
  c.conflicts = ["冲突"];
  assert.deepEqual(select({}, [c]), []);
  assert.deepEqual(select({ compatible: false }, [c]), ["明示有余"]);
  c.row.eligibility = "no";
  assert.deepEqual(select({ compatible: false }, [c]), []);
});

test("stable ties, keyword, planned, uncertain time, module and interest modes", () => {
  const a = candidate(inputs[1]),
    b = candidate(inputs[1]);
  a.row.name = "A";
  b.row.name = "B";
  b.planned = true;
  assert.deepEqual(select({ sort: "remaining" }, [b, a]), ["B", "A"]);
  assert.deepEqual(select({ query: "a", module: "艺术" }, [a, b]), ["A"]);
  assert.deepEqual(select({ seat: "planned" }, [a, b]), ["B"]);
  b.row.meetings = [];
  b.tags = ["示例"];
  assert.deepEqual(select({ seat: "uncertain" }, [a, b]), ["B"]);
  assert.deepEqual(
    filterItems(
      [a, b],
      { ...initialFilters, topic: "示例", interestMode: "all" },
      true,
    ),
    [b],
  );
  assert.deepEqual(select({ module: "工程" }, [a, b]), []);
});
