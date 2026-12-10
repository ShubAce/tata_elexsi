/**
 * Display text shared by Reg-Watch, the cockpit and the audit trail: plain plurals, tidy ledger wording, symbol-pack
 * ids, model names, seconds and the tooltip of cut text. Display only: the ledger records keep their stored text
 * (they are hash-chained).
 */

/** 1 -> "1 label", 45 -> "45 labels" (pass the plural when it is irregular). */
export function plural(n: number | null | undefined, one: string, many = `${one}s`) {
  return `${n ?? "–"} ${n === 1 ? one : many}`;
}

/** Engine change / event types in words. */
const TYPE_WORD: Record<string, string> = {
  symbol_version_change: "symbol version change",
  no_label_impact: "no label impact",
  process_requirement: "process requirement",
  rule_change: "rule change",
  master_data_change: "master data change",
  phrase_change: "phrase change",
};
const TYPE_RE = new RegExp(`\\b(${Object.keys(TYPE_WORD).join("|")})\\b`, "g");

/**
 * Ledger and engine text as the Studio shows it: "45 label(s)" -> "45 labels", "1 label(s)" -> "1 label",
 * "language(s)" -> "languages", a spaced " - " -> " — ", symbol_version_change -> "symbol version change". A clause
 * letter is not a plural: "MDR Annex I 23.2(s)" stays (as the API's audit.tidy). Older records keep their stored
 * wording; only the display changes. Idempotent, so text the API already tidied passes through unchanged.
 */
export function tidyLedgerText(text?: string | null): string {
  if (!text) return "";
  return text
    .replace(/(\d[\d,]*)([^\d()]{0,40}?)\b([A-Za-z]+)\(s\)/g, (_m, n: string, mid: string, w: string) => `${n}${mid}${w}${n === "1" ? "" : "s"}`)
    .replace(/(?<=[A-Za-z])\(s\)/g, "s")
    .replace(/ - /g, " — ")
    .replace(TYPE_RE, (t) => TYPE_WORD[t] ?? t);
}

/** "symbol_version_change" -> "symbol version change". */
export const typeWord = (t?: string | null) => (t ? (TYPE_WORD[t] ?? t.replaceAll("_", " ")) : "–");

