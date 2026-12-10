"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { ChartBar, ChevronRight, Table2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Pill } from "@/components/ui/pill";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { GATE_VARS, GROUP, exactPct, int, lbPct, pct } from "./format";
import type { ClassRow, ClassSet, Gate, Pooled } from "./types";

/* ------------------------------------------------------------------ scale (linear, honest: the axis starts at 96.5 %) */
const X0 = 0.965;
const X1 = 1.0;
const TICKS = [0.97, 0.98, 0.99, 1.0];
const pos = (v: number) => Math.max(0, Math.min(100, ((v - X0) / (X1 - X0)) * 100));
const EASE = [0.22, 1, 0.36, 1] as const;
/** order of the groups: everything of critical severity first (main, then hold-out), the not-gated group last */
const ORDER: ClassSet[] = ["critical", "holdout", "major"];

/** label | track | value - every row and the overlay share this template, so the gate line meets every bar */
const COLS = "grid grid-cols-[minmax(0,290px)_minmax(0,1fr)_62px] gap-x-4";
/** the gate label sits on top of the line like a flag; the line starts right under it */
const FLAG_H = 16;

/**
 * The signature, choreographed once per visit (seconds): the gate flag pops in, the gold go-live gate line draws top
 * to bottom, then row by row each dot slides in from the axis start to its observed recall and its lower-bound bar
 * grows out of the dot. Every mark is a motion value, so hover / tab switches interrupt it cleanly.
 */
const T = { flag: 0.22, gate: 0.3, gateDur: 0.8, zone: 0.95, rows: 0.48, step: 0.014, slide: 0.62, lag: 0.36, bar: 0.46 };
const timing = (i: number) => {
  const dot = T.rows + i * T.step;
  return { dot, bar: dot + T.lag };
};

type Hover = { kind: "class"; row: ClassRow } | { kind: "pooled"; p: Pooled } | null;

export function ForestCard({
  classes,
  pooled,
  gate,
  onSelect,
}: {
  classes: ClassRow[];
  pooled: Pooled[];
  gate: Gate;
  onSelect: (id: string) => void;
}) {
  const [view, setView] = useState("plot");
  const [hover, setHover] = useState<Hover>(null);
  const [introDone, setIntroDone] = useState(false);
  const done = useCallback(() => setIntroDone(true), []);
  return (
    <section
      className={cn(
        "card-lit relative flex h-full min-w-0 flex-col overflow-hidden",
        GATE_VARS,
        // soft glow under the gated pooled bar: dark only (a glow reads as smudge on white)
        "[--crit-glow:0_0_14px_-3px_var(--color-series-1)] light:[--crit-glow:none]",
      )}
    >
      <Tabs
        value={view}
        onValueChange={(v) => {
          setView(v);
          setHover(null);
        }}
        className="flex min-h-0 flex-1 flex-col"
      >
        <header className="flex items-start justify-between gap-5 px-5 pt-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-[15px] leading-6 font-semibold tracking-[-0.01em] text-fg">Recall per seeded-defect class</h2>
            <Caption hover={view === "plot" ? hover : null} gate={gate} />
          </div>
          <TabsList variant="pill" aria-label="View" className="shrink-0">
            <TabsTrigger value="plot">
              <ChartBar />
              Plot
            </TabsTrigger>
            <TabsTrigger value="table">
              <Table2 />
              Table
            </TabsTrigger>
          </TabsList>
        </header>
        <TabsContent value="plot" className="flex min-h-0 flex-1 flex-col">
          <ForestPlot
            classes={classes}
            pooled={pooled}
            gate={gate}
            onSelect={onSelect}
            hover={hover}
            setHover={setHover}
            intro={!introDone}
            onIntroDone={done}
          />
        </TabsContent>
        <TabsContent value="table" className="min-h-0 flex-1 px-5 pt-3 pb-4">
          <ClassTables classes={classes} onSelect={onSelect} />
        </TabsContent>
      </Tabs>
    </section>
  );
}

