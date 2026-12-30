export type Kind = "elective" | "general";
export type Module = "艺术" | "人文" | "社科" | "自科" | "工程";
export type Focus = "learning" | "workload" | "balanced";
export type Route =
  "home" | "courses" | "discover" | "detail" | "schedule" | "sources";
export type SyncMode = "all" | "numbers" | "ratings" | "resume" | "visible";
export type Conditions =
  "available" | "full" | "conflict" | "uncertain" | "blocked";
export type Basis = "official" | "calculated" | "historical" | "unknown";
export type Relation = "exact" | "legacy" | "teacher" | "none";
export type Meeting = {
  day: number;
  start: number;
  end: number;
  weeks: number[];
};
export type Commitment = Meeting & { name: string };
export type Schedule = {
  term: string;
  entries: Commitment[];
  warnings: string[];
};
export type PickRef = { section: string; kind: Kind };
export type Section = PickRef & {
  term: string;
  name: string;
  code: string;
  teacher: string;
  team: string[];
  modules: Module[];
  module_labels: string;
  department: string;
  credits: number | null;
  meetings: Meeting[];
  when: string;
  time_uncertain: boolean;
  location: string;
  language: string;
  note: string;
  enrolled: number | null;
  capacity: number | null;
  remaining: number | null;
  eligibility: "yes" | "no" | "unknown";
  source: string;
  observed: string;
};
export type Candidate = {
  row: Section;
  seats: {
    basis: Basis;
    free: number | null;
    limit: number | null;
    last_count: number | null;
    matched: string[];
    reason: string;
  };
  status: Conditions;
  conflicts: string[];
  rating: number | null;
  count: number;
  listing: number | null;
  relation: Relation;
  tags: string[];
  reason: string;
  planned: boolean;
  checked: boolean;
};
export type Preferences = {
  text: string;
  include: string[];
  exclude: string[];
  expanded: string[];
  focus: Focus;
};
export type Overview = {
  term: string;
  saved_terms: string[];
  plans: Section[];
  version: number;
  pending: (PickRef & { reason: string; row: Section | null })[];
  profile: {
    term: string;
    schedule: Schedule;
    interests: Preferences;
    general_focus: Focus;
    planned: PickRef[];
  };
  tables: Partial<
    Record<
      Kind,
      {
        count: number;
        observed: string;
        source: string;
        complete: boolean;
        warnings: string[];
        history: number | null;
        reviewed: number;
        rating_complete: boolean;
        rated_at: string | null;
      }
    >
  >;
};
export type Session = {
  instance: string;
  generation: string;
  version: number;
  connection: {
    opened: boolean;
    opening: boolean;
    school: boolean;
    community: boolean;
    mismatch: boolean;
    note: string;
  };
  job: {
    running: boolean;
    term: string;
    message: string;
    warnings: string[];
    error: string;
    revision: number;
  };
  ai: boolean;
  model: string;
  now: string;
};
export type Listing = {
  id: number;
  code: string;
  title: string;
  teacher: string;
  rating: number | null;
  count: number;
  department: string;
  relation: Relation;
  observed: string;
};
export type Detail = {
  listings: Listing[];
  digest: {
    total: number;
    known: number;
    source: string;
    from_other_courses: boolean;
    summary: string[];
    highlights: {
      review: { text: string; id: number; likes: number; term: string };
      listing_id: number;
      themes: string[];
    }[];
  };
  reference: {
    section: string;
    code: string;
    teacher: string;
    enrolled: number | null;
    when: string;
  }[];
};
export type Filters = {
  query: string;
  day: string;
  credit: string;
  seat: string;
  compatible: boolean;
  module: string;
  sort: "score" | "remaining" | "count";
  period: string;
  week: number;
  interestMode: "available" | "uncertain" | "all";
  topic: string;
};
export const initialFilters: Filters = {
  query: "",
  day: "",
  credit: "",
  seat: "available",
  compatible: true,
  module: "",
  sort: "score",
  period: "",
  week: 0,
  interestMode: "available",
  topic: "",
};

export type ImportPreview = {
  before: number;
  after: number;
  removed: string[];
  affected: string[];
  warnings: string[];
  confirm: boolean;
  token: string;
};
