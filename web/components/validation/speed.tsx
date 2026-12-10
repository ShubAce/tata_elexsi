"use client";

import { motion, useInView, useReducedMotion } from "motion/react";
import { Gauge, Timer } from "lucide-react";
import { Fragment, useId, useMemo, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CountUp } from "@/components/ui/count-up";
import { EmptyState } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { Tip } from "@/components/ui/tooltip";
import { CHART, SERIES, axisProps, tooltipProps } from "@/lib/chart";
import { cn } from "@/lib/utils";
import { int, utcDate, utcStamp } from "./format";
import type { LanguageModelTimings, ShowcaseChange, ShowcaseTimings, Throughput, TimingStat } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;

/* ================================================================== throughput + linear scale projection */
const XS = Array.from({ length: 21 }, (_, i) => i * 5000);
const compact = (v: number) => (v === 0 ? "0" : `${v / 1000}K`);

export function ProjectionCard({ tp }: { tp: Throughput }) {
  const pj = tp.projection;
  const rv = pj.rate_reverify_s ?? 0;
  const rc = pj.rate_recompile_s ?? 0;
  const [size, setSize] = useState(pj.variants || 50000);
  const sliderId = useId();
  const reduce = useReducedMotion() ?? false;
  const chartRef = useRef<HTMLDivElement>(null);
  const seen = useInView(chartRef, { once: true, margin: "0px 0px -60px 0px" });
  const data = useMemo(() => XS.map((x) => ({ x, verify: (x * rv) / 60, recompile: (x * rc) / 60 })), [rv, rc]);
  const range = (r: [number, number] | null) => (r && pj.variants ? ([(r[0] * size) / pj.variants, (r[1] * size) / pj.variants] as const) : null);
  const vRange = range(pj.range.reverify_minutes);
  const cRange = range(pj.range.recompile_and_reverify_minutes);
  const vNow = (size * rv) / 60;
  const cNow = (size * rc) / 60;
  const workers = pj.workers ?? tp.pool_workers;
  const rg = (k: string) => {
    const r = tp.range[k];
    return r && r[1] > r[0] ? ` · range ${r[0].toFixed(3)}–${r[1].toFixed(3)}` : "";
  };

  return (
    <section className="card relative flex h-full min-w-0 flex-col">
      <header className="flex items-start gap-3 px-5 pt-4">
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-fg-2 ring-1 ring-line [&_svg]:size-4">
          <Gauge />
        </span>
        <div className="min-w-0">
          <h3 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">Throughput and scale projection</h3>
          <p className="mt-0.5 text-[13px] leading-snug text-fg-3">
            Measured per-label machine time on this laptop, median of {tp.repetitions} repetitions — extrapolated linearly
          </p>
        </div>
      </header>

      <div className="mx-5 mt-4 grid grid-cols-3 divide-x divide-line rounded-lg border border-line bg-canvas/30">
        <MiniStat
          label="Blind verify · 1 worker"
          value={tp.verify_s_per_label_1_worker}
          unit="s / label"
          sub={`median${rg("verify_s_per_label_1_worker")} · ${tp.verify_wall_s_per_label_pool?.toFixed(3) ?? "–"} s wall in a ${tp.pool_workers}-worker pool (${tp.speedup_verify}×)`}
        />
        <MiniStat
          label="Compile · 1 worker"
          value={tp.compile_s_per_label_1_worker}
          unit="s / label"
          sub={`median${rg("compile_s_per_label_1_worker")} · ${tp.compile_wall_s_per_label_pool?.toFixed(3) ?? "–"} s wall in the pool (${tp.speedup_compile}×)`}
        />
        <div className="min-w-0 px-4 py-3">
          <div className="text-[12px] font-medium text-fg-3">Compile by market · 1 worker</div>
          <ul className="mt-2 space-y-1.5">
            {tp.compile_by_market.map((m, i) => {
              const max = Math.max(...tp.compile_by_market.map((x) => x.s), 0.001);
              return (
                <li key={m.market} className="grid grid-cols-[24px_minmax(0,1fr)_44px] items-center gap-2 text-[12px]">
                  <span className="text-fg-2">{m.market}</span>
                  <span className="h-[5px] overflow-hidden rounded-full bg-tint/[.06]">
                    <motion.span
                      className="block h-full rounded-full bg-accent/80"
                      style={{ width: `${(100 * m.s) / max}%`, originX: 0 }}
                      initial={reduce ? false : { scaleX: 0 }}
                      whileInView={{ scaleX: 1 }}
                      viewport={{ once: true }}
                      transition={{ duration: 0.6, ease: EASE, delay: 0.15 + i * 0.06 }}
                    />
                  </span>
                  <span className="tnum text-right text-fg">{m.s.toFixed(2)} s</span>
                </li>
              );
            })}
          </ul>
        </div>
      </div>

      <div className="mt-4 flex items-center gap-5 px-5 text-[12px] text-fg-2">
        <span className="inline-flex items-center gap-2">
          <i className="h-[2px] w-4 rounded-full" style={{ background: SERIES[0] }} /> Re-verify only
        </span>
        <span className="inline-flex items-center gap-2">
          <i className="h-[2px] w-4 rounded-full" style={{ background: SERIES[1] }} /> Recompile + re-verify
        </span>
        <span className="ml-auto text-fg-3">minutes on {workers} workers</span>
      </div>
      <div ref={chartRef} className="h-[214px] px-2 pt-1">
        {seen && (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 14, right: 22, bottom: 0, left: 0 }}>
              <CartesianGrid stroke={CHART.grid} vertical={false} />
              <XAxis
                dataKey="x"
                type="number"
                domain={[0, 100000]}
                ticks={[0, 25000, 50000, 75000, 100000]}
                tickFormatter={compact}
                {...axisProps}
              />
              <YAxis width={44} tickFormatter={(v: number) => `${v}`} {...axisProps} axisLine={false} />
              <Tooltip
                {...tooltipProps}
                cursor={{ stroke: "var(--color-line-3)", strokeWidth: 1 }}
                labelFormatter={(v) => `${int(Number(v))} label variants`}
                formatter={(v, name) => [`${Number(v).toFixed(1)} min`, name === "verify" ? "Re-verify only" : "Recompile + re-verify"]}
              />
              <ReferenceLine x={size} stroke="var(--color-line-3)" strokeDasharray="3 4" />
              <Line
                type="linear"
                dataKey="recompile"
                stroke={SERIES[1]}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: CHART.surface }}
                isAnimationActive={!reduce}
                animationDuration={700}
                animationEasing="ease-out"
              />
              <Line
                type="linear"
                dataKey="verify"
                stroke={SERIES[0]}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: CHART.surface }}
                isAnimationActive={!reduce}
                animationDuration={700}
                animationBegin={120}
                animationEasing="ease-out"
              />
              <ReferenceDot x={size} y={cNow} r={5} fill={SERIES[1]} stroke={CHART.surface} strokeWidth={2} />
              <ReferenceDot x={size} y={vNow} r={5} fill={SERIES[0]} stroke={CHART.surface} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>

      <div className="mx-5 mt-2 mb-4 grid grid-cols-[minmax(0,1fr)_auto] items-end gap-x-6 gap-y-2 rounded-lg border border-line bg-canvas/30 px-4 py-3">
        <label htmlFor={sliderId} className="col-span-2 flex items-baseline justify-between text-[12.5px] text-fg-3">
          <span>Portfolio size</span>
          <span className="tnum text-[13px] font-medium text-fg">{int(size)} label variants</span>
        </label>
        <input
          id={sliderId}
          type="range"
          min={1000}
          max={100000}
          step={1000}
          value={size}
          onChange={(e) => setSize(Number(e.target.value))}
          className={cn(
            "col-span-2 h-5 w-full cursor-pointer appearance-none bg-transparent outline-none",
            "[&::-webkit-slider-runnable-track]:h-[4px] [&::-webkit-slider-runnable-track]:rounded-full [&::-webkit-slider-runnable-track]:bg-tint/[.1]",
            "[&::-webkit-slider-thumb]:-mt-[6px] [&::-webkit-slider-thumb]:size-4 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-white",
            "[&::-webkit-slider-thumb]:shadow-control [&::-webkit-slider-thumb]:ring-4 [&::-webkit-slider-thumb]:ring-accent/25 [&::-webkit-slider-thumb]:transition-transform [&::-webkit-slider-thumb]:duration-150",
            "hover:[&::-webkit-slider-thumb]:scale-110 active:[&::-webkit-slider-thumb]:scale-95 focus-visible:[&::-webkit-slider-thumb]:ring-accent/50",
            "[&::-moz-range-track]:h-[4px] [&::-moz-range-track]:rounded-full [&::-moz-range-track]:bg-tint/[.1] [&::-moz-range-thumb]:size-4 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-0 [&::-moz-range-thumb]:bg-white",
          )}
          aria-valuetext={`${int(size)} label variants`}
        />
        <div className="col-span-2 grid grid-cols-2 gap-4">
          <Readout color={SERIES[0]} label="Re-verify only" value={vNow} range={vRange} />
          <Readout color={SERIES[1]} label="Recompile + re-verify" value={cNow} range={cRange} />
        </div>
      </div>
      <p className="mt-auto border-t border-line px-5 py-3 text-[12.5px] text-fg-3">
        Machine time only — excludes I/O to a PLM / DAM system; human review dominates the real lead time.
      </p>
    </section>
  );
}

