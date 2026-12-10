"use client";

import { CountUp } from "@/components/ui/count-up";
import { Reveal } from "@/components/ui/reveal";
import type { Showcase } from "./types";

const pct = (x: number, d = 2) => `${(x * 100).toFixed(d)} %`;

/** Measured numbers only, each with its scope. They count up once when the strip scrolls into view. */
export function Metrics({ data }: { data: Showcase }) {
  const c = data.change;
  const e = data.eval;
  const pr = data.throughput.projection;
  const unit = "text-[22px] font-medium tracking-[-0.02em] text-fg-3";
  const items = [
    {
      value: (
        <>
          <CountUp value={c.affected} />
          <span className={unit}> / {c.of}</span>
        </>
      ),
      label: "labels affected by one notice",
      note: "found by one knowledge‑graph search: EU only, every pack level",
    },
    {
      value: (
        <>
          <CountUp value={c.machine_s} decimals={1} />
          <span className={unit}> s</span>
        </>
      ),
      label: `machine time to update all ${c.affected} labels`,
      note: `impact, recompile, verify, redlines and graph update of change ${c.id}, between the RA approval and the RA + QA release; one laptop`,
    },
    {
      value: (
        <>
          <CountUp value={e.critical_caught} />
          <span className={unit}> / {e.critical_n.toLocaleString("en-US")}</span>
        </>
      ),
      label: "critical planted defects caught (synthetic test labels)",
      note: `95 % lower bound ${pct(e.critical_recall_lb)} vs the case target of ≥ ${pct(e.gate, 1)}; false‑alarm bound ${pct(e.false_alarm_ub)} (target ≤ 5 %). On labels LabelTwin rendered itself.`,
    },
    {
      value: (
        <>
          <CountUp value={pr.reverify_minutes} decimals={0} />
          <span className={unit}> min</span>
        </>
      ),
      label: `projected to re‑verify ${pr.variants.toLocaleString("en-US")} label variants`,
      note: `one laptop, ${pr.workers} parallel workers, linear extrapolation without PLM/DAM I/O. Recompile + re‑verify: ${pr.recompile_and_reverify_minutes.toFixed(1)} min.`,
    },
  ];
  return (
    <section aria-label="Measured on this prototype" className="relative z-10 mx-auto -mt-14 max-w-[1200px] px-6 max-md:mt-0">
      <Reveal inView>
        <div className="grid grid-cols-4 gap-px overflow-hidden rounded-lg border border-line bg-line shadow-raised max-lg:grid-cols-2 max-sm:grid-cols-1">
          {items.map((it, i) => (
            <div key={i} className="bg-card px-6 pt-6 pb-5">
              <div className="text-[40px] leading-none font-semibold tracking-[-0.035em] whitespace-nowrap text-fg">{it.value}</div>
              <div className="mt-3 text-[14px] leading-snug font-medium text-balance text-fg-2">{it.label}</div>
              <div className="mt-2 text-[12.5px] leading-snug text-fg-3">{it.note}</div>
            </div>
          ))}
        </div>
      </Reveal>
    </section>
  );
}
