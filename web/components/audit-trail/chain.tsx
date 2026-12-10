"use client";

import { useReducedMotion } from "motion/react";
import { Blocks, Bot, ChevronLeft, ChevronRight, ChevronsRight, Cpu, ShieldCheck, ShieldX, Signature } from "lucide-react";
import { Fragment, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { CountUp } from "@/components/ui/count-up";
import { Pill } from "@/components/ui/pill";
import { cn, fmtInt } from "@/lib/utils";
import { AnchorStem, BLOCK_H, BLOCK_W, BlockCard, EnterBox, LINK_W, LinkConnector, STEM_H, anchorMark, blockCaption, hex, realIssues } from "./parts";
import type { ChainBlock, Integrity, RecordsResp } from "./types";

export const WINDOW = 40;
const CAP_W = 128;
const GHOST_W = 152;
const PAD = 20;
/** the signature entrance: first link after the card has faded in, then one block every STEP_MS */
const LINK_DELAY_MS = 320;
const STEP_MS = 95;

/** Steps an index from ``from`` to ``to`` every ``ms`` once per ``runKey`` (> 0); returns the position or null. */
export function useSweep(runKey: number, from: number, to: number, ms = 70, startDelay = 250) {
  const [pos, setPos] = useState<number | null>(null);
  const reduce = useReducedMotion();
  const range = useRef({ from, to });
  range.current = { from, to };
  useEffect(() => {
    if (runKey <= 0 || reduce) return;
    const { from: a, to: b } = range.current;
    let i = a;
    let t: ReturnType<typeof setTimeout>;
    const step = () => {
      if (i > b) {
        setPos(null);
        return;
      }
      setPos(i);
      i += 1;
      t = setTimeout(step, ms);
    };
    t = setTimeout(step, startDelay);
    return () => clearTimeout(t);
  }, [runKey, reduce, ms, startDelay]);
  return pos;
}

function clamp(v: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, v));
}

const prefersReduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* --------------------------------------------------------------------------------------- minimap */
function Minimap({
  recs,
  start,
  view,
  firstBad,
  onPick,
}: {
  recs: ChainBlock[];
  start: number;
  view: { from: number; to: number };
  firstBad: number | null;
  onPick: (index: number) => void;
}) {
  const n = recs.length;
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const pct = (i: number) => (n <= 1 ? 0 : (i / (n - 1)) * 100);
  const idxAt = (x: number) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r || n === 0) return 0;
    return clamp(Math.round(((x - r.left) / r.width) * (n - 1)), 0, n - 1);
  };
  const h = hover != null ? recs[hover] : null;
  return (
    <div className="flex items-center gap-3">
      <span className="mono text-[11px] text-fg-3">#{recs[0]?.seq ?? 0}</span>
      <div
        ref={ref}
        role="img"
        aria-label={`Overview of all ${n} ledger records; the highlighted part is in view`}
        className="group/mini relative h-7 flex-1 cursor-pointer"
        onMouseMove={(e) => setHover(idxAt(e.clientX))}
        onMouseLeave={() => setHover(null)}
        onClick={(e) => onPick(idxAt(e.clientX))}
      >
        <span className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-line-2" />
        {start > 0 && <span className="absolute inset-y-1 right-0 rounded-[5px] bg-tint/[.035]" style={{ left: `${pct(start)}%` }} />}
        <span
          className="absolute inset-y-0 rounded-md bg-accent/10 ring-1 ring-accent-line transition-[left,width] duration-200 ease-out"
          style={{ left: `calc(${pct(view.from)}% - 4px)`, width: `calc(${pct(view.to) - pct(view.from)}% + 8px)` }}
        />
        {recs.map((r, i) => {
          const bad = realIssues(r).length > 0 || (firstBad != null && i === firstBad);
          return (
            <span
              key={i}
              aria-hidden
              className={cn(
                "absolute top-1/2 w-[2px] -translate-x-1/2 -translate-y-1/2 rounded-full transition-opacity",
                bad ? "h-4 bg-fail-2" : r.anchored_event ? "h-4 bg-accent" : r.esign ? "h-3.5 bg-fg-2" : "h-2.5 bg-fg-3/55",
                i < start && "opacity-45",
                hover === i && "bg-fg opacity-100",
              )}
              style={{ left: `${pct(i)}%` }}
            />
          );
        })}
        {h && hover != null && (
          <span
            className="pointer-events-none absolute -top-8 z-10 -translate-x-1/2 animate-fade-in rounded-md border border-line-2 bg-overlay px-2 py-1 text-[11.5px] whitespace-nowrap text-fg-2 shadow-overlay"
            style={{ left: `${clamp(pct(hover), 4, 96)}%` }}
          >
            <span className="mono text-fg-3">#{h.seq}</span> <span className="mono text-fg">{h.event}</span> · {blockCaption(h)}
            {hover < start && <span className="text-fg-3"> · opens the record</span>}
          </span>
        )}
      </div>
      <span className="mono text-[11px] text-fg-3">#{recs[n - 1]?.seq ?? 0}</span>
    </div>
  );
}

