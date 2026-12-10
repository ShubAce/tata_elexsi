"use client";

/* eslint-disable @next/next/no-img-element */
import { AnimatePresence, animate, motion, useInView, useReducedMotion } from "motion/react";
import { ArrowRight, Check, Network, ScanSearch } from "lucide-react";
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Pill } from "@/components/ui/pill";
import { Tip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { GlyphTile } from "./glyph";
import { MARKET_WORD, diameter, packWord, vidWords } from "./format";
import type { Glyph, Hit, ImpactView, MapCell } from "./types";

/** idle = not analysed · tracing = the Reg-Watch agent is reading the notice · impact = the change's 15 labels ·
 *  none = analysed, no label content changes */
export type MapMode = "idle" | "tracing" | "impact" | "none";
/** live state of an affected label while the recompile job runs (from its streamed ledger records) */
export type LiveState = "compiled" | "verified";

type Phase = "base" | "scan" | "lit" | "dim";

/* ------------------------------------------------------------------ choreography (ms) */
const CHAIN_STEP = 110; // the traversal chain lights node by node
const LEAD = 140; // a cell is "scanned" (cyan) this long before it settles
const PACK_STEP = 300; // pack level by pack level inside an affected market
const ROW_STEP = 52; // label by label down a pack column
const SWEEP = 300; // a market without hits: one quick pass, then it dims

const LABEL_W = 46;
const GROUP_GAP = 16;
const CELL_GAP = 6;
const ROW_GAP = 6;
const MAX_SCALE = 0.68; // px per mm (keeps the wall calm on very wide screens)

interface Schedule {
  at: Map<string, number>;
  windows: Record<string, [number, number]>;
  total: number;
}

function buildSchedule(cells: MapCell[], markets: string[], packs: string[], skus: string[], affected: Set<string>): Schedule {
  const id = new Map(cells.map((c) => [`${c.sku}|${c.market}|${c.pack}`, c.variant_id]));
  const at = new Map<string, number>();
  const windows: Record<string, [number, number]> = {};
  let t = CHAIN_STEP * 4;
  for (const m of markets) {
    const start = t;
    const hits = cells.some((c) => c.market === m && affected.has(c.variant_id));
    packs.forEach((p, pi) =>
      skus.forEach((s, si) => {
        const vid = id.get(`${s}|${m}|${p}`);
        if (vid) at.set(vid, hits ? start + LEAD + pi * PACK_STEP + si * ROW_STEP : start + LEAD + pi * 60 + si * 24);
      }),
    );
    t = hits ? start + LEAD + packs.length * PACK_STEP + 40 : start + SWEEP;
    windows[m] = [start, t];
  }
  return { at, windows, total: t + 200 };
}

/**
 * One clock for the whole fan-out (count, meters and cells all read it, so they stay in sync). Plays once per
 * ``playKey`` when the map is on screen; jumps to the final state with reduced motion. ``Infinity`` = final state.
 */
function useFanout(playKey: string | null, total: number, inView: boolean) {
  const reduce = useReducedMotion();
  const [t, setT] = useState(Number.POSITIVE_INFINITY);
  const done = useRef<string | null>(null);
  useEffect(() => {
    if (!playKey) {
      setT(Number.POSITIVE_INFINITY); // nothing to play (or no longer): show the final state
      return;
    }
    if (done.current === playKey) return;
    if (reduce) {
      done.current = playKey;
      setT(Number.POSITIVE_INFINITY);
      return;
    }
    if (!inView) {
      setT(0); // armed: waits until the map scrolls into view
      return;
    }
    setT(0);
    const c = animate(0, total, {
      duration: total / 1000,
      ease: "linear",
      onUpdate: (v) => setT(v),
      onComplete: () => {
        done.current = playKey;
        setT(Number.POSITIVE_INFINITY);
      },
    });
    return () => c.stop();
  }, [playKey, total, inView, reduce]);
  const pending = !!playKey && done.current !== playKey && !reduce;
  return t === Number.POSITIVE_INFINITY && pending ? 0 : t;
}

/* ------------------------------------------------------------------ one label on the light table */
const Cell = memo(function Cell({
  cell,
  w,
  h,
  phase,
  affected,
  hit,
  after,
  live,
  working,
  onOpen,
  onHover,
}: {
  cell: MapCell;
  w: number;
  h: number;
  phase: Phase;
  affected: boolean;
  hit?: Hit;
  /** the change is implemented (accent) or released (pass) - the cell shows the new version */
  after: "implemented" | "released" | null;
  live?: LiveState;
  working: boolean;
  onOpen: (vid: string) => void;
  onHover: (vid: string | null) => void;
}) {
  const lit = phase === "lit";
  const ring =
    phase === "scan"
      ? "ring-2 ring-accent/80"
      : lit && after === "released"
        ? "ring-2 ring-pass/70"
        : lit && (after === "implemented" || live)
          ? "ring-2 ring-accent/80"
          : lit
            ? "ring-2 ring-gold shadow-glow-gold"
            : "ring-1 ring-line-2";
  const slot = lit && hit;
  const badge = lit && (after || live);
  return (
    <button
      type="button"
      onClick={() => onOpen(cell.variant_id)}
      onMouseEnter={() => onHover(cell.variant_id)}
      onMouseLeave={() => onHover(null)}
      onFocus={() => onHover(cell.variant_id)}
      onBlur={() => onHover(null)}
      aria-label={`${vidWords(cell.variant_id)} · ${cell.version ?? "–"} · ${cell.verdict ?? "not verified"}${affected ? " · affected" : ""}`}
      className={cn(
        "relative shrink-0 cursor-pointer rounded-[3px] bg-paper shadow-artwork transition-[opacity,transform,box-shadow,filter] duration-300 ease-out hover:z-10 hover:-translate-y-0.5 focus-visible:z-10",
        ring,
        phase === "dim" && "opacity-35 saturate-[.6] hover:opacity-90 hover:saturate-100 light:opacity-45",
      )}
      style={{ width: w, height: h }}
    >
      <AnimatePresence initial={false}>
        <motion.img
          key={cell.thumb ?? cell.variant_id}
          src={cell.thumb ?? undefined}
          alt=""
          draggable={false}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
          className="absolute inset-0 size-full rounded-[3px] object-cover"
        />
      </AnimatePresence>
      {/* the element that changes (Label-BOM slot of the EC REP / EU REP mark) */}
      <AnimatePresence>
        {slot && (
          <motion.span
            key="slot"
            aria-hidden
            initial={{ opacity: 0, scale: 1.8 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.38, ease: [0.22, 1, 0.36, 1] }}
            className={cn(
              "absolute rounded-[2px] border-[1.5px]",
              after === "released" ? "border-pass bg-pass/15" : after || live ? "border-accent bg-accent/15" : "border-gold bg-gold/20",
            )}
            style={{ left: `${hit.x * 100}%`, top: `${hit.y * 100}%`, width: `${hit.w * 100}%`, height: `${hit.h * 100}%` }}
          />
        )}
      </AnimatePresence>
      {/* recompile in progress: a scan line runs over the label until the Verify agent has seen it */}
      {working && lit && live !== "verified" && (
        <span aria-hidden className="absolute inset-0 overflow-hidden rounded-[3px]">
          <span className="absolute inset-x-0 top-0 h-full animate-scan bg-linear-to-b from-transparent via-accent/25 to-transparent" />
        </span>
      )}
      <AnimatePresence>
        {badge && (
          <motion.span
            key={`${after}-${live}`}
            initial={{ opacity: 0, scale: 0.6, y: 2 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ type: "spring", stiffness: 500, damping: 30 }}
            className={cn(
              "absolute -top-2 -right-2 z-[1] inline-flex h-4 items-center gap-0.5 rounded-full bg-card px-1.5 text-[9.5px] leading-none font-semibold shadow-control ring-1",
              after === "released" ? "text-pass-2 ring-pass/45" : "text-accent-2 ring-accent/45",
            )}
          >
            v2
            {(after || live === "verified") && <Check className="size-2.5" strokeWidth={3.5} />}
          </motion.span>
        )}
      </AnimatePresence>
    </button>
  );
});

/* ------------------------------------------------------------------ traversal chain (graph path) */
function ChainNode({ lit, dot, children, className }: { lit: boolean; dot: string; children: React.ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full px-2 text-[11.5px] whitespace-nowrap ring-1 transition-all duration-300",
        lit ? "bg-tint/[.05] text-fg ring-line-3" : "text-fg-3 ring-line",
        className,
      )}
    >
      <i className={cn("size-1.5 rounded-full transition-opacity duration-300", !lit && "opacity-40")} style={{ background: dot }} />
      {children}
    </span>
  );
}

