import { useCallback, useState, useRef, useEffect } from "react";
import type { Kind, Candidate, Overview, Session } from "../shared/types";
import { api, errorText } from "../shared/api";

export function useWorkspace(term: string, kind: Kind) {
  const [loaded, data] = useState<{
    overview: Overview;
    rows: Candidate[];
    kind: Kind;
  } | null>(null);
  const [session, update] = useState<Session | null>(null);
  const [failure, fail] = useState("");
  const stamp = useRef(0);
  const current = useRef({ term, kind });
  current.current = { term, kind };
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
      if (overview.version !== status.version) {
        fail("课程正在更新，正在重新读取。");
        return;
      }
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
        } else if (s.version !== session?.version || failure) await refresh();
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
    session?.job.running,
    session?.connection.opening,
    failure,
    refresh,
  ]);
  return { session, loaded, refresh, failure };
}
