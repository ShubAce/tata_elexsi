"use client";

import { motion } from "motion/react";
import { FileX, X } from "lucide-react";
import { memo, useCallback, useMemo, useState } from "react";
import { cn } from "@/lib/utils";
import { CELL_IN, EASE, type FillPlan } from "./choreo";
import { STATUS_META, Segments, excerpt, plural } from "./segments";
import type { Cell, CheckCount, Language, Phrase, QaView } from "./types";

/** worst-severity tint of a filled cell (the layer that fades in over the empty slot) */
const FILL: Record<Exclude<Cell["status"], "na">, string> = {
  error:
    "border-fail/35 bg-linear-to-b from-fail/[0.13] to-fail/[0.035] group-hover:border-fail/60 light:from-fail/[0.075] light:to-fail/[0.02] light:border-fail/30",
  warning:
    "border-warn/35 bg-linear-to-b from-warn/[0.13] to-warn/[0.035] group-hover:border-warn/60 light:from-warn/[0.08] light:to-warn/[0.02]",
  pass: "border-line-2 bg-tint/[.022] group-hover:border-line-3 light:bg-pass/[0.035] light:border-pass/20",
};
const BAR: Record<Exclude<Cell["status"], "na">, string> = { error: "bg-fail", warning: "bg-warn", pass: "bg-pass/70" };

const key = (p: string, l: string) => `${p}|${l}`;
export const MATRIX_COLS = (n: number) => `minmax(196px, 1.3fr) repeat(${n}, minmax(138px, 1fr))`;

/**
 * THE signature of the page: every phrase x language pair of the job, the returned translation itself in each
 * cell with the defect marked in the text (tracked-change style), tinted by its worst severity. The cells fill in
 * reading order on first view (see choreo.ts). Hover traces the row and the column; click opens the pair.
 */
