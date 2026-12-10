"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, BookOpen, CircleCheck, Cpu, Lock, RotateCw, Sparkles, TriangleExclamationPoint } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Hash } from "@/components/ui/hash";
import { JobProgress } from "@/components/ui/job-progress";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusDot } from "@/components/ui/status-dot";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tip } from "@/components/ui/tooltip";
import { expectedSeconds, modelLabel, PROVIDER_ICON } from "@/components/model/meta";
import { useModelStatus } from "@/components/model/use-model-status";
import { ledgerSummary, packLabel, secText } from "@/lib/text";
import type { JobView } from "@/lib/types";
import { cn, fmtUtc } from "@/lib/utils";
import { GlyphTile } from "./glyph";
import { changeTypeWord, hms, providerWord, sentence } from "./format";
import type { DeltaView, NoticeDetail, NoticeListItem } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
const swap = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.35, ease: EASE } },
  exit: { opacity: 0, y: -6, transition: { duration: 0.18, ease: EASE } },
};

/** Model the analysis runs on (read-only here; the top bar switches it). Same status as the header chip, including
 *  "offline" when the engine stops answering. */
function ModelLine({ provider }: { provider: string }) {
  const { state, status: st } = useModelStatus(provider);
  const Icon = PROVIDER_ICON[provider] ?? Cpu;
  return (
    <Tip
      content={`${st.why ? `${st.why}. ` : ""}The language model is chosen in the top bar. Its JSON is schema-checked and rule-checked; if it fails, the deterministic rules take over and the result says so.`}
    >
      <span className="inline-flex h-7 cursor-help items-center gap-1.5 rounded-full border border-line-2 bg-tint/[.03] px-2.5 text-[12px] text-fg-2">
        <StatusDot tone={st.tone} live={st.live} className="size-1.5" />
        <Icon className="size-3.5 text-fg-3" />
        {modelLabel(provider, state)}
        {provider === "gemini" && <span className="text-fg-3">· cloud</span>}
        {st.word && <span className="text-warn-2">· {st.word}</span>}
      </span>
    </Tip>
  );
}

function Fact({ label, children, hint, wrap }: { label: string; children: React.ReactNode; hint?: React.ReactNode; wrap?: boolean }) {
  return (
    <div className="grid grid-cols-[96px_minmax(0,1fr)] items-baseline gap-3 py-[3px] text-[13px]">
      <dt className="truncate text-fg-3">{label}</dt>
      {/* wrap: a long value (the basis) takes two lines instead of being cut */}
      <dd className={cn("min-w-0 text-fg", wrap ? "line-clamp-2 leading-snug" : "truncate")}>
        {children}
        {hint && <span className="ml-1.5 text-[12px] text-fg-3">{hint}</span>}
      </dd>
    </div>
  );
}

/** "ISO15223-1:2021+A1:2025" -> "2021+A1:2025" (the formatted pack id without its standard) */
const packYear = (pack?: string | null) => (pack ? packLabel(pack).replace("ISO 15223-1:", "") : null);
/** "2021+A1:2025" -> "Amd 1:2025" (the amendment that brings the new glyph) */
const amendment = (pack: string) => {
  const m = pack.match(/\+A(\d+):(\d{4})/);
  return m ? `Amd ${m[1]}:${m[2]}` : pack;
};

/**
 * The validated rule delta, compact enough to sit beside the impact map above the fold: what changes (the engine's own
 * glyphs), when, on which basis, who produced it and which checks it passed.
 */
