"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  Anchor,
  Calculator,
  CopyPlus,
  Crosshair,
  FileLock,
  FlaskConical,
  Hash,
  LinkHorizontal,
  ListOrdered,
  OctagonX,
  PenLine,
  Play,
  Plus,
  Repeat,
  RotateCcw,
  Scissors,
  ShieldCheck,
  ShieldX,
  Trash,
  TriangleExclamationPoint,
} from "lucide-react";
import { forwardRef, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, apiPost } from "@/lib/api";
import { actorText, tidyLedgerText } from "@/lib/text";
import { cn, fmtInt, shortHash } from "@/lib/utils";
import {
  AnchorStem,
  BLOCK_H,
  BlockCard,
  LinkConnector,
  PulseRing,
  STEM_H,
  type AnchorMark,
  type BlockTone,
  type LinkState,
  anchorMark,
  hex,
} from "./parts";
import type { AttackId, ChainBlock, Integrity, StageBlock, TamperOptions, TamperResult } from "./types";

const SL = 32; // stage link width
const CAP = 72; // the "N earlier" cap + gap
const SW_MIN = 116;
const SW_MAX = 136;
const ATTACK_MS = 950; // phase 1: the attacker edits the copy
const TOUCH_MS = 110; // ... one changed record after another (re-chaining)
const SWEEP_MS = 150; // phase 2: the verifier checks one record per step
const EASE = [0.22, 1, 0.36, 1] as const;

const ATTACK_ICON: Record<AttackId, React.ElementType> = {
  edit: PenLine,
  edit_rehash: Calculator,
  delete: Trash,
  forge_rechain: Repeat,
  truncate: Scissors,
  append_forged: Plus,
};
const ATTACK_SHORT: Record<AttackId, string> = {
  edit: "Edit",
  edit_rehash: "Edit + re-hash",
  delete: "Delete",
  forge_rechain: "Forge + re-chain",
  truncate: "Truncate",
  append_forged: "Append forged",
};
const MECH: Record<string, string> = {
  hash: "content hash",
  link: "prev_hash link",
  sequence: "sequence numbers",
  anchor: "anchor file",
  malformed: "JSON parsing",
  other: "verifier",
};

type Phase = "idle" | "attack" | "sweep" | "done";

/** Records the stage shows before a run: the same window the API returns (>= 2 before the target, 7 in all). */
function previewWindow(recs: ChainBlock[], seq: number | null, attack: AttackId): ChainBlock[] {
  const n = recs.length;
  if (n === 0) return [];
  if (attack === "append_forged") return recs.slice(Math.max(0, n - 6));
  let i = n - 1;
  if (attack === "truncate") {
    for (let k = n - 1; k >= 0; k--)
      if (recs[k].anchored_event) {
        i = k;
        break;
      }
  } else {
    const f = recs.findIndex((r) => r.seq === seq);
    if (f >= 0) i = f;
  }
  const after = Math.min(4, n - 1 - i);
  const lo = Math.max(0, i - Math.max(2, 6 - after));
  return recs.slice(lo, i + after + 1);
}

function asStage(b: ChainBlock): StageBlock {
  return { ...b, key: `r${b.index}`, changed: null, old_hash: null, recomputed: b.hash, issues: [] };
}

/* ---------------------------------------------------------------------------------------- the bench */
export const TamperBench = forwardRef<
  HTMLDivElement,
  {
    options?: TamperOptions;
    records: ChainBlock[];
    integrity: Integrity;
    seq: number | null;
    setSeq: (s: number) => void;
    attack: AttackId;
    setAttack: (a: AttackId) => void;
    /** bump to run the current selection (header action) */
    runSignal: number;
    /** called when a run starts (the page scrolls the whole bench into view) */
    onStart?: () => void;
  }
