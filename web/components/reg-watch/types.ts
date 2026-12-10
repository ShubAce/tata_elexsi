/** API shapes of /api/reg-watch/* (api/routes/regwatch.py). */
import type { Provenance } from "@/lib/types";

export type Market = "US" | "EU" | "JP";
export type Pack = "UNIT" | "BOX" | "SHIPPER";
export type Outcome = "change" | "adopted" | "rule_update" | "no_impact";
export type Stage = "analyse" | "approve" | "implement" | "release" | "released" | "no_impact";

export interface RecordBrief {
  seq: number;
  ts: string;
  hash: string;
  event: string;
}

export interface NoticeMeta {
  id: string;
  title: string;
  headline: string;
  subject: string | null;
  source: string | null;
  instrument: string | null;
  published: string;
  note: string | null;
  file: string | null;
  sha256: string | null;
}

export interface NoticeListItem extends NoticeMeta {
  analysed: boolean;
  change_type: string | null;
  label_content_impact: boolean | null;
  outcome: Outcome | null;
  provider: string | null;
  record: RecordBrief | null;
}

export interface NoticesResp {
  notices: NoticeListItem[];
  default: string | null;
  change_notice: string;
}

export interface Glyph {
  text: string;
  gid: string | null;
  url: string | null;
}

export interface Delta {
  notice_id: string;
  change_type: string;
  summary: string;
  jurisdictions: string[];
  instrument: string;
  label_content_impact: boolean;
  affected_symbols: string[];
  glyph_change: { from: string; to: string } | null;
  effective_date: string | null;
  transition_end: string | null;
  proposed_actions: string[];
  confidence: "high" | "medium" | "low";
}

export interface Target {
  market: string;
  symbols: string[];
  from_pack: string;
  to_pack: string;
  already_active: boolean;
  transition_note: string | null;
}

export interface RuleCheckParam {
  pack: string;
  version: string;
  clause: string;
  ref: string;
  param: string;
  encoded: string;
  notice: string;
  consistent: boolean;
}

export interface RuleCheck {
  instrument_refs: string[];
  params: RuleCheckParam[];
  consistent: boolean;
  summary: string;
}

export interface DeltaView {
  notice_id: string;
  delta: Delta;
  provenance: Provenance | null;
  rule_errors: string[];
  target: Target | null;
  rule_check: RuleCheck | null;
  proposal: string | null;
  machine_s: number | null;
  approved: { by: string; change_order: string | null } | null;
  glyphs: { from: Glyph | null; to: Glyph | null } | null;
  outcome: Outcome;
  outcome_note: string;
  record: RecordBrief | null;
}

export interface NoticeDetail {
  notice: NoticeMeta & { body: string };
  delta: DeltaView | null;
  is_change_notice: boolean;
  estimates: { analyse_s: Record<string, number> };
}

export interface AnalyseResult {
  notice_id: string;
  requested: string;
  change_type: string;
  label_content_impact: boolean;
  has_target: boolean;
  proposal: string | null;
  machine_s: number;
  provenance: Provenance | null;
}

export interface Facts {
  analysed: boolean;
  has_target: boolean;
  co_status: string | null;
  co_approved: boolean;
  delta_approved: boolean;
  approved: boolean;
  implemented: boolean;
  released: boolean;
  stage: Stage;
  already_active: boolean;
  at: { analysed: RecordBrief | null; approved: RecordBrief | null; implemented: RecordBrief | null; released: RecordBrief | null };
}

export interface ChangeOrder {
  id: string;
  title: string | null;
  status: string | null;
  type: string | null;
  origin: string | null;
  scope: { kind: string; market?: string; symbol?: string; from_pack?: string; to_pack?: string } | null;
  effectivity: { basis?: string; from?: string } | null;
  disposition: string | null;
  approved_by: string | null;
  approved_at_utc: string | null;
  approval_sha256: string | null;
  approval_problem: string | null;
}

export interface SignatureView {
  seq: number;
  ts: string;
  event: "approved" | "released" | string;
  hash: string;
  prev_hash: string;
  signed_by: string | null;
  role: string | null;
  meaning: string | null;
  method: string | null;
  signed_at: string | null;
  object: string | null;
  change_order: string | null;
  approval_sha256: string | null;
  artifact_kind: string | null;
  variants: number;
  note: string | null;
}

export interface ImpactAction {
  id: string;
  title: string;
  required: boolean;
  detail: string;
  owner: string;
}

export interface Stock {
  variants_with_stock: number;
  labels_on_hand: number;
  value_usd: number;
  source: string;
  disposition: string;
  status: "use-up" | "scrap" | "not affected" | "per CO" | string;
  scrap_value_usd: number;
  use_up_until: string | null;
}

