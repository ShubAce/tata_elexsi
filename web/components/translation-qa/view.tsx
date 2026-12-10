"use client";

import { AnimatePresence, motion } from "motion/react";
import { BookA, CircleCheck, FileUp, Languages, OctagonX, RotateCcw, TriangleExclamationPoint, Upload } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { mutate as swrMutate } from "swr";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { CountUp } from "@/components/ui/count-up";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { verdictTone } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { StatusDot } from "@/components/ui/status-dot";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError, useApi } from "@/lib/api";
import { cn, trunc } from "@/lib/utils";
import { C3Card } from "./c3-card";
import { CellSheet } from "./cell-sheet";
import { ChecksCard } from "./checks-card";
import { EASE, type FillPlan, tally, useFillPlan, useLanded } from "./choreo";
import { FindingsCard } from "./findings-card";
import { MatrixSkeleton, QaMatrix } from "./matrix";
import { plural } from "./segments";
import { TermbaseCard } from "./termbase-card";
import { TermbaseSheet } from "./termbase-sheet";
import type { C3View, JobsList, QaView } from "./types";
import { UploadPanel } from "./upload-panel";

type Tab = "returned" | "corrected" | "upload";
const QA = (key: string) => `/api/translation-qa/qa?job=${encodeURIComponent(key)}`;

