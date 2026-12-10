"use client";

import { motion, useReducedMotion } from "motion/react";
import { ArrowRight, CircleCheck, TriangleExclamationPoint } from "lucide-react";
import { CountUp } from "@/components/ui/count-up";
import { Pill } from "@/components/ui/pill";
import { cn } from "@/lib/utils";
import { GATE_VARS, int, lbNum, lbPct, pct, ubPct } from "./format";
import type { CleanSet, Gate, Pooled } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;

/**
 * The go-live gate, stated the honest way: the critical-recall LOWER bound (not the raw 100 %) is the hero, and both
 * gate criteria are shown at label level AND at artwork (cluster) level - met at label level only.
 */
export function GateCard({
  gate,
  crit,
  clean,
  onOpenClean,
}: {
  gate: Gate;
  crit?: Pooled;
  clean: CleanSet;
  onOpenClean: () => void;
}) {
  const lb = gate.label.recall_lb;
  const met = gate.passed_label;
  return (
    <section className={cn("card relative flex h-full min-w-0 flex-col overflow-hidden", GATE_VARS)}>
      {/* a faint wash of the verdict colour from the top-right corner */}
      <div
        aria-hidden
        className={cn(
          "pointer-events-none absolute inset-x-0 top-0 h-36",
          met
            ? "bg-[radial-gradient(110%_100%_at_100%_0%,color-mix(in_srgb,var(--color-pass)_9%,transparent),transparent_62%)]"
            : "bg-[radial-gradient(110%_100%_at_100%_0%,color-mix(in_srgb,var(--color-fail)_9%,transparent),transparent_62%)]",
        )}
      />
      <div className="relative px-5 pt-3.5 pb-3">
        <div className="flex items-center justify-between gap-3">
          <span className="label-xs">Go-live gate</span>
          <Pill tone={met ? "pass" : "fail"} icon={met ? <CircleCheck /> : <TriangleExclamationPoint />}>
            {met ? "Met · label level" : "Not met · label level"}
          </Pill>
        </div>
        <div className="mt-2 flex items-end justify-between gap-4">
          <div className="flex items-baseline gap-1">
            {lb == null ? (
              <span className="text-[46px] leading-none font-semibold text-fg-3">–</span>
            ) : (
              <CountUp value={lbNum(lb)} decimals={2} className="text-gradient text-[46px] leading-none font-semibold tracking-[-0.04em]" />
            )}
            <span className="text-[19px] font-medium text-fg-3">%</span>
          </div>
          {crit && (
            <dl className="tnum min-w-0 border-l border-line pb-0.5 pl-3 text-[12px] leading-[18px]">
              <div className="truncate">
                <dt className="sr-only">Seeded critical defects caught</dt>
                <dd className="inline">
                  <b className="font-semibold text-fg">
                    {int(crit.caught)} / {int(crit.n)}
                  </b>{" "}
                  <span className="text-fg-3">critical caught</span>
                </dd>
              </div>
              <div className="truncate">
                <dt className="sr-only">False alarms on clean labels</dt>
                <dd className="inline">
                  <b className="font-semibold text-fg">
                    {clean.false_alarms} / {int(clean.n)}
                  </b>{" "}
                  <span className="text-fg-3">false alarms</span>
                </dd>
              </div>
            </dl>
          )}
        </div>
        <p className="mt-2 truncate text-[13px] leading-[18px] text-fg-2">
          Critical recall · exact 95 % lower bound · gate ≥ {pct(gate.recall_target)}
        </p>
      </div>

      <div className="relative space-y-2 border-t border-line px-5 py-2.5">
        <BulletGroup title="Critical recall" rule={`lower bound ≥ ${pct(gate.recall_target)}`}>
          <Bullet
            label="Label level"
            sub={crit ? `${int(crit.n)} labels` : undefined}
            value={gate.label.recall_lb}
            ok={gate.label.recall_ok}
            domain={[0.99, 1]}
            target={gate.recall_target}
            text={lbPct(gate.label.recall_lb)}
            delay={0.55}
          />
          <Bullet
            label="Artwork level"
            sub={crit?.artwork ? `${int(crit.artwork.n_units)} units` : undefined}
            value={gate.artwork.recall_lb}
            ok={gate.artwork.recall_ok}
            domain={[0.99, 1]}
            target={gate.recall_target}
            text={lbPct(gate.artwork.recall_lb)}
            delay={0.63}
          />
        </BulletGroup>
        <BulletGroup title="False alarms" rule={`upper bound ≤ ${pct(gate.fa_target)}`}>
          <Bullet
            label="Label level"
            sub={`${clean.false_alarms} / ${int(clean.n)} labels`}
            value={gate.label.fa_ub}
            ok={gate.label.fa_ok}
            domain={[0, 0.08]}
            target={gate.fa_target}
            text={ubPct(gate.label.fa_ub)}
            delay={0.71}
          />
          <Bullet
            label="Artwork level"
            sub={clean.artwork ? `${clean.artwork.false_alarms} / ${clean.artwork.n} artworks` : undefined}
            value={gate.artwork.fa_ub}
            ok={gate.artwork.fa_ok}
            domain={[0, 0.08]}
            target={gate.fa_target}
            text={ubPct(gate.artwork.fa_ub)}
            delay={0.79}
          />
        </BulletGroup>
      </div>

      <div className="relative mt-auto border-t border-line bg-canvas/30 px-5 py-2.5">
        {!gate.passed_artwork ? (
          <p className="text-[12.5px] leading-[18px] text-fg-2">
            <TriangleExclamationPoint className="mr-1.5 inline size-3.5 -translate-y-px text-warn-2" aria-hidden />
            <b className="font-semibold text-fg">Not met at artwork level:</b> {clean.artwork?.n ?? "–"} clean artworks bound false
            alarms at {ubPct(gate.artwork.fa_ub)}; {gate.min_clean_artworks} are needed for ≤ {pct(gate.fa_target)}.
          </p>
        ) : (
          <p className="text-[12.5px] leading-[18px] text-fg-2">Met at label and at artwork level — on synthetic, in-distribution labels.</p>
        )}
        <button
          type="button"
          onClick={onOpenClean}
          className="group mt-1 inline-flex cursor-pointer items-center gap-1 rounded text-[12.5px] font-medium text-accent-2 transition-colors hover:text-accent"
        >
          See a clean label the verifier passed
          <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
        </button>
      </div>
    </section>
  );
}

