"use client";

import { motion } from "motion/react";
import { Anchor, Bot, Cpu, Signature } from "lucide-react";
import { actorText, tidyLedgerText } from "@/lib/text";
import { cn } from "@/lib/utils";
import type { ChainBlock, Problem, StageBlock } from "./types";

/** Fixed geometry so blocks, prev-hash connectors and anchor stems line up in every chain. */
export const BLOCK_W = 152;
export const LINK_W = 40;
export const BLOCK_H = 112;
export const STEM_H = 30;

export type BlockTone = "ok" | "bad" | "downstream" | "rewritten" | "pending";
export type LinkState = "ok" | "broken" | "downstream" | "pending" | "ghost";
export type AnchorMark = "ok" | "bad" | "ghost" | null;
/**
 * Entrance of one chain element (the signature: blocks link left to right as they enter).
 * "wait" = not linked yet (hidden) · "go" = linking in (CSS transitions) · undefined = static, no entrance.
 */
export type Enter = "wait" | "go" | undefined;

const ACTOR_LABEL: Record<string, string> = { agent: "Agent", human: "Human e-signature (simulated)", system: "System" };

export function ActorIcon({ type, className }: { type?: string | null; className?: string }) {
  const I = type === "human" ? Signature : type === "system" ? Cpu : Bot;
  return <I className={className} strokeWidth={1.8} aria-label={ACTOR_LABEL[type ?? ""] ?? "Actor"} />;
}

export function hex(h?: string | null, n = 8) {
  return h ? h.slice(0, n) : "—";
}

/** Records whose block line is their ledger summary, so the chain uses the words of the ledger table and the cockpit
 *  ("C1: 15 affected labels · EU 15", "C1: 15 labels in 8.8 s", "C1: 15 redlines — changes: …") rather than the API's
 *  short subject ("C1 · 15 variants"). */
const SUMMARY_LINE = new Set(["impact_assessed", "change_implemented", "redline"]);

/**
 * What a record is about, in the ledger table's words: the signer of an e-signature, the variant of a compile or a
 * verify, the summary of an impact, redline or implementation record, otherwise the API's subject. ``short`` keeps only
 * the first part of a summary (before " · " or " — "), so it fits on a block: "C1: 15 affected labels"; the block's
 * tooltip and the record inspector show the whole line.
 */
export function blockCaption(b: ChainBlock | StageBlock, short = false): string {
  if (b.actor_type === "human") return b.actor_short;
  if (b.event === "compile" || b.event === "verify") return b.subject.replace(/\s+v\d+$/, "");
  if (b.event && SUMMARY_LINE.has(b.event) && b.summary) {
    const s = tidyLedgerText(b.summary);
    return short ? s.split(/ · | — /)[0] : s;
  }
  return b.subject;
}

/** Short label of an engine problem, for a block's footer. */
export function issueLabel(p: Problem): string {
  const s = p.issue.toLowerCase();
  if (p.kind === "hash") return "content ≠ hash";
  if (p.kind === "link") return s.includes("cannot be confirmed") ? "link unconfirmed" : "prev_hash ≠ link";
  if (p.kind === "sequence") return "seq ≠ position";
  if (p.kind === "malformed") return "unreadable";
  if (s.includes("no anchor")) return "no anchor";
  if (s.includes("missing")) return "anchor dangling";
  if (s.includes("differs")) return "≠ anchor";
  return "anchor problem";
}

/** Problems of a real ledger block, derived from its per-record checks (same rules as verify_chain). */
export function realIssues(b: ChainBlock): Problem[] {
  const out: Problem[] = [];
  if (b.malformed) return [{ index: b.index, issue: b.malformed, kind: "malformed" }];
  if (!b.seq_ok) out.push({ index: b.index, issue: `sequence number ${b.seq} != ${b.index}`, kind: "sequence" });
  if (!b.link_ok) out.push({ index: b.index, issue: "prev_hash does not match previous record hash", kind: "link" });
  if (!b.hash_ok) out.push({ index: b.index, issue: "record content does not match its hash (tampered)", kind: "hash" });
  if (b.anchor === "mismatch") out.push({ index: b.index, issue: "record differs from its anchor", kind: "anchor" });
  if (b.anchor === "unanchored") out.push({ index: b.index, issue: `${b.event} record has no anchor`, kind: "anchor" });
  return out;
}

