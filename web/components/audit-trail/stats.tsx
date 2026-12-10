"use client";

import { Check, Copy, FileCheck, Hash as HashIcon, Rows3, ShieldCheck, ShieldX, Signature } from "lucide-react";
import { useState } from "react";
import { CountUp } from "@/components/ui/count-up";
import { Stat, StatStrip } from "@/components/ui/stat";
import { Tip } from "@/components/ui/tooltip";
import { fmtTime, trunc } from "@/lib/utils";
import type { Overview } from "./types";

function CopyHash({ value }: { value: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      aria-label="Copy the head hash"
      onClick={() =>
        navigator.clipboard?.writeText(value).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1200);
        })
      }
      className="grid size-6 cursor-pointer place-items-center rounded-md text-fg-3 ring-1 ring-line transition-colors hover:bg-tint/[.05] hover:text-fg"
    >
      {done ? <Check className="size-3 text-pass-2" /> : <Copy className="size-3" />}
    </button>
  );
}

/** One card split by hairlines: integrity, records, head hash, e-signatures, signed files. */
export function AuditStats({ o, signers }: { o: Overview; signers?: { role: string; count: number }[] }) {
  const it = o.integrity;
  const art = o.artifacts;
  const head = it.head ?? "";
  const roles = (signers ?? [])
    .slice(0, 3)
    .map((r) => `${r.role.replace("Regulatory Affairs", "RA").replace("Quality Assurance", "QA")} ${r.count}`)
    .join(" · ");
  return (
    <StatStrip cols={5} className="max-lg:!grid-cols-2">
      <Stat
        label="Chain integrity"
        icon={it.ok ? <ShieldCheck /> : <ShieldX />}
        value={it.ok ? "Intact" : "Broken"}
        tone={it.ok ? "pass" : "fail"}
        sub={
          it.ok
            ? `every hash and link recomputed · ${it.anchors.count} anchors match`
            : `first problem at record #${it.first_bad_index}: ${trunc(it.problems[0]?.issue ?? "", 70)}`
        }
      />
      <Stat
        label="Records"
        icon={<Rows3 />}
        value={<CountUp value={it.count} />}
        sub={`${o.events.length} event types · newest ${fmtTime(o.newest?.ts)}`}
      />
      <Stat
        label="Head hash"
        icon={<HashIcon />}
        value={
          <Tip content={<span className="mono break-all text-fg">{head}</span>}>
            <span className="mono cursor-default text-[21px] tracking-[-0.01em]">{head.slice(0, 8)}</span>
          </Tip>
        }
        unit={<span className="mono">…{head.slice(-6)}</span>}
        right={head ? <CopyHash value={head} /> : undefined}
        sub={o.newest ? `record #${o.newest.seq} · the next record links here` : "empty ledger"}
      />
      <Stat
        label="E-signatures"
        icon={<Signature />}
        value={<CountUp value={o.esignatures} />}
        unit="simulated"
        sub={roles || "name, role, meaning and time in every record"}
      />
      <Stat
        label="Signed files"
        icon={<FileCheck />}
        value={art.ok ? <CountUp value={art.checked} /> : art.problem_count}
        unit={art.ok ? "match" : "modified"}
        tone={art.ok ? undefined : "fail"}
        sub={
          art.ok
            ? "e-signed label PDFs = the files on disk (sha256)"
            : trunc(art.problems[0]?.issue ?? "a signed file differs from its record", 80)
        }
      />
    </StatStrip>
  );
}
