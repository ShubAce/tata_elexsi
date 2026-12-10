"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, Check, Columns2, FileDiff, GitPullRequestArrow, LayoutGrid, Lock, RotateCcw, ScrollText, Signature, Stamp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { ESignDialog } from "@/components/ui/esign-dialog";
import { Hash } from "@/components/ui/hash";
import { ImageCompare } from "@/components/ui/image-compare";
import { ImageFrame } from "@/components/ui/image-frame";
import { JobProgress } from "@/components/ui/job-progress";
import { Pill } from "@/components/ui/pill";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Steps, type StepState } from "@/components/ui/steps";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Timeline } from "@/components/ui/timeline";
import { apiPost, refreshAll, useApi, useJob } from "@/lib/api";
import { tidyLedgerText } from "@/lib/text";
import type { JobView } from "@/lib/types";
import { cn, fmtTime } from "@/lib/utils";
import { EASE } from "./choreo";
import { LangCode, plural } from "./segments";
import type { C3JobResult, C3View, QaView, RedlineView } from "./types";

const LANG_NAME: Record<string, string> = { en: "English", de: "German", fr: "French", it: "Italian", es: "Spanish", ja: "Japanese" };
const MARKETS = ["EU", "JP", "US"];
type Context = "returned" | "corrected" | "upload";

/**
 * Change C3 (CO-0003) - what this QA result unlocks. A blocked job keeps the gate closed; the linguist-corrected
 * job opens it: linguist e-signatures -> recompile + blind verify of every affected label (background job, live
 * ledger) -> the new label itself (v1 vs v2, redline, all variants) -> RA + QA e-signatures -> released.
 */
