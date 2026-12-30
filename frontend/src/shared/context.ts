import { createContext, useContext } from "react";
import type { Dispatch, SetStateAction } from "react";
import type {
  Candidate,
  Filters,
  Kind,
  Overview,
  Route,
  Session,
  SyncMode,
} from "./types";
export type DialogView =
  "term" | "import" | "key" | "storage" | "authorize" | "sync" | null;
export type UI = {
  route: Route;
  session: Session;
  term: string;
  setTerm: (term: string) => void;
  overview: Overview;
  kind: Kind;
  setKind: (k: Kind) => void;
  rows: Candidate[];
  filters: Filters;
  setFilters: Dispatch<SetStateAction<Filters>>;
  notice: (message: string) => void;
  modal: (d: DialogView) => void;
  navigate: (route: Route) => void;
  view: (c: Pick<Candidate, "row">) => void;
  back: () => void;
  refresh: (options?: { discard?: boolean }) => Promise<void>;
  toggle: (c: Candidate) => Promise<void>;
  sync: (mode: SyncMode, kinds?: Kind[]) => Promise<void>;
  run: <T>(fn: () => Promise<T>, success?: string) => Promise<T | undefined>;
};
export const AppContext = createContext<UI | null>(null);
export const useApp = () => useContext(AppContext)!;
