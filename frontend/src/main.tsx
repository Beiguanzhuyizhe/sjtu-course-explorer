import { createRoot } from "react-dom/client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, LoaderCircle, X } from "lucide-react";
import { AppContext } from "./context";
import type { DialogView, UI } from "./context";
import { APIErrorBoundary } from "./components/Boundary";
import { initialFilters } from "./types";
import type {
  Route,
  Candidate,
  Kind,
  Overview,
  Session,
  Filters,
} from "./types";
import { defaultTerm } from "./format";
import { api, errorText } from "./api";
import { Header, JobBar, Logo, SiteFooter, pages } from "./components/Common";
import { Dialogs } from "./components/Dialogs";
import { Ocean } from "./components/Ocean";
import { Home } from "./pages/Home";
import { Courses } from "./pages/Courses";
import { Discover } from "./pages/Discover";
import { CourseDetail } from "./pages/Detail";
import { Timetable } from "./pages/Schedule";
import { Sources } from "./pages/Sources";
import "./styles/base.css";
import "./styles/pages.css";
import "./styles/responsive.css";

function locationInfo() {
  const [name, q] = location.hash.slice(1).split("?");
  const route = Object.hasOwn(pages, name) ? (name as Route) : "home";
  const params = new URLSearchParams(q);
  return {
    route,
    id: params.get("id") || "",
    kind: params.get("kind"),
    term: params.get("term"),
    params,
  };
}
const isTerm = (t: string | null): t is string =>
  !!t &&
  /^20\d\d-20\d\d-[123]$/.test(t) &&
  Number(t.slice(0, 4)) + 1 === Number(t.slice(5, 9));
