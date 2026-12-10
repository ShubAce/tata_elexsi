"use client";

import { AnimatePresence, motion } from "motion/react";
import { ListChecks, OctagonX, RotateCcw, Sparkles, TriangleExclamationPoint, X } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { expectedSeconds } from "@/components/model/meta";
import { useShell } from "@/components/shell/studio-context";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { JobProgress } from "@/components/ui/job-progress";
import { ProvenancePills } from "@/components/ui/provenance";
import { ApiError, apiPost, useJob, useProvider } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { cn } from "@/lib/utils";
import { EASE } from "./choreo";
import { LangCode, Token, plural } from "./segments";
import type { ExplainResult, Finding, QaView } from "./types";

const APPEAR = {
  initial: { opacity: 0, y: -6 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -4, transition: { duration: 0.15 } },
  transition: { duration: 0.3, ease: EASE },
} as const;

/** 'quoted' terms read as terms, {placeholders} as tokens - inside a rule message. */
export function RichText({ text, className }: { text: string; className?: string }) {
  const parts = text.split(/('[^']+'|\{\w+\})/g);
  return (
    <span className={className}>
      {parts.map((p, i) =>
        /^\{\w+\}$/.test(p) ? (
          <Token key={i}>{p}</Token>
        ) : /^'.+'$/.test(p) ? (
          <span key={i} className="font-medium text-fg">
            {p.slice(1, -1)}
          </span>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </span>
  );
}

/**
 * Every finding of the job as a table (row click = the pair in the Sheet) + the one language task of the page:
 * "Explain for the linguist" (LLM from the sidebar choice, rules fallback). Explanations are advisory: the
 * findings and their severities never change, and the provenance says who wrote them.
 */
export function FindingsCard({
  view,
  activeCheck,
  onClearCheck,
  selected,
  onOpen,
  onExplained,
  className,
}: {
  view: QaView;
  activeCheck?: string | null;
  onClearCheck: () => void;
  selected?: string | null;
  onOpen: (phrase: string, lang: string, finding?: string) => void;
  onExplained: () => void;
  className?: string;
}) {
  const { provider } = useProvider();
  const { state } = useShell();
  const provLabel = state?.providers.find((p) => p.id === provider)?.label ?? provider;
  const [jobId, setJobId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const handled = useRef<string | null>(null);

  const { data: job } = useJob<ExplainResult>(jobId, (j: JobView<ExplainResult>) => {
    if (handled.current === j.id) return;
    handled.current = j.id;
    if (j.status === "done") {
      onExplained();
      const who = j.result?.provenance?.who ?? "rules";
      toast.success(`${plural(j.result?.count ?? view.findings_count, "finding")} explained for the linguist`, {
        description: `${who} · advisory — findings and severities unchanged`,
      });
    } else {
      toast.error("The explanation did not finish", { description: j.error ?? "The language task failed." });
    }
  });
  const running = starting || job?.status === "running";

  const explain = async () => {
    setStarting(true);
    try {
      const j = await apiPost<JobView<ExplainResult>>("/api/translation-qa/explain", { job: view.key, provider });
      handled.current = null;
      setJobId(j.id);
    } catch (e) {
      toast.error(e instanceof ApiError && e.status === 409 ? "Nothing to explain" : "Could not start the explanation", {
        description: e instanceof Error ? e.message : String(e),
      });
    } finally {
      setStarting(false);
    }
  };

  const ex = view.explained;
  const expl = ex?.explanations ?? {};
  const rows = activeCheck ? view.findings.filter((f) => f.check === activeCheck) : view.findings;
  const active = view.by_check.find((c) => c.check === activeCheck);

  const columns: Column<Finding>[] = [
    { key: "id", header: "ID", width: 56, render: (f) => <span className="mono text-[12px] text-fg-3">{f.id}</span> },
    {
      key: "pair",
      header: "Phrase · language",
      width: 214,
      nowrap: true,
      render: (f) => (
        <span className="flex items-center gap-2">
          <LangCode code={f.lang} />
          <span className="mono text-[12.5px] text-fg">{f.phrase_id}</span>
        </span>
      ),
    },
    {
      key: "check",
      header: "Check",
      width: 150,
      nowrap: true,
      render: (f) => (
        <span className="flex items-center gap-2 text-fg">
          {f.severity === "error" ? <OctagonX className="size-3.5 text-fail-2" /> : <TriangleExclamationPoint className="size-3.5 text-warn-2" />}
          {f.check_label}
        </span>
      ),
    },
    {
      key: "severity",
      header: "Severity",
      width: 92,
      render: (f) => (
        <span className={cn("text-[12.5px] font-medium", f.severity === "error" ? "text-fail-2" : "text-warn-2")}>{f.severity === "error" ? "Error" : "Warning"}</span>
      ),
    },
    {
      key: "message",
      header: "Finding",
      render: (f) => (
        <div className="py-2.5 leading-snug">
          <RichText text={f.message} className="text-fg-2" />
          {/* while the model writes, each row shows where its explanation will land */}
          {running && !expl[f.id] && (
            <span aria-hidden className="mt-2 flex items-center gap-2">
              <Sparkles className="size-3.5 shrink-0 text-fg-4" />
              <span className="skeleton block h-2.5 rounded-full" style={{ width: `${52 + ((f.id.length * 37 + view.findings.indexOf(f) * 23) % 36)}%` }} />
            </span>
          )}
          {expl[f.id] && (
            <motion.div
              key={`${ex?.at}-${f.id}`}
              className="mt-2 flex gap-2 text-[12.5px] leading-relaxed text-fg-2"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, ease: EASE, delay: Math.min(8, view.findings.indexOf(f)) * 0.035 }}
            >
              <Sparkles className="mt-0.75 size-3.5 shrink-0 text-accent-2" />
              <span>{expl[f.id]}</span>
            </motion.div>
          )}
        </div>
      ),
    },
    {
      key: "suggestion",
      header: "Rule suggestion",
      width: 250,
      render: (f) => (f.suggestion ? <RichText text={f.suggestion} className="text-[13px] text-fg-3" /> : <span className="text-fg-4">—</span>),
    },
  ];

  return (
    <Card
      className={className}
      icon={<ListChecks />}
      title={
        <span className="flex items-center gap-2">
          Findings <span className="tnum text-fg-3">{view.findings_count}</span>
        </span>
      }
      description="Every finding is a rule result. Click a row to open the pair."
      pad="none"
      actions={
        <>
          <span className="hidden text-[12px] text-fg-3 md:inline">
            via <span className="text-fg-2">{provLabel}</span>
          </span>
          <Button
            variant={ex ? "secondary" : "accent"}
            size="sm"
            loading={running}
            icon={ex ? <RotateCcw className="size-3.5" /> : <Sparkles className="size-3.5" />}
            onClick={explain}
          >
            {running ? "Explaining…" : ex ? "Explain again" : "Explain for the linguist"}
          </Button>
        </>
      }
    >
      <AnimatePresence mode="wait" initial={false}>
        {job && (job.status !== "done" || !ex) ? (
          <motion.div key={`job-${job.id}`} className="px-5 pb-1" {...APPEAR}>
            <JobProgress
              job={job}
              title={`Explaining ${plural(view.findings_count, "finding")} for the linguist`}
              // measured: rules < 1 s; Gemini ~6 s (one request); local Gemma 4 about 50-60 s for the 10 demo findings
              expectedSeconds={expectedSeconds(provider, "explain", state)}
              showRecords={false}
              doneText="done"
            />
            <p className="mt-2 px-1 text-[12.5px] leading-snug text-fg-3">
              <span className="text-fg-2">{provLabel}</span> writes one plain-language note per finding for the linguist — advisory: the findings and
              their severities stay exactly as the rules decided.
            </p>
          </motion.div>
        ) : ex && !running ? (
          <motion.div
            key={`ex-${ex.at}`}
            className="mx-5 mb-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-lg border border-accent-line/60 bg-accent-soft/30 px-3.5 py-2.5"
            {...APPEAR}
          >
            <div className="flex min-w-0 items-center gap-2.5 text-[12.5px] text-fg-2">
              <Sparkles className="size-3.5 shrink-0 text-accent-2" />
              <span>
                <span className="font-medium text-fg">Explanations for the linguist</span> · advisory ·{" "}
                {ex.findings_unchanged ? "findings and severities unchanged" : "findings changed — check the rules"}
              </span>
            </div>
            <ProvenancePills prov={ex.provenance} />
          </motion.div>
        ) : null}
      </AnimatePresence>
      {active && (
        <div className="flex items-center gap-2 px-5 pt-2 text-[12.5px] text-fg-3">
          Showing {plural(rows.length, `${active.label.toLowerCase()} finding`)} of {view.findings_count}
          <button type="button" onClick={onClearCheck} className="inline-flex cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 text-accent-2 hover:bg-accent-soft">
            Show all <X className="size-3" />
          </button>
        </div>
      )}
      <div className="px-2 pt-2 pb-2">
        <DataTable
          bare
          columns={columns}
          rows={rows}
          rowKey={(f) => f.id}
          selectedKey={selected ?? null}
          onRowClick={(f) => onOpen(f.phrase_id, f.lang, f.id)}
        />
      </div>
    </Card>
  );
}