>(function TamperBench({ options, records, integrity, seq, setSeq, attack, setAttack, runSignal, onStart }, ref) {
  const reduce = useReducedMotion();
  const [result, setResult] = useState<TamperResult | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [revealed, setRevealed] = useState(0);
  const [touched, setTouched] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const [stageW, setStageW] = useState(0);

  const meta = options?.attacks.find((a) => a.id === attack);
  const needsTarget = meta?.needs_target ?? true;
  const targets = useMemo(() => {
    const list = options?.targets ?? [];
    if (seq == null || list.some((t) => t.seq === seq)) return list;
    const r = records.find((x) => x.seq === seq);
    if (!r) return list;
    const picked = {
      seq,
      event: r.event ?? "record",
      kind: "picked in the inspector",
      actor: r.actor_short,
      subject: r.subject,
      summary: r.summary,
      anchored_event: r.anchored_event,
    };
    return [picked, ...list];
  }, [options, seq, records]);

  // a new selection discards the previous result
  useEffect(() => {
    setResult(null);
    setPhase("idle");
    setRevealed(0);
    setTouched(0);
    setErr(null);
  }, [seq, attack]);

  const run = async () => {
    setBusy(true);
    setErr(null);
    onStart?.();
    try {
      const r = await apiPost<TamperResult>("/api/audit-trail/tamper", { seq: needsTarget ? seq : null, attack });
      setResult(r);
      setRevealed(0);
      setTouched(0);
      setPhase(reduce ? "done" : "attack");
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e);
      setErr(msg);
      setResult(null);
      setPhase("idle");
    } finally {
      setBusy(false);
    }
  };

  // header action: run the current selection
  const lastSignal = useRef(runSignal);
  useEffect(() => {
    if (runSignal !== lastSignal.current && options) {
      lastSignal.current = runSignal;
      void run();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runSignal, options]);

  // ---- the blocks on the stage ----------------------------------------------------------------------------------
  const live = !!result && phase !== "idle";
  const blocks: StageBlock[] = useMemo(
    () => (result && phase !== "idle" ? result.window.after : previewWindow(records, seq, attack).map(asStage)),
    [result, phase, records, seq, attack],
  );
  const dangling = result && live ? result.dangling_anchors : [];
  const total = result ? result.window.after.length + result.dangling_anchors.length : 0;
  const changedOrder = useMemo(() => {
    const m = new Map<string, number>();
    (result?.window.after ?? []).filter((b) => b.changed).forEach((b, i) => m.set(b.key, i));
    return m;
  }, [result]);

  // choreography: attack (the edit lands, re-chained records one after another) -> verification sweep (one record
  // per SWEEP_MS: the edited block turns red, later links break one after another) -> verdict. Reduced motion: done.
  useEffect(() => {
    if (!result) return;
    if (reduce) {
      setTouched(changedOrder.size);
      setRevealed(total);
      setPhase("done");
      return;
    }
    if (phase === "attack") {
      if (touched < changedOrder.size) {
        const t = setTimeout(() => setTouched((x) => x + 1), touched === 0 ? 160 : TOUCH_MS);
        return () => clearTimeout(t);
      }
      const t = setTimeout(() => setPhase("sweep"), Math.max(420, ATTACK_MS - 160 - TOUCH_MS * Math.max(0, changedOrder.size - 1)));
      return () => clearTimeout(t);
    }
    if (phase === "sweep") {
      if (revealed >= total) {
        const t = setTimeout(() => setPhase("done"), 300);
        return () => clearTimeout(t);
      }
      const t = setTimeout(() => setRevealed((r) => r + 1), revealed === 0 ? 100 : SWEEP_MS);
      return () => clearTimeout(t);
    }
  }, [result, phase, revealed, touched, total, reduce, changedOrder]);

  // fit the stage to its width (7 blocks at 1536 px); narrower screens scroll the stage horizontally
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setStageW(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const hiddenBefore = live ? result!.window.hidden_before : Math.max(0, blocks[0]?.index ?? 0);
  const hiddenAfter = live ? result!.window.hidden_after_after : Math.max(0, records.length - 1 - (blocks[blocks.length - 1]?.index ?? 0));
  const laterW = hiddenAfter > 0 ? SL + CAP - 8 : 0;
  const slots = Math.max(
    7,
    result ? Math.max(result.window.before.length, result.window.after.length + result.dangling_anchors.length) : blocks.length,
  );
  const SW = stageW ? Math.max(SW_MIN, Math.min(SW_MAX, Math.floor((stageW - 40 - CAP - 8 - laterW) / slots) - SL)) : 128;
  const STEP = SW + SL;

  // keep the interesting block in view when the stage scrolls (narrow screens)
  const focusKey = result?.target ? `r${result.target.index}` : `r${records.find((r) => r.seq === seq)?.index ?? records.length - 1}`;
  useEffect(() => {
    const el = stageRef.current;
    if (!el || el.scrollWidth <= el.clientWidth + 2) return;
    const k = Math.max(0, blocks.findIndex((b) => b.key === focusKey));
    el.scrollTo({ left: CAP + k * STEP - (el.clientWidth - SW) / 2, behavior: "smooth" });
  }, [focusKey, blocks, STEP, SW]);

  const chainBroken = !!result && !result.chain_only.ok;
  const firstBad = result?.first_bad_index ?? null;
  const settled = (k: number) => phase === "done" || (phase === "sweep" && k < revealed);

  const toneOf = (b: StageBlock, k: number): BlockTone => {
    if (!live) return "ok";
    const edited = !!b.changed && (phase !== "attack" || (changedOrder.get(b.key) ?? 99) < touched);
    if (!settled(k)) return edited ? "rewritten" : "ok";
    if (b.issues.length) return "bad";
    if (b.changed) return "rewritten";
    if (chainBroken && firstBad != null && b.index > firstBad) return "downstream";
    return "ok";
  };
  const linkOf = (b: StageBlock, k: number): LinkState => {
    if (!live || !settled(k)) return "ok";
    if (b.issues.some((p) => p.kind === "link" || p.kind === "sequence")) return "broken";
    if (chainBroken && firstBad != null && b.index > firstBad) return "downstream";
    return "ok";
  };
  const anchorOf = (b: StageBlock, k: number): AnchorMark => {
    if (!live || !settled(k)) return b.anchor === "ok" || b.anchor === "mismatch" ? "ok" : null;
    return anchorMark(b, b.issues);
  };

  // where the "what the attacker did" tag goes (and the target marker before a run)
  const tag = (() => {
    if (!live || !result) {
      if (!needsTarget || seq == null) return null;
      const k = blocks.findIndex((b) => b.seq === seq);
      const kind = targets.find((t) => t.seq === seq)?.kind;
      return k < 0 ? null : { k, at: "block" as const, text: kind ? `target · ${kind}` : `target #${seq}`, icon: Crosshair, tone: "target" as const };
    }
    const a = result.attack.id;
    if (a === "delete" && result.target) {
      const k = blocks.findIndex((b) => Number(b.key.slice(1)) > (result.target?.index ?? 0));
      return { k: k < 0 ? blocks.length : k, at: "link" as const, text: `#${result.target.seq} deleted`, icon: Trash, tone: "attack" as const };
    }
    if (a === "truncate") return { k: blocks.length, at: "end" as const, text: tidyLedgerText(result.change.split(" (")[0]), icon: Scissors, tone: "attack" as const };
    if (a === "append_forged")
      return { k: blocks.length - 1, at: "block" as const, text: "forged QA approval appended", icon: CopyPlus, tone: "attack" as const };
    const k = blocks.findIndex((b) => b.key === `r${result.target?.index}`);
    const short = result.edit ? `${result.edit.field.split(".").pop()} → ${result.edit.new}` : result.change;
    return {
      k,
      at: "block" as const,
      text: a === "edit" ? short : `${short} · re-hashed`,
      icon: a === "forge_rechain" ? Repeat : PenLine,
      tone: "attack" as const,
    };
  })();
  const tagRevealed = (k: number) => settled(k);

  const beamK = phase === "sweep" ? Math.min(revealed, blocks.length + dangling.length - 1) : null;
  const running = live && phase !== "done";
  const skip = () => {
    if (!running) return;
    setTouched(changedOrder.size);
    setRevealed(total);
    setPhase("done");
  };

  return (
    <div ref={ref} className="card scroll-mt-20 overflow-hidden">
      {/* ---------------------------------------------------------------- setup */}
      <div className="px-5 pt-4 pb-4">
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="flex min-w-0 items-start gap-3">
            <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-accent-2 ring-1 ring-line [&_svg]:size-4">
              <FlaskConical strokeWidth={1.8} />
            </span>
            <div className="min-w-0">
              <h3 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">What if someone edits the audit trail?</h3>
              <p className="mt-0.5 text-[13px] leading-snug text-fg-3">
                The attack runs on an in-memory copy, which is then verified exactly like the file. The ledger file is only read.
              </p>
            </div>
          </div>
          <Button
            variant="primary"
            icon={result && phase === "done" ? <RotateCcw className="size-4" /> : <Play className="size-4" />}
            loading={busy}
            disabled={!options || (needsTarget && seq == null) || running}
            onClick={run}
          >
            {result && phase === "done" ? "Run again" : running ? "Checking the copy…" : "Run on a copy"}
          </Button>
        </div>

        <div className="mt-3.5 grid grid-cols-[60px_minmax(0,1fr)] items-center gap-x-4 gap-y-2.5">
          <span className="label-xs">Record</span>
          <div className="flex min-w-0 flex-wrap gap-2" role="radiogroup" aria-label="Record to tamper with">
            {!options ? (
              <Skeleton className="h-9 w-[520px] max-w-full rounded-[10px]" />
            ) : (
              targets.map((t) => {
                const on = needsTarget && t.seq === seq;
                return (
                  <button
                    key={t.seq}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    disabled={!needsTarget || running}
                    onClick={() => setSeq(t.seq)}
                    title={`${t.kind} · ${tidyLedgerText(t.summary)}`}
                    className={cn(
                      "flex h-9 min-w-0 cursor-pointer items-center gap-2 rounded-[10px] border px-3 text-left transition-[background-color,border-color,box-shadow,scale] duration-150",
                      "enabled:active:scale-[.98] disabled:cursor-not-allowed disabled:opacity-40",
                      on
                        ? "border-accent-line bg-accent-soft shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_10%,transparent)]"
                        : "border-line-2 bg-tint/[.02] hover:border-line-3 hover:bg-tint/[.04]",
                    )}
                  >
                    <span className={cn("mono tnum text-[12.5px]", on ? "text-accent-2" : "text-fg-3")}>#{t.seq}</span>
                    <span className="mono text-[13px] font-medium text-fg">{t.event}</span>
                    <span className="truncate text-[13px] text-fg-2">· {actorText(t.actor)}</span>
                  </button>
                );
              })
            )}
            {options && !needsTarget && (
              <span className="self-center text-[12.5px] text-fg-3">This attack acts on the newest records — no record to pick.</span>
            )}
          </div>

          <span className="label-xs">Attack</span>
          <div className="flex min-w-0 flex-wrap items-center gap-1.5" role="radiogroup" aria-label="Attack">
            {(options?.attacks ?? []).map((a) => {
              const I = ATTACK_ICON[a.id];
              const on = a.id === attack;
              return (
                <button
                  key={a.id}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  aria-label={ATTACK_SHORT[a.id]}
                  title={`${a.label}. ${a.does}`}
                  disabled={running}
                  onClick={() => setAttack(a.id)}
                  className={cn(
                    "inline-flex h-8 cursor-pointer items-center gap-2 rounded-[9px] px-3 text-[13px] font-medium ring-1 ring-inset transition-[background-color,color,box-shadow,scale] duration-150 [&_svg]:size-3.5",
                    "enabled:active:scale-[.97] disabled:cursor-not-allowed disabled:opacity-50",
                    on ? "bg-accent-soft text-fg ring-accent-line" : "text-fg-2 ring-line-2 hover:bg-tint/[.03] hover:text-fg hover:ring-line-3",
                  )}
                >
                  <I className={on ? "text-accent-2" : "text-fg-3"} strokeWidth={2} />
                  {ATTACK_SHORT[a.id]}
                </button>
              );
            })}
            {!options && <Skeleton className="h-8 w-[560px] max-w-full rounded-[9px]" />}
            {meta && (
              <span className="ml-2 min-w-0 text-[12.5px] text-fg-3">
                <span className="font-medium text-fg-2">{meta.label}.</span> {meta.does}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* ---------------------------------------------------------------- the stage: the copy, animated */}
      <div className="border-y border-line bg-canvas/45 light:bg-canvas/60">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 px-5 pt-3">
          <span className="flex items-center gap-2 text-[11px] font-medium tracking-[.07em] text-fg-3 uppercase">
            <span className={cn("inline-block size-1.5 rounded-full", live ? "animate-pulse-dot bg-warn text-warn" : "bg-fg-3/60")} />
            {live ? `In-memory copy · ${fmtInt(result!.copy.count)} records` : `Preview · the copy starts as the ledger (${fmtInt(records.length)} records)`}
          </span>
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11.5px] text-fg-3">
            <span className="inline-flex items-center gap-1.5">
              <i className="h-[1.5px] w-4 bg-accent/70" /> link verified
            </span>
            <span className="inline-flex items-center gap-1.5">
              <i className="flex w-4 justify-between">
                <i className="h-[1.5px] w-1.5 bg-fail/80" />
                <i className="h-[1.5px] w-1.5 bg-fail/80" />
              </i>
              link broken
            </span>
            <span className="inline-flex items-center gap-1.5">
              <i className="w-4 border-t-[1.5px] border-dashed border-fail/55" /> after the first bad record
            </span>
            <span className="inline-flex items-center gap-1.5">
              <i className="h-2.5 w-3 rounded-[3px] bg-warn-soft ring-1 ring-warn/55" /> touched by the attack
            </span>
          </span>
        </div>
        <div
          ref={stageRef}
          onClick={skip}
          title={running ? "Click to skip to the result" : undefined}
          className={cn("relative overflow-x-auto px-5 pt-11 pb-4 [scrollbar-width:thin]", running && "cursor-pointer")}
        >
          <div className="relative flex items-start" style={{ minWidth: CAP + 8 + (blocks.length + dangling.length) * STEP + laterW }}>
            <span className="absolute right-0 left-0 h-px bg-line-3" style={{ top: BLOCK_H + STEM_H }} />
            {/* the verification beam */}
            {beamK != null && (
              <motion.span
                aria-hidden
                className="pointer-events-none absolute -top-3 z-10 w-[3px] rounded-full bg-accent shadow-[0_0_18px_4px_color-mix(in_srgb,var(--color-accent)_55%,transparent)] light:shadow-[0_0_10px_2px_color-mix(in_srgb,var(--color-accent)_35%,transparent)]"
                style={{ height: BLOCK_H + 22, left: CAP + 8 + SL / 2 - 1 }}
                initial={{ x: 0, opacity: 0 }}
                animate={{ x: beamK * STEP, opacity: 1 }}
                transition={{ duration: 0.14, ease: "linear" }}
              />
            )}
            {/* cap: the records before the window */}
            <span className="flex shrink-0 flex-col">
              <span
                className="flex flex-col justify-center rounded-[10px] border border-dashed border-line-2 px-2.5 text-[11.5px] leading-snug text-fg-3"
                style={{ width: CAP - 8, height: BLOCK_H }}
              >
                {hiddenBefore > 0 ? (
                  <>
                    <span className="tnum font-medium text-fg-2">{fmtInt(hiddenBefore)}</span> earlier
                  </>
                ) : (
                  <>genesis</>
                )}
              </span>
              <span className="relative block" style={{ height: STEM_H }}>
                <span className="absolute left-0 text-[10px] font-medium tracking-[.07em] text-fg-3 uppercase" style={{ top: STEM_H - 17 }}>
                  Anchors
                </span>
              </span>
            </span>
            <span className="w-2 shrink-0" />

            <AnimatePresence initial={false} mode="popLayout">
              {blocks.map((b, k) => {
                const tone = toneOf(b, k);
                const showTag = tag && tag.k === k;
                const shake = live && phase === "attack" && tone === "rewritten";
                return (
                  <motion.span
                    key={b.key}
                    layout={!reduce}
                    initial={{ opacity: 0, x: 24 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0, scale: 0.86, y: 10, transition: { duration: 0.42 } }}
                    transition={{ duration: 0.45, ease: EASE }}
                    className="relative flex shrink-0 items-start"
                  >
                    <span className="relative flex flex-col">
                      <LinkConnector
                        width={SL}
                        state={k === 0 && !live ? "ok" : linkOf(b, k)}
                        snap={phase === "sweep"}
                        label={hex(b.prev_hash, 4)}
                        title={b.issues.map((p) => p.issue).join("\n") || undefined}
                      />
                      <span style={{ height: STEM_H }} />
                      {showTag && tag!.at === "link" && <StageTag text={tag!.text} icon={tag!.icon} tone={tagRevealed(k) ? "found" : tag!.tone} />}
                    </span>
                    <span className="relative flex flex-col">
                      <motion.span
                        className="relative block"
                        animate={shake ? { x: [0, -3, 3, -2, 2, 0] } : { x: 0 }}
                        transition={{ duration: 0.4, ease: "easeOut" }}
                      >
                        <BlockCard
                          b={b}
                          width={SW}
                          compact
                          interactive={false}
                          tone={tone}
                          issues={b.issues}
                          hashWas={live && phase !== "attack" ? b.old_hash : null}
                          flash={beamK === k}
                          className={cn(!live && tag?.tone === "target" && tag.k === k && "ring-accent-line")}
                        />
                        {tone === "bad" && <PulseRing key={`pulse-${b.key}`} />}
                      </motion.span>
                      <AnchorStem width={SW} mark={anchorOf(b, k)} label={b.issues.find((p) => p.kind === "anchor")?.issue} />
                      {showTag && tag!.at === "block" && (
                        <StageTag text={tag!.text} icon={tag!.icon} tone={tag!.tone === "target" ? "target" : tagRevealed(k) ? "found" : "attack"} />
                      )}
                    </span>
                  </motion.span>
                );
              })}
              {dangling.map((p, j) => {
                const k = blocks.length + j;
                const shown = settled(k);
                return (
                  <motion.span
                    key={`dangling-${p.index}`}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ duration: 0.3, delay: 0.25 }}
                    className="relative flex shrink-0 items-start"
                  >
                    <LinkConnector width={SL} state={shown ? "broken" : "pending"} snap={phase === "sweep"} label={`#${p.index}`} title={p.issue} />
                    <span className="relative flex flex-col">
                      <span className="relative block">
                        <span
                          className={cn(
                            "flex flex-col justify-center gap-1 rounded-[11px] border border-dashed px-3 transition-colors duration-300",
                            shown ? "border-fail/60 bg-fail-soft" : "border-line-2",
                          )}
                          style={{ width: SW, height: BLOCK_H }}
                          title={p.issue}
                        >
                          <span className={cn("mono text-[11.5px]", shown ? "text-fail-2" : "text-fg-3")}>#{p.index}</span>
                          <span className={cn("text-[12.5px] font-medium", shown ? "text-fail-2" : "text-fg-3")}>missing</span>
                          <span className="text-[11px] leading-snug text-fg-3">anchored, but gone from the copy</span>
                        </span>
                        {shown && <PulseRing key={`pulse-d-${p.index}`} />}
                      </span>
                      <AnchorStem width={SW} mark={shown ? "bad" : "ok"} label={p.issue} />
                      {tag && tag.at === "end" && j === 0 && <StageTag text={tag.text} icon={tag.icon} tone={shown ? "found" : "attack"} />}
                    </span>
                  </motion.span>
                );
              })}
            </AnimatePresence>
            {hiddenAfter > 0 && (
              <span className="flex shrink-0 items-start">
                <LinkConnector width={SL} state={live && settled(blocks.length) && chainBroken ? "downstream" : "ok"} label="…" />
                <span
                  className="flex flex-col justify-center rounded-[10px] border border-dashed border-line-2 px-2.5 text-[11.5px] leading-snug text-fg-3"
                  style={{ width: CAP - 8, height: BLOCK_H }}
                >
                  <span className="tnum font-medium text-fg-2">{fmtInt(hiddenAfter)}</span> later
                </span>
              </span>
            )}
          </div>
        </div>
      </div>

      {/* ---------------------------------------------------------------- verdict: copy · what changed · ledger file */}
      <div className="grid min-h-[208px] grid-cols-12" aria-live="polite">
        <div className="col-span-5 min-w-0 border-r border-line p-5 max-lg:col-span-12 max-lg:border-r-0 max-lg:border-b">
          <div className="label-xs">Copy of the ledger</div>
          <AnimatePresence mode="wait" initial={false}>
            {err ? (
              <Fade key="err" className="mt-2.5">
                <Callout tone="fail" title="The tamper test could not run" action={<Button size="sm" variant="secondary" onClick={run}>Retry</Button>}>
                  {err}
                </Callout>
              </Fade>
            ) : !live ? (
              <Fade key="idle">
                <IdleVerdict attackLabel={meta?.label} needsTarget={needsTarget} seq={seq} />
              </Fade>
            ) : phase !== "done" ? (
              <Fade key="checking">
                <Checking revealed={revealed} total={total} phase={phase} />
              </Fade>
            ) : (
              <Fade key={`done-${result!.ran_at}`} y={10}>
                <Verdict r={result!} />
              </Fade>
            )}
          </AnimatePresence>
        </div>
        <div className="col-span-4 min-w-0 border-r border-line p-5 max-lg:col-span-12 max-lg:border-r-0 max-lg:border-b">
          <div className="label-xs">{live ? "What the attack changed" : "What the verifier checks"}</div>
          <AnimatePresence mode="wait" initial={false}>
            {live ? (
              <Fade key={`diff-${result!.ran_at}`} delay={0.12}>
                <Change r={result!} showProblems={phase === "done"} />
              </Fade>
            ) : (
              <Fade key="plan">
                <VerifierChecks anchors={integrity.anchors.count} />
              </Fade>
            )}
          </AnimatePresence>
        </div>
        <div className="col-span-3 min-w-0 p-5 max-lg:col-span-12">
          <LedgerFile integrity={integrity} r={phase === "done" ? result : null} />
        </div>
      </div>
    </div>
  );
});

