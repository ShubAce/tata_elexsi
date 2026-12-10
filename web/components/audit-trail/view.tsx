"use client";

import { Blocks, FlaskConical, RefreshCw, Rows3, Signature } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { CountUp } from "@/components/ui/count-up";
import { EmptyState } from "@/components/ui/empty";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError, apiPost, refreshAll, useApi } from "@/lib/api";
import { fmtInt } from "@/lib/utils";
import { HashChain } from "./chain";
import { ESignTab } from "./esign-tab";
import { LedgerTab } from "./ledger-tab";
import { RecordSheet } from "./record-sheet";
import { AuditStats } from "./stats";
import { TamperBench } from "./tamper-tab";
import type { AttackId, Overview, RecordsResp, SignaturesResp, TamperOptions, VerifyResp } from "./types";

/** Space to keep free at the top of #studio-scroll: a sticky top bar inside it (classic shell) covers its top edge;
 *  a header band outside it (one-plane shell) does not. Plus a breathing gap. */
function topGap(sc: HTMLElement) {
  const first = sc.firstElementChild as HTMLElement | null;
  const bar = first && getComputedStyle(first).position === "sticky" ? first.getBoundingClientRect().height : 0;
  return bar + 14;
}

function ChainSkeleton() {
  return (
    <div className="card-lit overflow-hidden p-5" aria-busy="true" aria-label="Loading the hash chain">
      <div className="flex items-center justify-between">
        <div className="space-y-2">
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-3 w-96 max-w-full" />
        </div>
        <Skeleton className="h-7 w-56 rounded-full" />
      </div>
      <Skeleton className="mt-6 h-5 w-full rounded-md" />
      <div className="mt-8 flex gap-10 overflow-hidden">
        {Array.from({ length: 8 }).map((_, i) => (
          <Skeleton key={i} className="h-[112px] w-[152px] shrink-0 rounded-[11px]" />
        ))}
      </div>
      <Skeleton className="mt-10 h-4 w-[560px] max-w-full" />
    </div>
  );
}

/** Scroll #studio-scroll so ``el`` sits just under the sticky top bar - or, when ``fit`` (the element that must be
 *  fully visible) is short enough, so that ``el`` AND all of ``fit`` are in view. */
