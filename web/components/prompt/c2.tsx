"use client";

import { AnimatePresence, motion } from "motion/react";
import { Ban, CornerDownLeft, FileDiff, Lock, Printer, RotateCcw, ScanLine, Signature } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { DataTable, type Column } from "@/components/ui/data-table";
import { ESignDialog } from "@/components/ui/esign-dialog";
import { Hash } from "@/components/ui/hash";
import { ImageCompare } from "@/components/ui/image-compare";
import { ImageFrame } from "@/components/ui/image-frame";
import { JobProgress } from "@/components/ui/job-progress";
import { KeyValue } from "@/components/ui/kv";
import { Pill, verdictTone } from "@/components/ui/pill";
import { SectionHeader } from "@/components/ui/section";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { Stat, StatStrip } from "@/components/ui/stat";
import { Steps, type StepState } from "@/components/ui/steps";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Timeline } from "@/components/ui/timeline";
import { ApiError, apiPost, refreshAll } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { cn, fmtInt, fmtTime, fmtUtc } from "@/lib/utils";
import { EASE, VerdictStamp } from "./decision";
import { providerName } from "./model-chip";
import type { C2Result, C2Row, C2View, Decision, RedlineItem } from "./types";

const SIGNERS = [
  { role: "Regulatory Affairs", name: "RA reviewer (simulated)" },
  { role: "Quality Assurance", name: "QA reviewer (simulated)" },
];

function changeLabel(it: RedlineItem) {
  if (it.kind === "barcode") return "GS1 DataMatrix";
  if (/^\d{4}-\d{2}-\d{2}$/.test(it.before)) return "Use-by date";
  if (it.before.includes("(17)")) return "UDI text (HRI)";
  return it.kind;
}

