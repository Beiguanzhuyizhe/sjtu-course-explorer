import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowUpRight, RefreshCw, LoaderCircle } from "lucide-react";
import { api, errorText } from "../api";
import { useApp } from "../context";
import {
  bases,
  courseLink,
  dateText,
  kindName,
  period,
  rating,
  relations,
  reviewLink,
  searchLink,
  shortSection,
  weeks,
} from "../format";
import { Alert, Empty, TrialButton } from "../components/Common";
import type { Candidate, Detail, Listing, PickRef } from "../types";

function CommunityLink({ entry }: { entry: Listing }) {
  return (
    <a
      className="review-link"
      href={courseLink(entry.id)}
      target="_blank"
      rel="noreferrer"
    >
      <span>
        {entry.title} · {entry.teacher}
      </span>
      <span className="meta">
        {entry.code}　{relations[entry.relation]}　{rating(entry.rating)} / 5
        {"　"}
        {entry.count} 条 <ArrowUpRight size={13} />
      </span>
    </a>
  );
}
function Reviews({ item }: { item: Candidate }) {
  const { term, session, modal, refresh } = useApp();
  const [details, set] = useState<Detail | null>(null),
    [error, fail] = useState(""),
    [loading, wait] = useState("");
  const pick: PickRef = { section: item.row.section, kind: item.row.kind };
  const identity = item.row.section;
  const requested = useRef(false);
  useEffect(() => {
    let active = true;
    api
      .detail(term, pick)
      .then((data) => {
        if (active) set(data);
      })
      .catch((e) => {
        if (active) fail(errorText(e));
      });
    return () => {
      active = false;
    };
  }, [identity, term, item.count, item.checked]);
  const data = details?.digest;
  const same = details?.listings.filter((x) => x.relation !== "teacher") || [];
  const other = details?.listings.filter((x) => x.relation === "teacher") || [];
  async function load(action: "reviews" | "summary", force = false) {
    fail("");
    wait(action);
    try {
      if (action === "reviews") {
        const result = await api.reviews(term, pick, force);
        set(result);
        await refresh();
      } else set(await api.summarize(term, pick));
    } catch (e) {
      fail(errorText(e));
    } finally {
      wait("");
    }
  }
  useEffect(() => {
    if (
      requested.current ||
      !data ||
      loading ||
      error ||
      !item.row.teacher ||
      !session.connection.community ||
      session.job.running ||
      (item.checked && data.known >= data.total)
    )
      return;
    requested.current = true;
    void load("reviews");
  }, [
    data,
    loading,
    error,
    item.checked,
    item.row.teacher,
    session.connection.community,
    session.job.running,
  ]);

  return (
    <section className="panel review-panel">
      <div className="between flex review-top">
        <h2>学生怎么说</h2>
        <div className="score-title">
          <span>{rating(item.rating)}</span> / 5　 ·　 {item.count} 条评价
        </div>
      </div>
      {error && <Alert>{error}</Alert>}
      {!details && !error && <p className="soft">正在读取本机点评…</p>}
      {data && (
        <>
          {item.relation === "legacy" && (
            <p className="small-note">此评分来自同名同师的其他课号。</p>
          )}
          {same.length > 1 &&
            !data.from_other_courses &&
            data.total > item.count && (
              <p className="small-note">
                上方评分取自{same.find((x) => x.id === item.listing)?.code}
                ，原评含同名同师的其他课号。
              </p>
            )}
          {data.from_other_courses && (
            <Alert>以下点评来自同一位老师的其他课程，仅参考讲授风格。</Alert>
          )}
          {data.summary.length > 0 && (
            <div className="summary">
              <div className="summary-head">
                {data.source}　/　{data.known} 条点评
                {data.known < data.total ? "（部分）" : ""}
              </div>
              {data.summary.map((line, i) => (
                <p key={i}>{line}</p>
              ))}
            </div>
          )}
          <div className="review-actions">
            <span>
              {data.known
                ? "精选 " +
                  data.highlights.length +
                  " 条原评 · 已读 " +
                  data.known +
                  " / " +
                  data.total
                : "课程点评"}
            </span>
            {loading && (
              <span>
                <LoaderCircle size={13} className="spin" />{" "}
                {loading === "summary" ? "提炼中" : "读取中"}
              </span>
            )}
            {!loading &&
              session.ai &&
              data.known >= 3 &&
              data.source !== "DeepSeek" && (
                <button className="text-link" onClick={() => load("summary")}>
                  用 DeepSeek 摘要 <ArrowUpRight size={13} />
                </button>
              )}
            {!loading && item.row.teacher && (
              <button
                disabled={session.job.running}
                className="text-link"
                onClick={() =>
                  session.connection.community
                    ? load("reviews", data.known > 0)
                    : modal("authorize")
                }
              >
                {session.connection.community
                  ? data.known
                    ? "更新点评"
                    : "读取点评"
                  : "连接社区"}
                <RefreshCw size={13} />
              </button>
            )}
          </div>
          {!loading && !data.known && (
            <p className="empty-reviews">
              {!item.row.teacher
                ? "教务开课表尚无此班教师，无法核对同师点评。"
                : !item.checked
                  ? "尚未查询这门课的同师点评。"
                  : data.total
                    ? "本机尚未缓存原文，可以读取点评或直达社区原页。"
                    : "没有找到同课同师或该教师其他课的可用点评。"}
            </p>
          )}
          {data.highlights.map((x) => {
            const src = details?.listings.find((i) => i.id === x.listing_id);
            return (
              <article key={x.review.id} className="review">
                <div className="between meta">
                  <span>
                    {x.review.term || "学期未标注"}
                    {"　"}
                    {src?.relation === "teacher" ? src.title : src?.code}
                    {"　"}
                    {x.themes.slice(0, 2).join(" / ")}
                  </span>
                  <a
                    href={reviewLink(x.review.id)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    原帖 <ArrowUpRight size={12} />
                  </a>
                </div>
                <p>{x.review.text}</p>
              </article>
            );
          })}
          {same.length > 0 && (
            <div className="sources-list">
              <h4>同课同师</h4>
              {same.map((x) => (
                <CommunityLink key={x.id} entry={x} />
              ))}
            </div>
          )}
          {other.length > 0 && (
            <div className="sources-list">
              <h4>同师其他课程</h4>
              {other.map((x) => (
                <CommunityLink key={x.id} entry={x} />
              ))}
            </div>
          )}
        </>
      )}
      {details && details.reference.length > 0 && (
        <details className="prior">
          <summary>上年同课的教学班　{details.reference.length}</summary>
          {details.reference.map((x) => (
            <p key={x.section}>
              {shortSection(x.section)}　{x.teacher}　{x.enrolled ?? "—"} 人　
              {x.when}
            </p>
          ))}
        </details>
      )}
    </section>
  );
}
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
        <Reviews key={r.section} item={item} />
      </div>
    </>
  );
}