function MiniStat({ label, value, unit, sub }: { label: string; value: number | null; unit?: string; sub?: string }) {
  return (
    <div className="min-w-0 px-4 py-3">
      <div className="text-[12px] font-medium text-fg-3">{label}</div>
      <div className="mt-1.5 flex items-baseline gap-1">
        {value == null ? (
          <span className="text-[20px] leading-none font-semibold text-fg-3">–</span>
        ) : (
          <CountUp value={value} decimals={3} className="text-[20px] leading-none font-semibold tracking-[-0.02em] text-fg" />
        )}
        <span className="text-[12px] text-fg-3">{unit}</span>
      </div>
      {sub && <div className="mt-1.5 text-[11.5px] leading-snug text-fg-3">{sub}</div>}
    </div>
  );
}

function Readout({ color, label, value, range }: { color: string; label: string; value: number; range: readonly [number, number] | null }) {
  return (
    <div className="min-w-0">
      <div className="flex items-center gap-2 text-[12px] text-fg-3">
        <i className="size-2 rounded-full" style={{ background: color }} />
        {label}
      </div>
      <div className="mt-1 flex items-baseline gap-1.5">
        <span className="tnum text-[22px] leading-none font-semibold tracking-[-0.02em] text-fg">{value.toFixed(1)}</span>
        <span className="text-[12.5px] text-fg-3">min</span>
        {range && (
          <span className="tnum ml-1 text-[11.5px] text-fg-3">
            range {range[0].toFixed(1)}–{range[1].toFixed(1)}
          </span>
        )}
      </div>
    </div>
  );
}