/** /translation-qa - the phrase x language matrix of a returned translation job, its findings and the C3 release. */
export function TranslationQaView() {
  const router = useRouter();
  const params = useSearchParams();
  const raw = params.get("job") ?? "returned";
  const key = raw === "corrected" || raw === "upload" || raw.startsWith("upload-") ? raw : "returned";
  const tab: Tab = key.startsWith("upload") ? "upload" : (key as Tab);

  const jobs = useApi<JobsList>("/api/translation-qa/jobs");
  const qa = useApi<QaView>(key === "upload" ? null : QA(key));
  const c3 = useApi<C3View>("/api/translation-qa/c3");

  const [pair, setPair] = useState<{ phrase: string; lang: string; focus?: string | null } | null>(null);
  const [check, setCheck] = useState<string | null>(null);
  const [tbOpen, setTbOpen] = useState(false);
  const [lastUpload, setLastUpload] = useState<{ key: string; name: string; verdict: string; errors: number } | null>(null);

  const view = qa.data;
  const fresh = !!view && view.key === key;
  const uploadGone = key.startsWith("upload-") && qa.error instanceof ApiError && qa.error.status === 404;
  const showUpload = key === "upload" || uploadGone;
  const plan = useFillPlan(fresh ? view : undefined);

  useEffect(() => {
    setPair(null);
    setCheck(null);
  }, [key]);
  useEffect(() => {
    if (fresh && view.upload) setLastUpload({ key: view.key, name: view.label, verdict: view.verdict, errors: view.errors });
  }, [fresh, view]);

  const go = useCallback(
    (k: string) => router.replace(k === "returned" ? "/translation-qa" : `/translation-qa?job=${encodeURIComponent(k)}`, { scroll: false }),
    [router],
  );
  const onTab = (t: string) => go(t === "upload" ? (lastUpload?.key ?? "upload") : t);
  const openPair = useCallback((phrase: string, lang: string, focus?: string | null) => setPair({ phrase, lang, focus }), []);
  const openCell = useCallback((phrase: string, lang: string) => setPair({ phrase, lang }), []);
  const clearCheck = useCallback(() => setCheck(null), []);
  const onUploaded = (v: QaView) => {
    swrMutate(QA(v.key), v, { revalidate: false });
    setLastUpload({ key: v.key, name: v.label, verdict: v.verdict, errors: v.errors });
    go(v.key);
  };
  const mutateC3 = useCallback((d?: C3View) => void (d ? c3.mutate(d, { revalidate: false }) : c3.mutate()), [c3]);
  const openCorrected = () => {
    go("corrected");
    document.getElementById("studio-scroll")?.scrollTo({ top: 0, behavior: "smooth" });
  };

  const termHighlight = useMemo(() => (fresh ? [...new Set(view.termbase_findings.map((t) => t.term_id ?? ""))] : []), [fresh, view]);
  const demo = (k: string) => jobs.data?.jobs.find((j) => j.key === k);
  const tb = jobs.data?.termbase;

  /* ------------------------------------------------------------------ hero body */
  let body: React.ReactNode;
  if (showUpload) {
    body = (
      <UploadPanel
        onChecked={onUploaded}
        notice={
          uploadGone ? (
            <Callout tone="warn" title="That upload is no longer on the server">
              Uploaded jobs are held in memory only. Drop the file again to re-check it.
            </Callout>
          ) : undefined
        }
      />
    );
  } else if (qa.error && !fresh) {
    body = (
      <div className="p-5">
        <Callout
          tone="fail"
          title="The QA result could not be loaded"
          action={
            <Button size="sm" variant="secondary" icon={<RotateCcw className="size-3.5" />} loading={qa.isValidating} onClick={() => qa.mutate()}>
              Retry
            </Button>
          }
        >
          {sentence(qa.error instanceof Error ? qa.error.message : "The LabelTwin API did not answer")} Check that the LabelTwin API is running, then retry.
        </Callout>
      </div>
    );
  } else if (!view) {
    body = <HeroSkeleton />;
  } else {
    body = (
      <div className={cn("transition-opacity duration-200", !fresh && "pointer-events-none opacity-45")} aria-busy={!fresh}>
        <VerdictBand view={view} plan={fresh ? plan : null} />
        <div className="px-3.5 pt-2.5 pb-3">
          <QaMatrix
            view={view}
            plan={fresh ? plan : null}
            selected={pair}
            activeCheck={check}
            checks={view.by_check}
            onClearCheck={clearCheck}
            onOpen={openCell}
          />
        </div>
      </div>
    );
  }

  /* ------------------------------------------------------------------ below the hero (staggered bento) */
  const context: Tab = tab;
  const c3Card = (
    <C3Card c3={c3.data} error={c3.error} onRetry={() => c3.mutate()} mutate={mutateC3} context={context} view={view!} onOpenCorrected={openCorrected} />
  );
  const below =
    fresh && !showUpload ? (
      <Stagger key={view.key} inView step={0.07} className="grid grid-cols-12 items-stretch gap-4">
        {view.findings_count > 0 ? (
          <>
            <StaggerItem className="col-span-12 min-w-0 xl:col-span-7">
              <TermbaseCard key={`tb-${view.key}`} view={view} className="h-full" onOpenPair={openPair} onOpenTermbase={() => setTbOpen(true)} />
            </StaggerItem>
            <StaggerItem className="col-span-12 min-w-0 xl:col-span-5">
              <ChecksCard view={view} active={check} onToggle={(c) => setCheck((cur) => (cur === c ? null : c))} className="h-full" />
            </StaggerItem>
            <StaggerItem className="col-span-12 min-w-0">
              <FindingsCard
                key={`f-${view.key}`}
                view={view}
                activeCheck={check}
                onClearCheck={clearCheck}
                selected={pair?.focus ?? null}
                onOpen={openPair}
                onExplained={() => qa.mutate()}
              />
            </StaggerItem>
            <StaggerItem className="col-span-12 min-w-0">{c3Card}</StaggerItem>
          </>
        ) : (
          <>
            <StaggerItem className="col-span-12 min-w-0">{c3Card}</StaggerItem>
            <StaggerItem className="col-span-12 min-w-0 xl:col-span-7">
              <TermbaseCard view={view} className="h-full" onOpenPair={openPair} onOpenTermbase={() => setTbOpen(true)} />
            </StaggerItem>
            <StaggerItem className="col-span-12 min-w-0 xl:col-span-5">
              <ChecksCard view={view} active={check} onToggle={() => {}} className="h-full" />
            </StaggerItem>
          </>
        )}
      </Stagger>
    ) : null;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Languages /> Assurance · Translate agent
          </>
        }
        title="Translation QA"
        meta={<SyntheticChip />}
        description="Rules check every returned translation before a linguist signs; a language model only explains."
        actions={
          <Button variant="secondary" size="sm" icon={<BookA className="size-3.5" />} onClick={() => setTbOpen(true)}>
            Termbase
            {tb && <span className="mono hidden text-[11.5px] font-normal text-fg-3 2xl:inline">{`${tb.id} · v${tb.version}`}</span>}
          </Button>
        }
      />

      <div className="space-y-4">
        {/* ------------------------------------------------ hero: job switcher, verdict, the matrix */}
        <motion.section
          aria-label="Translation job"
          className="card-lit relative min-w-0 overflow-hidden"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: EASE, delay: 0.05 }}
        >
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line px-4 py-2">
            <Tabs value={tab} onValueChange={onTab}>
              <TabsList variant="pill" aria-label="Translation job">
                <TabsTrigger value="returned">
                  <StatusDot tone={demo("returned") ? (verdictTone(demo("returned")!.verdict) as "fail") : "neutral"} />
                  Vendor return
                  {demo("returned") && <JobCount errors={demo("returned")!.errors} verdict={demo("returned")!.verdict} />}
                </TabsTrigger>
                <TabsTrigger value="corrected">
                  <StatusDot tone={demo("corrected") ? (verdictTone(demo("corrected")!.verdict) as "pass") : "neutral"} />
                  Linguist-corrected
                  {demo("corrected") && <JobCount errors={demo("corrected")!.errors} verdict={demo("corrected")!.verdict} />}
                </TabsTrigger>
                <TabsTrigger value="upload">
                  {lastUpload ? <StatusDot tone={verdictTone(lastUpload.verdict) as "pass"} /> : <Upload />}
                  {lastUpload ? trunc(lastUpload.name, 22) : "Upload YAML"}
                  {lastUpload && <JobCount errors={lastUpload.errors} verdict={lastUpload.verdict} />}
                </TabsTrigger>
              </TabsList>
            </Tabs>
            {showUpload ? (
              <span className="text-[12.5px] text-fg-3">Checked in memory with the termbase in force · nothing is stored</span>
            ) : view ? (
              <JobMeta view={view} loading={!fresh || qa.isValidating} onAnother={view.upload ? () => go("upload") : undefined} />
            ) : null}
          </div>
          {body}
        </motion.section>

        {below}
      </div>

      {fresh && !showUpload && (
        <CellSheet
          view={view}
          pair={pair}
          focus={pair?.focus}
          onClose={() => setPair(null)}
          onNavigate={(p, l) => setPair({ phrase: p, lang: l, focus: null })}
        />
      )}
      <TermbaseSheet open={tbOpen} onOpenChange={setTbOpen} highlight={termHighlight} />
    </>
  );
}

