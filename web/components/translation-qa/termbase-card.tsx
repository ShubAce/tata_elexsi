"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, BookA, Check, CircleCheck, Minus } from "lucide-react";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { Pill } from "@/components/ui/pill";
import { cn } from "@/lib/utils";
import { EASE } from "./choreo";
import { LangCode, Segments, plural } from "./segments";
import type { QaView, Segment, TermState } from "./types";

/**
 * Termbase card. With findings: the non-approved variant struck through -> the approved term, in the returned
 * sentence and with the suggestion applied (re-checked by the rules). Without findings: which approved terms the
 * job uses, per language.
 */
export function TermbaseCard({
  view,
  className,
  onOpenPair,
  onOpenTermbase,
}: {
  view: QaView;
  className?: string;
  onOpenPair: (phrase: string, lang: string, finding?: string) => void;
  onOpenTermbase: () => void;
}) {
  const items = view.termbase_findings;
  const [sel, setSel] = useState(0);
  const t = items[Math.min(sel, items.length - 1)];
  const openTb = (
    <Button variant="ghost" size="xs" onClick={onOpenTermbase}>
      Open termbase
    </Button>
  );

  if (!t) return <TermUsageCard view={view} className={className} action={openTb} />;

  const lang = view.languages.find((l) => l.code === t.lang);
  return (
    <Card
      className={className}
      icon={<BookA />}
      title="Termbase inconsistency"
      description={`${plural(items.length, "non-approved term")} in this job · the termbase proposes the approved wording`}
      actions={
        items.length > 1 ? (
          <div role="tablist" aria-label="Termbase findings" className="inline-flex gap-1 rounded-[9px] bg-tint/[.04] p-1 ring-1 ring-line">
            {items.map((x, i) => (
              <button
                key={x.finding_id}
                role="tab"
                aria-selected={i === sel}
                onClick={() => setSel(i)}
                className={cn(
                  "relative flex h-6 cursor-pointer items-center gap-1.5 rounded-[6px] px-2 text-[12px] font-medium transition-colors active:scale-[.97]",
                  i === sel ? "text-fg" : "text-fg-3 hover:text-fg-2",
                )}
              >
                {i === sel && (
                  <motion.span
                    layoutId={`tb-seg-${view.key}`}
                    className="absolute inset-0 rounded-[6px] bg-raised shadow-control"
                    transition={{ type: "spring", stiffness: 500, damping: 40 }}
                  />
                )}
                <span className="relative mono text-[11px]">{x.finding_id}</span>
                <span className="relative">{x.lang.toUpperCase()}</span>
              </button>
            ))}
          </div>
        ) : (
          openTb
        )
      }
    >
      <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={t.finding_id}
        initial={{ opacity: 0, x: 10 }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0, x: -10 }}
        transition={{ duration: 0.2, ease: EASE }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-[12.5px] text-fg-3">
          <span>
            <span className="mono text-fg-2">{t.term_id}</span> · {t.concept}
          </span>
          <span>
            <span className="mono text-fg-2">{t.phrase_id}</span> · {lang?.name ?? t.lang}
          </span>
        </div>

        {/* the signature line of this card: non-approved -> approved */}
        <div className="mt-3 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-4 rounded-xl border border-line bg-canvas/50 px-5 py-4">
          <div className="min-w-0">
            <div className="label-xs">Returned · not approved</div>
            <div className="mt-1.5 truncate text-[22px] leading-tight font-semibold tracking-[-0.01em] text-fail-2">
              <del className="decoration-fail-2/80 decoration-2">{t.non_approved ?? "—"}</del>
            </div>
          </div>
          <span className="grid size-8 place-items-center rounded-full bg-tint/[.04] text-fg-2 ring-1 ring-line-2">
            <ArrowRight className="size-4" />
          </span>
          <div className="min-w-0">
            <div className="label-xs">Approved term · {t.term_id}</div>
            <div className="mt-1.5 flex min-w-0 items-center gap-2 text-[22px] leading-tight font-semibold tracking-[-0.01em] text-fg">
              <span className="truncate">{t.approved ?? "—"}</span>
              <CircleCheck className="size-5 shrink-0 text-pass-2" />
            </div>
          </div>
        </div>

        <dl className="mt-4 space-y-2.5 text-[13.5px]">
          <div className="grid grid-cols-[92px_minmax(0,1fr)] gap-3">
            <dt className="pt-px text-fg-3">Returned</dt>
            <dd className="min-w-0 leading-relaxed text-fg-2">
              <Segments segments={t.segments} inserts={false} />
            </dd>
          </div>
          {t.fixed && (
            <div className="grid grid-cols-[92px_minmax(0,1fr)] gap-3">
              <dt className="pt-px text-fg-3">Suggested</dt>
              <dd className="min-w-0 leading-relaxed text-fg">
                <Segments segments={t.fixed.segments} />
                <Pill tone={t.fixed.recheck === "pass" ? "pass" : "warn"} size="sm" className="ml-2 align-[1px]">
                  rules {t.fixed.recheck === "pass" ? "pass" : t.fixed.recheck}
                </Pill>
              </dd>
            </div>
          )}
          <div className="grid grid-cols-[92px_minmax(0,1fr)] gap-3">
            <dt className="pt-1 text-fg-3">Approved</dt>
            <dd className="flex min-w-0 flex-wrap gap-1.5">
              {t.approved_all.map((a) => (
                <span
                  key={a.code}
                  className={cn(
                    "inline-flex h-6 items-center gap-1.5 rounded-md px-1.5 text-[12px] ring-1 ring-inset",
                    a.code === t.lang ? "bg-accent-soft text-fg ring-accent-line" : "bg-tint/[.03] text-fg-2 ring-line",
                  )}
                >
                  <span className="mono text-[10.5px] font-semibold text-fg-3">{a.code.toUpperCase()}</span>
                  {a.term}
                </span>
              ))}
            </dd>
          </div>
        </dl>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3.5">
          <p className="text-[12.5px] leading-snug text-fg-3">
            {lang?.name ?? t.lang} cannot be signed until this is fixed. The rules decide; a language model may only explain.
          </p>
          <Button variant="outline" size="xs" trailing={<ArrowRight className="size-3.5" />} onClick={() => onOpenPair(t.phrase_id, t.lang, t.finding_id)}>
            Open pair
          </Button>
        </div>
      </motion.div>
      </AnimatePresence>
    </Card>
  );
}

