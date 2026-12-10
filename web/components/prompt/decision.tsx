"use client";

import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { ArrowDown, ArrowRight, Braces, Check, CircleCheck, CornerDownLeft, Lock, ShieldCheck, ShieldX, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { CountUp } from "@/components/ui/count-up";
import { JobProgress } from "@/components/ui/job-progress";
import { Pill } from "@/components/ui/pill";
import { ProvenancePills } from "@/components/ui/provenance";
import type { JobView } from "@/lib/types";
import { cn, fmtTime } from "@/lib/utils";
import type { Decision, GateStep, ScopeCheck, ScopeRow, Span } from "./types";

export const EASE = [0.22, 1, 0.36, 1] as const;

/* ================================================================================================ choreography */
/**
 * The page's signature, in seconds after a decision arrives: the change request types in field by field (and the
 * words each value came from are highlighted in the prompt as it types), then the QMS gate lights step by step; at
 * the scope step every engine check locks against the approved change order, and the verdict lands last.
 */
export const T = {
  field0: 0.06, // first field starts typing
  fieldStep: 0.12, // between fields
  cps: 80, // typing speed (characters per second)
  typeMax: 0.3, // no field types longer than this
  gate0: 0.78, // first gate step resolves
  gateStep: 0.09,
  lock0: 0.08, // first scope row locks after the scope step opens
  lockStep: 0.06,
  verdictPad: 0.16,
} as const;

/** field index of each linked group (tokens in the prompt <-> rows of the change request) */
const GROUP_FIELD: Record<string, number> = { co: 1, target: 2, values: 3, scope: 4 };
/** span key -> linked-hover group */
const GROUP: Record<string, string> = {
  change_order: "co",
  field: "target",
  symbol: "target",
  phrase: "target",
  from_value: "values",
  to_value: "values",
  skus: "scope",
  market: "scope",
};

export const fieldAt = (i: number) => T.field0 + i * T.fieldStep;
/** scope rows shown in the lock table (the change-type check only when it fails: a matching type is the intent step) */
export const scopeRows = (sc: ScopeCheck | null | undefined) => (sc ? sc.rows.filter((r) => r.key !== "kind" || r.status === "mismatch") : []);
const stepAt = (k: number) => T.gate0 + k * T.gateStep;
/** when gate step ``k`` resolves */
export const stepTime = stepAt;

export interface RevealPlan {
  failIdx: number;
  scopeIdx: number;
  /** index of the last step that resolves (pass or fail); later steps are "not reached" */
  lastIdx: number;
  rows: number;
  lockAt: (j: number) => number;
  /** when the scope step resolves (after its rows locked) */
  scopeDoneAt: number;
  verdictAt: number;
  total: number;
}

export function revealPlan(d: Decision | null): RevealPlan {
  const gate = d?.gate ?? [];
  const failIdx = gate.findIndex((s) => s.status === "fail");
  const scopeIdx = gate.findIndex((s) => s.key === "scope");
  const lastIdx = failIdx >= 0 ? failIdx : gate.length - 1;
  const rows = d?.scope_check?.reached && scopeIdx >= 0 && scopeIdx <= lastIdx ? scopeRows(d.scope_check).length : 0;
  const lockAt = (j: number) => stepAt(scopeIdx) + T.lock0 + j * T.lockStep;
  const scopeDoneAt = rows ? lockAt(rows - 1) + 0.1 : stepAt(scopeIdx);
  const verdictAt = (rows ? scopeDoneAt : stepAt(lastIdx)) + T.verdictPad;
  return { failIdx, scopeIdx, lastIdx, rows, lockAt, scopeDoneAt, verdictAt, total: verdictAt + 0.5 };
}

/**
 * One clock for the whole signature (seconds since the reveal started; Infinity = show the final state). Restarts
 * when ``id`` changes, stops by itself at ``total``; unmounting or switching decisions interrupts it.
 */
export function useRevealClock(play: boolean, total: number, id: string | null, onDone?: () => void): number {
  const key = play ? id : null;
  const [clock, setClock] = useState<{ key: string | null; t: number }>({ key: null, t: Infinity });
  useEffect(() => {
    if (!key) return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const s = (now - t0) / 1000;
      if (s >= total) {
        setClock({ key, t: Infinity });
        onDone?.();
        return;
      }
      setClock({ key, t: s });
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, total]);
  if (!key) return Infinity;
  // the very first render of a new reveal is already at t = 0 (never a frame of the final state before it starts)
  return clock.key === key ? clock.t : 0;
}

/** characters of ``text`` visible at time ``t`` when typing starts at ``at`` */
function typed(text: string, at: number, t: number) {
  if (t === Infinity) return text.length;
  if (t < at) return 0;
  const dur = Math.min(T.typeMax, Math.max(0.08, text.length / T.cps));
  return Math.min(text.length, Math.ceil(((t - at) / dur) * text.length));
}

/* ================================================================================================ shared bits */
export function VerdictStamp({ accepted, size = "md" }: { accepted: boolean; size?: "sm" | "md" }) {
  const Icon = accepted ? ShieldCheck : ShieldX;
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-lg font-semibold tracking-[.08em] uppercase ring-1 ring-inset",
        size === "md" ? "h-8 px-3 text-[12.5px] [&_svg]:size-4" : "h-6 px-2 text-[11px] [&_svg]:size-3.5",
        accepted ? "bg-pass-soft text-pass-2 ring-pass/35" : "bg-fail-soft text-fail-2 ring-fail/35",
      )}
    >
      <Icon strokeWidth={2.2} />
      {accepted ? "Accepted" : "Refused"}
    </span>
  );
}