export function C3Card({
  c3,
  error,
  onRetry,
  mutate,
  context,
  view,
  onOpenCorrected,
}: {
  c3?: C3View;
  error?: unknown;
  onRetry: () => void;
  mutate: (d?: C3View) => void;
  context: Context;
  view: QaView;
  onOpenCorrected: () => void;
}) {
  const active = useApi<{ job: JobView | null }>("/api/jobs/active");
  const [jobId, setJobId] = useState<string | null>(null);
  const [signOpen, setSignOpen] = useState(false);
  const [relOpen, setRelOpen] = useState(false);
  const handled = useRef<string | null>(null);

  // re-attach to an implement job started elsewhere (another tab, before a page change)
  useEffect(() => {
    const a = active.data?.job;
    if (!jobId && a && a.kind === "implement-change" && a.status === "running") setJobId(a.id);
  }, [active.data, jobId]);

  const { data: job } = useJob<C3JobResult>(jobId, (j) => {
    if (handled.current === j.id) return;
    handled.current = j.id;
    mutate();
    refreshAll();
    if (j.status === "done")
      toast.success("Change C3 implemented", {
        description: `${j.result?.variants ?? 15} box labels recompiled and blind-verified · waiting for RA + QA release`,
      });
    else if (j.status === "refused") toast.warning("Change C3 was refused", { description: j.error ?? undefined });
    else toast.error("Change C3 did not complete", { description: j.error ?? undefined });
  });

  if (!c3) {
    if (error)
      return (
        <Callout
          tone="fail"
          title="Change C3 could not be loaded"
          action={
            <Button size="sm" variant="secondary" icon={<RotateCcw className="size-3.5" />} onClick={onRetry}>
              Retry
            </Button>
          }
        >
          {error instanceof Error ? error.message : "The LabelTwin API did not answer."}
        </Callout>
      );
    return <Skeleton className="h-56 w-full rounded-lg" />;
  }

  const running = job?.status === "running";
  const n = c3.result?.compiled ?? c3.impact?.variant_count ?? 15;

  const dialogs = (
    <>
      <ESignDialog
        open={signOpen}
        onOpenChange={setSignOpen}
        title="Linguist sign-off · change C3"
        meaning={
          <>
            Approve the linguist-corrected translations of <span className="mono text-fg">{String(c3.change_order.scope.phrase_id ?? "PH-WARN-RBP")}</span> v
            {String(c3.change_order.scope.to_version ?? 2)} in {plural(c3.gate.languages.length, "language")} and implement C3: recompile and
            blind-verify the {n} affected box labels.
          </>
        }
        signers={c3.gate.languages.map((lg) => ({ role: `Linguist · ${LANG_NAME[lg] ?? lg}`, name: `Linguist ${lg.toUpperCase()} (simulated)` }))}
        confirmLabel="Sign & implement"
        onSign={async () => {
          try {
            const j = await apiPost<JobView<C3JobResult>>("/api/translation-qa/c3/implement");
            handled.current = null;
            setJobId(j.id);
          } catch (e) {
            mutate();
            throw e;
          }
        }}
      >
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-tint/[.02] px-3 py-2.5 text-[13px] text-fg-2">
          <Pill tone={c3.gate.verdict === "PASS" ? "pass" : "fail"} size="sm">
            Translation QA {c3.gate.verdict}
          </Pill>
          <span className="mono text-fg">{c3.gate.job}</span> linguist-corrected · {plural(c3.gate.pairs, "pair")} ·{" "}
          {plural(c3.gate.errors, "finding")}
        </div>
      </ESignDialog>
      <ESignDialog
        open={relOpen}
        onOpenChange={setRelOpen}
        title="Approve & release · change C3"
        meaning={
          <>
            Approve the {n} new label versions of change C3 ({c3.change_order.id}) for release. The released v1 labels are superseded;
            stock on hand is {c3.impact?.stock.status ?? "scrapped"}.
          </>
        }
        signers={[
          { role: "Regulatory Affairs", name: "RA reviewer (simulated)" },
          { role: "Quality Assurance", name: "QA reviewer (simulated)" },
        ]}
        confirmLabel="Sign & release"
        onSign={async () => {
          try {
            const d = await apiPost<C3View>("/api/translation-qa/c3/approve");
            mutate(d);
            refreshAll();
            toast.success("Change C3 released", { description: `${d.result?.compiled ?? n} label versions approved by RA and QA` });
          } catch (e) {
            mutate();
            throw e;
          }
        }}
      />
    </>
  );

  if (context !== "corrected") return <GateNotice c3={c3} view={view} context={context} running={running} onOpenCorrected={onOpenCorrected} />;

  const s = c3.status;
  const showJob = !!job && (job.status !== "done" || s === "open");
  const phase = showJob ? "running" : s === "open" ? "open" : c3.result ? "result" : "none";
  const steps: { label: React.ReactNode; sub?: React.ReactNode; state: StepState }[] = [
    { label: "Translation QA", sub: `${c3.gate.verdict} · ${c3.gate.pairs} of ${c3.gate.pairs} pairs`, state: c3.gate.verdict === "PASS" ? "done" : "fail" },
    { label: "Linguist sign-off", sub: `${plural(c3.gate.languages.length, "language")} · e-signature`, state: s === "open" && !running ? "now" : "done" },
    { label: "Recompile + blind verify", sub: `${n} box labels`, state: running ? "now" : s === "open" ? "todo" : "done" },
    { label: "RA + QA release", sub: "e-signatures", state: s === "released" ? "done" : s === "implemented" ? "now" : "todo" },
  ];

  return (
    <Card
      id="change-c3"
      variant={s === "released" ? "default" : "lit"}
      pad="none"
      icon={<GitPullRequestArrow />}
      title={c3.change_order.title}
      description={
        <>
          Change C3 · <span className="mono text-fg-2">{c3.change_order.id}</span> approved {c3.change_order.approved_on} · {tidyLedgerText(c3.change_order.origin)}
        </>
      }
      actions={
        s === "released" ? (
          <Pill tone="pass" size="lg">
            Released {fmtTime(c3.released_at)}
          </Pill>
        ) : s === "implemented" ? (
          <Pill tone="navy" size="lg">
            Awaiting RA + QA release
          </Pill>
        ) : running ? (
          <Pill tone="info" size="lg">
            Implementing…
          </Pill>
        ) : (
          <Pill tone="neutral" size="lg">
            Ready to implement
          </Pill>
        )
      }
    >
      {/* the pipeline, with the one next action next to its active step */}
      <div className="flex flex-wrap items-center gap-x-8 gap-y-4 border-t border-line px-6 pt-5 pb-4">
        <Steps steps={steps} className="min-w-[520px] flex-1" />
        <AnimatePresence mode="wait" initial={false}>
          {s === "open" && !running && !showJob ? (
            <motion.div key="sign" className="flex flex-col items-end gap-1.5" {...SWAP}>
              <Button variant="gold" size="lg" icon={<Signature className="size-4.5" />} onClick={() => setSignOpen(true)}>
                Sign & implement C3
              </Button>
              <span className="text-[12px] text-fg-3">{plural(c3.gate.languages.length, "linguist")} sign · about 16 s on an idle laptop · ledgered</span>
            </motion.div>
          ) : s === "implemented" && !running ? (
            <motion.div key="release" className="flex flex-col items-end gap-1.5" {...SWAP}>
              <Button variant="gold" size="lg" icon={<Stamp className="size-4.5" />} onClick={() => setRelOpen(true)}>
                Approve & release
              </Button>
              <span className="text-[12px] text-fg-3">RA + QA e-sign the {n} new label versions</span>
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>

      <AnimatePresence mode="wait" initial={false}>
        {phase === "running" && job ? (
          <motion.div key="running" className="border-t border-line px-5 py-5" {...PANEL}>
            <JobProgress job={job} title="Implementing C3 · RBP warning in six languages" expectedSeconds={16} maxRecords={7} doneText="done — loading the result" />
          </motion.div>
        ) : phase === "open" ? (
          <motion.div key="open" {...PANEL}>
            <ImplementPanel c3={c3} />
          </motion.div>
        ) : phase === "result" ? (
          <motion.div key="result" {...PANEL}>
            <ResultPanel c3={c3} wall={job?.result?.wall_s ?? null} />
          </motion.div>
        ) : null}
      </AnimatePresence>

      {dialogs}
    </Card>
  );
}

const SWAP = {
  initial: { opacity: 0, scale: 0.96 },
  animate: { opacity: 1, scale: 1 },
  exit: { opacity: 0, scale: 0.96 },
  transition: { duration: 0.22, ease: EASE },
} as const;
const PANEL = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -6 },
  transition: { duration: 0.32, ease: EASE },
} as const;