function DeltaPanel({ d, locked, onReanalyse, busy }: { d: DeltaView; locked: boolean; onReanalyse: () => void; busy: boolean }) {
  const g = d.delta.glyph_change;
  const rc = d.rule_check;
  const rp = rc?.params[0];
  const from = packYear(d.target?.from_pack);
  const to = packYear(d.target?.to_pack);
  return (
    <div className="flex flex-col">
      <div className="flex h-6 items-center justify-between gap-2">
        <div className="label-xs flex items-center gap-1.5">
          <Sparkles className="size-3.5 text-accent-2" />
          Validated rule delta
        </div>
        {locked ? (
          <Tip content="RA has e-signed this delta: it is the basis of CO-0001, so it is frozen. A new analysis would void the signature.">
            <span className="inline-flex cursor-help items-center gap-1 text-[12px] text-fg-3">
              <Lock className="size-3" /> e-signed
            </span>
          </Tip>
        ) : (
          <Button variant="ghost" size="xs" icon={<RotateCw className="size-3" />} onClick={onReanalyse} disabled={busy}>
            Re-analyse
          </Button>
        )}
      </div>

      {g ? (
        <div className="@container mt-2.5 flex items-center gap-2 rounded-lg border border-line bg-tint/[.02] px-3 py-2.5">
          <GlyphTile glyph={d.glyphs?.from ?? { text: g.from, gid: null, url: null }} size="md" />
          <motion.span
            initial={{ scaleX: 0, opacity: 0 }}
            animate={{ scaleX: 1, opacity: 1 }}
            transition={{ delay: 0.25, duration: 0.45, ease: EASE }}
            className="flex origin-left items-center"
            aria-hidden
          >
            <span className="h-px w-5 bg-linear-to-r from-line-3 to-gold" />
            <ArrowRight className="-ml-1 size-4 text-gold-2" />
          </motion.span>
          <motion.div className="shrink-0" initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.45, duration: 0.4, ease: EASE }}>
            <GlyphTile glyph={d.glyphs?.to ?? { text: g.to, gid: null, url: null }} size="md" className="ring-gold-line shadow-glow-gold" />
          </motion.div>
          {/* symbol + amendment, only where the glyph pair leaves room for it (narrow cards show the pair alone) */}
          <div className="ml-auto hidden min-w-0 pl-1 text-right text-[11.5px] leading-[1.45] @min-[312px]:block">
            <div className="truncate text-fg-2">
              <span className="mono text-fg">{d.delta.affected_symbols.join(", ")}</span> · {d.delta.jurisdictions.join(", ")}
            </div>
            {from && to && (
              <div className="truncate text-fg-3" title={`ISO 15223-1:${from} → ISO 15223-1:${to}`}>
                <span className="text-gold-2">{amendment(to)}</span>
              </div>
            )}
          </div>
        </div>
      ) : (
        <blockquote className="mt-2.5 line-clamp-2 border-l-2 border-line-3 pl-3 text-[13px] leading-relaxed text-fg-2" title={d.delta.summary}>
          {d.delta.summary}
        </blockquote>
      )}

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        <Pill tone="navy">{changeTypeWord(d.delta.change_type)}</Pill>
        {d.delta.label_content_impact ? (
          <Pill tone="info">label content changes</Pill>
        ) : (
          d.delta.change_type !== "no_label_impact" && <Pill tone="neutral">no label-content impact</Pill>
        )}
      </div>

      <dl className="mt-2">
        <Fact label="Effective">
          <span className="tnum mono text-[12.5px]">{d.delta.effective_date ?? "–"}</span>
        </Fact>
        {d.delta.transition_end && (
          <Fact label={g ? `${g.from} until` : "Old form until"} hint="to be confirmed by RA">
            <span className="tnum mono text-[12.5px]">{d.delta.transition_end}</span>
          </Fact>
        )}
        <Fact label="Basis" wrap>
          <span className="text-[12.5px] text-fg-2" title={d.delta.instrument}>
            {d.delta.instrument}
          </span>
        </Fact>
      </dl>

      {/* who produced the delta and how far to trust it: provenance pills + the model's own confidence */}
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {d.provenance?.pills.map((p, i) => (
          // a fallback pill can be long ("gemma4:12b (local) not used: ollama unavailable or timed out"): it ellipsises
          <Pill key={i} tone={p.tone} title={p.text} className="max-w-full min-w-0">
            <span className="truncate">{p.text}</span>
          </Pill>
        ))}
        <Pill tone="neutral" dot={false}>
          confidence {d.delta.confidence}
        </Pill>
      </div>
      {d.provenance?.fallback_reason && (
        <p className="mt-1.5 truncate text-[12px] text-fg-3" title={d.provenance.fallback_reason}>
          Fallback: {d.provenance.fallback_reason}
        </p>
      )}
      {rc && (
        <Tip content={sentence(rc.summary)}>
          <div className="mt-2 flex min-w-0 cursor-help items-center gap-2 text-[12px]">
            {rc.consistent ? (
              <CircleCheck className="size-3.5 shrink-0 text-pass-2" />
            ) : (
              <TriangleExclamationPoint className="size-3.5 shrink-0 text-warn-2" />
            )}
            <span className="truncate text-fg-2">
              <b className="font-medium text-fg">{rc.consistent ? "Rule packs agree" : "Rule-pack update needed"}</b>
              {rp ? ` — ${rp.pack} ${rp.version} ${rc.consistent ? "encodes" : `has ${rp.encoded}, notice says`} ${rc.consistent ? rp.encoded : rp.notice}` : ` — ${rc.summary}`}
            </span>
          </div>
        </Tip>
      )}
    </div>
  );
}

