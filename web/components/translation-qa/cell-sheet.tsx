"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowDown, ChevronLeft, ChevronRight, CircleCheck, FileX, Sparkles } from "lucide-react";
import { useMemo, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Pill } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { EASE } from "./choreo";
import { RichText } from "./findings-card";
import { FitMeter, checkLabel } from "./matrix";
import { LangCode, STATUS_META, Segments, plural } from "./segments";
import type { Cell, QaView } from "./types";

/** Every checked pair in matrix order (row by row) - the Sheet's previous / next. */
export function checkedPairs(view: QaView): Cell[] {
  const order = new Map(view.languages.map((l, i) => [l.code, i]));
  const rows = new Map(view.phrases.map((p, i) => [p.id, i]));
  return view.cells
    .filter((c) => c.status !== "na")
    .sort((a, b) => (rows.get(a.phrase_id)! - rows.get(b.phrase_id)!) * 100 + (order.get(a.lang)! - order.get(b.lang)!));
}

export function CellSheet({
  view,
  pair,
  focus,
  onClose,
  onNavigate,
}: {
  view: QaView;
  pair: { phrase: string; lang: string } | null;
  focus?: string | null;
  onClose: () => void;
  onNavigate: (phrase: string, lang: string) => void;
}) {
  const pairs = useMemo(() => checkedPairs(view), [view]);
  const idx = pair ? pairs.findIndex((c) => c.phrase_id === pair.phrase && c.lang === pair.lang) : -1;
  const cell = idx >= 0 ? pairs[idx] : null;
  const phrase = cell ? view.phrases.find((p) => p.id === cell.phrase_id) : undefined;
  const lang = cell ? view.languages.find((l) => l.code === cell.lang) : undefined;
  const findings = cell ? view.findings.filter((f) => (cell.finding_ids ?? []).includes(f.id)) : [];
  const terms = cell ? view.termbase_findings.filter((t) => t.phrase_id === cell.phrase_id && t.lang === cell.lang) : [];
  const expl = view.explained?.explanations ?? {};
  const dir = useRef(1); // slide direction of the content when stepping through pairs
  const go = (d: number) => {
    const n = pairs[(idx + d + pairs.length) % pairs.length];
    dir.current = d;
    if (n) onNavigate(n.phrase_id, n.lang);
  };

  return (
    <Sheet
      open={!!cell}
      onOpenChange={(v) => !v && onClose()}
      width={640}
      title={
        cell && phrase && lang ? (
          <span className="flex items-center gap-2.5">
            <span className="mono">{phrase.id}</span>
            <span className="text-fg-4">·</span>
            <span>{lang.name}</span>
            <LangCode code={lang.code} />
          </span>
        ) : (
          "Pair"
        )
      }
      description={phrase ? `${phrase.slot_label} · phrase v${phrase.version ?? "–"} · job ${view.job}` : undefined}
      footer={
        cell && (
          <div className="flex w-full items-center justify-between gap-3">
            <span className="tnum text-[12.5px] text-fg-3">
              Pair {idx + 1} of {pairs.length}
            </span>
            <div className="flex gap-2">
              <Button variant="outline" size="sm" icon={<ChevronLeft className="size-4" />} onClick={() => go(-1)}>
                Previous
              </Button>
              <Button variant="secondary" size="sm" trailing={<ChevronRight className="size-4" />} onClick={() => go(1)}>
                Next pair
              </Button>
            </div>
          </div>
        )
      }
    >
      <AnimatePresence mode="wait" initial={false} custom={dir.current}>
      {cell && phrase && lang && (
        <motion.div
          key={`${cell.phrase_id}|${cell.lang}`}
          className="space-y-6"
          initial={{ opacity: 0, x: 14 * dir.current }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -10 * dir.current, transition: { duration: 0.12 } }}
          transition={{ duration: 0.24, ease: EASE }}
        >
          <div className="flex flex-wrap items-center gap-2">
            {cell.status === "pass" ? (
              <Pill tone="pass" size="lg">
                Pass · all {view.checks_run} rules
              </Pill>
            ) : (
              <Pill tone={cell.status === "error" ? "fail" : "warn"} size="lg">
                {STATUS_META[cell.status as "error" | "warning"].word} · {plural(findings.length, "finding")}
              </Pill>
            )}
            {(cell.checks ?? []).map((c) => (
              <Pill key={c} tone="neutral" dot={false}>
                {checkLabel(c)}
              </Pill>
            ))}
          </div>

          {/* source -> returned -> suggestion */}
          <section aria-label="Source and target" className="overflow-hidden rounded-xl border border-line bg-canvas/50">
            <TextBlock code="en" title="English source" sub={phrase.slot_label}>
              <Segments segments={cell.source_segments ?? phrase.segments} focus={focus} />
            </TextBlock>
            <Arrow />
            <TextBlock code={lang.code} title="Returned by the vendor" tone={cell.status}>
              {cell.missing ? (
                <span className="flex items-center gap-2 text-fg-3">
                  <FileX className="size-4 text-fail-2" /> Nothing was delivered for {lang.name}.
                </span>
              ) : (
                <span className={cn(cell.flag && "underline decoration-fail-2/60 decoration-wavy decoration-1 underline-offset-[4px]")}>
                  <Segments segments={cell.segments ?? []} inserts={false} focus={focus} />
                </span>
              )}
            </TextBlock>
            {cell.fixed && (
              <>
                <Arrow />
                <TextBlock
                  code={lang.code}
                  title="With the rule suggestions applied"
                  tone="pass"
                  right={
                    <Pill tone={cell.fixed.recheck === "pass" ? "pass" : cell.fixed.recheck === "warning" ? "warn" : "fail"} size="sm" icon={<CircleCheck />}>
                      Re-checked by the rules · {cell.fixed.recheck.toUpperCase()}
                    </Pill>
                  }
                >
                  <Segments segments={cell.fixed.segments} />
                </TextBlock>
              </>
            )}
          </section>
          {cell.fixed ? (
            <p className="-mt-3 text-[12.5px] leading-snug text-fg-3">
              The suggestion comes from the termbase and the source and passes the same {view.checks_run} rules — the linguist still decides and signs.
            </p>
          ) : cell.status !== "pass" ? (
            <p className="-mt-3 text-[12.5px] leading-snug text-fg-3">
              No mechanical fix: this needs the linguist ({(cell.checks ?? []).map(checkLabel).join(", ").toLowerCase()}).
            </p>
          ) : null}

          {cell.overflow && (
            <section className="rounded-xl border border-fail/25 bg-fail-soft/40 px-4 py-3.5">
              <div className="label-xs mb-2.5">Fit at the minimum type size</div>
              <FitMeter needed={cell.overflow.needed} allowed={cell.overflow.allowed} large />
              <p className="mt-2.5 text-[12.5px] leading-snug text-fg-2">
                Measured with the real fonts and template geometry of the {phrase.slot_label.toLowerCase()} — {cell.overflow.message}.
              </p>
            </section>
          )}

          {findings.length > 0 && (
            <section>
              <h3 className="mb-2.5 text-[14px] font-semibold text-fg">Findings</h3>
              <ul className="space-y-2.5">
                {findings.map((f) => (
                  <li
                    key={f.id}
                    className={cn(
                      "rounded-xl border px-4 py-3 transition-colors",
                      focus === f.id ? "border-accent-line bg-accent-soft/40" : "border-line bg-tint/[.02]",
                    )}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-[12px] text-fg-3">{f.id}</span>
                      <span className="text-[13.5px] font-semibold text-fg">{f.check_label}</span>
                      <Pill tone={f.severity === "error" ? "fail" : "warn"} size="sm">
                        {f.severity}
                      </Pill>
                    </div>
                    <p className="mt-1.5 text-[13.5px] leading-relaxed text-fg-2">
                      <RichText text={f.message} />
                    </p>
                    {f.suggestion && (
                      <p className="mt-1.5 text-[13px] text-fg-3">
                        Suggestion <span className="text-fg-2">→ <RichText text={f.suggestion} /></span>
                      </p>
                    )}
                    {expl[f.id] && (
                      <div className="mt-2.5 flex gap-2.5 rounded-lg border border-line bg-canvas/50 px-3 py-2.5">
                        <Sparkles className="mt-0.5 size-3.5 shrink-0 text-accent-2" />
                        <div className="min-w-0 text-[13px] leading-relaxed text-fg-2">
                          {expl[f.id]}
                          <span className="ml-2 text-[11.5px] text-fg-3">
                            {view.explained?.provenance?.who ?? "LLM"} · advisory
                          </span>
                        </div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {terms.map((t) => (
            <section key={t.finding_id} className="rounded-xl border border-line bg-tint/[.02] px-4 py-3.5">
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="text-[14px] font-semibold text-fg">
                  Termbase <span className="mono text-[12.5px] font-normal text-fg-3">{t.term_id}</span> · {t.concept}
                </h3>
              </div>
              <dl className="mt-3 grid grid-cols-[52px_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-[13px]">
                {t.approved_all.map((a) => (
                  <div key={a.code} className="contents">
                    <dt>
                      <LangCode code={a.code} className={cn(a.code === t.lang && "bg-accent-soft text-accent-2 ring-accent-line")} />
                    </dt>
                    <dd className={cn("min-w-0 py-px", a.code === t.lang ? "font-medium text-fg" : "text-fg-2")}>{a.term}</dd>
                  </div>
                ))}
              </dl>
              {t.forbidden.length > 0 && (
                <p className="mt-3 border-t border-line pt-2.5 text-[12.5px] text-fg-3">
                  Known non-approved in {lang.name}:{" "}
                  {t.forbidden.map((x, i) => (
                    <span key={x}>
                      {i > 0 && ", "}
                      <del className="text-fail-2/90 decoration-fail-2/70">{x}</del>
                    </span>
                  ))}
                </p>
              )}
            </section>
          ))}

          {cell.status === "pass" && (
            <section className="rounded-xl border border-line bg-tint/[.02] px-4 py-3.5 text-[13px] text-fg-2">
              <div className="mb-1 flex items-center gap-2 font-medium text-fg">
                <CircleCheck className="size-4 text-pass-2" /> Ready for the {lang.name} linguist
              </div>
              Termbase, placeholders, number format, script, punctuation, whitespace, register and fit at the minimum type size all pass for this pair.
            </section>
          )}
        </motion.div>
      )}
      </AnimatePresence>
    </Sheet>
  );
}

function TextBlock({
  code,
  title,
  sub,
  tone,
  right,
  children,
}: {
  code: string;
  title: string;
  sub?: string;
  tone?: string;
  right?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("relative px-4 py-3.5", tone === "error" && "bg-fail/[0.05]", tone === "warning" && "bg-warn/[0.05]", tone === "pass" && "bg-pass/[0.04]")}>
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <span className="flex items-center gap-2">
          <LangCode code={code} />
          <span className="text-[12.5px] font-medium text-fg-3">{title}</span>
          {sub && <span className="hidden text-[12px] text-fg-3 sm:inline">· {sub}</span>}
        </span>
        {right}
      </div>
      <div className="text-[15px] leading-[1.6] text-fg [overflow-wrap:anywhere]">{children}</div>
    </div>
  );
}

function Arrow() {
  return (
    <div className="relative h-px bg-line" aria-hidden>
      <span className="absolute top-1/2 left-4 grid size-5 -translate-y-1/2 place-items-center rounded-full bg-card text-fg-3 ring-1 ring-line-2">
        <ArrowDown className="size-3" />
      </span>
    </div>
  );
}
