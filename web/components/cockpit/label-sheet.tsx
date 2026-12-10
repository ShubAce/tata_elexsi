"use client";

import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { ChevronLeft, ChevronRight, ExternalLink, ScanSearch, Waypoints } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Hash } from "@/components/ui/hash";
import { ImageFrame } from "@/components/ui/image-frame";
import { KeyValue } from "@/components/ui/kv";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Stat, StatStrip } from "@/components/ui/stat";
import { Timeline } from "@/components/ui/timeline";
import { useApi } from "@/lib/api";
import { cn, fmtInt } from "@/lib/utils";
import { eventItems } from "./events";
import { KIND_TONE, KIND_WORD, PACK_WORD, packText, sizeText, verdictKind } from "./format";
import { EASE } from "./motion";
import type { LabelDetail } from "./types";

type View = "artwork" | "proof";

function ViewToggle({ value, onChange, proof }: { value: View; onChange: (v: View) => void; proof: boolean }) {
  const opts: { v: View; label: string; disabled?: boolean }[] = [
    { v: "artwork", label: "Artwork" },
    { v: "proof", label: "Verification proof", disabled: !proof },
  ];
  return (
    <div role="radiogroup" aria-label="Image" className="inline-flex h-8 items-center gap-0.5 rounded-[9px] bg-tint/[.04] p-[3px] ring-1 ring-line">
      {opts.map((o) => (
        <button
          key={o.v}
          type="button"
          role="radio"
          aria-checked={o.v === value}
          disabled={o.disabled}
          onClick={() => onChange(o.v)}
          className={cn(
            "relative h-[26px] cursor-pointer rounded-[7px] px-2.5 text-[12.5px] font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-40",
            o.v === value ? "text-fg" : "text-fg-3 hover:text-fg-2",
          )}
        >
          {o.v === value && (
            <motion.span
              layoutId="cockpit-sheet-view-pill"
              className="absolute inset-0 rounded-[7px] bg-raised shadow-control"
              transition={{ type: "spring", stiffness: 520, damping: 40 }}
            />
          )}
          <span className="relative">{o.label}</span>
        </button>
      ))}
    </div>
  );
}