/** Numbered column heading of the three-step flow (1 Your words -> 2 Change request -> 3 QMS gate). */
export function ColumnHead({ n, title, aside, lit }: { n: number; title: React.ReactNode; aside?: React.ReactNode; lit?: boolean }) {
  return (
    <div className="mb-3 flex h-6 items-center gap-2.5">
      <span
        className={cn(
          "mono grid size-5 shrink-0 place-items-center rounded-full text-[11px] font-semibold ring-1 transition-colors duration-300",
          lit ? "bg-accent-soft text-accent-2 ring-accent-line" : "bg-tint/[.04] text-fg-3 ring-line-2",
        )}
      >
        {n}
      </span>
      <span className="text-[13px] font-semibold tracking-[-0.005em] text-fg">{title}</span>
      {aside && <span className="ml-auto min-w-0 truncate text-[12px] text-fg-3">{aside}</span>}
    </div>
  );
}

function Caret() {
  return <span aria-hidden className="ml-px inline-block h-[1.05em] w-[2px] translate-y-[2px] rounded-full bg-accent-2" />;
}

/* ================================================================================================ 2 · change request */
function GroundedPrompt({ text, spans, hot, setHot, t }: { text: string; spans: Span[]; hot: string | null; setHot: (g: string | null) => void; t: number }) {
  const parts: React.ReactNode[] = [];
  let pos = 0;
  spans.forEach((s, i) => {
    if (s.start > pos) parts.push(<span key={`t${i}`}>{text.slice(pos, s.start)}</span>);
    const g = GROUP[s.key] ?? s.key;
    const at = fieldAt(GROUP_FIELD[g] ?? 0);
    const lit = t >= at;
    const on = hot === g;
    // keep trailing punctuation on the value's line ("CO-0002:" never wraps before the colon)
    const punct = /^[:;,.!?)]+/.exec(text.slice(s.end))?.[0] ?? "";
    const mark = (
      <mark
        key={`m${i}`}
        onMouseEnter={() => setHot(g)}
        onMouseLeave={() => setHot(null)}
        className="relative inline-block cursor-default rounded-[5px] bg-transparent px-[4px] leading-[1.4] whitespace-nowrap text-fg"
      >
        {/* highlighter swipe: the value lights up as its field types in */}
        <span
          aria-hidden
          className={cn(
            "absolute inset-0 origin-left rounded-[5px] ring-1 ring-inset transition-[transform,opacity,background-color,box-shadow] duration-300 ease-[cubic-bezier(.22,1,.36,1)]",
            lit ? "scale-x-100 opacity-100" : "scale-x-0 opacity-0",
            on ? "bg-accent/25 ring-accent/70" : "bg-accent-soft ring-accent/30",
          )}
        />
        <span className="relative">{text.slice(s.start, s.end)}</span>
        <span
          className={cn(
            "pointer-events-none absolute top-full left-1/2 mt-[3px] -translate-x-1/2 text-[9.5px] leading-none font-semibold tracking-[.08em] whitespace-nowrap text-accent-2 uppercase transition-[opacity,transform] duration-300",
            lit ? "translate-y-0 opacity-85" : "-translate-y-0.5 opacity-0",
          )}
        >
          {s.label}
        </span>
      </mark>
    );
    parts.push(
      punct ? (
        <span key={`w${i}`} className="whitespace-nowrap">
          {mark}
          {punct}
        </span>
      ) : (
        mark
      ),
    );
    pos = s.end + punct.length;
  });
  if (pos < text.length) parts.push(<span key="tail">{text.slice(pos)}</span>);
  return (
    <p className="pb-2 text-[15px] leading-[2.35] tracking-[-0.005em] text-fg [text-wrap:pretty]">
      <span className="text-fg-3">“</span>
      {parts}
      <span className="text-fg-3">”</span>
    </p>
  );
}