export function QaMatrix({
  view,
  plan,
  selected,
  activeCheck,
  checks,
  onClearCheck,
  onOpen,
}: {
  view: QaView;
  plan: FillPlan | null;
  selected?: { phrase: string; lang: string } | null;
  activeCheck?: string | null;
  checks: CheckCount[];
  onClearCheck: () => void;
  onOpen: (phrase: string, lang: string) => void;
}) {
  const [hover, setHover] = useState<{ p: string; l: string } | null>(null);
  const cells = useMemo(() => new Map(view.cells.map((c) => [key(c.phrase_id, c.lang), c])), [view.cells]);
  const onHover = useCallback((p: string, l: string) => setHover((h) => (h?.p === p && h?.l === l ? h : { p, l })), []);
  const animate = !!plan?.animate;
  const run = plan?.run ?? "";
  const n = view.languages.length;
  return (
    <div className="-mx-1 overflow-x-auto px-1 pt-1 pb-1" onMouseLeave={() => setHover(null)}>
      <div role="grid" aria-label="Translation QA: phrase by language" className="grid gap-1.5" style={{ gridTemplateColumns: MATRIX_COLS(n) }}>
        <div role="row" className="contents">
          <CornerHead active={checks.find((c) => c.check === activeCheck)} onClear={onClearCheck} />
          {view.languages.map((l) => (
            <LangHead
              key={`${run}-${l.code}`}
              lang={l}
              cells={view.phrases.map((p) => cells.get(key(p.id, l.code))).filter((c): c is Cell => !!c && c.status !== "na")}
              plan={plan}
              active={hover?.l === l.code}
            />
          ))}
        </div>
        {view.phrases.map((p) => (
          <div role="row" className="contents" key={p.id}>
            <PhraseHead phrase={p} active={hover?.p === p.id} />
            {view.languages.map((l) => {
              const cell = cells.get(key(p.id, l.code));
              if (!cell) return <div key={l.code} />;
              return (
                <MatrixCell
                  key={`${run}-${l.code}`}
                  cell={cell}
                  lang={l}
                  phrase={p}
                  animate={animate}
                  delay={plan ? plan.delay(p.id, l.code) : 0}
                  dim={!!activeCheck && !(cell.checks ?? []).includes(activeCheck)}
                  selected={selected?.phrase === p.id && selected?.lang === l.code}
                  onHover={onHover}
                  onOpen={onOpen}
                />
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

/** Top-left corner: what the column holds + the severity legend (or the active check filter). */
function CornerHead({ active, onClear }: { active?: CheckCount; onClear: () => void }) {
  return (
    <div role="columnheader" className="@container flex min-w-0 flex-col justify-end gap-1 px-3 pb-1.5">
      <span className="label-xs">Phrase · English source</span>
      {active ? (
        <button
          type="button"
          onClick={onClear}
          className="inline-flex h-5 w-fit max-w-full cursor-pointer items-center gap-1 rounded-full border border-accent-line bg-accent-soft pr-1 pl-2 text-[11.5px] font-medium text-accent-2 transition-colors hover:bg-accent/20"
          title="Show every finding again"
        >
          <span className="truncate">{active.label} findings only</span>
          <X className="size-3 shrink-0" />
        </button>
      ) : (
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] text-fg-3" aria-label="Legend">
          <LegendItem swatch="bg-fail/70 ring-fail">error</LegendItem>
          <LegendItem swatch="bg-warn/70 ring-warn">warning</LegendItem>
          <LegendItem swatch="bg-pass/40 ring-pass/70">pass</LegendItem>
          {/* the hatch explains itself on hover; its key shows where the corner has room */}
          <LegendItem
            className="hidden @min-[196px]:inline-flex"
            swatch="border border-dashed border-line-3 bg-[repeating-linear-gradient(135deg,var(--color-line-3)_0_1px,transparent_1px_3px)] ring-0"
          >
            n/a
          </LegendItem>
        </span>
      )}
    </div>
  );
}

function LegendItem({ swatch, className, children }: { swatch: string; className?: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", className)}>
      <i className={cn("inline-block size-2.5 shrink-0 rounded-[3px] ring-1", swatch)} aria-hidden />
      {children}
    </span>
  );
}

/** Language column head: code, name, findings of the column, and one bar segment per checked pair (fills in step). */
function LangHead({ lang, cells, plan, active }: { lang: Language; cells: Cell[]; plan: FillPlan | null; active: boolean }) {
  const animate = !!plan?.animate;
  const last = cells.length ? Math.max(...cells.map((c) => plan?.delay(c.phrase_id, c.lang) ?? 0)) : 0;
  const count = lang.errors ? plural(lang.errors, "error") : lang.warnings ? plural(lang.warnings, "warning") : lang.pairs ? "Pass" : "–";
  return (
    <div
      role="columnheader"
      className={cn("@container flex min-w-0 flex-col justify-end rounded-[10px] px-2.5 pt-1.5 pb-1.5 transition-colors duration-200", active && "bg-tint/[.04]")}
      title={`${lang.name}: ${plural(lang.pairs, "pair")} checked · ${lang.pairs_blocked} blocked`}
    >
      <div className="flex items-baseline justify-between gap-2">
        <span className="flex min-w-0 items-baseline gap-1.5">
          <span className={cn("mono text-[13.5px] font-semibold transition-colors", active ? "text-accent-2" : "text-fg")}>{lang.code.toUpperCase()}</span>
          <span className="hidden truncate text-[12.5px] text-fg-3 @min-[166px]:inline">{lang.name}</span>
        </span>
        <motion.span
          initial={animate ? { opacity: 0, y: 3 } : false}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: last + 0.2, duration: 0.3, ease: EASE }}
          className={cn("shrink-0 text-[12px] font-medium tnum", lang.errors ? "text-fail-2" : lang.warnings ? "text-warn-2" : lang.pairs ? "text-pass-2" : "text-fg-4")}
        >
          {count}
        </motion.span>
      </div>
      {/* one segment per checked pair, in row order: the column's own heat strip */}
      <div className="mt-2 flex h-[3px] gap-[3px]" aria-hidden>
        {cells.length === 0 && <span className="h-full flex-1 rounded-full bg-tint/[.06]" />}
        {cells.map((c) => (
          <motion.span
            key={c.phrase_id}
            initial={animate ? { scaleX: 0, opacity: 0 } : false}
            animate={{ scaleX: 1, opacity: 1 }}
            transition={{ delay: (plan?.delay(c.phrase_id, c.lang) ?? 0) + 0.1, duration: 0.32, ease: EASE }}
            className={cn("h-full flex-1 origin-left rounded-full", BAR[c.status as Exclude<Cell["status"], "na">])}
          />
        ))}
      </div>
    </div>
  );
}

function PhraseHead({ phrase, active }: { phrase: Phrase; active: boolean }) {
  return (
    <div
      role="rowheader"
      title={`${phrase.id} v${phrase.version ?? "–"} · ${phrase.slot_label}\n${phrase.source}`}
      className={cn("flex h-[72px] min-w-0 flex-col justify-center rounded-[10px] px-3 transition-colors duration-200", active && "bg-tint/[.04]")}
    >
      <div className="flex min-w-0 items-center gap-1.5">
        <span className={cn("mono truncate text-[12.5px] font-medium transition-colors", active ? "text-accent-2" : "text-fg")}>{phrase.id}</span>
        {phrase.version != null && (
          <span className="mono shrink-0 rounded-[4px] bg-tint/[.05] px-1 text-[10.5px] leading-4 text-fg-3 ring-1 ring-line ring-inset">v{phrase.version}</span>
        )}
      </div>
      <p className="mt-1 line-clamp-2 text-[12.5px] leading-[1.42] text-fg-2" title={phrase.source}>
        <Segments segments={phrase.segments} />
      </p>
    </div>
  );
}

const MatrixCell = memo(function MatrixCell({
  cell,
  lang,
  phrase,
  animate,
  delay,
  dim,
  selected,
  onHover,
  onOpen,
}: {
  cell: Cell;
  lang: Language;
  phrase: Phrase;
  animate: boolean;
  delay: number;
  dim: boolean;
  selected: boolean;
  onHover: (p: string, l: string) => void;
  onOpen: (p: string, l: string) => void;
}) {
  if (cell.status === "na") {
    return (
      <div
        role="gridcell"
        aria-label={`${phrase.id} is not requested in ${lang.name}`}
        title="Not requested in this job"
        onMouseEnter={() => onHover(phrase.id, lang.code)}
        className={cn(
          "h-[72px] rounded-[10px] border border-dashed border-line bg-[repeating-linear-gradient(135deg,var(--color-line)_0_1px,transparent_1px_8px)] transition-opacity duration-200",
          dim && "opacity-40",
        )}
      />
    );
  }
  const status = cell.status;
  const meta = STATUS_META[status];
  const checks = cell.checks ?? [];
  const label = checks.length ? `${checkLabel(checks[0])}${checks.length > 1 ? ` +${checks.length - 1}` : ""}` : meta.word;
  const ids = cell.finding_ids ?? [];
  const from = animate ? { opacity: 0, y: 5 } : false;
  return (
    <div role="gridcell" className="min-w-0">
      <button
        type="button"
        onClick={() => onOpen(phrase.id, lang.code)}
        onMouseEnter={() => onHover(phrase.id, lang.code)}
        onFocus={() => onHover(phrase.id, lang.code)}
        aria-label={`${phrase.id} in ${lang.name}: ${meta.word}${checks.length ? ` (${checks.map(checkLabel).join(", ")})` : ""}`}
        className={cn(
          "group @container relative flex h-[72px] w-full cursor-pointer flex-col rounded-[10px] border border-line bg-tint/[.012] px-2.5 pt-[7px] pb-2 text-left transition-[transform,opacity,box-shadow] duration-200 ease-out hover:-translate-y-px active:translate-y-0",
          selected && "ring-2 ring-accent ring-offset-2 ring-offset-card",
          dim && "opacity-25 hover:opacity-60",
        )}
      >
        {/* the fill: worst severity of the pair */}
        <motion.span
          aria-hidden
          className={cn("pointer-events-none absolute -inset-px rounded-[10px] border transition-colors duration-200", FILL[status])}
          initial={animate ? { opacity: 0, scale: 0.9 } : false}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay, duration: CELL_IN, ease: EASE }}
        />
        {/* an error lands with one soft ring */}
        {animate && status === "error" && <ErrorPulse delay={delay} />}
        <motion.span
          className="relative flex h-4 items-center justify-between gap-2"
          initial={from}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: delay + 0.05, duration: 0.3, ease: EASE }}
        >
          <span className={cn("flex min-w-0 items-center gap-1.5 text-[11.5px] font-semibold tracking-[.01em]", meta.text, status === "pass" && "font-medium")}>
            <meta.Icon className="size-3.5 shrink-0" strokeWidth={2.25} />
            <span className="truncate">{label}</span>
          </span>
          {cell.overflow ? (
            <MiniFit needed={cell.overflow.needed} allowed={cell.overflow.allowed} />
          ) : (
            ids.length > 0 && <span className="mono hidden shrink-0 text-[10.5px] text-fg-3 @min-[164px]:inline">{ids.length > 2 ? `${ids[0]}–${ids[ids.length - 1]}` : ids.join(" ")}</span>
          )}
        </motion.span>
        <motion.span
          className="relative mt-1 block min-h-0"
          initial={from}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: delay + 0.09, duration: 0.3, ease: EASE }}
        >
          <CellBody cell={cell} />
        </motion.span>
      </button>
    </div>
  );
});

