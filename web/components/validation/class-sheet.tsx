"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, CircleCheck, OctagonX } from "lucide-react";
import { Callout } from "@/components/ui/callout";
import { ImageFrame } from "@/components/ui/image-frame";
import { Pill } from "@/components/ui/pill";
import { SegBar } from "@/components/ui/seg-bar";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/lib/api";
import { SERIES } from "@/lib/chart";
import { cn } from "@/lib/utils";
import { GATE_VARS, GROUP, exactPct, int, lbPct, pct, secs, ubPct } from "./format";
import type { ClassDetail, ClassRow } from "./types";

const FADE = {
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0 },
  transition: { duration: 0.22, ease: [0.22, 1, 0.36, 1] as const },
};

/** One seeded-defect class (or the clean set): the verifier's real annotated proof of its example case. */
export function ClassSheet({
  id,
  row,
  onOpenChange,
  recallTarget,
}: {
  id: string | null;
  row?: ClassRow;
  onOpenChange: (v: boolean) => void;
  recallTarget: number;
}) {
  const { data, error, isLoading } = useApi<ClassDetail>(id ? `/api/validation/classes/${id}` : null);
  const d = data && data.id === id ? data : undefined;
  const clean = id === "CLEAN";
  const title = clean ? "Clean labels — no defect seeded" : row ? `${row.id} · ${row.title}` : id ?? "";
  const description = clean
    ? "What the blind verifier must NOT flag: real artworks with real ERP lots"
    : row
      ? `${row.severity === "critical" ? "Critical" : "Major / company policy"} · ${row.group === "holdout" ? "hold-out class (kept out of development)" : "main class"} · ${row.markets.join(" · ")}`
      : undefined;
  return (
    <Sheet open={!!id} onOpenChange={onOpenChange} width={660} title={title} description={description}>
      <AnimatePresence mode="wait" initial={false}>
        {error ? (
          <motion.div key="error" {...FADE}>
            <Callout tone="fail" title="This class could not be loaded">
              {error instanceof Error ? error.message : "The API did not answer."}
            </Callout>
          </motion.div>
        ) : !d || isLoading ? (
          <motion.div key="loading" {...FADE} className="space-y-4" aria-busy="true">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-[340px] w-full rounded-xl" />
            <Skeleton className="h-24 w-full" />
          </motion.div>
        ) : (
          <motion.div key={`body-${d.id}`} {...FADE}>
            <Body d={d} clean={clean} recallTarget={recallTarget} />
          </motion.div>
        )}
      </AnimatePresence>
    </Sheet>
  );
}

