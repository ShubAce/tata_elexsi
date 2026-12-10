import { Cloud, Cpu, ListChecks } from "lucide-react";
import { localModelName } from "@/lib/text";
import type { DemoState, GeminiModel } from "@/lib/types";

/** Icon per provider: Gemini runs in Google's cloud, Gemma on this machine, rules need no model. */
export const PROVIDER_ICON: Record<string, React.ElementType> = { gemini: Cloud, ollama: Cpu, rules: ListChecks };

/** Short provider names for chips, tables and provenance lines, in the chip pattern "<model> · cloud|local" (the long
 *  form, as in the ledger and the API: "Gemma 4 12B (local)"). */
export const PROVIDER_NAME: Record<string, string> = { gemini: "Gemini · cloud", ollama: "Gemma 4 12B · local", rules: "Rules only" };

export const providerName = (p?: string | null) => (p ? (PROVIDER_NAME[p] ?? p) : "–");

/**
 * A Gemini model row as the API sends it. ``latency_s`` is the latency of the model CHECK (the only input for speed
 * badges and estimates); newer API builds add ``last_s`` / ``last_at``, the last real task on that model (shown only).
 */
export type GeminiRow = GeminiModel & { last_s?: number | null; last_at?: string | null };

/** What a provider runs right now: the selected Gemini model's name ("Gemini 3.5 Flash-Lite"), the local model's
 *  ("Gemma 4 12B · local", from the model id the API runs), else the provider name. */
export function modelLabel(provider: string, state?: DemoState | null) {
  if (provider === "gemini") return state?.gemini?.label || "Gemini";
  if (provider === "ollama" && state?.ollama?.model) return `${localModelName(state.ollama.model)} · local`;
  return providerName(provider);
}

/**
 * "Gemini 3.5 Flash-Lite" -> "3.5 Flash-Lite", for tight places where a cloud icon or a Gemini heading already names
 * the family. Never cut a model name with an ellipsis instead: "Gemini 3.5 Flash…" is another catalog model.
 */
export function shortModelName(label?: string | null) {
  return (label ?? "").replace(/^Gemini\s+(?=\S)/, "").trim() || "Gemini";
}

const JOB_MODEL: Record<string, string> = { ollama: "Gemma 4 12B (local)", rules: "rules only" };

/** The model a language task runs on, for job titles and the band's job chip: "3.5 Flash-Lite", "Gemma 4 12B (local)". */
export function jobModelName(provider: string, state?: DemoState | null) {
  if (provider === "gemini") return shortModelName(state?.gemini?.label);
  if (provider === "ollama" && state?.ollama?.model) return `${localModelName(state.ollama.model)} (local)`;
  return JOB_MODEL[provider] ?? provider;
}

/**
 * Server job labels end with the provider ("Author agent · interpret request (gemini)", "Reg-Watch agent reads RW-001 ·
 * Gemini (cloud)"): split it off and name the model, so a narrow chip can cut the task but never the model.
 */
export function jobLabelParts(label: string, state?: DemoState | null): { task: string; model?: string } {
  const p = label.match(/^(.*?)\s*\((gemini|ollama|rules)\)$/);
  if (p) return { task: p[1], model: jobModelName(p[2], state) };
  const i = label.lastIndexOf(" · ");
  if (i > 0) {
    const tail = label.slice(i + 3).trim();
    if (/^gemini\b/i.test(tail))
      return { task: label.slice(0, i), model: /\d/.test(tail) ? shortModelName(tail.replace(/\s*\(cloud\)$/i, "")) : jobModelName("gemini", state) };
    if (/^(gemma|ollama)/i.test(tail)) return { task: label.slice(0, i), model: jobModelName("ollama", state) };
    if (/^rules\b/i.test(tail)) return { task: label.slice(0, i), model: jobModelName("rules", state) };
  }
  return { task: label };
}

/** The selected Gemini model's row from the last check on this key, if it was checked. */
export function selectedGeminiRow(state?: DemoState | null): GeminiRow | undefined {
  const g = state?.gemini;
  return g?.model ? g.models.find((m) => m.id === g.model) : undefined;
}

export type LanguageTask = "interpret" | "draft" | "notice" | "explain";

/**
 * Typical wall time (s) of one language task, for progress bars. Measured on 7 Dec 2026:
 * Gemini 3.5 Flash-Lite took about 3 s to interpret a request, 2 s to draft, 4 s to read a notice and 6 s to explain the
 * translation findings (one request each) while its model check answered in about 1.4 s; local Gemma 4 12B took about
 * 9, 14, 27 and 50 s; the rules engine about 1 s.
 */
