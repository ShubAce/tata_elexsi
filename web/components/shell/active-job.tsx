"use client";

import { useEffect, useRef } from "react";
import { useSWRConfig } from "swr";
import { jobLabelParts } from "@/components/model/meta";
import { useElapsed } from "@/components/ui/job-progress";
import { Spinner } from "@/components/ui/spinner";
import { refreshAll, useApi } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { useShell } from "./studio-context";

/**
 * Top-bar chip while an engine job writes state (visible on every page); refreshes all data when it ends.
 * The task part of the label may be cut, the model it runs on never is. Its timer is the job card's (useElapsed on the
 * shared clock), and the page's own 400 ms poll of the job (in the SWR cache, read without a second subscription) wins
 * over this 1.5 s poll, so the chip stops when the card does.
 */
export function ActiveJob() {
  const { data } = useApi<{ job: JobView | null }>("/api/jobs/active", { refreshInterval: 1500, dedupingInterval: 0 });
  const active = data?.job ?? null;
  const { cache } = useSWRConfig();
  const own = active ? (cache.get(`/api/jobs/${active.id}`)?.data as JobView | undefined) : undefined;
  const job = own?.id === active?.id ? own : active;
  const { state } = useShell();
  const elapsed = useElapsed(job);
  const prev = useRef<string | null>(null);
  useEffect(() => {
    if (prev.current && !active) refreshAll();
    prev.current = active?.id ?? null;
  }, [active]);
  if (!job || job.status !== "running") return null;
  const { task, model } = jobLabelParts(job.label, state);
  return (
    <span
      title={job.label}
      className="flex h-8 max-w-[380px] min-w-0 animate-fade-in items-center gap-2 rounded-full border border-accent/30 bg-accent-soft px-3 text-[12.5px] font-medium whitespace-nowrap text-accent-2"
    >
      <Spinner className="size-3.5 shrink-0" />
      <span className="flex min-w-0">
        <span className="min-w-0 truncate">{task}</span>
        {model && <span className="shrink-0 whitespace-pre">{` · ${model}`}</span>}
      </span>
      <span className="tnum mono shrink-0 text-[11.5px] text-fg-3">{elapsed.toFixed(1)} s</span>
    </span>
  );
}
