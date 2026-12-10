"use client";

import { FlaskConical, RotateCcw, ScrollText, TriangleExclamationPoint } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { EmptyState } from "@/components/ui/empty";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { useApi } from "@/lib/api";
import { ClassSheet } from "./class-sheet";
import { CaveatsCard, EvidenceStrip, ProtocolCard, RunLogSheet } from "./evidence";
import { ForestCard } from "./forest-plot";
import { GateCard } from "./gate-card";
import { QaCard } from "./qa-card";
import { ProjectionCard, ShowcaseCard } from "./speed";
import type { ShowcaseTimings, SummaryReady, ValidationSummary } from "./types";

const DESCRIPTION = "How reliably the blind verifier blocks seeded label defects, with exact 95 % bounds and every caveat.";


export function ValidationView() {
  const { data, error, isLoading, mutate } = useApi<ValidationSummary>("/api/validation/summary");
  const showcase = useApi<ShowcaseTimings>("/api/validation/showcase");

  if (!data) {
    if (error) {
      return (
        <>
          <Header />
          <Callout
            tone="fail"
            title="The evaluation results could not be loaded"
            action={
              <Button size="sm" variant="secondary" icon={<RotateCcw className="size-3.5" />} loading={isLoading} onClick={() => mutate()}>
                Retry
              </Button>
            }
          >
            {sentence(error instanceof Error ? error.message : "The LabelTwin API did not answer")} Check that the API is running on port
            8765.
          </Callout>
        </>
      );
    }
    return (
      <>
        <Header />
        <ValidationSkeleton />
      </>
    );
  }

  if (!data.available) {
    return (
      <>
        <Header />
        <div className="card animate-fade-up">
          <EmptyState
            icon={<FlaskConical />}
            title="No evaluation results yet"
            action={
              <code className="mono rounded-lg bg-tint/[.05] px-3 py-2 text-[12.5px] text-fg ring-1 ring-line">python -m labeltwin eval</code>
            }
          >
            <Ticks text={sentence(data.message ?? "No evaluation results in out/eval/")} /> The seeded-defect evaluation renders about 2,500 labels and verifies each one blind; the results land
            in <span className="mono text-fg-2">out/eval/</span>.
          </EmptyState>
        </div>
      </>
    );
  }

  return <Ready data={data} showcase={showcase.data} showcaseLoading={showcase.isLoading} />;
}

function Header({ actions }: { actions?: React.ReactNode }) {
  return (
    <PageHeader
      title="Validation"
      description={DESCRIPTION}
      className="pb-5"
      actions={
        <>
          <SyntheticChip />
          {actions}
        </>
      }
    />
  );
}