/* ------------------------------------------------------------------------------------------------ what C2 does */
function Plan({ variants }: { variants: number | null }) {
  const items = [
    { icon: <Printer />, title: "Print proofs before / after", body: `${variants ? `${variants} variants` : "Every affected variant"} with lot-specific use-by and GS1 AI (17)` },
    { icon: <ScanLine />, title: "Blind verification", body: "The Verify agent re-checks each new proof against the active rule packs" },
    { icon: <Ban />, title: "Stale 36-month proofs must fail", body: "An old proof printed after the change is blocked, not shipped" },
    { icon: <Signature />, title: "RA + QA e-sign the release", body: "Draft label-change record LCR-C2; nothing ships before" },
  ];
  return (
    <ul className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
      {items.map((it) => (
        <li key={it.title} className="flex gap-3">
          <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.04] text-fg-2 ring-1 ring-line [&_svg]:size-4">{it.icon}</span>
          <span className="min-w-0">
            <span className="block text-[13.5px] font-medium text-fg">{it.title}</span>
            <span className="mt-0.5 block text-[12.5px] leading-snug text-fg-3">{it.body}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/* ------------------------------------------------------------------------------------------------ proof viewer */
function ProofViewer({ row }: { row: C2Row }) {
  const [mode, setMode] = useState<"redline" | "compare">("redline");
  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          Print proof <span className="mono text-[13px] font-medium text-fg-2">{row.variant_id}</span>
        </span>
      }
      description={
        <span className="tnum">
          lot <span className="mono">{row.lot}</span> · made {row.mfg_date} ·{" "}
          <span className="whitespace-nowrap">
            use-by {row.expiry_before} → <span className="text-fg">{row.expiry_after}</span>
          </span>
        </span>
      }
      icon={<FileDiff />}
      className="flex h-full flex-col"
      bodyClassName="flex flex-1 flex-col"
      actions={
        <Tabs value={mode} onValueChange={(v) => setMode(v as "redline" | "compare")}>
          <TabsList variant="pill">
            <TabsTrigger value="redline">Redline</TabsTrigger>
            <TabsTrigger value="compare">Before / after</TabsTrigger>
          </TabsList>
        </Tabs>
      }
    >
      <Tabs value={mode} className="flex-1">
        <TabsContent value="redline">
          {row.redline_url ? (
            <ImageFrame src={row.redline_url} full={row.redline_full} alt={`Redline ${row.variant_id} (C2)`} />
          ) : (
            <div className="grid h-60 place-items-center rounded-xl bg-canvas/60 text-[13px] text-fg-3 ring-1 ring-line">No redline for this variant</div>
          )}
        </TabsContent>
        <TabsContent value="compare">
          {row.before_url && row.after_url && (
            <ImageCompare
              key={row.variant_id}
              before={row.before_url}
              after={row.after_url}
              beforeLabel={`36-month rule · use-by ${row.expiry_before}`}
              afterLabel={`60-month rule · use-by ${row.expiry_after}`}
              alt={`Print proof ${row.variant_id}`}
              autoSweep
            />
          )}
        </TabsContent>
      </Tabs>

      <div className="mt-4 grid gap-4 border-t border-line pt-4 md:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div className="min-w-0">
          <div className="label-xs mb-2">Changed on this proof</div>
          <ul className="space-y-1.5">
            {row.changes.map((c, i) => (
              <li key={i} className="grid grid-cols-[112px_minmax(0,1fr)] items-baseline gap-3 text-[12.5px]">
                <span className="text-fg-3">{changeLabel(c)}</span>
                <span className="mono min-w-0 truncate" title={`${c.before} → ${c.after}`}>
                  <span className="text-fg-3 line-through decoration-fail-2/60">{c.before}</span>
                  <span className="px-1.5 text-fg-4">→</span>
                  <span className="text-fg">{c.after}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div className="min-w-0">
          <div className="label-xs mb-2">Same lot, old 36-month proof</div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Pill tone={verdictTone(row.stale_proof_verdict)} size="sm">
              {row.stale_proof_verdict} · blocked
            </Pill>
            {row.stale_proof_failed.map((id) => (
              <span key={id} className="mono rounded-md bg-tint/[.04] px-1.5 py-0.5 text-[11.5px] text-fg-2 ring-1 ring-line">
                {id}
              </span>
            ))}
          </div>
          <div className="mt-2 text-[12px] leading-snug text-fg-3">
            {row.static_content_unchanged ? "Static content identical" : "Static content changed"} ·{" "}
            {row.pre_effectivity_lot_unchanged ? "earlier lots keep 36 months" : "earlier lots changed"}
          </div>
        </div>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ result */
function Result({ res, selected, onSelect }: { res: C2Result; selected: string; onSelect: (v: string) => void }) {
  const s = res.stats;
  const pass = s.verdicts_after?.PASS ?? 0;
  const row = res.rows.find((r) => r.variant_id === selected) ?? res.rows[0];
  const columns: Column<C2Row>[] = [
    {
      key: "short",
      header: "Variant · lot",
      nowrap: true,
      render: (r) => (
        <span className="block leading-tight">
          <span className="mono block text-[12.5px] font-medium text-fg">{r.short}</span>
          <span className="mono block text-[11.5px] text-fg-3">{r.lot}</span>
        </span>
      ),
    },
    {
      key: "expiry",
      header: "New use-by",
      nowrap: true,
      render: (r) => (
        <span className="block leading-tight tnum" title={`${r.expiry_before} → ${r.expiry_after}`}>
          <span className="block text-[12.5px] font-medium text-fg">{r.expiry_after}</span>
          <span className="block text-[11.5px] text-fg-3">
            was <span className="line-through decoration-fg-4">{r.expiry_before}</span>
          </span>
        </span>
      ),
    },
    {
      key: "verdict",
      header: "Proof",
      align: "right",
      render: (r) => (
        <Pill size="sm" tone={verdictTone(r.verdict_after)}>
          {r.verdict_after}
        </Pill>
      ),
    },
  ];
  return (
    <div className="space-y-4">
      <StatStrip cols={5}>
        <Stat label="Artwork versions created" value={<CountUp value={s.artwork_versions_created ?? 0} />} sub={`static content identical ${fmtInt(s.static_content_unchanged)}/${fmtInt(s.proofs)}`} />
        <Stat label="New print proofs" value={<CountUp value={pass} />} unit={`/ ${s.proofs} PASS`} tone="pass" sub="blind-verified against the active rule packs" />
        <Stat label="Stale 36-month proofs" value={<CountUp value={s.stale_36_month_proofs_blocked ?? 0} />} unit="blocked" sub="the verifier fails the old use-by" />
        <Stat label="Planned batches" value={<CountUp value={s.planned_batches_after_effectivity ?? 0} />} unit="lots" sub="made from the effectivity date get 60 months" />
        <Stat label="Machine time" value={<CountUp value={res.timing_s.total ?? 0} decimals={1} />} unit="s" sub="proofs, verification and redlines" />
      </StatStrip>

      <Stagger inView className="grid grid-cols-12 items-stretch gap-4" step={0.08}>
        <StaggerItem className="col-span-12 xl:col-span-7">{row && <ProofViewer row={row} />}</StaggerItem>
        <StaggerItem className="col-span-12 flex xl:col-span-5">
        <Card
          title={`${res.rows.length} affected variants`}
          description="Variable data only · use-by 36 → 60 months · click a row to inspect its proof"
          className="flex w-full flex-col"
          pad="none"
          bodyClassName="relative min-h-[420px] flex-1"
        >
          <DataTable
            columns={columns}
            rows={res.rows}
            rowKey={(r) => r.variant_id}
            selectedKey={row?.variant_id}
            onRowClick={(r) => onSelect(r.variant_id)}
            dense
            bare
            className="absolute inset-0 rounded-b-lg border-t border-line"
          />
        </Card>
        </StaggerItem>
      </Stagger>
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ release */
function ReleaseGate({ c2, onRelease }: { c2: C2View; onRelease: () => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const res = c2.result;
  const lcr = res?.lcr;
  if (!res) return null;
  const released = c2.status === "released";
  return (
    <Card
      title="Label-change record and release"
      description="What RA and QA sign: the verify reports of the new print proofs (sha256-bound)"
      icon={<Signature />}
      pad="none"
    >
      <div className="grid grid-cols-12 gap-0">
        <div className="col-span-12 px-5 pt-3 pb-5 lg:col-span-7 lg:border-r lg:border-line">
          {lcr ? (
            <KeyValue
              labelWidth={150}
              rows={[
                {
                  label: "Record",
                  value: (
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="mono text-[12.5px]">{lcr.record_id}</span>
                      <Pill size="sm" tone={released ? "pass" : "warn"}>
                        {released ? "released" : "draft · pending RA/QA e-signature"}
                      </Pill>
                    </span>
                  ),
                },
                { label: "Change order", value: <span className="mono text-[12.5px]">{lcr.change_order}</span> },
                { label: "Requested by prompt", value: <span className="text-fg">“{lcr.requested_by_prompt}”</span> },
                { label: "Parsed by", value: providerName(lcr.parsed_by) },
                {
                  label: "Affected",
                  value: (
                    <span className="tnum">
                      {lcr.affected.variants} variants ·{" "}
                      {Object.entries(lcr.affected.by_market)
                        .map(([m, n]) => `${m} ${n}`)
                        .join(" · ")}
                    </span>
                  ),
                },
                { label: "Artwork / UDI-DI", value: `${lcr.artwork_change ? "artwork change" : "no artwork change"} · ${lcr.udi_di_change ? "new UDI-DI" : "UDI-DI unchanged"}` },
                { label: "Outcome", value: <span className="leading-relaxed text-fg-2">{lcr.outcome}</span> },
              ]}
            />
          ) : (
            <p className="py-6 text-[13px] text-fg-3">The label-change record LCR-C2 was not written.</p>
          )}
        </div>
        <div className="col-span-12 flex flex-col px-5 pt-4 pb-5 lg:col-span-5">
          {released ? (
            <>
              <div className="mb-3 flex items-center gap-2">
                <Pill tone="pass" size="lg">
                  Released
                </Pill>
                {c2.released && <span className="tnum text-[12px] text-fg-3">{fmtUtc(c2.released.ts)}</span>}
              </div>
              <Timeline
                items={[
                  ...c2.signatures.map((s) => ({
                    key: String(s.seq),
                    tone: "pass" as const,
                    title: `${s.role} · ${s.meaning}`,
                    meta: <span className="mono tnum">{fmtTime(s.ts)}</span>,
                    body: (
                      <span className="flex flex-wrap items-center gap-2 text-fg-3">
                        {s.signed_by} <Hash value={s.hash} n={6} />
                      </span>
                    ),
                  })),
                  ...(c2.released
                    ? [
                        {
                          key: "rel",
                          tone: "info" as const,
                          title: "C2 released",
                          meta: <span className="mono tnum">#{c2.released.seq}</span>,
                          body: (
                            <span className="flex flex-wrap items-center gap-2 text-fg-3">
                              {c2.released.note ?? "released after RA + QA e-signatures"} <Hash value={c2.released.hash} n={6} />
                            </span>
                          ),
                        },
                      ]
                    : []),
                ]}
              />
            </>
          ) : (
            <>
              <div className="label-xs mb-2">Human gate</div>
              <p className="text-[13.5px] leading-relaxed text-fg-2">
                Regulatory Affairs, then Quality Assurance e-sign the {res.rows.length} verify reports. The signatures are
                chained into the ledger; only then is C2 released.
              </p>
              <ul className="mt-4 space-y-2">
                {SIGNERS.map((s) => (
                  <li key={s.role} className="flex items-center gap-3 rounded-lg border border-dashed border-line-2 px-3 py-2 text-[13px]">
                    <span className="grid size-6 place-items-center rounded-full bg-tint/[.04] text-fg-3 ring-1 ring-line">
                      <Lock className="size-3" />
                    </span>
                    <span className="text-fg">{s.role}</span>
                    <span className="ml-auto text-[12px] text-fg-3">not signed</span>
                  </li>
                ))}
              </ul>
              <div className="mt-auto pt-5">
                <Button variant="gold" size="lg" icon={<Signature className="size-4" />} onClick={() => setOpen(true)} className="w-full">
                  Approve &amp; release C2
                </Button>
              </div>
              <ESignDialog
                open={open}
                onOpenChange={setOpen}
                title="Approve & release change C2"
                meaning={`Approve the ${res.rows.length} new print proofs for CO-0002 (use-by 36 → 60 months for lots made from ${c2.change_order.effective_from}) and release C2.`}
                signers={SIGNERS}
                onSign={onRelease}
                confirmLabel="Sign & release"
              >
                <div className="grid grid-cols-3 gap-2 text-center">
                  {[
                    { k: "New proofs PASS", v: `${res.stats.verdicts_after?.PASS ?? 0}/${res.stats.proofs}` },
                    { k: "Stale proofs blocked", v: String(res.stats.stale_36_month_proofs_blocked) },
                    { k: "Artwork versions", v: String(res.stats.artwork_versions_created) },
                  ].map((x) => (
                    <div key={x.k} className="rounded-lg border border-line bg-tint/[.02] px-2 py-2.5">
                      <div className="tnum text-[18px] font-semibold text-fg">{x.v}</div>
                      <div className="mt-0.5 text-[11.5px] text-fg-3">{x.k}</div>
                    </div>
                  ))}
                </div>
              </ESignDialog>
            </>
          )}
        </div>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ panel */
export function C2Panel({
  c2,
  decisions,
  job,
  launching,
  onImplement,
  onUseApproved,
  className,
}: {
  c2: C2View;
  decisions: Decision[];
  /** the implement-prompt job (running, or finished but not yet reflected in c2) */
  job: JobView | null;
  /** "Implement C2" was clicked; the job has not reported yet */
  launching?: boolean;
  onImplement: () => void;
  onUseApproved: () => void;
  className?: string;
}) {
  const [selected, setSelected] = useState("MTC-PB-3015_EU_BOX");
  const running = job?.status === "running";
  const jobEnded = job && !running && job.status !== "done";
  const candidate = useMemo(() => decisions.find((d) => d.id === c2.candidate) ?? null, [decisions, c2.candidate]);
  const implementedBy = useMemo(() => decisions.find((d) => d.id === c2.implemented_by) ?? null, [decisions, c2.implemented_by]);
  const st = c2.status;
  const steps: { label: string; sub: string; state: StepState }[] = [
    { label: "Accepted request", sub: "CO-0002 · full approved scope", state: st === "locked" ? "now" : "done" },
    {
      label: "Implement & verify",
      sub: "proofs · blind verification · redlines",
      state: st === "locked" ? "todo" : st === "ready" ? (jobEnded && job?.status === "failed" ? "fail" : "now") : "done",
    },
    { label: "Approve & release", sub: "RA + QA e-signatures", state: st === "released" ? "done" : st === "implemented" ? "now" : "todo" },
  ];
  const co = c2.change_order;

  const release = async () => {
    try {
      await apiPost("/api/prompt/release");
      toast.success("C2 approved and released", { description: "RA + QA e-signatures chained into the ledger" });
      refreshAll();
    } catch (e) {
      if (e instanceof ApiError) throw new Error(e.message);
      throw e;
    }
  };

  return (
    <section id="c2" className={cn("scroll-mt-24", className)}>
      <SectionHeader
        title={`Change C2 · ${co.id} ${(co.field ?? "").replace(/_months$/, "").replace(/_/g, " ")} ${co.from} → ${co.to} months`}
        description={co.effectivity_note ?? undefined}
        right={
          <Pill tone={st === "released" ? "pass" : st === "implemented" ? "warn" : "neutral"} size="lg">
            {st === "released" ? "released" : st === "implemented" ? "implemented · pending RA/QA" : running ? "implementing" : st === "ready" ? "ready to implement" : "waiting for an accepted request"}
          </Pill>
        }
      />

      <div className="space-y-4">
        <Card pad="none">
          <div className="border-b border-line px-6 pt-5 pb-4">
            <Steps steps={steps} />
          </div>

          {(st === "locked" || st === "ready") && (
            <div className="grid grid-cols-12 gap-6 p-6">
              <div className="col-span-12 min-w-0 lg:col-span-7">
                {running || jobEnded ? (
                  <div className="space-y-3">
                    <JobProgress job={job} expectedSeconds={c2.expected_s} maxRecords={5} />
                    {jobEnded && (
                      <Button variant="secondary" icon={<RotateCcw className="size-4" />} onClick={onImplement} loading={launching}>
                        Try again
                      </Button>
                    )}
                  </div>
                ) : st === "ready" ? (
                  <div>
                    <div className="label-xs mb-2">Accepted request</div>
                    <div className="rounded-lg border border-line bg-canvas/40 px-4 py-3.5">
                      <div className="flex items-start gap-3">
                        <VerdictStamp accepted size="sm" />
                        <p className="min-w-0 flex-1 text-[14.5px] leading-snug text-fg">“{candidate?.prompt ?? "accepted request for CO-0002"}”</p>
                      </div>
                      <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-fg-3">
                        <span className="mono">{c2.candidate}</span>
                        {candidate && <span className="mono tnum">{fmtTime(candidate.ts)}</span>}
                        {candidate?.provenance && <span>{providerName(candidate.provenance.provider)}</span>}
                        {candidate?.impact && (
                          <span className="tnum">
                            {candidate.impact.variant_count} of {candidate.impact.total_variants} labels · no artwork change
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="mt-5 flex flex-wrap items-center gap-3">
                      <Button
                        variant="primary"
                        size="lg"
                        icon={<Printer className="size-4" />}
                        onClick={onImplement}
                        loading={launching}
                        trailing={<span className="tnum text-[12.5px] opacity-60">≈ {c2.expected_s} s</span>}
                      >
                        Implement C2
                      </Button>
                      <span className="max-w-sm text-[12.5px] leading-snug text-fg-3">Runs the engine as a child process. Nothing is released until RA and QA e-sign.</span>
                    </div>
                  </div>
                ) : (
                  <div>
                    <div className="flex items-center gap-2.5">
                      <span className="grid size-8 place-items-center rounded-lg bg-tint/[.04] text-fg-3 ring-1 ring-line">
                        <Lock className="size-4" />
                      </span>
                      <h4 className="text-[15px] font-semibold text-fg">Waiting for an accepted request</h4>
                    </div>
                    <p className="mt-2.5 max-w-xl text-[13.5px] leading-relaxed text-fg-2">
                      C2 starts only from a request that the QMS gate accepted for {co.id} — with its full approved scope ({co.from} → {co.to} months, all SKUs, all
                      markets). A refused request can never reach this step.
                    </p>
                    <Button variant="secondary" className="mt-4" icon={<CornerDownLeft className="size-4" />} onClick={onUseApproved}>
                      Use the approved {co.id} wording
                    </Button>
                  </div>
                )}
              </div>
              <div className="col-span-12 min-w-0 lg:col-span-5 lg:border-l lg:border-line lg:pl-6">
                <div className="label-xs mb-3">What implementing C2 does</div>
                <Plan variants={candidate?.impact?.variant_count ?? null} />
              </div>
            </div>
          )}

          {(st === "implemented" || st === "released") && c2.result && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-6 py-4">
              <VerdictStamp accepted size="sm" />
              <span className="min-w-0 flex-1 truncate text-[13.5px] text-fg" title={implementedBy?.prompt}>
                “{implementedBy?.prompt ?? c2.result.lcr?.requested_by_prompt}”
              </span>
              <span className="text-[12px] text-fg-3">
                implemented from <span className="mono">{c2.implemented_by ?? "accepted request"}</span>
              </span>
            </div>
          )}
        </Card>

        <AnimatePresence initial={false}>
          {(st === "implemented" || st === "released") && c2.result && (
            <motion.div key="result" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.45, ease: EASE }} className="space-y-4">
              <Result res={c2.result} selected={selected} onSelect={setSelected} />
              <ReleaseGate c2={c2} onRelease={release} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </section>
  );
}
