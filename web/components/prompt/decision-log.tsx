"use client";

import { ListFilter, ScrollText } from "lucide-react";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { DataTable, type Column } from "@/components/ui/data-table";
import { MeterList } from "@/components/ui/meter";
import { cn, fmtTime } from "@/lib/utils";
import { providerName } from "./model-chip";
import type { Decision } from "./types";

/** Every interpreted request (accepted or refused), newest first; click one to dissect it in the flow above. */
export function DecisionLog({
  items,
  total,
  selected,
  onSelect,
  className,
}: {
  items: Decision[];
  total: number;
  selected: string | null;
  onSelect: (id: string) => void;
  className?: string;
}) {
  const columns: Column<Decision>[] = [
    {
      key: "verdict",
      header: "Decision",
      nowrap: true,
      width: 118,
      render: (d) => (
        <span className={cn("inline-flex items-center gap-2 text-[11.5px] font-semibold tracking-[.07em] uppercase", d.accepted ? "text-pass-2" : "text-fail-2")}>
          <i
            className={cn(
              "size-2 rounded-full",
              d.accepted
                ? "bg-pass-2 shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-pass)_18%,transparent)]"
                : "bg-fail-2 shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-fail)_16%,transparent)]",
            )}
          />
          {d.accepted ? "Accepted" : "Refused"}
        </span>
      ),
    },
    { key: "ts", header: "Time", nowrap: true, width: 112, render: (d) => <span className="mono tnum text-[12px] text-fg-3">{fmtTime(d.ts)}</span> },
    /* the two text columns share the remaining width (w-0 min-w-full: they never widen the table, they truncate) */
    {
      key: "prompt",
      header: "Request",
      width: "56%",
      render: (d) => (
        <span className="block w-0 min-w-full truncate text-fg" title={d.prompt}>
          “{d.prompt}”
        </span>
      ),
    },
    {
      key: "headline",
      header: "Reason",
      width: "44%",
      render: (d) => (
        <span className="block w-0 min-w-full truncate text-[13px] text-fg-3" title={d.reason}>
          {d.headline}
        </span>
      ),
    },
    { key: "model", header: "Read by", nowrap: true, align: "right", render: (d) => <span className="text-[12.5px] text-fg-3">{providerName(d.provenance?.provider ?? "")}</span> },
  ];
  return (
    <Card
      title="Decision log"
      description="Every interpreted request is stored with its reason · refusals are also written to the ledger · click one to dissect it"
      icon={<ScrollText />}
      actions={
        total > 0 ? (
          <span className="text-[12.5px] text-fg-3">
            <CountUp value={total} className="font-medium text-fg-2" /> stored
          </span>
        ) : undefined
      }
      className={cn("flex flex-col", className)}
      pad="none"
      bodyClassName="min-h-0 flex-1"
    >
      <DataTable
        columns={columns}
        rows={items}
        rowKey={(d) => d.id}
        selectedKey={selected}
        onRowClick={(d) => onSelect(d.id)}
        dense
        bare
        maxHeight={330}
        className="rounded-b-lg border-t border-line"
        empty="No decision yet — every interpreted request lands here, accepted or refused, with its reason."
      />
    </Card>
  );
}

const STOPS: { key: string; label: string }[] = [
  { key: "intent", label: "Not a supported label change" },
  { key: "co_ref", label: "No change order referenced" },
  { key: "register", label: "Change order not in the register" },
  { key: "approved", label: "Change order not APPROVED" },
  { key: "recipe", label: "No implementation recipe" },
  { key: "scope", label: "Outside the approved scope" },
];

/** Where the QMS gate stopped the stored requests (refusals are part of the design, not errors). */
export function GateStops({ stops, className }: { stops: Record<string, number>; className?: string }) {
  const total = Object.values(stops).reduce((a, b) => a + b, 0);
  const refused = total - (stops.accepted ?? 0);
  const items = [
    ...STOPS.filter((s) => s.key !== "recipe" || (stops.recipe ?? 0) > 0).map((s) => ({ label: s.label, value: stops[s.key] ?? 0, color: "var(--color-fg-3)" })),
    { label: "Accepted · passed every step", value: stops.accepted ?? 0, color: "var(--color-pass)" },
  ];
  return (
    <Card title="Where the gate stopped requests" description="Across every stored decision" icon={<ListFilter />} className={cn("flex flex-col", className)} bodyClassName="flex-1">
      {total === 0 ? (
        <p className="rounded-lg border border-dashed border-line-2 px-4 py-6 text-center text-[13px] leading-relaxed text-fg-3">
          No request yet. Refusals are part of the design: each one names the gate step that stopped it.
        </p>
      ) : (
        <>
          <div className="mb-4 flex items-baseline gap-2">
            <CountUp value={refused} className="text-[26px] leading-none font-semibold tracking-[-0.025em] text-fg" />
            <span className="text-[13px] text-fg-3">of {total} refused by rules</span>
          </div>
          <MeterList items={items} max={Math.max(1, ...items.map((i) => i.value))} className="space-y-2.5" />
        </>
      )}
    </Card>
  );
}