/* ---------------------------------------------------------------------------------------- pieces */
function Fade({ children, className, delay = 0, y = 6 }: { children: React.ReactNode; className?: string; delay?: number; y?: number }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y }}
      animate={{ opacity: 1, y: 0, transition: { duration: 0.36, ease: EASE, delay } }}
      exit={{ opacity: 0, y: -4, transition: { duration: 0.15 } }}
    >
      {children}
    </motion.div>
  );
}

function StageTag({ text, icon: I, tone }: { text: string; icon: React.ElementType; tone: "target" | "attack" | "found" }) {
  return (
    <motion.span
      key={tone === "target" ? "target" : "attack"}
      initial={{ opacity: 0, y: 6, scale: 0.94 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.32, ease: EASE, delay: tone === "target" ? 0 : 0.12 }}
      className={cn(
        "absolute -top-9 left-1/2 z-20 inline-flex max-w-[360px] -translate-x-1/2 items-center gap-1.5 rounded-full px-2.5 py-1 text-[11.5px] font-medium whitespace-nowrap shadow-raised ring-1 transition-colors duration-300 [&_svg]:size-3",
        tone === "target" && "bg-overlay text-accent-2 ring-accent-line",
        tone === "attack" && "bg-warn-soft text-warn-2 ring-warn/50 backdrop-blur-sm",
        tone === "found" && "bg-fail-soft text-fail-2 ring-fail/50 backdrop-blur-sm",
      )}
      style={{ transformOrigin: "50% 100%" }}
    >
      <I strokeWidth={2.2} />
      <span className="truncate">{text}</span>
    </motion.span>
  );
}

