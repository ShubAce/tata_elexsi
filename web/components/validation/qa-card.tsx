"use client";

import { motion, useReducedMotion } from "motion/react";
import { ArrowRight } from "lucide-react";
import { useState } from "react";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { QaCase, QaSet } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;

/**
 * Where the verifier failed first: two independent QA passes seeded defect types the generator never produced.
 * Each column is one defect type - hollow = missed (passed unnoticed) before the fixes, filled = blocked.
 * Same column = same case in both strips. Click a cell (or the link) for every case.
 */
export function QaCard({ sets }: { sets: QaSet[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const total = sets.reduce((s, q) => s + q.cases.length, 0);
  return (
    <section className="card relative flex h-full min-w-0 flex-col">
      <header className="px-5 pt-3">
        <div className="flex items-baseline justify-between gap-3">
          <h3 className="text-[14.5px] leading-[22px] font-semibold tracking-[-0.01em] text-fg">Where it failed first</h3>
          <button
            type="button"
            onClick={() => setOpen(sets[0]?.key ?? null)}
            className="group inline-flex shrink-0 cursor-pointer items-center gap-1 rounded text-[12.5px] font-medium text-accent-2 transition-colors hover:text-accent"
          >
            All {total} QA cases
            <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
          </button>
        </div>
        <p className="mt-px flex flex-wrap items-center gap-x-1.5 text-[12px] leading-[18px] text-fg-3">
          Types the generator never seeded ·
          <span className="inline-flex items-center gap-1">
            <i className="size-2 rounded-[2px] bg-accent" /> blocked
          </span>
          <span className="inline-flex items-center gap-1">
            <i className="size-2 rounded-[2px] ring-[1.5px] ring-fail-2/80 ring-inset" /> missed
          </span>
        </p>
      </header>
      {/* side by side with the forest plot the card is exactly as tall as its content; stacked below it (narrow
          screens) it shares a row with the gate card, so it spreads out and adds the honest reading note */}
      <div className="flex flex-1 flex-col justify-center space-y-2 px-5 pt-2 pb-3 @max-[1099px]:space-y-5 @max-[1099px]:py-4">
        {sets.map((q, i) => (
          <QaRows key={q.key} q={q} offset={i * 0.22} onOpen={() => setOpen(q.key)} />
        ))}
        {sets.length > 1 && <BothSets sets={sets} />}
      </div>
      <p className="border-t border-line bg-canvas/30 px-5 py-3 text-[12.5px] leading-relaxed text-fg-2 @min-[1100px]:hidden">
        The before-fix results are the honest generalisation evidence; the verifier was then fixed against exactly these
        findings, so both sets are regression tests now.
      </p>
      <QaSheet sets={sets} open={open} onOpenChange={(v) => !v && setOpen(null)} onTab={setOpen} />
    </section>
  );
}

/** Both QA sets together, summed from the sets themselves: "12 / 24 blocked before the fixes → 24 / 24 after". */
function BothSets({ sets }: { sets: QaSet[] }) {
  const sum = (f: (q: QaSet) => number) => sets.reduce((k, q) => k + f(q), 0);
  return (
    <p className="flex flex-wrap items-baseline justify-between gap-x-2 border-t border-line pt-2 text-[12px] leading-4 text-fg-3">
      <span>Both QA sets · new defect types blocked</span>
      <span className="tnum">
        <b className="font-semibold text-fg">
          {sum((q) => q.before.blocked)} / {sum((q) => q.before.n)}
        </b>{" "}
        before the fixes →{" "}
        <b className="font-semibold text-fg-2">
          {sum((q) => q.blocked)} / {sum((q) => q.n_types)}
        </b>{" "}
        after
      </span>
    </p>
  );
}

function QaRows({ q, offset, onOpen }: { q: QaSet; offset: number; onOpen: () => void }) {
  const types = q.cases.filter((c) => c.kind === "type");
  const controls = q.cases.some((c) => c.kind === "control");
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="truncate text-[12.5px] leading-4 font-medium text-fg">
          {q.label} <span className="font-normal text-fg-3">· {q.n_types} new defect types</span>
        </span>
        {controls && <span className="shrink-0 text-[11.5px] leading-4 text-fg-3">{q.control_pass ? "clean controls pass" : "a control FAILS"}</span>}
      </div>
      <Strip label="before fixes" cases={types} before offset={offset} count={`${q.before.blocked} / ${q.before.n}`} emphasis onOpen={onOpen} />
      <Strip label="after fixes" cases={types} offset={offset + 0.1} count={`${q.blocked} / ${q.n_types}`} onOpen={onOpen} />
    </div>
  );
}

function Strip({
  label,
  cases,
  before,
  offset,
  count,
  emphasis,
  onOpen,
}: {
  label: string;
  cases: QaCase[];
  before?: boolean;
  offset: number;
  count: string;
  emphasis?: boolean;
  onOpen: () => void;
}) {
  const reduce = useReducedMotion() ?? false;
  return (
    <div className="grid h-[18px] grid-cols-[74px_minmax(0,1fr)_46px] items-center gap-x-2 @max-[1099px]:h-[24px]">
      <span className="text-[11.5px] leading-4 text-fg-3">{label}</span>
      <div className="flex gap-[3px]">
        {cases.map((c, i) => {
          const ok = before ? c.blocked_before : c.blocked;
          return (
            <Tip
              key={c.id}
              content={
                <span className="block">
                  <span className="mono text-fg">{c.id}</span> · {c.defect}
                  <span className="mt-1 block text-fg-3">
                    {before
                      ? ok
                        ? "Blocked already before the fixes."
                        : "Passed unnoticed before the fixes."
                      : c.blocked
                        ? `Blocked now by ${c.failed.join(", ")}.`
                        : "Still passes unnoticed."}
                  </span>
                </span>
              }
            >
              <motion.button
                type="button"
                onClick={onOpen}
                aria-label={`${c.id} ${c.defect ?? ""}: ${ok ? "blocked" : "passed unnoticed"} ${label}`}
                className={cn(
                  "block aspect-square max-w-[15px] min-w-0 flex-1 cursor-pointer rounded-[3px] @max-[1099px]:max-w-[19px] outline-none focus-visible:ring-2 focus-visible:ring-accent",
                  ok ? "bg-accent" : "bg-fail-soft ring-[1.5px] ring-fail-2/80 ring-inset",
                )}
                initial={reduce ? false : { opacity: 0, scale: 0.4 }}
                animate={{ opacity: 1, scale: 1 }}
                whileHover={{ scale: 1.18 }}
                whileTap={{ scale: 0.92 }}
                transition={{ duration: 0.3, ease: EASE, delay: reduce ? 0 : 0.75 + offset + i * 0.025 }}
              />
            </Tip>
          );
        })}
      </div>
      <span className={cn("tnum text-right text-[13px] leading-4", emphasis ? "font-semibold text-fg" : "text-fg-2")}>{count}</span>
    </div>
  );
}

/* ------------------------------------------------------------------ every QA case (sheet) */
function QaSheet({
  sets,
  open,
  onOpenChange,
  onTab,
}: {
  sets: QaSet[];
  open: string | null;
  onOpenChange: (v: boolean) => void;
  onTab: (key: string) => void;
}) {
  const cols: Column<QaCase>[] = [
    { key: "id", header: "Case", mono: true, nowrap: true, width: 74, render: (c) => <span className="text-fg">{c.id}</span> },
    {
      key: "defect",
      header: "Seeded defect",
      render: (c) => (
        <span className="block leading-snug">
          <span className="text-fg">{c.defect}</span>
          <span className="mono mt-0.5 block text-[11.5px] text-fg-3">{c.variant}</span>
        </span>
      ),
    },
    {
      key: "before",
      header: "Before fixes",
      nowrap: true,
      render: (c) =>
        c.kind === "control" ? (
          <span className="text-fg-3">control</span>
        ) : c.kind === "task" ? (
          <span className="text-fg-3">task example</span>
        ) : c.blocked_before ? (
          <Pill size="sm" tone="info">blocked</Pill>
        ) : (
          <Pill size="sm" tone="fail">passed unnoticed</Pill>
        ),
    },
    {
      key: "now",
      header: "Now",
      nowrap: true,
      render: (c) =>
        c.kind === "control" ? (
          <Pill size="sm" tone={c.control_pass ? "pass" : "fail"}>{c.verdict ?? (c.control_pass ? "PASS" : "FAIL")}</Pill>
        ) : (
          <Pill size="sm" tone={c.blocked ? "info" : "fail"}>{c.blocked ? `blocked${c.localised ? " · right clause" : ""}` : "passes"}</Pill>
        ),
    },
    {
      key: "failed",
      header: "Failing checks",
      render: (c) =>
        c.failed.length ? <span className="mono text-[11.5px] leading-relaxed text-fg-2">{c.failed.join(" · ")}</span> : <span className="text-fg-3">none</span>,
    },
  ];
  return (
    <Sheet
      open={!!open}
      onOpenChange={onOpenChange}
      width={860}
      title="Independent QA adversarial sets"
      description="Defect types a QA pass seeded by hand — the generator never produces them. Before-fix results are the generalisation evidence; the verifier was then fixed against exactly these findings, so both sets are regression tests now."
    >
      <Tabs value={open ?? sets[0]?.key} onValueChange={onTab}>
        <TabsList className="mb-4">
          {sets.map((q) => (
            <TabsTrigger key={q.key} value={q.key}>
              {q.label} <span className="tnum text-fg-3">{q.cases.length}</span>
            </TabsTrigger>
          ))}
        </TabsList>
        {sets.map((q) => (
          <TabsContent key={q.key} value={q.key} className="space-y-3">
            <p className="text-[13px] leading-relaxed text-fg-2">
              <b className="tnum font-semibold text-fg">
                {q.before.blocked} / {q.before.n}
              </b>{" "}
              new defect types blocked before the fixes ·{" "}
              <b className="tnum font-semibold text-fg">
                {q.blocked} / {q.n_types}
              </b>{" "}
              after, {q.localised} with the right clause
              {q.task_examples_blocked ? ` · ${q.task_examples_blocked} task examples blocked` : ""}.
              {q.before.source && <span className="mt-1 block text-[12px] text-fg-3">Source: {q.before.source}</span>}
            </p>
            <DataTable columns={cols} rows={q.cases} rowKey={(c) => c.id} dense />
          </TabsContent>
        ))}
      </Tabs>
    </Sheet>
  );
}