/** Notice picker + the notice itself, then (after "Analyse notice") the validated rule delta in its place. */
export function NoticeCard({
  notices,
  nid,
  onPick,
  detail,
  job,
  starting,
  provider,
  onAnalyse,
  busyLabel,
  locked,
}: {
  notices: NoticeListItem[];
  nid: string;
  onPick: (nid: string) => void;
  detail?: NoticeDetail;
  /** the analyse job of THIS notice (running, or finished with an error) */
  job: JobView | null;
  starting: boolean;
  provider: string;
  onAnalyse: () => void;
  busyLabel: string | null;
  /** the delta is e-signed (re-analysis refused) */
  locked: boolean;
}) {
  const [open, setOpen] = useState(false);
  const { state: demo } = useModelStatus(provider);
  const n = detail?.notice;
  const d = detail?.delta ?? null;
  const running = starting || job?.status === "running";
  const failed = job && (job.status === "failed" || job.status === "refused");
  // one rule for every language-task estimate (the model in use, its check latency, a failed check)
  const seconds = expectedSeconds(provider, "notice", demo);
  const state = !detail ? "loading" : running ? "running" : d && !failed ? "delta" : "notice";

  return (
    <section id="rw-notice" className="card relative flex h-full min-w-0 scroll-mt-20 flex-col">
      <div className="px-5 pt-4">
        <Tabs value={nid} onValueChange={onPick}>
          <TabsList variant="pill" className="flex w-full" aria-label="Regulatory notices">
            {notices.map((x) => (
              <TabsTrigger key={x.id} value={x.id} className="min-w-0 flex-1 justify-center gap-1.5 group-data-[variant=pill]/tabs:px-1.5">
                <span
                  aria-hidden
                  className={cn(
                    "size-1.5 rounded-full",
                    x.outcome === "change" ? "bg-gold" : x.analysed ? "bg-accent" : "ring-1 ring-fg-4 ring-inset",
                  )}
                />
                <span className="mono text-[12px] max-xl:text-[11.5px]">{x.id}</span>
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>

      <div className="px-5 pt-3.5">
        {n ? (
          <>
            <div className="flex items-start justify-between gap-3">
              <h2 className="line-clamp-2 text-[15px] leading-snug font-semibold tracking-[-0.01em] text-fg" title={n.headline}>
                {n.headline}
              </h2>
              <button
                type="button"
                onClick={() => setOpen(true)}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 text-[12px] text-accent-2 transition-colors hover:bg-accent-soft"
              >
                <BookOpen className="size-3.5" /> Notice
              </button>
            </div>
            {n.subject && <p className="mt-0.5 text-[13px] text-fg-2">{sentence(n.subject)}</p>}
            {state !== "delta" && (
              <p className="mt-1 truncate text-[12px] text-fg-3" title={n.source ?? ""}>
                Published <span className="tnum">{n.published}</span> · {n.source}
              </p>
            )}
          </>
        ) : (
          <div className="space-y-2">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-3.5 w-1/2" />
            <Skeleton className="h-3 w-2/3" />
          </div>
        )}
      </div>

      <div className="relative flex min-h-0 flex-1 flex-col px-5 pt-3.5 pb-5">
        <AnimatePresence mode="wait" initial={false}>
          {state === "loading" && (
            <motion.div key="loading" {...swap} className="space-y-2.5">
              <Skeleton className="h-24 w-full rounded-lg" />
              <Skeleton className="h-9 w-40" />
            </motion.div>
          )}

          {state === "notice" && n && (
            <motion.div key={`notice-${nid}`} {...swap} className="flex flex-1 flex-col">
              {/* the notice fills the card's spare height (absolute inner, so it never makes the row taller) */}
              <blockquote className="relative min-h-[118px] flex-1 border-l-2 border-line-3">
                <div className="mask-fade-b absolute inset-0 overflow-hidden pl-3.5 text-[13.5px] leading-relaxed text-fg-2">
                  {n.body.split(/\n\n+/).map((para, i) => (
                    <p key={i} className={i ? "mt-2" : undefined}>
                      {para}
                    </p>
                  ))}
                </div>
              </blockquote>
              {failed && job && (
                <div className="mt-3">
                  <JobProgress job={job} title={`Reg-Watch agent · ${nid}`} showRecords={false} />
                </div>
              )}
              <div className="pt-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="accent"
                    size="lg"
                    icon={<Sparkles className="size-4" />}
                    onClick={onAnalyse}
                    disabled={!!busyLabel}
                    data-testid="rw-analyse"
                  >
                    Analyse notice
                  </Button>
                  <ModelLine provider={provider} />
                </div>
                <p className="mt-2.5 text-[12px] leading-snug text-fg-3">
                  {busyLabel
                    ? `Waiting for “${busyLabel}” to finish — one engine writer at a time.`
                    : `About ${seconds < 2 ? "1" : Math.round(seconds)} s. The model drafts the delta; schema and rule checks validate it.`}
                </p>
              </div>
            </motion.div>
          )}

          {state === "running" && (
            <motion.div key="running" {...swap} className="flex flex-1 flex-col gap-3">
              <JobProgress
                job={job ? { ...job, records: job.records.map((r) => ({ ...r, summary: ledgerSummary(r) })) } : job}
                title={`Reg-Watch agent is reading ${nid}`}
                expectedSeconds={seconds + 1}
                showRecords
                maxRecords={3}
              />
              {!job && (
                <div className="rounded-xl border border-accent/30 bg-card px-4 py-3.5 text-[13.5px] text-fg-2">Starting the Reg-Watch agent …</div>
              )}
              <p className="text-[12.5px] leading-relaxed text-fg-3">
                {providerWord(provider)}: the answer must match the delta JSON schema, then pass grounding and consistency rules — otherwise the
                deterministic rules take over and the provenance says so.
              </p>
            </motion.div>
          )}

          {state === "delta" && d && (
            <motion.div key={`delta-${nid}`} {...swap} className="flex flex-1 flex-col">
              <DeltaPanel d={d} locked={locked} onReanalyse={onAnalyse} busy={!!busyLabel || running} />
              {d.record && (
                <p className="mt-auto pt-3 text-[11.5px] text-fg-3">
                  Ledger <span className="mono text-fg-2">#{d.record.seq}</span> · {hms(d.record.ts)} UTC · read by{" "}
                  {/* a fallback is not the "Rules only" menu choice: say what happened, as the pill, toast and audit card do */}
                  {d.provenance?.provider === "rules" && d.provenance?.fallback_reason
                    ? "deterministic rules (fallback)"
                    : providerWord(d.provenance?.provider)}
                  {/* the analysis total (the same number as the toast), not the model call alone */}
                  {d.machine_s != null && <span className="tnum"> · total {secText(d.machine_s)}</span>}
                </p>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <Sheet open={open} onOpenChange={setOpen} title={n ? `${n.id} · ${n.headline}` : "Notice"} description={n?.subject ? sentence(n.subject) : undefined} width={620}>
        {n && (
          <div className="space-y-5">
            <div className="flex flex-wrap gap-1.5">
              <Pill tone="neutral">{n.source}</Pill>
              <Pill tone="neutral" dot={false}>
                published {n.published}
              </Pill>
            </div>
            <div>
              <div className="label-xs mb-1.5">Instrument</div>
              <p className="text-[13.5px] leading-relaxed text-fg">{n.instrument}</p>
            </div>
            <div>
              <div className="label-xs mb-1.5">Notice text</div>
              <div className="space-y-3 rounded-lg border border-line bg-tint/[.02] p-4 text-[13.5px] leading-relaxed text-fg-2">
                {n.body.split(/\n\n+/).map((para, i) => (
                  <p key={i}>{para}</p>
                ))}
              </div>
              {n.note && <p className="mt-2 text-[12px] text-fg-3">{n.note}</p>}
            </div>
            <div className="flex flex-wrap items-center gap-2 text-[12.5px] text-fg-3">
              File <span className="mono text-fg-2">{n.file}</span> · sha256 <Hash value={n.sha256} />
            </div>
            {d?.record && (
              <p className="text-[12.5px] text-fg-3">
                Analysed {fmtUtc(d.record.ts)} · ledger #{d.record.seq}
              </p>
            )}
          </div>
        )}
      </Sheet>
    </section>
  );
}
