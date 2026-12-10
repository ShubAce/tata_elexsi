import type { Tone } from "@/lib/types";
import type { EventBrief, WallLabel } from "./types";
import type { LedgerRecordView } from "@/lib/types";
import { ledgerSummary, packLabel } from "@/lib/text";

/** What a label's verdict means on the wall (dot colour + word). */
export type VerdictKind = "pass" | "policy" | "warn" | "fail" | "none" | "unbuilt";

export function verdictKind(l: Pick<WallLabel, "verdict" | "verdict_note" | "latest">): VerdictKind {
  if (!l.latest) return "unbuilt";
  const v = (l.verdict ?? "").toUpperCase();
  if (!v) return "none";
  if (v.startsWith("FAIL")) return "fail";
  if (l.verdict_note) return "policy";
  if (v === "PASS") return "pass";
  return "warn";
}

export const KIND_DOT: Record<VerdictKind, string> = {
  pass: "bg-pass-2",
  policy: "bg-warn-2",
  warn: "bg-warn-2",
  fail: "bg-fail-2",
  none: "bg-fg-4",
  unbuilt: "bg-transparent ring-1 ring-inset ring-fg-4",
};

export const KIND_WORD: Record<VerdictKind, string> = {
  pass: "PASS",
  policy: "PASS · policy note",
  warn: "PASS with warnings",
  fail: "FAIL",
  none: "not verified",
  unbuilt: "not built",
};

export const KIND_TONE: Record<VerdictKind, Tone> = {
  pass: "pass",
  policy: "warn",
  warn: "warn",
  fail: "fail",
  none: "neutral",
  unbuilt: "neutral",
};

/** "3.0 x 15 mm" -> "Ø 3.0 × 15 mm" */
export const sizeText = (size?: string | null) => (size ? `Ø ${size.replace(" x ", " × ")}` : "–");

/** "3.0 x 15 mm" -> "3.0" */
export const diameterOf = (size?: string | null) => (size ? size.split(" x ")[0] : "–");

/** "ISO15223-1:2021+A1:2025" -> "ISO 15223-1:2021+A1:2025" (the one pack-id formatter, lib/text) */
export const packText = packLabel;

/** "GS1_DATAMATRIX" -> "GS1 DataMatrix" */
export function barcodeText(b?: string | null) {
  if (!b) return "–";
  if (b === "GS1_DATAMATRIX") return "GS1 DataMatrix";
  if (b === "GS1_128") return "GS1-128";
  return b.replace(/_/g, " ");
}

export const PACK_WORD: Record<string, string> = { UNIT: "Unit", BOX: "Box", SHIPPER: "Shipper" };

/** A streamed job record (with payload) as a timeline item (without payload). */
export function briefOf(r: LedgerRecordView): EventBrief {
  const p = (r.payload ?? {}) as Record<string, unknown>;
  return {
    seq: r.seq,
    ts: r.ts,
    event: r.event,
    actor: r.actor,
    actor_type: r.actor_type,
    summary: ledgerSummary(r),
    hash: r.hash,
    prev_hash: r.prev_hash,
    verdict: r.event === "verify" && typeof p.verdict === "string" ? p.verdict : null,
    version: typeof p.version === "string" ? p.version : null,
    change_id: typeof p.change_id === "string" ? p.change_id : null,
    gate: null,
    signature: null,
  };
}

/** "2026-11-30T02:04:40Z" -> "30 Nov · 02:04 UTC" */
export function shortUtc(iso?: string | null) {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const mon = d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" });
  return `${d.getUTCDate()} ${mon} · ${iso.slice(11, 16)} UTC`;
}
