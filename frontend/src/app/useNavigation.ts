import { useEffect, useState, useRef } from "react";
import type { DialogView, UI } from "../shared/context";
import type { Filters, Kind, Route } from "../shared/types";
import { initialFilters } from "../shared/types";
import { defaultTerm } from "../shared/format";
import { pages } from "../components/Common";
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
export function useNavigation() {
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
  const [filters, setFilters] = useState(() =>
    linkedFilters(where.params, initialFilters),
  );
  const [dialog, modal] = useState<DialogView>(null);
  const [showTop, top] = useState(false);
  const restore = useRef(0),
    before = useRef<Route>("courses"),
    internalDetail = useRef(false);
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

  return {
    route,
    id,
    term,
    kind,
    setTerm,
    setKind,
    filters,
    setFilters,
    dialog,
    modal,
    navigate,
    view,
    back,
    showTop,
  };
}
