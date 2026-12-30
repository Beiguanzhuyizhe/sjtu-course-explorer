import {
  ArrowUpRight,
  ArrowRight,
  ArrowUp,
  ChevronDown,
  RefreshCw,
} from "lucide-react";
import { useApp } from "../shared/context";
import {
  dateText,
  kindName,
  portalLink,
  refTerm,
  termText,
} from "../shared/format";
import { Alert, PageTitle } from "../components/Common";
import type { Kind } from "../shared/types";

export function Sources() {
  const { overview, term, session, modal, sync, navigate } = useApp();
  const { connection: c, job } = session;
  const count = overview.profile.schedule.entries.length;
  const tables = (["elective", "general"] as Kind[]).filter(
    (k) => overview.tables[k],
  );
  return (
    <>
      <PageTitle
        right={
          <button
            disabled={job.running}
            className="primary"
            onClick={() => modal("sync")}
          >
            <RefreshCw size={15} />
            同步本学期
          </button>
        }
      />
      <div className="section column data-area">
        <aside className="panel">
          <h3>本机工作区</h3>
          <p>选择学期，在独立窗口完成登录。课程和课表保存在这台电脑上。</p>
          <span className="eye">Academic term</span>
          <button
            className="selected-term between"
            onClick={() => modal("term")}
          >
            {termText(term)}
            <ChevronDown size={16} />
          </button>
          <div className="note">对照学期　{termText(refTerm(term))}</div>
          <button className="button" onClick={() => modal("import")}>
            导入教务导出文件 <ArrowUp size={15} />
          </button>
          {!!tables.length && c.school && (
            <div className="source-stat">
              <button
                className="text-link"
                disabled={job.running}
                onClick={() => sync("visible", tables)}
              >
                核对已打开的选课页 <RefreshCw size={14} />
              </button>
              <p>
                在专用窗口打开自主选课，点击查询并展开教学班。两分钟内回到这里核对人数和容量。
              </p>
            </div>
          )}
          {tables.map((k) => {
            const t = overview.tables[k]!;
            return (
              <div className="source-stat" key={k}>
                <b>
                  {kindName[k]} · {t.count} 班
                </b>
                <p>更新于 {dateText(t.observed)}</p>
                <p>
                  上年对照 {t.history ?? "—"} 班 · 评分已查 {t.reviewed} 组
                </p>
                {t.warnings.map((s) => (
                  <p key={s}>{s}</p>
                ))}
              </div>
            );
          })}
        </aside>
        <section>
          <div className="conn">
            <div>
              <b>教学信息网</b>
              <a
                className="meta"
                target="_blank"
                href={portalLink}
                rel="noreferrer"
              >
                i.sjtu.edu.cn <ArrowUpRight size={11} />
              </a>
            </div>
            <div>
              {c.school
                ? "已连接"
                : c.opening
                  ? "正在打开"
                  : c.opened
                    ? "等待登录"
                    : "未连接"}
              <p>{c.school ? "可核对开课与人数" : "本人在学校页面授权"}</p>
            </div>
            <button className="button" onClick={() => modal("authorize")}>
              管理连接 <ArrowUpRight size={15} />
            </button>
          </div>
          <div className="conn">
            <div>
              <b>选课社区</b>
              <a
                className="meta"
                target="_blank"
                href="https://course.sjtu.plus/course"
                rel="noreferrer"
              >
                course.sjtu.plus <ArrowUpRight size={11} />
              </a>
            </div>
            <div>
              {c.community ? "已连接" : c.opened ? "等待登录" : "未连接"}
              <p>
                {tables.length
                  ? "上次核对 " +
                    dateText(
                      tables
                        .map((k) => overview.tables[k]?.rated_at || "")
                        .sort()
                        .at(-1),
                    )
                  : "同课同师评分与点评"}
              </p>
            </div>
            <button
              className="button"
              disabled={job.running}
              onClick={() =>
                c.community && tables.length
                  ? sync("ratings", tables)
                  : modal("authorize")
              }
            >
              {c.community ? "更新评分" : "连接社区"} <RefreshCw size={14} />
            </button>
          </div>
          <div className="conn">
            <div>
              <b>个人课表</b>
              <span className="meta">PDF · 本地解析</span>
            </div>
            <div>
              {count + " 个已选时段"}
              <p>试排 {overview.plans.length} 个班</p>
            </div>
            <button className="button" onClick={() => navigate("schedule")}>
              查看课表 <ArrowRight size={15} />
            </button>
          </div>
          <div className="conn">
            <div>
              <b>兴趣解析与摘要</b>
              <span className="meta">DeepSeek · 可选</span>
            </div>
            <div>
              {session.ai ? "已启用" : "尚未配置"}
              <p>{session.ai ? session.model : "使用本机关键词匹配"}</p>
            </div>
            <button className="button" onClick={() => modal("key")}>
              配置密钥 <ArrowUpRight size={15} />
            </button>
          </div>
          <div className="conn">
            <div>
              <b>本机记录</b>
              <span className="meta">课程数据与偏好</span>
            </div>
            <div>
              已保存 {overview.saved_terms.length} 个学期
              <p>清理数据或切换用户</p>
            </div>
            <button className="button" onClick={() => modal("storage")}>
              管理数据 <ArrowRight size={15} />
            </button>
          </div>
          {c.note && <Alert>{c.note}</Alert>}
          {job.error && <Alert>{job.error}</Alert>}
          {!job.running && job.message && (
            <div className="source-stat">
              <b>
                {job.term}　{job.message}
              </b>
              {job.warnings.map((m) => (
                <p key={m}>{m}</p>
              ))}
              {tables.some((k) => !overview.tables[k]?.rating_complete) &&
                c.community && (
                  <button
                    className="text-link"
                    onClick={() => sync("resume", tables)}
                  >
                    继续查询未完成的评分 <ArrowRight size={14} />
                  </button>
                )}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