function BulletGroup({ title, rule, children }: { title: string; rule: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <span className="text-[12.5px] leading-4 font-medium text-fg">{title}</span>
        <span className="text-[12px] leading-4 text-fg-3">{rule}</span>
      </div>
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

function Bullet({
  label,
  sub,
  value,
  ok,
  domain,
  target,
  text,
  delay,
}: {
  label: string;
  sub?: string;
  value: number | null;
  ok: boolean | null;
  domain: [number, number];
  target: number;
  text: string;
  delay: number;
}) {
  const reduce = useReducedMotion() ?? false;
  const at = (v: number) => Math.max(0, Math.min(100, ((v - domain[0]) / (domain[1] - domain[0])) * 100));
  const w = value == null ? 0 : at(value);
  return (
    <div className="grid h-[27px] grid-cols-[92px_minmax(0,1fr)_74px] items-center gap-x-3">
      <div className="min-w-0">
        <div className="text-[12.5px] leading-[14px] text-fg-2">{label}</div>
        {sub && <div className="tnum truncate text-[11px] leading-[13px] text-fg-3">{sub}</div>}
      </div>
      <div
        className="relative h-[14px]"
        title={`axis ${pct(domain[0], 0)} – ${pct(domain[1], 0)} · gold tick = gate ${pct(target)}`}
      >
        <div className="absolute inset-x-0 top-1/2 h-[6px] -translate-y-1/2 rounded-full bg-tint/[.06]" />
        <motion.div
          className={cn("absolute top-1/2 left-0 h-[6px] -translate-y-1/2 rounded-full", ok ? "bg-accent" : "bg-warn")}
          style={{ width: `${w}%`, originX: 0 }}
          initial={reduce ? false : { scaleX: 0 }}
          animate={{ scaleX: 1 }}
          transition={{ duration: 0.7, ease: EASE, delay }}
        />
        <span
          className="absolute inset-y-0 w-[2px] -translate-x-1/2 rounded-full"
          style={{ left: `${at(target)}%`, background: "var(--gate)", boxShadow: "var(--gate-glow)" }}
          aria-hidden
        />
      </div>
      <div className="flex items-center justify-end gap-1.5">
        <span className="tnum text-[13px] font-semibold text-fg">{text}</span>
        {ok ? (
          <CircleCheck className="size-3.5 shrink-0 text-pass-2" aria-label="meets the gate" />
        ) : (
          <TriangleExclamationPoint className="size-3.5 shrink-0 text-warn-2" aria-label="does not meet the gate" />
        )}
      </div>
    </div>
  );
}