export interface Hit {
  element: string;
  glyph: string | null;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface ImpactView {
  change_id: string;
  change_order: string;
  title: string;
  graph_query: string;
  machine_ms: number;
  variants: string[];
  variant_count: number;
  total: number;
  by_market: Record<Market, number>;
  market_totals: Record<Market, number>;
  by_pack_level: Record<Pack, number>;
  pack_totals: Record<Pack, number>;
  element_count: number;
  element_types: Record<string, number>;
  languages: string[];
  artwork_change: boolean;
  variable_data_only: boolean;
  udi_di_change: boolean;
  actions: ImpactAction[];
  stock: Stock;
  symbol: string;
  market: string;
  from_pack: string;
  to_pack: string;
  hits: Record<string, Hit>;
}

export interface MapCell {
  variant_id: string;
  sku: string;
  market: Market;
  pack: Pack;
  version: string | null;
  versions: string[];
  verdict: string | null;
  verdict_note: string | null;
  risk: number | null;
  symbol_pack: string | null;
  part_no: string | null;
  thumb: string | null;
  preview: string | null;
  px: [number, number] | null;
  mm: [number, number] | null;
}

export interface RedlineItem {
  kind: string;
  before: string;
  after: string;
}

export interface RedlineListItem {
  variant_id: string;
  sku: string;
  market: Market;
  pack: Pack;
  changes: number;
  kinds: string[];
  items: RedlineItem[];
  before_version: string | null;
  after_version: string | null;
  thumb: string | null;
}

export interface ResultView {
  status: string;
  released: boolean;
  source: string | null;
  change_order: string | null;
  title: string | null;
  compiled: number;
  new_versions: string[];
  verdicts: Record<string, number>;
  min_layout_scale: number | null;
  min_font_pt: number | null;
  reverified: {
    count: number;
    verdicts: Record<string, number>;
    notes: string[];
    /** the released version that was re-checked ("v1") */
    version?: string;
    /** last day the released labels may stay in use (to be confirmed by RA) */
    use_up_until?: string | null;
    /** every finding is company policy only - no regulatory non-compliance */
    policy_only?: boolean;
  };
  timing: { key: string; label: string; title?: string; s: number }[];
  total_s: number;
  workers: number;
  variants: number;
  provenance: Provenance | null;
  redlines: RedlineListItem[];
}

export interface AuditRow {
  seq: number;
  seq_to: number;
  count: number;
  ts: string;
  event: string;
  actor: string;
  actor_type: string | null;
  summary: string;
  hash: string;
  prev_hash: string;
}

export interface SignerInfo {
  name: string;
  role: string;
  meaning: string;
}

export interface ChangeView {
  change_id: string;
  notice_id: string;
  facts: Facts;
  stage: Stage;
  co: ChangeOrder;
  co_signature: SignatureView | null;
  impact: ImpactView | null;
  map: { cells: MapCell[]; skus: { sku: string; ref: string; label: string }[]; markets: Market[]; packs: Pack[] };
  result: ResultView | null;
  release: SignatureView[];
  audit: AuditRow[];
  signers: { co: SignerInfo[]; release: SignerInfo[] };
  /** implement_basis: "median" of the measured showcase runs (idle laptop), "measured" (one run) or "typical" */
  estimates: { analyse_s: Record<string, number>; implement_s: number; implement_basis: string; implement_runs?: number };
}

export interface ImplementResult {
  ok: boolean;
  change_id: string;
  status: string;
  timing_s: Record<string, number>;
  variants: number;
  verdicts: Record<string, number>;
  wall_s: number;
}

export interface RedlineChange {
  n: number;
  kinds: string[];
  bbox_px: [number, number, number, number];
  bbox: { x: number; y: number; w: number; h: number };
  magnify: boolean;
  items: RedlineItem[];
}

export interface RedlineDetail {
  variant_id: string;
  sku: string;
  market: Market;
  pack: Pack;
  title: string | null;
  subtitle: string | null;
  labels: string[];
  changed_pixels_pct: number | null;
  regions: number | null;
  changes: RedlineChange[];
  text_changes: { op: string; before: string; after: string }[];
  barcode_changes: { ai: string; title: string; before: string | number | null; after: string | number | null }[];
  symbol_changes: { before: string | null; after: string | null }[];
  image: { w: number; h: number };
  before: { version: string | null; url: string | null; preview: string | null; pdf_sha256: string | null };
  after: { version: string | null; url: string | null; preview: string | null; pdf_sha256: string | null };
  report: { url: string | null; preview: string | null };
}
