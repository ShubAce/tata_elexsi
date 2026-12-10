"use client";

import { motion, useReducedMotion } from "motion/react";
import { ArrowRight, ChevronDown, ScrollText, TriangleExclamationPoint } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { CountUp } from "@/components/ui/count-up";
import { Hash } from "@/components/ui/hash";
import { KeyValue } from "@/components/ui/kv";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { Stat, StatStrip } from "@/components/ui/stat";
import { Timeline } from "@/components/ui/timeline";
import { cn } from "@/lib/utils";
import { int, lbPct, utcStamp } from "./format";
import type { Caveat, CleanSet, Pooled, RunInfo, RunLogEntry, SummaryReady } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;

/* ================================================================== pooled evidence (one strip, hairline cells) */
export function EvidenceStrip({ data, onOpenClean }: { data: SummaryReady; onOpenClean: () => void }) {
  const by = (k: Pooled["key"]) => data.pooled.find((p) => p.key === k);
  const all = by("all");
  const hold = by("holdout");
  const major = by("major");
  const clean: CleanSet = data.clean;
  const run = data.run;
  const of = (n?: number | null) => <span className="text-fg-3"> / {int(n)}</span>;
  return (
    <StatStrip className="grid-cols-2 lg:grid-cols-5">
      {all && (
        <Stat
          label="All seeded defects caught"
          value={
            <>
              <CountUp value={all.caught} />
              {of(all.n)}
            </>
          }
          sub={`${data.classes.length} classes × ${data.gate.per_class_n} · lower bound ${lbPct(all.lb)}`}
        />
      )}
      {hold && (
        <Stat
          label="Hold-out classes"
          value={
            <>
              <CountUp value={hold.caught} />
              {of(hold.n)}
            </>
          }
          sub={`kept out of development · LB ${lbPct(hold.lb)} labels · ${lbPct(hold.artwork?.lb)} artworks`}
        />
      )}
      {major && (
        <Stat
          label="Major / company policy"
          value={
            <>
              <CountUp value={major.caught} />
              {of(major.n)}
            </>
          }
          sub={`${major.classes} classes, not gated · LB ${lbPct(major.lb)} · ${lbPct(major.artwork?.lb)} artworks`}
        />
      )}
      <button
        type="button"
        onClick={onOpenClean}
        className="group flex cursor-pointer flex-col text-left transition-colors duration-150 outline-none hover:bg-tint/[.025] focus-visible:bg-tint/[.04]"
        aria-label="Open an example clean label the verifier passed"
      >
        <Stat
          label={
            <>
              Clean labels passed
              <ArrowRight className="text-accent-2 opacity-0 transition-[opacity,translate] duration-150 group-hover:translate-x-0.5 group-hover:opacity-100" />
            </>
          }
          value={
            <>
              <CountUp value={clean.n - clean.false_alarms} />
              {of(clean.n)}
            </>
          }
          sub={`${clean.artwork?.n ?? "–"} artworks × ${data.run.clean_lots_per_variant ?? "–"} ERP lots · ${clean.false_alarms} false alarms, ${clean.warnings ?? 0} warnings`}
        />
      </button>
      <Stat
        label="Final run"
        value={<CountUp value={run.labels ?? 0} />}
        unit="labels"
        sub={`rendered + verified in ${run.wall_s != null ? Math.round(run.wall_s) : "–"} s on ${run.workers ?? "–"} workers · seed ${run.seed ?? "–"}`}
      />
    </StatStrip>
  );
}