/* ------------------------------------------------------------------ live caption: the encoding, or the hovered row */
function Caption({ hover, gate }: { hover: Hover; gate: Gate }) {
  let key = "idle";
  let body: React.ReactNode;
  if (hover?.kind === "class") {
    const r = hover.row;
    key = r.id;
    // only the title may truncate - the numbers and the hint always stay readable (the row shows the title too)
    body = (
      <>
        <span className="min-w-0 truncate">
          <span className="mono text-fg">{r.id}</span> <span className="text-fg">{r.title}</span>
        </span>
        <span className="shrink-0">
          <Sep />
          <span className="tnum">
            {r.caught} / {r.n} caught · LB <b className="font-semibold text-fg">{exactPct(r.lb)}</b>
          </span>
          <Sep />
          {r.markets.join(" · ")}
          <span className="text-accent-2"> · click for the proof</span>
        </span>
      </>
    );
  } else if (hover?.kind === "pooled") {
    const p = hover.p;
    const set = p.key as ClassSet;
    key = `pooled-${p.key}`;
    // the row already shows the counts; the caption adds the exact bounds at both levels and the verdict
    body = (
      <>
        <span className="min-w-0 truncate text-fg">{GROUP[set]?.label ?? p.label}, pooled</span>
        <span className="shrink-0">
          <Sep />
          <span className="tnum">
            labels LB <b className="font-semibold text-fg">{exactPct(p.lb)}</b>
            {p.artwork && (
              <>
                {" "}
                · artworks LB <b className="font-semibold text-fg">{exactPct(p.artwork.lb)}</b>
              </>
            )}
          </span>
          <Sep />
          {p.gated ? ((p.lb ?? 0) >= gate.recall_target ? "clears the gate" : "below the gate") : "not gated"}
        </span>
      </>
    );
  } else {
    body = <>Dot = observed recall · bar = exact one-sided 95 % lower bound · hover or click a class</>;
  }
  return (
    <div className="relative mt-px h-[18px] overflow-hidden" aria-live="polite">
      <AnimatePresence initial={false} mode="popLayout">
        <motion.p
          key={key}
          className={cn(
            "text-[12.5px] leading-[18px] text-fg-3",
            hover ? "flex min-w-0 items-baseline whitespace-nowrap" : "truncate",
          )}
          initial={{ opacity: 0, y: 5 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -5 }}
          transition={{ duration: 0.16, ease: EASE }}
        >
          {body}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}

const Sep = () => <span className="px-1 text-fg-4">·</span>;

/* ================================================================== the plot */
function ForestPlot({
  classes,
  pooled,
  gate,
  onSelect,
  hover,
  setHover,
  intro,
  onIntroDone,
}: {
  classes: ClassRow[];
  pooled: Pooled[];
  gate: Gate;
  onSelect: (id: string) => void;
  hover: Hover;
  setHover: (h: Hover) => void;
  /** play the entrance choreography (only the first time the plot mounts on this visit) */
  intro: boolean;
  onIntroDone: () => void;
}) {
  const reduce = useReducedMotion() ?? false;
  // captured at mount: switching Plot -> Table -> Plot shows the final state, it does not replay
  const [play] = useState(() => intro && !reduce);
  useEffect(() => onIntroDone(), [onIntroDone]);

  const groups = useMemo(
    () => ORDER.map((s) => ({ set: s, rows: classes.filter((c) => c.set === s) })).filter((g) => g.rows.length),
    [classes],
  );
  const pooledRows = ORDER.map((k) => pooled.find((p) => p.key === k)).filter((p): p is Pooled => !!p);
  const gx = pos(gate.recall_target);
  const perClass = gate.per_class_n;

  let order = 0; // stagger index across the whole plot, top to bottom
  const next = () => order++;

  return (
    <div className="relative mt-0.5 px-5 pb-2" onMouseLeave={() => setHover(null)}>
      {/* ---------- overlay: go-live zone, gridlines, the gold gate line (shares the row grid) */}
      <div className={cn(COLS, "pointer-events-none absolute inset-x-5 bottom-2")} style={{ top: FLAG_H }} aria-hidden>
        <span />
        <div className="relative">
          <div className="absolute inset-y-0 left-0 right-2">
            <motion.div
              className="absolute inset-y-0 -right-2 rounded-r-md"
              style={{
                left: `${gx}%`,
                background:
                  "linear-gradient(90deg, color-mix(in srgb, var(--gate) 13%, transparent), color-mix(in srgb, var(--gate) 3%, transparent))",
              }}
              initial={play ? { opacity: 0 } : false}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.7, delay: T.zone }}
            />
            {TICKS.map((t) => (
              <span key={t} className="absolute inset-y-0 w-px bg-tint/[.05]" style={{ left: `${pos(t)}%` }} />
            ))}
            <motion.span
              className="absolute inset-y-0 w-[2px] -translate-x-1/2 rounded-full"
              style={{ left: `${gx}%`, background: "var(--gate)", boxShadow: "var(--gate-glow)", originY: 0 }}
              initial={play ? { scaleY: 0 } : false}
              animate={{ scaleY: 1 }}
              transition={{ duration: T.gateDur, ease: [0.65, 0, 0.35, 1], delay: T.gate }}
            />
          </div>
        </div>
        <span />
      </div>

      {/* ---------- axis (top): the gate flag + ticks */}
      <div className={COLS} style={{ height: 33 }}>
        <div className="flex items-end">
          <span className="text-[11.5px] leading-4 text-fg-3">Recall · linear axis from {pct(X0)}</span>
        </div>
        <div className="relative">
          <div className="absolute inset-0 right-2">
            <motion.span
              className="absolute top-0 -translate-x-1/2 rounded-full border border-gold-line bg-[color-mix(in_srgb,var(--color-gold)_14%,var(--color-card))] px-2 text-[10.5px] leading-[14px] font-semibold tracking-[.05em] whitespace-nowrap text-gold-2 uppercase"
              style={{ left: `${gx}%` }}
              initial={play ? { opacity: 0, y: -5 } : false}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.36, ease: EASE, delay: T.flag }}
            >
              Go-live gate {pct(gate.recall_target)}
            </motion.span>
            {TICKS.map((t) => (
              <span
                key={t}
                className={cn("tnum absolute bottom-0 text-[11.5px] leading-4 whitespace-nowrap text-fg-3", t === 1 ? "-translate-x-full" : "-translate-x-1/2")}
                style={{ left: `${pos(t)}%` }}
              >
                {pct(t, 0)}
              </span>
            ))}
          </div>
        </div>
        <div className="flex items-end justify-end">
          <span className="text-[11.5px] leading-4 text-fg-3">95 % LB</span>
        </div>
      </div>

      {/* ---------- pooled groups */}
      <SectionLabel
        className="mt-0.5"
        legend={
          <span className="inline-flex items-center gap-3 normal-case tracking-normal">
            <span className="inline-flex items-center gap-1.5">
              <i className="h-[5px] w-4 rounded-full bg-fg-3" /> labels
            </span>
            <span className="inline-flex items-center gap-1.5">
              <i className="w-4 border-t-[1.5px] border-dashed border-fg-3" /> artworks (cluster)
            </span>
          </span>
        }
      >
        Pooled
      </SectionLabel>
      {pooledRows.map((p) => (
        <PooledRow
          key={p.key}
          p={p}
          i={next()}
          play={play}
          gate={gate}
          active={hover?.kind === "pooled" && hover.p.key === p.key}
          onHover={setHover}
        />
      ))}

      {/* ---------- per class */}
      {groups.map((g) => {
        const misses = g.rows.reduce((s, r) => s + r.misses, 0);
        const n = g.rows[0]?.n ?? 0;
        const each = g.rows.every((r) => r.n === n) ? ` × ${n}` : "";
        const name = g.set === "major" ? "Major / policy" : GROUP[g.set].label;
        const note =
          g.set === "critical"
            ? `one class alone: n = ${perClass} → LB ${lbPct(gate.per_class_lb_zero_miss)} · the gate is on the pooled set`
            : g.set === "holdout"
              ? "kept out of development · not gated"
              : "company policy · not gated";
        return (
          <div key={g.set}>
            <SectionLabel keyFor={g.set} note={note} gx={gx} play={play} noteDelay={timing(order).bar + 0.2}>
              {`${name} · ${g.rows.length}${each} · ${misses} missed`}
            </SectionLabel>
            {g.rows.map((r) => (
              <ClassLine
                key={r.id}
                row={r}
                i={next()}
                play={play}
                active={hover?.kind === "class" && hover.row.id === r.id}
                onHover={setHover}
                onSelect={onSelect}
              />
            ))}
          </div>
        );
      })}
    </div>
  );
}