/* ================================================================== measured machine time of the showcase changes */
const STEP_COLOR: Record<string, string> = {
  compile: SERIES[0],
  verify: SERIES[1],
  reverify_released: SERIES[2],
  redline: SERIES[3],
};
/** neutral steps (not one of the four named series): theme tokens, never a fifth hue */
const OTHER = "var(--color-fg-4)";
const COMBINED = "color-mix(in srgb, var(--color-fg-3) 80%, transparent)";

function stepParts(c: ShowcaseChange) {
  const main = c.steps.filter((s) => STEP_COLOR[s.key] || s.key === "proofs_verify_redline");
  const rest = c.steps.filter((s) => !STEP_COLOR[s.key] && s.key !== "proofs_verify_redline");
  const other = rest.reduce((a, s) => a + s.s, 0);
  const parts = main.map((s) => ({ key: s.key, label: s.label, s: s.s, color: STEP_COLOR[s.key] ?? COMBINED }));
  if (other > 0) parts.push({ key: "other", label: rest.map((r) => r.label.toLowerCase()).join(", "), s: other, color: OTHER });
  return parts;
}

export function ShowcaseCard({ data, loading }: { data?: ShowcaseTimings; loading: boolean }) {
  return (
    <section className="card relative flex h-full min-w-0 flex-col">
      <header className="flex items-start gap-3 px-5 pt-4">
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-fg-2 ring-1 ring-line [&_svg]:size-4">
          <Timer />
        </span>
        <div className="min-w-0">
          <h3 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">Machine time of the showcase changes</h3>
          <p className="mt-0.5 text-[13px] leading-snug text-fg-3">
            {data?.available
              ? `Median of ${data.runs} showcase runs with the same code · last ${utcStamp(data.measured_on)}`
              : "Median of the logged showcase runs"}
          </p>
        </div>
      </header>
      {loading && !data ? (
        <div className="space-y-4 px-5 py-5" aria-busy="true">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      ) : !data || !data.available ? (
        <EmptyState icon={<Timer />} title="No showcase timings yet">
          {data && !data.available ? data.message : "The timings could not be loaded."}
        </EmptyState>
      ) : (
        <ShowcaseBody data={data} />
      )}
    </section>
  );
}