/** "Internal Server Error" -> "Internal Server Error." (so a following sentence reads as one) */
const sentence = (t: string) => (/[.!?]$/.test(t.trim()) ? t.trim() : `${t.trim()}.`);

function JobCount({ errors, verdict }: { errors: number; verdict: string }) {
  return (
    <span className={cn("tnum text-[11.5px] font-normal", errors ? "text-fail-2" : "text-fg-3")}>
      {errors ? plural(errors, "error") : verdict.toUpperCase()}
    </span>
  );
}

function JobMeta({ view, loading, onAnother }: { view: QaView; loading: boolean; onAnother?: () => void }) {
  const vendor = (view.vendor ?? "").replace(/\s+-\s+corrected after linguist review$/, "");
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[12.5px] text-fg-3">
      {loading && <Spinner className="size-3.5 text-accent" />}
      <span className="mono font-medium text-fg-2">{view.job}</span>
      {view.upload ? (
        <>
          <span aria-hidden>·</span>
          <span className="max-w-[260px] truncate" title={view.label}>
            {view.label}
          </span>
          <span aria-hidden>·</span>
          <span>uploaded, not stored</span>
          {onAnother && (
            <Button variant="ghost" size="xs" icon={<FileUp className="size-3.5" />} onClick={onAnother} className="ml-1">
              Check another file
            </Button>
          )}
        </>
      ) : (
        <>
          {vendor && (
            <>
              <span aria-hidden>·</span>
              <span className="max-w-[300px] truncate" title={view.vendor ?? undefined}>
                {vendor}
              </span>
            </>
          )}
          {view.returned_on && (
            <>
              <span aria-hidden className="hidden 2xl:inline">·</span>
              <span className="hidden 2xl:inline">returned {view.returned_on}</span>
            </>
          )}
          {view.change_order && (
            <>
              <span aria-hidden>·</span>
              <span>
                for <span className="mono text-fg-2">{view.change_order}</span>
              </span>
            </>
          )}
        </>
      )}
    </div>
  );
}

