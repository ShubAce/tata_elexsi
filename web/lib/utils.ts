import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge Tailwind classes (later classes win). */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const nf = new Intl.NumberFormat("en-US");
/** 1620 -> "1,620" */
export const fmtInt = (n: number | null | undefined) => (n == null || Number.isNaN(n) ? "–" : nf.format(Math.round(n)));
/** 0.99812 -> "99.81 %" (digits after the point) */
export const fmtPct = (x: number | null | undefined, digits = 2) =>
  x == null || Number.isNaN(x) ? "–" : `${(x * 100).toFixed(digits)} %`;
/** seconds -> "12.9 s" */
export const fmtSec = (s: number | null | undefined, digits = 1) => (s == null ? "–" : `${s.toFixed(digits)} s`);
/** ISO UTC -> "2026-12-06 14:03:11 UTC" */
export const fmtUtc = (iso?: string | null) => (iso ? `${iso.replace("T", " ").replace("Z", "")} UTC` : "–");
/** ISO UTC -> "14:03:11 UTC" */
export const fmtTime = (iso?: string | null) => (iso ? `${iso.slice(11, 19)} UTC` : "–");
/** shorten a hash: "9f976a86…bb27ac" */
export const shortHash = (h?: string | null, n = 8) => (h ? `${h.slice(0, n)}…${h.slice(-6)}` : "–");
/** shorten text at a word boundary */
export function trunc(text: string | null | undefined, n: number) {
  const t = text ?? "";
  if (t.length <= n) return t;
  return t.slice(0, n).replace(/\s+\S*$/, "").replace(/[ ,;:/-]+$/, "") + " …";
}