/* ================================================================== validity caveats (titles always visible) */
export function CaveatsCard({ caveats, flash }: { caveats: Caveat[]; flash?: boolean }) {
  const [open, setOpen] = useState<number | null>(null);
  const reduce = useReducedMotion() ?? false;
  return (
    <section
      id="caveats"
      className={cn(
        "card relative flex h-full min-w-0 scroll-mt-24 flex-col transition-shadow duration-700",
        flash &&
          "shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-warn)_55%,transparent),0_0_32px_-8px_color-mix(in_srgb,var(--color-warn)_45%,transparent)]",
      )}
    >
      <header className="flex items-start justify-between gap-4 px-5 pt-4">
        <div className="flex min-w-0 items-start gap-3">
          <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-warn-soft text-warn-2 ring-1 ring-warn/25 [&_svg]:size-4">
            <TriangleExclamationPoint />
          </span>
          <div className="min-w-0">
            <h3 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">
              Validity caveats <span className="tnum font-normal text-fg-3">{caveats.length}</span>
            </h3>
            <p className="mt-0.5 text-[13px] leading-snug text-fg-3">Read before quoting any number — every label here is synthetic and rendered by LabelTwin itself.</p>
          </div>
        </div>
      </header>
      <ol className="mt-3 flex-1 divide-y divide-line border-t border-line">
        {caveats.map((c) => {
          const on = open === c.id;
          return (
            <li key={c.id}>
              <button
                type="button"
                aria-expanded={on}
                onClick={() => setOpen(on ? null : c.id)}
                className={cn(
                  "group flex w-full cursor-pointer items-start gap-3 px-5 py-2.5 text-left transition-colors duration-150 outline-none hover:bg-tint/[.025] focus-visible:bg-tint/[.035] active:bg-tint/[.05]",
                  on && "bg-tint/[.02]",
                )}
              >
                <span className="mono tnum mt-[2px] w-5 shrink-0 text-[11.5px] text-fg-3">{String(c.id).padStart(2, "0")}</span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[13.5px] font-medium text-fg">{c.title}</span>
                  <motion.span
                    className="mt-0.5 block overflow-hidden"
                    initial={false}
                    animate={{ height: on ? "auto" : 20 }}
                    transition={{ duration: reduce ? 0 : 0.3, ease: EASE }}
                  >
                    {/* stored with the evaluated run (older wording keeps a spaced hyphen) - shown with a dash */}
                    <span className={cn("block text-[12.5px] leading-5 transition-colors", on ? "text-fg-2" : "truncate text-fg-3")}>{c.text.replace(/ - /g, " — ")}</span>
                  </motion.span>
                </span>
                <ChevronDown
                  className={cn("mt-1 size-4 shrink-0 text-fg-3 transition-transform duration-300 group-hover:text-fg-2", on && "rotate-180")}
                />
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/* ================================================================== protocol + run log */
export function ProtocolCard({ data, onOpenRuns }: { data: SummaryReady; onOpenRuns: () => void }) {
  const r: RunInfo = data.run;
  const hist = data.runs.length;
  const files = Object.keys(r.verifier_files);
  return (
    <section className="card relative flex h-full min-w-0 flex-col">
      <header className="px-5 pt-4">
        <h3 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">How the numbers were made</h3>
        <p className="mt-0.5 text-[13px] text-fg-3">Protocol of the final run — blind verification, fixed in advance</p>
      </header>
      <div className="flex-1 px-5 pt-2">
        <KeyValue
          labelWidth={118}
          rows={[
            { label: "Caught means", value: <span className="text-fg-2">{r.definition_caught}</span> },
            { label: "The verifier sees", value: <span className="text-fg-2">{r.verifier_inputs}</span> },
            {
              label: "Test set",
              value: (
                <span className="tnum text-fg-2">
                  {int(r.defective)} seeded (one defect per label) + {int(r.clean)} clean = {int(r.labels)} labels from{" "}
                  {r.variants ?? "–"} artworks
                </span>
              ),
            },
            {
              label: "Artwork level",
              value: <span className="text-fg-2">{data.artwork_definition ?? "–"}</span>,
            },
            {
              label: "Precision",
              value: (
                <span className="text-fg-2">
                  <span className="tnum font-medium text-fg">{data.precision_label_level != null ? data.precision_label_level.toFixed(3) : "–"}</span>{" "}
                  at label level — depends on the defect prevalence of the test set
                </span>
              ),
            },
            {
              label: "Final run",
              value: (
                <span className="text-fg-2">
                  <span className="mono text-fg">seed {r.seed}</span> — {r.seed_used_before ? "used by an earlier run" : "never used by an earlier logged run"} ·{" "}
                  {utcStamp(r.ts)}
                </span>
              ),
            },
            {
              label: "Verifier",
              value: (
                <span className="flex flex-wrap items-center gap-2 text-fg-2">
                  <Hash value={r.verifier_sha256} />
                  <span className="text-[12.5px] text-fg-3" title={files.join(", ")}>
                    sha256 of {files.length ? `${files.length} source files + rule packs` : "its sources"}
                  </span>
                </span>
              ),
            },
          ]}
        />
      </div>
      <div className="mt-3 flex items-center justify-between gap-3 border-t border-line px-5 py-3">
        <span className="text-[12.5px] text-fg-3">Bounds rounded conservatively: lower bounds down, upper bounds up.</span>
        <Button variant="ghost" size="xs" icon={<ScrollText className="size-3.5" />} onClick={onOpenRuns}>
          Run log · {hist}
        </Button>
      </div>
    </section>
  );
}

export function RunLogSheet({ runs, open, onOpenChange }: { runs: RunLogEntry[]; open: boolean; onOpenChange: (v: boolean) => void }) {
  const items = [...runs].reverse().map((r, i) => {
    const hl = (a: [number, number] | null) => (a ? `${int(a[0])} / ${int(a[1])}` : null);
    const facts = [
      r.labels ? `${int(r.labels)} labels` : null,
      hl(r.critical) ? `critical ${hl(r.critical)}` : null,
      hl(r.holdout) && r.holdout?.[1] ? `hold-out ${hl(r.holdout)}` : null,
      hl(r.major) ? `major ${hl(r.major)}` : null,
      r.false_alarms ? `${r.false_alarms[0]} / ${int(r.false_alarms[1])} false alarms` : null,
      r.wall_s ? `${Math.round(r.wall_s)} s` : null,
    ].filter(Boolean);
    return {
      key: `${r.ts}-${r.seed}-${i}`,
      tone: r.reported ? ("info" as const) : ("neutral" as const),
      title: (
        <span className="flex flex-wrap items-center gap-2">
          <span className="capitalize">{r.mode ?? "run"}</span>
          <span className="mono text-[12.5px] text-fg-2">seed {r.seed ?? "–"}</span>
          {r.reported && <Pill size="sm" tone="info">reported on this page</Pill>}
          {r.historical && <Pill size="sm" tone="neutral" dot={false}>reconstructed</Pill>}
        </span>
      ),
      meta: <span className="mono">{r.ts ?? "–"}</span>,
      body: (
        <span className="block space-y-1">
          {facts.length > 0 && <span className="tnum block text-fg-2">{facts.join(" · ")}</span>}
          {r.source && <span className="block text-fg-3">{r.source}</span>}
          {r.verifier_sha256 && <span className="mono block text-[11.5px] text-fg-3">verifier {r.verifier_sha256.slice(0, 16)}…</span>}
        </span>
      ),
    };
  });
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      width={600}
      title="Evaluation run log"
      description="Every run is logged in out/eval/runs.jsonl — mode, seed, verifier hash and headline numbers. Newest first."
    >
      <Timeline items={items} />
    </Sheet>
  );
}