/* ----------------------------------------------------------------------------------------------- compact gate */
function GateNotice({
  c3,
  view,
  context,
  running,
  onOpenCorrected,
}: {
  c3: C3View;
  view: QaView;
  context: Context;
  running: boolean;
  onOpenCorrected: () => void;
}) {
  const s = c3.status;
  const n = c3.result?.compiled ?? c3.impact?.variant_count ?? 15;
  const blocked = view.errors > 0;
  const steps: { label: React.ReactNode; sub?: React.ReactNode; state: StepState }[] =
    s === "open" && !running
      ? [
          { label: "Translation QA", sub: blocked ? `This job · ${view.verdict}` : "Uploads are not released", state: blocked ? "fail" : "todo" },
          { label: "Linguist sign-off", sub: "5 languages", state: "todo" },
          { label: "Recompile + verify", sub: `${n} box labels`, state: "todo" },
          { label: "RA + QA release", state: "todo" },
        ]
      : [
          { label: "Translation QA", sub: "Linguist-corrected · PASS", state: "done" },
          { label: "Linguist sign-off", sub: "5 languages", state: "done" },
          { label: "Recompile + verify", sub: `${n} box labels`, state: running ? "now" : "done" },
          { label: "RA + QA release", state: s === "released" ? "done" : running ? "todo" : "now" },
        ];
  const text =
    s === "open" && !running ? (
      context === "upload" ? (
        <>
          Uploaded jobs are checked, never released. Change C3 is implemented from the linguist-corrected job of{" "}
          <span className="mono text-fg">{c3.gate.job}</span>, which passes every rule.
        </>
      ) : (
        <>
          This vendor return cannot be signed: {plural(view.errors, "error")} block linguist approval, so change C3 cannot use it. The
          linguist-corrected job of <span className="mono text-fg">{c3.gate.job}</span> passes every rule.
        </>
      )
    ) : running ? (
      <>C3 is being implemented from the linguist-corrected job — {n} box labels are recompiling now.</>
    ) : s === "implemented" ? (
      <>C3 was implemented from the linguist-corrected job: {n} box labels recompiled and blind-verified, waiting for RA + QA release.</>
    ) : (
      <>C3 is released: {n} box labels carry the new RBP warning in every language of the job.</>
    );
  return (
    <Card
      icon={s === "open" && !running ? <Lock /> : <GitPullRequestArrow />}
      title={c3.change_order.title}
      description={
        <>
          Release gate · change C3 · <span className="mono text-fg-2">{c3.change_order.id}</span>
        </>
      }
      actions={
        <Button variant="outline" size="sm" trailing={<ArrowRight className="size-3.5" />} onClick={onOpenCorrected}>
          {s === "open" && !running ? "Open the linguist-corrected job" : "Open change C3"}
        </Button>
      }
    >
      <div className="grid grid-cols-12 items-center gap-x-8 gap-y-5">
        <p className="col-span-12 text-[13.5px] leading-relaxed text-fg-2 lg:col-span-5">{text}</p>
        <Steps className="col-span-12 lg:col-span-7" steps={steps} />
      </div>
    </Card>
  );
}