/** Group heading row: name left; an optional note right-aligned against the gate line (inside the track). */
function SectionLabel({
  children,
  keyFor,
  legend,
  note,
  gx = 0,
  play = false,
  noteDelay = 0,
  className,
}: {
  children: React.ReactNode;
  keyFor?: ClassSet;
  legend?: React.ReactNode;
  note?: string;
  gx?: number;
  play?: boolean;
  noteDelay?: number;
  className?: string;
}) {
  const c = keyFor ? GROUP[keyFor].color : null;
  return (
    <div className={cn(COLS, "h-[18px] items-end pb-[2px]", className)}>
      <span className="relative z-[1] col-span-1 inline-flex min-w-0 items-center gap-2 text-[11px] leading-4 font-semibold tracking-[.06em] whitespace-nowrap text-fg-3 uppercase">
        {c && (
          <i
            className="size-[7px] shrink-0 rounded-full"
            style={keyFor === "holdout" ? { boxShadow: `inset 0 0 0 1.5px ${c}` } : { background: c }}
            aria-hidden
          />
        )}
        {children}
      </span>
      {legend ? (
        <span className="relative z-[1] flex text-[11px] leading-4 text-fg-3">{legend}</span>
      ) : note ? (
        <span className="relative h-4">
          <span className="absolute inset-0 right-2">
            <motion.span
              className="absolute top-0 -translate-x-full pr-2.5 text-[11px] leading-4 whitespace-nowrap text-fg-3"
              style={{ left: `${gx}%` }}
              initial={play ? { opacity: 0, x: -6 } : false}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.45, ease: EASE, delay: noteDelay }}
            >
              {note}
            </motion.span>
          </span>
        </span>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ rows */
function PooledRow({
  p,
  i,
  play,
  gate,
  active,
  onHover,
}: {
  p: Pooled;
  i: number;
  play: boolean;
  gate: Gate;
  active: boolean;
  onHover: (h: Hover) => void;
}) {
  const set = p.key as ClassSet;
  const color = GROUP[set].color;
  const hollow = set === "holdout";
  const rec = p.recall ?? 1;
  const lb = p.lb ?? rec;
  const t = timing(i);
  const clears = p.gated && lb >= gate.recall_target && (p.artwork?.lb ?? lb) >= gate.recall_target;
  const show = () => onHover({ kind: "pooled", p });
  return (
    <div
      tabIndex={0}
      onMouseEnter={show}
      onFocus={show}
      onBlur={() => onHover(null)}
      aria-label={`${GROUP[set].label} classes pooled: ${int(p.caught)} of ${int(p.n)} caught, 95 % lower bound ${exactPct(lb)}`}
      className={cn(
        COLS,
        "relative h-[27px] items-center rounded-md outline-none transition-colors duration-150 focus-visible:ring-1 focus-visible:ring-accent/60",
        active ? "bg-tint/[.05]" : "hover:bg-tint/[.03]",
        // the one gated row carries a faint wash of its series colour
        p.gated && !active && "bg-[color-mix(in_srgb,var(--color-series-1)_6%,transparent)]",
      )}
    >
      <div className="flex min-w-0 items-center gap-2.5 pl-0.5">
        <span className="size-2 shrink-0 rounded-full" style={hollow ? { boxShadow: `inset 0 0 0 1.5px ${color}` } : { background: color }} />
        <div className="min-w-0">
          <div className="truncate text-[12.5px] leading-[14px] font-medium text-fg">
            {set === "major" ? "Major / policy" : GROUP[set].label}
            <span className="tnum ml-1.5 text-[11.5px] font-normal text-fg-2">
              {int(p.caught)} / {int(p.n)} labels
            </span>
          </div>
          <div className="tnum truncate text-[11px] leading-[14px] text-fg-3">
            {p.classes} classes{p.artwork ? ` · ${int(p.artwork.caught_units)} / ${int(p.artwork.n_units)} artworks` : ""}
          </div>
        </div>
      </div>
      <div className="relative h-full">
        <div className="absolute inset-y-0 left-0 right-2">
          {clears && (
            <motion.span
              className="absolute top-[3px] -translate-x-full pr-3 text-[11.5px] leading-4 font-medium whitespace-nowrap text-fg-2"
              style={{ left: `${pos(gate.recall_target)}%` }}
              initial={play ? { opacity: 0, x: -8 } : false}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.5, ease: EASE, delay: t.bar + T.bar + 0.1 }}
            >
              both bounds clear the gate →
            </motion.span>
          )}
          {/* label level: thick bar, grows out of the dot towards its lower bound */}
          <motion.span
            className="absolute top-[7px] h-[6px] rounded-full"
            style={{
              left: `${pos(lb)}%`,
              right: `${100 - pos(rec)}%`,
              background: `linear-gradient(90deg, color-mix(in srgb, ${color} 62%, transparent), ${color})`,
              boxShadow: p.gated ? "var(--crit-glow)" : undefined,
              originX: 1,
            }}
            initial={play ? { scaleX: 0 } : false}
            animate={{ scaleX: 1 }}
            transition={{ duration: T.bar + 0.1, ease: EASE, delay: t.bar }}
          />
          {/* artwork (cluster) level: dashed line + tick at its bound */}
          {p.artwork && (
            <motion.span
              className="absolute top-[18.5px] h-0 border-t-[1.5px] border-dashed"
              style={{
                left: `${pos(p.artwork.lb)}%`,
                right: `${100 - pos(rec)}%`,
                borderColor: `color-mix(in srgb, ${color} 75%, transparent)`,
                originX: 1,
              }}
              initial={play ? { scaleX: 0 } : false}
              animate={{ scaleX: 1 }}
              transition={{ duration: T.bar + 0.1, ease: EASE, delay: t.bar + 0.1 }}
            >
              <span className="absolute -top-[4.5px] -left-px h-[8px] w-[1.5px] rounded-full" style={{ background: color }} />
            </motion.span>
          )}
          {/* the dot rides a full-width rail; the rail slides in from the axis start */}
          <motion.span
            className="absolute inset-0"
            initial={play ? { x: `-${pos(rec)}%`, opacity: 0 } : false}
            animate={{ x: "0%", opacity: 1 }}
            transition={{ x: { duration: T.slide, ease: EASE, delay: t.dot }, opacity: { duration: 0.18, delay: t.dot } }}
          >
            <motion.span
              className="absolute top-[10px] size-[11px] -translate-x-1/2 -translate-y-1/2 rounded-full"
              style={{
                left: `${pos(rec)}%`,
                background: hollow ? "var(--color-card)" : color,
                boxShadow: `0 0 0 2px var(--color-card)${hollow ? `, inset 0 0 0 2px ${color}` : ""}`,
              }}
              animate={{ scale: active ? 1.2 : 1 }}
              transition={{ duration: 0.16, ease: EASE }}
            />
          </motion.span>
        </div>
      </div>
      <motion.div
        className="text-right"
        initial={play ? { opacity: 0 } : false}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.3, delay: t.bar + 0.15 }}
      >
        <div className="tnum text-[12.5px] leading-[14px] font-semibold text-fg">{lbPct(lb)}</div>
        {p.artwork && <div className="tnum text-[11px] leading-[14px] text-fg-3">{lbPct(p.artwork.lb)}</div>}
      </motion.div>
    </div>
  );
}

