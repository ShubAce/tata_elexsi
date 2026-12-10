"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useReducedMotion } from "motion/react";
import { ArrowRight, LayoutDashboard, RotateCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { CountUp } from "@/components/ui/count-up";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Pill } from "@/components/ui/pill";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { ApiError, apiPost, refreshAll, useApi, useJob } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { fmtInt, fmtSec } from "@/lib/utils";
import { AgentRail } from "./agent-rail";
import { ChangesCard } from "./changes";
import { RecentEvents } from "./events";
import { briefOf } from "./format";
import { HealthCard } from "./health";
import { LabelSheet } from "./label-sheet";
import { CockpitSkeleton } from "./skeleton";
import type { Group, Overview, Portfolio, ReverifyResult } from "./types";
import { PortfolioWall, wallOrder } from "./wall";

const KIND = "cockpit-reverify";

function verdictLine(v: Record<string, number>) {
  return Object.entries(v)
    .sort((a, b) => b[1] - a[1])
    .map(([k, n]) => `${n} ${k}`)
    .join(" · ");
}

/** Cockpit - the Studio start page: the whole label portfolio on one light table, its health, the agents and the ledger. */
export function CockpitView() {
  const router = useRouter();
  const ovQ = useApi<Overview>("/api/cockpit/overview");
  const pfQ = useApi<Portfolio>("/api/cockpit/portfolio");
  const ov = ovQ.data;
  const pf = pfQ.data;

  const [group, setGroup] = useState<Group>("market");
  // the wall cues the signature (once the page has painted); the health card counts along from that moment
  const [play, setPlay] = useState(false);
  const onPlay = useCallback(() => setPlay(true), []);

  // The signature must play with the artwork in place, never over empty tiles: keep the page skeleton until all 45
  // thumbnails are decoded (warm: ~0.2 s; a cold API renders them on first request, ~4 s). The cap only guards a
  // thumbnail that never answers - a tile still loading after it keeps its own shimmer until its image is in.
  const [thumbsReady, setThumbsReady] = useState(false);
  useEffect(() => {
    if (!pf || thumbsReady) return;
    let live = true;
    const done = () => {
      if (live) setThumbsReady(true);
    };
    const cap = setTimeout(done, 12000);
    void Promise.all(
      pf.labels
        .filter((l) => l.thumb)
        .map((l) => {
          const img = new Image();
          img.src = l.thumb as string;
          return img.decode().catch(() => undefined);
        }),
    ).then(done);
    return () => {
      live = false;
      clearTimeout(cap);
    };
  }, [pf, thumbsReady]);
  const [openVid, setOpenVid] = useState<string | null>(null);

  /* ---------------------------------------------------------------------- blind re-verification job */
  const [jobId, setJobId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const handled = useRef<Set<string>>(new Set());

  const onDone = useCallback((j: JobView<ReverifyResult>) => {
    if (handled.current.has(j.id)) return; // refreshAll() re-fetches the job too - act once
    handled.current.add(j.id);
    void refreshAll();
    const r = j.result;
    if (j.status === "done" && r) {
      const bad = r.count - (r.verdicts.PASS ?? 0);
      const text = `${verdictLine(r.verdicts)} · ${r.count} new ledger records · ${fmtSec(j.elapsed_s)} on ${r.workers} workers`;
      if (bad) toast.warning(`${bad} of ${r.count} labels need a look`, { description: text });
      else toast.success(`All ${r.count} labels re-verified blind`, { description: text });
    } else if (j.status === "refused") {
      toast.warning("Re-verification refused", { description: j.error ?? undefined });
    } else {
      toast.error("Re-verification failed", { description: j.error ?? "The Verify agent stopped before it finished." });
    }
  }, []);
  const { data: job } = useJob<ReverifyResult>(jobId, onDone);

  // another tab / a page reload: pick up a running re-verification; any other writer blocks the button
  const { data: active } = useApi<{ job: JobView | null }>("/api/jobs/active", { refreshInterval: 1500 });
  const activeJob = active?.job ?? null;
  useEffect(() => {
    if (activeJob?.kind === KIND && activeJob.id !== jobId && !handled.current.has(activeJob.id)) setJobId(activeJob.id);
  }, [activeJob, jobId]);
  const busyLabel = activeJob && activeJob.kind !== KIND ? activeJob.label : null;

  const running = starting || job?.status === "running";
  const finished = !!job && job.status !== "running";

  // a finished run stays on screen for a while (failed ones until dismissed), then the health card returns to its facts
  useEffect(() => {
    if (!finished || job?.status !== "done") return;
    const t = setTimeout(() => setJobId(null), 20000);
    return () => clearTimeout(t);
  }, [finished, job?.id, job?.status]);

  // a refusal explains itself in place for a while
  useEffect(() => {
    if (!refusal) return;
    const t = setTimeout(() => setRefusal(null), 12000);
    return () => clearTimeout(t);
  }, [refusal]);

  const start = useCallback(async () => {
    setStarting(true);
    setRefusal(null);
    try {
      const j = await apiPost<JobView<ReverifyResult>>("/api/cockpit/reverify");
      setJobId(j.id);
    } catch (e) {
      const msg = e instanceof ApiError || e instanceof Error ? e.message : String(e);
      if (e instanceof ApiError && e.status === 409) {
        setRefusal(msg);
        toast.warning("Re-verification refused", { description: msg });
      } else {
        toast.error("Could not start the re-verification", { description: msg });
      }
    } finally {
      setStarting(false);
    }
  }, []);

  /* ---------------------------------------------------------------------- live records of the job */
  const reduce = useReducedMotion();
  const verifyRecs = useMemo(() => (job?.records ?? []).filter((r) => r.event === "verify"), [job?.records]);
  // The pool returns verdicts in bursts (one poll can carry 8 records): reveal each burst as a quick ripple, in the
  // order the ledger wrote them, so the labels visibly land on the wall - drained within ~0.4 s, before the next
  // poll, so the wall never lags the ledger. Reduced motion: all at once.
  const [shown, setShown] = useState(0);
  useEffect(() => setShown(0), [job?.id]);
  useEffect(() => {
    if (reduce || shown >= verifyRecs.length) return;
    const step = Math.max(1, Math.ceil((verifyRecs.length - shown) / 6));
    const t = setTimeout(() => setShown((n) => Math.min(verifyRecs.length, n + step)), 60);
    return () => clearTimeout(t);
  }, [reduce, shown, verifyRecs.length]);
  const revealed = useMemo(() => (reduce ? verifyRecs : verifyRecs.slice(0, shown)), [reduce, verifyRecs, shown]);
  const fresh = useMemo(() => {
    const m = new Map<string, string>();
    for (const r of revealed) {
      const vid = r.payload?.variant_id;
      if (typeof vid === "string") m.set(vid, String(r.payload?.verdict ?? ""));
    }
    return m;
  }, [revealed]);

  // records newer than the overview (it refreshes when the job ends - no double counting, no flicker)
  const newestSeq = ov?.events[0]?.seq ?? -1;
  const liveCount = revealed.filter((r) => r.seq > newestSeq).length;
  const events = useMemo(() => {
    const base = ov?.events ?? [];
    const extra = (job?.records ?? []).filter((r) => r.seq > newestSeq).map(briefOf);
    return [...extra, ...base].sort((a, b) => b.seq - a.seq).slice(0, 5);
  }, [ov?.events, job?.records, newestSeq]);

  const order = useMemo(() => (pf ? wallOrder(pf, group) : []), [pf, group]);
  const closeSheet = useCallback(() => setOpenVid(null), []);

  /* ---------------------------------------------------------------------- states */
  const failed = (ovQ.error && !ov) || (pfQ.error && !pf);
  if (failed) {
    const err = (ovQ.error ?? pfQ.error) as Error | undefined;
    return (
      <>
        <PageHeader eyebrow={<><LayoutDashboard /> Portfolio</>} title="Cockpit" />
        <Callout
          tone="fail"
          title="The cockpit could not load the portfolio"
          action={
            <Button
              size="sm"
              icon={<RotateCw className="size-3.5" />}
              loading={ovQ.isValidating || pfQ.isValidating}
              onClick={() => {
                void ovQ.mutate();
                void pfQ.mutate();
              }}
            >
              Try again
            </Button>
          }
        >
          The LabelTwin API did not answer{err?.message ? `: ${err.message.replace(/[.\s]+$/, "")}.` : "."} Labels, verdicts and the
          ledger are read live from the engine, so nothing is shown until it responds.
        </Callout>
      </>
    );
  }
  if (!ov || !pf || !thumbsReady) return <CockpitSkeleton />;

  const integrityOk = ov.integrity.ledger_ok && ov.integrity.artifacts_ok;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <LayoutDashboard /> Portfolio
          </>
        }
        title="Cockpit"
        description={
          <>
            {fmtInt(ov.health.variants)} medical-device labels compiled from master data and regulations as code — each one verified
            blind.
          </>
        }
        meta={
          <>
            <SyntheticChip />
            <Pill tone="neutral" title="Symbol pack and authorised-representative symbol on the released EU labels">
              EU labels in force · {ov.header.eu_label}
            </Pill>
            {ov.header.eu_rep_pending && (
              <Pill
                tone="info"
                title={`${ov.header.eu_pending_change ?? "The change"}${ov.header.eu_pending_change_order ? ` (${ov.header.eu_pending_change_order})` : ""}: the new EU label versions print ${ov.header.eu_rep_pending} (${ov.header.eu_label_pending}) and await release — RA + QA e-signatures`}
              >
                {ov.header.eu_rep_pending} · {(ov.header.eu_pending_versions ?? []).join(", ") || "new version"} awaiting release
              </Pill>
            )}
            <Link href="/audit-trail" className="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-accent">
              <Pill tone={integrityOk ? "pass" : "fail"} className="transition-[filter] hover:brightness-110">
                <span>
                  {integrityOk ? "Ledger intact" : "Ledger BROKEN"} · <CountUp value={ov.integrity.records} /> records
                </span>
              </Pill>
            </Link>
          </>
        }
        actions={
          <Button variant="primary" trailing={<ArrowRight className="size-4" />} onClick={() => router.push("/reg-watch")}>
            Run a regulatory change
          </Button>
        }
      />

      <Stagger className="grid grid-cols-12 items-stretch gap-4" step={0.08}>
        <StaggerItem className="col-span-12 xl:col-span-8">
          <PortfolioWall
            data={pf}
            group={group}
            onGroup={setGroup}
            onOpen={setOpenVid}
            running={running}
            fresh={fresh}
            starting={starting}
            busyLabel={busyLabel}
            lastVerified={ov.health.last_verified}
            refusal={refusal}
            onDismissRefusal={() => setRefusal(null)}
            onReverify={start}
            onPlay={onPlay}
          />
        </StaggerItem>
        <StaggerItem className="col-span-12 xl:col-span-4">
          <HealthCard
            ov={ov}
            job={job}
            fresh={fresh}
            revealed={revealed}
            play={play}
            onDismissJob={() => setJobId(null)}
            onRetry={start}
          />
        </StaggerItem>
      </Stagger>

      <Stagger className="mt-4 grid grid-cols-12 items-stretch gap-4" step={0.08} inView>
        <StaggerItem className="col-span-12">
          <AgentRail ov={ov} liveAgent={running ? "verify" : null} liveCount={liveCount} />
        </StaggerItem>
        <StaggerItem className="col-span-12 lg:col-span-5">
          <ChangesCard changes={ov.changes} />
        </StaggerItem>
        <StaggerItem className="col-span-12 lg:col-span-7">
          <RecentEvents events={events} live={running} />
        </StaggerItem>
      </Stagger>

      <LabelSheet vid={openVid} order={order} onClose={closeSheet} onNavigate={setOpenVid} />
    </>
  );
}
