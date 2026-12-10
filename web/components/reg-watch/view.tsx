"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, RotateCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { useDemoState } from "@/components/shell/studio-context";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Card } from "@/components/ui/card";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Pill } from "@/components/ui/pill";
import { SectionHeader } from "@/components/ui/section";
import { Skeleton } from "@/components/ui/skeleton";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { ApiError, apiPost, refreshAll, useApi, useJob, useProvider } from "@/lib/api";
import { secText } from "@/lib/text";
import type { DemoState, JobView } from "@/lib/types";
import { AuditCard, ReleaseRecord } from "./audit";
import { CellSheet } from "./cell-sheet";
import { changeTypeWord, errText, hms, providerShort, providerWord } from "./format";
import { Gates } from "./gates";
import { ImpactMap, type LiveState, type MapMode } from "./impact-map";
import { RequiredActions, StockCard } from "./impact-details";
import { NoticeCard } from "./notice-card";
import { Pipeline, type Stage } from "./pipeline";
import { RedlineGallery } from "./redline";
import { ResultRow } from "./result";
import type { AnalyseResult, ChangeView, ImplementResult, NoticeDetail, NoticesResp, SignatureView } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
const ANALYSE = "regwatch-analyse";
const IMPLEMENT = "implement-regwatch";
const PREFERRED_REDLINE = "MTC-PB-3015_EU_BOX";
const DESCRIPTION = "From regulatory notice to verified labels — with a human at every gate.";

const appear = {
  initial: { opacity: 0, y: 14 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.45, ease: EASE } },
  exit: { opacity: 0, y: 8, transition: { duration: 0.2 } },
};

function scrollToId(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function RegWatchSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading Reg-Watch" className="space-y-4">
      <div className="space-y-3 pb-3">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-4 w-[560px] max-w-full" />
        <div className="flex gap-2 pt-2">
          <Skeleton className="h-6 w-36 rounded-full" />
          <Skeleton className="h-6 w-40 rounded-full" />
        </div>
      </div>
      <Skeleton className="h-[64px] w-full rounded-lg" />
      <div className="grid grid-cols-12 gap-4">
        <Skeleton className="col-span-12 h-[500px] rounded-lg xl:col-span-4" />
        <Skeleton className="col-span-12 h-[500px] rounded-lg xl:col-span-8" />
      </div>
    </div>
  );
}

/** Reg-Watch: a regulatory notice -> validated rule delta -> knowledge-graph impact -> three human gates -> result,
 *  redlines and the audit trail of change C1. */
