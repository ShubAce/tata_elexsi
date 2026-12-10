"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Check, Languages, Lock, Printer, Route, ShieldX, Signature, TriangleExclamationPoint, WandSparkles } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { ESignDialog, type Signer } from "@/components/ui/esign-dialog";
import { Hash } from "@/components/ui/hash";
import { ImageFrame } from "@/components/ui/image-frame";
import { JobProgress } from "@/components/ui/job-progress";
import { Pill, verdictTone } from "@/components/ui/pill";
import { ProvenancePills } from "@/components/ui/provenance";
import { Select } from "@/components/ui/select";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { Tip } from "@/components/ui/tooltip";
import { ApiError, apiPost, refreshAll, useProvider } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { cn, fmtTime, shortHash } from "@/lib/utils";
import { Composer } from "./composer";
import { EASE } from "./decision";
import { useDemoState } from "@/components/shell/studio-context";
import { expectedSeconds } from "./model-chip";
import type { Draft, DraftLanguage, DraftsResponse, Preview } from "./types";

const LANG_ORDER = ["en", "de", "fr", "it", "es", "ja"];
/** the phrase card's reveal (seconds after a draft arrives): paper prints, PENDING stamp lands, translations follow */
const R = { paper: 0, stamp: 0.32, tiles: 0.42, tileStep: 0.06, foot: 0.8 } as const;

/** "phrase X [en] is PENDING RA APPROVAL — only approved phrases can be compiled" -> headline + detail
 *  (records written before 7 Dec 2026 use " - ") */
function previewReason(p: Preview) {
  const r = p.reason ?? "";
  if (p.blocked_by === "layout") return { head: "Does not fit at the minimum type size", detail: r };
  const i = Math.max(r.lastIndexOf(" - "), r.lastIndexOf(" — "));
  if (i > 0) {
    const tail = r.slice(i + 3);
    return { head: tail.charAt(0).toUpperCase() + tail.slice(1), detail: r.slice(0, i) };
  }
  return { head: "Refused", detail: r };
}

/** "MTC-PB-3015_US_BOX" -> "PB-3015 · US · box" */
function variantText(vid: string) {
  const [sku, market, pack] = vid.split("_");
  return market && pack ? `${sku.replace(/^MTC-/, "")} · ${market} · ${pack.toLowerCase()}` : vid;
}