export function anchorMark(b: ChainBlock, issues: Problem[]): AnchorMark {
  if (b.anchor === "ok") return issues.some((p) => p.kind === "anchor") ? "bad" : "ok";
  if (b.anchor === "mismatch") return "bad";
  if (b.anchor === "unanchored") return "ghost";
  return null;
}

/* ------------------------------------------------------------------------------------------- block */
const TONE: Record<BlockTone, string> = {
  ok: "bg-tint/[.03] ring-line-2",
  pending: "bg-tint/[.02] ring-line-2",
  bad: cn(
    "bg-fail-soft ring-fail/70",
    "shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-fail)_10%,transparent),0_12px_32px_-14px_color-mix(in_srgb,var(--color-fail)_55%,transparent)]",
    "light:shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-fail)_12%,transparent)]",
  ),
  downstream: "bg-tint/[.015] ring-fail/30 opacity-55",
  rewritten: "bg-warn-soft ring-warn/55",
};

/** One ledger record as a block: seq + actor glyph, event (mono), who/what, short hash + time. */
export function BlockCard({
  b,
  tone = "ok",
  head,
  selected,
  flash,
  interactive = true,
  issues,
  hashWas,
  onClick,
  className,
  width = BLOCK_W,
  compact,
}: {
  b: ChainBlock | StageBlock;
  tone?: BlockTone;
  head?: boolean;
  selected?: boolean;
  /** brief cyan ring while the verification sweep passes */
  flash?: boolean;
  interactive?: boolean;
  issues?: Problem[];
  /** stored hash before the attack (tamper stage): shown struck through when the hash was recomputed */
  hashWas?: string | null;
  onClick?: () => void;
  className?: string;
  width?: number;
  /** narrow block (tamper stage): no time in the footer */
  compact?: boolean;
}) {
  const human = b.actor_type === "human";
  const who = blockCaption(b, true);
  const version = (b.event === "compile" || b.event === "verify") && /\sv\d+$/.test(b.subject) ? b.subject.split(" ").pop() : null;
  const bad = tone === "bad";
  const changedHash = hashWas && b.hash && hashWas !== b.hash;
  const title = [`#${b.seq} ${b.event} · ${actorText(b.actor)}`, tidyLedgerText(b.summary), ...(issues ?? []).map((p) => `✕ ${p.issue}`)]
    .filter(Boolean)
    .join("\n");
  const cls = cn(
    "group/block relative flex shrink-0 flex-col overflow-hidden rounded-[11px] text-left ring-1 ring-inset",
    "transition-[translate,scale,box-shadow,background-color,opacity] duration-300 ease-[cubic-bezier(.22,1,.36,1)]",
    TONE[tone],
    b.anchored_event && tone === "ok" && "bg-tint/[.045] ring-line-3",
    interactive &&
      "cursor-pointer hover:-translate-y-0.5 hover:bg-tint/[.055] hover:ring-line-3 active:translate-y-0 active:scale-[.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
    head &&
      tone === "ok" &&
      "ring-accent-line shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-accent)_18%,transparent),0_10px_30px_-12px_color-mix(in_srgb,var(--color-accent)_50%,transparent)] light:shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_12%,transparent)]",
    selected && "ring-2 ring-accent",
    flash && "ring-accent shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_16%,transparent)]",
    className,
  );
  const style = { width, height: BLOCK_H };
  const inner = (
    <>
      <span className="flex items-center justify-between px-3 pt-2.5">
        <span className={cn("mono tnum text-[11.5px]", bad ? "text-fail-2" : "text-fg-3")}>#{b.seq ?? "?"}</span>
        <span className={cn("flex items-center gap-1.5 [&_svg]:size-3.5", bad ? "text-fail-2" : human ? "text-fg-2" : "text-fg-3")}>
          {b.anchored_event && <Anchor strokeWidth={1.8} aria-label="Anchored event" />}
          <ActorIcon type={b.actor_type} />
        </span>
      </span>
      <span className="flex items-baseline justify-between gap-2 px-3 pt-1.5">
        <span className={cn("mono truncate text-[13px] font-medium", bad ? "text-fail-2" : "text-fg")}>{b.malformed ? "unreadable" : b.event}</span>
        {b.verdict ? (
          <span
            className={cn(
              "shrink-0 text-[10.5px] font-semibold tracking-[.04em]",
              b.verdict === "PASS" ? "text-pass-2" : b.verdict === "FAIL" ? "text-fail-2" : "text-warn-2",
            )}
          >
            {b.verdict}
          </span>
        ) : version ? (
          <span className="mono shrink-0 text-[11px] text-fg-3">{version}</span>
        ) : null}
      </span>
      <span className={cn("truncate px-3 pt-0.5 text-[12px]", human ? "font-medium text-fg" : "text-fg-2")}>{who || "—"}</span>
      <span className={cn("mt-auto flex h-7.5 items-center justify-between gap-2 border-t px-3", bad ? "border-fail/25" : "border-line")}>
        {bad && issues && issues.length > 0 ? (
          <span className="truncate text-[11px] font-medium text-fail-2">✕ {issueLabel(issues[0])}</span>
        ) : changedHash ? (
          <span className="mono flex min-w-0 items-center gap-1 text-[11px]">
            <span className="text-fg-3 line-through decoration-fg-3/70">{hex(hashWas, 4)}</span>
            <span className={tone === "rewritten" ? "text-warn-2" : "text-fail-2"}>{hex(b.hash, 6)}</span>
          </span>
        ) : (
          <span className="mono text-[11px] text-fg-3">{hex(b.hash)}</span>
        )}
        {!compact && !(bad && issues && issues.length > 0) && (
          <span className="mono tnum shrink-0 text-[10.5px] text-fg-3">{b.ts ? b.ts.slice(11, 19) : ""}</span>
        )}
      </span>
    </>
  );
  return interactive ? (
    <button type="button" onClick={onClick} title={title} aria-label={`Inspect record ${b.seq} (${b.event})`} className={cls} style={style}>
      {inner}
    </button>
  ) : (
    <div title={title} className={cls} style={style}>
      {inner}
    </div>
  );
}