/* ----------------------------------------------------------------------------------------------- open */
function ImplementPanel({ c3 }: { c3: C3View }) {
  const imp = c3.impact;
  const markets = imp ? Object.entries(imp.by_market).map(([m, k]) => `${m} ${k}`).join(" · ") : "";
  return (
    <div className="grid grid-cols-12 gap-x-8 gap-y-6 border-t border-line px-5 py-5">
      <div className="col-span-12 min-w-0 lg:col-span-7">
        <div className="label-xs mb-3">Impact · from the knowledge graph</div>
        {imp ? (
          <>
            <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-4">
              <ImpactCell value={<CountUp value={imp.variant_count} />} label="box labels" sub={markets} />
              <ImpactCell value={<CountUp value={imp.languages.length} />} label="languages" sub={imp.languages.map((l) => l.toUpperCase()).join(" ")} />
              <ImpactCell value={<CountUp value={imp.element_count} />} label="elements" sub="render the phrase" />
              <ImpactCell
                value={imp.stock.labels_on_hand != null ? <CountUp value={imp.stock.labels_on_hand} /> : "–"}
                label={`labels to ${imp.stock.status ?? "review"}`}
                sub={imp.stock.value_usd != null ? `USD ${imp.stock.value_usd.toFixed(2)} on hand` : undefined}
              />
            </div>
            <p className="mt-3 text-[12.5px] leading-snug text-fg-3">
              <span className="mono text-fg-2">{imp.graph_query}</span>
              {imp.stock.disposition && <> · disposition: {imp.stock.disposition}</>}
            </p>
          </>
        ) : (
          <p className="text-[13px] text-fg-3">The impact preview is not available; the engine assesses it when C3 is implemented.</p>
        )}
      </div>
      <div className="col-span-12 flex min-w-0 flex-col justify-between gap-4 lg:col-span-5">
        <div>
          <div className="label-xs mb-3">Signs next · simulated</div>
          <div className="flex items-center gap-3">
            <div className="flex -space-x-1.5">
              {c3.gate.languages.map((lg) => (
                <span
                  key={lg}
                  title={`Linguist ${lg.toUpperCase()} (simulated)`}
                  className="mono grid size-8 place-items-center rounded-full bg-raised text-[11px] font-semibold text-fg-2 ring-2 ring-card"
                >
                  {lg.toUpperCase()}
                </span>
              ))}
            </div>
            <p className="text-[13px] leading-snug text-fg-2">
              {plural(c3.gate.languages.length, "linguist")} approve the corrected wording; then the engine recompiles and blind-verifies every affected
              label.
            </p>
          </div>
        </div>
        <ol className="space-y-1.5 text-[12.5px] text-fg-3">
          <li className="flex gap-2">
            <span className="mono text-fg-4">1</span> Linguists e-sign the corrected wording (simulated)
          </li>
          <li className="flex gap-2">
            <span className="mono text-fg-4">2</span> Design agent recompiles every affected box label
          </li>
          <li className="flex gap-2">
            <span className="mono text-fg-4">3</span> Verify agent checks each one blind · every step is ledgered
          </li>
        </ol>
      </div>
    </div>
  );
}

function ImpactCell({ value, label, sub }: { value: React.ReactNode; label: string; sub?: React.ReactNode }) {
  return (
    <div className="min-w-0 bg-card px-4 py-3.5">
      <div className="tnum text-[22px] leading-7 font-semibold tracking-[-0.02em] text-fg">{value}</div>
      <div className="text-[12.5px] text-fg-2">{label}</div>
      {sub && <div className="mt-1 truncate text-[12px] text-fg-3">{sub}</div>}
    </div>
  );
}

