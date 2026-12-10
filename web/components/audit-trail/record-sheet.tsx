"use client";

import { ChevronLeft, ChevronRight, CircleCheck, Copy, FlaskConical, Minus, OctagonX } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { CodeBlock } from "@/components/ui/code";
import { KeyValue } from "@/components/ui/kv";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/lib/api";
import { actorText, tidyLedgerText } from "@/lib/text";
import { cn, fmtUtc } from "@/lib/utils";
import { BLOCK_H, BlockCard, LinkConnector, hex, realIssues } from "./parts";
import type { RecordDetail } from "./types";

function CheckRow({
  state,
  title,
  detail,
  value,
}: {
  state: "ok" | "bad" | "na";
  title: React.ReactNode;
  detail: React.ReactNode;
  value?: string | null;
}) {
  return (
    <li className="flex items-start gap-3 px-4 py-3">
      {state === "ok" ? (
        <CircleCheck className="mt-0.5 size-4 shrink-0 text-pass-2" />
      ) : state === "bad" ? (
        <OctagonX className="mt-0.5 size-4 shrink-0 text-fail-2" />
      ) : (
        <Minus className="mt-0.5 size-4 shrink-0 text-fg-3" />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-3">
          <span className="text-[13.5px] font-medium text-fg">{title}</span>
          <span
            className={cn(
              "shrink-0 text-[11.5px] font-semibold tracking-[.04em] uppercase",
              state === "ok" ? "text-pass-2" : state === "bad" ? "text-fail-2" : "text-fg-3",
            )}
          >
            {state === "ok" ? "verified" : state === "bad" ? "mismatch" : "n/a"}
          </span>
        </div>
        <div className="mt-0.5 text-[12.5px] leading-snug text-fg-3">{detail}</div>
        {value && <div className="mono mt-1.5 text-[11.5px] break-all text-fg-2">{value}</div>}
      </div>
    </li>
  );
}

/** Record inspector: the record between its neighbours, the four checks, the e-signature and the stored JSON. */
export function RecordSheet({
  seq,
  onClose,
  onNavigate,
  onTamper,
  canTamper,
}: {
  seq: number | null;
  onClose: () => void;
  onNavigate: (seq: number) => void;
  onTamper: (seq: number) => void;
  canTamper: (seq: number) => boolean;
}) {
  const { data, error, isLoading } = useApi<RecordDetail>(seq != null ? `/api/audit-trail/records/${seq}` : null);
  const d = data && data.block.seq === seq ? data : undefined;
  const c = d?.checks;
  const head = c?.next.head;

  return (
    <Sheet
      open={seq != null}
      onOpenChange={(v) => !v && onClose()}
      width={660}
      title={
        <span className="flex items-center gap-2.5">
          Record <span className="mono tnum">#{seq}</span>
          {d && <span className="mono rounded-md bg-tint/[.06] px-2 py-0.5 text-[12.5px] font-medium text-fg-2 ring-1 ring-line-2">{d.block.event}</span>}
        </span>
      }
      description={d ? `${fmtUtc(d.block.ts)} · ${actorText(d.block.actor)}` : "Loading the stored record…"}
      footer={
        d && (
          <div className="flex w-full items-center justify-between gap-2">
            <div className="flex items-center gap-1">
              <Button size="sm" variant="ghost" icon={<ChevronLeft className="size-4" />} disabled={!d.prev} onClick={() => d.prev?.seq != null && onNavigate(d.prev.seq)}>
                {d.prev ? `#${d.prev.seq}` : "Genesis"}
              </Button>
              <Button size="sm" variant="ghost" trailing={<ChevronRight className="size-4" />} disabled={!d.next} onClick={() => d.next?.seq != null && onNavigate(d.next.seq)}>
                {d.next ? `#${d.next.seq}` : "Head"}
              </Button>
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                icon={<Copy className="size-3.5" />}
                onClick={() =>
                  navigator.clipboard
                    ?.writeText(JSON.stringify(d.record, null, 2))
                    .then(() => toast.success(`Record #${d.block.seq} copied`, { description: "Stored JSON on the clipboard." }))
                }
              >
                Copy JSON
              </Button>
              {d.block.seq != null && canTamper(d.block.seq) && (
                <Button size="sm" variant="secondary" icon={<FlaskConical className="size-3.5" />} onClick={() => onTamper(d.block.seq as number)}>
                  Tamper with a copy
                </Button>
              )}
            </div>
          </div>
        )
      }
    >
      {error && !d ? (
        <Callout tone="fail" title="The record could not be loaded">
          {error instanceof Error ? error.message : String(error)}
        </Callout>
      ) : !d || isLoading ? (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-[112px] w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-lg" />
          <Skeleton className="h-64 w-full rounded-lg" />
        </div>
      ) : (
        <div className="space-y-6">
          {/* the record between its neighbours */}
          <div className="bg-dots -mx-1 flex items-center justify-center overflow-hidden rounded-xl bg-canvas/50 px-3 py-4 ring-1 ring-line">
            {d.prev ? (
              <BlockCard b={d.prev} interactive={false} tone={realIssues(d.prev).length ? "bad" : "ok"} className="opacity-70" />
            ) : (
              <div className="flex flex-col justify-center gap-1 rounded-[11px] px-3 ring-1 ring-line ring-inset" style={{ width: 112, height: BLOCK_H }}>
                <span className="label-xs">Genesis</span>
                <span className="mono text-[11px] text-fg-3">0000…0000</span>
              </div>
            )}
            <LinkConnector state={c?.prev.ok ? "ok" : "broken"} label={hex(d.block.prev_hash, 4)} />
            <BlockCard b={d.block} interactive={false} tone={realIssues(d.block).length ? "bad" : "ok"} issues={realIssues(d.block)} selected />
            {d.next ? (
              <>
                <LinkConnector state={c?.next.ok ? "ok" : "broken"} label={hex(d.next.prev_hash, 4)} />
                <BlockCard b={d.next} interactive={false} tone={realIssues(d.next).length ? "bad" : "ok"} className="opacity-70" />
              </>
            ) : (
              <>
                <LinkConnector state="ghost" label={hex(d.block.hash, 4)} />
                <div className="flex flex-col justify-center gap-1 rounded-[11px] border border-dashed border-accent/30 px-3" style={{ width: 120, height: BLOCK_H }}>
                  <span className="label-xs text-accent-2/90">Next record</span>
                  <span className="text-[12px] leading-snug text-fg-3">links here</span>
                </div>
              </>
            )}
          </div>

          <section>
            <h3 className="mb-2 text-[13.5px] font-semibold text-fg">Checks</h3>
            <ul className="divide-y divide-line rounded-lg bg-tint/[.015] ring-1 ring-line">
              <CheckRow
                state={c!.content.ok ? "ok" : "bad"}
                title="Content hash"
                detail="SHA-256 over the canonical JSON of the record (without its hash), recomputed now = the stored hash."
                value={c!.content.recomputed}
              />
              <CheckRow
                state={c!.prev.ok ? "ok" : "bad"}
                title={c!.prev.genesis ? "Link to genesis" : `Link to #${c!.prev.seq}`}
                detail={
                  c!.prev.genesis
                    ? "The first record links to the genesis value: 64 zeros."
                    : `prev_hash equals the stored hash of record #${c!.prev.seq}.`
                }
                value={c!.prev.stored}
              />
              <CheckRow
                state={head ? "na" : c!.next.ok ? "ok" : "bad"}
                title={head ? "Head of the chain" : `Link from #${c!.next.seq}`}
                detail={
                  head
                    ? "No record after this one yet — the next record will store this hash as its prev_hash."
                    : `Record #${c!.next.seq} stores this record's hash as its prev_hash.`
                }
              />
              <CheckRow
                state={!c!.anchor.applies ? "na" : c!.anchor.ok ? "ok" : "bad"}
                title="Anchor"
                detail={
                  c!.anchor.applies
                    ? c!.anchor.ok
                      ? "Its sequence number and hash are also in the separate anchor file — rewriting history would not match."
                      : "The anchor file does not hold this record's sequence number and hash."
                    : `Not an anchored event — only ${c!.anchor.events.join(", ")} records are written to the anchor file.`
                }
              />
            </ul>
          </section>

          {d.esign && (
            <section>
              <h3 className="mb-1 text-[13.5px] font-semibold text-fg">E-signature</h3>
              <p className="mb-2 text-[12.5px] text-fg-3">Simulated e-signature manifest (not Part 11 compliant) — no identity verification or re-authentication.</p>
              <KeyValue
                labelWidth={130}
                className="rounded-lg bg-tint/[.015] px-4 ring-1 ring-line"
                rows={[
                  { label: "Signed by", value: d.esign.signed_by ?? "—" },
                  { label: "Role", value: d.esign.role ?? "—" },
                  { label: "Meaning", value: tidyLedgerText(d.esign.meaning) || "—" },
                  { label: "Signed at", value: <span className="tnum">{fmtUtc(d.esign.signed_at)}</span> },
                  { label: "Method", value: d.esign.method ?? "—" },
                ]}
              />
            </section>
          )}

          <section>
            <h3 className="mb-1 text-[13.5px] font-semibold text-fg">Summary</h3>
            <p className="text-[13.5px] leading-relaxed text-fg-2">{tidyLedgerText(d.summary)}</p>
          </section>

          <section>
            <div className="mb-2 flex items-baseline justify-between">
              <h3 className="text-[13.5px] font-semibold text-fg">Stored record</h3>
              <span className="text-[12px] text-fg-3">
                line {d.position.index + 1} of {d.position.count} in ledger.jsonl
              </span>
            </div>
            <CodeBlock value={d.record} maxHeight={380} />
          </section>
        </div>
      )}
    </Sheet>
  );
}
