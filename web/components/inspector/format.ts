import type { Tone } from "@/lib/types";
import type { Area, Box, CheckStatus, InspectResult, ReportSummary, Severity } from "./types";

export const STATUS_TEXT: Record<CheckStatus, string> = { pass: "PASS", fail: "FAIL", warn: "WARN", na: "N/A", nc: "NOT CHECKED" };
export const STATUS_TONE: Record<CheckStatus, Tone> = { pass: "pass", fail: "fail", warn: "warn", na: "neutral", nc: "neutral" };

export function severityTone(s: Severity, policy = false): Tone {
  if (policy) return "warn";
  return s === "critical" ? "fail" : s === "major" ? "warn" : "neutral";
}

/** Verdict -> tone for the gauge and the verdict pill (policy-only blocks and INCONCLUSIVE read as warnings). */
export function verdictToneOf(r: ReportSummary): "pass" | "warn" | "fail" {
  if (r.verdict === "PASS") return "pass";
  if (r.verdict === "FAIL" && !r.policy_only) return "fail";
  return "warn";
}

export function verdictText(r: ReportSummary) {
  return r.verdict + (r.policy_only ? " · company policy" : "");
}

/** Area pin colour: company-policy-only areas are amber, every other failed area red. */
export function areaTone(a: Area): "fail" | "warn" {
  return a.policy_only ? "warn" : "fail";
}

export function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

