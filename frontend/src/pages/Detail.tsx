import { Reviews } from "./Reviews";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import { useApp } from "../shared/context";
import {
  bases,
  courseLink,
  dateText,
  kindName,
  period,
  searchLink,
  shortSection,
  weeks,
} from "../shared/format";
import { Alert, Empty, TrialButton } from "../components/Common";

export function CourseDetail({ id }: { id: string }) {
  const { rows, back } = useApp();
  const item = rows.find((x) => x.row.section === id);
  if (!item)
    return (
      <Empty
        heading="本学期目录中没有这个教学班"
        action={
          <button className="button" onClick={back}>
            返回列表
          </button>
        }
      />
    );
  const r = item.row,
    s = item.seats;
  const destination = item.listing
    ? courseLink(item.listing)
    : searchLink(r.name);
  const conflicts = item.conflicts.length > 0;
  return (
    <>
      <div className="between flex detail-back">
        <button onClick={back}>
          <ArrowLeft size={16} />
          返回列表
        </button>
        <span className="eye">04　/　COURSE DETAILS</span>
      </div>
      <div className="title detail-title">
        <div>
          <div className="eye accent">
            {shortSection(r.section)}　 /　 {kindName[r.kind]}{" "}
            {r.modules.join(" / ")}
          </div>
          <h1>{r.name}</h1>
        </div>
        <div className="actions">
          <a
            className="button"
            href={destination}
            target="_blank"
            rel="noreferrer"
          >
            {item.listing ? "选课社区" : "社区搜索"}
            <ArrowUpRight size={15} />
          </a>
          <TrialButton item={item} large />
        </div>
      </div>
      <div className="column section detail-body">
        <aside className="panel fact-panel">
          <div className="between flex">
            <h2>
              {s.free === null
                ? "余量待核实"
                : (s.basis === "historical" ? "估余 " : "余 ") + s.free + " 人"}
            </h2>
            <span className="pill">
              {conflicts
                ? "时间冲突"
                : r.time_uncertain
                  ? "时间待核实"
                  : "与课表兼容"}
            </span>
          </div>
          <p className="seat-description">
            {bases[s.basis]}　·　{s.reason}
          </p>
          <dl>
            <div>
              <dt>本期已选</dt>
              <dd>{r.enrolled === null ? "未公布" : r.enrolled + " 人"}</dd>
            </div>
            <div>
              <dt>{s.basis === "historical" ? "估计容量" : "公布容量"}</dt>
              <dd>{s.limit === null ? "未公布" : s.limit + " 人"}</dd>
            </div>
            <div>
              <dt>上年同师</dt>
              <dd>
                {s.last_count === null ? "—" : s.last_count + " 人"}
                {s.matched.length > 0 && (
                  <small>{s.matched.map(shortSection).join("、")}</small>
                )}
              </dd>
            </div>
            <div>
              <dt>任课教师</dt>
              <dd>{r.teacher || "待定"}</dd>
            </div>
            {r.team.length > 1 && (
              <div>
                <dt>合上教师</dt>
                <dd>{r.team.join("、")}</dd>
              </div>
            )}
            <div>
              <dt>上课时间</dt>
              <dd>
                {r.meetings.map((m, i) => (
                  <span className="slot" key={i}>
                    {period(m)}
                    <small>{weeks(m.weeks)}</small>
                  </span>
                ))}
                {r.time_uncertain && (r.when || "待定")}
              </dd>
            </div>
            <div>
              <dt>上课地点</dt>
              <dd>{r.location || "待定"}</dd>
            </div>
            <div>
              <dt>学分</dt>
              <dd>{r.credits ?? "—"}</dd>
            </div>
            <div>
              <dt>开课单位</dt>
              <dd>{r.department || "—"}</dd>
            </div>
            {r.kind === "general" && (
              <div>
                <dt>教务归属</dt>
                <dd>
                  {r.modules.join(" / ") || "未标常规模块"}
                  <small>{r.module_labels}</small>
                </dd>
              </div>
            )}
            <div>
              <dt>个人资格</dt>
              <dd>
                {
                  { unknown: "未核实", yes: "可选", no: "不可选" }[
                    r.eligibility
                  ]
                }
              </dd>
            </div>
            <div>
              <dt>更新于</dt>
              <dd>
                {dateText(r.observed)}
                <small>{r.source}</small>
              </dd>
            </div>
          </dl>
          {conflicts && (
            <Alert>
              {item.conflicts.map((x) => (
                <div key={x}>{x}</div>
              ))}
            </Alert>
          )}
          {r.note && (
            <div className="notes">
              <h4>教务备注</h4>
              <p>{r.note}</p>
            </div>
          )}
          {item.tags.length > 0 && (
            <p className="keywords">{item.tags.join("　/　")}</p>
          )}
          <a href="#schedule" className="text-link">
            查看我的课表 <ArrowUpRight size={14} />
          </a>
        </aside>
        <Reviews
          key={JSON.stringify([
            r.term,
            r.kind,
            r.section,
            r.code,
            r.name,
            r.teacher,
          ])}
          item={item}
        />
      </div>
    </>
  );
}