export function RegWatchView() {
  const { provider } = useProvider();
  const { data: demo } = useDemoState();
  const noticesQ = useApi<NoticesResp>("/api/reg-watch/notices");
  const changeQ = useApi<ChangeView>("/api/reg-watch/change");
  const notices = noticesQ.data;
  const change = changeQ.data;

  const [nidState, setNid] = useState<string | null>(null);
  const nid = nidState ?? notices?.default ?? null;
  const detailQ = useApi<NoticeDetail>(nid ? `/api/reg-watch/notices/${nid}` : null);
  const detail = detailQ.data?.notice.id === nid ? detailQ.data : undefined;

  /* ---------------------------------------------------------------- jobs (analyse = LLM task, implement = C1) */
  const handled = useRef<Set<string>>(new Set());
  const [analyse, setAnalyse] = useState<{ id: string; nid: string } | null>(null);
  const [implId, setImplId] = useState<string | null>(null);
  const [startingA, setStartingA] = useState(false);
  const [startingI, setStartingI] = useState(false);

  const onAnalyseDone = useCallback((j: JobView<AnalyseResult>) => {
    if (handled.current.has(j.id)) return;
    handled.current.add(j.id);
    void refreshAll();
    const r = j.result;
    if (j.status === "done" && r) {
      // the same total as the delta card's footer (engine-measured analysis time), said to be the total; a short toast
      // so the traversal chain under it is soon in view again
      toast.success(`${r.notice_id} analysed · ${changeTypeWord(r.change_type)}`, {
        description: `${r.has_target ? "Label content changes — tracing the impact" : "No label-content impact — record and close"} · ${r.provenance?.who ?? providerWord(r.requested)} · total ${secText(r.machine_s ?? j.elapsed_s)}`,
        duration: 3000,
      });
    } else if (j.status === "refused") {
      toast.warning("Analysis refused", { description: j.error ?? undefined });
    } else {
      toast.error("Analysis failed", { description: j.error ?? undefined });
    }
  }, []);
  const { data: aJob } = useJob<AnalyseResult>(analyse?.id ?? null, onAnalyseDone);

  const onImplDone = useCallback((j: JobView<ImplementResult>) => {
    if (handled.current.has(j.id)) return;
    handled.current.add(j.id);
    void refreshAll();
    const r = j.result;
    if (j.status === "done" && r?.ok) {
      toast.success(`Change C1 implemented · ${r.variants} × v2 · ${r.verdicts.PASS ?? 0} PASS`, {
        // wall time = the job's own clock, the same number its progress card shows
        description: `${secText(r.timing_s.total)} machine time · ${secText(j.elapsed_s)} wall time · redlines ready`,
      });
    } else if (j.status === "refused") {
      toast.warning("Recompile refused", { description: j.error ?? undefined });
    } else {
      toast.error("Recompile failed", { description: j.error ?? undefined });
    }
  }, []);
  const { data: iJob } = useJob<ImplementResult>(implId, onImplDone);

  // a reload during a job: pick it up again; any other writer blocks the actions here
  const { data: active } = useApi<{ job: JobView | null }>("/api/jobs/active", { refreshInterval: 1500 });
  const activeJob = active?.job ?? null;
  useEffect(() => {
    if (!activeJob || handled.current.has(activeJob.id)) return;
    if (activeJob.kind === ANALYSE && activeJob.id !== analyse?.id) {
      setAnalyse({ id: activeJob.id, nid: /RW-\d+/.exec(activeJob.label)?.[0] ?? "" });
    } else if (activeJob.kind === IMPLEMENT && activeJob.id !== implId) {
      setImplId(activeJob.id);
    }
  }, [activeJob, analyse?.id, implId]);
  const busyLabel = activeJob && activeJob.kind !== ANALYSE && activeJob.kind !== IMPLEMENT ? activeJob.label : null;

  const startAnalyse = useCallback(async () => {
    if (!nid) return;
    setStartingA(true);
    setAnalyse({ id: "", nid });
    try {
      const j = await apiPost<JobView<AnalyseResult>>(`/api/reg-watch/notices/${nid}/analyse`, { provider });
      setAnalyse({ id: j.id, nid });
    } catch (e) {
      setAnalyse(null);
      if (e instanceof ApiError && e.status === 409) toast.warning("Analysis refused", { description: errText(e) });
      else toast.error("Could not start the analysis", { description: errText(e) });
    } finally {
      setStartingA(false);
    }
  }, [nid, provider]);

  const approve = useCallback(async () => {
    const r = await apiPost<{ ok: boolean; signature: SignatureView | null }>("/api/reg-watch/approve", { notice_id: change?.notice_id ?? "RW-001" });
    await refreshAll();
    toast.success(`${change?.co.id ?? "CO-0001"} approved`, {
      description: `RA e-signature recorded${r.signature ? ` · ledger #${r.signature.seq} · ${hms(r.signature.ts)} UTC` : ""}`,
    });
  }, [change?.notice_id, change?.co.id]);

  const implement = useCallback(async () => {
    setStartingI(true);
    try {
      const j = await apiPost<JobView<ImplementResult>>("/api/reg-watch/implement");
      setImplId(j.id);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) toast.warning("Recompile refused", { description: errText(e) });
      else toast.error("Could not start the recompile", { description: errText(e) });
    } finally {
      setStartingI(false);
    }
  }, []);

  const release = useCallback(async () => {
    const r = await apiPost<{ ok: boolean; records: SignatureView[] }>("/api/reg-watch/release");
    await refreshAll();
    const last = r.records[r.records.length - 1];
    toast.success("Change C1 released", { description: `RA + QA e-signatures${last ? ` · ledger #${last.seq} · ${hms(last.ts)} UTC` : ""}` });
  }, []);

  /* ---------------------------------------------------------------- derived state */
  const isChange = !!change && nid === change.notice_id;
  const thisAJob = analyse && analyse.nid === nid && aJob && aJob.id === analyse.id ? aJob : null;
  // started (or picked up) and not finished yet - also while the first poll of the job is on its way
  const analysingThis = !!analyse && analyse.nid === nid && (startingA || !thisAJob || thisAJob.status === "running") && !handled.current.has(analyse.id);
  const implementing = startingI || iJob?.status === "running";
  const delta = detail?.delta ?? null;

  const mode: MapMode = analysingThis ? "tracing" : isChange ? (change?.impact ? "impact" : "idle") : delta ? "none" : "idle";
  // the fan-out tells the impact story once the delta is in, until RA signs; later stages open on the final state
  const playKey = mode === "impact" && change && !change.facts.approved ? `${nid}:${change.facts.at.analysed?.seq ?? 0}` : null;

  const live = useMemo(() => {
    const m = new Map<string, LiveState>();
    for (const r of iJob?.records ?? []) {
      const vid = r.payload?.variant_id;
      if (typeof vid !== "string" || r.payload?.version === "v1") continue;
      if (r.event === "verify") m.set(vid, "verified");
      else if (r.event === "compile" && m.get(vid) !== "verified") m.set(vid, "compiled");
    }
    return m;
  }, [iJob?.records]);

  const stages: Stage[] = useMemo(() => {
    if (!change || !nid) return [];
    const at = change.facts.at;
    const f = change.facts;
    if (isChange) {
      const imp = change.impact;
      const r = change.result;
      return [
        {
          key: "notice",
          label: "Notice",
          target: "rw-notice",
          state: analysingThis ? "running" : f.analysed ? "done" : "now",
          fact: analysingThis ? `Reading ${nid} …` : f.analysed ? `${nid} · ${providerShort(delta?.provenance?.provider)}` : `Analyse ${nid}`,
          time: f.analysed ? hms(at.analysed?.ts) : null,
        },
        { key: "delta", label: "Rule delta", target: "rw-notice", state: f.analysed && !analysingThis ? "done" : "todo", fact: f.analysed ? changeTypeWord(delta?.delta.change_type ?? "symbol_version_change") : "schema + rule checks" },
        { key: "impact", label: "Impact", target: "rw-map", state: imp && !analysingThis ? "done" : "todo", fact: imp ? `${imp.variant_count} of ${imp.total} labels · ${imp.market}` : "graph traversal" },
        {
          key: "approve",
          label: `Approve ${change.co.id}`,
          target: "rw-gates",
          state: f.approved ? "done" : f.stage === "approve" && !analysingThis ? "now" : "todo",
          fact: f.approved ? "RA e-signed" : "RA e-signature",
          time: f.approved ? hms(at.approved?.ts ?? change.co.approved_at_utc) : null,
        },
        {
          key: "implement",
          label: "Recompile & verify",
          target: implementing ? "rw-gates" : r ? "rw-result" : "rw-gates",
          state: f.implemented ? "done" : implementing ? "running" : f.stage === "implement" ? "now" : "todo",
          fact: r ? `${r.compiled} × v2 · ${r.verdicts.PASS ?? 0} PASS` : implementing ? `Recompiling ${imp?.variant_count ?? ""} labels …` : "Design + Verify agents",
          time: f.implemented ? hms(at.implemented?.ts) : null,
        },
        {
          key: "release",
          label: "Release",
          target: f.released ? "rw-audit" : "rw-gates",
          state: f.released ? "done" : f.stage === "release" ? "now" : "todo",
          fact: f.released ? "RA + QA e-signed" : "RA + QA e-signatures",
          time: f.released ? hms(at.released?.ts) : null,
        },
      ];
    }
    const analysed = !!delta;
    return [
      {
        key: "notice",
        label: "Notice",
        target: "rw-notice",
        state: analysingThis ? "running" : analysed ? "done" : "now",
        fact: analysingThis ? `Reading ${nid} …` : analysed ? `${nid} · ${providerShort(delta?.provenance?.provider)}` : `Analyse ${nid}`,
        time: delta?.record ? hms(delta.record.ts) : null,
      },
      { key: "delta", label: "Rule delta", target: "rw-notice", state: analysed ? "done" : "todo", fact: analysed ? changeTypeWord(delta?.delta.change_type) : "schema + rule checks" },
      { key: "impact", label: "Impact", target: "rw-map", state: analysed ? "done" : "todo", fact: analysed ? "no label content changes" : "graph traversal" },
      { key: "approve", label: "Approve", state: analysed ? "skip" : "todo", fact: analysed ? "not needed" : "–" },
      { key: "implement", label: "Recompile & verify", state: analysed ? "skip" : "todo", fact: analysed ? "not needed" : "–" },
      { key: "release", label: "Release", state: analysed ? "skip" : "todo", fact: analysed ? "not needed" : "–" },
    ];
  }, [change, nid, isChange, analysingThis, delta, implementing]);

  /* ---------------------------------------------------------------- sheet + redline selection */
  const [openVid, setOpenVid] = useState<string | null>(null);
  const [redPick, setRedPick] = useState(PREFERRED_REDLINE);
  const redItems = useMemo(() => change?.result?.redlines ?? [], [change?.result?.redlines]);
  const redSel = redItems.some((x) => x.variant_id === redPick) ? redPick : (redItems[0]?.variant_id ?? "");
  const openCell = openVid ? change?.map.cells.find((c) => c.variant_id === openVid) ?? null : null;
  const affectedSet = useMemo(() => new Set(change?.impact?.variants ?? []), [change?.impact?.variants]);

  /* ---------------------------------------------------------------- render */
  if ((!notices || !change) && (noticesQ.error || changeQ.error)) {
    return (
      <>
        <PageHeader title="Reg-Watch" description={DESCRIPTION} className="pb-6" />
        <Callout
          tone="fail"
          title="The Reg-Watch API did not answer"
          action={
            <Button size="sm" icon={<RotateCw className="size-3.5" />} onClick={() => void refreshAll()}>
              Retry
            </Button>
          }
        >
          {errText(noticesQ.error ?? changeQ.error)}
        </Callout>
      </>
    );
  }
  if (!notices || !change || !nid) return <RegWatchSkeleton />;

  const f = change.facts;
  const imp = change.impact;
  // EU symbol of the new versions awaiting release (API: eu_label_pending; older API builds: from the change facts)
  const pendingEU =
    demo?.eu_label_pending ??
    (f.implemented && !f.released && change.result ? "A1:2025 · EU REP" : null);
  const glyphFrom = isChange ? (delta?.glyphs?.from ?? null) : null;
  const glyphWord = delta?.delta.glyph_change?.from ?? "EC REP";
  const selNotice = notices.notices.find((x) => x.id === nid);

  return (
    <>
      <PageHeader
        title="Reg-Watch"
        description={DESCRIPTION}
        className="pb-6"
        actions={
          <>
            <SyntheticChip />
            {demo && (
              <Pill tone="neutral" title={`Symbol pack of the released EU labels: ${demo.eu_label}`}>
                EU labels · {demo.eu_label.split(" · ").pop()}
              </Pill>
            )}
            {pendingEU ? (
              // gate 2 done, gate 3 open: the new versions print EU REP but are not released yet
              <Pill tone="info" title={`Change ${change.change_id} (${change.co.id}): new EU label versions with ${pendingEU} — awaiting release (RA + QA e-signatures)`}>
                {pendingEU.split(" · ").pop()} · {change.result?.new_versions.join(", ") || "new version"} awaiting release
              </Pill>
            ) : (
              <Pill tone={f.released ? "pass" : f.implemented ? "info" : "neutral"} title={f.implemented && !f.released ? "Awaiting release (RA + QA e-signatures)" : undefined}>
                Change {change.change_id} · {f.released ? "released" : f.implemented ? "awaiting release" : "open"}
              </Pill>
            )}
          </>
        }
      />

      <Stagger className="space-y-4" step={0.07}>
        <StaggerItem>
          <Pipeline stages={stages} onSelect={scrollToId} />
        </StaggerItem>

        <StaggerItem className="grid grid-cols-12 items-stretch gap-4">
          <div className="col-span-12 min-w-0 xl:col-span-4">
            <NoticeCard
              notices={notices.notices}
              nid={nid}
              onPick={setNid}
              detail={detail}
              job={thisAJob && thisAJob.status !== "done" ? thisAJob : null}
              starting={analysingThis}
              provider={provider}
              onAnalyse={startAnalyse}
              busyLabel={busyLabel ?? (implementing ? "Recompile & verify (C1)" : null)}
              locked={!!delta?.approved}
            />
          </div>
          {/* the map keeps its natural height: where the notice card runs taller (narrow screens) the light table and
              its traversal chain stay together above the fold */}
          <div className="col-span-12 min-w-0 self-start xl:col-span-8">
            <ImpactMap
              cells={change.map.cells}
              skus={change.map.skus}
              markets={change.map.markets}
              packs={change.map.packs}
              impact={isChange ? imp : null}
              mode={mode}
              noticeId={nid}
              glyphFrom={glyphFrom}
              playKey={playKey}
              implemented={isChange && f.implemented}
              released={isChange && f.released}
              live={live}
              implementing={isChange && implementing}
              onOpen={setOpenVid}
              noImpactNote={delta && !isChange ? `${nid} changes no label content — the portfolio stays as it is` : undefined}
            />
          </div>
        </StaggerItem>
      </Stagger>

      {isChange ? (
        <>
          <AnimatePresence initial={false}>
            {imp && (
              <motion.div key="impact-details" {...appear} id="rw-impact" className="mt-4 grid scroll-mt-20 grid-cols-12 items-stretch gap-4">
                <div className="col-span-12 min-w-0 lg:col-span-7">
                  <RequiredActions impact={imp} />
                </div>
                <div className="col-span-12 min-w-0 lg:col-span-5">
                  <StockCard impact={imp} effective={delta?.delta.effective_date ?? null} oldUntil={delta?.delta.transition_end ?? null} glyphFrom={glyphWord} />
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <section id="rw-gates" className="mt-8 scroll-mt-20">
            <SectionHeader
              title="Human gates"
              description="AI proposes, rules verify, people approve — every decision is a simulated e-signature in the hash-chained ledger."
            />
            <Gates change={change} job={iJob ?? null} starting={startingI} busyLabel={busyLabel} onApprove={approve} onImplement={implement} onRelease={release} />
          </section>

          <AnimatePresence initial={false}>
            {change.result && (
              <motion.section key="result" {...appear} id="rw-result" className="mt-8 scroll-mt-20">
                <SectionHeader
                  title={`Result of change ${change.change_id}`}
                  description={`${change.result.change_order} · source ${change.result.source} · ${change.result.released ? "released (RA + QA e-signatures, simulated)" : "awaiting release (RA + QA e-signatures)"}`}
                />
                <ResultRow r={change.result} />
              </motion.section>
            )}
          </AnimatePresence>

          <AnimatePresence initial={false}>
            {change.result && redItems.length > 0 && (
              <motion.section key="redline" {...appear} id="rw-redline" className="mt-8 scroll-mt-20">
                <Card
                  title="Redline gallery"
                  description={`${change.result.released ? "v1 vs v2 (released)" : "v1 released vs v2 proposed"} — pixel diff, PDF text diff, barcode data diff and symbol recognition, per label`}
                  pad="md"
                >
                  <RedlineGallery items={redItems} selected={redSel} onSelect={setRedPick} />
                </Card>
              </motion.section>
            )}
          </AnimatePresence>

          {(change.audit.length > 0 || change.co_signature) && (
            <section id="rw-audit" className="mt-8 grid scroll-mt-20 grid-cols-12 items-stretch gap-4">
              <div className="col-span-12 min-w-0 lg:col-span-7">
                <AuditCard rows={change.audit} />
              </div>
              <div className="col-span-12 min-w-0 lg:col-span-5">
                <ReleaseRecord change={change} />
              </div>
            </section>
          )}
        </>
      ) : (
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={`${nid}-${delta ? "a" : "n"}`} {...appear} className="mt-4">
            {delta ? (
              <Callout
                tone="info"
                title={delta.outcome === "rule_update" ? "Rule-pack update proposed for RA review" : "Record and close — no change order"}
                action={
                  <Button variant="outline" size="sm" trailing={<ArrowRight className="size-3.5" />} onClick={() => setNid(change.notice_id)}>
                    {change.notice_id} · change {change.change_id}
                  </Button>
                }
              >
                {delta.outcome_note} {delta.proposal && <span className="text-fg-3">Proposal: {delta.proposal}.</span>}
              </Callout>
            ) : (
              <Callout tone="neutral" title={`${selNotice?.headline ?? nid} — not analysed yet`}>
                Analyse it to see whether it changes label content. Only a delta with label-content impact opens a change order and the human gates.
              </Callout>
            )}
          </motion.div>
        </AnimatePresence>
      )}

      <CellSheet
        cell={openCell}
        hit={openVid ? imp?.hits[openVid] : undefined}
        affected={isChange && !!openVid && affectedSet.has(openVid)}
        hasRedline={!!openVid && redItems.some((x) => x.variant_id === openVid)}
        onClose={() => setOpenVid(null)}
        onRedline={(vid) => {
          setRedPick(vid);
          setOpenVid(null);
          setTimeout(() => scrollToId("rw-redline"), 280);
        }}
      />
    </>
  );
}