function scrollIntoStudio(el: HTMLElement | null, fit?: HTMLElement | null) {
  const sc = document.getElementById("studio-scroll");
  if (!el) return;
  if (!sc) {
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  const gap = topGap(sc);
  const y = (e: HTMLElement) => e.getBoundingClientRect().top - sc.getBoundingClientRect().top + sc.scrollTop;
  let top = y(el) - gap;
  if (fit) {
    const room = sc.clientHeight - gap - 12;
    const span = y(fit) + fit.offsetHeight - y(el);
    if (span > room) top = y(fit) - gap; // does not fit together: show the whole bench
  }
  sc.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
}

export function AuditTrailView() {
  const ov = useApi<Overview>("/api/audit-trail/overview", { refreshInterval: 15000 });
  const rc = useApi<RecordsResp>("/api/audit-trail/records", { refreshInterval: 15000 });
  const sg = useApi<SignaturesResp>("/api/audit-trail/esignatures", { refreshInterval: 30000 });
  const opts = useApi<TamperOptions>("/api/audit-trail/tamper/options", { refreshInterval: 30000 });

  const [tab, setTab] = useState("ledger");
  const [openSeq, setOpenSeq] = useState<number | null>(null);
  const [tSeq, setTSeq] = useState<number | null>(null);
  const [tAttack, setTAttack] = useState<AttackId>("edit");
  const [runSignal, setRunSignal] = useState(0);
  const [sweepKey, setSweepKey] = useState(0);
  const [verifying, setVerifying] = useState(false);
  const tabsRef = useRef<HTMLDivElement>(null);
  const benchRef = useRef<HTMLDivElement>(null);

  // default tamper target: the newest release e-signature (forged signature = the demo beat)
  useEffect(() => {
    if (opts.data && tSeq == null && opts.data.default.seq != null) {
      setTSeq(opts.data.default.seq);
      setTAttack(opts.data.default.attack);
    }
  }, [opts.data, tSeq]);

  const later = (fn: () => void) => setTimeout(fn, 60);
  const showTable = () => {
    setTab("ledger");
    later(() => scrollIntoStudio(tabsRef.current));
  };
  const toBench = () => later(() => scrollIntoStudio(tabsRef.current, benchRef.current));
  const pickTab = (t: string) => {
    setTab(t);
    if (t === "tamper") toBench(); // the bench is a stage: show all of it
  };
  const runTamper = () => {
    setTab("tamper");
    setRunSignal((s) => s + 1);
    toBench();
  };
  const tamperWith = (seq: number) => {
    setOpenSeq(null);
    setTab("tamper");
    setTSeq(seq);
    if (tAttack === "truncate" || tAttack === "append_forged") setTAttack("edit");
    toBench();
  };

  const reverify = async () => {
    setVerifying(true);
    try {
      const r = await apiPost<VerifyResp>("/api/audit-trail/verify");
      setSweepKey((k) => k + 1);
      await refreshAll();
      if (r.integrity.ok && r.artifacts.ok)
        toast.success("Ledger re-verified — intact", {
          description: `${fmtInt(r.integrity.count)} records, ${fmtInt(r.integrity.anchors.count)} anchors and ${fmtInt(r.artifacts.checked)} signed files checked in ${Math.round(r.elapsed_ms.chain + r.elapsed_ms.artifacts)} ms.`,
        });
      else
        toast.error("Ledger re-verified — problems found", {
          description: r.integrity.ok ? r.artifacts.problems[0]?.issue : `First bad record #${r.integrity.first_bad_index}: ${r.integrity.problems[0]?.issue}`,
        });
    } catch (e) {
      toast.error("Re-verification failed", { description: e instanceof ApiError || e instanceof Error ? e.message : String(e) });
    } finally {
      setVerifying(false);
    }
  };

  const o = ov.data;
  const recs = rc.data;
  const failed = (ov.error && !o) || (rc.error && !recs);
  const empty = recs && recs.count === 0;
  const tamperSeqs = new Set((recs?.records ?? []).map((r) => r.seq));

  return (
    <>
      <PageHeader
        eyebrow="Assurance"
        title="Audit trail"
        description="Every agent action and human e-signature is a record in a tamper-evident, hash-chained ledger."
        meta={
          <>
            <SyntheticChip />
            <Pill tone="neutral" title="Simulated e-signatures: no identity verification or re-authentication. Not a validated Part 11 system.">
              Simulated e-signatures
            </Pill>
            {o && (
              <Pill tone="neutral" dot={false} title={`Approvals, releases and resets are also written to a second file (${o.anchored_events.join(", ")}).`}>
                <span>
                  <CountUp value={o.integrity.anchors.count} /> anchors in a second file
                </span>
              </Pill>
            )}
          </>
        }
        actions={
          <>
            <Button variant="secondary" icon={<RefreshCw className="size-4" />} loading={verifying} onClick={reverify} disabled={!o}>
              Re-verify now
            </Button>
            <Button variant="primary" icon={<FlaskConical className="size-4" />} onClick={runTamper} disabled={!o || !opts.data || empty}>
              Run tamper test
            </Button>
          </>
        }
      />

      {failed ? (
        <Callout
          tone="fail"
          title="The ledger could not be loaded"
          action={
            <Button size="sm" variant="secondary" onClick={() => refreshAll()}>
              Retry
            </Button>
          }
        >
          {String((ov.error ?? rc.error)?.message ?? "The LabelTwin API did not answer.")} — is the LabelTwin API running?
        </Callout>
      ) : !o || !recs ? (
        <div className="space-y-4">
          <ChainSkeleton />
          <Skeleton className="h-[106px] w-full rounded-lg" />
          <Skeleton className="h-10 w-[420px] max-w-full" />
          <Skeleton className="h-72 w-full rounded-lg" />
        </div>
      ) : empty ? (
        <div className="card animate-fade-up">
          <EmptyState icon={<Blocks />} title="The ledger is empty">
            Nothing has been recorded yet. Reset the demo baseline from the top bar: it compiles and verifies the 45 labels and writes
            their records here.
          </EmptyState>
        </div>
      ) : (
        <Stagger className="space-y-4" step={0.08}>
          {!o.integrity.ok && (
            <StaggerItem>
              <Callout tone="fail" title={`The ledger file does not verify — first problem at record #${o.integrity.first_bad_index}`}>
                {o.integrity.problems
                  .slice(0, 3)
                  .map((p) => `#${p.index}: ${p.issue}`)
                  .join(" · ")}
              </Callout>
            </StaggerItem>
          )}
          <StaggerItem>
            <HashChain
              data={recs}
              integrity={o.integrity}
              onOpen={setOpenSeq}
              selectedSeq={openSeq}
              sweepKey={sweepKey}
              onShowTable={showTable}
            />
          </StaggerItem>
          <StaggerItem>
            <AuditStats o={o} signers={sg.data?.by_role} />
          </StaggerItem>

          <StaggerItem>
            <div ref={tabsRef} className="pt-4">
              <Tabs value={tab} onValueChange={pickTab}>
                <TabsList>
                  <TabsTrigger value="ledger">
                    <Rows3 /> Ledger <span className="tnum text-[12px] font-normal text-fg-3">{fmtInt(recs.count)}</span>
                  </TabsTrigger>
                  <TabsTrigger value="esign">
                    <Signature /> E-signatures <span className="tnum text-[12px] font-normal text-fg-3">{fmtInt(o.esignatures)}</span>
                  </TabsTrigger>
                  <TabsTrigger value="tamper">
                    <FlaskConical /> Tamper test <span className="text-[12px] font-normal text-fg-3">on a copy</span>
                  </TabsTrigger>
                </TabsList>
                <TabsContent value="ledger" className="pt-5">
                  <LedgerTab records={recs.records} overview={o} selectedSeq={openSeq} onOpen={setOpenSeq} />
                </TabsContent>
                <TabsContent value="esign" className="pt-5">
                  <ESignTab data={sg.data} onOpen={setOpenSeq} />
                </TabsContent>
                <TabsContent value="tamper" forceMount className="pt-5 data-[state=inactive]:hidden">
                  <TamperBench
                    ref={benchRef}
                    options={opts.data}
                    records={recs.records}
                    integrity={o.integrity}
                    seq={tSeq}
                    setSeq={setTSeq}
                    attack={tAttack}
                    setAttack={setTAttack}
                    runSignal={runSignal}
                    onStart={toBench}
                  />
                </TabsContent>
              </Tabs>
            </div>
          </StaggerItem>
        </Stagger>
      )}

      <RecordSheet
        seq={openSeq}
        onClose={() => setOpenSeq(null)}
        onNavigate={setOpenSeq}
        onTamper={tamperWith}
        canTamper={(s) => tamperSeqs.has(s)}
      />
    </>
  );
}
