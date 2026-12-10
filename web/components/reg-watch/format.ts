/** Words and small formatters shared by the Reg-Watch parts. */

export const PACK_WORD: Record<string, string> = { UNIT: "Unit", BOX: "Box", SHIPPER: "Shipper" };
export const MARKET_WORD: Record<string, string> = { US: "United States", EU: "European Union", JP: "Japan" };
export const PROVIDER_WORD: Record<string, string> = { ollama: "Gemma 4 12B · local", gemini: "Gemini · cloud", rules: "Rules only" };

const CHANGE_TYPE: Record<string, string> = {
  symbol_version_change: "Symbol version change",
  no_label_impact: "No label impact",
  process_requirement: "Process requirement",
  rule_change: "Rule change",
};

export const changeTypeWord = (t?: string | null) => (t ? (CHANGE_TYPE[t] ?? t.replaceAll("_", " ")) : "–");

/** ISO timestamp or date -> "2026-06-17" */
export const day = (iso?: string | null) => (iso ? iso.slice(0, 10) : "–");

/** "Ø 3.0 × 15 mm" -> "Ø 3.0" */
export const diameter = (label: string) => label.split("×")[0].trim();

/** "MTC-PB-3015" -> "PB-3015" */
export const skuShort = (sku: string) => sku.replace(/^MTC-/, "");

export const packWord = (p: string) => PACK_WORD[p] ?? p;

/** "MTC-PB-3015_EU_BOX" -> "PB-3015 · EU · Box" */
export function vidWords(vid: string) {
  const [sku, mk, pk] = vid.split("_");
  return [skuShort(sku ?? vid), mk, pk ? packWord(pk) : undefined].filter(Boolean).join(" · ");
}

/** "2026-12-06T14:31:17Z" -> "14:31:17" (UTC is said once next to it) */
export const hms = (iso?: string | null) => (iso ? iso.slice(11, 19) : "–");

/** Provider id -> short human name ("ollama" -> "Gemma 4 12B · local"). */
export const providerWord = (p?: string | null) => (p ? (PROVIDER_WORD[p] ?? p) : "–");
/** Shortest provider name, for tight places ("rules", "Gemma 4 12B", "Gemini"). */
export const providerShort = (p?: string | null) => (p ? ({ ollama: "Gemma 4 12B", gemini: "Gemini", rules: "rules" } as Record<string, string>)[p] ?? p : "–");

export function errText(e: unknown) {
  return e instanceof Error ? e.message : String(e);
}

/** Whole days between two ISO dates (b - a). */
export function daysBetween(a: string, b: string) {
  return Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);
}

/** Sentence case for engine phrases ("authorized-representative symbol" -> "Authorized-representative symbol"). */
export const sentence = (s?: string | null) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "");

/**
 * Word-level diff of two short strings: the common head and tail and the part that differs, e.g.
 * "LBL-PB-3015-EU-B · v1 · SPECIMEN" vs "... v2 ..." -> head "LBL-PB-3015-EU-B ·", a "v1", b "v2", tail "· SPECIMEN".
 */
export function wordDiff(a: string, b: string) {
  const wa = a.split(" ");
  const wb = b.split(" ");
  let i = 0;
  while (i < wa.length && i < wb.length && wa[i] === wb[i]) i++;
  let j = 0;
  while (j < wa.length - i && j < wb.length - i && wa[wa.length - 1 - j] === wb[wb.length - 1 - j]) j++;
  return {
    head: wa.slice(0, i).join(" "),
    a: wa.slice(i, wa.length - j).join(" "),
    b: wb.slice(i, wb.length - j).join(" "),
    tail: wa.slice(wa.length - j).join(" "),
  };
}
