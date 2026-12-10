"use client";

import { RotateCcw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { JobProgress } from "@/components/ui/job-progress";
import { ApiError, apiPost, refreshAll, useJob } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { useShell } from "./studio-context";

export function ResetDialog() {
  const { resetOpen, setResetOpen } = useShell();
  const [jobId, setJobId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const { data: job } = useJob(jobId, (j) => {
    if (j.status === "done") {
      refreshAll();
      toast.success("Demo reset to baseline", { description: "45 labels rebuilt and verified · fresh audit ledger" });
      setTimeout(() => {
        setResetOpen(false);
        setJobId(null);
      }, 900);
    }
  });
  const running = job?.status === "running" || starting;

  const start = async () => {
    setStarting(true);
    try {
      const j = await apiPost<JobView>("/api/system/reset");
      setJobId(j.id);
    } catch (e) {
      toast.error(e instanceof ApiError && e.status === 409 ? "Another job is still running" : "Could not start the reset", {
        description: e instanceof Error ? e.message : undefined,
      });
    } finally {
      setStarting(false);
    }
  };

  return (
    <Modal
      open={resetOpen}
      onOpenChange={(v) => {
        setResetOpen(v);
        if (!v && job?.status !== "running") setJobId(null);
      }}
      dismissable={!running}
      icon={<RotateCcw />}
      title="Reset demo to baseline"
      description="Rebuilds all 45 baseline labels from master data and rule packs, re-verifies them, re-opens the change requests and starts a fresh hash-chained audit ledger. Takes a few seconds."
      footer={
        <>
          <Button variant="ghost" onClick={() => setResetOpen(false)} disabled={running}>
            Cancel
          </Button>
          <Button variant="primary" onClick={start} loading={running} disabled={job?.status === "done"}>
            {job?.status === "done" ? "Done" : "Reset demo"}
          </Button>
        </>
      }
    >
      {job ? <JobProgress job={job} expectedSeconds={12} maxRecords={5} doneText="baseline restored" /> : null}
    </Modal>
  );
}
