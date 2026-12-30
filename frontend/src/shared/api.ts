import type {
  Candidate,
  Detail,
  ImportPreview,
  Kind,
  Overview,
  PickRef,
  Preferences,
  Schedule,
  Session,
  SyncMode,
} from "./types";
const headers: Record<string, string> = { "X-Course-Tide": "local" };
async function request(path: string, init?: RequestInit) {
  const response = await fetch("/api/" + path, {
    ...init,
    headers: { ...headers, ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : "本机服务没有完成操作，请刷新重试。",
    );
  }
  return response;
}
const get = <T>(path: string): Promise<T> =>
  request(path).then((r) => r.json());
const post = <T>(path: string, body: unknown = {}): Promise<T> =>
  request(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  }).then((r) => r.json());
const file = <T>(path: string, data: File): Promise<T> =>
  request(path, {
    method: "POST",
    body: data,
    headers: { "Content-Type": "application/octet-stream" },
  }).then((r) => r.json());
type ImportInput = {
  term: string;
  kind: Kind;
  data: File;
  previous: boolean;
  scoped: boolean;
};
function importPath(
  { term, kind, data, previous, scoped }: ImportInput,
  options: Record<string, string>,
) {
  return (
    "import?" +
    new URLSearchParams({
      term,
      kind,
      ext: data.name.split(".").pop()?.toLowerCase() || "",
      previous: String(previous),
      scoped: String(scoped),
      ...options,
    })
  );
}
export const api = {
  async status() {
    const session = await get<Session>("status");
    const generation = (headers["X-Course-Tide-Generation"] ??=
      session.generation);
    if (session.generation !== generation) {
      sessionStorage.removeItem("term");
      sessionStorage.removeItem("kind");
      history.replaceState(null, "", location.pathname + "#home");
      location.reload();
      throw new Error("工作区已切换，正在重新加载。");
    }
    return session;
  },
  state: (term: string) => get<Overview>("state?term=" + term),
  courses: (term: string, kind: Kind, version: number) =>
    get<Candidate[]>(
      "courses?term=" + term + "&kind=" + kind + "&version=" + version,
    ),
  connect: () => post("connect"),
  disconnect: (forget = false) => post("disconnect?forget=" + forget),
  sync: (term: string, kinds: Kind[], mode: SyncMode) =>
    post("sync", { term, kinds, mode }),
  cancel: () => post("cancel"),
  reset: () => post("reset"),
  clear: (term: string) => post("clear?term=" + term),
  key: (key: string) => post("key", { key }),
  interests: (
    term: string,
    text: string,
    focus: string,
    assist: boolean,
    kind: Kind,
  ) =>
    post<{ interests: Preferences; notice: string }>("interests?term=" + term, {
      text,
      focus,
      assist,
      kind,
    }),
  plan: (term: string, pick: PickRef, enabled: boolean, version: number) =>
    post<Overview>("plan?term=" + term, { ...pick, enabled, version }),
  detail: (term: string, pick: PickRef) =>
    post<Detail>("detail?term=" + term, pick),
  reviews: (term: string, pick: PickRef, force = false) =>
    post<Detail>("reviews?term=" + term + "&force=" + force, pick),
  summarize: (term: string, pick: PickRef) =>
    post<Detail>("summary?term=" + term, pick),
  pdf: (data: File) => file<Schedule>("schedule/pdf", data),
  schedule: (data: Schedule) =>
    post<Overview>("schedule?term=" + data.term, data),
  previewImport: (input: ImportInput) =>
    file<ImportPreview>(importPath(input, { preview: "true" }), input.data),
  import: (input: ImportInput, confirmation: string) =>
    file<Overview>(importPath(input, { confirmation }), input.data),
  async export(term: string, kind: Kind, sections: string[], version: number) {
    const res = await request("export?term=" + term + "&kind=" + kind, {
      method: "POST",
      body: JSON.stringify({ sections, version }),
      headers: { "Content-Type": "application/json" },
    });
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download =
      "课海-" + term + "-" + (kind === "elective" ? "公选" : "通识") + ".csv";
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
};
export function errorText(e: unknown) {
  return e instanceof TypeError
    ? "连接本机服务失败，请确认课海仍在运行。"
    : e instanceof Error
      ? e.message
      : "操作没有完成。";
}
