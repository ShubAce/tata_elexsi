/** API shapes of /api/translation-qa/* (see api/routes/translation_qa.py). */
import type { LedgerRecordView, Provenance } from "@/lib/types";

export type CellStatus = "error" | "warning" | "pass" | "na";
export type Severity = "error" | "warning";

/** A piece of a phrase text: plain text, a {placeholder}, or a span a finding points at. */
export type SegKind =
  | "text" // plain text
  | "ph" // a {placeholder} kept as in the source
  | "ph_bad" // an unexpected {placeholder} (renamed / invented)
  | "ph_missing" // a source {placeholder} the target dropped (shown in the source)
  | "need" // an approved term the target should use (shown in the source)
  | "bad" // a non-approved term or a wrongly formatted number
  | "ws" // stray whitespace
  | "ins" // something to insert (e.g. the full stop)
  | "fix"; // a replacement made by the rule suggestion

export interface Segment {
  text: string;
  kind: SegKind;
  insert?: string;
  finding?: string;
  check?: string;
}

export interface Overflow {
  needed: number | null;
  allowed: number | null;
  source: number | null;
  severity: Severity;
  message: string;
}

export interface FixedText {
  text: string;
  segments: Segment[];
  recheck: "error" | "warning" | "pass";
  remaining: string[];
}

export interface Cell {
  phrase_id: string;
  lang: string;
  status: CellStatus;
  errors?: number;
  warnings?: number;
  checks?: string[];
  finding_ids?: string[];
  text?: string;
  missing?: boolean;
  flag?: string | null;
  segments?: Segment[];
  source_segments?: Segment[];
  overflow?: Overflow | null;
  fixed?: FixedText | null;
}

export interface Phrase {
  id: string;
  version: number | string | null;
  slot: string | null;
  slot_label: string;
  source: string;
  segments: Segment[];
  langs: string[];
  errors: number;
  warnings: number;
  status: CellStatus;
}

export interface LangInfo {
  code: string;
  name: string;
  native: string;
}

export interface Language extends LangInfo {
  pairs: number;
  errors: number;
  warnings: number;
  pairs_blocked: number;
  status: CellStatus;
}

export interface Finding {
  id: string;
  phrase_id: string;
  lang: string;
  check: string;
  check_label: string;
  severity: Severity;
  message: string;
  suggestion: string | null;
  source: string;
  target: string | null;
}

export interface CheckCount {
  check: string;
  label: string;
  rule: string;
  count: number;
  errors: number;
  warnings: number;
}

export interface TermbaseFinding {
  finding_id: string;
  phrase_id: string;
  lang: string;
  term_id: string | null;
  concept: string | null;
  kind: "non_approved" | "not_used";
  non_approved: string | null;
  approved: string | null;
  approved_all: (LangInfo & { term: string })[];
  forbidden: string[];
  message: string;
  suggestion: string | null;
  source_segments: Segment[];
  segments: Segment[];
  fixed: FixedText | null;
}

export type TermState = "ok" | "issue" | "missing" | "unchecked";

export interface TermUsage {
  term_id: string;
  concept: string;
  en: string;
  phrases: string[];
  approved: Record<string, string>;
  langs: Record<string, TermState>;
}

export interface Explained {
  job_key: string;
  provider_requested: string;
  explanations: Record<string, string>;
  provenance: Provenance | null;
  findings_unchanged: boolean;
  count: number;
  at: string;
}

export interface QaView {
  key: string;
  label: string;
  file: string | null;
  upload: boolean;
  sha: string;
  job: string;
  change_order: string | null;
  vendor: string | null;
  returned_on: string | null;
  source_lang: string;
  target_langs: string[];
  verdict: string;
  verdict_full: string;
  verdict_note: string;
  engine_note: string | null;
  errors: number;
  warnings: number;
  findings_count: number;
  languages_with_errors: string[];
  pairs_checked: number;
  phrases_count: number;
  machine_ms: number;
  checks_run: number;
  languages: Language[];
  phrases: Phrase[];
  cells: Cell[];
  findings: Finding[];
  by_check: CheckCount[];
  termbase_findings: TermbaseFinding[];
  term_usage: TermUsage[];
  explained: Explained | null;
}

export interface DemoJob {
  key: string;
  label: string;
  hint: string;
  file: string;
  job: string;
  vendor: string | null;
  returned_on: string | null;
  verdict: string;
  errors: number;
  warnings: number;
  pairs: number;
  phrases: number;
}

export interface JobsList {
  jobs: DemoJob[];
  termbase: { id: string; version: string; effective_from: string; terms: number };
  checks: { check: string; label: string; rule: string }[];
  expected: string;
}

export interface TermbaseView {
  meta: { id: string; version: string; effective_from: string };
  langs: LangInfo[];
  terms: { id: string; concept: string; approved: Record<string, string>; forbidden: Record<string, string[]> }[];
  note: string;
}

export interface ExplainResult {
  job_key: string;
  provider_requested: string;
  explanations: Record<string, string>;
  provenance: Provenance | null;
  findings_unchanged: boolean;
  count: number;
  at: string;
}

/* ------------------------------------------------------------------------------------------------ change C3 */
export interface RedlineItem {
  kind: string;
  before: string;
  after: string;
  lang: string | null;
}

export interface RedlineView {
  variant_id: string;
  sku: string;
  market: string;
  pack: string;
  versions: [string | null, string | null];
  /** "released", or e.g. "C1, awaiting release" when an unreleased change made the version C3 replaced */
  before_status?: string | null;
  changes: number | null;
  kinds: string[];
  items: RedlineItem[];
  redline_url: string | null;
  redline_preview: string | null;
  before_url: string | null;
  after_url: string | null;
  before_full: string | null;
  after_full: string | null;
  thumb: string | null;
}

export interface ImpactView {
  variant_count: number;
  by_market: Record<string, number>;
  by_pack_level: Record<string, number>;
  languages: string[];
  element_count: number;
  graph_query: string;
  stock: { labels_on_hand: number | null; value_usd: number | null; status: string | null; disposition: string | null };
  actions: { id: string; title: string; required: boolean; detail: string; owner: string }[];
}

export interface C3Signature {
  seq: number;
  ts: string;
  signed_by: string;
  role: string;
  meaning: string;
  hash: string;
  object: string;
  kind: "linguist" | "release";
}

export interface C3View {
  change_id: "C3";
  status: "open" | "implemented" | "released";
  status_text: string | null;
  change_order: {
    id: string;
    title: string;
    status: string;
    origin: string;
    approved_on: string;
    approvals: { role: string; by: string; date: string }[];
    scope: Record<string, string | number>;
    disposition: string | null;
  };
  gate: { job_key: string; job: string; verdict: string; errors: number; warnings: number; pairs: number; languages: string[] };
  impact: ImpactView | null;
  result: {
    compiled: number;
    verdicts: Record<string, number>;
    min_layout_scale: number | null;
    min_font_pt: number | null;
    released_reverified: Record<string, number> | null;
    timing_s: Record<string, number>;
    translation_qa: { job: string; verdict: string; errors: number; warnings: number } | null;
    status_text: string | null;
    featured: RedlineView | null;
    redlines: RedlineView[];
  } | null;
  signatures: C3Signature[];
  released_at: string | null;
  records: LedgerRecordView[];
}

export interface C3JobResult {
  ok: boolean;
  change_id?: string;
  status?: string;
  timing_s?: Record<string, number>;
  variants?: number;
  verdicts?: Record<string, number>;
  wall_s?: number;
  refused?: string;
  error?: string;
}
