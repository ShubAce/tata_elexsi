"use client";

import { AnimatePresence, motion } from "motion/react";
import { Ban, Check, CircleCheck, OctagonX } from "lucide-react";
import { useSyncExternalStore } from "react";
import type { JobView } from "@/lib/types";
import { cn, shortHash } from "@/lib/utils";
import { Spinner } from "./spinner";

/* One 100 ms clock for every running timer on screen (job cards, the band's job chip), so they never disagree. */
let clockNow = 0;
let clockTimer = 0;
const clockSubs = new Set<() => void>();
function subscribeClock(cb: () => void) {
  clockSubs.add(cb);
  if (!clockTimer) {
    clockNow = Date.now() / 1000;
    clockTimer = window.setInterval(() => {
      clockNow = Date.now() / 1000;
      clockSubs.forEach((f) => f());
    }, 100);
  }
  return () => {
    clockSubs.delete(cb);
    if (!clockSubs.size) {
      window.clearInterval(clockTimer);
      clockTimer = 0;
    }
  };
}
const stoppedClock = () => () => {};

/**
 * Elapsed seconds of a job: ticks smoothly while it runs (from its start time, on the shared clock), else the
 * server's final figure. Every display of a job's time uses it - the job card and the band's job chip show one number.
 */
export function useElapsed(job?: JobView | null) {
  const running = job?.status === "running";
  const now = useSyncExternalStore(running ? subscribeClock : stoppedClock, () => clockNow, () => 0);
  if (!job) return 0;
  return running ? Math.max(job.elapsed_s, now - job.started) : job.elapsed_s;
}

/**
 * A title that has to be cut loses its start, not a short tail after the last " · " (the model, a notice id):
 * "Author agent · 3.5 Flash-Lite" -> "Author ag… · 3.5 Flash-Lite", never "Author agent · 3.5 Flash…".
 */
function JobTitle({ text }: { text: React.ReactNode }) {
  const i = typeof text === "string" ? text.lastIndexOf(" · ") : -1;
  const tail = i > 0 ? (text as string).slice(i + 3) : "";
  if (!tail || tail.length > 24) return <span className="min-w-0 truncate">{text}</span>;
  return (
    <>
      <span className="min-w-0 truncate">{(text as string).slice(0, i)}</span>
      <span className="shrink-0 whitespace-pre">{` · ${tail}`}</span>
    </>
  );
}

/**
 * Live view of a background job (engine run or LLM call, typically 10-30 s): status + ticking timer,
 * an estimated progress bar (when ``expectedSeconds`` is known), the aggregated progress lines and the
 * ledger records streaming in as they are written.
 */
export function JobProgress({
  job,
  title,
  expectedSeconds,
  showRecords = true,
  maxRecords = 6,
  className,
  doneText,
}: {
  job?: JobView | null;
  title?: React.ReactNode;
  expectedSeconds?: number;
  showRecords?: boolean;
  maxRecords?: number;
  className?: string;
  doneText?: React.ReactNode;
}) {
  const elapsed = useElapsed(job);
  if (!job) return null;
  const running = job.status === "running";
  const pct = !running
    ? 100
    : expectedSeconds
      ? Math.min(94, 100 * (1 - Math.exp((-1.7 * elapsed) / expectedSeconds)))
      : null;
  const records = [...job.records].reverse().slice(0, maxRecords);
  const statusIcon =
    job.status === "running" ? (
      <Spinner className="size-4 text-accent" />
    ) : job.status === "done" ? (
      <CircleCheck className="size-4 text-pass-2" />
    ) : job.status === "refused" ? (
      <Ban className="size-4 text-warn-2" />
    ) : (
      <OctagonX className="size-4 text-fail-2" />
    );
  return (
    <div
      className={cn(
        "overflow-hidden rounded-xl border bg-card",
        running ? "border-accent/30 shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-accent)_8%,transparent),0_12px_40px_-20px_color-mix(in_srgb,var(--color-accent)_45%,transparent)]" : "border-line-2",
        className,
      )}
      aria-live="polite"
    >
      <div className="flex items-center gap-3 px-4 pt-3.5 pb-3">
        {statusIcon}
        <div className="flex min-w-0 flex-1 items-baseline text-[13.5px] font-medium text-fg" title={typeof (title ?? job.label) === "string" ? String(title ?? job.label) : undefined}>
          <JobTitle text={title ?? job.label} />
          {!running && (
            <span className="ml-2 shrink-0 font-normal text-fg-3">
              {job.status === "done" ? (doneText ?? "completed") : job.status === "refused" ? "refused" : "failed"}
            </span>
          )}
        </div>
        <span className="tnum mono shrink-0 text-[12.5px] text-fg-3">{elapsed.toFixed(1)} s</span>
      </div>

      <div className="relative mx-4 h-[3px] overflow-hidden rounded-full bg-tint/[.06]">
        {pct == null ? (
          <div className="absolute inset-y-0 left-0 w-2/5 animate-progress rounded-full bg-[linear-gradient(90deg,transparent,var(--color-accent),transparent)]" />
        ) : (
          <div
            className={cn(
              "h-full rounded-full transition-[width] duration-300 ease-out",
              job.status === "done" ? "bg-pass" : job.status === "running" ? "bg-[linear-gradient(90deg,var(--color-azure-600),var(--color-accent))]" : job.status === "refused" ? "bg-warn" : "bg-fail",
            )}
            style={{ width: `${pct}%` }}
          />
        )}
      </div>

      {job.progress.length > 0 && (
        <ul className="space-y-1.5 px-4 pt-3 pb-1">
          {job.progress.map((p, i) => {
            const last = i === job.progress.length - 1;
            return (
              <li key={p.event} className="flex items-center gap-2.5 text-[13px]">
                {running && last ? <Spinner className="size-3.5 text-accent" /> : <Check className="size-3.5 text-pass-2" strokeWidth={2.5} />}
                <span className={cn(running && last ? "text-fg" : "text-fg-2")}>{p.text}</span>
              </li>
            );
          })}
        </ul>
      )}

      {job.error && (
        <div className={cn("mx-4 mt-3 rounded-lg border px-3 py-2 text-[13px]", job.status === "refused" ? "border-warn/30 bg-warn-soft text-warn-2" : "border-fail/30 bg-fail-soft text-fail-2")}>
          {job.error}
        </div>
      )}

      {showRecords && records.length > 0 && (
        <div className="mt-3 border-t border-line bg-canvas/40 px-4 pt-2.5 pb-3">
          <div className="mb-1.5 flex items-center gap-2 text-[11px] font-medium tracking-[.06em] text-fg-3 uppercase">
            {running && <span className="inline-block size-1.5 animate-pulse-dot rounded-full bg-accent text-accent" />}
            Ledger · {job.records.length} new record{job.records.length === 1 ? "" : "s"}
          </div>
          <ul className="space-y-0.5">
            <AnimatePresence initial={false}>
              {records.map((r) => (
                <motion.li
                  key={r.seq}
                  layout
                  initial={{ opacity: 0, y: -6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
                  className="grid grid-cols-[44px_168px_minmax(0,1fr)_auto] items-center gap-3 py-1 text-[12.5px]"
                >
                  <span className="mono tnum text-fg-3">#{r.seq}</span>
                  <span className="mono truncate text-accent-2">{r.event}</span>
                  <span className="truncate text-fg-2">{r.summary}</span>
                  <span className="mono text-[11.5px] text-fg-3">{shortHash(r.hash, 6)}</span>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </div>
      )}
    </div>
  );
}