/* --------------------------------------------------------------------------------------- legend */
export function ChainLegend({ className }: { className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-center gap-x-5 gap-y-2 text-[12px] text-fg-3 [&_svg]:size-3.5", className)}>
      <span className="inline-flex items-center gap-1.5">
        <Bot strokeWidth={1.8} /> agent
      </span>
      <span className="inline-flex items-center gap-1.5">
        <Signature strokeWidth={1.8} /> human e-signature <span className="text-fg-3">(simulated)</span>
      </span>
      <span className="inline-flex items-center gap-1.5">
        <Cpu strokeWidth={1.8} /> system
      </span>
      <span className="inline-flex items-center gap-2">
        <i className="size-2 rotate-45 rounded-[2px] bg-accent" /> anchored in a second file
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="mono rounded-[5px] bg-panel px-1 text-[10px] leading-4 text-accent-2 ring-1 ring-accent-line">2106</span>
        prev_hash = hash of the record before
      </span>
    </div>
  );
}

/* --------------------------------------------------------------------------------------- the chain */
export function HashChain({
  data,
  integrity,
  onOpen,
  selectedSeq,
  sweepKey,
  onShowTable,
}: {
  data: RecordsResp;
  integrity: Integrity;
  onOpen: (seq: number) => void;
  selectedSeq: number | null;
  /** bump to replay the verification sweep (e.g. after a re-verification) */
  sweepKey: number;
  onShowTable: () => void;
}) {
  const recs = data.records;
  const n = recs.length;
  const start = Math.max(0, n - WINDOW);
  const win = useMemo(() => recs.slice(start), [recs, start]);
  const issues = useMemo(() => win.map(realIssues), [win]);
  const firstBad = integrity.first_bad_index;
  const capW = (start > 0 ? CAP_W : 112) + LINK_W;
  const step = BLOCK_W + LINK_W;

  const scroller = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ from: Math.max(start, n - 7), to: n - 1 });
  const [edges, setEdges] = useState({ atStart: false, atEnd: true });
  const [flashIdx, setFlashIdx] = useState<number | null>(null);

  // ---- the signature entrance: blocks link left to right as they enter ----------------------------------------
  // ``linked`` = ledger index of the last block that is linked in (blocks <= linked are shown). It starts just before
  // the first block in view (blocks scrolled out of view to the left are simply there), steps one block every
  // STEP_MS, and ends with the ghost "next record". New records later link in the same way. Interruptible: any
  // pointer, wheel or key input on the chain finishes it at once. Reduced motion: everything is linked from the start.
  const [linked, setLinked] = useState(-1);
  const [ghost, setGhost] = useState(false);
  const inited = useRef(false);
  const firstStep = useRef(true);
  /** blocks up to here were linked before the entrance started (out of view): they get no connect spark */
  const linkedAtStart = useRef(Number.POSITIVE_INFINITY);
  const finish = useCallback(() => {
    setLinked((l) => Math.max(l, n - 1));
    setGhost(true);
  }, [n]);

  const measure = useCallback(() => {
    const el = scroller.current;
    if (!el || win.length === 0) return;
    const x0 = el.scrollLeft - PAD - capW;
    const x1 = x0 + el.clientWidth;
    const a = clamp(Math.floor(x0 / step), 0, win.length - 1);
    const b = clamp(Math.ceil(x1 / step) - 1, a, win.length - 1);
    setView({ from: start + a, to: start + b });
    setEdges({ atStart: el.scrollLeft < 4, atEnd: el.scrollLeft + el.clientWidth > el.scrollWidth - 4 });
  }, [capW, start, step, win.length]);

  // newest on the right: start at the head (again whenever a new record arrives) - or on the first bad record
  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el) return;
    el.scrollLeft =
      firstBad != null && firstBad >= start ? PAD + capW + (firstBad - start) * step - (el.clientWidth - BLOCK_W) / 2 : el.scrollWidth;
    measure();
    if (!inited.current) {
      inited.current = true;
      if (prefersReduced()) {
        setLinked(n - 1);
        setGhost(true);
      } else {
        const a = clamp(Math.floor((el.scrollLeft - PAD - capW) / step), 0, win.length - 1);
        linkedAtStart.current = start + a - 1;
        setLinked(start + a - 1);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.head, firstBad, measure]);

  useEffect(() => {
    if (!inited.current) return;
    if (linked < n - 1) {
      const delay = firstStep.current ? LINK_DELAY_MS : STEP_MS;
      const t = setTimeout(() => {
        firstStep.current = false;
        setLinked((l) => Math.min(n - 1, Math.max(l, start - 1) + 1));
      }, delay);
      return () => clearTimeout(t);
    }
    if (!ghost) {
      const t = setTimeout(() => setGhost(true), 140);
      return () => clearTimeout(t);
    }
  }, [linked, n, start, ghost]);

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const ro = new ResizeObserver(() => measure());
    ro.observe(el);
    return () => ro.disconnect();
  }, [measure]);

  // the verification sweep (Re-verify): a cyan pulse runs over the blocks in view
  const sweep = useSweep(sweepKey, view.from, view.to, 75, 200);

  const scrollToIndex = (i: number, smooth = true) => {
    const el = scroller.current;
    if (!el) return;
    const k = i - start;
    el.scrollTo({ left: PAD + capW + k * step - (el.clientWidth - BLOCK_W) / 2, behavior: smooth ? "smooth" : "auto" });
    setFlashIdx(i);
    setTimeout(() => setFlashIdx(null), 1100);
  };
  const scrollBy = (dir: number) => scroller.current?.scrollBy({ left: dir * step * 3, behavior: "smooth" });

  const mask = `linear-gradient(90deg, ${edges.atStart ? "black" : "transparent"} 0, black 56px, black calc(100% - 64px), ${edges.atEnd ? "black" : "transparent"} 100%)`;
  const ok = integrity.ok;
  const navBtn =
    "grid size-7 cursor-pointer place-items-center rounded-[7px] text-fg-3 transition-colors hover:bg-tint/[.06] hover:text-fg active:scale-95 disabled:cursor-default disabled:opacity-35 disabled:hover:bg-transparent";
  const headLinked = linked >= n - 1;

  return (
    <section
      className="card-lit relative overflow-hidden"
      aria-label="Hash chain of the ledger"
      onPointerDown={finish}
      onWheel={finish}
      onKeyDown={finish}
    >
      <div className="bg-dots pointer-events-none absolute inset-0 opacity-50 [mask-image:radial-gradient(80%_70%_at_70%_60%,black,transparent)]" />
      <header className="relative flex flex-wrap items-start justify-between gap-x-6 gap-y-3 px-5 pt-4">
        <div className="flex min-w-0 items-start gap-3">
          <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-accent-2 ring-1 ring-line [&_svg]:size-4">
            <Blocks strokeWidth={1.8} />
          </span>
          <div className="min-w-0">
            <h2 className="text-[15px] leading-6 font-semibold tracking-[-0.01em] text-fg">Hash chain</h2>
            <p className="mt-0.5 text-[13px] leading-snug text-fg-3">
              Each record stores the SHA-256 of the record before it — newest on the right. Click a block to inspect it.
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {ok ? (
            <Pill tone="pass" size="lg" icon={<ShieldCheck />}>
              <span>
                Intact · <CountUp value={integrity.count} /> of {fmtInt(integrity.count)} links verified
              </span>
            </Pill>
          ) : (
            <Pill tone="fail" size="lg" icon={<ShieldX />}>
              <span>
                Broken at record #{integrity.first_bad_index} · {integrity.problem_count} problem{integrity.problem_count === 1 ? "" : "s"}
              </span>
            </Pill>
          )}
          <span className="ml-1 inline-flex items-center rounded-[9px] p-0.5 ring-1 ring-line">
            <button type="button" onClick={() => scrollBy(-1)} disabled={edges.atStart} aria-label="Scroll to older records" className={navBtn}>
              <ChevronLeft className="size-4" />
            </button>
            <button type="button" onClick={() => scrollBy(1)} disabled={edges.atEnd} aria-label="Scroll to newer records" className={navBtn}>
              <ChevronRight className="size-4" />
            </button>
            <button
              type="button"
              onClick={() => scroller.current?.scrollTo({ left: scroller.current.scrollWidth, behavior: "smooth" })}
              disabled={edges.atEnd}
              aria-label="Jump to the newest record"
              className={navBtn}
            >
              <ChevronsRight className="size-4" />
            </button>
          </span>
        </div>
      </header>

      <div className="relative px-5 pt-5">
        <Minimap
          recs={recs}
          start={start}
          view={view}
          firstBad={firstBad}
          onPick={(i) => (i >= start ? scrollToIndex(i) : recs[i]?.seq != null && onOpen(recs[i].seq as number))}
        />
      </div>

      <div className="relative">
        <div
          ref={scroller}
          onScroll={measure}
          className="relative flex snap-x snap-mandatory overflow-x-auto overflow-y-hidden pt-8 pb-5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          style={{ paddingLeft: PAD, paddingRight: PAD, scrollPaddingLeft: PAD, scrollPaddingRight: PAD, maskImage: mask, WebkitMaskImage: mask }}
        >
          <div className="relative flex items-start">
            {/* the anchor-file rail */}
            <span className="absolute right-0 h-px bg-line-3" style={{ top: BLOCK_H + STEM_H, left: 0 }} />

            {/* left cap: genesis or the records before the window */}
            <div className="flex shrink-0 snap-start flex-col">
              {start > 0 ? (
                <button
                  type="button"
                  onClick={onShowTable}
                  className="flex cursor-pointer flex-col justify-between rounded-[11px] border border-dashed border-line-3 px-3 py-2.5 text-left transition-colors hover:border-accent-line hover:bg-tint/[.02]"
                  style={{ width: CAP_W, height: BLOCK_H }}
                >
                  <span className="label-xs">Earlier</span>
                  <span>
                    <span className="block text-[14px] font-semibold text-fg tnum">{fmtInt(start)} records</span>
                    <span className="mono block text-[11px] text-fg-3">
                      #{recs[0].seq} – #{recs[start - 1].seq}
                    </span>
                  </span>
                  {firstBad != null && firstBad < start ? (
                    <span className="text-[11.5px] text-fail-2">first problem #{recs[firstBad]?.seq ?? firstBad} ↓</span>
                  ) : (
                    <span className="text-[11.5px] text-accent-2">in the ledger table ↓</span>
                  )}
                </button>
              ) : (
                <div
                  className="flex flex-col justify-center gap-1 rounded-[11px] bg-tint/[.015] px-3 ring-1 ring-line ring-inset"
                  style={{ width: 112, height: BLOCK_H }}
                >
                  <span className="label-xs">Genesis</span>
                  <span className="mono text-[11px] text-fg-3">
                    {hex(data.genesis, 4)}…{data.genesis.slice(-4)}
                  </span>
                  <span className="text-[11.5px] text-fg-3">64 zeros</span>
                </div>
              )}
              <span className="block" style={{ height: STEM_H }} />
            </div>

            {win.map((b, k) => {
              const iss = issues[k];
              const bad = iss.length > 0;
              const down = !bad && firstBad != null && b.index > firstBad;
              const linkBroken = !b.link_ok || !b.seq_ok;
              const lit = sweep === b.index;
              const enter = b.index <= linked ? "go" : "wait";
              const isHead = k === win.length - 1;
              return (
                <Fragment key={b.index}>
                  <span className="flex shrink-0 flex-col">
                    <LinkConnector
                      state={linkBroken ? "broken" : down ? "downstream" : "ok"}
                      flash={lit}
                      enter={enter}
                      spark={b.index > linkedAtStart.current}
                      label={hex(b.prev_hash, 4)}
                      title={
                        linkBroken
                          ? `#${b.seq}: prev_hash ${hex(b.prev_hash)}… does not match the record before`
                          : `#${b.seq}.prev_hash = hash of the record before (${hex(b.prev_hash, 12)}…)`
                      }
                    />
                  </span>
                  <span className="relative flex shrink-0 snap-start flex-col">
                    {isHead && (
                      <span
                        className={cn(
                          "absolute -top-6 left-0.5 flex items-center gap-1.5 text-[10.5px] font-semibold tracking-[.08em] text-accent-2 transition-opacity delay-300 duration-300",
                          headLinked ? "opacity-100" : "opacity-0",
                        )}
                      >
                        <span className="inline-block size-1.5 animate-pulse-dot rounded-full bg-accent text-accent" />
                        HEAD
                      </span>
                    )}
                    <EnterBox enter={enter}>
                      <BlockCard
                        b={b}
                        tone={bad ? "bad" : down ? "downstream" : "ok"}
                        issues={iss}
                        head={isHead}
                        selected={selectedSeq != null && selectedSeq === b.seq}
                        flash={lit || flashIdx === b.index}
                        onClick={() => b.seq != null && onOpen(b.seq)}
                      />
                    </EnterBox>
                    <AnchorStem
                      mark={anchorMark(b, iss)}
                      enter={enter}
                      label={b.anchor === "ok" ? `#${b.seq} is anchored (seq + hash in the anchor file)` : undefined}
                    />
                  </span>
                </Fragment>
              );
            })}

            {/* where the next record will link */}
            <span className="flex shrink-0 flex-col">
              <LinkConnector
                state="ghost"
                enter={ghost ? "go" : "wait"}
                label={hex(data.head, 4)}
                title={`The next record will store ${data.head} as its prev_hash`}
              />
            </span>
            <span className="flex shrink-0 snap-end flex-col">
              <EnterBox enter={ghost ? "go" : "wait"}>
                <span
                  className="flex flex-col justify-center gap-1 rounded-[11px] border border-dashed border-accent/30 px-3"
                  style={{ width: GHOST_W, height: BLOCK_H }}
                >
                  <span className="label-xs text-accent-2/90">Next record</span>
                  <span className="text-[12px] leading-snug text-fg-3">prev_hash will be</span>
                  <span className="mono text-[12px] text-accent-2">{hex(data.head)}…</span>
                </span>
              </EnterBox>
              <span style={{ height: STEM_H }} />
            </span>
          </div>
        </div>
        {/* the rail is the anchor file: label it where it starts, whatever the scroll position */}
        <span
          aria-hidden
          className="pointer-events-none absolute left-5 z-[1] text-[10.5px] font-medium tracking-[.07em] text-fg-3 uppercase"
          style={{ top: 32 + BLOCK_H + STEM_H - 16 }}
        >
          Anchor file
        </span>
      </div>

      <footer className="relative flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line px-5 py-3">
        <ChainLegend />
        <span className="text-[12px] text-fg-3">
          Showing{" "}
          <span className="mono tnum text-fg-2">
            #{win[0]?.seq}–#{win[win.length - 1]?.seq}
          </span>{" "}
          of <span className="tnum text-fg-2">{fmtInt(n)}</span>
          {start > 0 && (
            <>
              {" · "}
              <button type="button" onClick={onShowTable} className="cursor-pointer text-accent-2 hover:underline">
                older in the table
              </button>
            </>
          )}
        </span>
      </footer>
    </section>
  );
}
