import type {
  Basis,
  Candidate,
  Conditions,
  Filters,
  Kind,
  Meeting,
  Relation,
} from "./types";
export const days = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
export const kindName: Record<Kind, string> = {
  elective: "公选课",
  general: "通识课",
};
export const states: Record<Conditions, string> = {
  available: "有余量",
  full: "无余量",
  blocked: "限选",
  uncertain: "待核实",
  conflict: "时间冲突",
};
export const bases: Record<Basis, string> = {
  historical: "往届估计",
  calculated: "容量扣减",
  official: "系统余量",
  unknown: "余量未知",
};
export const relations: Record<Relation, string> = {
  exact: "同课同师",
  legacy: "同名同师 · 异课号",
  teacher: "同师其他课",
  none: "暂无匹配",
};
export const dateText = (s?: string | null) =>
  s
    ? new Date(s).toLocaleString("zh-CN", {
        month: "numeric",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "—";
export const season = (term: string) =>
  ["", "秋季", "春季", "夏季"][Number(term.slice(-1))];
export const termText = (term: string) =>
  term.slice(0, 4) +
  "–" +
  term.slice(5, 9) +
  " · 第 " +
  term.slice(-1) +
  " 学期";
export const shortTerm = (term: string) =>
  term.slice(0, 4) + "–" + term.slice(7, 9) + "　" + season(term);
export const refTerm = (term: string) =>
  Number(term.slice(0, 4)) - 1 + "-" + term.slice(0, 4) + "-" + term.slice(-1);
export const courseLink = (id: number) =>
  "https://course.sjtu.plus/course/" + id;
export const searchLink = (q: string) =>
  "https://course.sjtu.plus/course?q=" + encodeURIComponent(q) + "&page=1";
export const reviewLink = (id: number) =>
  "https://course.sjtu.plus/review/" + id;
export const portalLink =
  "https://i.sjtu.edu.cn/xtgl/index_initMenu.html?jsdm=xs&echarts=1";
export function defaultTerm() {
  const date = new Date(),
    month = date.getMonth() + 1;
  const y = date.getFullYear() - (month < 7 ? 1 : 0);
  return (
    y +
    "-" +
    (y + 1) +
    "-" +
    (month >= 12 || month < 5 ? "2" : month < 7 ? "3" : "1")
  );
}
export function span(a: number, b: number) {
  return a === b ? String(a) : a + "–" + b;
}
export const period = (m: Meeting) =>
  days[m.day - 1] + " " + span(m.start, m.end) + " 节";
export function weeks(values: number[]) {
  if (!values.length) return "待定";
  if (values.length > 2 && values.slice(1).every((n, i) => n - values[i] === 2))
    return (
      span(values[0], values.at(-1)!) + " 周" + (values[0] % 2 ? "单" : "双")
    );
  const parts: string[] = [];
  let a = values[0];
  values.forEach((x, i) => {
    if (values[i + 1] !== x + 1) {
      parts.push(span(a, x));
      a = values[i + 1];
    }
  });
  return parts.join("、") + " 周";
}
export function shortSection(section: string) {
  return section.replace(/^\(20\d\d-20\d\d-[123]\)-/, "");
}
export function availability(item: Candidate) {
  const free = item.seats.free;
  if (free === null) return "待核实";
  return (item.seats.basis === "historical" ? "约 " : "") + free + " 人";
}
export const rating = (n: number | null) => (n === null ? "—" : n.toFixed(1));
export function restriction(note: string) {
  const clean = note.replace(/\s+/g, " ").trim();
  const clauses = clean
    .split(/(?<=[。！；])/)
    .filter(
      (s) =>
        !/不限|不设[^。；]{0,16}先修|无先修|没有先修|无前置|没有前置/.test(s) &&
        /仅限|只限|不可选|不得选|不允许|不面向|不要选|禁止|除.{1,16}学院|先修课|预约制|需报名|需提前|限选|限.{1,16}年级|须具备|应具有|需要自带|需自备|选过.{1,30}可选/.test(
          s,
        ),
    );
  return clauses.join("");
}
export function inModule({ row }: Candidate, module: string) {
  return (
    !module ||
    row.kind !== "general" ||
    (module === "unlisted"
      ? !row.modules.length
      : row.modules.some((m) => m === module))
  );
}

export function filterItems(rows: Candidate[], f: Filters, interest = false) {
  const q = f.query.toLocaleLowerCase().trim().split(/\s+/);
  const [start, end = start] = f.period.split("-").map(Number);
  return rows
    .filter((item) => {
      const r = item.row;
      if (interest)
        return (
          item.tags.length &&
          (!f.topic || item.tags.includes(f.topic)) &&
          (f.interestMode === "all" || item.status === f.interestMode)
        );
      if (!inModule(item, f.module)) return false;
      if (
        f.compatible &&
        (item.conflicts.length ||
          (f.seat !== "uncertain" && (r.time_uncertain || !r.meetings.length)))
      )
        return false;
      if (
        f.seat === "available" &&
        (!(Number(item.seats.free) > 0) || r.eligibility === "no")
      )
        return false;
      if (
        f.seat === "official" &&
        (!(Number(item.seats.free) > 0) ||
          item.seats.basis !== "official" ||
          r.eligibility === "no")
      )
        return false;
      if (
        f.seat === "uncertain" &&
        (item.seats.free === 0 ||
          r.eligibility === "no" ||
          (item.seats.free !== null && !r.time_uncertain && r.meetings.length))
      )
        return false;
      if (f.seat === "full" && item.seats.free !== 0) return false;
      if (f.seat === "planned" && !item.planned) return false;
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
    })
    .sort((a, b) =>
      !interest && f.sort === "remaining"
        ? (b.seats.free ?? -1) - (a.seats.free ?? -1)
        : !interest && f.sort === "count"
          ? b.count - a.count
          : 0,
    );
}