function ClassLine({
  row,
  i,
  play,
  active,
  onHover,
  onSelect,
}: {
  row: ClassRow;
  i: number;
  play: boolean;
  active: boolean;
  onHover: (h: Hover) => void;
  onSelect: (id: string) => void;
}) {
  const color = GROUP[row.set].color;
  const rec = row.recall ?? 0;
  const lb = row.lb ?? rec;
  const hollow = row.set === "holdout";
  const t = timing(i);
  const show = () => onHover({ kind: "class", row });
  return (
    <button
      type="button"
      onMouseEnter={show}
      onFocus={show}
      onBlur={() => onHover(null)}
      onClick={() => onSelect(row.id)}
      aria-label={`${row.id} ${row.title}: ${row.caught} of ${row.n} caught, 95 % lower bound ${exactPct(lb)} — open the example proof`}
      title={`${row.id} ${row.title}`}
      className={cn(
        COLS,
        "group relative min-h-[14.5px] w-full cursor-pointer items-center rounded-[4px] text-left outline-none transition-colors duration-150 focus-visible:ring-1 focus-visible:ring-accent/60 active:bg-tint/[.09]",
        active ? "bg-tint/[.06]" : "hover:bg-tint/[.04]",
      )}
    >
      <span className="flex min-w-0 items-start gap-2 pl-0.5">
        <span className={cn("mono w-[26px] shrink-0 text-[11px] leading-[14.5px] transition-colors", active ? "text-fg" : "text-fg-3")}>{row.id}</span>
        {/* a long title wraps to a second line rather than being cut */}
        <span className={cn("line-clamp-2 text-[12px] leading-[14.5px] transition-colors", active ? "text-fg" : "text-fg-2 group-hover:text-fg")}>{row.title}</span>
      </span>
      <span className="relative h-full">
        <span className="absolute inset-y-0 left-0 right-2">
          {/* lower-bound bar: grows out of the dot towards the bound */}
          <motion.span
            className={cn("absolute top-1/2 h-[2px] -translate-y-1/2 rounded-full transition-opacity", active ? "opacity-100" : "opacity-75")}
            style={{ left: `${pos(lb)}%`, right: `${100 - pos(rec)}%`, background: color, originX: 1 }}
            initial={play ? { scaleX: 0 } : false}
            animate={{ scaleX: 1 }}
            transition={{ duration: T.bar, ease: EASE, delay: t.bar }}
          />
          <motion.span
            className="absolute top-1/2 h-[7px] w-[1.5px] -translate-y-1/2 rounded-full"
            style={{ left: `${pos(lb)}%`, background: color }}
            initial={play ? { opacity: 0 } : false}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.2, delay: t.bar + T.bar * 0.75 }}
          />
          <motion.span
            className="absolute inset-0"
            initial={play ? { x: `-${pos(rec)}%`, opacity: 0 } : false}
            animate={{ x: "0%", opacity: 1 }}
            transition={{ x: { duration: T.slide, ease: EASE, delay: t.dot }, opacity: { duration: 0.18, delay: t.dot } }}
          >
            <motion.span
              className="absolute top-1/2 size-[7px] -translate-x-1/2 -translate-y-1/2 rounded-full"
              style={{
                left: `${pos(rec)}%`,
                background: hollow ? "var(--color-card)" : color,
                boxShadow: `0 0 0 2px var(--color-card)${hollow ? `, inset 0 0 0 1.5px ${color}` : ""}`,
              }}
              animate={{ scale: active ? 1.4 : 1 }}
              transition={{ duration: 0.16, ease: EASE }}
            />
          </motion.span>
        </span>
      </span>
      <motion.span
        className={cn("tnum flex items-center justify-end gap-0.5 text-[12px] leading-[14.5px] transition-colors", active ? "text-fg" : "text-fg-2")}
        initial={play ? { opacity: 0 } : false}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.3, delay: t.bar + 0.1 }}
      >
        {lbPct(lb)}
        <ChevronRight className={cn("-mr-1 size-3 text-fg-3 transition-opacity", active ? "opacity-100" : "opacity-0 group-hover:opacity-100")} />
      </motion.span>
    </button>
  );
}