function IdleVerdict({ attackLabel, needsTarget, seq }: { attackLabel?: string; needsTarget: boolean; seq: number | null }) {
  return (
    <div className="mt-2.5">
      <div className="flex items-center gap-2 text-[17px] font-semibold tracking-[-0.01em] text-fg">
        <FlaskConical className="size-4 text-fg-3" /> Ready to run
      </div>
      <p className="mt-1.5 text-[13px] leading-relaxed text-fg-2">
        <span className="font-medium text-fg">{attackLabel ?? "The attack"}</span>
        {needsTarget && seq != null ? (
          <>
            {" "}
            · record <span className="mono text-fg">#{seq}</span>
          </>
        ) : null}
        . It runs on an in-memory copy, which is then verified exactly like the ledger file — watch the copy above.
      </p>
    </div>
  );
}

const CHECKS = [
  { icon: Hash, title: "Content hash", text: "every record's SHA-256, recomputed" },
  { icon: LinkHorizontal, title: "prev_hash links", text: "each points at the record before" },
  { icon: ListOrdered, title: "Sequence", text: "record numbers without gaps" },
  { icon: Anchor, title: "Anchor file", text: "" },
] as const;

function VerifierChecks({ anchors }: { anchors: number }) {
  return (
    <ul className="mt-2.5 space-y-1.5 text-[12.5px]">
      {CHECKS.map((c) => (
        <li key={c.title} className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-6 shrink-0 place-items-center rounded-md bg-tint/[.04] text-accent-2 ring-1 ring-line [&_svg]:size-3.5">
            <c.icon strokeWidth={1.9} />
          </span>
          <span className="min-w-0 truncate">
            <span className="font-medium text-fg">{c.title}</span>
            <span className="text-fg-3"> · {c.text || `${fmtInt(anchors)} anchored records in a second file`}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function Checking({ revealed, total, phase }: { revealed: number; total: number; phase: Phase }) {
  const pct = phase === "attack" ? 6 : Math.min(100, (100 * revealed) / Math.max(1, total));
  return (
    <div className="mt-2.5">
      <div className="flex items-center gap-2 text-[17px] font-semibold tracking-[-0.01em] text-fg">
        <span className={cn("inline-block size-2 animate-pulse-dot rounded-full", phase === "attack" ? "bg-warn text-warn" : "bg-accent text-accent")} />
        {phase === "attack" ? "Applying the attack to the copy…" : "Verifying the copy…"}
      </div>
      <p className="mt-1.5 text-[13px] text-fg-2">
        {phase === "attack"
          ? "The attacker changes the copy in memory."
          : "Recomputing every record hash, every prev_hash link and the sequence, then comparing with the anchor file."}
      </p>
      <div className="mt-3 h-[3px] w-full max-w-md overflow-hidden rounded-full bg-tint/[.06]">
        <div
          className="h-full rounded-full bg-[linear-gradient(90deg,var(--color-azure-600),var(--color-accent))] transition-[width] duration-150 ease-linear"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function Verdict({ r }: { r: TamperResult }) {
  const mech = r.mechanisms.map((m) => MECH[m] ?? m);
  return (
    <div className="mt-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {r.detected ? (
          <motion.span
            initial={{ scale: 0.96 }}
            animate={{ scale: 1 }}
            transition={{ type: "spring", stiffness: 500, damping: 30 }}
            className="flex items-center gap-2 text-[21px] font-semibold tracking-[-0.02em] text-fail-2"
          >
            <OctagonX className="size-5.5" /> Tampering detected
          </motion.span>
        ) : (
          <span className="flex items-center gap-2 text-[21px] font-semibold tracking-[-0.02em] text-warn-2">
            <TriangleExclamationPoint className="size-5.5" /> Not detected
          </span>
        )}
      </div>
      <p className="mt-1.5 text-[13px] text-fg-2">
        {r.detected ? (
          <>
            First bad record <span className="mono font-medium text-fg">#{r.first_bad_index}</span> · {r.problem_count} problem
            {r.problem_count === 1 ? "" : "s"} · found by the {mech.join(" + ")}
          </>
        ) : (
          <>Every hash, link and anchor of the copy still checks out.</>
        )}
        <span className="text-fg-3"> · {r.elapsed_ms.copy_and_verify} ms</span>
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Pill tone={r.chain_only.ok ? "warn" : "fail"} size="sm">
          Hash chain alone: {r.chain_only.ok ? "re-verifies" : "broken"}
        </Pill>
        <Pill tone={r.mechanisms.includes("anchor") ? "fail" : "neutral"} size="sm">
          Anchor file: {r.mechanisms.includes("anchor") ? "mismatch found" : "consistent"}
        </Pill>
      </div>
      {r.anchors.caught && (
        <p className="mt-2.5 text-[12.5px] leading-relaxed text-fg-3">
          Every record of the copy still matches its predecessor, so the hash chain alone re-verifies it. The anchor file (approvals,
          releases and resets, written by LabelTwin) reveals the change.
        </p>
      )}
      {!r.detected && (
        <p className="mt-2.5 text-[12.5px] leading-relaxed text-fg-3">
          Only records after the last anchored approval or release changed: nothing later points to them and the anchor file does not list
          them. Anchoring the head externally (RFC 3161 time-stamp, WORM storage) closes this gap — not done in the prototype.
        </p>
      )}
      {r.detected && !r.anchors.caught && r.chain_only.ok === false && (
        <p className="mt-2.5 text-[12.5px] leading-relaxed text-fg-3">
          Every record after the first bad one is untrusted: its chain of predecessors now contains a tampered record.
        </p>
      )}
    </div>
  );
}

function Change({ r, showProblems }: { r: TamperResult; showProblems: boolean }) {
  const extra = tidyLedgerText(r.change.split("; ").slice(1).join("; "));
  return (
    <div className="mt-2.5">
      <div className="rounded-lg bg-canvas/60 px-3.5 py-2.5 ring-1 ring-line light:bg-raised">
        {r.edit ? (
          <>
            <div className="mono text-[11.5px] text-fg-3">
              #{r.target?.seq} · {r.edit.field}
            </div>
            <div className="mono mt-1 text-[12.5px] leading-relaxed">
              <div className="truncate text-fg-3">
                <span className="mr-2 text-fail-2">−</span>
                <span className="line-through decoration-fail/60">{r.edit.old ?? "(none)"}</span>
              </div>
              <div className="truncate text-fg">
                <span className="mr-2 text-pass-2">+</span>
                {r.edit.new}
              </div>
            </div>
            {extra && <div className="mt-1.5 text-[12px] leading-snug text-fg-3">{extra.replace(/^then /, "Then ")}</div>}
          </>
        ) : (
          <div className="text-[13px] leading-snug text-fg-2">{tidyLedgerText(r.change)}</div>
        )}
      </div>
      <AnimatePresence initial={false}>
        {showProblems && r.detected && (
          <motion.ul
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            transition={{ duration: 0.3, ease: EASE }}
            className="mt-2.5 space-y-1 overflow-hidden"
          >
            {r.problems.slice(0, 3).map((p, i) => (
              <li key={i} className="grid grid-cols-[44px_minmax(0,1fr)] items-baseline gap-2 text-[12.5px]">
                <span className="mono tnum text-fail-2">#{p.index}</span>
                <span className="truncate text-fg-2" title={tidyLedgerText(p.issue)}>
                  {tidyLedgerText(p.issue)}
                </span>
              </li>
            ))}
            {r.problems.length > 3 && <li className="pl-[52px] text-[12px] text-fg-3">+ {r.problems.length - 3} more</li>}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}

function LedgerFile({ integrity, r }: { integrity: Integrity; r: TamperResult | null }) {
  const ok = r ? r.ledger_file.ok : integrity.ok;
  const count = r ? r.ledger_file.count : integrity.count;
  const head = r ? r.ledger_file.head : integrity.head;
  const anchors = r ? r.ledger_file.anchors : integrity.anchors.count;
  return (
    <div className="flex h-full flex-col">
      <div className="label-xs flex items-center gap-1.5 [&_svg]:size-3.5">
        <FileLock strokeWidth={1.8} /> Ledger file
      </div>
      <div className={cn("mt-2 flex items-center gap-2 text-[21px] font-semibold tracking-[-0.02em]", ok ? "text-pass-2" : "text-fail-2")}>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={r ? `checked-${r.ran_at}` : "before"}
            initial={{ scale: 0.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ type: "spring", stiffness: 500, damping: 26 }}
            className="grid place-items-center"
          >
            {ok ? <ShieldCheck className="size-5.5" /> : <ShieldX className="size-5.5" />}
          </motion.span>
        </AnimatePresence>
        {ok ? "Intact" : "Broken"}
      </div>
      <p className="mt-0.5 text-[12.5px] text-fg-3">{r ? "re-verified after the test" : "only read by this page"}</p>
      <dl className="mt-3 grid grid-cols-[76px_minmax(0,1fr)] gap-x-3 gap-y-1 text-[12.5px]">
        <dt className="text-fg-3">Records</dt>
        <dd className="tnum text-fg">{fmtInt(count)}</dd>
        <dt className="text-fg-3">Anchors</dt>
        <dd className="tnum text-fg">{fmtInt(anchors)}</dd>
        <dt className="text-fg-3">Head</dt>
        <dd className="mono truncate text-fg-2">{shortHash(head, 8)}</dd>
        {r && (
          <>
            <dt className="text-fg-3">Checked in</dt>
            <dd className="tnum text-fg-2">{r.elapsed_ms.ledger_file} ms</dd>
          </>
        )}
      </dl>
    </div>
  );
}