function Ready({ data, showcase, showcaseLoading }: { data: SummaryReady; showcase?: ShowcaseTimings; showcaseLoading: boolean }) {
  const [cls, setCls] = useState<string | null>(null);
  const [runsOpen, setRunsOpen] = useState(false);
  const [flash, setFlash] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const toCaveats = useCallback(() => {
    document.getElementById("caveats")?.scrollIntoView({ behavior: "smooth", block: "start" });
    setFlash(true);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setFlash(false), 1800);
  }, []);

  const crit = data.pooled.find((p) => p.key === "critical");
  const row = cls ? data.classes.find((c) => c.id === cls) : undefined;

  return (
    <>
      <Header
        actions={
          <>
            <Button variant="secondary" size="sm" icon={<TriangleExclamationPoint className="size-3.5 text-warn-2" />} onClick={toCaveats}>
              Validity caveats · {data.caveats.length}
            </Button>
            <Button variant="ghost" size="sm" icon={<ScrollText className="size-3.5" />} onClick={() => setRunsOpen(true)}>
              Run log
            </Button>
          </>
        }
      />

      <div className="@container">
        {/* ---------- signature row: forest plot + gate verdict + where it failed first */}
        <Stagger className="grid grid-cols-12 items-stretch gap-4" step={0.07}>
          <StaggerItem className="col-span-12 min-w-0 @min-[1100px]:col-span-8">
            <ForestCard classes={data.classes} pooled={data.pooled} gate={data.gate} onSelect={setCls} />
          </StaggerItem>
          <div
            className="col-span-12 grid min-w-0 grid-cols-2 gap-4 @min-[1100px]:col-span-4 @min-[1100px]:grid-cols-1 @min-[1100px]:grid-rows-[auto_minmax(0,1fr)]"
          >
            <StaggerItem className="min-w-0">
              <GateCard gate={data.gate} crit={crit} clean={data.clean} onOpenClean={() => setCls("CLEAN")} />
            </StaggerItem>
            <StaggerItem className="min-w-0">
              <QaCard sets={data.qa} />
            </StaggerItem>
          </div>
        </Stagger>

        {/* ---------- pooled evidence */}
        <Stagger inView className="mt-4">
          <StaggerItem>
            <EvidenceStrip data={data} onOpenClean={() => setCls("CLEAN")} />
          </StaggerItem>
        </Stagger>

        {/* ---------- read before quoting */}
        <Stagger inView className="mt-8 grid grid-cols-12 items-stretch gap-4" step={0.08}>
          <StaggerItem className="col-span-12 min-w-0 @min-[1100px]:col-span-7">
            <CaveatsCard caveats={data.caveats} flash={flash} />
          </StaggerItem>
          <StaggerItem className="col-span-12 min-w-0 @min-[1100px]:col-span-5">
            <ProtocolCard data={data} onOpenRuns={() => setRunsOpen(true)} />
          </StaggerItem>
        </Stagger>

        {/* ---------- speed */}
        <Stagger inView className="mt-8 grid grid-cols-12 items-stretch gap-4" step={0.08}>
          <StaggerItem className="col-span-12 min-w-0 @min-[1100px]:col-span-7">
            {data.throughput ? (
              <ProjectionCard tp={data.throughput} />
            ) : (
              <div className="card h-full">
                <EmptyState title="No throughput measurement">Run the evaluation with throughput repetitions to project scale.</EmptyState>
              </div>
            )}
          </StaggerItem>
          <StaggerItem className="col-span-12 min-w-0 @min-[1100px]:col-span-5">
            <ShowcaseCard data={showcase} loading={showcaseLoading} />
          </StaggerItem>
        </Stagger>

        <p className="mt-8 text-center text-[12.5px] text-fg-3">
          Evaluation numbers are in-distribution: every label was rendered by LabelTwin itself and seeded with one simulated
          defect. They are evidence for this prototype, not a claim about third-party artwork.
        </p>
      </div>

      <ClassSheet id={cls} row={row} recallTarget={data.gate.recall_target} onOpenChange={(v) => !v && setCls(null)} />
      <RunLogSheet runs={data.runs} open={runsOpen} onOpenChange={setRunsOpen} />
    </>
  );
}

/** Loading placeholder shaped like the page (forest plot + gate + QA, then the evidence strip). */
/** End a server message with exactly one full stop, so the hint that follows reads as a new sentence. */
const sentence = (m: string) => `${m.trim().replace(/[.\s]+$/, "")}.`;

/** Render `backtick` spans of a server message as inline code instead of literal backticks. */
function Ticks({ text }: { text: string }) {
  return (
    <>
      {text.split("`").map((part, i) =>
        i % 2 ? (
          <code key={i} className="mono text-[12.5px] text-fg-2">
            {part}
          </code>
        ) : (
          part
        ),
      )}
    </>
  );
}

function ValidationSkeleton() {
  return (
    <div className="@container" aria-busy="true" aria-label="Loading the evaluation">
      <div className="grid grid-cols-12 gap-4">
        <div className="card col-span-12 h-[630px] overflow-hidden px-5 pt-4 @min-[1100px]:col-span-8">
          <Skeleton className="h-5 w-64" />
          <Skeleton className="mt-2 h-3.5 w-[420px] max-w-full" />
          <div className="mt-7 space-y-[9px]">
            {Array.from({ length: 28 }, (_, i) => (
              <div key={i} className="grid grid-cols-[200px_minmax(0,1fr)_56px] items-center gap-4">
                <Skeleton className="h-2.5" />
                <div className="skeleton ml-auto h-1.5 rounded-md" style={{ width: `${i < 3 ? 22 + i * 18 : 86}%` }} />
                <Skeleton className="h-2.5" />
              </div>
            ))}
          </div>
        </div>
        <div className="col-span-12 grid grid-cols-2 gap-4 @min-[1100px]:col-span-4 @min-[1100px]:grid-cols-1">
          <div className="card h-[392px] p-5">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="mt-5 h-11 w-40" />
            <Skeleton className="mt-3 h-3.5 w-56" />
            <div className="mt-8 space-y-4">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-3.5 w-full" />
              ))}
            </div>
          </div>
          <div className="card h-[222px] p-5">
            <Skeleton className="h-4 w-40" />
            <div className="mt-6 space-y-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-3.5 w-full" />
              ))}
            </div>
          </div>
        </div>
      </div>
      <Skeleton className="mt-4 h-[104px] w-full rounded-lg" />
    </div>
  );
}