const STATE: Record<TermState, { label: string; short: string; cls: string; Icon: React.ElementType }> = {
  ok: { label: "approved term used", short: "approved", cls: "text-pass-2", Icon: Check },
  issue: { label: "termbase finding", short: "finding", cls: "text-fail-2", Icon: Minus },
  missing: { label: "no translation", short: "not delivered", cls: "text-fg-3", Icon: Minus },
  unchecked: { label: "not checked (untranslated)", short: "not checked", cls: "text-fg-3", Icon: Minus },
};

/** The first occurrence of ``term`` in the plain-text segments, marked as approved wording (kind "fix"). */
function markTerm(segs: Segment[], term?: string): Segment[] {
  if (!term) return segs;
  const t = term.toLocaleLowerCase();
  let done = false;
  return segs.flatMap((s): Segment[] => {
    if (done || s.kind !== "text") return [s];
    const i = s.text.toLocaleLowerCase().indexOf(t);
    if (i < 0) return [s];
    done = true;
    return [
      ...(i > 0 ? [{ text: s.text.slice(0, i), kind: "text" as const }] : []),
      { text: s.text.slice(i, i + term.length), kind: "fix" as const },
      ...(i + term.length < s.text.length ? [{ text: s.text.slice(i + term.length), kind: "text" as const }] : []),
    ];
  });
}