function ShowcaseBody({ data }: { data: Extract<ShowcaseTimings, { available: true }> }) {
  const top = Math.max(...data.changes.map((c) => Math.max(c.max_s ?? 0, c.steps_total_s ?? 0, c.this_session?.total_s ?? 0)), 1);
  const scale = Math.ceil(top / 5) * 5;
  const legend = [
    { label: "Compile", color: SERIES[0] },
    { label: "Verify", color: SERIES[1] },
    { label: "Re-verify released v1", color: SERIES[2] },
    { label: "Redline", color: SERIES[3] },
    { label: "Proofs + verify + redline", color: COMBINED },
    { label: "Other", color: OTHER },
  ].filter((l) => data.changes.some((c) => stepParts(c).some((p) => p.color === l.color)));
  return (
    <>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 px-5 text-[11.5px] text-fg-2">
        {legend.map((l) => (
          <span key={l.label} className="inline-flex items-center gap-1.5">
            <i className="size-2 rounded-[2px]" style={{ background: l.color }} />
            {l.label}
          </span>
        ))}
      </div>
      <ul className="mt-3 flex-1 space-y-3.5 px-5">
        {data.changes.map((c, i) => (
          <ChangeRow key={c.id} c={c} scale={scale} i={i} />
        ))}
      </ul>
      {data.language_steps.length > 0 && (
        <div className="mx-5 mt-4 rounded-lg border border-line bg-canvas/30 px-4 py-3">
          {data.language_models && data.language_models.length > 0 ? (
            <LangCompare steps={data.language_steps} models={data.language_models} />
          ) : (
            <>
              <div className="mb-2 text-[12px] font-medium text-fg-3">Language steps · median and range</div>
              <LangSteps steps={data.language_steps} />
            </>
          )}
        </div>
      )}
      <p className="mt-4 border-t border-line px-5 py-3 text-[12.5px] text-fg-3">{data.variance_note}</p>
    </>
  );
}