interface FieldRow {
  g: string | null;
  label: string;
  value: string;
  mono?: boolean;
  muted?: boolean;
}

const num = (v: number | null | undefined) => (v == null ? "" : String(v));

function fieldsOf(d: Decision | null): FieldRow[] {
  if (!d) {
    return [
      { g: null, label: "Intent", value: "" },
      { g: "co", label: "Change order", value: "" },
      { g: "target", label: "ERP field", value: "" },
      { g: "values", label: "Values", value: "" },
      { g: "scope", label: "Scope", value: "" },
    ];
  }
  const p = d.parsed;
  const target =
    p.intent === "symbol_version_change"
      ? { label: "Symbol", value: p.symbol ? `ISO 15223-1 ${p.symbol}` : null }
      : p.intent === "phrase_change"
        ? { label: "Phrase", value: p.phrase_id }
        : { label: "ERP field", value: p.field };
  const unit = p.unit ? ` ${p.unit}` : "";
  const values =
    p.from_value == null && p.to_value == null ? null : p.from_value == null ? `to ${num(p.to_value)}${unit}` : `${num(p.from_value)} → ${num(p.to_value)}${unit}`;
  const scope = [...(p.skus ?? []), p.market ? `${p.market} market` : null].filter(Boolean).join(" · ");
  return [
    { g: null, label: "Intent", value: d.intent_label },
    { g: "co", label: "Change order", value: p.change_order ?? "none referenced", mono: !!p.change_order, muted: !p.change_order },
    { g: "target", label: target.label, value: target.value ?? "not stated", mono: !!target.value, muted: !target.value },
    { g: "values", label: "Values", value: values ?? "not stated", muted: !values },
    { g: "scope", label: "Scope", value: scope || "not limited", muted: !scope },
  ];
}