/* ----------------------------------------------------------------------------------------------- implemented / released */
function ResultPanel({ c3, wall }: { c3: C3View; wall: number | null }) {
  const r = c3.result!;
  const [vid, setVid] = useState<string>(r.featured?.variant_id ?? r.redlines[0]?.variant_id ?? "");
  const [tab, setTab] = useState("compare");
  const red = r.redlines.find((x) => x.variant_id === vid) ?? r.featured;
  const t = r.timing_s;
  const pass = r.verdicts.PASS ?? 0;
  const relFail = r.released_reverified?.FAIL ?? 0;
  const byMarket = MARKETS.map((m) => [m, r.redlines.filter((x) => x.market === m).length] as const).filter(([, k]) => k > 0);
  /* the versions C3 replaced: released v1 everywhere, unless an earlier change (C1) is still awaiting release */
  const prevVersions = [...new Set(r.redlines.map((x) => x.versions[0]))];
  const prevReleased = r.redlines.every((x) => (x.before_status ?? "released") === "released");
  const prevLabel = prevReleased && prevVersions.length === 1 ? `Released ${prevVersions[0]}, re-verified` : "Previous versions, re-verified";

  return (
    <>
      <div className="grid grid-cols-2 border-t border-line lg:grid-cols-4 [&>*]:border-line max-lg:[&>*:nth-child(odd)]:border-r lg:[&>*:not(:last-child)]:border-r">
        <ResultStat label="New label versions" value={<CountUp value={r.compiled} />} sub={byMarket.map(([m, k]) => `${m} ${k}`).join(" · ")} />
        <ResultStat
          label="Blind verification"
          value={
            <>
              <CountUp value={pass} />
              <span className="text-[15px] font-medium text-fg-3">/{r.compiled}</span>
            </>
          }
          badge={<Pill tone={pass === r.compiled ? "pass" : "fail"} size="sm">{pass === r.compiled ? "PASS" : "FAIL"}</Pill>}
          sub="the verifier never sees the compiler's data"
        />
        <ResultStat
          label={prevLabel}
          value={<CountUp value={relFail} />}
          badge={relFail ? <Pill tone="fail" size="sm">FAIL</Pill> : <Pill tone="pass" size="sm">PASS</Pill>}
          sub={relFail ? "the old warning lacks the RBP value" : prevReleased ? "released labels still conform" : "previous versions still conform"}
        />
        <ResultStat
          label="Machine time"
          value={<CountUp value={t.total ?? 0} decimals={1} suffix=" s" />}
          sub={`of which compile ${t.compile ?? "–"} s · verify ${t.verify ?? "–"} s`}
          title={timingBreakdown(t, wall)}
        />
      </div>

      {red && (
        <div className="border-t border-line px-5 pt-4 pb-5">
          <Tabs value={tab} onValueChange={setTab}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <TabsList variant="pill" aria-label="Label view">
                <TabsTrigger value="compare">
                  <Columns2 /> Before / after
                </TabsTrigger>
                <TabsTrigger value="redline">
                  <FileDiff /> Redline proof
                </TabsTrigger>
                <TabsTrigger value="all">
                  <LayoutGrid /> All {r.redlines.length} labels
                </TabsTrigger>
              </TabsList>
              <div className="flex items-center gap-3">
                <span className="hidden text-[12.5px] text-fg-3 md:inline">
                  {red.versions[0]} → <span className="text-fg-2">{red.versions[1]}</span> · {plural(red.changes ?? red.items.length, "change")}
                </span>
                <Select
                  className="w-[250px]"
                  value={red.variant_id}
                  onChange={(v) => setVid(v)}
                  options={r.redlines.map((x) => ({ value: x.variant_id, label: `${x.sku} · ${x.market} · box` }))}
                />
              </div>
            </div>
            <TabsContent value="compare" className="mt-4">
              <div className="grid grid-cols-12 gap-5">
                <ImageCompare
                  key={red.variant_id}
                  className="col-span-12 xl:col-span-7"
                  before={red.before_url ?? ""}
                  after={red.after_url ?? ""}
                  beforeLabel={`${red.versions[0]} · ${red.before_status ?? "released"}`}
                  afterLabel={`${red.versions[1]} · change C3`}
                  alt={`${red.sku} ${red.market} box label`}
                  autoSweep
                />
                <ChangeList red={red} className="col-span-12 xl:col-span-5" />
              </div>
            </TabsContent>
            <TabsContent value="redline" className="mt-4">
              <div className="grid grid-cols-12 gap-5">
                <ImageFrame
                  className="col-span-12 xl:col-span-7"
                  src={red.redline_preview}
                  full={red.redline_url}
                  alt={`Redline proof · ${red.sku} ${red.market} box · ${red.versions[0]} → ${red.versions[1]}`}
                  caption="The redline is computed from the two rendered labels — nothing is taken from the compiler."
                />
                <ChangeList red={red} className="col-span-12 xl:col-span-5" />
              </div>
            </TabsContent>
            <TabsContent value="all" className="mt-4">
              <LabelWall redlines={r.redlines} selected={red.variant_id} allPass={pass === r.compiled} onPick={(v) => (setVid(v), setTab("compare"))} />
            </TabsContent>
          </Tabs>
        </div>
      )}

      <SignaturesAndLedger c3={c3} />
    </>
  );
}

