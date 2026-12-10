"use client";

import { motion } from "motion/react";
import { ChartBar, Check, ListChecks } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Tip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { EASE } from "./choreo";
import { plural } from "./segments";
import type { QaView } from "./types";

/**
 * Findings by check: ranked horizontal bars (one series, design-system slot 1), the count at the tip, the rule on
 * hover; clicking a rule filters the matrix and the findings table. Rules without findings are listed as passed.
 */
export function ChecksCard({
  view,
  active,
  onToggle,
  className,
}: {
  view: QaView;
  active?: string | null;
  onToggle: (check: string) => void;
  className?: string;
}) {
  const hit = view.by_check.filter((c) => c.count > 0);
  const passed = view.by_check.filter((c) => c.count === 0);
  const max = Math.max(1, ...hit.map((c) => c.count));

  if (hit.length === 0) {
    return (
      <Card
        className={className}
        icon={<ListChecks />}
        title="Rule checks"
        description={`All ${view.checks_run} rules passed on ${plural(view.pairs_checked, "pair")} · ${(view.machine_ms / 1000).toFixed(2)} s, deterministic`}
      >
        <ul className="grid gap-x-6 gap-y-2.5 sm:grid-cols-2">
          {view.by_check.map((c, i) => (
            <motion.li
              key={c.check}
              className="flex min-w-0 items-start gap-2.5"
              // every rule ran and passed: the ticks cascade in once, in reading order
              initial={{ opacity: 0, y: 4 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-20px" }}
              transition={{ delay: 0.15 + i * 0.03, duration: 0.28, ease: EASE }}
            >
              <motion.span
                className="mt-0.5 grid size-4.5 shrink-0 place-items-center rounded-full bg-pass/15 text-pass-2 ring-1 ring-pass/30"
                initial={{ scale: 0.6 }}
                whileInView={{ scale: 1 }}
                viewport={{ once: true, margin: "-20px" }}
                transition={{ delay: 0.2 + i * 0.03, type: "spring", stiffness: 500, damping: 22 }}
              >
                <Check className="size-3" strokeWidth={3} />
              </motion.span>
              <span className="min-w-0">
                <span className="block text-[13.5px] font-medium text-fg">{c.label}</span>
                <span className="block text-[12px] leading-snug text-fg-3">{c.rule}</span>
              </span>
            </motion.li>
          ))}
        </ul>
      </Card>
    );
  }

  return (
    <Card
      className={className}
      icon={<ChartBar />}
      title="Findings by check"
      description={`${plural(view.findings_count, "finding")} from ${hit.length} of ${view.checks_run} rules · click a rule to filter`}
    >
      <ul className="space-y-1" aria-label="Findings by check">
        {hit.map((c, i) => {
          const on = active === c.check;
          return (
            <li key={c.check}>
              <Tip
                side="left"
                content={
                  <span>
                    <b className="tnum font-semibold text-fg">{plural(c.count, "finding")}</b>
                    {c.warnings > 0 && <span className="text-fg-3"> ({c.errors} errors, {c.warnings} warnings)</span>}
                    <span className="mt-1 block">{c.label}: {c.rule}</span>
                  </span>
                }
              >
                <button
                  type="button"
                  aria-pressed={on}
                  onClick={() => onToggle(c.check)}
                  className={cn(
                    "grid w-full cursor-pointer grid-cols-[118px_minmax(0,1fr)_28px] items-center gap-3 rounded-lg px-2 py-[7px] text-left transition-colors",
                    on ? "bg-accent-soft ring-1 ring-accent-line" : "hover:bg-tint/[.035]",
                    active && !on && "opacity-55",
                  )}
                >
                  <span className={cn("truncate text-[13px]", on ? "font-medium text-fg" : "text-fg-2")}>{c.label}</span>
                  <span className="relative h-2.5">
                    <motion.span
                      className={cn("absolute inset-y-0 left-0 origin-left rounded-r-[4px] bg-series-1 transition-[filter] duration-200", on && "brightness-125")}
                      style={{ width: `${Math.max(4, (100 * c.count) / max)}%` }}
                      initial={{ scaleX: 0 }}
                      whileInView={{ scaleX: 1 }}
                      viewport={{ once: true, margin: "-20px" }}
                      transition={{ delay: 0.25 + i * 0.06, duration: 0.6, ease: EASE }}
                    />
                  </span>
                  <span className="tnum text-right text-[13px] font-semibold text-fg">{c.count}</span>
                </button>
              </Tip>
            </li>
          );
        })}
      </ul>
      {passed.length > 0 && (
        <div className="mt-4 border-t border-line pt-3.5">
          <div className="label-xs mb-2">Passed · no findings</div>
          <div className="flex flex-wrap gap-1.5">
            {passed.map((c) => (
              <Tip key={c.check} content={`${c.label}: ${c.rule}`}>
                <span className="inline-flex h-6 cursor-default items-center gap-1.5 rounded-full bg-tint/[.03] px-2.5 text-[12px] text-fg-2 ring-1 ring-line ring-inset">
                  <Check className="size-3 text-pass-2" strokeWidth={3} />
                  {c.label}
                </span>
              </Tip>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
