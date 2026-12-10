/** API shapes of /api/knowledge-graph/* (see api/routes/knowledge_graph.py). */

export type KgNodeType = "Element" | "Clause" | "SourceRecord" | "Symbol" | "Phrase" | "RiskControl" | "LabelVariant" | "Approval";

/** Where a node sits in the neighbourhood of the focus element (drives the column layout). */
export type KgGroup = "focus" | "clause" | "source" | "render" | "risk" | "label" | "approval" | "version";

export type KgEdgeType = "REQUIRES" | "SOURCED_FROM" | "RENDERS" | "MITIGATES" | "APPEARS_ON" | "APPROVED_BY" | "OTHER_VERSION";

export type Market = "US" | "EU" | "JP";

export interface Reach {
  elements: number | null;
  labels: number;
  by_market: Record<Market, number>;
  /** Symbol only: labels rendering this ISO symbol in any symbol-pack version */
  any_version_labels?: number;
  /** Symbol only: the RELEASED label versions printing this symbol version (the graph holds the latest versions) */
  released?: { labels: number; by_market: Record<Market, number>; versions: Record<string, number> };
  /** Symbol only: until when a rule pack accepts this symbol version (EC REP), and the caveat that goes with it */
  accepted_until?: string | null;
  accepted_note?: string | null;
  /** RulePack only */
  clauses?: number;
}

export interface BBoxPct {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface LabelArt {
  png: string | null;
  thumb: string | null;
  hi: string | null;
  pdf: string | null;
  width_mm: number;
  height_mm: number;
  px: [number, number];
}

export interface ElementMeta {
  element_id: string;
  element_type: string;
  version: string;
  variant: string;
  value: string;
  rendered: string;
  content_hash: string;
  approval_status: string;
  printed: boolean;
  slot: string | null;
  bbox_mm: number[] | null;
  bbox_pct: BBoxPct | null;
}

export interface ClauseMeta {
  clause_id: string;
  ref: string;
  title: string;
  severity: string | null;
  pack: string | null;
  pack_title: string | null;
  pack_status: string | null;
  pack_effective_from: string | null;
  requires: string[];
  check: unknown;
  applies_if: string | null;
  na_justification: string | null;
  /** QMS risk-control requirement (not part of a regulatory rule pack) */
  pseudo: boolean;
}

export interface SourceMeta {
  system: string;
  file: string;
  record: string;
  field: string;
  source_id: string;
  value: string | null;
}

export interface SymbolMeta {
  symbol: string;
  glyph: string;
  glyph_label: string;
  title: string;
  pack: string;
  defined_in: string;
  other_version: boolean;
}

export interface PhraseMeta {
  phrase: string;
  lang: string;
  language_neutral: boolean;
  version: number | string;
  library_version: number | string;
  status: string | null;
  text: string | null;
}

export interface RiskMeta {
  risk_control: string;
  hazard: string;
  control: string;
}

export interface VariantMeta {
  variant_id: string;
  sku: string;
  market: Market;
  market_name: string | null;
  pack: string;
  pack_name: string;
  pack_level_name: string | null;
  barcode: string | null;
  label_part_no: string | null;
  version: string | null;
  versions: string[];
  symbol_pack: string | null;
  on_hand: number | null;
  languages: string[];
  art?: LabelArt | null;
  slot?: string | null;
  bbox_pct?: BBoxPct | null;
}

export interface ApprovalMeta {
  role: string;
  role_short: string;
  signed_by: string | null;
  meaning: string | null;
  ts: string | null;
  ledger_seq: number | null;
  ledger_hash: string | null;
  method: string | null;
  change_id: string | null;
  change_order: string | null;
  signed_version: string | null;
  matches_version: boolean | null;
  note: string | null;
}

interface NodeBase<T extends KgNodeType, M> {
  id: string;
  type: T;
  title: string;
  subtitle: string;
  dashed: boolean;
  group: KgGroup;
  anchor: string | null;
  reach: Reach | null;
  meta: M;
}

export type KgNode =
  | NodeBase<"Element", ElementMeta>
  | NodeBase<"Clause", ClauseMeta>
  | NodeBase<"SourceRecord", SourceMeta>
  | NodeBase<"Symbol", SymbolMeta>
  | NodeBase<"Phrase", PhraseMeta>
  | NodeBase<"RiskControl", RiskMeta>
  | NodeBase<"LabelVariant", VariantMeta>
  | NodeBase<"Approval", ApprovalMeta>;

export interface KgEdge {
  id: string;
  source: string;
  target: string;
  type: KgEdgeType;
  dashed: boolean;
}

export interface GraphResponse {
  sig: string;
  variant: string;
  version: string;
  element: string;
  focus: string;
  nodes: KgNode[];
  edges: KgEdge[];
  label: LabelArt | null;
  approvals: { total: number; shown: number; signed_versions: (string | null)[]; current_signed: boolean };
  counts: Record<Exclude<KgGroup, "focus">, number>;
  notice: string | null;
  requested: { variant: string | null; element: string | null };
}

export interface VariantRow {
  variant_id: string;
  sku: string;
  market: Market;
  pack: string;
  pack_name: string;
  size: string | null;
  latest: string;
  versions: string[];
  part_no: string | null;
  elements: number | null;
  printed: number | null;
  traced: number | null;
  verdict: string | null;
  symbol_pack: string | null;
  thumb: string | null;
}

export interface Overview {
  sig: string;
  variants: VariantRow[];
  default_variant: string | null;
  default_element: string;
  stats: {
    nodes: number;
    edges: number;
    node_types: Record<string, number>;
    edge_types: Record<string, number>;
    /** Element nodes with a printed slot (the rest are whole-label requirements such as language coverage) */
    printed_elements?: number;
  };
  markets: Record<Market, string>;
}

export interface BomElement {
  index: number;
  element_id: string;
  type: string;
  value: string;
  rendered: string;
  printed: boolean;
  slot: string | null;
  bbox_mm: number[] | null;
  bbox_pct: BBoxPct | null;
  clauses: { id: string; ref: string; pack: string }[];
  sources: { id: string; system: string; file: string; record: string; field: string }[];
  symbol: { ref: string | null; glyph: string | null; glyph_label: string; title: string | null; pack: string | null; symbol_id: string | null } | null;
  phrases: { id: string; lang: string; version: number | string; status: string | null }[];
  risk_controls: string[];
  approval_status: string;
  content_hash: string;
}

export interface BomResponse {
  sig: string;
  variant_id: string;
  version: string;
  label: LabelArt | null;
  facts: {
    variant_id: string;
    version: string;
    versions: string[];
    label_part_no: string | null;
    sku: string | null;
    market: Market | null;
    pack_level: string | null;
    template: string | null;
    symbol_pack: string | null;
    rule_packs: Record<string, string>;
    spec_sha256: string | null;
    pdf_sha256: string | null;
    trace_coverage: { printed: number | null; traced: number | null };
    layout: { scale: number | null; min_font_pt: number | null };
    master_data: Record<string, string>;
    label_approval: { status?: string; note?: string };
  };
  elements: BomElement[];
  not_applicable: { clause: string; ref: string; justification: string }[];
}