/**
 * One soft ring that expands and fades as an error cell lands, then unmounts: a ring left at scale 1.06 (invisible)
 * would still leak past the matrix's scroll box on the last column.
 */
function ErrorPulse({ delay }: { delay: number }) {
  const [spent, setSpent] = useState(false);
  if (spent) return null;
  return (
    <motion.span
      aria-hidden
      className="pointer-events-none absolute -inset-px rounded-[10px] ring-2 ring-fail/60"
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: [0, 0.9, 0], scale: [0.96, 1, 1.06] }}
      transition={{ delay: delay + 0.06, duration: 0.6, times: [0, 0.3, 1], ease: "easeOut" }}
      onAnimationComplete={() => setSpent(true)}
    />
  );
}

function CellBody({ cell }: { cell: Cell }) {
  if (cell.missing) {
    return (
      <span className="flex h-[34px] items-center gap-2 rounded-md border border-dashed border-fail/40 px-2 text-[12px] text-fg-3">
        <FileX className="size-3.5 shrink-0 text-fail-2" />
        <span className="truncate">
          <span className="text-fg-2">Not delivered</span>
        </span>
      </span>
    );
  }
  return (
    <span
      className={cn(
        "line-clamp-2 text-[12.5px] leading-[1.42] wrap-break-word",
        cell.status === "pass" ? "text-fg-3" : "text-fg-2",
        cell.flag && "underline decoration-fail-2/60 decoration-wavy decoration-1 underline-offset-[3px]",
      )}
    >
      <Segments segments={excerpt(cell.segments ?? [], 22)} />
    </span>
  );
}

