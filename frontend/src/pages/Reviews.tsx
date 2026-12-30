import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, RefreshCw, LoaderCircle } from "lucide-react";
import { api, errorText } from "../shared/api";
import { useApp } from "../shared/context";
import {
  courseLink,
  rating,
  relations,
  reviewLink,
  shortSection,
} from "../shared/format";
import { Alert } from "../components/Common";
import type { Candidate, Detail, Listing, PickRef } from "../shared/types";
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
function useReviews({ item }: { item: Candidate }) {
  const { term, session, refresh, overview } = useApp();
  const [details, set] = useState<Detail | null>(null),
    [error, fail] = useState(""),
    [loading, wait] = useState("");
  const pick: PickRef = { section: item.row.section, kind: item.row.kind };
  const identity = item.row.section;
  const requested = useRef(false);
  const request = useRef(0);
  useEffect(() => {
    const ticket = ++request.current;
    wait("");
    fail("");
    api
      .detail(term, pick)
      .then((data) => {
        if (ticket === request.current) set(data);
      })
      .catch((e) => {
        if (ticket === request.current) fail(errorText(e));
      });
    return () => {
      request.current++;
    };
  }, [identity, term, item.count, item.checked, overview.version]);
  const data = details?.digest;
  const same = details?.listings.filter((x) => x.relation !== "teacher") || [];
  const other = details?.listings.filter((x) => x.relation === "teacher") || [];
  async function load(action: "reviews" | "summary", force = false) {
    const ticket = ++request.current;
    fail("");
    wait(action);
    try {
      const result = await (action === "reviews"
        ? api.reviews(term, pick, force)
        : api.summarize(term, pick));
      if (ticket !== request.current) return;
      set(result);
      await refresh();
    } catch (e) {
      if (ticket === request.current) fail(errorText(e));
    } finally {
      if (ticket === request.current) wait("");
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

  return { details, data, same, other, error, loading, load };
}

export function Reviews({ item }: { item: Candidate }) {
  const { session, modal } = useApp();
  const { details, data, same, other, error, loading, load } = useReviews({
    item,
  });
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
          {details && <Highlights details={details} />}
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
      {details && <References details={details} />}
    </section>
  );
}
function Highlights({ details }: { details: Detail }) {
  const data = details.digest;
  return (
    <>
      {" "}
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
    </>
  );
}
function References({ details }: { details: Detail }) {
  return (
    <>
      {" "}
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
    </>
  );
}
