import { CHART, SERIES } from "@/lib/chart";
import type { ClassSet } from "./types";

/**
 * Honest rounding for confidence bounds: a LOWER bound is rounded DOWN and an UPPER bound UP at the shown
 * precision, so a displayed bound is never better than the computed one (0.99815 -> "99.81 %", 0.01103 -> "1.11 %").
 */
export function lbPct(x: number | null | undefined, digits = 2): string {
  if (x == null || Number.isNaN(x)) return "–";
  const f = 10 ** digits;
  return `${(Math.floor(x * 100 * f + 1e-7) / f).toFixed(digits)} %`;
}

export function ubPct(x: number | null | undefined, digits = 2): string {
  if (x == null || Number.isNaN(x)) return "–";
  const f = 10 ** digits;
  return `${(Math.ceil(x * 100 * f - 1e-7) / f).toFixed(digits)} %`;
}

/** A plain proportion (observed recall, targets): 1 -> "100 %", 0.995 -> "99.5 %". */
export function pct(x: number | null | undefined, digits = 1): string {
  if (x == null || Number.isNaN(x)) return "–";
  const f = 10 ** digits;
  const r = Math.round(x * 100 * f) / f;
  return `${Number.isInteger(r) ? r : r.toFixed(digits)} %`;
}

/** Exact value for tooltips / read-outs: 0.99815 -> "99.815 %". */
export function exactPct(x: number | null | undefined): string {
  if (x == null || Number.isNaN(x)) return "–";
  return `${(x * 100).toFixed(3)} %`;
}

export const nf = new Intl.NumberFormat("en-US");
export const int = (n: number | null | undefined) => (n == null ? "–" : nf.format(n));

/** 12.94 -> "12.9 s"; 0.144 -> "0.144 s" */
export function secs(s: number | null | undefined, digits?: number): string {
  if (s == null) return "–";
  const d = digits ?? (s < 1 ? 3 : 1);
  return `${s.toFixed(d)} s`;
}

export function utcDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export function utcStamp(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const t = iso.length > 11 ? ` · ${iso.slice(11, 16)} UTC` : "";
  return `${utcDate(iso)}${t}`;
}

/**
 * Group encoding of the forest plot (validated on the card surface with the dataviz validator):
 * critical = cyan (the gated set), major / policy = neutral slate (context, not gated), hold-out = violet with a
 * hollow marker. The neutral group sits between the two hues, so cyan and violet never touch.
 */
export const GROUP: Record<ClassSet, { color: string; label: string; short: string }> = {
  critical: { color: SERIES[0], label: "Critical", short: "critical" },
  major: { color: CHART.tick, label: "Major / company policy", short: "major" },
  holdout: { color: SERIES[3], label: "Hold-out", short: "hold-out" },
};

export const GATE_COLOR = CHART.gold;

/**
 * The gold go-live gate line as CSS variables, set on the element that contains gate marks:
 *   --gate       line colour: brand gold in dark; a deeper gold in light (plain #f4a90c is too faint on white)
 *   --gate-glow  a soft glow in dark; in light a crisp, faint halo instead (glows look muddy on white)
 * Use as style={{ background: "var(--gate)", boxShadow: "var(--gate-glow)" }}.
 */
export const GATE_VARS =
  "[--gate:var(--color-gold)] [--gate-glow:0_0_12px_0_color-mix(in_srgb,var(--color-gold)_55%,transparent)] " +
  "light:[--gate:color-mix(in_srgb,var(--color-gold)_62%,var(--color-gold-2))] " +
  "light:[--gate-glow:0_0_0_2px_color-mix(in_srgb,var(--color-gold)_18%,transparent)]";

/** A lower bound as a number for <CountUp decimals={2}>: rounded DOWN like lbPct (0.99815 -> 99.81). */
export const lbNum = (x: number | null | undefined, digits = 2) =>
  x == null ? 0 : Math.floor(x * 100 * 10 ** digits + 1e-7) / 10 ** digits;
