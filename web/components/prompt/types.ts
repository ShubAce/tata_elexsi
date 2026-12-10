/** API shapes of /api/prompt/* (see api/routes/prompt.py). */
import type { Provenance } from "@/lib/types";

export interface Example {
  id: string;
  label: string;
  hint: string;
  text: string;
}

export interface ChangeOrder {
  id: string;
  title: string;
  type: string;
  origin: string;
  status: string;
  tone: "pass" | "warn" | "fail" | "neutral";
  kind: string;
  kind_label: string;
  scope_text: string;
  scope: Record<string, unknown>;
  effectivity?: { basis?: string; from?: string; note?: string } | null;
  approved_on?: string | null;
  approved_by?: string | null;
  approvals: { role: string; by: string; date: string }[];
  evidence: string[];
  disposition?: string | null;
  approval_problem?: string | null;
  change_id?: string | null;
  change_page?: string | null;
  change_status?: "implemented" | "released" | null;
}

export interface ParsedRequest {
  intent: "master_data_change" | "symbol_version_change" | "phrase_change" | "unsupported" | string;
  change_order: string | null;
  field: string | null;
  from_value: number | null;
  to_value: number | null;
  unit: string | null;
  phrase_id: string | null;
  market: string | null;
  skus: string[] | null;
  symbol: string | null;
  rationale?: string;
}

export interface Span {
  start: number;
  end: number;
  key: "change_order" | "field" | "symbol" | "phrase" | "from_value" | "to_value" | "skus" | "market" | string;
  label: string;
}

export type GateStatus = "pass" | "fail" | "skip";

export interface GateStep {
  key: string;
  label: string;
  status: GateStatus;
  detail: string;
}

/** One engine scope check: what the request asks for next to what the change order approves. */
export interface ScopeRow {
  key: "kind" | "field" | "from" | "to" | "skus" | "market" | string;
  label: string;
  request: string;
  approved: string;
  status: "match" | "mismatch";
}

export interface ScopeCheck {
  change_order: string;
  title: string;
  status: string;
  /** false when the gate stopped before the scope step */
  reached: boolean;
  rows: ScopeRow[];
}

export interface ImpactAction {
  id: string;
  title: string;
  required: boolean;
  detail: string;
  owner: string;
}

export interface Impact {
  variant_count: number;
  total_variants: number;
  by_market: Record<string, number>;
  by_pack_level: Record<string, number>;
  artwork_change: boolean;
  variable_data_only: boolean;
  udi_di_change: boolean;
  graph_query: string;
  element_count: number;
  element_types: Record<string, number>;
  languages: string[];
  actions: ImpactAction[];
  stock: Record<string, unknown>;
}

export interface Decision {
  id: string;
  ts: string;
  prompt: string;
  accepted: boolean;
  refusal: string | null;
  reason: string;
  headline: string;
  suggestion: string | null;
  parsed: ParsedRequest;
  intent_label: string;
  spans: Span[];
  gate: GateStep[];
  scope_check: ScopeCheck | null;
  change_order: string | null;
  change_order_known: boolean;
  change_request: { change_id: string; change_order: string; type: string; title: string } | null;
  change_page: string | null;
  provenance: Provenance | null;
  machine_s: number | null;
  impact: Impact | null;
  implemented: { outcome: string | null; timing_s: Record<string, number> | null; record_id: string | null } | null;
}

export interface Signature {
  seq: number;
  ts: string;
  signed_by: string;
  role: string;
  meaning: string;
  method?: string;
  hash: string;
  object?: string | null;
}

export interface RedlineItem {
  kind: string;
  before: string;
  after: string;
}

export interface C2Row {
  variant_id: string;
  short: string;
  market: string;
  pack: string;
  label_version: string;
  lot: string;
  mfg_date: string;
  expiry_before: string;
  expiry_after: string;
  verdict_after: string;
  stale_proof_verdict: string;
  stale_proof_failed: string[];
  static_content_unchanged: boolean;
  pre_effectivity_lot_unchanged: boolean;
  report_sha256: string;
  before_url: string | null;
  after_url: string | null;
  after_full: string | null;
  verify_url: string | null;
  redline_url: string | null;
  redline_full: string | null;
  changes: RedlineItem[];
  change_count: number | null;
}

export interface C2Result {
  status: string;
  source: string;
  title: string;
  change_order: string;
  timing_s: Record<string, number>;
  provenance: Provenance | null;
  stats: {
    artwork_versions_created: number;
    proofs: number;
    static_content_unchanged: number;
    pre_effectivity_lots_unchanged: number;
    verdicts_after: Record<string, number>;
    stale_36_month_proofs_blocked: number;
    planned_batches_after_effectivity: number;
    per_variant_s: Record<string, number>;
  };
  outcome: string;
  rows: C2Row[];
  lcr: {
    record_id: string;
    status: string;
    change_order: string;
    title: string;
    requested_by_prompt: string;
    parsed_by: string;
    affected: { variants: number; by_market: Record<string, number> };
    artwork_change: boolean;
    udi_di_change: boolean;
    outcome: string;
    actions: string[];
    machine_time_s: number;
  } | null;
}

export interface C2View {
  status: "locked" | "ready" | "implemented" | "released";
  change_order: {
    id: string;
    title: string;
    status: string;
    field: string;
    from: number;
    to: number;
    effective_from: string;
    effectivity_note?: string;
  };
  candidate: string | null;
  implemented_by: string | null;
  expected_s: number;
  result: C2Result | null;
  signatures: Signature[];
  released: { seq: number; ts: string; hash: string; note?: string } | null;
}

export interface Overview {
  examples: Example[];
  register: ChangeOrder[];
  decisions: Decision[];
  decision_count: number;
  /** where the QMS gate stopped every stored request (gate step key -> count; "accepted" = passed every step) */
  stops: Record<string, number>;
  c2: C2View;
  total_variants: number;
  synthetic_notice: string;
}

/** result of the implement-prompt child-process job */
export interface ImplementResult {
  ok: boolean;
  outcome?: string;
  timing_s?: Record<string, number>;
  refused?: string;
  error?: string;
  wall_s?: number;
}

export interface DraftLanguage {
  lang: string;
  name: string;
  text: string | null;
  status: string;
  approved: boolean;
  sha256?: string | null;
  signer_role: string;
}

export interface Preview {
  variant_id: string;
  compiled: boolean;
  verdict: string | null;
  blocked_by: "approval" | "layout" | null;
  reason: string | null;
  layout_scale?: number | null;
  ts?: string | null;
  seq?: number | null;
  hash?: string | null;
  png_url: string | null;
  png_full: string | null;
  verify_url: string | null;
  min_font_pt?: number | null;
  failed?: string[];
  label?: string;
}

export interface Draft {
  phrase_id: string;
  title: string;
  version: number;
  hazard: string;
  request: string;
  category: string;
  origin: string;
  rationale: string;
  draft_rule_errors: string[];
  provenance: Provenance | null;
  languages: DraftLanguage[];
  approved_count: number;
  total: number;
  source_approved: boolean;
  fully_approved: boolean;
  drafted_at: string | null;
  drafted_hash: string | null;
  signatures: Signature[];
  previews: Preview[];
  machine_s?: number;
}

export interface DraftsResponse {
  drafts: Draft[];
  previews: { label: string; variant_id: string }[];
  default_request: string;
  languages: { lang: string; name: string }[];
}