export function LabelSheet({
  vid,
  order,
  onClose,
  onNavigate,
}: {
  vid: string | null;
  /** variant ids in wall order (prev / next) */
  order: string[];
  onClose: () => void;
  onNavigate: (vid: string) => void;
}) {
  const router = useRouter();
  const { data, error } = useApi<LabelDetail>(vid ? `/api/cockpit/label/${encodeURIComponent(vid)}` : null);
  const d = data && data.variant_id === vid ? data : undefined; // never show the previous label's facts
  const [view, setView] = useState<View>("artwork");
  const [ver, setVer] = useState<string | null>(null);
  useEffect(() => setVer(null), [vid]);

  const idx = vid ? order.indexOf(vid) : -1;
  useEffect(() => {
    if (!vid || idx < 0 || order.length < 2) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t?.closest("input,textarea,select,[contenteditable=true]")) return;
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault();
      onNavigate(order[(idx + (e.key === "ArrowRight" ? 1 : -1) + order.length) % order.length]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [vid, idx, order, onNavigate]);

  const kind = d ? verdictKind(d) : null;
  const v = d ? (d.versions.find((x) => x.version === (ver ?? d.latest)) ?? d.versions[d.versions.length - 1]) : undefined;
  const src = view === "proof" ? (v?.proof ?? v?.preview) : v?.preview;
  const full = view === "proof" ? (v?.proof_full ?? v?.full) : v?.full;
  const rep = d?.report;
  const f = d?.facts;
  const mdr = rep?.mdr_23_2;

  return (
    <Sheet
      open={!!vid}
      onOpenChange={(o) => !o && onClose()}
      width={800}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="mono text-[15px]">{vid}</span>
          {d && kind && <Pill tone={KIND_TONE[kind]}>{KIND_WORD[kind]}</Pill>}
          {d?.latest && <Pill tone="neutral">{d.latest}</Pill>}
        </span>
      }
      description={
        d ? `${d.description ?? sizeText(d.size)} · ${d.market_name} · ${d.pack_name}` : error ? "Could not load this label" : "Loading the label…"
      }
      footer={
        d ? (
          <>
            {d.links.pdf && (
              <a
                href={d.links.pdf}
                target="_blank"
                rel="noreferrer"
                className="mr-auto inline-flex h-9 items-center gap-2 rounded-[9px] px-3 text-[13.5px] font-medium text-fg-2 transition-colors hover:bg-tint/[.05] hover:text-fg"
              >
                <ExternalLink className="size-4" />
                Vector PDF
              </a>
            )}
            <Button variant="secondary" icon={<ScanSearch className="size-4" />} onClick={() => router.push(d.links.inspector)}>
              Check in Inspector
            </Button>
            <Button variant="primary" icon={<Waypoints className="size-4" />} onClick={() => router.push(d.links.knowledge_graph)}>
              Trace in knowledge graph
            </Button>
          </>
        ) : undefined
      }
    >
      {error && !d ? (
        <Callout tone="fail" title="The label could not be loaded">
          {error instanceof Error ? error.message : "The LabelTwin API did not answer."}
        </Callout>
      ) : (
        <div className="space-y-5">
          {/* toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <ViewToggle value={view} onChange={setView} proof={!!v?.proof} />
              {d && d.versions.length > 1 && (
                <div role="radiogroup" aria-label="Label version" className="flex items-center gap-1">
                  {d.versions.map((x) => {
                    const on = x.version === (ver ?? d.latest);
                    return (
                      <button
                        key={x.version}
                        type="button"
                        role="radio"
                        aria-checked={on}
                        onClick={() => setVer(x.version)}
                        title={`${x.version} · ${packText(x.symbol_pack)}${x.verdict ? ` · ${x.verdict}` : ""}`}
                        className={cn(
                          "mono h-7 cursor-pointer rounded-md px-2 text-[12px] ring-1 transition-colors",
                          on ? "bg-accent-soft text-accent-2 ring-accent-line" : "text-fg-3 ring-line-2 hover:text-fg-2",
                        )}
                      >
                        {x.version}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
            {idx >= 0 && order.length > 1 && (
              <div className="flex items-center gap-1">
                <Button
                  size="xs"
                  variant="ghost"
                  aria-label="Previous label"
                  icon={<ChevronLeft className="size-4" />}
                  onClick={() => onNavigate(order[(idx - 1 + order.length) % order.length])}
                />
                <span className="tnum min-w-[54px] text-center text-[12.5px] text-fg-3">
                  {idx + 1} / {order.length}
                </span>
                <Button
                  size="xs"
                  variant="ghost"
                  aria-label="Next label"
                  icon={<ChevronRight className="size-4" />}
                  onClick={() => onNavigate(order[(idx + 1) % order.length])}
                />
              </div>
            )}
          </div>

          {/* the artwork, big */}
          {d && src ? (
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={src}
                initial={{ opacity: 0, scale: 0.985 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, transition: { duration: 0.12 } }}
                transition={{ duration: 0.28, ease: EASE }}
              >
                <ImageFrame
                  src={src}
                  full={full}
                  alt={`${d.variant_id} ${v?.version ?? ""} ${view === "proof" ? "verification proof" : "label artwork"}`}
                  caption={
                    view === "proof"
                      ? "Blind Verify agent: every element it found on the artwork, boxed and checked against the active rule packs"
                      : "Vector PDF with a real text layer · this PNG is rasterised from the same PDF at 300 dpi"
                  }
                />
              </motion.div>
            </AnimatePresence>
          ) : (
            <div className="rounded-xl bg-canvas/60 p-4 ring-1 ring-line">
              <Skeleton className="aspect-[5/3] w-full rounded-[4px]" />
            </div>
          )}

          {/* verdict */}
          {d && rep ? (
            <StatStrip cols={4}>
              <Stat
                label="Verdict (blind)"
                value={kind ? <Pill tone={KIND_TONE[kind]} size="lg">{KIND_WORD[kind]}</Pill> : "–"}
                sub={rep.regulatory_status ?? undefined}
              />
              <Stat label={`Risk score${rep.risk_partial ? " (partial)" : ""}`} value={fmtInt(rep.risk ?? 0)} unit="/ 100" sub="40 critical · 20 major · 5 minor per fail" />
              <Stat
                label="Checks"
                value={fmtInt(rep.counts?.pass ?? 0)}
                unit="pass"
                sub={`${rep.counts?.fail ?? 0} fail · ${rep.counts?.warn ?? 0} warn · ${rep.counts?.na ?? 0} N/A justified`}
              />
              {mdr ? (
                <Stat
                  label="MDR Annex I 23.2"
                  value={`${mdr.applicable_passed}/${mdr.applicable}`}
                  unit="items"
                  sub={`${mdr.not_applicable_justified} N/A with written justification`}
                />
              ) : (
                <Stat label="Found on the artwork" value={fmtInt(rep.symbols)} unit="symbols" sub={`${rep.barcodes} barcode${rep.barcodes === 1 ? "" : "s"} decoded`} />
              )}
            </StatStrip>
          ) : d && !rep ? (
            <Callout tone="neutral" title="Not verified yet">
              No verification report for this version — the Verify agent has not checked it.
            </Callout>
          ) : (
            <Skeleton className="h-[104px] w-full rounded-lg" />
          )}

          {d?.verdict_note && (
            <Callout tone="warn" title="Company-policy note, not a regulatory finding">
              {d.verdict_note}
            </Callout>
          )}

          {rep && rep.findings.length > 0 && (
            <div className="space-y-2">
              <div className="label-xs">Findings</div>
              {rep.findings.map((x) => (
                <div key={x.id} className="rounded-lg border border-line bg-tint/[.02] px-3.5 py-2.5">
                  <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
                    <Pill tone={x.status === "fail" ? "fail" : "warn"} size="sm">
                      {x.status.toUpperCase()}
                    </Pill>
                    <span className="mono text-fg">{x.ref}</span>
                    <span className="text-fg-3">
                      {x.severity} · {x.basis}
                    </span>
                  </div>
                  <p className="mt-1 text-[13px] leading-snug text-fg-2">{x.message}</p>
                </div>
              ))}
            </div>
          )}

          {/* facts */}
          {d && f && (
            <div>
              <div className="label-xs mb-1">Label facts</div>
              <KeyValue
                labelWidth={148}
                rows={[
                  { label: "Product", value: `${d.description ?? "–"} · REF ${d.ref}` },
                  {
                    label: "Label part",
                    value: (
                      <span>
                        <span className="mono text-[12.5px]">{f.part_no}</span>
                        <span className="text-fg-3"> · {PACK_WORD[d.pack] ?? d.pack} · {d.languages.join(", ").toUpperCase()}</span>
                      </span>
                    ),
                  },
                  {
                    label: "Version",
                    value: (
                      <span>
                        {d.latest} <span className="text-fg-3">(latest of {d.versions.map((x) => x.version).join(", ")})</span>
                      </span>
                    ),
                  },
                  { label: "Template", value: <span className="mono text-[12.5px]">{f.template}</span> },
                  { label: "Symbol pack", value: f.symbol_label },
                  {
                    label: "Rule packs",
                    value: (
                      <span className="flex flex-wrap gap-1.5">
                        {Object.entries(f.rule_packs).map(([k, x]) => (
                          <span key={k} className="mono rounded-md bg-tint/[.04] px-1.5 py-0.5 text-[12px] text-fg-2 ring-1 ring-line">
                            {k} {x}
                          </span>
                        ))}
                      </span>
                    ),
                  },
                  {
                    label: "Layout",
                    value: (
                      <span className="tnum">
                        type scale {f.layout_scale?.toFixed(2) ?? "–"} · min. font {f.min_font_pt?.toFixed(1) ?? "–"} pt
                      </span>
                    ),
                  },
                  {
                    label: "Elements",
                    value: (
                      <span className="tnum">
                        {f.elements} in the Label-BOM · {f.traced} / {f.printed} printed traced to a source and a clause
                        {f.not_applicable ? ` · ${f.not_applicable} clauses N/A (justified)` : ""}
                      </span>
                    ),
                  },
                  ...(rep?.lot
                    ? [
                        {
                          label: "Lot",
                          value: (
                            <span>
                              <span className="mono text-[12.5px]">{rep.lot}</span>
                              <span className="text-fg-3"> · {rep.batch_identified_by ?? "job ticket"}</span>
                            </span>
                          ),
                        },
                      ]
                    : []),
                  {
                    label: "Verified",
                    value: (
                      <span>
                        {rep?.evaluated_on ?? d.evaluated_on ?? "–"}
                        <span className="text-fg-3"> · inputs: artwork (PDF text layer + PNG pixels), master data, active rule packs</span>
                      </span>
                    ),
                  },
                  { label: "PDF sha256", value: <Hash value={f.pdf_sha256} n={12} /> },
                ]}
              />
            </div>
          )}

          {/* the label's own ledger history */}
          {d && d.history.length > 0 && (
            <div>
              <div className="mb-3 flex items-baseline justify-between gap-3">
                <div className="label-xs">Ledger history of this label</div>
                <span className="tnum text-[12px] text-fg-3">
                  {d.history_total && d.history_total > d.history.length
                    ? `newest ${d.history.length} of ${d.history_total} records`
                    : `${d.history.length} record${d.history.length === 1 ? "" : "s"}`}
                </span>
              </div>
              <Timeline items={eventItems(d.history, 110)} />
            </div>
          )}
        </div>
      )}
    </Sheet>
  );
}
