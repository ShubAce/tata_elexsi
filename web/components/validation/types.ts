/** API shapes of /api/validation/* (api/routes/validation.py). Bounds arrive unrounded (0..1). */

export type ClassSet = "critical" | "major" | "holdout";

export interface ClassRow {
  id: string;
  title: string;
  group: "main" | "holdout";
  severity: string;
  set: ClassSet;
  markets: string[];
  n: number;
  caught: number;
  blocked: number | null;
  recall: number | null;
  lb: number | null;
  misses: number;
  seed_failed: number;
  extra_checks_per_caught: number | null;
  example: boolean;
}

export interface ArtworkBound {
  n_units: number;
  caught_units: number;
  cases: number;
  lb: number;
}

export interface Pooled {
  key: "critical" | "major" | "holdout" | "all";
  label: string;
  gated: boolean;
  classes: number | null;
  n: number;
  caught: number;
  blocked: number | null;
  recall: number | null;
  lb: number | null;
  ci95: [number, number] | null;
  artwork: ArtworkBound | null;
}

export interface GateLevel {
  recall_lb: number | null;
  fa_ub: number | null;
  recall_ok: boolean | null;
  fa_ok: boolean | null;
}

export interface Gate {
  recall_target: number;
  fa_target: number;
  confidence: number;
  scope: string | null;
  passed: boolean;
  passed_label: boolean;
  passed_artwork: boolean;
  label: GateLevel;
  artwork: GateLevel;
  min_n_zero_miss: number;
  min_clean_artworks: number;
  per_class_n: number;
  per_class_lb_zero_miss: number;
}

export interface CleanSet {
  n: number;
  false_alarms: number;
  rate: number | null;
  ub: number;
  warnings: number | null;
  artwork: { n: number; lots_per_artwork: number; false_alarms: number; ub: number } | null;
  example: boolean;
}

export interface Caveat {
  id: number;
  title: string;
  text: string;
}

export interface QaCase {
  id: string;
  variant: string | null;
  defect: string | null;
  kind: "type" | "task" | "control";
  verdict: string | null;
  failed: string[];
  blocked: boolean | null;
  localised: boolean | null;
  control_pass: boolean | null;
  blocked_before: boolean | null;
}

export interface QaSet {
  key: "qa1" | "qa2";
  label: string;
  title: string | null;
  n_types: number;
  blocked: number;
  localised: number;
  control_pass: boolean | null;
  task_examples_blocked: number | null;
  before: { n: number; blocked: number; not_blocked: string[]; source: string | null };
  wall_s: number | null;
  cases: QaCase[];
}

export interface Throughput {
  labels_1_worker: number | null;
  labels_pool: number | null;
  pool_workers: number | null;
  repetitions: number;
  verify_s_per_label_1_worker: number | null;
  compile_s_per_label_1_worker: number | null;
  compile_by_market: { market: string; s: number }[];
  verify_wall_s_per_label_pool: number | null;
  compile_wall_s_per_label_pool: number | null;
  speedup_verify: number | null;
  speedup_compile: number | null;
  range: Record<string, [number, number]>;
  verdicts_pool: Record<string, number>;
  projection: {
    variants: number;
    workers: number | null;
    basis: string | null;
    reverify_minutes: number | null;
    recompile_and_reverify_minutes: number | null;
    range: { reverify_minutes: [number, number] | null; recompile_and_reverify_minutes: [number, number] | null };
    rate_reverify_s: number | null;
    rate_recompile_s: number | null;
  };
}

export interface RunLogEntry {
  ts: string | null;
  mode: string | null;
  seed: number | null;
  historical: boolean;
  source: string | null;
  labels: number | null;
  classes: number | null;
  per_class: number | null;
  critical: [number, number] | null;
  holdout: [number, number] | null;
  major: [number, number] | null;
  false_alarms: [number, number] | null;
  wall_s: number | null;
  verifier_sha256: string | null;
  seed_used_before: boolean | null;
  reported: boolean;
}