/* ================================================================== table view (Tabs: main / hold-out) */
function ClassTables({ classes, onSelect }: { classes: ClassRow[]; onSelect: (id: string) => void }) {
  const main = classes.filter((c) => c.group === "main");
  const hold = classes.filter((c) => c.group === "holdout");
  const cols: Column<ClassRow>[] = [
    { key: "id", header: "Class", mono: true, nowrap: true, width: 64, render: (r) => <span className="text-fg">{r.id}</span> },
    { key: "title", header: "Seeded defect", strong: true },
    {
      key: "severity",
      header: "Severity",
      nowrap: true,
      render: (r) => (
        <Pill size="sm" tone={r.severity === "critical" ? "info" : "neutral"} dot={false}>
          {r.severity}
        </Pill>
      ),
    },
    { key: "markets", header: "Markets", nowrap: true, render: (r) => <span className="text-fg-3">{r.markets.join(" · ")}</span> },
    { key: "n", header: "n", align: "right", width: 56 },
    { key: "caught", header: "Caught", align: "right", width: 70 },
    { key: "recall", header: "Recall", align: "right", width: 72, render: (r) => pct(r.recall) },
    { key: "lb", header: "95 % LB", align: "right", width: 84, render: (r) => <span className="font-medium text-fg">{lbPct(r.lb)}</span> },
    {
      key: "extra",
      header: "Extra checks",
      align: "right",
      width: 100,
      render: (r) => (r.extra_checks_per_caught == null ? "–" : r.extra_checks_per_caught.toFixed(2)),
    },
  ];
  return (
    <Tabs defaultValue="main" className="flex h-full flex-col">
      <TabsList className="mb-3">
        <TabsTrigger value="main">
          Main classes <span className="tnum text-fg-3">{main.length}</span>
        </TabsTrigger>
        <TabsTrigger value="holdout">
          Hold-out <span className="tnum text-fg-3">{hold.length}</span>
        </TabsTrigger>
      </TabsList>
      <TabsContent value="main">
        <DataTable columns={cols} rows={main} rowKey={(r) => r.id} onRowClick={(r) => onSelect(r.id)} dense maxHeight={474} />
      </TabsContent>
      <TabsContent value="holdout" className="space-y-3">
        <DataTable columns={cols} rows={hold} rowKey={(r) => r.id} onRowClick={(r) => onSelect(r.id)} dense />
        <p className="max-w-3xl text-[13px] leading-relaxed text-fg-2">
          Hold-out classes were excluded from the development runs (they were also seeded in earlier final-mode runs). They use
          the same check families as D02 (GS1 HRI) and D05 (symbol presence), so they show that those generic checks
          generalise to a new mutation — not independent adversarial tests. The QA set 2 before-fix result is the honest
          generalisation evidence.
        </p>
        <p className="text-[12.5px] text-fg-3">
          Extra checks = further failing checks per caught label, besides the expected ones. Lower bounds are rounded down.
        </p>
      </TabsContent>
    </Tabs>
  );
}
