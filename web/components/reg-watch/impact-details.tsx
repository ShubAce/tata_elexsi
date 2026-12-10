"use client";

import { motion } from "motion/react";
import { Database, Minus, PackageCheck, Printer, RefreshCw, ScanSearch, Signature } from "lucide-react";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { Pill } from "@/components/ui/pill";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { plural, tidyLedgerText } from "@/lib/text";
import { cn } from "@/lib/utils";
import type { ImpactView } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
const ICON: Record<string, React.ElementType> = {
  recompile: RefreshCw,
  reverify: ScanSearch,
  approval: Signature,
  udi_db: Database,
  reprint: Printer,
};

/** What the Impact agent says must happen (and what must not), owner by owner. */
export function RequiredActions({ impact }: { impact: ImpactView }) {
  return (
    <Card
      title="Required actions"
      description={`Impact agent · ${impact.change_order} · from the graph traversal, not from the language model`}
      className="h-full"
    >
      <Stagger as="ul" className="divide-y divide-line" step={0.05} inView>
        {impact.actions.map((a) => {
          const Icon = ICON[a.id] ?? PackageCheck;
          return (
            <StaggerItem as="li" key={a.id} className="flex items-start gap-3 py-2.5 first:pt-0 last:pb-0">
              <span
                className={cn(
                  "mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg ring-1",
                  a.required ? "bg-accent-soft text-accent-2 ring-accent/30" : "bg-tint/[.03] text-fg-3 ring-line",
                )}
              >
                {a.required ? <Icon className="size-3.5" /> : <Minus className="size-3.5" />}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                  <span className={cn("text-[13.5px] font-medium", a.required ? "text-fg" : "text-fg-2")}>{tidyLedgerText(a.title)}</span>
                  <span className="text-[12px] text-fg-3">{a.owner}</span>
                </div>
                {/* an impact stored by an older engine build keeps its wording ("label(s)", " - "): tidied for display */}
                <p className="mt-0.5 text-[12.5px] leading-snug text-fg-3">{tidyLedgerText(a.detail)}</p>
              </div>
              <Pill tone={a.required ? "info" : "neutral"} size="sm" className="mt-0.5 shrink-0">
                {a.required ? "required" : "not required"}
              </Pill>
            </StaggerItem>
          );
        })}
      </Stagger>
    </Card>
  );
}

function pos(d: string, a: string, b: string) {
  const t = (Date.parse(d) - Date.parse(a)) / (Date.parse(b) - Date.parse(a));
  return Math.min(1, Math.max(0, t));
}

/**
 * Pre-printed label stock and the transition window: the delta's effective date, today and the last day on which the
 * old symbol keeps the presumption of conformity (to be confirmed by RA) - use-up instead of scrap.
 */
export function StockCard({ impact, effective, oldUntil, glyphFrom }: { impact: ImpactView; effective: string | null; oldUntil: string | null; glyphFrom: string }) {
  const s = impact.stock;
  const end = s.use_up_until ?? oldUntil;
  const start = effective;
  const today = new Date().toISOString().slice(0, 10);
  const tToday = start && end ? pos(today, start, end) : null;
  const years = end ? Math.max(0, (Date.parse(end) - Date.parse(today)) / (365.25 * 86_400_000)) : null;
  return (
    <Card title="Pre-printed label stock" description={s.source.replace(/^ERP:/, "ERP · ")} className="h-full">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <div className="flex items-baseline gap-2">
            <span className="text-[34px] leading-none font-semibold tracking-[-0.03em] text-fg">
              <CountUp value={s.labels_on_hand} />
            </span>
            <span className="text-[13.5px] text-fg-3">labels on hand</span>
          </div>
          <div className="mt-1.5 text-[12.5px] text-fg-3">
            {plural(s.variants_with_stock, "variant")} · value USD <CountUp value={s.value_usd} decimals={2} />
          </div>
        </div>
        <Pill tone={s.status === "use-up" ? "info" : s.status === "scrap" ? "warn" : "neutral"} size="lg">
          {s.status === "use-up" ? "use-up permitted · no scrap" : s.status}
        </Pill>
      </div>

      {start && end && tToday != null && (
        <div className="mt-5">
          <div className="relative h-2 rounded-full bg-tint/[.06]">
            {/* elapsed part of the window (effective -> today) and the use-up window (today -> last day) */}
            <motion.div
              className="absolute inset-y-0 left-0 origin-left rounded-l-full bg-fg-4/60"
              style={{ width: `${tToday * 100}%` }}
              initial={{ scaleX: 0 }}
              whileInView={{ scaleX: 1 }}
              viewport={{ once: true }}
              transition={{ duration: 0.6, ease: EASE }}
            />
            <motion.div
              className="absolute inset-y-0 right-0 origin-left rounded-r-full bg-linear-to-r from-accent/70 to-accent/30"
              style={{ left: `${tToday * 100}%` }}
              initial={{ scaleX: 0 }}
              whileInView={{ scaleX: 1 }}
              viewport={{ once: true }}
              transition={{ delay: 0.45, duration: 0.8, ease: EASE }}
            />
            <span className="absolute top-1/2 left-0 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-card ring-2 ring-fg-3" />
            <span
              className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-4 ring-accent/20"
              style={{ left: `${tToday * 100}%` }}
              title={`today ${today}`}
            />
            <span className="absolute top-1/2 right-0 size-3 translate-x-1/2 -translate-y-1/2 rounded-full bg-card ring-2 ring-accent" />
          </div>
          <div className="mt-2.5 grid grid-cols-3 text-[12px] leading-snug">
            <div>
              <div className="tnum mono text-fg-2">{start}</div>
              <div className="text-fg-3">effective</div>
            </div>
            <div className="text-center">
              <div className="tnum mono text-accent-2">{today}</div>
              <div className="text-fg-3">today{years != null && ` · ${years.toFixed(1)} years left`}</div>
            </div>
            <div className="text-right">
              <div className="tnum mono text-fg">{end}</div>
              <div className="text-fg-3">last day for {glyphFrom}</div>
            </div>
          </div>
          <p className="mt-3 text-[12px] leading-snug text-fg-3">
            New print runs use the new label version; stock on hand is used up. The {glyphFrom} date comes from Implementing Decision (EU)
            2026/1231 as corrected and is to be confirmed by RA.
          </p>
        </div>
      )}
    </Card>
  );
}
