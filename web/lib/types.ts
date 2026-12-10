/** Shapes shared by several pages (page-specific types live next to their page). */

export type Tone = "pass" | "fail" | "warn" | "info" | "navy" | "gold" | "neutral";

export interface PillData {
  text: string;
  tone: Tone | string;
}

export interface Provenance {
  provider: string;
  model: string;
  who: string;
  latency_s?: number | null;
  fallback_reason?: string | null;
  requested?: string | null;
  schema_valid?: boolean;
  rule_errors: string[];
  pills: PillData[];
}

export interface LedgerRecordView {
  seq: number;
  ts: string;
  event: string;
  actor: string;
  actor_type?: string;
  summary: string;
  hash: string;
  prev_hash: string;
  payload: Record<string, unknown>;
}

export type JobStatus = "running" | "done" | "failed" | "refused";

export interface JobView<R = unknown> {
  id: string;
  kind: string;
  label: string;
  status: JobStatus;
  mutating: boolean;
  started: number;
  elapsed_s: number;
  progress: { event: string; text: string; count: number }[];
  records: LedgerRecordView[];
  result: R | null;
  error: string | null;
}

export interface Provider {
  id: string;
  label: string;
}

export interface DemoState {
  sig: string;
  symbol_packs: Record<string, string>;
  /** The EU labels in force (released versions), e.g. "2021 · EC REP". */
  eu_label: string;
  /** EU symbol pack of new versions awaiting release (RA + QA e-signatures); null when nothing is pending. */
  eu_label_pending?: string | null;
  changes: { id: string; status: "open" | "implemented" | "done"; raw?: string | null }[];
  ledger: { ok: boolean; count: number; first_bad_index: number | null; head: string };
  providers: Provider[];
  default_provider: string;
  ollama: { up: boolean; models: string[]; model: string };
  /** Gemini API (cloud): only offered when a key is configured (web/.env). Absent on older API builds. */
  gemini?: GeminiStatus;
  synthetic_notice: string;
}

/** One Gemini model as checked on this key (one short request per model; `kind` says why it failed). */
export interface GeminiModel {
  id: string;
  label: string;
  note?: string;
  ok: boolean;
  /** Latency of the model check (one short request); speeds, FASTEST and estimates use this. Null when the check
   *  failed, even if later tasks answered. */
  latency_s?: number | null;
  /** Outcome of the check itself (ok may later be overridden by a newer task outcome). */
  check_ok?: boolean | null;
  /** Duration of the last real task on this model, when it ran and how it ended (tooltip only). */
  last_s?: number | null;
  last_at?: string | null;
  last_ok?: boolean | null;
  last_kind?: GeminiModel["kind"];
  /** A short-lived failure (rate, timeout, server, network) stops counting at this time (ISO). */
  retry_at?: string | null;
  version?: string | null;
  kind?: "auth" | "retired" | "quota" | "rate" | "timeout" | "server" | "blocked" | "incomplete" | "bad_request" | "network" | "wrong" | null;
  error?: string | null;
  /** Google answered with another model (e.g. gemini-2.5-flash served by gemini-3.5-flash-lite). */
  served_by?: string | null;
  /** Same serving model as another row: listed once. */
  alias?: boolean;
}

export interface GeminiStatus {
  configured: boolean;
  /** Model the language tasks use (chosen in the Studio, else the fastest that passed the check). */
  model: string | null;
  label: string;
  served_by: string | null;
  models: GeminiModel[];
  probed_at: string | null;
  probe_error: string | null;
  probing?: boolean;
}

/** POST /api/system/llm and /api/system/llm/probe */
export interface LLMChoiceResult {
  default_provider: string;
  providers: Provider[];
  gemini: GeminiStatus;
}