/** Lines needed at the minimum type size vs lines the template slot allows (compact, for a cell's status line). */
function MiniFit({ needed, allowed }: { needed: number | null; allowed: number | null }) {
  if (needed == null || allowed == null) return null;
  const total = Math.max(needed, allowed);
  return (
    <span className="flex shrink-0 items-center gap-1.5" title={`needs ${needed} lines at the minimum type size; the slot allows ${allowed}`}>
      <span className="flex items-end gap-[2px]" aria-hidden>
        {Array.from({ length: total }, (_, i) => (
          <i key={i} className={cn("block h-2.5 w-[5px] rounded-[1.5px]", i < allowed ? "bg-fg-3/55" : "bg-fail")} />
        ))}
      </span>
      <span className="mono text-[10.5px] text-fg-3">
        <b className="font-semibold text-fail-2">{needed}</b>/{allowed}
      </span>
    </span>
  );
}

/** Lines needed at the minimum type size vs lines the template slot allows. */
export function FitMeter({ needed, allowed, large }: { needed: number | null; allowed: number | null; large?: boolean }) {
  if (needed == null || allowed == null) return null;
  const total = Math.max(needed, allowed);
  return (
    <span className={cn("mt-2 flex items-center gap-2", large && "mt-0")}>
      <span className="flex items-end gap-[3px]" aria-hidden>
        {Array.from({ length: total }, (_, i) => (
          <i
            key={i}
            className={cn("block rounded-[2px]", large ? "h-5 w-2.5" : "h-3 w-1.5", i < allowed ? "bg-fg-3/60" : "bg-fail", i >= needed && "bg-tint/[.08]")}
          />
        ))}
      </span>
      <span className={cn("tnum text-fg-3", large ? "text-[13px]" : "text-[11.5px]")}>
        <b className="font-semibold text-fail-2">{needed}</b> lines · slot allows {allowed}
      </span>
    </span>
  );
}

const LABELS: Record<string, string> = {
  missing: "Missing",
  untranslated: "Untranslated",
  placeholder: "Placeholder",
  style: "Register",
  termbase: "Termbase",
  number_format: "Number format",
  script: "Script",
  punctuation: "Punctuation",
  whitespace: "Whitespace",
  overflow: "Fit",
};
export const checkLabel = (c: string) => LABELS[c] ?? c;

/** Skeleton of the matrix while the first result loads (same grid, so nothing jumps when it arrives). */
export function MatrixSkeleton({ cols = 5, rows = 5 }: { cols?: number; rows?: number }) {
  return (
    <div className="grid gap-1.5 px-1 pt-1" style={{ gridTemplateColumns: MATRIX_COLS(cols) }} aria-hidden>
      {Array.from({ length: (cols + 1) * (rows + 1) }, (_, i) => (
        <div key={i} className={cn("skeleton rounded-[10px]", i <= cols ? "h-[41px] opacity-60" : "h-[72px]", i > cols && i % (cols + 1) === 0 && "opacity-70")} />
      ))}
    </div>
  );
}
