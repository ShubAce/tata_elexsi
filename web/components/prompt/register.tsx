"use client";

import Link from "next/link";
import { motion } from "motion/react";
import { ArrowRight, FlaskConical, Lock, Signature } from "lucide-react";
import { useState } from "react";
import { KeyValue } from "@/components/ui/kv";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import type { ChangeOrder } from "./types";

const CHANGE_PAGE_NAME: Record<string, string> = { "/reg-watch": "Reg-Watch", "/translation-qa": "Translation QA", "/prompt": "this page" };

/** How the change order referenced by the shown decision relates to it. */
export type CoMark = { id: string; state: "checking" | "locked" | "refused"; note: string } | null;

/**
 * The simulated QMS change-order register, compact (column 1 of the signature): status per order; the order the
 * shown request references is ringed - cyan while the gate checks it, green once the scope locked, red if refused.
 * Click an order for its approved scope, approvals and evidence.
 */
export function RegisterList({ items, mark, className }: { items: ChangeOrder[]; mark: CoMark; className?: string }) {
  const [open, setOpen] = useState<string | null>(null);
  const co = items.find((c) => c.id === open) ?? null;
  return (
    <div className={cn("min-w-0", className)}>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="label-xs">QMS change orders</span>
        <span className="text-[11.5px] text-fg-3">simulated register</span>
      </div>
      <ul className="space-y-1.5">
        {items.map((c) => {
          const m = mark?.id === c.id ? mark : null;
          return (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => setOpen(c.id)}
                title={`${c.id} · ${c.title}`}
                className={cn(
                  "group block w-full cursor-pointer rounded-lg border px-3 py-1.5 text-left transition-[background-color,border-color,box-shadow] duration-300 active:scale-[.995]",
                  !m && "border-line bg-tint/[.015] hover:border-line-3 hover:bg-tint/[.035]",
                  m?.state === "checking" && "border-accent-line bg-accent-soft/50 shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_9%,transparent)]",
                  m?.state === "locked" && "border-pass/45 bg-pass-soft/60 shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-pass)_12%,transparent)]",
                  m?.state === "refused" && "border-fail/35 bg-fail-soft/50",
                )}
              >
                <div className="flex h-5 min-w-0 items-center gap-2">
                  <span className="mono shrink-0 text-[12.5px] font-medium text-fg">{c.id}</span>
                  <Pill size="sm" tone={c.tone} className="shrink-0">
                    {c.status}
                  </Pill>
                  {/* the request's own order shows the gate's note instead of its title (title stays in the tooltip) */}
                  <span className={cn("min-w-0 flex-1 truncate text-[12.5px] text-fg-2", m && "hidden")} title={c.title}>
                    {c.title}
                  </span>
                  {m && (
                    <motion.span
                      key={m.state}
                      initial={{ opacity: 0, x: 4 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ duration: 0.25 }}
                      className={cn(
                        "ml-auto inline-flex shrink-0 items-center gap-1 text-[11.5px] font-medium",
                        m.state === "checking" && "text-accent-2",
                        m.state === "locked" && "text-pass-2",
                        m.state === "refused" && "text-fail-2",
                      )}
                    >
                      {m.state === "locked" && <Lock className="size-3" strokeWidth={2.6} />}
                      {m.note}
                    </motion.span>
                  )}
                </div>
              </button>
            </li>
          );
        })}
      </ul>

      <Sheet
        open={!!co}
        onOpenChange={(v) => !v && setOpen(null)}
        title={co ? `${co.id} · ${co.title}` : ""}
        description={co ? `${co.type} · origin: ${co.origin}` : undefined}
        width={600}
      >
        {co && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center gap-2">
              <Pill tone={co.tone} size="lg">
                {co.status}
              </Pill>
              {co.change_id && (
                <Pill tone="neutral" size="lg">
                  implements change {co.change_id}
                  {co.change_status ? ` · ${co.change_status}` : ""}
                </Pill>
              )}
              <span className="text-[12px] text-fg-3">Simulated QMS record — synthetic, fictitious approvals and evidence</span>
            </div>
            {co.approval_problem && <p className="text-[13px] text-fail-2">{co.approval_problem}</p>}
            <section>
              <h4 className="label-xs mb-2">Approved scope</h4>
              <KeyValue
                labelWidth={130}
                rows={[
                  { label: "Kind", value: co.kind, mono: true },
                  { label: "Scope", value: co.scope_text, mono: true },
                  ...(co.effectivity?.from ? [{ label: "Effective from", value: `${co.effectivity.from}${co.effectivity.basis ? ` (${co.effectivity.basis})` : ""}` }] : []),
                  ...(co.effectivity?.note ? [{ label: "Effectivity", value: co.effectivity.note }] : []),
                  ...(co.disposition ? [{ label: "Existing stock", value: co.disposition }] : []),
                ]}
              />
            </section>
            {(co.approvals.length > 0 || co.approved_by) && (
              <section>
                <h4 className="label-xs mb-2 flex items-center gap-1.5">
                  <Signature className="size-3.5" /> Approvals
                </h4>
                <ul className="space-y-1.5">
                  {co.approvals.map((a) => (
                    <li key={a.role + a.date} className="flex items-center justify-between gap-3 rounded-lg border border-line px-3 py-2 text-[13px]">
                      <span className="text-fg">{a.role}</span>
                      <span className="text-fg-3">
                        {a.by} · <span className="mono tnum">{a.date}</span>
                      </span>
                    </li>
                  ))}
                  {co.approved_by && co.approvals.length === 0 && (
                    <li className="flex items-center justify-between gap-3 rounded-lg border border-line px-3 py-2 text-[13px]">
                      <span className="text-fg">{co.approved_by}</span>
                      <span className="mono tnum text-fg-3">{co.approved_on}</span>
                    </li>
                  )}
                </ul>
              </section>
            )}
            {co.evidence.length > 0 && (
              <section>
                <h4 className="label-xs mb-2 flex items-center gap-1.5">
                  <FlaskConical className="size-3.5" /> Evidence on file
                </h4>
                <ul className="space-y-1.5 text-[13px] text-fg-2">
                  {co.evidence.map((e) => (
                    <li key={e} className="flex gap-2">
                      <span className="mt-2 size-1 shrink-0 rounded-full bg-fg-3" />
                      {e}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {co.change_page && co.change_page !== "/prompt" && (
              <Link href={co.change_page} className="inline-flex items-center gap-1.5 text-[13px] text-accent-2 hover:underline">
                Change {co.change_id} is implemented on {CHANGE_PAGE_NAME[co.change_page] ?? co.change_page}
                <ArrowRight className="size-3.5" />
              </Link>
            )}
          </div>
        )}
      </Sheet>
    </div>
  );
}
