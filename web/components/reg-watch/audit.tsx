"use client";

import Link from "next/link";
import { ArrowUpRight, Hourglass } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Hash } from "@/components/ui/hash";
import { Pill } from "@/components/ui/pill";
import { Timeline, type TimelineItem } from "@/components/ui/timeline";
import { actorText, isoRuns, plural, tidyLedgerText } from "@/lib/text";
import type { Tone } from "@/lib/types";
import { hms } from "./format";
import type { AuditRow, ChangeView, SignatureView } from "./types";

const TONE: Record<string, Tone> = {
  regwatch: "info",
  approved: "gold",
  released: "pass",
  change_proposed: "navy",
  impact_assessed: "navy",
  compile: "neutral",
  verify: "pass",
  redline: "neutral",
  change_implemented: "info",
};

/** Running text whose ISO numbers and pack ids ("ISO 15223-1:2021/Amd 1:2025") never break across lines. */
export function IsoText({ text }: { text?: string | null }) {
  return (
    <>
      {isoRuns(text).map((r, i) =>
        r.iso ? (
          <span key={i} className="whitespace-nowrap">
            {r.text}
          </span>
        ) : (
          r.text
        ),
      )}
    </>
  );
}

function title(a: AuditRow) {
  return (
    <span className="flex min-w-0 flex-wrap items-baseline gap-x-2">
      <span className="mono text-[12.5px] text-accent-2">{a.event}</span>
      <span className="truncate text-fg">{actorText(a.actor)}</span>
      {a.count > 1 && (
        <Pill tone="neutral" size="sm" dot={false}>
          × {a.count}
        </Pill>
      )}
    </span>
  );
}

/** The hash-chained ledger records of this change, runs of compile / verify folded into one row. */
export function AuditCard({ rows }: { rows: AuditRow[] }) {
  const items: TimelineItem[] = rows.map((a) => ({
    key: `${a.seq}-${a.seq_to}`,
    tone: TONE[a.event] ?? "neutral",
    title: title(a),
    meta: (
      <span className="mono tnum">
        #{a.seq}
        {a.seq_to !== a.seq ? `–${a.seq_to}` : ""} · {hms(a.ts)}
      </span>
    ),
    body: (
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {/* older records keep their stored wording ("label(s)", " - "); only the display is tidied, and an ISO number
            ("ISO 15223-1:2021/Amd 1:2025" in the change-order title) stays on one line */}
        <span className="min-w-0">
          <IsoText text={tidyLedgerText(a.summary)} />
        </span>
        <Hash value={a.hash} n={6} className="text-[11px]" />
      </span>
    ),
  }));
  return (
    <Card
      title="Audit trail of this change"
      description="hash-chained ledger records · times in UTC"
      className="h-full"
      actions={
        <Link href="/audit-trail" className="inline-flex items-center gap-1 text-[12.5px] text-accent-2 transition-colors hover:text-fg">
          Full ledger <ArrowUpRight className="size-3.5" />
        </Link>
      }
    >
      {items.length ? <Timeline items={items} /> : <p className="text-[13px] text-fg-3">No records yet — analyse the notice to start the trail.</p>}
    </Card>
  );
}

function SigRow({ s, label }: { s: SignatureView; label: string }) {
  return (
    <li className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-gold-soft text-[11px] font-semibold text-gold-2 ring-1 ring-gold/30">
        {(s.role ?? "LT")
          .split(/\s+/)
          .map((w) => w[0])
          .join("")
          .slice(0, 2)}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-2">
          <span className="text-[13.5px] font-medium text-fg">{actorText(s.signed_by)}</span>
          <span className="mono tnum text-[12px] text-fg-3">
            #{s.seq} · {hms(s.signed_at)} UTC
          </span>
        </div>
        <div className="mt-0.5 text-[12.5px] text-fg-2">
          {s.role ? `${s.role} · ` : ""}
          {tidyLedgerText(s.meaning ?? s.note)}
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[12px] text-fg-3">
          <span>{label}</span>
          <Hash value={s.hash} n={6} className="text-[11px]" />
        </div>
      </div>
    </li>
  );
}

/** E-signatures of change C1: the RA approval of CO-0001 and the RA + QA release (simulated, hash-chained). */
export function ReleaseRecord({ change }: { change: ChangeView }) {
  const rel = change.release.filter((s) => s.event === "approved");
  const done = change.release.find((s) => s.event === "released");
  const pending = change.signers.release.filter((p) => !rel.some((s) => s.role === p.role));
  const awaiting = !done && (change.stage === "release" || !!change.result);
  return (
    <Card
      title="Release record"
      description="simulated e-signatures (not Part 11 compliant), chained into the ledger"
      className="h-full"
      actions={
        done ? (
          <Pill tone="pass">released</Pill>
        ) : awaiting ? (
          <Pill tone="info" title="Awaiting release (RA + QA e-signatures)">
            awaiting release
          </Pill>
        ) : (
          <Pill tone="neutral">open</Pill>
        )
      }
    >
      <ul className="divide-y divide-line">
        {change.co_signature && (
          <SigRow s={change.co_signature} label={`${change.co.id} / ${change.change_id} · ${change.notice_id} rule delta`} />
        )}
        {rel.map((s) => (
          <SigRow key={s.seq} s={s} label={`${plural(s.variants, "label version")} · bound to their PDF sha256`} />
        ))}
        {pending.map((p) => (
          <li key={p.role} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
            <span className="grid size-8 shrink-0 place-items-center rounded-full border border-dashed border-line-3 text-fg-4">
              <Hourglass className="size-3.5" />
            </span>
            <div className="min-w-0 text-[12.5px]">
              <div className="text-fg-2">{p.role}</div>
              <div className="text-fg-3">{tidyLedgerText(p.meaning)} · signs at gate 3</div>
            </div>
          </li>
        ))}
      </ul>
      {done && (
        <p className="mt-3 border-t border-line pt-3 text-[12.5px] text-fg-2">
          {tidyLedgerText(done.note)} · <span className="mono">#{done.seq}</span> · {hms(done.ts)} UTC
        </p>
      )}
    </Card>
  );
}