const CHIP = {
  pass: "bg-pass-soft text-pass-2 ring-pass/35",
  fail: "bg-fail-soft text-fail-2 ring-fail/35",
  warn: "bg-warn-soft text-warn-2 ring-warn/35",
} as const;
const WORD = { pass: "text-pass-2", fail: "text-fail-2", warn: "text-warn-2" } as const;

/**
 * Verdict of the rules + the numbers behind it, as one band across the hero (not a row of KPI tiles). While the
 * matrix fills, the tally counts the pairs and errors that have landed; then the verdict lands.
 */
function VerdictBand({ view, plan }: { view: QaView; plan: FillPlan | null }) {
  const landed = useLanded(plan);
  const t = tally(view, plan, landed);
  const raw = verdictTone(view.verdict);
  const tone = raw === "pass" ? "pass" : raw === "fail" ? "fail" : "warn";
  const pass = tone === "pass";
  const Icon = pass ? CircleCheck : tone === "fail" ? OctagonX : TriangleExclamationPoint;
  const langs = view.target_langs.length;
  /* the verdict word as the gate and the pills print it: BLOCKED / PASS */
  const word = view.verdict.toUpperCase();
  const animate = !!plan?.animate;
  const run = plan?.run ?? view.key;
  const done = t.done;
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-line px-5 py-3 xl:flex-nowrap 2xl:gap-x-8">
      <div className="flex min-w-0 items-center gap-3.5">
        {/* the verdict chip: neutral while the cells fill, then the verdict lands in it */}
        <span
          className={cn(
            "relative grid size-10 shrink-0 place-items-center rounded-xl ring-1 transition-colors duration-300 [&_svg]:size-5",
            done ? CHIP[tone] : "bg-tint/[.04] text-fg-3 ring-line-2",
          )}
        >
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.span
              key={done ? `v-${run}` : `p-${run}`}
              className="grid place-items-center"
              initial={animate ? { scale: 0.35, opacity: 0, rotate: done ? -35 : 0 } : false}
              animate={{ scale: 1, opacity: 1, rotate: 0 }}
              exit={{ scale: 0.5, opacity: 0, transition: { duration: 0.12 } }}
              transition={{ type: "spring", stiffness: 520, damping: 24 }}
            >
              {done ? <Icon strokeWidth={2.25} /> : <Languages strokeWidth={2} />}
            </motion.span>
          </AnimatePresence>
          {done && animate && (
            <motion.span
              key={`ring-${run}`}
              aria-hidden
              className="pointer-events-none absolute inset-0 rounded-xl ring-2 ring-current"
              initial={{ opacity: 0.75, scale: 1 }}
              animate={{ opacity: 0, scale: 1.7 }}
              transition={{ duration: 0.75, ease: EASE }}
            />
          )}
        </span>
        <div className="min-w-0">
          <motion.div
            key={`w-${run}`}
            className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5"
            initial={animate ? { opacity: 0, y: 8 } : false}
            animate={done ? { opacity: 1, y: 0 } : { opacity: 0, y: 8 }}
            transition={{ duration: 0.38, ease: EASE }}
            aria-hidden={!done}
          >
            <span className={cn("text-[22px] leading-[26px] font-semibold tracking-[0.01em]", WORD[tone])}>{word}</span>
            <span className="text-[14.5px] font-medium text-fg">{view.verdict_note}</span>
          </motion.div>
          <p className="mt-0.5 text-[12.5px] text-fg-3">
            Decided by {plural(view.checks_run, "deterministic rule")} on every pair
            <span className="hidden 2xl:inline"> · click a cell to compare source and target</span>
          </p>
        </div>
      </div>
      <div className="flex shrink-0 items-stretch divide-x divide-line" aria-live="off">
        {/* labels follow the ticking value ("1 error", "2 errors") so the tally reads right mid-fill too */}
        <Metric value={t.errors} roll={animate && !done} pop={done && animate} label={t.errors === 1 ? "error" : "errors"} tone={t.errors ? "fail" : undefined} run={run} />
        <Metric value={t.warnings} roll={animate && !done} label={t.warnings === 1 ? "warning" : "warnings"} tone={t.warnings ? "warn" : undefined} run={run} />
        <Metric
          value={pass ? t.passing : t.blocked}
          roll={animate && !done}
          suffix={<span className="text-[14px] font-medium text-fg-3">/{langs}</span>}
          label={pass ? "languages pass" : "languages blocked"}
          run={run}
        />
        <Metric value={t.pairs} roll={animate && !done} label={t.pairs === 1 ? "pair checked" : "pairs checked"} run={run} />
        <div className="px-4 last:pr-1 2xl:px-5">
          <div className="tnum text-[21px] leading-7 font-semibold tracking-[-0.02em] text-fg">
            {/* counts with the fill and settles as the verdict lands (strong ease-out: ~97 % at verdictAt) */}
            <CountUp value={view.machine_ms / 1000} decimals={2} duration={animate && plan ? plan.verdictAt + 0.3 : 0.8} suffix=" s" />
          </div>
          <div className="text-[12px] text-fg-3">rule time</div>
        </div>
      </div>
    </div>
  );
}