/**
 * PASS state: each termbase term of the source with the sentence every language delivered, the approved wording
 * marked in place - the termbase visibly at work, not a list of chips.
 */
function TermUsageCard({ view, className, action }: { view: QaView; className?: string; action: React.ReactNode }) {
  const usage = view.term_usage;
  const cells = useMemo(() => new Map(view.cells.map((c) => [`${c.phrase_id}|${c.lang}`, c])), [view.cells]);
  const phrases = useMemo(() => new Map(view.phrases.map((p) => [p.id, p])), [view.phrases]);
  return (
    <Card
      className={cn("flex flex-col", className)}
      bodyClassName="flex flex-1 flex-col"
      icon={<BookA />}
      title="Termbase compliance"
      description="Approved terms of the source, in the wording every language delivered"
      actions={action}
    >
      {usage.length === 0 ? (
        <EmptyState icon={<BookA />} title="No termbase terms in these phrases" className="py-8">
          None of the {view.phrases_count} source phrases contains a term from the termbase.
        </EmptyState>
      ) : (
        <div className="space-y-4">
          {usage.map((u) => {
            const pid = u.phrases[0];
            const phrase = phrases.get(pid);
            const langs = Object.keys(u.langs);
            const ok = langs.filter((lg) => u.langs[lg] === "ok").length;
            return (
              <div key={u.term_id}>
                <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <span className="text-[13.5px] font-medium text-fg">
                    {u.concept} <span className="mono ml-1 text-[12px] font-normal text-fg-3">{u.term_id}</span>
                  </span>
                  <span className="text-[12px] text-fg-3">
                    <span className={cn("tnum font-medium", ok === langs.length ? "text-pass-2" : "text-fg-2")}>
                      {ok} of {langs.length}
                    </span>{" "}
                    languages use the approved term · <span className="mono text-fg-2">{u.phrases.join(", ")}</span>
                  </span>
                </div>
                <ul className="overflow-hidden rounded-xl border border-line bg-canvas/40">
                  <TermRow code="en" i={0} segs={phrase ? markTerm(phrase.segments, u.en) : null} fallback={u.en} note="source" />
                  {langs.map((lg, i) => {
                    const c = cells.get(`${pid}|${lg}`);
                    return (
                      <TermRow
                        key={lg}
                        code={lg}
                        i={i + 1}
                        segs={c?.segments && !c.missing ? markTerm(c.segments, u.approved[lg]) : null}
                        fallback={u.approved[lg]}
                        state={u.langs[lg]}
                      />
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </div>
      )}
      <p className="mt-auto pt-4 text-[12.5px] leading-snug text-fg-3">
        The rules compare every target with the approved wording and with the known non-approved variants of the termbase in force.
      </p>
    </Card>
  );
}

function TermRow({ code, i, segs, fallback, state, note }: { code: string; i: number; segs: Segment[] | null; fallback?: string; state?: TermState; note?: string }) {
  const s = state ? STATE[state] : null;
  return (
    <motion.li
      className="flex items-center gap-3 border-b border-line/70 px-3.5 py-2.5 last:border-b-0"
      initial={{ opacity: 0, x: -6 }}
      whileInView={{ opacity: 1, x: 0 }}
      viewport={{ once: true, margin: "-20px" }}
      transition={{ delay: 0.15 + i * 0.04, duration: 0.3, ease: EASE }}
    >
      <LangCode code={code} />
      <p className="min-w-0 flex-1 truncate text-[13px] text-fg-2">{segs ? <Segments segments={segs} /> : <span className="text-fg-3">{fallback ?? "—"}</span>}</p>
      {note ? (
        <span className="shrink-0 text-[11.5px] text-fg-3">{note}</span>
      ) : (
        s && (
          <span title={s.label} className={cn("flex shrink-0 items-center gap-1 text-[11.5px] font-medium", s.cls)}>
            <s.Icon className="size-3.5" strokeWidth={2.5} />
            {s.short}
          </span>
        )
      )}
    </motion.li>
  );
}
