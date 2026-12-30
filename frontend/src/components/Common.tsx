import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import {
  ArrowRight,
  ChevronDown,
  Check,
  Plus,
  X,
  ArrowUpRight,
  RefreshCw,
  Undo2,
  Database,
  AlertCircle,
} from "lucide-react";
import { useApp } from "../shared/context";
import { kindName, shortTerm } from "../shared/format";
import type { Candidate, Route, Kind } from "../shared/types";
import { api } from "../shared/api";

export const pages: Record<Route, [string, string, string]> = {
  home: ["01", "首页", "HOME"],
  courses: ["02", "查课程", "COURSE INDEX"],
  discover: ["03", "按兴趣找", "DISCOVER"],
  detail: ["04", "教学班详情", "COURSE DETAILS"],
  schedule: ["05", "我的课表", "TIMETABLE"],
  sources: ["06", "数据连接", "SOURCES"],
};
export function Logo() {
  return (
    <a href="#home" className="brand" aria-label="课海首页">
      <svg width="43" height="36" viewBox="0 0 43 36" fill="none">
        <circle cx="28" cy="9" r="6" fill="#ff6635" />
        <path
          d="M1 16Q9 8 20 16T42 16M1 23Q9 15 20 23T42 23M1 30Q9 22 20 30T42 30"
          stroke="currentColor"
          strokeWidth="2.6"
        />
      </svg>
      课海
      <small>
        COURSE
        <br />
        TIDE
      </small>
    </a>
  );
}
export function Header() {
  const { term, route, session, modal, overview } = useApp();
  const { school, community } = session.connection;
  const online = school && community;
  return (
    <header className="site-head">
      <Logo />
      <nav aria-label="主导航">
        {(["courses", "discover", "schedule", "sources"] as Route[]).map(
          (r) => (
            <a
              key={r}
              className={
                r === route || (r === "courses" && route === "detail")
                  ? "on"
                  : ""
              }
              href={"#" + r}
            >
              {pages[r][1]}
              {r === "schedule" && overview.plans.length > 0 && (
                <span className="badge">{overview.plans.length}</span>
              )}
            </a>
          ),
        )}
      </nav>
      <div className="term flex">
        <button onClick={() => modal("term")} aria-label="切换学期">
          {shortTerm(term)}
          <ChevronDown size={14} />
        </button>
        <button className="status-link" onClick={() => modal("authorize")}>
          <i
            className={
              "dot " + (online ? "online" : school || community ? "half" : "")
            }
          />
          {online
            ? "已连接"
            : school
              ? "教务已连"
              : community
                ? "社区已连"
                : "本机运行"}
        </button>
      </div>
    </header>
  );
}
export function PageTitle({
  right,
  title,
}: {
  right?: ReactNode;
  title?: string;
}) {
  const { route } = useApp();
  const [no, cn, en] = pages[route];
  return (
    <div className="title">
      <div>
        <div className="eye">
          <span className="accent">{no}　/</span>　{en}
        </div>
        <h1>{title || cn}</h1>
      </div>
      <div className="actions">{right}</div>
    </div>
  );
}
export function Tabs() {
  const { kind, setKind } = useApp();
  return (
    <div className="tabs" role="group" aria-label="课程类别">
      {(["elective", "general"] as Kind[]).map((k) => (
        <button
          aria-pressed={kind === k}
          className={"toggle " + (kind === k ? "on" : "")}
          key={k}
          onClick={() => setKind(k)}
        >
          {kindName[k]}
        </button>
      ))}
    </div>
  );
}
export function SiteFooter() {
  const { route, session } = useApp();
  return (
    <footer>
      <span>
        COURSE TIDE　/　SJTU　　
        <span className="accent">{pages[route][0]}</span>　{pages[route][1]}
      </span>
      <a href="#sources">
        {session.job.running ? "正在同步" : "本机工作区"}{" "}
        <ArrowUpRight size={13} />
      </a>
    </footer>
  );
}
export function Empty({
  heading,
  children,
  action,
}: {
  heading: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="empty">
      <h3>{heading}</h3>
      {children && <p>{children}</p>}
      {action && <div className="empty-actions">{action}</div>}
    </section>
  );
}
export function NoData() {
  const { modal, kind, session, sync, term } = useApp();
  return (
    <Empty
      heading={"还没有这学期的" + kindName[kind]}
      action={
        <>
          <button
            disabled={session.job.running}
            className="primary"
            onClick={() =>
              session.connection.school ? sync("all") : modal("authorize")
            }
          >
            <Database size={16} />
            {session.connection.school ? "同步" + kindName[kind] : "连接数据源"}
          </button>
          <button className="text-link" onClick={() => modal("import")}>
            导入开课表 <ArrowRight size={15} />
          </button>
        </>
      }
    >
      {term}　从教务同步开课和人数，登录选课社区后可查评分与点评。
    </Empty>
  );
}
export function ResetFilters({ keepModule = false }: { keepModule?: boolean }) {
  const { setFilters } = useApp();
  return (
    <button
      className="text-link"
      onClick={() =>
        setFilters((x) => ({
          ...x,
          query: "",
          day: "",
          credit: "",
          module: keepModule ? x.module : "",
          seat: "all",
          period: "",
          week: 0,
          compatible: false,
        }))
      }
    >
      <Undo2 size={15} />
      {keepModule ? "查看本模块全部班级" : "查看全部班级"}
    </button>
  );
}
export function TrialButton({
  item,
  large = false,
}: {
  item: Candidate;
  large?: boolean;
}) {
  const { toggle, overview, navigate } = useApp();
  const pending = overview.pending.find(
    (p) => p.section === item.row.section && p.kind === item.row.kind,
  );
  if (pending)
    return (
      <button
        className="button"
        title={pending.reason}
        onClick={() => navigate("schedule")}
      >
        核对试排
      </button>
    );
  return (
    <button
      className={
        (large ? "primary" : "floatbutton") + (item.planned ? " chosen" : "")
      }
      aria-label={(item.planned ? "移出试排 " : "加入试排 ") + item.row.name}
      aria-pressed={item.planned}
      title={
        item.row.time_uncertain
          ? "时间未定"
          : item.planned
            ? "移出试排"
            : "加入试排"
      }
      onClick={() => toggle(item)}
      disabled={
        (item.row.time_uncertain || !item.row.meetings.length) && !item.planned
      }
    >
      {item.planned ? <Check size={17} /> : <Plus size={17} />}
      {large && (item.planned ? "移出试排" : "加入试排")}
    </button>
  );
}
export function JobBar() {
  const {
    session: { job },
    run,
    route,
  } = useApp();
  if (!job.running || route === "home") return null;
  return (
    <div className="jobbar" role="status">
      <span>
        <RefreshCw size={14} className="spin" />
        {job.message}
      </span>
      <button onClick={() => run(api.cancel)}>
        停止查询 <X size={13} />
      </button>
    </div>
  );
}
export function Modal({
  title,
  locked = false,
  close,
  children,
}: {
  title: string;
  locked?: boolean;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.preventDefault();
        if (!locked) close();
      }}
      onClick={(e) => {
        if (!locked && e.target === e.currentTarget) close();
      }}
      aria-label={title}
    >
      <div className="modal-content">
        <div className="between flex">
          <h3>{title}</h3>
          <button
            className="floatbutton"
            disabled={locked}
            onClick={close}
            aria-label="关闭"
          >
            <X size={17} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Alert({ children }: { children: ReactNode }) {
  return (
    <div className="alert">
      <AlertCircle size={16} />
      <div>{children}</div>
    </div>
  );
}
