"use client";

import { motion } from "motion/react";
import { Timer } from "lucide-react";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { Pill } from "@/components/ui/pill";
import { Stat, StatStrip } from "@/components/ui/stat";
import { SERIES } from "@/lib/chart";
import { tidyLedgerText } from "@/lib/text";
import type { ResultView } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
const COLOR: Record<string, string> = {
  compile: SERIES[0],
  verify: SERIES[1],
  reverify_released: SERIES[2],
  redline: SERIES[3],
  other: "var(--color-fg-4)",
};

/** Result of change C1: new versions, blind verdicts, the released v1 under the new pack, machine time per step. */
export function ResultRow({ r }: { r: ResultView }) {
  const pass = r.verdicts.PASS ?? 0;
  const allPass = pass === r.compiled;
  const relFail = r.reverified.verdicts.FAIL ?? 0;
  const total = r.timing.reduce((s, t) => s + t.s, 0) || 1;
  return (
    <div className="grid grid-cols-12 gap-4">
      <StatStrip className="col-span-12 xl:col-span-8" cols={4}>
        <Stat
          label="New label versions"
          value={<CountUp value={r.compiled} />}
          unit={`× ${r.new_versions.join(", ")}`}
          sub={
            <>
              layout scale ≥ <span className="tnum">{r.min_layout_scale?.toFixed(2) ?? "–"}</span> · min font{" "}
              <span className="tnum">{r.min_font_pt?.toFixed(2) ?? "–"}</span> pt
            </>
          }
        />
        <Stat
          label="Blind verification"
          value={<CountUp value={pass} />}
          unit="PASS"
          tone={allPass ? "pass" : "fail"}
          right={<Pill tone={allPass ? "pass" : "fail"} size="sm">{allPass ? "all pass" : "check"}</Pill>}
          sub="the verifier sees only the artwork, master data and the active rule packs"
        />
        {r.reverified.policy_only ? (
          // the released labels fail only the company's own rule for NEW prints - they are not non-compliant
          <Stat
            label={`Released ${r.reverified.version ?? "v1"} labels`}
            value={<CountUp value={r.reverified.count} />}
            unit="may stay in use"
            sub={
              <>
                until <span className="tnum">{r.reverified.use_up_until ?? "the end of the transition"}</span> (to be confirmed by RA) · company
                policy: new prints use EU REP
              </>
            }
          />
        ) : (
          <Stat
            label={`Released ${r.reverified.version ?? "v1"}, new pack`}
            value={<CountUp value={r.reverified.count} />}
            unit="re-verified"
            sub={r.reverified.notes[0] ? tidyLedgerText(r.reverified.notes[0]) : relFail ? `${relFail} FAIL` : "no findings"}
          />
        )}
        <Stat
          label="Machine time"
          value={<CountUp value={r.total_s} decimals={1} />}
          unit="s"
          sub={`${r.variants} labels · up to ${r.workers} worker processes`}
        />
      </StatStrip>

      <Card
        className="col-span-12 xl:col-span-4"
        title="Machine time per step"
        description="seconds, measured by the engine for this run"
        icon={<Timer />}
      >
        <div className="flex h-2.5 w-full gap-[2px] overflow-hidden rounded-full">
          {r.timing
            .filter((t) => t.s > 0)
            .map((t, i) => (
              <motion.div
                key={t.key}
                title={`${t.title ?? t.label}: ${t.s.toFixed(1)} s`}
                className="h-full origin-left first:rounded-l-full last:rounded-r-full"
                style={{ width: `${(100 * t.s) / total}%`, background: COLOR[t.key] ?? "var(--color-fg-4)" }}
                initial={{ scaleX: 0, opacity: 0 }}
                whileInView={{ scaleX: 1, opacity: 1 }}
                viewport={{ once: true }}
                transition={{ delay: 0.08 * i, duration: 0.5, ease: EASE }}
              />
            ))}
        </div>
        <ul className="mt-3.5 grid grid-cols-2 gap-x-5 gap-y-1.5 text-[12.5px]">
          {r.timing.map((t) => (
            <li key={t.key} className="flex items-center gap-2 text-fg-2" title={t.title ?? t.label}>
              <i className="size-2 shrink-0 rounded-[3px]" style={{ background: COLOR[t.key] ?? "var(--color-fg-4)" }} />
              <span className="truncate">{t.label}</span>
              {/* one rounding rule for seconds across the page: one decimal */}
              <b className="tnum ml-auto font-semibold text-fg">{t.s.toFixed(1)}</b>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