/** "gemini-3.5-flash-lite" -> "Gemini 3.5 Flash-Lite" (the catalog's naming, for the record of a past call). */
export function geminiName(model?: string | null) {
  const p = (model ?? "").replace(/^models\//, "").split("-");
  if (p[0] !== "gemini" || p.length < 2) return p.join("-") || "Gemini";
  const rest = p.slice(2).map((w) => (/^\d/.test(w) ? w : w.charAt(0).toUpperCase() + w.slice(1)));
  return ["Gemini", p[1], rest.join("-")].filter(Boolean).join(" ");
}

/**
 * The local model as the Studio names it: "gemma4:12b" -> "Gemma 4 12B" (as the API's audit.local_model_name); any other
 * Ollama model as it is. Display only: data and ledger keep the model id.
 */
export function localModelName(model?: string | null) {
  const id = (model ?? "").trim();
  const m = /^gemma(\d+(?:\.\d+)?)(?::(\d+(?:\.\d+)?[bm]))?(?::.*)?$/i.exec(id);
  if (!m) return id || "Gemma 4";
  return `Gemma ${m[1]}${m[2] ? ` ${m[2].toUpperCase()}` : ""}`;
}

/** Who read a notice, from the provenance stored in its ledger record. Gemini is a cloud model. */
function readBy(llm: unknown) {
  const l = (llm && typeof llm === "object" ? llm : {}) as Record<string, unknown>;
  const model = typeof l.model === "string" ? l.model : "";
  if (l.provider === "gemini") return `${geminiName(model)} (cloud)`;
  if (l.provider === "ollama") return `${localModelName(model)} (local)`;
  return l.fallback_reason ? "deterministic rules (fallback)" : "deterministic rules";
}

const CO_CHANGE: Record<string, string> = { "CO-0001": "C1", "CO-0002": "C2", "CO-0003": "C3" };

/**
 * One ledger record as a line of text (records streamed by a job carry their payload): a Reg-Watch read names its model,
 * the RA e-signature on a rule delta names its change order, seconds to one decimal; anything else is tidied.
 */
export function ledgerSummary(r: { event: string; summary?: string | null; payload?: Record<string, unknown> | null }) {
  const p = r.payload ?? {};
  if (r.event === "regwatch" && typeof p.notice_id === "string") {
    return `${p.notice_id}: ${typeWord(typeof p.change_type === "string" ? p.change_type : null)} · read by ${readBy(p.llm)}`;
  }
  if (r.event === "approved" && typeof p.object === "string" && p.object.startsWith("regulatory delta")) {
    const co = typeof p.change_order === "string" ? p.change_order : null;
    const head = [co, co ? CO_CHANGE[co] : null].filter(Boolean).join(" / ");
    return `${head ? `${head} · ` : ""}${p.object.slice("regulatory delta".length).trim()} rule delta approved`;
  }
  if (r.event === "change_implemented" && typeof p.variants === "number") {
    const total = (p.timing_s as Record<string, unknown> | undefined)?.total;
    return `${p.change_id ?? ""}: ${plural(p.variants, "label")}${typeof total === "number" ? ` in ${total.toFixed(1)} s` : ""}`;
  }
  if (r.event === "impact_assessed" && typeof p.variant_count === "number") {
    const mk = marketCounts(p.by_market);
    return `${p.change_id ?? ""}: ${plural(p.variant_count, "affected label")}${mk ? ` · ${mk}` : ""}`;
  }
  return tidyLedgerText(r.summary);
}

/** {EU: 15} -> "EU 15" (markets in the order the engine stored them). */
export function marketCounts(byMarket: unknown, sep = " · ") {
  if (!byMarket || typeof byMarket !== "object") return "";
  return Object.entries(byMarket as Record<string, unknown>).map(([k, v]) => `${k} ${v}`).join(sep);
}

/** Symbol-pack id as the standard writes it: "ISO15223-1:2021+A1:2025" -> "ISO 15223-1:2021+A1:2025". */
export const packLabel = (pack?: string | null) => (pack ? pack.replace(/^ISO(?=\d)/, "ISO ") : "–");

/** An ISO standard number inside running text: a symbol-pack id, raw ("ISO15223-1:2021+A1:2025") or formatted
 *  ("ISO 15223-1:2021+A1:2025"), with its amendment as ISO writes it ("ISO 15223-1:2021/Amd 1:2025"), "ISO 15223-1",
 *  "ISO 8601", "ISO 14971". Never part of a check id: in "EN-ISO15223-DATES" nothing is matched (or spaced). */
const ISO_ID = /(?<![\w-])ISO ?\d{3,5}(?:-\d+)?(?::\d{4}(?:(?:\+A|\/Amd ?|\/A)\d+:\d{4})?)?/g;

/**
 * Running text split into plain runs and ISO numbers (pack ids formatted by packLabel), so a view can keep each number
 * on one line: rendered in a `whitespace-nowrap` span, "ISO 15223-1:2021+A1:2025" never breaks at its hyphen.
 */
export function isoRuns(text?: string | null): { text: string; iso: boolean }[] {
  const s = text ?? "";
  const out: { text: string; iso: boolean }[] = [];
  let last = 0;
  for (const m of s.matchAll(ISO_ID)) {
    const at = m.index ?? 0;
    if (at > last) out.push({ text: s.slice(last, at), iso: false });
    out.push({ text: packLabel(m[0]), iso: true });
    last = at + m[0].length;
  }
  if (last < s.length) out.push({ text: s.slice(last), iso: false });
  return out;
}

/**
 * Who acted, as the Studio names it: the system actor of release and reset records, stored as "labeltwin", reads
 * "LabelTwin" (as in the tamper picker); an older record's "Reg-Watch RW-001 -> LabelTwin" reads with an arrow.
 * Display only, idempotent: text the API already tidied passes through unchanged.
 */
export function actorText(actor?: string | null): string {
  if (!actor) return "";
  return actor.replace(/(^|[\s(·>])labeltwin(?=$|[\s)·,])/gi, "$1LabelTwin").replace(/ -> /g, " → ");
}

/**
 * For a truncated (one line) or line-clamped element: on hover it gets the full text as its tooltip, but only while
 * the text is actually cut. ``shortened``: the shown text was already shortened (e.g. by ``trunc``), so the full text
 * is always its tooltip.
 */
export function cutTitle(text: string, shortened = false) {
  return {
    onMouseEnter: (e: React.MouseEvent<HTMLElement>) => {
      const el = e.currentTarget;
      if (shortened || el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1) el.title = text;
      else el.removeAttribute("title");
    },
  };
}

/** Seconds to one decimal everywhere a duration is shown: 34.35 -> "34.4 s"; a run under 0.05 s reads "< 0.1 s"
 *  (the rules engine), not "0.0 s". */
export const secText = (s?: number | null) =>
  s == null || Number.isNaN(s) ? "–" : s > 0 && s < 0.05 ? "< 0.1 s" : `${s.toFixed(1)} s`;