export function RequestPanel({
  d,
  state,
  t,
  hot,
  setHot,
  job,
  jobTitle,
  expectedSeconds,
  onOpenJson,
}: {
  d: Decision | null;
  state: "idle" | "running" | "failed" | "done";
  t: number;
  hot: string | null;
  setHot: (g: string | null) => void;
  job: JobView | null;
  jobTitle: string;
  expectedSeconds: number;
  onOpenJson: () => void;
}) {
  const rows = fieldsOf(state === "done" ? d : null);
  const done = state === "done" && !!d;
  const valid = d?.provenance?.schema_valid !== false;
  return (
    <div className="flex min-w-0 flex-col">
      <ColumnHead
        n={2}
        title="Change request"
        lit={done}
        aside={
          done ? (
            <span className="inline-flex items-center gap-1.5">
              <span
                className={cn("inline-flex items-center gap-1", valid ? "text-pass-2" : "text-fail-2")}
                title={valid ? "The drafted change request is valid against the JSON schema" : "The drafted change request failed the JSON schema"}
              >
                {valid ? <Check className="size-3.5" strokeWidth={2.6} /> : <X className="size-3.5" />}
                <span className="max-2xl:sr-only">{valid ? "schema valid" : "schema invalid"}</span>
              </span>
              <span className="text-fg-4">·</span>
              <button type="button" onClick={onOpenJson} className="inline-flex cursor-pointer items-center gap-1 rounded text-fg-3 transition-colors hover:text-fg">
                <Braces className="size-3.5" /> JSON
              </button>
            </span>
          ) : (
            "drafted by the language model"
          )
        }
      />

      {/* the words the model read */}
      {state === "running" || state === "failed" ? (
        <JobProgress job={job} title={jobTitle} expectedSeconds={expectedSeconds} showRecords={false} className="rounded-lg" />
      ) : (
        <div className="relative min-h-[92px] rounded-lg border border-line bg-canvas/40 px-3.5 pt-1 pb-2.5 light:bg-panel">
          {done ? (
            <>
              <GroundedPrompt text={d.prompt} spans={d.spans} hot={hot} setHot={setHot} t={t} />
              <div className="mt-0.5 flex items-center gap-1.5 text-[11.5px] text-fg-3">
                {d.spans.length ? (
                  <>
                    <CircleCheck className="size-3.5 text-pass-2" />
                    Every extracted value was found in your words — invented values are rejected.
                  </>
                ) : (
                  "No value could be grounded in the request."
                )}
              </div>
            </>
          ) : (
            <p className="pt-2.5 text-[13px] leading-relaxed text-fg-3">
              Your words appear here. Every value the model extracts is highlighted where it was found — a value that is not in
              the request is rejected as invented.
            </p>
          )}
        </div>
      )}

      {/* the structured change request, typed in field by field */}
      <dl className="mt-3 overflow-hidden rounded-lg border border-line">
        {rows.map((r, i) => {
          const on = !!r.g && hot === r.g;
          const at = fieldAt(i);
          const n = done ? typed(r.value, at, t) : 0;
          const typing = done && n > 0 && n < r.value.length;
          const waiting = state === "running";
          return (
            <div
              key={r.label + i}
              onMouseEnter={() => r.g && done && setHot(r.g)}
              onMouseLeave={() => r.g && setHot(null)}
              className={cn(
                "grid h-[33px] grid-cols-[100px_minmax(0,1fr)] items-center gap-3 border-b border-line px-3.5 text-[13px] transition-colors duration-200 last:border-b-0",
                on ? "bg-accent-soft" : done && n > 0 && n < r.value.length ? "bg-tint/[.025]" : "",
              )}
            >
              <dt className={cn("text-fg-3 transition-colors", on && "text-accent-2")}>{r.label}</dt>
              <dd className={cn("min-w-0 truncate", r.muted ? "text-fg-3" : "text-fg", r.mono && "mono text-[12.5px]")} title={done ? r.value : undefined}>
                {done ? (
                  <>
                    <span className="sr-only">{r.value}</span>
                    <span aria-hidden>{r.value.slice(0, n)}</span>
                    {typing && <Caret />}
                  </>
                ) : waiting ? (
                  <span className="skeleton block h-2.5 rounded-full" style={{ width: `${[46, 30, 52, 38, 44][i]}%` }} />
                ) : (
                  <span className="text-fg-4">—</span>
                )}
              </dd>
            </div>
          );
        })}
      </dl>

      <div className="mt-3 min-h-6">
        {done ? (
          <motion.div initial={t === Infinity ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.35, delay: t === Infinity ? 0 : fieldAt(5) }}>
            <ProvenancePills prov={d.provenance} />
          </motion.div>
        ) : (
          <p className="text-[12px] leading-snug text-fg-3">The model only drafts: its JSON is schema-checked and grounded in your words before any rule looks at it.</p>
        )}
      </div>
    </div>
  );
}

