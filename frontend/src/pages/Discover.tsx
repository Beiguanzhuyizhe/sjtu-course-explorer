import { filterItems } from "../shared/filters";
import { ArrowRight, ArrowUpRight, LoaderCircle, Pencil } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../shared/api";
import { useApp } from "../shared/context";
import {
  availability,
  period,
  rating,
  states,
  restriction,
} from "../shared/format";
import { Empty, NoData, PageTitle, Tabs } from "../components/Common";
import type { Focus } from "../shared/types";

export function Discover() {
  const {
    kind,
    filters,
    setFilters,
    rows,
    view,
    term,
    overview,
    session,
    run,
    refresh,
    notice,
  } = useApp();
  const prefs = overview.profile.interests;
  const savedFocus =
    kind === "general" ? overview.profile.general_focus : prefs.focus;
  const [value, setValue] = useState(prefs.text),
    [focus, setFocus] = useState<Focus>(savedFocus),
    [assist, setAssist] = useState(false),
    [busy, setBusy] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    setValue(prefs.text);
  }, [prefs.text, term]);
  useEffect(() => {
    setFocus(savedFocus);
  }, [savedFocus, kind, term]);
  const selected = filterItems(rows, filters, true);
  const all = rows.filter((x) => x.tags.length);
  const topical = all.filter(
    (x) => !filters.topic || x.tags.includes(filters.topic),
  );
  const modes = [
    ["available", "可排且有余量"],
    ["uncertain", "待核实"],
    ["all", "全部匹配"],
  ] as const;
  async function match() {
    setBusy(true);
    const r = await run(() =>
      api.interests(term, value, focus, session.ai && assist, kind),
    );
    if (r) {
      setFilters((f) => ({ ...f, topic: "" }));
      await refresh();
      if (r.notice) notice(r.notice);
    }
    setBusy(false);
  }
  return (
    <>
      <PageTitle right={<Tabs />} />
      <div className="column section discover">
        <div>
          <section className="panel sticky">
            <div className="between flex">
              <b>这学期想学什么？</b>
              <button
                className="text-link"
                onClick={() => input.current?.focus()}
              >
                编辑 <Pencil size={14} />
              </button>
            </div>
            <textarea
              className="raw"
              ref={input}
              rows={5}
              aria-label="兴趣描述"
              maxLength={1200}
              placeholder="想练习公开表达，读懂现代绘画，或亲手搭一台机器人……"
              value={value}
              onChange={(e) => setValue(e.target.value)}
            />
            {prefs.include.length > 0 && (
              <div className="topic-choices" aria-label="按兴趣筛选">
                {prefs.include.map((topic) => (
                  <button
                    key={topic}
                    aria-pressed={filters.topic === topic}
                    onClick={() =>
                      setFilters((f) => ({
                        ...f,
                        topic: f.topic === topic ? "" : topic,
                      }))
                    }
                  >
                    {topic}
                  </button>
                ))}
              </div>
            )}
            {prefs.expanded.length > 0 && (
              <p className="keywords">延伸　{prefs.expanded.join("、")}</p>
            )}
            {prefs.exclude.length > 0 && (
              <p className="keywords">排除　{prefs.exclude.join("、")}</p>
            )}
            <label className="form-label">
              {kind === "general" ? "通识课" : "公选课"}点评侧重点
              <select
                value={focus}
                onChange={(e) => setFocus(e.target.value as Focus)}
              >
                <option value="learning">讲授质量与学习收获</option>
                <option value="workload">给分与课业负担</option>
                <option value="balanced">综合体验</option>
              </select>
            </label>
            {session.ai && (
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={assist}
                  onChange={(e) => setAssist(e.target.checked)}
                />
                使用 DeepSeek 扩展兴趣词
              </label>
            )}
            <button className="primary" onClick={match} disabled={busy}>
              {busy ? <LoaderCircle size={16} className="spin" /> : null}
              {prefs.text ? "重新匹配" : "寻找课程"}
              <ArrowRight size={16} />
            </button>
          </section>
        </div>
        <section>
          {!overview.tables[kind] ? (
            <NoData />
          ) : (
            <>
              <div className="match-controls between">
                <span className="notice">
                  社区评分 ↓　·　{selected.length} 班
                </span>
                <div className="switch-links">
                  {modes.map(([flag, label]) => (
                    <button
                      key={flag}
                      className={filters.interestMode === flag ? "on" : ""}
                      aria-pressed={filters.interestMode === flag}
                      onClick={() =>
                        setFilters((f) => ({ ...f, interestMode: flag }))
                      }
                    >
                      {label}{" "}
                      {flag === "all"
                        ? topical.length
                        : topical.filter((x) => x.status === flag).length}
                    </button>
                  ))}
                </div>
              </div>
              {!prefs.text ? (
                <Empty heading="写下兴趣，找到相关的教学班">
                  可以写课程主题、想练的技能，也可以说想避开什么。
                </Empty>
              ) : selected.length === 0 ? (
                <Empty
                  heading={
                    filters.topic
                      ? "这一组暂时没有符合条件的“" + filters.topic + "”课程"
                      : all.length
                        ? "当前范围没有匹配的班级"
                        : "暂无匹配的课程"
                  }
                  action={
                    all.length ? (
                      <button
                        className="button"
                        onClick={() =>
                          setFilters((f) => ({
                            ...f,
                            interestMode: "all",
                            topic: "",
                          }))
                        }
                      >
                        查看全部 {all.length} 班
                      </button>
                    ) : (
                      <a href="#courses" className="button">
                        浏览课程目录 <ArrowRight size={14} />
                      </a>
                    )
                  }
                />
              ) : (
                selected.map((c, i) => (
                  <article className="interest" key={c.row.section}>
                    <div className="between flex">
                      <h3>
                        <button onClick={() => view(c)}>
                          <small className="num accent">
                            {String(i + 1).padStart(2, "0")}
                          </small>
                          {c.row.name}
                          <ArrowUpRight size={21} />
                        </button>
                      </h3>
                      <span className="num">{rating(c.rating)} / 5</span>
                    </div>
                    <p>{c.reason}</p>
                    {restriction(c.row.note) && (
                      <p className="caution requirement">
                        {restriction(c.row.note)}
                      </p>
                    )}
                    <div className="flex interest-meta">
                      <span className="pill">
                        {c.tags.slice(0, 3).join(" / ")}
                      </span>
                      <span>{c.row.teacher || "教师待定"}</span>
                      <span>
                        {c.row.meetings.map(period).join("、") || "时间待定"}
                      </span>
                      <span>{availability(c)}</span>
                      {c.count > 0 && <span>{c.count} 条评价</span>}
                      {c.status !== "available" && (
                        <span className="caution">{states[c.status]}</span>
                      )}
                    </div>
                  </article>
                ))
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
