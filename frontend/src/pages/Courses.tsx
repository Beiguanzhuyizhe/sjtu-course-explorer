import { useMemo } from "react";
import {
  ArrowDown,
  ArrowUpRight,
  ChevronDown,
  Search,
  RefreshCw,
  Download,
  Check,
  X,
  Clock3,
} from "lucide-react";
import { useApp } from "../context";
import { api } from "../api";
import {
  availability,
  bases,
  dateText,
  days,
  filterItems,
  inModule,
  period,
  rating,
  restriction,
  shortSection,
  span,
  weeks,
} from "../format";
import {
  Empty,
  NoData,
  PageTitle,
  ResetFilters,
  Tabs,
  TrialButton,
} from "../components/Common";
import type { Candidate, Filters } from "../types";

function Drop({
  label,
  value,
  options,
  change,
}: {
  label: string;
  value: string;
  options: [string, string][];
  change: (s: string) => void;
}) {
  return (
    <label className={"drop " + (value ? "active" : "")}>
      <span>{options.find(([v]) => v === value)?.[1] || label}</span>
      <ChevronDown size={14} />
      <select
        aria-label={label}
        value={value}
        onChange={(e) => change(e.currentTarget.value)}
      >
        {options.map(([id, text]) => (
          <option key={id} value={id}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
function CourseRow({ item }: { item: Candidate }) {
  const { view } = useApp(),
    r = item.row,
    condition = restriction(r.note);
  return (
    <div className="course-row">
      <div className="course-main">
        <button className="course-name" onClick={() => view(item)}>
          {r.name}
          <ArrowUpRight size={15} />
        </button>
        <span className="meta">
          {shortSection(r.section)}
          {r.modules.length ? " · " + r.modules.join(" / ") : ""}
          {r.enrolled !== null && " · 已选 " + r.enrolled + " 人"}
        </span>
        {item.conflicts.length > 0 && (
          <span className="caution">
            与 {item.conflicts[0].split(" · ")[0]} 冲突
          </span>
        )}
        {r.eligibility === "no" && <span className="caution">本人不可选</span>}
        {condition && (
          <span className="caution requirement" title={r.note}>
            {condition}
          </span>
        )}
      </div>
      <div className="teacher">{r.teacher || "任课教师待定"}</div>
      <div className="periods">
        {r.meetings.map((m, i) => (
          <div key={i}>
            {period(m)}
            <span className="meta">{weeks(m.weeks)}</span>
          </div>
        ))}
        {(r.time_uncertain || !r.meetings.length) && (
          <small className="caution">时间待核实</small>
        )}
      </div>
      <div className="credits">
        {r.credits ?? "—"}
        <span> 学分</span>
      </div>
      <div className="score">
        <strong>{rating(item.rating)}</strong>
        <span className="meta">
          {item.count
            ? item.count +
              " 条评价" +
              (item.relation === "legacy" ? " · 异号" : "")
            : item.checked
              ? "暂无同课评分"
              : "待查询"}
        </span>
      </div>
      <div className="remaining">
        <strong>{availability(item)}</strong>
        <span className="meta">{bases[item.seats.basis]}</span>
      </div>
      <TrialButton item={item} />
    </div>
  );
}
export function Courses() {
  const {
    kind,
    overview,
    session,
    rows,
    filters: f,
    setFilters,
    sync,
    term,
    run,
    modal,
  } = useApp();
  const stats = overview.tables[kind];
  const withoutModule = rows.filter(
    (c) => c.row.kind === "general" && !c.row.modules.length,
  ).length;
  const scopedCount = rows.filter((c) => inModule(c, f.module)).length;
  const noCurrentModule = kind === "general" && f.module && !scopedCount;
  const noEvidence =
    ["official", "calculated", "historical"].includes(f.seat) &&
    !rows.some(
      (item) => inModule(item, f.module) && item.seats.basis === f.seat,
    );
  const keepModule = kind === "general" && !!f.module && scopedCount > 0;
  const change = (v: Partial<Filters>) =>
    setFilters((prev) => ({ ...prev, ...v }));
  const credits = Array.from(
    new Set(rows.map((x) => x.row.credits).filter((v) => v !== null)),
  ).sort((a, b) => a - b);
  const selected = useMemo(() => filterItems(rows, f), [rows, f]);
  const dayChoices: [string, string][] = days.map((d, i) => [String(i + 1), d]);
  const periodCount = Math.max(
    7,
    ...rows.flatMap((c) => c.row.meetings.map((m) => Math.ceil(m.end / 2))),
    Math.ceil(Number(f.period.split("-")[0]) / 2),
  );
  const ranges: [string, string][] = Array.from(
    { length: periodCount },
    (_, i) => [
      2 * i + 1 + "-" + (2 * i + 2),
      span(2 * i + 1, 2 * i + 2) + " 节",
    ],
  );
  if (f.period && !f.period.includes("-"))
    ranges.unshift([f.period, "第 " + f.period + " 节"]);
  const alt =
    f.seat === "available"
      ? filterItems(rows, {
          ...f,
          seat: "uncertain",
        }).length
      : 0;
  const hasSchedule =
    overview.profile.schedule.entries.length + overview.plans.length > 0;
  return (
    <>
      <PageTitle right={<Tabs />} />
      {kind === "general" && (
        <div className="modules">
          {["", "艺术", "人文", "社科", "自科", "工程"].map((s) => (
            <button
              key={s}
              onClick={() => change({ module: s })}
              className={f.module === s ? "on" : ""}
            >
              {s || "全部模块"}
            </button>
          ))}
          {withoutModule > 0 && (
            <button
              className={"module-alt " + (f.module === "unlisted" ? "on" : "")}
              onClick={() => change({ module: "unlisted" })}
            >
              未标常规模块 {withoutModule}
            </button>
          )}
        </div>
      )}
      {!stats ? (
        <NoData />
      ) : (
        <>
          <div className="bar">
            <div className="tools">
              <label className="search">
                <Search size={16} />
                <input
                  type="search"
                  placeholder="课名、课程号或教师"
                  value={f.query}
                  onChange={(e) => change({ query: e.currentTarget.value })}
                  aria-label="搜索课程"
                />
              </label>
              <Drop
                label="星期"
                value={f.day}
                change={(day) => change({ day })}
                options={[["", "星期"], ...dayChoices]}
              />
              <Drop
                label="节次"
                value={f.period}
                change={(period) => change({ period })}
                options={[["", "节次"], ...ranges]}
              />
              <Drop
                label="学分"
                value={f.credit}
                change={(credit) => change({ credit })}
                options={[
                  ["", "学分"],
                  ...credits.map(
                    (v) => [String(v), v + " 学分"] as [string, string],
                  ),
                ]}
              />
              <Drop
                label="余量"
                value={f.seat}
                change={(seat) => change({ seat })}
                options={[
                  ["available", "有余量"],
                  ["official", "系统有余量"],
                  ["calculated", "按容量有余"],
                  ["historical", "往届估有余"],
                  ["uncertain", "待核实"],
                  ["full", "无余量"],
                  ["planned", "已试排"],
                  ["all", "全部余量"],
                ]}
              />
              <button
                className={"compatible " + (f.compatible ? "active" : "")}
                aria-pressed={f.compatible}
                onClick={() => change({ compatible: !f.compatible })}
              >
                {f.compatible ? <Check size={15} /> : <Clock3 size={15} />}
                {f.seat === "uncertain" ? "隐藏已知冲突" : "与课表兼容"}
              </button>
            </div>
            <div className="tools right-tools">
              <span className="notice">
                {selected.length} / {scopedCount} 班　{dateText(stats.observed)}
              </span>
              <button
                className="button"
                disabled={session.job.running}
                onClick={() =>
                  session.connection.school
                    ? sync("numbers")
                    : modal("authorize")
                }
              >
                <RefreshCw size={14} />
                刷新余量
              </button>
              <button
                className="circle-link"
                disabled={!selected.length}
                title="导出当前清单"
                aria-label="导出当前清单"
                onClick={() =>
                  run(
                    () =>
                      api.export(
                        term,
                        kind,
                        selected.map((c) => c.row.section),
                        overview.version,
                      ),
                    "已导出当前筛选结果",
                  )
                }
              >
                <Download size={17} />
              </button>
            </div>
          </div>
          <div className="quicklinks">
            <div>
              {f.week > 0 && (
                <button onClick={() => change({ week: 0 })}>
                  第 {f.week} 周 <X size={13} />
                </button>
              )}
              {!hasSchedule && (
                <a href="#schedule">
                  导入课表筛冲突 <ArrowUpRight size={13} />
                </a>
              )}
              {alt > 0 && (
                <button onClick={() => change({ seat: "uncertain" })}>
                  另有 {alt} 班待核实 <ArrowUpRight size={13} />
                </button>
              )}
              {!stats.rating_complete && (
                <a href="#sources">
                  评分同步详情 <ArrowUpRight size={13} />
                </a>
              )}
            </div>
            <div>
              <ResetFilters keepModule={keepModule} />
              <button
                onClick={() =>
                  change({
                    query: "",
                    day: "",
                    credit: "",
                    period: "",
                    week: 0,
                    module: "",
                    seat: "available",
                    compatible: true,
                    sort: "score",
                  })
                }
              >
                <X size={13} />
                重置筛选
              </button>
            </div>
          </div>
          <div className="course-row table-head">
            <div>课程名称</div>
            <div>教师</div>
            <div>上课时间</div>
            <div>学分</div>
            <Drop
              label="排序"
              value={f.sort}
              options={[
                ["score", "社区评分 ↓"],
                ["count", "点评数量 ↓"],
                ["remaining", "余量 ↓"],
              ]}
              change={(sort) => change({ sort: sort as Filters["sort"] })}
            />
            <button
              className={f.sort === "remaining" ? "accent" : ""}
              onClick={() => change({ sort: "remaining" })}
            >
              余量 <ArrowDown size={12} />
            </button>
            <div>试排</div>
          </div>
          <div className="mobile-sort">
            <span>排序</span>
            <Drop
              label="移动端排序"
              value={f.sort}
              options={[
                ["score", "社区评分 ↓"],
                ["count", "点评数量 ↓"],
                ["remaining", "余量 ↓"],
              ]}
              change={(sort) => change({ sort: sort as Filters["sort"] })}
            />
          </div>
          {selected.length ? (
            selected.map((item) => (
              <CourseRow key={item.row.section} item={item} />
            ))
          ) : (
            <Empty
              heading={
                noCurrentModule
                  ? "本学期没有归入“" + f.module + "”的常规模块班级"
                  : noEvidence && f.seat === "official"
                    ? "教务尚未给出这些班的可选余量"
                    : noEvidence && f.seat === "calculated"
                      ? "尚无可按容量核对的班级"
                      : "没有符合当前条件的班级"
              }
              action={<ResetFilters keepModule={keepModule} />}
            >
              {noCurrentModule
                ? "按教务现行归属筛选，带年份或专项的标签可在详情核对。"
                : noEvidence && f.seat !== "historical"
                  ? "选课开放后可在数据连接页核对。现在可以切回“有余量”查看往届估计。"
                  : "可以放宽时间、余量或课程模块，查看具体原因。"}
            </Empty>
          )}
        </>
      )}
    </>
  );
}