/* ================================================================================================ 3 · QMS gate */
type Visual = "idle" | "pending" | "pass" | "fail" | "skip" | "checking";

function StepIcon({ v }: { v: Visual }) {
  const base = "relative z-[1] grid size-5 shrink-0 place-items-center rounded-full ring-1 transition-colors duration-200";
  if (v === "pass")
    return (
      <motion.span initial={{ scale: 0.6 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 520, damping: 28 }} className={cn(base, "bg-accent-soft text-accent-2 ring-accent/50")}>
        <Check className="size-3" strokeWidth={3} />
      </motion.span>
    );
  if (v === "fail")
    return (
      <motion.span
        initial={{ scale: 0.6 }}
        animate={{ scale: 1 }}
        transition={{ type: "spring", stiffness: 520, damping: 28 }}
        className={cn(base, "bg-fail-soft text-fail-2 ring-fail/60 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-fail)_12%,transparent)]")}
      >
        <X className="size-3" strokeWidth={3} />
      </motion.span>
    );
  if (v === "checking")
    return (
      <span className={cn(base, "bg-card text-accent ring-accent/60")}>
        <i className="size-1.5 animate-pulse-dot rounded-full bg-accent" />
      </span>
    );
  return (
    <span className={cn(base, "bg-card", v === "skip" ? "ring-line" : "ring-line-2")}>
      <i className={cn("size-1 rounded-full", v === "skip" ? "bg-fg-4/60" : "bg-fg-4")} />
    </span>
  );
}