export interface RunInfo {
  mode: string | null;
  seed: number | null;
  seed_used_before: boolean | null;
  seeds_logged_before: number[];
  ts: string | null;
  per_class: number;
  classes: number | null;
  variants: number | null;
  clean_lots_per_variant: number | null;
  holdout_included: boolean | null;
  labels: number | null;
  clean: number | null;
  defective: number | null;
  workers: number | null;
  wall_s: number | null;
  labels_per_s: number | null;
  mean_compile_s: number | null;
  mean_verify_s: number | null;
  p95_verify_s: number | null;
  elapsed_s: number | null;
  definition_caught: string | null;
  verifier_inputs: string | null;
  verifier_sha256: string | null;
  verifier_files: Record<string, string>;
  rule_packs: Record<string, string>;
  symbol_pack: Record<string, string>;
  label_version: string | null;
  machine: { cpu_threads?: number; python?: string; platform?: string };
}

export interface SummaryReady {
  available: true;
  title: string | null;
  notice: string;
  run: RunInfo;
  gate: Gate;
  pooled: Pooled[];
  clean: CleanSet;
  artwork_definition: string | null;
  precision_label_level: number | null;
  classes: ClassRow[];
  caveats: Caveat[];
  qa: QaSet[];
  throughput: Throughput | null;
  runs: RunLogEntry[];
}

export interface SummaryMissing {
  available: false;
  message: string;
}

export type ValidationSummary = SummaryReady | SummaryMissing;

export interface FiredCheck {
  check: string;
  message: string | null;
  expected: boolean;
}

export interface ClassDetail {
  id: string;
  row: ClassRow | null;
  cases: number;
  artworks: number;
  by_market: { key: string; n: number }[];
  by_pack: { key: string; n: number }[];
  verdicts: Record<string, number>;
  mean_risk: number | null;
  checks_fired: { check: string; n: number; expected: boolean }[];
  expected_checks: string[];
  example: {
    case_id: string | null;
    variant: string | null;
    lot: string | null;
    url: string | null;
    full: string | null;
    mutation: Record<string, unknown> | null;
    verdict: string | null;
    risk: number | null;
    expected: string[];
    failed: FiredCheck[];
    matched: string[];
    warned: string[];
    t_verify_s: number | null;
  } | null;
  per_class_lb_zero_miss: number;
  min_n_zero_miss: number;
  clean?: CleanSet;
}

export interface Step {
  key: string;
  label: string;
  s: number;
}

export interface ShowcaseChange {
  id: string;
  change_order: string | null;
  type: string | null;
  type_label: string;
  affected: number;
  by_market: Record<string, number>;
  by_pack: Record<string, number>;
  languages: string[];
  outcome: Record<string, number>;
  median_s: number | null;
  min_s: number | null;
  max_s: number | null;
  values: number[];
  per_variant_s: number | null;
  steps: Step[];
  steps_total_s: number | null;
  this_session: { total_s: number | null; status: string | null; steps: Step[] } | null;
}

export interface TimingStat {
  key: string;
  label: string;
  what: string;
  median_s: number;
  min_s: number | null;
  max_s: number | null;
}

/** One model's timings of the language steps (model call only), keyed like ``TimingStat.key``. */
export interface LanguageModelTimings {
  key: string;
  /** "Gemini API (cloud)" / "local Gemma 4" */
  label: string;
  model: string | null;
  measured_on: string | null;
  runs: number;
  /** the evidence file the numbers come from */
  source: string;
  steps: Record<string, { median_s: number; min_s: number | null; max_s: number | null; calls: number | null }>;
}

export type ShowcaseTimings =
  | {
      available: true;
      measured_on: string | null;
      runs: number;
      fingerprint: string | null;
      command: string;
      changes: ShowcaseChange[];
      language_steps: TimingStat[];
      language_models?: LanguageModelTimings[];
      demo_reset: TimingStat | null;
      story_total: TimingStat | null;
      variance_note: string;
    }
  | { available: false; message: string };
