import { useState } from "react";
import { useNavigation } from "./useNavigation";
import { useWorkspace } from "./useWorkspace";
import { useNotifications } from "./useNotifications";
import { AppContext, type UI } from "../shared/context";
import type { Candidate } from "../shared/types";
import { api } from "../shared/api";
import { ArrowUp, LoaderCircle, X } from "lucide-react";
import { Header, JobBar, Logo, SiteFooter } from "../components/Common";
import { Dialogs } from "../components/Dialogs";
import { Ocean } from "../components/Ocean";
import { Home } from "../pages/Home";
import { Courses } from "../pages/Courses";
import { Discover } from "../pages/Discover";
import { CourseDetail } from "../pages/Detail";
import { Timetable } from "../pages/Schedule";
import { Sources } from "../pages/Sources";

export function App() {
  const {
    term,
    kind,
    setKind,
    setTerm,
    route,
    id,
    filters,
    setFilters,
    dialog,
    modal,
    navigate,
    view,
    back,
    showTop,
  } = useNavigation();
  const { session, loaded, refresh, failure } = useWorkspace(term, kind);
  const { notice, run, toast, notify } = useNotifications();
  const [switching, confirmSwitch] = useState(false);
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
            <button className="button" onClick={() => refresh()}>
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