function Body({ d, clean, recallTarget }: { d: ClassDetail; clean: boolean; recallTarget: number }) {
  const r = d.row;
  const ex = d.example;
  return (
    <div className="space-y-6">
      {/* ---------------- numbers */}
      <div className="grid grid-cols-4 divide-x divide-line rounded-lg border border-line bg-canvas/30">
        {clean && d.clean ? (
          <>
            <Cell label="Clean labels" value={int(d.cases)} />
            <Cell label="False alarms" value={`${d.clean.false_alarms}`} />
            <Cell label="95 % upper bound" value={ubPct(d.clean.ub)} sub="label level" />
            <Cell label="Artworks" value={`${d.clean.artwork?.false_alarms ?? 0} / ${d.clean.artwork?.n ?? d.artworks}`} sub={`UB ${ubPct(d.clean.artwork?.ub)}`} />
          </>
        ) : r ? (
          <>
            <Cell label="Cases" value={int(r.n)} sub={`${d.artworks} distinct artworks`} />
            <Cell label="Caught" value={int(r.caught)} sub={`${r.misses} missed`} />
            <Cell label="Recall" value={pct(r.recall)} sub="observed" />
            <Cell label="95 % lower bound" value={lbPct(r.lb)} sub="exact, one-sided" strong />
          </>
        ) : null}
      </div>

      {r && (
        <div>
          <MiniForest lb={r.lb ?? 0} recall={r.recall ?? 0} target={recallTarget} color={GROUP[r.set].color} hollow={r.set === "holdout"} />
          <p className="mt-2 text-[12.5px] leading-relaxed text-fg-3">
            {r.misses === 0
              ? `With ${r.n} cases and none missed, the exact bound is ${exactPct(r.lb)} — one class alone cannot reach the ${pct(recallTarget)} gate; that takes at least ${int(d.min_n_zero_miss)} zero-miss cases, so only the pooled set is gated.`
              : `${r.misses} of ${r.n} cases were missed.`}
          </p>
        </div>
      )}

      {/* ---------------- the proof */}
      {ex?.url ? (
        <section>
          <div className="mb-2.5 flex items-center justify-between gap-3">
            <h4 className="text-[13.5px] font-semibold text-fg">{clean ? "Example clean label" : "Example seeded label"} — verifier proof</h4>
            <Pill tone={ex.verdict === "PASS" ? "pass" : "fail"} icon={ex.verdict === "PASS" ? <CircleCheck /> : <OctagonX />}>
              {ex.verdict}
              {ex.risk != null && ` · risk ${ex.risk}`}
            </Pill>
          </div>
          <ImageFrame
            src={ex.url}
            full={ex.full}
            alt={`Verifier proof of case ${ex.case_id} (${ex.variant})`}
            caption={
              <span className="mono">
                {ex.case_id} · {ex.variant} · lot {ex.lot}
                {ex.t_verify_s != null && ` · verified in ${secs(ex.t_verify_s, 2)}`}
              </span>
            }
          />
        </section>
      ) : (
        <Callout tone="neutral">No example proof was kept for this class.</Callout>
      )}

      {/* ---------------- what was seeded, what fired */}
      {ex && !clean && (
        <section className="space-y-4">
          {ex.mutation && <Mutation m={ex.mutation} />}
          <div>
            <h4 className="mb-2 text-[13.5px] font-semibold text-fg">What the blind verifier reported</h4>
            <ul className="divide-y divide-line rounded-lg border border-line">
              {ex.failed.map((f) => (
                <li key={f.check} className="flex items-start gap-3 px-3.5 py-2.5">
                  <span className="mono mt-px shrink-0 text-[12px] text-fg">{f.check}</span>
                  <span className="min-w-0 flex-1 text-[13px] leading-snug text-fg-2">{f.message}</span>
                  {f.expected ? (
                    <Pill size="sm" tone="info">expected</Pill>
                  ) : (
                    <Pill size="sm" tone="neutral" dot={false}>
                      also fired
                    </Pill>
                  )}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[12.5px] leading-relaxed text-fg-3">
              Caught = verdict FAIL and at least one failing check is an expected check of the class (
              <span className="mono">{ex.matched.join(", ") || "none"}</span>).
            </p>
          </div>
        </section>
      )}

      {/* ---------------- spread over the cases */}
      <section className="grid grid-cols-2 gap-5">
        <div>
          <h4 className="mb-2.5 text-[12.5px] font-medium text-fg-3">Cases by market</h4>
          <SegBar parts={d.by_market.map((m, i) => ({ label: m.key, value: m.n, color: SERIES[i % SERIES.length] }))} height={8} />
        </div>
        <div>
          <h4 className="mb-2.5 text-[12.5px] font-medium text-fg-3">Cases by pack level</h4>
          <SegBar parts={d.by_pack.map((m, i) => ({ label: m.key, value: m.n, color: SERIES[i % SERIES.length] }))} height={8} />
        </div>
      </section>

      {d.checks_fired.length > 0 && (
        <section>
          <h4 className="mb-2.5 text-[12.5px] font-medium text-fg-3">Checks that fired over all {d.cases} cases</h4>
          <ul className="space-y-2">
            {d.checks_fired.map((c) => (
              <li key={c.check} className="grid grid-cols-[150px_minmax(0,1fr)_64px] items-center gap-3 text-[12.5px]">
                <span className={cn("mono truncate", c.expected ? "text-fg" : "text-fg-3")}>{c.check}</span>
                <span className="h-[6px] overflow-hidden rounded-full bg-tint/[.06]">
                  <span
                    className={cn("block h-full rounded-full", c.expected ? "bg-accent" : "bg-fg-3/60")}
                    style={{ width: `${(100 * c.n) / Math.max(d.cases, 1)}%` }}
                  />
                </span>
                <span className="tnum text-right text-fg-2">
                  {c.n} / {d.cases}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[12px] text-fg-3">Cyan = an expected check of the class · grey = a further check that also fired.</p>
        </section>
      )}
      {clean && (
        <p className="flex items-start gap-2 text-[12.5px] leading-relaxed text-fg-3">
          <ArrowRight className="mt-0.5 size-3.5 shrink-0" />
          The lots of one artwork differ only in lot, dates and UDI — that is why the artwork-level bound counts 45 trials,
          not 270.
        </p>
      )}
    </div>
  );
}

function Cell({ label, value, sub, strong }: { label: string; value: string; sub?: string; strong?: boolean }) {
  return (
    <div className="min-w-0 px-3.5 py-3">
      <div className="text-[11.5px] font-medium text-fg-3">{label}</div>
      <div className={cn("tnum mt-1 text-[19px] leading-none font-semibold tracking-[-0.02em]", strong ? "text-fg" : "text-fg")}>{value}</div>
      {sub && <div className="mt-1 truncate text-[11.5px] text-fg-3">{sub}</div>}
    </div>
  );
}

/** The class's own row of the forest plot, with the gate - why a single class never clears it. */
function MiniForest({ lb, recall, target, color, hollow }: { lb: number; recall: number; target: number; color: string; hollow: boolean }) {
  const X0 = 0.95;
  const at = (v: number) => Math.max(0, Math.min(100, ((v - X0) / (1 - X0)) * 100));
  return (
    <div className={cn("rounded-lg border border-line bg-canvas/30 px-4 pt-3 pb-2", GATE_VARS)}>
      <div className="relative mx-1 h-6">
        <span className="absolute inset-y-0 w-[2px] -translate-x-1/2 rounded-full" style={{ left: `${at(target)}%`, background: "var(--gate)", boxShadow: "var(--gate-glow)" }} />
        <span className="absolute top-1/2 h-[3px] -translate-y-1/2 rounded-full" style={{ left: `${at(lb)}%`, right: `${100 - at(recall)}%`, background: color }} />
        <span className="absolute top-1/2 h-[10px] w-[2px] -translate-y-1/2 rounded-full" style={{ left: `${at(lb)}%`, background: color }} />
        <span
          className="absolute top-1/2 size-[10px] -translate-x-1/2 -translate-y-1/2 rounded-full"
          style={{ left: `${at(recall)}%`, background: hollow ? "var(--color-card)" : color, boxShadow: `0 0 0 2px var(--color-canvas)${hollow ? `, inset 0 0 0 2px ${color}` : ""}` }}
        />
      </div>
      <div className="tnum mx-1 mt-1 flex justify-between text-[11px] text-fg-3">
        <span>{pct(X0, 0)}</span>
        <span className="text-gold-2">gate {pct(target)}</span>
        <span>100 %</span>
      </div>
    </div>
  );
}

function Mutation({ m }: { m: Record<string, unknown> }) {
  const what = typeof m.what === "string" ? m.what : null;
  const from = m.from;
  const to = m.to;
  const show = (v: unknown) => (v == null ? <span className="text-fg-3">(removed)</span> : <span className="mono">{String(v)}</span>);
  const extra = Object.entries(m).filter(([k]) => !["what", "from", "to"].includes(k));
  return (
    <div>
      <h4 className="mb-2 text-[13.5px] font-semibold text-fg">What was seeded</h4>
      <div className="rounded-lg border border-line bg-canvas/30 px-3.5 py-3 text-[13px]">
        {what && <div className="text-fg">{what}</div>}
        {(from !== undefined || to !== undefined) && (
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-fg-2">
            {from !== undefined && <span className="rounded-md bg-tint/[.04] px-2 py-0.5 ring-1 ring-line line-through decoration-fail-2/70">{show(from)}</span>}
            <ArrowRight className="size-3.5 text-fg-3" />
            {to !== undefined ? <span className="rounded-md bg-tint/[.04] px-2 py-0.5 text-fg ring-1 ring-line-2">{show(to)}</span> : <span className="text-fg-3">(removed)</span>}
          </div>
        )}
        {extra.map(([k, v]) => (
          <div key={k} className="mt-1 text-[12px] text-fg-3">
            {k}: <span className="mono">{JSON.stringify(v)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
