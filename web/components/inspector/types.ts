/** API shapes of /api/inspector/* (see api/routes/inspector.py). Boxes are [x0, y0, x1, y1] as fractions (0–1). */
import type { JobView } from "@/lib/types";

export type Box = [number, number, number, number];
export type Source = "demo" | "upload" | "portfolio";
export type CheckStatus = "pass" | "fail" | "warn" | "na" | "nc";
export type Severity = "critical" | "major" | "minor" | string;

export interface PortfolioLabel {
  variant_id: string;
  sku: string;
  market: string;
  pack: string;
  latest: string;
  verdict: string | null;
  risk: number | null;
  thumb_url: string | null;
}

export interface SourcesView {
  demo: {
    name: string;
    size_bytes: number | null;
    pdf_url: string | null;
    preview_url: string | null;
    thumb_url: string | null;
    description: string;
    /** the artwork errors planted in the demo file (presenter notes; the verifier never reads them) */
    seeded: string[];
  };
  portfolio: PortfolioLabel[];
  variants: string[];
  config: { rule_packs: Record<string, Record<string, string>>; symbol_packs: Record<string, string> };
  limits: { max_mb: number; types: string[] };
}

export interface Artwork {
  source: Source;
  upload_id: string | null;
  name: string;
  kind: "pdf" | "png" | "pdf+png";
  size_bytes: number;
  sha256: string;
  pages: number;
  raster_url: string | null;
  raster_w: number | null;
  raster_h: number | null;
  file_url: string | null;
  page_mm: [number, number] | null;
  variant_id: string | null;
  version: string | null;
}

export interface Ticket {
  variant_hint: string | null;
  lot: string | null;
}

export interface InspectRequest {
  source: Source;
  upload_id?: string | null;
  variant?: string | null;
  variant_hint?: string | null;
  lot?: string | null;
}

export interface Evidence {
  element: string | null;
  status: string | null;
  message: string | null;
  box: Box | null;
  data: Record<string, unknown>;
}

export interface Finding {
  n: number;
  id: string;
  ref: string;
  pack: string | null;
  title: string | null;
  kind: string | null;
  check: string | null;
  basis: string;
  basis_short: string;
  policy: boolean;
  severity: Severity;
  message: string | null;
  topic: string | null;
  boxes: Box[];
  evidence: Evidence[];
  area: number;
}

export interface Area {
  id: number;
  letter: string;
  name: string;
  findings: number[];
  box: Box | null;
  severity: Severity;
  policy_only: boolean;
}

export interface CheckRow {
  id: string;
  ref: string;
  pack: string | null;
  title: string | null;
  kind: string | null;
  basis: string;
  basis_short: string;
  severity: Severity;
  status: CheckStatus;
  message: string | null;
  n: number | null;
  evidence: Evidence[];
}

export interface BarcodeView {
  kind: string;
  label: string;
  hri: string | null;
  modules: [number, number] | null;
  box: Box | null;
  elements: { ai: string; name: string; value: string; iso?: string }[];
}

export interface SymbolView {
  glyph: string;
  title: string;
  ref: string | null;
  score: number;
  runner_up: string | null;
  runner_up_title: string | null;
  family_margin: number | null;
  box: Box | null;
}

export interface Counts {
  pass: number;
  fail: number;
  warn: number;
  na: number;
  nc: number;
}

export interface MdrItems {
  applicable: number;
  applicable_passed: number;
  not_applicable_justified: number;
  not_checked?: number;
}

export interface ReportSummary {
  variant_id: string;
  identified_by: string;
  market: string;
  pack_level: string;
  sku: string;
  lot: string | null;
  batch_identified_by: string | null;
  evaluated_on: string;
  verdict: string;
  verdict_note: string | null;
  inconclusive_reason: string | null;
  blocking_basis: string[];
  regulatory_status: string | null;
  policy_only: boolean;
  risk_score: number;
  risk_partial: boolean;
  counts: Counts;
  mdr_23_2: MdrItems | null;
  mdr_23_3: MdrItems | null;
  active_rule_packs: Record<string, string>;
  active_rule_pack_sha256: Record<string, string>;
  active_symbol_pack: string;
  timing_ms: { load: number; vision: number; checks: number; total: number };
  blind: string;
}

export interface LedgerInfo {
  seq: number;
  hash: string;
  ts: string;
  event: string;
  artifact: string;
  new: boolean;
}

export interface InspectResult {
  key: string;
  source: Source;
  artwork: Artwork;
  report: ReportSummary;
  report_sha256: string;
  artifact: {
    text_source: "pdf" | "ocr" | "none" | string;
    text_from: string;
    dpi: number;
    notes: string[];
    raster_from_pdf: boolean;
    pdf_sha256: string | null;
    png_sha256: string | null;
    page_mm: [number, number];
    raster_px: [number, number];
  };
  images: { raster_url: string | null; annotated_url: string | null };
  findings: Finding[];
  areas: Area[];
  evidence_ok: { box: Box | null; label: string; check: string }[];
  checks: CheckRow[];
  barcodes: BarcodeView[];
  symbols: SymbolView[];
  hidden_text: { text: string; reason: string; box: Box | null }[];
  cached: boolean;
  ticket: Ticket;
  ledger: LedgerInfo | null;
}

export interface InspectStart {
  artwork: Artwork;
  job: JobView<InspectResult>;
}

/** 409 body while another job writes engine state. */
export interface BusyDetail {
  busy: true;
  job: JobView;
  message: string;
}