/** the scope rows of the engine's check, locking one by one against the approved change order */
function ScopeLock({
  rows,
  co,
  t,
  lockAt,
  doneAt,
  dim,
}: {
  rows: ScopeRow[];
  co: string;
  t: number;
  lockAt: (j: number) => number;
  doneAt: number;
  /** the gate has not reached the scope step yet (the table is laid out, waiting) */
  dim?: boolean;
}) {
  const complete = t >= doneAt;
  const ok = rows.every((r) => r.status === "match");
  const live = t !== Infinity; // the wash only plays during a reveal, never on a stored decision
  return (
    <div
      className={cn(
        "mt-2 overflow-hidden rounded-lg border bg-canvas/40 transition-[border-color,box-shadow,opacity] duration-500 light:bg-panel",
        dim && "opacity-45",
        !complete ? "border-line" : ok ? "border-pass/40 shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-pass)_9%,transparent)]" : "border-fail/30",
      )}
    >
      <div className="grid grid-cols-[62px_minmax(0,1fr)_16px_minmax(0,1fr)] items-center gap-2 border-b border-line px-3 py-1 text-[10.5px] font-medium tracking-[.06em] text-fg-3 uppercase">
        <span />
        <span>Request</span>
        <span />
        <span className="mono truncate tracking-normal normal-case" title={`the scope approved in ${co}`}>
          {co}
        </span>
      </div>
      {rows.map((r, j) => {
        const locked = t >= lockAt(j);
        const bad = r.status === "mismatch";
        return (
          <div
            key={r.key}
            className={cn(
              "relative grid h-[22px] grid-cols-[62px_minmax(0,1fr)_16px_minmax(0,1fr)] items-center gap-2 px-3 text-[12px] transition-colors duration-300",
              locked && bad && "bg-fail-soft",
            )}
          >
            {locked && live && !bad && (
              <motion.span
                aria-hidden
                className="pointer-events-none absolute inset-0 origin-left bg-pass-soft"
                initial={{ scaleX: 0, opacity: 1 }}
                animate={{ scaleX: 1, opacity: 0 }}
                transition={{ scaleX: { duration: 0.22, ease: EASE }, opacity: { duration: 0.6, delay: 0.2, ease: EASE } }}
              />
            )}
            <span className="truncate text-fg-3">{r.label}</span>
            <span className={cn("truncate", locked && bad ? "font-medium text-fail-2" : "text-fg")} title={r.request}>
              {r.request}
            </span>
            <span className="grid place-items-center">
              {!locked ? (
                <i className="size-1 rounded-full bg-fg-4" />
              ) : bad ? (
                <motion.span initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 600, damping: 26 }}>
                  <X className="size-3.5 text-fail-2" strokeWidth={2.8} />
                </motion.span>
              ) : (
                <motion.span initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 600, damping: 26 }}>
                  <Lock className="size-3 text-pass-2" strokeWidth={2.6} />
                </motion.span>
              )}
            </span>
            <span className={cn("truncate", locked ? "text-fg-2" : "text-fg-3")} title={r.approved}>
              {r.approved}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/** what each rule checks, before any request */
const IDLE_GATE: GateStep[] = [
  { key: "intent", label: "Understood as a label change", status: "skip", detail: "ERP master data, symbol version or approved phrase" },
  { key: "co_ref", label: "References a change order", status: "skip", detail: "a CO-#### id written in the request" },
  { key: "register", label: "Listed in the QMS register", status: "skip", detail: "the id exists in the change-order register" },
  { key: "approved", label: "Change order is APPROVED", status: "skip", detail: "not DRAFT, not IN REVIEW" },
  { key: "scope", label: "Matches the approved scope", status: "skip", detail: "type, field, values, SKUs and markets equal the approval" },
];

/** reason without the "e.g. '...'" sentence when the same wording is offered as a button */
function reasonText(d: Decision) {
  if (!d.suggestion) return d.reason;
  return d.reason.replace(/\s*Reference the approved change order, e\.g\. '[^']+'\.?/, "").trim();
}

/** ``compact``: the scope table above already shows what did not match, so the reason is clamped shorter. */
function Verdict({
  d,
  compact,
  c2Status,
  onUseSuggestion,
  onGoC2,
  onOpenJson,
}: {
  d: Decision;
  compact?: boolean;
  c2Status?: string;
  onUseSuggestion: (t: string) => void;
  onGoC2: () => void;
  onOpenJson: () => void;
}) {
  const imp = d.impact;
  const cid = d.change_request?.change_id;
  return (
    <div className={cn("rounded-lg border px-4 py-3.5", d.accepted ? "border-pass/30 bg-pass-soft/40" : "border-line-2 bg-tint/[.02]")}>
      <div className="flex items-start gap-3">
        <motion.span initial={{ scale: 0.92, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.32, ease: EASE }}>
          <VerdictStamp accepted={d.accepted} />
        </motion.span>
        <motion.h3
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, ease: EASE, delay: 0.06 }}
          className="min-w-0 flex-1 pt-[5px] text-[14px] leading-snug font-semibold tracking-[-0.01em] text-fg"
        >
          {d.headline}
        </motion.h3>
      </div>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.4, delay: 0.14 }}>
        {d.accepted && imp ? (
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2.5">
            <div className="flex items-baseline gap-1.5">
              <CountUp value={imp.variant_count} className="text-[24px] leading-none font-semibold tracking-[-0.03em] text-fg" />
              <span className="text-[12.5px] text-fg-3">of {imp.total_variants} labels</span>
            </div>
            <div className="flex items-center gap-2.5 text-[12.5px]">
              {Object.entries(imp.by_market).map(([m, n]) => (
                <span key={m} className="tnum">
                  <span className="text-fg-3">{m}</span> <b className="font-semibold text-fg">{n}</b>
                </span>
              ))}
            </div>
            <span className="text-[12px] text-fg-3">
              {imp.artwork_change ? "artwork change" : "no artwork change"} · {imp.udi_di_change ? "new UDI-DI" : "UDI-DI unchanged"}
            </span>
          </div>
        ) : (
          <p className={cn("mt-2.5 text-[12.5px] leading-relaxed text-fg-2", compact ? "line-clamp-4" : "line-clamp-7")} title={d.reason}>
            {reasonText(d)}
          </p>
        )}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          {d.accepted ? (
            cid === "C2" ? (
              <Button size="sm" variant="secondary" trailing={<ArrowDown className="size-3.5" />} onClick={onGoC2}>
                {c2Status === "released" ? "C2 released · see the result" : c2Status === "implemented" ? "See the C2 result" : "Continue with C2"}
              </Button>
            ) : d.change_page ? (
              <Link href={d.change_page}>
                <Button size="sm" variant="secondary" trailing={<ArrowRight className="size-3.5" />}>
                  {cid} is implemented on {d.change_page === "/reg-watch" ? "Reg-Watch" : "Translation QA"}
                </Button>
              </Link>
            ) : (
              <span />
            )
          ) : d.suggestion ? (
            <button
              type="button"
              onClick={() => onUseSuggestion(d.suggestion!)}
              className="group inline-flex max-w-full min-w-0 cursor-pointer items-center gap-2 rounded-lg border border-accent-line bg-accent-soft px-2.5 py-1.5 text-left text-[12.5px] font-medium text-fg transition-[background-color,transform] duration-150 hover:bg-accent/20 active:scale-[.98]"
              title={d.suggestion}
            >
              <CornerDownLeft className="size-3.5 shrink-0 text-accent-2" />
              Use the approved wording
            </button>
          ) : (
            <span />
          )}
          <span className="flex items-center gap-2 text-[11.5px] text-fg-3">
            {d.accepted ? "stored as an accepted change request" : d.suggestion ? "in the ledger" : "refusal written to the ledger"}
            <button type="button" onClick={onOpenJson} className="mono tnum cursor-pointer rounded transition-colors hover:text-fg" title="Open the stored decision record">
              {fmtTime(d.ts)}
            </button>
          </span>
        </div>
      </motion.div>
    </div>
  );
}