/** Wrapper that makes a block (or any chain column) enter: fade + slide in from the left once it is linked. */
export function EnterBox({ enter, children, className }: { enter?: Enter; children: React.ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "relative flex shrink-0 flex-col",
        enter && "transition-[opacity,translate] delay-[90ms] duration-[440ms] ease-[cubic-bezier(.22,1,.36,1)]",
        enter === "wait" && "-translate-x-3 opacity-0",
        enter === "go" && "translate-x-0 opacity-100",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** One-shot red ring that expands and fades around a block when the verifier flags it. */
export function PulseRing({ tone = "fail" }: { tone?: "fail" | "accent" }) {
  return (
    <motion.span
      aria-hidden
      className={cn(
        "pointer-events-none absolute -inset-[3px] z-[1] rounded-[13px] ring-2",
        tone === "fail" ? "ring-fail" : "ring-accent",
      )}
      initial={{ opacity: 0.9, scale: 0.98 }}
      animate={{ opacity: 0, scale: 1.12 }}
      transition={{ duration: 0.75, ease: [0.22, 1, 0.36, 1] }}
    />
  );
}

/* ------------------------------------------------------------------------------------------- link */
/**
 * The prev-hash connector between two blocks: the first hex digits of the hash they share. On entrance the line draws
 * from the left and the hash chip pops in; ``snap`` shakes the chip once when the link breaks (tamper sweep).
 */
export function LinkConnector({
  state,
  label,
  title,
  width = LINK_W,
  flash,
  enter,
  snap,
  spark,
}: {
  state: LinkState;
  label: string;
  title?: string;
  width?: number;
  flash?: boolean;
  enter?: Enter;
  snap?: boolean;
  /** with ``enter``: a one-shot cyan burst around the hash chip the moment the link connects */
  spark?: boolean;
}) {
  const breaking = snap && (state === "broken" || state === "downstream");
  return (
    <span className="relative flex shrink-0 items-center justify-center" style={{ width, height: BLOCK_H }} title={title}>
      {spark && enter === "go" && state === "ok" && (
        <motion.span
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-1/2 h-5 w-9 -translate-x-1/2 -translate-y-1/2 rounded-[7px] ring-2 ring-accent"
          initial={{ opacity: 0, scale: 0.7 }}
          animate={{ opacity: [0, 0.9, 0], scale: [0.7, 1.15, 1.55] }}
          transition={{ duration: 0.6, delay: 0.16, ease: [0.22, 1, 0.36, 1], times: [0, 0.3, 1] }}
        />
      )}
      {state === "broken" ? (
        <>
          <motion.span
            initial={snap ? { width: "50%" } : false}
            animate={{ width: "30%" }}
            transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            className="absolute top-1/2 left-0 h-[1.5px] -translate-y-1/2 rounded-full bg-fail/80"
          />
          <motion.span
            initial={snap ? { width: "50%" } : false}
            animate={{ width: "30%" }}
            transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            className="absolute top-1/2 right-0 h-[1.5px] -translate-y-1/2 rounded-full bg-fail/80"
          />
        </>
      ) : (
        <span
          className={cn(
            "absolute inset-x-0 top-1/2 origin-left -translate-y-1/2",
            enter && "transition-[scale,opacity] duration-300 ease-out",
            enter === "wait" && "scale-x-0 opacity-0",
            enter === "go" && "scale-x-100 opacity-100",
            state === "ok" &&
              "h-[1.5px] bg-[linear-gradient(90deg,color-mix(in_srgb,var(--color-accent)_75%,transparent),color-mix(in_srgb,var(--color-accent)_40%,transparent))]",
            state === "pending" && "h-px bg-line-3",
            state === "downstream" && "h-0 border-t-[1.5px] border-dashed border-fail/45",
            state === "ghost" && "h-0 border-t border-dashed border-accent/40",
          )}
        />
      )}
      <motion.span
        key={breaking ? `snap-${state}` : "chip"}
        initial={breaking ? { x: 0 } : false}
        animate={breaking ? { x: [0, -3, 3, -2, 1, 0] } : { x: 0 }}
        transition={{ duration: 0.38, ease: "easeOut" }}
        className={cn(
          "mono relative rounded-[5px] px-1 text-[10px] leading-4 ring-1",
          enter
            ? "[transition:opacity_.28s_ease-out_.14s,scale_.32s_cubic-bezier(.22,1,.36,1)_.14s,background-color_.3s,color_.3s,box-shadow_.3s]"
            : "transition-[background-color,color,box-shadow] duration-300",
          enter === "wait" && "scale-75 opacity-0",
          enter === "go" && "scale-100 opacity-100",
          state === "ok" && "bg-panel text-accent-2 ring-accent-line",
          state === "ok" &&
            flash &&
            "bg-accent-soft text-fg ring-accent shadow-[0_0_12px_color-mix(in_srgb,var(--color-accent)_60%,transparent)] light:shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_18%,transparent)]",
          state === "pending" && "bg-panel text-fg-3 ring-line-2",
          state === "broken" && "bg-fail-soft text-fail-2 ring-fail/60",
          state === "downstream" && "bg-panel text-fail-2/80 ring-fail/35",
          state === "ghost" && "bg-panel text-accent-2/80 ring-accent/30",
        )}
      >
        {state === "broken" ? `≠ ${label}` : label}
      </motion.span>
    </span>
  );
}

/* ------------------------------------------------------------------------------------------- anchor */
/** Under a block: a dashed stem down to the anchor-file rail and a diamond where the record is anchored. */
export function AnchorStem({ mark, width = BLOCK_W, label, enter }: { mark: AnchorMark; width?: number; label?: string; enter?: Enter }) {
  return (
    <span className="relative block shrink-0" style={{ width, height: STEM_H }} title={label}>
      {mark && (
        <>
          <span
            className={cn(
              "absolute top-0 left-1/2 h-[calc(100%-4px)] origin-top -translate-x-1/2 border-l border-dashed",
              mark === "ok" ? "border-accent/50" : "border-fail/60",
              enter && "transition-[scale] delay-[260ms] duration-300 ease-out",
              enter === "wait" && "scale-y-0",
              enter === "go" && "scale-y-100",
            )}
          />
          <span
            className={cn(
              "absolute bottom-0 left-1/2 size-2.25 -translate-x-1/2 translate-y-1/2 rotate-45 rounded-[2px] ring-1",
              "transition-[scale,opacity,background-color,box-shadow] duration-300",
              enter === "wait" && "scale-0 opacity-0",
              enter === "go" && "scale-100 opacity-100 delay-[480ms]",
              mark === "ok" &&
                "bg-accent ring-accent shadow-[0_0_10px_color-mix(in_srgb,var(--color-accent)_70%,transparent)] light:shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_16%,transparent)]",
              mark === "bad" &&
                "bg-fail ring-fail shadow-[0_0_10px_color-mix(in_srgb,var(--color-fail)_70%,transparent)] light:shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-fail)_16%,transparent)]",
              mark === "ghost" && "bg-panel ring-fail/80",
            )}
          />
        </>
      )}
    </span>
  );
}