function ChangeRow({ c, scale, i }: { c: ShowcaseChange; scale: number; i: number }) {
  const reduce = useReducedMotion() ?? false;
  const parts = stepParts(c);
  const total = parts.reduce((a, p) => a + p.s, 0) || 1;
  const width = ((c.steps_total_s ?? total) / scale) * 100;
  const markets = Object.entries(c.by_market)
    .map(([k, v]) => `${k} ${v}`)
    .join(" · ");
  const outcome = Object.entries(c.outcome)
    .map(([k, v]) => `${v} ${k}`)
    .join(" · ");
  const ses = c.this_session;
  return (
    <li>
      <div className="flex items-baseline justify-between gap-3">
        <div className="min-w-0">
          <span className="mono text-[12.5px] text-fg">{c.id}</span>
          <span className="mono ml-1.5 text-[11.5px] text-fg-3">{c.change_order}</span>
          <span className="ml-2 text-[13px] font-medium text-fg">{c.type_label}</span>
        </div>
        <div className="shrink-0 text-right">
          {c.median_s == null ? (
            <span className="text-[17px] leading-none font-semibold text-fg-3">–</span>
          ) : (
            <CountUp value={c.median_s} decimals={1} className="text-[17px] leading-none font-semibold tracking-[-0.02em] text-fg" />
          )}
          <span className="ml-0.5 text-[12px] text-fg-3">s median</span>
        </div>
      </div>
      <div className="mt-0.5 flex items-baseline justify-between gap-3 text-[11.5px] text-fg-3">
        {/* the verdict before the language count: in a narrow card the line truncates at its end */}
        <span className="truncate" title={`${c.affected} variants (${markets}) · ${outcome}${c.languages.length ? ` · ${c.languages.length} languages` : ""}`}>
          {c.affected} variants ({markets}) · {outcome}
          {c.languages.length ? ` · ${c.languages.length} languages` : ""}
        </span>
        <span className="tnum shrink-0">
          range {c.min_s?.toFixed(1)}–{c.max_s?.toFixed(1)} s · {c.per_variant_s?.toFixed(2)} s / variant
        </span>
      </div>
      <div className="relative mt-2 h-[10px] rounded-full bg-tint/[.04]">
        <motion.div
          className="absolute inset-y-0 left-0 flex gap-[2px] overflow-hidden rounded-full"
          style={{ width: `${width}%`, originX: 0 }}
          initial={reduce ? false : { scaleX: 0, opacity: 0.4 }}
          whileInView={{ scaleX: 1, opacity: 1 }}
          viewport={{ once: true, margin: "0px 0px -30px 0px" }}
          transition={{ duration: 0.7, ease: EASE, delay: 0.1 + i * 0.08 }}
        >
          {parts.map((p) => (
            <Tip
              key={p.key}
              content={
                <span>
                  <b className="tnum font-semibold text-fg">{p.s.toFixed(2)} s</b> · {p.key === "other" ? `other (${p.label})` : p.label}
                </span>
              }
            >
              <span
                tabIndex={0}
                className="h-full min-w-[3px] outline-none transition-[filter] duration-150 hover:brightness-125 focus-visible:brightness-125"
                style={{ width: `${(100 * p.s) / total}%`, background: p.color }}
              />
            </Tip>
          ))}
        </motion.div>
        {ses?.total_s != null && (
          <span
            className="absolute -top-[3px] -bottom-[3px] w-[2px] -translate-x-1/2 rounded-full bg-fg"
            style={{ left: `${(ses.total_s / scale) * 100}%` }}
            title={`This session: ${ses.total_s} s`}
          />
        )}
      </div>
      <div className="mt-1 text-[11.5px]">
        {ses?.total_s != null ? (
          <span className="text-fg-2">
            This demo session: <b className="tnum font-semibold text-fg">{ses.total_s.toFixed(1)} s</b>
            <span className="text-fg-3"> · marked on the bar</span>
          </span>
        ) : (
          <span className="text-fg-3">Not run in this demo session yet</span>
        )}
      </div>
    </li>
  );
}

function LangSteps({ steps }: { steps: TimingStat[] }) {
  const top = Math.max(...steps.map((s) => s.max_s ?? s.median_s), 1);
  const scale = Math.ceil(top / 10) * 10;
  return (
    <ul className="space-y-1.5">
      {steps.map((s) => (
        <li key={s.key} className="grid grid-cols-[150px_minmax(0,1fr)_88px] items-center gap-3 text-[12px]">
          <span className="truncate text-fg-2" title={s.what}>
            {s.label}
          </span>
          <span className="relative h-[10px]">
            <span className="absolute inset-x-0 top-1/2 h-px bg-tint/[.06]" />
            {s.min_s != null && s.max_s != null && (
              <span
                className="absolute top-1/2 h-[2px] -translate-y-1/2 rounded-full bg-fg-3"
                style={{ left: `${(s.min_s / scale) * 100}%`, width: `${((s.max_s - s.min_s) / scale) * 100}%` }}
              />
            )}
            <span
              className="absolute top-1/2 size-[8px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent shadow-[0_0_0_2px_var(--color-card)]"
              style={{ left: `${(s.median_s / scale) * 100}%` }}
            />
          </span>
          <span className="tnum text-right text-fg">
            {s.median_s.toFixed(1)} s
            <span className="ml-1 text-[11px] text-fg-3">
              {s.min_s != null && s.max_s != null ? `${s.min_s.toFixed(0)}–${s.max_s.toFixed(0)}` : ""}
            </span>
          </span>
        </li>
      ))}
      <li className="grid grid-cols-[150px_minmax(0,1fr)_88px] gap-3 text-[11px] text-fg-3">
        <span />
        <span className="tnum flex justify-between">
          <span>0 s</span>
          <span>{scale} s</span>
        </span>
        <span />
      </li>
    </ul>
  );
}