/**
 * A hero number that ticks with the fill (tabular, so nothing shifts): while the cells land every new value rolls
 * up into place like an odometer (``roll``), and the final value pops once when the verdict lands (``pop``).
 */
function Metric({
  value,
  label,
  tone,
  suffix,
  roll,
  pop,
  run,
}: {
  value: number;
  label: string;
  tone?: "fail" | "warn";
  suffix?: React.ReactNode;
  roll?: boolean;
  pop?: boolean;
  run: string;
}) {
  return (
    <div className="px-4 first:pl-0 last:pr-1 2xl:px-5">
      <div className={cn("tnum text-[21px] leading-7 font-semibold tracking-[-0.02em] transition-colors duration-200", tone === "fail" ? "text-fail-2" : tone === "warn" ? "text-warn-2" : "text-fg")}>
        <motion.span
          key={run}
          className="inline-block origin-bottom"
          initial={false}
          animate={pop ? { scale: [1, 1.18, 1] } : { scale: 1 }}
          transition={{ duration: 0.42, ease: EASE }}
        >
          <motion.span
            key={value}
            className="inline-block"
            initial={roll ? { y: "35%", opacity: 0.35 } : false}
            animate={{ y: 0, opacity: 1 }}
            transition={{ duration: 0.16, ease: EASE }}
          >
            {value}
          </motion.span>
        </motion.span>
        {suffix}
      </div>
      <div className="text-[12px] text-fg-3">{label}</div>
    </div>
  );
}

function HeroSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the QA result">
      <div className="flex items-center justify-between gap-6 border-b border-line px-5 py-3">
        <div className="flex items-center gap-3.5">
          <Skeleton className="size-10 rounded-xl" />
          <div className="space-y-2">
            <Skeleton className="h-5 w-64" />
            <Skeleton className="h-3.5 w-96" />
          </div>
        </div>
        <div className="flex gap-8">
          {Array.from({ length: 5 }, (_, i) => (
            <div key={i} className="space-y-2">
              <Skeleton className="h-6 w-10" />
              <Skeleton className="h-3 w-16" />
            </div>
          ))}
        </div>
      </div>
      <div className="px-3.5 pt-2.5 pb-3">
        <MatrixSkeleton />
      </div>
    </div>
  );
}