const BASE: Record<string, Record<LanguageTask, number>> = {
  gemini: { interpret: 3, draft: 2.5, notice: 4, explain: 6 },
  ollama: { interpret: 9, draft: 14, notice: 27, explain: 50 },
  rules: { interpret: 1, draft: 1.5, notice: 1, explain: 2 },
};
const GEMINI_REF_LATENCY_S = 1.4;
/** One check is a single noisy sample: it may move an estimate by -30 % … +50 %, no more. */
const RATIO_MIN = 0.7;
const RATIO_MAX = 1.5;
/** labeltwin/llm.py GEMINI_TIMEOUT_S: how long a Gemini call may take before the rules engine answers instead. */
const GEMINI_TIMEOUT_S = 30;
/** Failures Google reports at once (no wait for the time limit). */
const FAILS_AT_ONCE = new Set(["quota", "auth", "retired", "bad_request", "network"]);
/** The model answers, but its answer is not usable (the rules engine answers after it). */
const ANSWERS_UNUSABLE = new Set(["wrong", "blocked", "incomplete"]);

const round1 = (s: number) => Math.round(s * 10) / 10;

/** Failure kind of a model check: gemini.probe_error reads "auth: the API key was rejected (...)". */
const probeKind = (err?: string | null) => err?.match(/^([a-z_]+):/)?.[1];

/**
 * Expected wall time (s) of a language task on the model in use - one rule for every progress bar (interpretation,
 * drafting, translation notes, notice analysis). Gemini estimates scale with the model CHECK's latency (never with
 * the last real task's), within RATIO_MIN … RATIO_MAX. If the chosen Gemini model failed its check, the call is still
 * tried: a time-out costs GEMINI_TIMEOUT_S, then the rules engine answers.
 */
export function expectedSeconds(provider: string, task: LanguageTask, state?: DemoState | null) {
  const rules = BASE.rules[task];
  if (provider === "rules") return rules;
  if (provider === "ollama") return state?.ollama.up === false ? round1(1 + rules) : BASE.ollama[task];
  if (provider !== "gemini") return BASE.ollama[task];
  const g = state?.gemini;
  if (g && !g.configured) return rules;
  const row = selectedGeminiRow(state);
  const ratio = row?.latency_s ? Math.min(RATIO_MAX, Math.max(RATIO_MIN, row.latency_s / GEMINI_REF_LATENCY_S)) : 1;
  const gemini = BASE.gemini[task] * ratio;
  const failed = row ? (row.ok ? null : (row.kind ?? "unknown")) : g?.probe_error ? (probeKind(g.probe_error) ?? "unknown") : null;
  if (!failed) return round1(gemini);
  if (FAILS_AT_ONCE.has(failed)) return round1(2 + rules);
  if (ANSWERS_UNUSABLE.has(failed)) return round1(gemini + rules);
  return round1(GEMINI_TIMEOUT_S + rules); // time-out, Google server error, rate limit, unknown
}

/**
 * Google's error texts can echo the API key ("Consumer 'api_key:AIza…' has been suspended"): every error text shown
 * on screen or in a tooltip goes through this, so a key never reaches a screen recording.
 */
export function safeText(text?: string | null): string {
  return (text ?? "").replace(/AIza[0-9A-Za-z_-]{20,}/g, "[key hidden]");
}

/** HTTP status in an error text ("HTTP 503: …", "(HTTP 500)"), if any. */
const httpStatus = (err?: string | null) => err?.match(/HTTP (\d{3})/)?.[1];

/** "Google busy (HTTP 503)" for an overloaded model, else "Google error (HTTP 500)" / "Google error". */
function serverReason(err?: string | null) {
  const s = httpStatus(err);
  return s === "503" ? "Google busy (HTTP 503)" : `Google error${s ? ` (HTTP ${s})` : ""}`;
}

/** Why a Gemini model cannot be used on this key, in a few words. */
export function unavailableReason(m: GeminiModel, label: (id: string) => string): string {
  if (m.ok && m.alias && m.served_by) return `same model as ${label(m.served_by)}`;
  switch (m.kind) {
    case "timeout":
      return `no answer within ${m.error?.match(/within (\d+) s/)?.[1] ?? "20"} s`;
    case "quota":
      return m.error?.includes("used up") ? "daily free quota used up" : "no free-tier quota";
    case "rate":
      return "rate-limited · try again shortly";
    case "retired":
      return "not offered to new keys";
    case "auth":
      return "key not accepted";
    case "server":
      return serverReason(m.error);
    case "network":
      return "no connection";
    case "bad_request":
      return "request rejected";
    case "wrong":
      return "answer failed the schema check";
    case "blocked":
      return "answer blocked by safety filter";
    case "incomplete":
      return "answer cut off";
    default:
      return m.error ? safeText(m.error).slice(0, 48) : "unavailable";
  }
}