/** 1.475 -> "1.5", 27.8 -> "27.8"; ranges: below 10 s one decimal, else whole seconds */
const sec1 = (v: number) => v.toFixed(1);
const secR = (v: number) => (v < 10 ? v.toFixed(1) : v.toFixed(0));

/**
 * The language steps per model, on one linear scale: each model's median (dot) and range (bar) per step. The
 * numbers come from the evidence files the API names (``source``): the Gemini API runs of 7 Dec and the local
 * Gemma 4 runs of the evaluation summary.
 */
function LangCompare({ steps, models }: { steps: TimingStat[]; models: LanguageModelTimings[] }) {
  const all = models.flatMap((m) => Object.values(m.steps).map((s) => s.max_s ?? s.median_s));
  const scale = Math.ceil(Math.max(...all, 1) / 10) * 10;
  const color = (i: number) => SERIES[i % SERIES.length];
  return (
    <>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="text-[12px] font-medium text-fg-3">Language steps · model call only · median and range</span>
        <span className="flex flex-wrap gap-x-3 gap-y-1 text-[11.5px] text-fg-2">
          {models.map((m, i) => (
            <span key={m.key} className="inline-flex items-center gap-1.5">
              <i className="size-2 rounded-full" style={{ background: color(i) }} />
              {m.label}
            </span>
          ))}
        </span>
      </div>
      <ul className="space-y-2">
        {steps.map((st) => (
          <li key={st.key} className="grid grid-cols-[150px_minmax(0,1fr)_96px] items-center gap-x-3 gap-y-1 text-[12px]">
            <span className="truncate self-center text-fg-2" style={{ gridRow: `span ${models.length}` }} title={`The model ${st.what}`}>
              {st.label}
            </span>
            {models.map((m, i) => {
              const s = m.steps[st.key];
              return (
                <Fragment key={m.key}>
                  <span className="relative h-[10px]" title={s ? `${m.label}: median ${sec1(s.median_s)} s` : `${m.label}: not measured`}>
                    <span className="absolute inset-x-0 top-1/2 h-px bg-tint/[.06]" />
                    {s && s.min_s != null && s.max_s != null && (
                      <span
                        className="absolute top-1/2 h-[2px] -translate-y-1/2 rounded-full opacity-60"
                        style={{ left: `${(s.min_s / scale) * 100}%`, width: `${((s.max_s - s.min_s) / scale) * 100}%`, background: color(i) }}
                      />
                    )}
                    {s && (
                      <span
                        className="absolute top-1/2 size-[8px] -translate-x-1/2 -translate-y-1/2 rounded-full shadow-[0_0_0_2px_var(--color-card)]"
                        style={{ left: `${(s.median_s / scale) * 100}%`, background: color(i) }}
                      />
                    )}
                  </span>
                  <span className="tnum text-right text-fg">
                    {s ? `${sec1(s.median_s)} s` : "–"}
                    <span className="ml-1 text-[11px] text-fg-3">{s && s.min_s != null && s.max_s != null ? `${secR(s.min_s)}–${secR(s.max_s)}` : ""}</span>
                  </span>
                </Fragment>
              );
            })}
          </li>
        ))}
        <li className="grid grid-cols-[150px_minmax(0,1fr)_96px] gap-x-3 text-[11px] text-fg-3">
          <span />
          <span className="tnum flex justify-between">
            <span>0 s</span>
            <span>{scale} s</span>
          </span>
          <span />
        </li>
      </ul>
      <p className="mt-2 text-[11.5px] leading-snug text-fg-3">
        {models.map((m, i) => (
          <span key={m.key} title={m.source}>
            {i > 0 && " · "}
            {m.model ?? m.label}: {m.runs} runs, {utcDate(m.measured_on)}
          </span>
        ))}
      </p>
    </>
  );
}