function Arrow({ lit }: { lit: boolean }) {
  return <ArrowRight className={cn("size-3 shrink-0 transition-colors duration-300", lit ? "text-fg-2" : "text-fg-4")} />;
}

/* ------------------------------------------------------------------ the map */
export function ImpactMap({
  cells,
  skus,
  markets,
  packs,
  impact,
  mode,
  noticeId,
  glyphFrom,
  playKey,
  implemented,
  released,
  live,
  implementing,
  onOpen,
  noImpactNote,
}: {
  cells: MapCell[];
  skus: { sku: string; label: string }[];
  markets: string[];
  packs: string[];
  impact: ImpactView | null;
  mode: MapMode;
  noticeId: string;
  glyphFrom?: Glyph | null;
  /** changes when the fan-out should play (a notice's impact becomes visible) */
  playKey: string | null;
  implemented: boolean;
  released: boolean;
  live: Map<string, LiveState>;
  implementing: boolean;
  onOpen: (vid: string) => void;
  noImpactNote?: string;
}) {
  const wellRef = useRef<HTMLDivElement>(null);
  const [wellW, setWellW] = useState(0);
  const inView = useInView(wellRef, { amount: 0.35 });
  const [hover, setHover] = useState<string | null>(null);

  useLayoutEffect(() => {
    const el = wellRef.current;
    if (!el) return;
    const measure = () => setWellW(el.clientWidth);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const affected = useMemo(() => new Set(mode === "impact" ? (impact?.variants ?? []) : []), [mode, impact?.variants]);
  const skuIds = useMemo(() => skus.map((s) => s.sku), [skus]);
  const sched = useMemo(() => buildSchedule(cells, markets, packs, skuIds, affected), [cells, markets, packs, skuIds, affected]);
  const t = useFanout(mode === "impact" ? playKey : null, sched.total, inView);

  /* geometry: true relative size of the labels (Unit 100 mm, Box and Shipper 150 mm wide) */
  const packMm = useMemo(() => {
    const out: Record<string, [number, number]> = {};
    for (const p of packs) {
      const mm = cells.filter((c) => c.pack === p && c.mm).map((c) => c.mm!);
      out[p] = [Math.max(40, ...mm.map((m) => m[0])), Math.max(30, ...mm.map((m) => m[1]))];
    }
    return out;
  }, [cells, packs]);
  const groupMm = packs.reduce((s, p) => s + packMm[p][0], 0);
  const maxHmm = Math.max(...packs.map((p) => packMm[p][1]));
  const inner = Math.max(0, wellW - 24); // p-3
  const avail = inner - LABEL_W - (markets.length - 1) * GROUP_GAP - markets.length * (packs.length - 1) * CELL_GAP;
  const scale = wellW ? Math.min(MAX_SCALE, Math.max(0.2, avail / (markets.length * groupMm))) : 0.5;
  const rowH = Math.round(maxHmm * scale);
  const packW = (p: string) => Math.round(packMm[p][0] * scale);
  const groupW = packs.reduce((s, p) => s + packW(p), 0) + (packs.length - 1) * CELL_GAP;

  const byKey = useMemo(() => new Map(cells.map((c) => [`${c.sku}|${c.market}|${c.pack}`, c])), [cells]);
  const phaseOf = (c: MapCell): Phase => {
    if (mode === "idle" || mode === "tracing") return "base";
    if (mode === "none") return "dim";
    const at = sched.at.get(c.variant_id) ?? 0;
    if (t >= at) return affected.has(c.variant_id) ? "lit" : "dim";
    if (t >= at - LEAD) return "scan";
    return "base";
  };

  const lit = mode === "impact" ? [...affected].filter((v) => (sched.at.get(v) ?? 0) <= t).length : 0;
  const total = impact?.total ?? cells.length;
  const after = released ? "released" : implemented ? "implemented" : null;
  const chainLit = (i: number) => mode === "impact" && t >= i * CHAIN_STEP;
  const settled = t === Number.POSITIVE_INFINITY;
  const hovered = hover ? cells.find((c) => c.variant_id === hover) : undefined;

  return (
    <section id="rw-map" className="card-lit relative flex h-full min-w-0 scroll-mt-20 flex-col">
      {/* header: the number + per-market meters */}
      <header className="flex items-end justify-between gap-x-6 gap-y-3 px-5 pt-4">
        <div className="min-w-0 flex-1">
          <div className="label-xs flex items-center gap-1.5">
            <Network className="size-3.5" />
            Impact · knowledge-graph traversal
          </div>
          {mode === "impact" || mode === "none" ? (
            <div className="mt-1.5 flex items-baseline gap-2.5">
              <span
                key={settled && mode === "impact" ? "final" : "count"}
                className={cn(
                  "tnum text-[44px] leading-none font-semibold tracking-[-0.04em]",
                  mode === "impact" ? "text-gradient" : "text-fg-3",
                  settled && mode === "impact" && "animate-pop-in",
                )}
              >
                {mode === "impact" ? lit : 0}
              </span>
              <span className="text-[15px] font-medium text-fg-3">
                of <span className="tnum">{total}</span> labels affected
              </span>
              <AnimatePresence>
                {mode === "impact" && settled && impact && (
                  <motion.span initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.3 }}>
                    <Pill tone="gold" className="ml-1">
                      {markets.filter((m) => (impact.by_market as Record<string, number>)[m]).join(" · ") || "none"} only
                    </Pill>
                  </motion.span>
                )}
              </AnimatePresence>
            </div>
          ) : (
            <div className="mt-1.5 flex min-h-[44px] items-center gap-3">
              {mode === "tracing" ? (
                <span className="grid size-9 place-items-center rounded-full bg-accent-soft ring-1 ring-accent/40">
                  <ScanSearch className="size-4 animate-pulse text-accent-2" />
                </span>
              ) : (
                <span className="grid size-9 place-items-center rounded-full bg-tint/[.04] ring-1 ring-line-2">
                  <Network className="size-4 text-fg-3" />
                </span>
              )}
              <div className="min-w-0">
                <div className="text-[17px] leading-tight font-semibold tracking-[-0.01em] text-fg">
                  {mode === "tracing" ? `Reading ${noticeId} …` : "Not traced yet"}
                </div>
                <div className="mt-0.5 text-[13px] text-fg-3">
                  {mode === "tracing"
                    ? "the graph traversal follows the validated delta"
                    : `Analyse ${noticeId} — the graph then lights up every label it touches`}
                </div>
              </div>
            </div>
          )}
          {mode === "none" && <p className="mt-1.5 text-[12.5px] text-fg-3">{noImpactNote ?? `${noticeId} changes no label content`}</p>}
        </div>
        <ul className="flex shrink-0 items-end gap-4 pb-1" aria-label="Affected labels per market">
          {markets.map((m) => {
            const all = cells.filter((c) => c.market === m).length;
            const n = mode === "impact" ? cells.filter((c) => c.market === m && affected.has(c.variant_id) && (sched.at.get(c.variant_id) ?? 0) <= t).length : 0;
            const [a, b] = sched.windows[m] ?? [0, 0];
            const active = mode === "impact" && t >= a && t < b;
            return (
              <li key={m} className="w-[72px]" title={MARKET_WORD[m] ?? m}>
                <div className="flex items-baseline justify-between text-[12px]">
                  <span className={cn("font-semibold transition-colors", active ? "text-accent-2" : n ? "text-fg" : "text-fg-3")}>{m}</span>
                  <span className="tnum text-fg-3">
                    <b className={cn("font-semibold", n ? "text-fg" : "text-fg-3")}>{mode === "impact" || mode === "none" ? n : "–"}</b>/{all}
                  </span>
                </div>
                <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-tint/[.07]">
                  <div className="h-full origin-left rounded-full bg-gold transition-transform duration-150 ease-out" style={{ transform: `scaleX(${all ? n / all : 0})` }} />
                </div>
              </li>
            );
          })}
        </ul>
      </header>

      {/* the light table: 5 sizes x 3 markets x 3 pack levels, every label at true relative size */}
      <div className="px-5 pt-3.5">
        <div ref={wellRef} className="relative overflow-hidden rounded-xl bg-well bg-dots p-3 ring-1 ring-line">
          <div className="mx-auto" style={{ width: LABEL_W + markets.length * groupW + (markets.length - 1) * GROUP_GAP }}>
            <div className="flex" style={{ paddingLeft: LABEL_W }}>
              {markets.map((m, mi) => {
                const n = impact && mode === "impact" ? ((impact.by_market as Record<string, number>)[m] ?? 0) : 0;
                const [a, b] = sched.windows[m] ?? [0, 0];
                const active = mode === "impact" && t >= a && t < b;
                return (
                  <div key={m} style={{ width: groupW, marginLeft: mi ? GROUP_GAP : 0 }} className="min-w-0">
                    <div
                      className={cn(
                        "flex items-center gap-1.5 border-b pb-1 text-[11.5px] font-medium transition-colors duration-300",
                        active ? "border-accent/60 text-accent-2" : n && t >= a ? "border-gold/60 text-gold-2" : "border-line-2 text-fg-2",
                      )}
                    >
                      <span className="font-semibold">{m}</span>
                      <span className="truncate text-fg-3">{MARKET_WORD[m]}</span>
                    </div>
                    <div className="mt-1 flex" style={{ gap: CELL_GAP }}>
                      {packs.map((p) => (
                        <span key={p} style={{ width: packW(p) }} className="truncate text-center text-[10.5px] text-fg-3">
                          {packWord(p)}
                        </span>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
            {skus.map((s) => (
              <div key={s.sku} className="flex items-center" style={{ height: rowH, marginTop: ROW_GAP }}>
                <div style={{ width: LABEL_W }} className="tnum shrink-0 text-[11.5px] font-medium text-fg-3" title={`${s.sku} · ${s.label}`}>
                  {diameter(s.label)}
                </div>
                {markets.map((m, mi) => (
                  <div key={m} className="flex items-center" style={{ width: groupW, marginLeft: mi ? GROUP_GAP : 0, gap: CELL_GAP }}>
                    {packs.map((p) => {
                      const c = byKey.get(`${s.sku}|${m}|${p}`);
                      const mm = packMm[p];
                      const w = c?.mm ? Math.round(c.mm[0] * scale) : packW(p);
                      const h = c?.mm ? Math.round(c.mm[1] * scale) : Math.round(mm[1] * scale);
                      return (
                        <div key={p} className="flex items-center justify-center" style={{ width: packW(p), height: rowH }}>
                          {c ? (
                            <Cell
                              cell={c}
                              w={w}
                              h={h}
                              phase={phaseOf(c)}
                              affected={affected.has(c.variant_id)}
                              hit={impact?.hits[c.variant_id]}
                              after={affected.has(c.variant_id) ? after : null}
                              live={live.get(c.variant_id)}
                              working={implementing}
                              onOpen={onOpen}
                              onHover={setHover}
                            />
                          ) : (
                            <span className="rounded-[3px] border border-dashed border-line-2" style={{ width: w, height: h }} />
                          )}
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>
            ))}
          </div>

          {/* the Reg-Watch agent is reading the notice: one scan line runs over the wall */}
          {mode === "tracing" && (
            <span aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden rounded-xl">
              <span className="absolute inset-x-0 top-0 h-full animate-scan bg-linear-to-b from-transparent via-accent/20 to-transparent" />
            </span>
          )}
          <AnimatePresence>
            {mode === "tracing" && (
              <motion.div
                key="tracing"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 4 }}
                transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
                className="pointer-events-none absolute inset-x-0 bottom-3 flex justify-center px-3"
              >
                <span className="inline-flex max-w-[92%] items-center gap-2 rounded-full border border-line-2 bg-overlay/95 px-3.5 py-1.5 text-[12.5px] text-fg-2 shadow-overlay backdrop-blur">
                  <ScanSearch className="size-3.5 shrink-0 text-accent-2" />
                  <span className="truncate">Reg-Watch agent is reading {noticeId} …</span>
                </span>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      {/* footer: the traversal as a typed graph path + machine time; hovering a label shows its facts here */}
      <footer className="mt-auto flex min-h-[48px] items-center gap-3 px-5 pt-3 pb-3.5">
        <AnimatePresence mode="wait" initial={false}>
          {hovered ? (
            <motion.div
              key="hover"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.12 }}
              className="flex min-w-0 items-center gap-2 text-[12.5px]"
            >
              <span className="mono text-fg">{hovered.variant_id}</span>
              <span className="text-fg-3">·</span>
              <span className="mono text-fg-2">{hovered.version}</span>
              <span className="text-fg-3">·</span>
              <span className="text-fg-2">{hovered.mm ? `${hovered.mm[0]} × ${hovered.mm[1]} mm` : "–"}</span>
              <span className="text-fg-3">·</span>
              <span className={cn(hovered.verdict === "PASS" ? "text-pass-2" : "text-fg-2")}>{hovered.verdict ?? "not verified"}</span>
              {affected.has(hovered.variant_id) && impact?.hits[hovered.variant_id] && (
                <span className="truncate text-fg-3">
                  · element <span className="mono text-fg-2">{impact.hits[hovered.variant_id].element}</span>
                </span>
              )}
            </motion.div>
          ) : (
            <motion.div
              key="chain"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.12 }}
              className="flex min-w-0 flex-1 items-center gap-1.5 overflow-hidden"
            >
              <ChainNode lit={chainLit(0)} dot="var(--color-accent)">
                Notice <b className="mono font-medium">{noticeId}</b>
              </ChainNode>
              <Arrow lit={chainLit(1)} />
              <ChainNode lit={chainLit(1)} dot="var(--color-series-4)">
                Symbol <b className="mono font-medium">{impact?.symbol ?? "5.1.2"}</b>
                {glyphFrom && <GlyphTile glyph={glyphFrom} size="xs" className="ml-0.5 h-4 px-0.5 shadow-none max-2xl:hidden" />}
              </ChainNode>
              <Arrow lit={chainLit(2)} />
              <ChainNode lit={chainLit(2)} dot="var(--color-gold)" className="min-w-0 shrink">
                Element <b className="mono min-w-0 truncate font-medium">{Object.keys(impact?.element_types ?? { authorised_rep: 0 })[0]}</b>
              </ChainNode>
              <Arrow lit={chainLit(3)} />
              <ChainNode lit={chainLit(3)} dot="var(--color-fg-3)">
                Labels
                {mode === "impact" && impact ? <span className="tnum text-fg-3">× {impact.variant_count}</span> : null}
              </ChainNode>
              {mode === "impact" && impact && (
                <Tip content={<span className="mono text-[12px] text-fg">{impact.graph_query}</span>}>
                  <span className="ml-auto inline-flex shrink-0 cursor-help items-center gap-1 pl-2 text-[12px] text-fg-3">
                    <span className="tnum mono text-fg-2">{impact.machine_ms} ms</span>
                    <span className="max-2xl:hidden">graph query</span>
                  </span>
                </Tip>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </footer>
    </section>
  );
}