/** A few words for a chip: why the chosen Gemini model is not answering. */
function chipReason(m: GeminiModel): string {
  switch (m.kind) {
    case "quota":
      return "quota used up";
    case "timeout":
      return "not answering";
    case "server":
      return httpStatus(m.error) === "503" ? "Google busy" : "Google error";
    case "rate":
      return "rate-limited";
    case "retired":
      return "not offered";
    case "auth":
      return "key rejected";
    case "network":
      return "no connection";
    case "bad_request":
      return "request rejected";
    case "wrong":
    case "blocked":
    case "incomplete":
      return "unusable answers";
    default:
      return "unavailable";
  }
}

/** The failure kind of a model check, in a word or two. */
export function probeErrorWord(err?: string | null): string | undefined {
  if (!err) return undefined;
  const kind = probeKind(err);
  return kind === "auth" ? "key rejected" : kind === "network" ? "no connection" : kind === "quota" ? "no quota" : "check failed";
}

export interface ModelStatus {
  /** green = the chosen model answers; amber = it cannot answer (the rules engine answers instead); grey = rules, or not known yet */
  tone: "pass" | "warn" | "neutral";
  /** pulse the status dot */
  live: boolean;
  /** shown next to the model name whenever the tone is amber ("offline", "quota used up", "key rejected") */
  word?: string;
  /** tooltip: what the status means */
  why?: string;
}

/**
 * Status of the model that runs this tab's language tasks. One function for the header chip, the composer chip and
 * the Reg-Watch model line (``useModelStatus`` wraps it with the engine's offline state), so the three always agree.
 * Every amber status carries a word (DESIGN.md §1.3).
 */
export function modelStatus(provider: string, state?: DemoState | null, engineDown = false): ModelStatus {
  if (engineDown)
    return {
      tone: "warn",
      live: false,
      word: "offline",
      why: `The LabelTwin engine (API) is not answering — retrying${state ? `. Last known model: ${modelLabel(provider, state)}` : ""}`,
    };
  if (!state) return { tone: "neutral", live: false };
  if (provider === "rules") return { tone: "neutral", live: false, why: "Deterministic rules: no language model" };
  if (provider === "ollama")
    return state.ollama.up
      ? { tone: "pass", live: true, why: "Gemma 4 12B answers on this machine (Ollama)" }
      : { tone: "warn", live: false, word: "offline", why: "Ollama is not running: the rules engine answers instead" };
  const g = state.gemini;
  if (!g?.configured) return { tone: "warn", live: false, word: "no key", why: "No Gemini API key: the rules engine answers instead" };
  if (g.probe_error)
    return {
      tone: "warn",
      live: false,
      word: probeErrorWord(g.probe_error),
      why: `The last model check failed (${safeText(g.probe_error)}). If Gemini does not answer, the rules engine does.`,
    };
  const row = selectedGeminiRow(state);
  if (!row)
    return {
      tone: "neutral",
      live: false,
      why: g.probing ? "Checking which Gemini models answer on this key…" : "Not checked on this key yet: the first request shows whether it answers",
    };
  if (!row.ok)
    return {
      tone: "warn",
      live: false,
      word: chipReason(row),
      why: `${row.label}: ${row.error ? safeText(row.error) : "unavailable"}. The rules engine answers until another model is chosen.`,
    };
  const last = row.last_s ? ` · last task ${row.last_s.toFixed(1)} s${row.last_at ? `, ${ago(row.last_at)}` : ""}` : "";
  return {
    tone: "pass",
    live: true,
    why: `${row.label} · Google, cloud${row.latency_s ? ` · answered the model check in ${row.latency_s.toFixed(1)} s` : ""}${last}`,
  };
}

/** "just now", "14 min ago", "3 h ago", "2 d ago" (whole units, rounded down: 59 min 50 s is "59 min ago") */
export function ago(iso?: string | null, now = Date.now()) {
  if (!iso) return "";
  const s = Math.max(0, (now - Date.parse(iso)) / 1000);
  if (!Number.isFinite(s)) return "";
  if (s < 60) return "just now";
  const min = Math.floor(s / 60);
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.floor(h / 24)} d ago`;
}