function linkedFilters(params: URLSearchParams, current: Filters): Filters {
  const next = { ...current };
  const seat = params.get("seat");
  if (
    seat &&
    [
      "available",
      "official",
      "calculated",
      "historical",
      "uncertain",
      "full",
      "planned",
      "all",
    ].includes(seat)
  )
    next.seat = seat;
  const module = params.get("module");
  if (
    module !== null &&
    ["", "艺术", "人文", "社科", "自科", "工程", "unlisted"].includes(module)
  )
    next.module = module;
  const interestMode = params.get("mode");
  if (
    interestMode === "available" ||
    interestMode === "uncertain" ||
    interestMode === "all"
  )
    next.interestMode = interestMode;
  return next;
}
function App() {
  const [where, setWhere] = useState(locationInfo),
    { route, id } = where;
  const [term, termState] = useState(() => {
    const t = where.term || sessionStorage.getItem("term");
    return isTerm(t) ? t : defaultTerm();
  });
  const [kind, category] = useState<Kind>(() =>
    (where.kind || sessionStorage.getItem("kind")) === "general"
      ? "general"
      : "elective",
  );
  const [loaded, data] = useState<{
    overview: Overview;
    rows: Candidate[];
    kind: Kind;
  } | null>(null);
  const [session, update] = useState<Session | null>(null);
  const [filters, setFilters] = useState(() =>
    linkedFilters(where.params, initialFilters),
  );
  const [dialog, modal] = useState<DialogView>(null),
    [toast, notify] = useState(""),
    [failure, fail] = useState(""),
    [showTop, top] = useState(false);
  const [switching, confirmSwitch] = useState(false);
  const stamp = useRef(0),
    restore = useRef(0),
    before = useRef<Route>("courses"),
    internalDetail = useRef(false),
    notifyTimer = useRef(0);
  const current = useRef({ term, kind });
  current.current = { term, kind };
  const notice = useCallback((txt: string) => {
    notify(txt);
    window.clearTimeout(notifyTimer.current);
    notifyTimer.current = window.setTimeout(() => notify(""), 4500);
  }, []);
  const refresh = useCallback(async () => {
    const ticket = ++stamp.current,
      scope = current.current;
    try {
      const status = await api.status();
      if (ticket !== stamp.current) return;
      update(status);
      if (status.connection.mismatch) {
        data(null);
        return;
      }
      const [overview, rows] = await Promise.all([
        api.state(scope.term),
        api.courses(scope.term, scope.kind),
      ]);
      if (ticket !== stamp.current) return;
      data({ overview, rows, kind: scope.kind });
      fail("");
    } catch (e) {
      if (ticket === stamp.current) fail(errorText(e));
    }
  }, []);
  useEffect(() => {
    sessionStorage.setItem("term", term);
    sessionStorage.setItem("kind", kind);
    refresh();
  }, [term, kind, refresh]);
  useEffect(() => {
    let active = true,
      timer = 0;
    const tick = async () => {
      try {
        const s = await api.status();
        if (!active) return;
        if (session && s.generation !== session.generation) {
          sessionStorage.removeItem("term");
          sessionStorage.removeItem("kind");
          history.replaceState(null, "", location.pathname + "#home");
          location.reload();
          return;
        }
        if (s.connection.mismatch) {
          data(null);
          update(s);
        } else if (
          s.job.revision !== session?.job.revision ||
          (!s.job.running && s.version !== session?.version) ||
          failure
        )
          await refresh();
        else update(s);
      } catch (e) {
        if (active) fail(errorText(e));
      }
      if (active)
        timer = window.setTimeout(
          tick,
          session?.job.running || session?.connection.opening ? 1200 : 3000,
        );
    };
    timer = window.setTimeout(tick, 1600);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [
    session?.generation,
    session?.version,
    session?.job.revision,
    session?.job.running,
    session?.connection.opening,
    failure,
    refresh,
  ]);
  useEffect(() => {
    history.scrollRestoration = "manual";
    function change() {
      const next = locationInfo();
      if (
        next.route === "detail" ||
        next.route === "courses" ||
        next.route === "discover"
      ) {
        if (next.route !== "detail" && next.params.size) {
          setFilters((f) => linkedFilters(next.params, f));
        }
        if (isTerm(next.term)) termState(next.term);
        if (next.kind === "general" || next.kind === "elective")
          category(next.kind);
      }
      setWhere(next);
      modal(null);
    }
    function onScroll() {
      top(window.scrollY > 700);
    }
    window.addEventListener("hashchange", change);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("hashchange", change);
      window.removeEventListener("scroll", onScroll);
    };
  }, []);
  useEffect(() => {
    if (
      (route !== "courses" && route !== "discover") ||
      locationInfo().route !== route
    )
      return;
    const params = new URLSearchParams({ kind, term });
    if (route === "discover") params.set("mode", filters.interestMode);
    else {
      if (kind === "general") params.set("module", filters.module);
      if (filters.seat !== "available") params.set("seat", filters.seat);
    }
    const hash = "#" + route + "?" + params;
    if (hash !== location.hash) history.replaceState(null, "", hash);
  }, [
    route,
    where,
    kind,
    term,
    filters.module,
    filters.interestMode,
    filters.seat,
  ]);
  useEffect(() => {
    document.title = "课海 · " + pages[route][1];
    const frame = requestAnimationFrame(() => {
      window.scrollTo(0, route === before.current ? restore.current : 0);
      if (route !== "detail") restore.current = 0;
    });
    return () => cancelAnimationFrame(frame);
  }, [route, term, kind, id]);
  const navigate = (page: Route) => {
    modal(null);
    if (location.hash === "#" + page) window.scrollTo(0, 0);
    else location.hash = page;
  };
  const setKind = (k: Kind) => {
    if (kind !== k) {
      category(k);
      setFilters((f) => ({ ...initialFilters, interestMode: f.interestMode }));
      if (route === "detail") navigate("courses");
    }
  };
  const setTerm = (t: string) => {
    if (t === term) return;
    termState(t);
    setFilters(initialFilters);
    if (route === "detail") navigate("courses");
  };
  const run: UI["run"] = async (fn, success) => {
    try {
      const result = await fn();
      if (success) notice(success);
      return result;
    } catch (e) {
      notice(errorText(e));
    }
  };
  if (session?.connection.mismatch)
    return (
      <div className="screen-message">
        <Logo />
        <h2>教务账号已变化</h2>
        <p>已停止显示原用户的数据。切换会清除本机所有课表、点评和登录记录。</p>
        <button
          className="primary"
          onClick={async () => {
            if (!switching) {
              confirmSwitch(true);
              return;
            }
            if (await run(api.reset)) {
              sessionStorage.clear();
              location.replace(location.pathname + "#home");
              location.reload();
            }
          }}
        >
          {switching ? "确认清除本机数据并切换" : "切换用户"}
        </button>
        {toast}
      </div>
    );
  if (
    !session ||
    !loaded ||
    loaded.overview.term !== term ||
    loaded.kind !== kind
  ) {
    return (
      <div className="screen-message">
        <Logo />
        {failure ? (
          <>
            <p>{failure}</p>
            <button className="button" onClick={refresh}>
              重试连接
            </button>
          </>
        ) : (
          <LoaderCircle size={20} className="spin" />
        )}
      </div>
    );
  }
  const { overview, rows } = loaded;
  const view: UI["view"] = (c) => {
    internalDetail.current = true;
    before.current = route;
    restore.current = window.scrollY;
    location.hash =
      "detail?" +
      new URLSearchParams({ id: c.row.section, kind: c.row.kind, term });
  };
  const back = () => {
    if (internalDetail.current) history.back();
    else navigate("courses");
  };
  const toggle = async (c: Candidate) => {
    const p = await run(
      () =>
        api.plan(
          term,
          { section: c.row.section, kind: c.row.kind },
          !c.planned,
          overview.version,
        ),
      c.planned
        ? "已移出试排"
        : c.conflicts.length
          ? "已加入试排，存在时间冲突"
          : "已加入试排",
    );
    if (p) await refresh();
  };
  const sync: UI["sync"] = async (mode, kinds = [kind]) => {
    if (await run(() => api.sync(term, kinds, mode))) await refresh();
  };
  return (
    <AppContext.Provider
      value={{
        term,
        setTerm,
        kind,
        setKind,
        session,
        route,
        overview,
        rows,
        filters,
        setFilters,
        notice,
        run,
        modal,
        navigate,
        view,
        back,
        refresh,
        sync,
        toggle,
      }}
    >
      <div className={"site " + (route === "home" ? "ink" : "paper")}>
        {route === "home" && <Ocean />}
        <Header />
        <main key={term}>
          <JobBar />
          {failure && <div className="alert">{failure}</div>}
          {!session.job.running && session.job.error && route !== "sources" && (
            <a className="alert" href="#sources">
              {session.job.error}　查看连接
            </a>
          )}
          {route === "home" ? (
            <Home />
          ) : route === "courses" ? (
            <Courses />
          ) : route === "discover" ? (
            <Discover />
          ) : route === "detail" ? (
            <CourseDetail id={id} />
          ) : route === "schedule" ? (
            <Timetable />
          ) : (
            <Sources />
          )}
        </main>
        <SiteFooter />
        {showTop && (
          <button
            aria-label="回到顶部"
            className="backtop"
            onClick={() => window.scrollTo({ top: 0 })}
          >
            <ArrowUp size={17} />
          </button>
        )}
        {dialog && <Dialogs key={dialog} which={dialog} />}
        {toast && (
          <div className="toast" role="status">
            {toast}
            <button onClick={() => notify("")} aria-label="关闭消息">
              <X size={14} />
            </button>
          </div>
        )}
      </div>
    </AppContext.Provider>
  );
}
createRoot(document.getElementById("root")!).render(
  <APIErrorBoundary>
    <App />
  </APIErrorBoundary>,
);