/* ------------------------------------------------------------------------------------------------ approval strip */
function ApprovalStrip({ langs }: { langs: DraftLanguage[] }) {
  const n = langs.filter((l) => l.approved).length;
  return (
    <div className="shrink-0">
      <div className="mb-1.5 flex items-baseline justify-end gap-1.5 text-[12px]">
        <CountUp value={n} className={cn("font-semibold", n === langs.length ? "text-pass-2" : "text-fg")} />
        <span className="text-fg-3">of {langs.length} signed</span>
      </div>
      <div className="flex gap-1">
        {langs.map((l) => (
          <span key={l.lang} className="flex w-8 flex-col items-center gap-1" title={`${l.name}: ${l.status}`}>
            <i className={cn("h-1 w-full rounded-full transition-colors duration-500", l.approved ? "bg-pass" : "bg-tint/[.1]")} />
            <span className={cn("mono text-[10.5px] transition-colors duration-500", l.approved ? "text-pass-2" : "text-fg-3")}>{l.lang.toUpperCase()}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ phrase card */
function PaperSource({ en, hazard, onSign, busy, play }: { en: DraftLanguage; hazard: string; onSign: () => void; busy: boolean; play: boolean }) {
  return (
    <div className="rounded-xl bg-well p-3 ring-1 ring-line bg-dots">
      <motion.div
        initial={play ? { opacity: 0, y: 8, scale: 0.985 } : false}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.45, ease: EASE, delay: R.paper }}
        className="relative overflow-hidden rounded-[5px] bg-paper px-5 py-3.5 text-midnight-900 shadow-artwork"
      >
        <div className="flex items-center gap-3 pr-32">
          <TriangleExclamationPoint className="size-7 shrink-0" strokeWidth={2.1} />
          <p lang="en" className="text-[19px] leading-tight font-bold tracking-[-0.01em]">
            {en.text}
          </p>
        </div>
        <div className="mt-1.5 line-clamp-2 pr-32 pl-10 text-[11.5px] leading-snug font-medium text-midnight-700" title={hazard}>
          Hazard · {hazard}
        </div>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={en.approved ? "ok" : "pending"}
            initial={play || en.approved ? { opacity: 0, scale: 1.25, rotate: -9 } : false}
            animate={{ opacity: 1, scale: 1, rotate: -5 }}
            exit={{ opacity: 0, scale: 0.9 }}
            transition={{ type: "spring", stiffness: 420, damping: 22, delay: play ? R.stamp : 0 }}
            className={cn(
              "absolute top-1/2 right-5 -translate-y-1/2 rounded-[5px] border-2 px-2.5 py-1 text-center text-[11px] leading-tight font-extrabold tracking-[.1em] uppercase",
              en.approved ? "border-azure-700 text-azure-700" : "border-gold-700 text-gold-700",
            )}
          >
            {en.approved ? (
              <>
                RA approved
                <span className="mono block text-[9.5px] font-semibold tracking-normal normal-case">sha256 {shortHash(en.sha256, 6)}</span>
              </>
            ) : (
              <>
                Pending
                <span className="block text-[9.5px] tracking-[.08em]">RA approval</span>
              </>
            )}
          </motion.span>
        </AnimatePresence>
      </motion.div>
      <div className="mt-2.5 flex items-center justify-between gap-3 px-1">
        <span className="text-[12px] text-fg-3">
          {en.approved ? "Regulatory Affairs signed this exact text — an edit would void the approval." : "RA must approve the English wording before any translation can be signed."}
        </span>
        {!en.approved && (
          <Button size="sm" variant="secondary" icon={<Signature className="size-3.5" />} onClick={onSign} disabled={busy} className="shrink-0">
            RA: approve source
          </Button>
        )}
      </div>
    </div>
  );
}

function LangTile({ l, canSign, onSign, busy }: { l: DraftLanguage; canSign: boolean; onSign: () => void; busy: boolean }) {
  return (
    <div
      className={cn(
        "flex h-full min-w-0 flex-col rounded-lg border px-3 py-2.5 transition-colors duration-500",
        l.approved ? "border-pass/35 bg-pass-soft/40" : "border-line bg-canvas/40 light:bg-panel",
      )}
    >
      <div className="flex items-center gap-1.5">
        <span className="mono rounded-[5px] bg-tint/[.06] px-1.5 text-[11px] leading-[18px] font-semibold text-fg ring-1 ring-line-2">{l.lang.toUpperCase()}</span>
        <span className="truncate text-[12px] text-fg-3">{l.name}</span>
      </div>
      <p lang={l.lang} className="mt-2 flex-1 text-[13.5px] leading-snug text-fg">
        {l.text}
      </p>
      <div className="mt-2.5 flex min-h-7 items-center justify-between gap-1.5">
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={l.approved ? "a" : "p"} initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.22, ease: EASE }}>
            {l.approved ? (
              <Pill size="sm" tone="pass" icon={<Check strokeWidth={3} />} title={`linguist · sha256 ${shortHash(l.sha256, 5)}`}>
                APPROVED
              </Pill>
            ) : (
              <Pill size="sm" tone="warn">
                PENDING
              </Pill>
            )}
          </motion.span>
        </AnimatePresence>
        {!l.approved &&
          (canSign ? (
            <Button size="xs" variant="outline" icon={<Signature className="size-3" />} onClick={onSign} disabled={busy} className="h-6 px-2">
              Sign
            </Button>
          ) : (
            <Tip content="Signable after Regulatory Affairs approves the English source">
              <span className="inline-flex size-6 items-center justify-center rounded-md text-fg-3 ring-1 ring-line" aria-label="Signable after RA approves the source">
                <Lock className="size-3" />
              </span>
            </Tip>
          ))}
      </div>
    </div>
  );
}

function PhraseCard({
  d,
  drafts,
  onPick,
  onSign,
  busy,
  fresh,
}: {
  d: Draft;
  drafts: Draft[];
  onPick: (pid: string) => void;
  onSign: (langs: string[]) => void;
  busy: boolean;
  fresh: boolean;
}) {
  const reduce = useReducedMotion();
  const play = fresh && !reduce;
  const langs = [...d.languages].sort((a, b) => LANG_ORDER.indexOf(a.lang) - LANG_ORDER.indexOf(b.lang));
  const en = langs[0];
  const tr = langs.slice(1);
  return (
    <div className="space-y-3.5">
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <span className="mono text-[13px] font-medium text-accent-2">{d.phrase_id}</span>
            <span className="text-[12px] text-fg-3">
              v{d.version} · {d.category} · drafted {fmtTime(d.drafted_at)}
            </span>
          </div>
          <h3 className="mt-1 text-[16px] font-semibold tracking-[-0.01em] text-fg">{d.title}</h3>
        </div>
        <div className="flex items-end gap-4">
          {drafts.length > 1 && (
            <Select
              value={d.phrase_id}
              onChange={onPick}
              options={drafts.map((x) => ({ value: x.phrase_id, label: x.phrase_id }))}
              className="w-72"
            />
          )}
          <ApprovalStrip langs={langs} />
        </div>
      </header>

      <PaperSource en={en} hazard={d.hazard} onSign={() => onSign(["en"])} busy={busy} play={play} />

      <Stagger key={`${d.phrase_id}-${play}`} className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 2xl:grid-cols-5" step={play ? R.tileStep : 0} delay={play ? R.tiles : 0}>
        {tr.map((l) => (
          <StaggerItem key={l.lang} className="min-w-0">
            <LangTile l={l} canSign={d.source_approved} busy={busy} onSign={() => onSign([l.lang])} />
          </StaggerItem>
        ))}
      </Stagger>

      <motion.footer
        initial={play ? { opacity: 0 } : false}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.35, delay: play ? R.foot : 0 }}
        className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-line pt-3"
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <ProvenancePills prov={d.provenance} />
          {d.draft_rule_errors.map((e) => (
            <Pill key={e} tone="warn">
              {e}
            </Pill>
          ))}
        </div>
        <span className="flex items-center gap-2 text-[12px] text-fg-3">
          ledger <Hash value={d.drafted_hash} n={6} />
        </span>
      </motion.footer>
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ release path */
function PathStep({ n, state, title, children, last }: { n: number; state: "done" | "now" | "todo"; title: React.ReactNode; children?: React.ReactNode; last?: boolean }) {
  return (
    <li className="relative flex gap-3.5 pb-5 last:pb-0">
      {!last && <span aria-hidden className={cn("absolute top-7 bottom-1 left-[13px] w-px transition-colors duration-500", state === "done" ? "bg-accent/45" : "bg-line-2")} />}
      <span
        className={cn(
          "relative z-[1] grid size-[27px] shrink-0 place-items-center rounded-full text-[12px] font-semibold ring-1 transition-colors duration-300",
          state === "done" && "bg-accent-soft text-accent-2 ring-accent/50",
          state === "now" && "bg-accent-soft text-fg ring-accent/70 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-accent)_12%,transparent)]",
          state === "todo" && "bg-card text-fg-4 ring-line-2",
        )}
      >
        {state === "done" ? <Check className="size-3.5" strokeWidth={3} /> : n}
      </span>
      <div className="min-w-0 flex-1 pt-[3px]">
        <div className={cn("text-[13.5px] font-medium", state === "todo" ? "text-fg-2" : "text-fg")}>{title}</div>
        {children}
      </div>
    </li>
  );
}

function PreviewInline({ p, job }: { p: Preview | null; job: JobView | null }) {
  if (job?.status === "running")
    return <JobProgress job={job} showRecords={false} expectedSeconds={2} title={job.label.replace(/^Design agent · /, "Compiling ")} className="rounded-lg" />;
  if (!p) return null;
  return (
    <AnimatePresence mode="wait">
      {!p.compiled ? (
        <motion.div
          key={`r-${p.variant_id}-${p.seq}`}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.35, ease: EASE }}
          className="rounded-lg border border-line-2 bg-tint/[.02] px-3.5 py-3"
        >
          <div className="flex items-center gap-2">
            <span className="grid size-6 place-items-center rounded-md bg-fail-soft text-fail-2 ring-1 ring-fail/35">
              <ShieldX className="size-3.5" />
            </span>
            <span className="text-[12px] font-semibold tracking-[.07em] text-fail-2 uppercase">Refused</span>
            <span className="text-[11.5px] text-fg-3" title={p.variant_id}>
              {variantText(p.variant_id)}
            </span>
            <span className="mono tnum ml-auto text-[11.5px] text-fg-3">{fmtTime(p.ts)}</span>
          </div>
          <div className="mt-2 text-[14px] leading-snug font-medium text-fg">{previewReason(p).head}</div>
          <div className="mt-1 line-clamp-3 text-[12.5px] leading-snug text-fg-3" title={p.reason ?? undefined}>
            {previewReason(p).detail}
          </div>
        </motion.div>
      ) : (
        <motion.div
          key={`c-${p.variant_id}-${p.seq}`}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.35, ease: EASE }}
          className="rounded-lg border border-line-2 bg-tint/[.02] p-3"
        >
          <div className="mb-2.5">
            <div className="flex items-center gap-2">
              <Pill size="sm" tone={verdictTone(p.verdict)}>
                {p.verdict ?? "compiled"}
              </Pill>
              <span className="text-[11.5px] text-fg-2" title={p.variant_id}>
                {variantText(p.variant_id)}
              </span>
              <span className="mono tnum ml-auto shrink-0 text-[11.5px] text-fg-3">{fmtTime(p.ts)}</span>
            </div>
            <div className="mt-1 truncate text-[12px] text-fg-3">
              Verified blind
              {/* the job result carries the smallest type size; a preview rebuilt from the ledger does not */}
              {p.min_font_pt ? (
                <>
                  {" "}
                  · min. type <span className="tnum text-fg-2">{p.min_font_pt.toFixed(1)} pt</span>
                </>
              ) : null}
            </div>
          </div>
          <ImageFrame src={p.png_url} full={p.png_full} alt={`Preview ${p.variant_id} with the new warning`} />
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function ReleasePath({
  d,
  previews,
  previewJob,
  launching,
  onSign,
  onPreview,
  busy,
}: {
  d: Draft | null;
  previews: { label: string; variant_id: string }[];
  previewJob: JobView | null;
  launching?: boolean;
  onSign: (langs: string[]) => void;
  onPreview: (pid: string, variant: string) => void;
  busy: boolean;
}) {
  const [clicked, setClicked] = useState<string | null>(null);
  const en = d?.languages.find((l) => l.lang === "en");
  const tr = d?.languages.filter((l) => l.lang !== "en") ?? [];
  const pendingTr = tr.filter((l) => !l.approved).map((l) => l.lang);
  const trDone = tr.length - pendingTr.length;
  const latest = d ? ([...d.previews].sort((a, b) => (b.seq ?? 0) - (a.seq ?? 0))[0] ?? null) : null;
  const pj = previewJob && d && previewJob.label.includes(d.phrase_id) ? previewJob : null;
  return (
    <Card title="Release path" description="The model drafts; people decide what prints" icon={<Route />} className="flex h-full flex-col" bodyClassName="flex flex-1 flex-col">
      <ol>
        <PathStep n={1} state={!d ? "todo" : en?.approved ? "done" : "now"} title="RA e-signs the English source">
          <p className="mt-0.5 text-[12.5px] leading-snug text-fg-3">{en?.approved ? "Approved · bound to the text's sha256" : "The approval is bound to the exact wording."}</p>
        </PathStep>
        <PathStep n={2} state={!d || !en?.approved ? "todo" : pendingTr.length ? "now" : "done"} title={`Linguists e-sign ${tr.length || 5} translations`}>
          <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
            <span className="tnum text-[12.5px] text-fg-3">
              {trDone} of {tr.length || 5} signed · Translation QA runs first
            </span>
            {d && en?.approved && pendingTr.length > 0 && (
              <Button size="xs" variant="outline" icon={<Signature className="size-3" />} onClick={() => onSign(pendingTr)} disabled={busy}>
                Sign {pendingTr.length === 1 ? pendingTr[0].toUpperCase() : `all ${pendingTr.length}`}
              </Button>
            )}
          </div>
        </PathStep>
        <PathStep n={3} state={!d ? "todo" : d.fully_approved ? "now" : "todo"} title="Compile a box-label preview" last>
          <p className="mt-0.5 text-[12.5px] leading-snug text-fg-3">Only approved phrases compile; text never overflows the template.</p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {previews.map((p) => (
              <Button
                key={p.variant_id}
                size="sm"
                variant="secondary"
                icon={<Printer className="size-3.5" />}
                disabled={!d || busy}
                loading={(!!launching && clicked === p.variant_id) || (!!pj && pj.status === "running" && pj.label.includes(p.label))}
                onClick={() => {
                  if (!d) return;
                  setClicked(p.variant_id);
                  onPreview(d.phrase_id, p.variant_id);
                }}
              >
                {p.label}
              </Button>
            ))}
          </div>
        </PathStep>
      </ol>
      <div className="mt-5 flex-1 empty:hidden">{d && <PreviewInline p={latest} job={pj} />}</div>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ previews gallery */
function PreviewGallery({ d }: { d: Draft }) {
  if (!d.previews.length) return null;
  return (
    <Card title="Box-label previews" description={`Compiled with ${d.phrase_id} · latest attempt per variant, rebuilt from the ledger`} icon={<Printer />}>
      <Stagger inView className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3" step={0.07}>
        {d.previews.map((p) => (
          <StaggerItem key={p.variant_id} className="min-w-0">
            {p.compiled ? (
              <ImageFrame
                src={p.png_url}
                full={p.png_full}
                alt={`Preview ${p.variant_id} with ${d.phrase_id}`}
                caption={
                  <span className="flex items-center justify-center gap-2">
                    <span className="mono">{p.variant_id}</span>
                    <Pill size="sm" tone={verdictTone(p.verdict)}>
                      {p.verdict}
                    </Pill>
                  </span>
                }
              />
            ) : (
              <div className="flex h-full min-h-48 flex-col justify-center rounded-xl border border-dashed border-line-2 bg-canvas/40 px-5 py-6 light:bg-panel">
                <div className="flex items-center gap-2">
                  <ShieldX className="size-4 text-fail-2" />
                  <span className="text-[12px] font-semibold tracking-[.07em] text-fail-2 uppercase">Refused</span>
                  <span className="mono text-[12px] text-fg-2">{p.variant_id}</span>
                </div>
                <div className="mt-2 text-[14px] font-medium text-fg">{previewReason(p).head}</div>
                <p className="mt-1 text-[12.5px] leading-relaxed text-fg-3">{previewReason(p).detail}</p>
              </div>
            )}
          </StaggerItem>
        ))}
      </Stagger>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ empty / drafting */
/** a placeholder text line: static when idle, shimmering while the Author agent writes */
function Bar({ w, live, delay = 0, className }: { w: string; live: boolean; delay?: number; className?: string }) {
  return (
    <i
      aria-hidden
      className={cn("block h-2 rounded-full", live ? "skeleton" : "bg-tint/[.07]", className)}
      style={{ width: w, animationDelay: live ? `${delay}ms` : undefined }}
    />
  );
}

/**
 * The phrase card before a draft exists, in the same slots as the real one (paper well, PENDING stamp, five tiles),
 * so the draft prints into place instead of pushing the layout around. ``live`` = the Author agent is drafting.
 */
function GhostPhrase({ langs, live }: { langs: { lang: string; name: string }[]; live: boolean }) {
  const tr = langs.filter((l) => l.lang !== "en");
  return (
    <div className="space-y-3.5" aria-label={live ? "Drafting the warning" : "No warning drafted yet"}>
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-[12px] text-fg-3">
            <Languages className="size-3.5 text-accent-2" />
            Author agent · English source + {tr.length} translations
          </div>
          <h3 className="mt-1 text-[16px] font-semibold tracking-[-0.01em] text-fg">{live ? "Drafting the warning…" : "No warning drafted yet"}</h3>
        </div>
        <div className="shrink-0">
          <div className="mb-1.5 text-right text-[12px] text-fg-3">
            <span className="tnum font-semibold text-fg-2">0</span> of {langs.length} signed
          </div>
          <div className="flex gap-1">
            {langs.map((l) => (
              <span key={l.lang} className="flex w-8 flex-col items-center gap-1">
                <i className="h-1 w-full rounded-full bg-tint/[.1]" />
                <span className="mono text-[10.5px] text-fg-3">{l.lang.toUpperCase()}</span>
              </span>
            ))}
          </div>
        </div>
      </header>

      <div className="rounded-xl bg-well p-3 ring-1 ring-line bg-dots">
        <div className="relative flex min-h-[78px] items-center gap-3 rounded-[5px] border border-dashed border-line-3 px-5 py-3.5 pr-36">
          <TriangleExclamationPoint className="size-7 shrink-0 text-fg-4" strokeWidth={2.1} />
          <div className="min-w-0 flex-1 space-y-2.5">
            <Bar w="72%" live={live} className="h-2.5" />
            <Bar w="44%" live={live} delay={120} />
          </div>
          <span className="absolute top-1/2 right-5 -translate-y-1/2 -rotate-[5deg] rounded-[5px] border-2 border-dashed border-line-3 px-2.5 py-1 text-center text-[11px] leading-tight font-extrabold tracking-[.1em] text-fg-4 uppercase">
            Pending
            <span className="block text-[9.5px] tracking-[.08em]">RA approval</span>
          </span>
        </div>
        <div className="mt-2.5 px-1 text-[12px] text-fg-3">The English source prints here. Regulatory Affairs approves it before any translation can be signed.</div>
      </div>

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 2xl:grid-cols-5">
        {tr.map((l, i) => (
          <div key={l.lang} className="flex min-h-[120px] min-w-0 flex-col rounded-lg border border-dashed border-line-2 px-3 py-2.5">
            <div className="flex items-center gap-1.5">
              <span className="mono rounded-[5px] bg-tint/[.05] px-1.5 text-[11px] leading-[18px] font-semibold text-fg-2 ring-1 ring-line">{l.lang.toUpperCase()}</span>
              <span className="truncate text-[12px] text-fg-3">{l.name}</span>
            </div>
            <div className="mt-3 space-y-2">
              <Bar w="86%" live={live} delay={i * 90} />
              <Bar w="58%" live={live} delay={i * 90 + 50} />
            </div>
            <div className="mt-auto pt-3 text-[11.5px] text-fg-3">linguist sign-off</div>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ panel */
export function GenAIPanel({
  data,
  draftJob,
  previewJob,
  draftLaunching,
  previewLaunching,
  busy,
  pid,
  setPid,
  freshPid,
  onDraft,
  onPreview,
}: {
  data: DraftsResponse;
  draftJob: JobView | null;
  previewJob: JobView | null;
  /** "Draft warning" / a preview was requested; the job has not reported yet */
  draftLaunching?: boolean;
  previewLaunching?: boolean;
  /** a job that writes engine state is running */
  busy: boolean;
  pid: string | null;
  setPid: (pid: string) => void;
  /** phrase drafted in this session (choreographed reveal) */
  freshPid: string | null;
  onDraft: (request: string) => void;
  onPreview: (pid: string, variant: string) => void;
}) {
  const { provider } = useProvider();
  const { data: demo } = useDemoState();
  const [request, setRequest] = useState(data.default_request);
  const [signing, setSigning] = useState<string[] | null>(null);
  const d = data.drafts.find((x) => x.phrase_id === pid) ?? data.drafts[0] ?? null;
  const drafting = draftJob?.status === "running";
  const draftFailed = draftJob && draftJob.status !== "running" && draftJob.status !== "done";

  const signers: Signer[] = !signing
    ? []
    : signing[0] === "en"
      ? [{ role: "Regulatory Affairs", name: "RA reviewer (simulated)" }]
      : signing.map((lg) => ({ role: `Linguist · ${d?.languages.find((l) => l.lang === lg)?.name ?? lg}`, name: `Linguist ${lg.toUpperCase()} (simulated)` }));

  const sign = async () => {
    if (!d || !signing) return;
    try {
      for (const lg of signing) await apiPost(`/api/prompt/drafts/${d.phrase_id}/approve`, { lang: lg });
      toast.success(signing[0] === "en" ? "English source approved" : `${signing.length === 1 ? "Translation" : `${signing.length} translations`} approved`, {
        description: `${d.phrase_id} · simulated e-signature chained into the ledger`,
      });
    } catch (e) {
      refreshAll();
      throw new Error(e instanceof ApiError ? e.message : String(e));
    }
    refreshAll();
  };

  return (
    <div className="space-y-4">
      <Stagger className="grid grid-cols-12 items-stretch gap-4" step={0.07}>
        <StaggerItem className="col-span-12 xl:col-span-8">
          <Card variant="lit" className="h-full" bodyClassName="space-y-4">
            <div>
              <div className="mb-2 flex items-baseline justify-between gap-3">
                <label htmlFor="draft-request" className="text-[13px] font-medium text-fg-2">
                  Ask the Author agent for a new warning
                </label>
                <span className="text-[12px] text-fg-3">EN + DE · FR · IT · ES · JA</span>
              </div>
              <Composer
                id="draft-request"
                label="Warning request"
                value={request}
                onChange={setRequest}
                onSubmit={() => onDraft(request)}
                busy={drafting || draftLaunching}
                rows={1}
                submitLabel="Draft warning"
                submitIcon={<WandSparkles className="size-4" />}
                hint={<span title="Schema, style, grounding and duplicate checks run on every draft">Draft checks: schema, style, grounding, duplicates</span>}
                maxLength={400}
              />
            </div>

            <AnimatePresence mode="wait" initial={false}>
              {d && !drafting && !draftFailed ? (
                <motion.div key={d.phrase_id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
                  <PhraseCard d={d} drafts={data.drafts} onPick={setPid} onSign={setSigning} busy={busy} fresh={freshPid === d.phrase_id} />
                </motion.div>
              ) : (
                <motion.div key="ghost" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} className="space-y-4">
                  <AnimatePresence initial={false}>
                    {(drafting || draftFailed) && (
                      <motion.div key="job" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.28, ease: EASE }} className="overflow-hidden">
                        <JobProgress job={draftJob} title="Author agent · drafting the warning in six languages" expectedSeconds={expectedSeconds(provider, "draft", demo)} maxRecords={3} />
                      </motion.div>
                    )}
                  </AnimatePresence>
                  <GhostPhrase langs={data.languages} live={drafting} />
                </motion.div>
              )}
            </AnimatePresence>
          </Card>
        </StaggerItem>

        <StaggerItem className="col-span-12 xl:col-span-4">
          <ReleasePath
            d={drafting ? null : d}
            previews={data.previews}
            previewJob={previewJob}
            launching={previewLaunching}
            onSign={setSigning}
            onPreview={onPreview}
            busy={busy}
          />
        </StaggerItem>
      </Stagger>

      {d && !drafting && <PreviewGallery d={d} />}

      <ESignDialog
        open={!!signing}
        onOpenChange={(v) => !v && setSigning(null)}
        title={signing?.[0] === "en" ? "Approve the English source" : signing && signing.length > 1 ? `Approve ${signing.length} translations` : "Approve the translation"}
        meaning={
          signing?.[0] === "en"
            ? `Approve the English text of ${d?.phrase_id} as label content. The approval is bound to its sha256; any later edit voids it.`
            : `Approve the ${signing?.map((lg) => lg.toUpperCase()).join(", ")} translation${signing && signing.length > 1 ? "s" : ""} of ${d?.phrase_id}. Translation QA runs first; an error refuses the signature.`
        }
        signers={signers}
        onSign={sign}
        confirmLabel={signing && signing.length > 1 ? `Sign ${signing.length} translations` : "Sign & approve"}
      >
        {d && signing && (
          <ul className="space-y-1.5">
            {signing.map((lg) => {
              const l = d.languages.find((x) => x.lang === lg);
              return (
                <li key={lg} className="flex gap-3 rounded-lg border border-line bg-canvas/50 px-3 py-2 text-[13px] light:bg-panel">
                  <span className="mono mt-px text-[11px] font-semibold text-fg-2">{lg.toUpperCase()}</span>
                  <span lang={lg} className="text-fg">
                    {l?.text}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </ESignDialog>
    </div>
  );
}