function ResultStat({ label, value, sub, badge, title }: { label: string; value: React.ReactNode; sub?: React.ReactNode; badge?: React.ReactNode; title?: string }) {
  return (
    <div className="min-w-0 px-5 py-4" title={title}>
      <div className="text-[12.5px] font-medium text-fg-3">{label}</div>
      <div className="mt-2 flex items-center gap-2">
        <span className="tnum text-[24px] leading-none font-semibold tracking-[-0.025em] text-fg">{value}</span>
        {badge}
      </div>
      {sub && <div className="mt-2 truncate text-[12.5px] text-fg-3">{sub}</div>}
    </div>
  );
}

const LAP_NAME: Record<string, string> = {
  checks: "checks",
  impact: "impact",
  state: "state",
  compile: "compile",
  verify: "verify",
  reverify_released: "re-verify previous",
  redline: "redline",
  graph: "graph",
};

/** Every timed step of the change, then the machine time they make up (the job's wall time adds process start-up). */
function timingBreakdown(t: Record<string, number>, wall: number | null) {
  const parts = Object.entries(t)
    .filter(([k]) => k !== "total")
    .map(([k, v]) => `${LAP_NAME[k] ?? k} ${v} s`);
  return `${parts.join(" · ")} — machine time ${t.total ?? "–"} s${wall ? ` · job wall time ${wall.toFixed(1)} s, including start-up` : ""}`;
}

