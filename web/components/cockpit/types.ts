/** API shapes of /api/cockpit/* (api/routes/cockpit.py). */
import type { LedgerRecordView } from "@/lib/types";

export type Group = "market" | "pack";
export type ChangeStatus = "open" | "implemented" | "done";

export interface Counts {
  pass: number;
  fail: number;
  warn: number;
  na: number;
  nc: number;
}

export interface Health {
  variants: number;
  built: number;
  not_built: number;
  skus: number;
  markets: number;
  packs: number;
  verdicts: Record<string, number>;
  passed: number;
  policy_notes: number;
  warnings: number;
  failed: number;
  not_verified: number;
  printed: number;
  traced: number;
  elements: number;
  changed: number;
  last_verified: string | null;
}

export interface Integrity {
  ledger_ok: boolean;
  records: number;
  head: string | null;
  anchors: number;
  first_bad_index: number | null;
  problems: string[];
  artifacts_ok: boolean;
  artifacts_checked: number;
  artifact_problems: string[];
}

export interface Evaluation {
  lower_95: number | null;
  caught: number | null;
  n: number | null;
  classes: number | null;
  false_alarms: number | null;
  n_clean: number | null;
  fa_upper_95: number | null;
  gate_target: number | null;
  gate_label_level: boolean | null;
  gate_artwork_level: boolean | null;
  scope: string | null;
}

export interface Agent {
  key: string;
  name: string;
  role: string;
  events: number;
  kinds: Record<string, number>;
  last: string | null;
  href: string;
}

export interface Gate {
  key: string;
  after: string;
  who: string;
  title: string;
  text: string;
  count: number;
}

export interface Change {
  id: string;
  change_order: string;
  title: string;
  trigger: string;
  status: ChangeStatus;
  raw_status: string | null;
  co_status: string | null;
  variants: number | null;
  machine_s: number | null;
  href: string;
  page: string;
}

/** A ledger record without its payload (+ a few display keys). */
export interface EventBrief extends Omit<LedgerRecordView, "payload"> {
  verdict: string | null;
  version: string | null;
  change_id: string | null;
  gate: string | null;
  signature: string | null;
}

export interface Overview {
  sig: string;
  notice: string;
  /** EU labels in force (the released symbol pack) and, between gate 2 and gate 3 of a symbol change, the pack of the
   *  new versions that await release (null when nothing waits). */
  header: {
    eu_pack: string;
    eu_label: string;
    eu_rep: string;
    eu_pack_pending?: string | null;
    eu_label_pending?: string | null;
    eu_rep_pending?: string | null;
    eu_pending_versions?: string[];
    eu_pending_change?: string | null;
    eu_pending_change_order?: string | null;
  };
  health: Health;
  integrity: Integrity;
  graph: { nodes: number; edges: number };
  evaluation: Evaluation | null;
  agents: Agent[];
  gates: Gate[];
  signatures: number;
  released: { events: number; labels: number };
  changes: Change[];
  events: EventBrief[];
}

export interface WallLabel {
  variant_id: string;
  sku: string;
  market: string;
  pack: string;
  ref: string;
  size: string;
  latest: string | null;
  versions: string[];
  verdict: string | null;
  verdict_note: string | null;
  risk: number | null;
  counts: Counts | null;
  symbol_pack: string | null;
  evaluated_on: string | null;
  thumb: string | null;
  changed: boolean;
  /** physical label size [width, height] in mm (engine pack template) - the wall is drawn to scale */
  size_mm: number[] | null;
}

export interface Market {
  id: string;
  name: string;
  regulator: string | null;
  languages: string[];
  /** the pack of the labels in force (released) */
  symbol_pack: string | null;
  symbol_label: string;
  rep: string | null;
  /** new versions of a symbol change that await release (gate 3); null when nothing waits */
  pending?: { symbol_pack: string; symbol_label: string; rep: string; versions: string[]; change_id: string | null } | null;
  count: number;
  passed: number;
  changed: number;
}

export interface Pack {
  id: string;
  name: string;
  short: string;
  barcode: string | null;
  /** physical label size [width, height] in mm */
  size_mm: number[] | null;
  count: number;
}

export interface Size {
  sku: string;
  ref: string;
  description: string;
  diameter_mm: string;
  length_mm: string;
}

export interface Portfolio {
  sig: string;
  labels: WallLabel[];
  markets: Market[];
  packs: Pack[];
  sizes: Size[];
  family: string;
}

export interface LabelVersion {
  version: string;
  latest: boolean;
  symbol_pack: string | null;
  verdict: string | null;
  verdict_note: string | null;
  preview: string | null;
  full: string | null;
  proof: string | null;
  proof_full: string | null;
  pdf: string | null;
  evaluated_on: string | null;
}

export interface Finding {
  id: string;
  ref: string;
  status: string;
  severity: string;
  title: string;
  basis: string;
  message: string;
}

export interface LabelReport {
  verdict: string | null;
  verdict_note: string | null;
  regulatory_status: string | null;
  risk: number | null;
  risk_partial: boolean | null;
  counts: Counts | null;
  mdr_23_2: { applicable: number; applicable_passed: number; not_applicable_justified: number; not_checked?: number } | null;
  mdr_23_3: { applicable: number; applicable_passed: number; not_applicable_justified: number } | null;
  lot: string | null;
  identified_by: string | null;
  batch_identified_by: string | null;
  evaluated_on: string | null;
  blind: string | null;
  symbols: number;
  barcodes: number;
  ms: number | null;
  by_pack: Record<string, Record<string, number>>;
  findings: Finding[];
}

export interface LabelFacts {
  part_no: string | null;
  template: string | null;
  symbol_pack: string | null;
  symbol_label: string;
  rule_packs: Record<string, string>;
  layout_scale: number | null;
  min_font_pt: number | null;
  elements: number | null;
  printed: number | null;
  traced: number | null;
  not_applicable: number;
  master_data: Record<string, string>;
  spec_sha256: string | null;
  pdf_sha256: string | null;
}

export interface LabelDetail {
  variant_id: string;
  sku: string;
  market: string;
  pack: string;
  ref: string;
  size: string;
  description: string | null;
  market_name: string;
  languages: string[];
  pack_name: string;
  barcode: string | null;
  latest: string | null;
  verdict: string | null;
  verdict_note: string | null;
  risk: number | null;
  counts: Counts | null;
  mdr: LabelReport["mdr_23_2"];
  evaluated_on: string | null;
  links: { knowledge_graph: string; inspector: string; pdf: string | null };
  versions: LabelVersion[];
  facts: LabelFacts | null;
  report: LabelReport | null;
  history: EventBrief[];
  history_total?: number;
}

export interface ReverifyResult {
  ok: boolean;
  count: number;
  verdicts: Record<string, number>;
  workers: number;
  wall_s: number;
  mean_ms_per_label: number;
  versions: Record<string, number>;
}