export function GatePanel({
  d,
  state,
  t,
  plan,
  c2Status,
  onUseSuggestion,
  onGoC2,
  onOpenJson,
}: {
  d: Decision | null;
  state: "idle" | "running" | "failed" | "done";
  t: number;
  plan: RevealPlan;
  c2Status?: string;
  onUseSuggestion: (text: string) => void;
  onGoC2: () => void;
  onOpenJson: () => void;
}) {
  const done = state === "done" && !!d;
  const steps = done ? d.gate : IDLE_GATE;
  const sc = done ? d.scope_check : null;
  const showVerdict = done && t >= plan.verdictAt;

  const visual = (s: GateStep, k: number): Visual => {
    if (!done) return state === "running" ? "pending" : "idle";
    if (s.status === "skip") return t >= stepAt(plan.lastIdx) ? "skip" : "pending";
    if (t < stepAt(k)) return "pending";
    if (k === plan.scopeIdx && plan.rows && t < plan.scopeDoneAt) return "checking";
    return s.status;
  };

  return (
    <div className="flex min-w-0 flex-col">
      <ColumnHead n={3} title="QMS gate" lit={showVerdict} aside="decided by rules, not by the model" />
      <ol className="relative">
        {steps.map((s, k) => {
          const v = visual(s, k);
          const next = steps[k + 1];
          const nv = next ? visual(next, k + 1) : null;
          // the scope table is laid out from the first frame of the reveal (dimmed until its step is checked; rows lock
          // in place), and the reason line of the step that will fail is reserved: the card never grows mid-reveal
          const open = k === plan.scopeIdx && done && !!sc?.reached && plan.rows > 0;
          // a failed scope step needs no detail line: its table marks the row that did not match
          const willFail = done && k === plan.failIdx && !open;
          const twoLine = !done || willFail;
          return (
            <li key={s.key} className={cn("relative flex gap-3", k < steps.length - 1 && (twoLine || open ? "pb-3" : "pb-[11px]"))}>
              {next && (
                <span
                  aria-hidden
                  className={cn(
                    "absolute top-5 bottom-0 left-[9.5px] w-px transition-colors duration-300",
                    nv === "pass" || nv === "checking" ? "bg-accent/50" : nv === "fail" ? "bg-fail/55" : "bg-line-2",
                    nv === "skip" && "bg-[repeating-linear-gradient(180deg,var(--color-line-3)_0_3px,transparent_3px_6px)]",
                  )}
                />
              )}
              <StepIcon v={v} />
              <div className="min-w-0 flex-1">
                <div className={cn("flex min-w-0 items-center gap-2", twoLine || v === "fail" ? "" : "justify-between")}>
                  <span
                    className={cn(
                      "shrink-0 text-[13px] leading-5 font-medium transition-colors duration-200",
                      v === "pass" || v === "fail" || v === "checking" ? "text-fg" : v === "skip" ? "text-fg-3" : v === "idle" ? "text-fg-2" : "text-fg-3",
                    )}
                  >
                    {s.label}
                  </span>
                  {v === "fail" && (
                    <span className="rounded-[4px] bg-fail-soft px-1.5 text-[10.5px] leading-[17px] font-semibold tracking-[.06em] text-fail-2 uppercase">stopped here</span>
                  )}
                  {!twoLine && (
                    <span className={cn("min-w-0 truncate text-right text-[12px]", v === "pass" || v === "checking" ? "text-fg-2" : "text-fg-4")} title={s.detail}>
                      {v === "pending" ? "" : v === "skip" ? "not reached" : open ? "" : s.detail}
                    </span>
                  )}
                </div>
                {twoLine && (
                  <div
                    className={cn(
                      "text-[12px] leading-[17px] transition-opacity duration-200",
                      willFail ? "line-clamp-2 text-fail-2" : "truncate text-fg-3",
                      willFail && v !== "fail" && "opacity-0",
                    )}
                    title={s.detail}
                  >
                    {s.detail}
                  </div>
                )}
                {open && sc && <ScopeLock rows={scopeRows(sc)} co={sc.change_order} t={t} lockAt={plan.lockAt} doneAt={plan.scopeDoneAt} dim={v === "pending"} />}
              </div>
            </li>
          );
        })}
      </ol>

      {/* one grid cell: an inert, invisible copy of the verdict reserves its final height from the first frame of the
          reveal, so the placeholder stretches to it and the verdict lands in place (nothing below moves) */}
      <div className="mt-4 grid *:col-start-1 *:row-start-1">
        {done && d && (
          <div aria-hidden inert className="invisible">
            <Verdict d={d} compact={plan.rows > 0} c2Status={c2Status} onUseSuggestion={onUseSuggestion} onGoC2={onGoC2} onOpenJson={onOpenJson} />
          </div>
        )}
        <AnimatePresence mode="wait" initial={false}>
          {showVerdict && d ? (
            <motion.div key={`v-${d.id}`} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE }}>
              <Verdict d={d} compact={plan.rows > 0} c2Status={c2Status} onUseSuggestion={onUseSuggestion} onGoC2={onGoC2} onOpenJson={onOpenJson} />
            </motion.div>
          ) : (
            <motion.div
              key="slot"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: 0.1 } }}
              className="grid min-h-[92px] place-items-center rounded-lg border border-dashed border-line-2 px-4 py-4 text-center text-[12.5px] leading-snug text-fg-3"
            >
              {state === "running" || done ? (
                <span className="inline-flex items-center gap-2">
                  <i className="size-1.5 animate-pulse-dot rounded-full bg-accent text-accent" />
                  {done ? "Checking against the QMS register" : "Waiting for the change request"}
                </span>
              ) : (
                <span>
                  <b className="font-semibold text-pass-2">ACCEPTED</b> only for an APPROVED change order whose scope matches exactly; anything else is{" "}
                  <b className="font-semibold text-fail-2">REFUSED</b> with the reason.
                </span>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

/** Pill for the decision log / pinned requests (re-exported for c2.tsx). */
export function DecisionPill({ accepted }: { accepted: boolean }) {
  return <Pill tone={accepted ? "pass" : "fail"}>{accepted ? "ACCEPTED" : "REFUSED"}</Pill>;
}

/** memoised plan for a decision */
export function useRevealPlan(d: Decision | null) {
  return useMemo(() => revealPlan(d), [d]);
}