/** "before" -> "after" as one sentence with the inserted / removed span marked (common prefix and suffix kept). */
function diff(a: string, b: string) {
  const n = Math.min(a.length, b.length);
  let i = 0;
  while (i < n && a[i] === b[i]) i++;
  let j = 0;
  while (j < n - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
  return { pre: b.slice(0, i), del: a.slice(i, a.length - j), ins: b.slice(i, b.length - j), post: b.slice(b.length - j) };
}

function Marked({ text, kind }: { text: string; kind: "ins" | "del" }) {
  if (!text.trim()) return <>{text}</>;
  const lead = text.match(/^\s*/)![0];
  const trail = text.match(/\s*$/)![0];
  const core = text.trim();
  return (
    <>
      {lead}
      {kind === "ins" ? (
        <ins className="rounded-[3px] bg-pass/15 px-[2px] text-pass-2 no-underline">{core}</ins>
      ) : (
        <del className="rounded-[3px] bg-fail/15 px-[2px] text-fail-2 decoration-fail-2/80">{core}</del>
      )}
      {trail}
    </>
  );
}

function ChangeList({ red, className }: { red: RedlineView; className?: string }) {
  const texts = red.items.filter((x) => x.kind === "text");
  const other = red.items.filter((x) => x.kind !== "text" && x.kind !== "revision");
  return (
    <div className={cn("min-w-0 self-start overflow-hidden rounded-xl border border-line bg-canvas/40", className)}>
      <div className="flex items-baseline justify-between gap-3 border-b border-line px-4 py-3">
        <span className="text-[13.5px] font-semibold text-fg">What changed on this label</span>
        <span className="text-[12px] text-fg-3">found by the redline</span>
      </div>
      <ul className="divide-y divide-line">
        {texts.map((it, i) => {
          const d = diff(it.before, it.after);
          return (
            <li key={i} className="flex gap-3 px-4 py-3">
              <LangCode code={it.lang ?? "··"} className="mt-0.5" />
              <p className="min-w-0 text-[13.5px] leading-relaxed text-fg-2 [overflow-wrap:anywhere]">
                {d.pre}
                <Marked text={d.del} kind="del" />
                <Marked text={d.ins} kind="ins" />
                {d.post}
              </p>
            </li>
          );
        })}
        {other.map((it, i) => (
          <li key={`o${i}`} className="px-4 py-3 text-[13px] text-fg-2">
            <span className="label-xs mr-2">{it.kind}</span>
            {it.after}
          </li>
        ))}
        <li className="flex items-center justify-between gap-3 px-4 py-3 text-[12.5px] text-fg-3">
          <span>Label revision</span>
          <span className="mono text-fg-2">
            {red.versions[0]} → {red.versions[1]}
          </span>
        </li>
      </ul>
    </div>
  );
}

function LabelWall({ redlines, selected, allPass, onPick }: { redlines: RedlineView[]; selected: string; allPass: boolean; onPick: (vid: string) => void }) {
  return (
    <div className="space-y-5">
      {MARKETS.map((m) => {
        const row = redlines.filter((r) => r.market === m);
        if (!row.length) return null;
        return (
          <div key={m}>
            <div className="label-xs mb-2.5">
              {m} · {plural(row.length, "box label")}
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {row.map((r) => (
                <button
                  key={r.variant_id}
                  type="button"
                  onClick={() => onPick(r.variant_id)}
                  className={cn(
                    "group cursor-pointer rounded-xl bg-well p-2.5 text-left ring-1 ring-line transition-[box-shadow,transform] duration-200 hover:-translate-y-px hover:ring-line-3 active:translate-y-0",
                    r.variant_id === selected && "ring-2 ring-accent hover:ring-accent",
                  )}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={r.thumb ?? ""}
                    alt={`${r.sku} ${r.market} box label ${r.versions[1]}`}
                    loading="lazy"
                    className="block h-auto w-full rounded-[3px] bg-paper shadow-artwork"
                  />
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <span className="mono truncate text-[11.5px] text-fg-2">{r.sku}</span>
                    <span className={cn("flex shrink-0 items-center gap-1 text-[11px] font-medium", allPass ? "text-pass-2" : "text-fg-3")}>
                      {allPass && <Check className="size-3" strokeWidth={3} />}
                      {r.versions[1]}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function SignaturesAndLedger({ c3 }: { c3: C3View }) {
  const sigs = c3.signatures;
  const recs = [...c3.records].reverse().slice(0, 9);
  return (
    <div className="grid grid-cols-12 gap-x-8 gap-y-6 border-t border-line px-5 py-5">
      <div className="col-span-12 min-w-0 lg:col-span-6">
        <div className="mb-3.5 flex items-baseline justify-between gap-3">
          <span className="flex items-center gap-2 text-[13.5px] font-semibold text-fg">
            <Signature className="size-4 text-fg-3" /> E-signatures
          </span>
          <span className="text-[12px] text-fg-3">{sigs.length} · simulated, chained into the ledger</span>
        </div>
        <Timeline
          items={sigs.map((sg) => ({
            key: String(sg.seq),
            tone: sg.kind === "release" ? "gold" : "pass",
            title: (
              <>
                {sg.signed_by} <span className="font-normal text-fg-3">· {sg.role}</span>
              </>
            ),
            meta: fmtTime(sg.ts),
            body: (
              <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span>{tidyLedgerText(sg.meaning)}</span>
                <span className="mono text-[12px] text-fg-3">{sg.object}</span>
                <Hash value={sg.hash} n={6} />
              </span>
            ),
          }))}
        />
      </div>
      <div className="col-span-12 min-w-0 lg:col-span-6">
        <div className="mb-3.5 flex items-baseline justify-between gap-3">
          <span className="flex items-center gap-2 text-[13.5px] font-semibold text-fg">
            <ScrollText className="size-4 text-fg-3" /> Ledger · change C3
          </span>
          <span className="text-[12px] text-fg-3">{plural(c3.records.length, "record")} · newest first</span>
        </div>
        <ul className="overflow-hidden rounded-xl border border-line">
          {recs.map((rc) => (
            <li key={rc.seq} className="grid grid-cols-[44px_150px_minmax(0,1fr)_auto] items-center gap-3 border-b border-line/70 px-3.5 py-2 text-[12.5px] last:border-b-0">
              <span className="mono tnum text-fg-3">#{rc.seq}</span>
              <span className="mono truncate text-accent-2">{rc.event}</span>
              <span className="truncate text-fg-2" title={tidyLedgerText(rc.summary)}>
                {tidyLedgerText(rc.summary)}
              </span>
              <span className="mono tnum text-[11.5px] text-fg-3">{fmtTime(rc.ts)}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