export function fmtBytes(n?: number | null) {
  if (n == null) return "–";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function fmtMs(ms?: number | null) {
  if (ms == null) return "–";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${Math.round(ms)} ms`;
}

/**
 * A clause reference short enough for a chip (the full reference stays in the tooltip and the detail view):
 * "GS1 General Specifications — human readable interpretation (HRI) rules" -> "GS1 GenSpecs · HRI rules",
 * "EN ISO 15223-1:2021 5.1.3 / 5.1.4 (harmonised standard)" -> "EN ISO 15223-1:2021 5.1.3 / 5.1.4". The API sends the
 * reference tidied (an em dash); a hyphen as the rule pack writes it shortens the same way (as the API's audit.short_ref).
 */
export function shortRef(ref: string) {
  return ref
    .replace(/^GS1 General Specifications/, "GS1 GenSpecs")
    .replace(/ [-—] human readable interpretation \(HRI\) rules$/, " · HRI rules")
    .replace(/ [-—] AI definitions and element string rules$/, " · AI rules")
    .replace(/ [-—] (symbol specification tables|check digit calculation).*$/, "")
    .replace(/\s*\((harmonised standard|simplified|ISO 8601)\)$/, "")
    .replace(/\s*\([^)]*simplified\)$/, "");
}

/** Grow a fractional box by ``pad`` of its size on each side (clamped to the page). */
export function padBox(b: Box, pad = 0.12, min = 0.02): Box {
  const w = Math.max(b[2] - b[0], min);
  const h = Math.max(b[3] - b[1], min);
  return [Math.max(0, b[0] - w * pad), Math.max(0, b[1] - h * pad), Math.min(1, b[2] + w * pad), Math.min(1, b[3] + h * pad)];
}

export function unionBox(boxes: Box[]): Box | null {
  if (!boxes.length) return null;
  return [
    Math.min(...boxes.map((b) => b[0])),
    Math.min(...boxes.map((b) => b[1])),
    Math.max(...boxes.map((b) => b[2])),
    Math.max(...boxes.map((b) => b[3])),
  ];
}

export const boxKey = (b: Box) => b.map((v) => v.toFixed(4)).join(",");

/* ---------------------------------------------------------------------------------------- pin placement */

/** On-screen radius of a problem-area pin: the 24 px disc plus its 2 px paper ring. */
export const PIN_R = 14;

/** Where a pin sits: attached to a point of its box (artwork px at fit scale) and pushed off it by a fixed SCREEN offset,
 *  so while the proof is zoomed the pin keeps its size and its distance to the box. */
export interface PinSpot {
  x: number;
  y: number;
  ox: number;
  oy: number;
}

/** How far a pin may leave the artwork on each side (px): the light table beside it is free, but the proof-view
 *  switch (top left) and the zoom hint (bottom) float over the table above and below the artwork. */
export interface PinRoom {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

type Rect = [number, number, number, number];

/** How deep a disc reaches into a rectangle (px); 0 when they do not touch. */
function depth(cx: number, cy: number, r: number, b: Rect) {
  const nx = Math.max(b[0], Math.min(cx, b[2]));
  const ny = Math.max(b[1], Math.min(cy, b[3]));
  const d = Math.hypot(cx - nx, cy - ny);
  if (d > 0) return Math.max(0, r - d);
  return r + Math.min(cx - b[0], b[2] - cx, cy - b[1], b[3] - cy);
}

/**
 * One pin per located problem area, always OUTSIDE its box, so it never covers the mark it flags: diagonally off an
 * outer corner, the disc touching the box's extended edges (or, failing that, off the middle of a side). Top left by
 * default; another spot when that one would leave the visible light table or cover something: another area's box or
 * pin most, a verified element (text or a symbol on the artwork) next, the bare table beside the artwork least. Among
 * equally free spots the corner nearest the top left wins. Areas are placed in review order (A, B, C …).
 */
export function placePins(areas: Area[], obstacles: { fail: Box[]; ok: Box[] }, w: number, h: number, room: PinRoom): Map<number, PinSpot> {
  const R = PIN_R;
  const px = (b: Box): Rect => [b[0] * w, b[1] * h, b[2] * w, b[3] * h];
  const fail = obstacles.fail.map(px);
  const ok = obstacles.ok.map(px);
  const placed: { cx: number; cy: number }[] = [];
  const out = new Map<number, PinSpot>();
  for (const a of areas) {
    if (!a.box) continue;
    const [x0, y0, x1, y1] = px(a.box);
    const my = (y0 + y1) / 2;
    const mx = (x0 + x1) / 2;
    const side = R + 2;
    // [attach x, attach y, screen offset x, offset y, preference]
    const spots: [number, number, number, number, number][] = [
      [x0, y0, -R, -R, 0],
      [x1, y0, R, -R, 0.5 + (x1 - x0) / 1000],
      [x0, y1, -R, R, 0.5 + (y1 - y0) / 1000],
      [x1, y1, R, R, 1],
      [x0, my, -side, 0, 1.5],
      [x1, my, side, 0, 1.6],
      [mx, y0, 0, -side, 1.7],
      [mx, y1, 0, side, 1.8],
    ];
    let best: { s: PinSpot; cost: number; cx: number; cy: number } | null = null;
    for (const [x, y, ox, oy, pref] of spots) {
      const cx = x + ox;
      const cy = y + oy;
      const offL = Math.max(0, R - cx);
      const offR = Math.max(0, cx + R - w);
      const offT = Math.max(0, R - cy);
      const offB = Math.max(0, cy + R - h);
      let cost = pref + offL + offR + offT + offB;
      if (offL > room.left || offR > room.right || offT > room.top || offB > room.bottom) cost += 1000; // cut off or hidden
      for (const b of fail) cost += 6 * depth(cx, cy, R, b);
      for (const p of placed) cost += 8 * Math.max(0, 2 * R + 4 - Math.hypot(p.cx - cx, p.cy - cy));
      for (const b of ok) cost += 2 * depth(cx, cy, R, b);
      if (!best || cost < best.cost) best = { s: { x, y, ox, oy }, cost, cx, cy };
    }
    if (!best) continue;
    if (best.cost >= 1000) {
      // a box that fills the artwork: keep the pin on the visible table, even if it then overlaps its own box
      const cx = Math.max(R - room.left, Math.min(w + room.right - R, best.cx));
      const cy = Math.max(R - room.top, Math.min(h + room.bottom - R, best.cy));
      best = { ...best, s: { ...best.s, ox: cx - best.s.x, oy: cy - best.s.y }, cx, cy };
    }
    placed.push({ cx: best.cx, cy: best.cy });
    out.set(a.id, best.s);
  }
  return out;
}

/** Engine element ids -> words ("device_description" -> "Device description"). */
export function humanize(id?: string | null) {
  if (!id) return "";
  const t = id.replace(/_/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/* --------------------------------------------------------------------------------- the signature reveal */

/**
 * One choreography for the proof and the review (seconds after the result lands):
 * a last scan sweep runs top -> bottom over the artwork in ``SWEEP_S`` and leaves the evidence behind it
 * (verified elements flash green, failed clauses stay red); the problem-area pins then drop onto the artwork one by
 * one in review order (A, B, C ...) - never before the sweep has passed them - and each review comment slides in as
 * its pin lands, while the risk gauge sweeps to its value.
 */
export const SWEEP_S = 0.8;
export const PIN_BASE_S = 0.34;
export const PIN_STEP_S = 0.12;
export const GAUGE_DELAY_S = 0.3;
/** a minimum time on the scanning state, so a cached (instant) check still reads as "the verifier is reading" */
export const MIN_SCAN_MS = 1000;

export interface RevealPlan {
  /** area id -> seconds until its pin lands and its comment slides in */
  at: Map<number, number>;
  /** seconds until the whole reveal has settled */
  total: number;
}

export function revealPlan(result: InspectResult): RevealPlan {
  const at = new Map<number, number>();
  let prev = -Infinity;
  result.areas.forEach((a, i) => {
    const passed = a.box ? a.box[1] * SWEEP_S + 0.08 : 0;
    const t = Math.max(PIN_BASE_S + i * PIN_STEP_S, passed, prev + PIN_STEP_S * 0.75);
    at.set(a.id, t);
    prev = t;
  });
  const last = Math.max(SWEEP_S + 0.35, prev + 0.6, GAUGE_DELAY_S + 0.95);
  return { at, total: last };
}
