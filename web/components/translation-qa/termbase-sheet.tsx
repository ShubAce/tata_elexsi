"use client";

import { motion } from "motion/react";
import { Callout } from "@/components/ui/callout";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { EASE } from "./choreo";
import { LangCode } from "./segments";
import type { TermbaseView } from "./types";

/** The termbase in force: approved wording per language and the known non-approved variants the rules reject. */
export function TermbaseSheet({ open, onOpenChange, highlight = [] }: { open: boolean; onOpenChange: (v: boolean) => void; highlight?: string[] }) {
  const { data, error } = useApi<TermbaseView>(open ? "/api/translation-qa/termbase" : null);
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      width={920}
      title={
        <span className="flex items-center gap-2.5">
          Termbase <span className="mono text-[13.5px] font-normal text-fg-3">{data ? `${data.meta.id} · v${data.meta.version}` : ""}</span>
        </span>
      }
      description={
        data
          ? `Effective ${data.meta.effective_from} · ${data.terms.length} terms · approved wording per language; struck variants are rejected by the rules`
          : "Approved wording per language"
      }
    >
      {error ? (
        <Callout tone="fail" title="The termbase could not be loaded">
          {error instanceof Error ? error.message : String(error)}
        </Callout>
      ) : !data ? (
        <div className="space-y-2">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-14 w-full rounded-lg" />
          ))}
        </div>
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full border-separate border-spacing-0 text-left text-[13px]">
              <thead>
                <tr>
                  <th className="sticky top-0 h-10 border-b border-line bg-overlay px-3.5 text-[12px] font-medium text-fg-3">Term</th>
                  {data.langs.map((l) => (
                    <th key={l.code} className="sticky top-0 h-10 border-b border-line bg-overlay px-3 text-[12px] font-medium text-fg-3">
                      <span className="flex items-center gap-1.5">
                        <LangCode code={l.code} className="h-[18px] min-w-6 text-[10px]" />
                        {l.name}
                      </span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.terms.map((t, i) => {
                  const hot = highlight.includes(t.id);
                  return (
                    <motion.tr
                      key={t.id}
                      className={cn("align-top", hot && "bg-accent-soft/40")}
                      // rows arrive with the drawer: 30 ms apart, the first 8 only (motion spec)
                      initial={{ opacity: 0, y: 4 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: 0.12 + Math.min(i, 8) * 0.03, duration: 0.26, ease: EASE }}
                    >
                      <td className={cn("border-b border-line/70 px-3.5 py-3", hot && "shadow-[inset_2px_0_0_var(--color-accent)]")}>
                        <div className="mono text-[12px] text-fg-3">{t.id}</div>
                        <div className="mt-0.5 font-medium text-fg">{t.concept}</div>
                        {hot && (
                          <Pill tone="info" size="sm" className="mt-1.5">
                            finding in this job
                          </Pill>
                        )}
                      </td>
                      {data.langs.map((l) => (
                        <td key={l.code} className="border-b border-line/70 px-3 py-3">
                          <div className="text-fg">{t.approved[l.code] ?? <span className="text-fg-4">—</span>}</div>
                          {(t.forbidden[l.code] ?? []).map((x) => (
                            <div key={x} className="mt-1 text-[12px] text-fail-2/90">
                              <del className="decoration-fail-2/70">{x}</del>
                            </div>
                          ))}
                        </td>
                      ))}
                    </motion.tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[12.5px] text-fg-3">{data.note}</p>
        </>
      )}
    </Sheet>
  );
}
