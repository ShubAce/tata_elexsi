/** Shapes of the /api/audit-trail endpoints (api/routes/audit.py). */

export type ActorType = "agent" | "human" | "system" | string;
export type AnchorState = "ok" | "mismatch" | "unanchored" | null;
export type ProblemKind = "hash" | "link" | "sequence" | "anchor" | "malformed" | "other";

export interface Problem {
  index: number | null;
  issue: string;
  kind: ProblemKind;
}

/** One ledger record as a block of the chain (no payload), with the same checks as ledger.verify_chain. */
export interface ChainBlock {
  index: number;
  seq: number | null;
  ts: string | null;
  event: string | null;
  actor: string;
  actor_short: string;
  actor_type: ActorType | null;
  subject: string;
  summary: string;
  verdict: string | null;
  hash: string | null;
  prev_hash: string | null;
  esign: boolean;
  anchored_event: boolean;
  malformed: string | null;
  hash_ok: boolean;
  link_ok: boolean;
  seq_ok: boolean;
  anchor: AnchorState;
}

/** A block on the tamper stage (copy or original) with what the attack did to it. */
export interface StageBlock extends ChainBlock {
  key: string;
  changed: "edited" | "rehashed" | "rechained" | "appended" | null;
  old_hash: string | null;
  /** sha256 of the record's content as it is now (differs from ``hash`` after an edit without re-hashing) */
  recomputed: string | null;
  issues: Problem[];
}

export interface Integrity {
  ok: boolean;
  count: number;
  head: string | null;
  first_bad_index: number | null;
  problem_count: number;
  problems: Problem[];
  anchors: { count: number; last_seq: number | null };
}

export interface Artifacts {
  ok: boolean;
  checked: number;
  problem_count: number;
  problems: { issue: string; seq?: number | null; variant_id?: string | null }[];
  skipped_print_proof_approvals: number;
}

export interface Overview {
  sig: string;
  integrity: Integrity;
  artifacts: Artifacts;
  events: { event: string; count: number }[];
  actors: { agent: number; human: number; system: number };
  esignatures: number;
  genesis: string;
  anchored_events: string[];
  newest: { seq: number; ts: string; event: string } | null;
  oldest_ts: string | null;
  synthetic_notice: string;
}

export interface RecordsResp {
  sig: string;
  count: number;
  genesis: string;
  head: string;
  records: ChainBlock[];
}

export interface ESignature {
  signed_by?: string;
  role?: string;
  meaning?: string;
  signed_at?: string;
  method?: string;
}

export interface RecordDetail {
  block: ChainBlock;
  record: Record<string, unknown>;
  summary: string;
  checks: {
    content: { ok: boolean; stored: string | null; recomputed: string | null };
    prev: { ok: boolean; genesis: boolean; stored: string | null; expected: string | null; seq: number | null };
    next: { ok: boolean | null; seq: number | null; prev_hash: string | null; head?: boolean };
    anchor: { applies: boolean; ok: boolean | null; anchored_hash: string | null; events: string[] };
    sequence: { ok: boolean; position: number };
  };
  esign: ESignature | null;
  prev: ChainBlock | null;
  next: ChainBlock | null;
  position: { index: number; count: number };
}

export interface SignatureRow {
  seq: number;
  ts: string;
  event: string;
  signed_by: string;
  role: string | null;
  meaning: string | null;
  signed_at: string;
  method: string | null;
  what: string;
  /** what the signature is on, without its meaning: "CO-0001 / C1 · RW-001 rule delta", "CO-0001 / C1 · 15 labels v2" */
  signs?: string;
  object: string;
  change_id: string | null;
  change_order: string | null;
  bound: number;
  bound_kind: string | null;
  hash: string;
  anchored: boolean;
  hash_ok: boolean;
}

export interface SignaturesResp {
  count: number;
  by_role: { role: string; count: number }[];
  anchored: number;
  signatures: SignatureRow[];
  note: string;
}

export type AttackId = "edit" | "edit_rehash" | "delete" | "forge_rechain" | "truncate" | "append_forged";

export interface Attack {
  id: AttackId;
  label: string;
  does: string;
  needs_target: boolean;
}

export interface TamperTarget {
  seq: number;
  event: string;
  kind: string;
  actor: string;
  subject: string;
  summary: string;
  anchored_event: boolean;
}

export interface TamperOptions {
  attacks: Attack[];
  targets: TamperTarget[];
  count: number;
  default: { seq: number | null; attack: AttackId };
}

export interface TamperResult {
  attack: { id: AttackId; label: string; does: string };
  target: ChainBlock | null;
  change: string;
  edit: { field: string; old: string | null; new: string } | null;
  detected: boolean;
  first_bad_index: number | null;
  problems: Problem[];
  problem_count: number;
  mechanisms: ProblemKind[];
  chain_only: { ok: boolean; first_bad_index: number | null; problem_count: number };
  anchors: { count: number; caught: boolean };
  copy: { count: number; head: string | null };
  ledger_file: { ok: boolean; count: number; head: string | null; first_bad_index: number | null; anchors: number };
  window: {
    before: StageBlock[];
    after: StageBlock[];
    start: number;
    hidden_before: number;
    hidden_after_before: number;
    hidden_after_after: number;
    flagged_after_window: number;
  };
  dangling_anchors: Problem[];
  elapsed_ms: { copy_and_verify: number; ledger_file: number };
  ran_at: string;
}

export interface VerifyResp {
  integrity: Integrity;
  artifacts: Artifacts;
  checked_at: string;
  elapsed_ms: { chain: number; artifacts: number };
}
