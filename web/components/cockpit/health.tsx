"use client";

import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Blocks, ChevronRight, Gauge, ListChecks, RotateCw, Waypoints, X } from "lucide-react";
import { useMemo } from "react";
import { Button } from "@/components/ui/button";
import { CountUp } from "@/components/ui/count-up";
import { JobProgress } from "@/components/ui/job-progress";
import { Pill } from "@/components/ui/pill";
import { SegBar } from "@/components/ui/seg-bar";
import { HeroStat } from "@/components/ui/stat";
import type { JobView, LedgerRecordView } from "@/lib/types";
import { cn, fmtInt } from "@/lib/utils";
import { PACK_WORD } from "./format";
import { Count, EASE, INTRO, INTRO_END, TRACK } from "./motion";
import type { Overview, ReverifyResult } from "./types";

const freshKind = (v: string) => {
  const s = v.toUpperCase();
  return s.startsWith("FAIL") ? "fail" : s === "PASS" ? "pass" : "note";
};

/** "MTC-PB-3015_EU_BOX" -> "MTC-PB-3015 · EU · Box" */
const vidText = (vid: string) => {
  const [sku, market, pack] = vid.split("_");
  return [sku, market, PACK_WORD[pack] ?? pack].filter(Boolean).join(" · ");
};

/** The verdicts of the running (or last) re-verification as they land - newest first, sized for the narrow card. */
function LiveVerdicts({
  recs,
  running,
  total,
  action,
}: {
  recs: LedgerRecordView[];
  running: boolean;
  total: number;
  action?: React.ReactNode;
}) {
  const last = recs.slice(-4).reverse();
  return (
    <div className="mt-3">
      <div className="mb-1 flex min-h-6 items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-[11px] font-medium tracking-[.06em] text-fg-3 uppercase">
          {running && <span className="inline-block size-1.5 animate-pulse-dot rounded-full bg-accent text-accent" />}
          <span>
            Verify records · <span className="tnum">{recs.length}</span> / {total}
          </span>
        </span>
        {action}
      </div>
      {recs.length === 0 ? (
        <p className="py-1 text-[12.5px] leading-snug text-fg-3 [text-wrap:pretty]">
          {running ? "Starting the verifier pool. Each label is checked from its artwork alone." : "No verify records were written."}
        </p>
      ) : (
        // new rows drop in on top; the others just step down and the oldest drops off (sliding rows would cross the
        // incoming ones when a burst brings two or three at once)
        <ul className="relative">
          {last.map((r) => {
            const p = (r.payload ?? {}) as Record<string, unknown>;
            const verdict = String(p.verdict ?? "");
            const kind = freshKind(verdict);
            return (
              <motion.li
                key={r.seq}
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.28, ease: EASE }}
                className="grid grid-cols-[38px_minmax(0,1fr)_auto] items-center gap-2.5 py-[3px] text-[12.5px]"
              >
                <span className="mono tnum text-[11.5px] text-fg-4">#{r.seq}</span>
                <span className="truncate text-fg-2" title={r.summary}>
                  {vidText(String(p.variant_id ?? ""))}
                  <span className="mono ml-1.5 text-[11px] text-fg-3">{String(p.version ?? "")}</span>
                </span>
                <Pill size="sm" tone={kind === "pass" ? "pass" : kind === "fail" ? "fail" : "warn"}>
                  {verdict || "?"}
                </Pill>
              </motion.li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Fact({
  icon,
  label,
  sub,
  short,
  value,
  href,
  title,
}: {
  icon: React.ReactNode;
  label: React.ReactNode;
  /** one line (truncated; the full text is the tooltip) */
  sub: string;
  /** shorter line when the card is narrow (1366 px screens) */
  short?: string;
  value: React.ReactNode;
  href: string;
  title?: string;
}) {
  return (
    <li>
      <Link
        href={href}
        title={title ?? sub}
        className="group/fact -mx-2 grid grid-cols-[32px_minmax(0,1fr)_auto_14px] items-center gap-x-3 rounded-lg px-2 py-[7px] outline-none transition-colors hover:bg-tint/[.035] focus-visible:ring-2 focus-visible:ring-accent"
      >
        <span className="row-span-2 grid size-8 place-items-center rounded-lg bg-tint/[.04] text-fg-2 ring-1 ring-line transition-colors group-hover/fact:text-accent-2 [&_svg]:size-4">
          {icon}
        </span>
        <span className="truncate text-[13px] leading-5 font-medium text-fg">{label}</span>
        <span className="tnum text-right text-[14px] leading-5 font-semibold whitespace-nowrap text-fg">{value}</span>
        <ChevronRight className="row-span-2 -mr-1 size-3.5 text-fg-4 transition-[color,transform] duration-200 group-hover/fact:translate-x-0.5 group-hover/fact:text-fg-2" />
        <span className="col-span-2 col-start-2 truncate text-[12px] leading-[17px] text-fg-3">
          {short ? (
            <>
              <span className="hidden @min-[380px]:inline">{sub}</span>
              <span className="@min-[380px]:hidden">{short}</span>
            </>
          ) : (
            sub
          )}
        </span>
      </Link>
    </li>
  );
}

export function HealthCard({
  ov,
  job,
  fresh,
  revealed,
  play = true,
  onDismissJob,
  onRetry,
  className,
}: {
  ov: Overview;
  job: JobView<ReverifyResult> | undefined;
  /** variant id -> verdict of the labels re-verified so far in the running (or last) job */
  fresh: Map<string, string>;
  /** its verify records, in ledger order, as revealed on the wall */
  revealed: LedgerRecordView[];
  /** the wall's signature has started: the hero number and the verdict bar count along with it */
  play?: boolean;
  onDismissJob: () => void;
  onRetry: () => void;
  className?: string;
}) {
  const reduce = useReducedMotion();
  // the live list below replaces JobProgress' own progress line (it would run ahead of the wall's reveal)
  const jobView = useMemo(() => (job ? { ...job, progress: [] } : job), [job]);
  const h = ov.health;
  const i = ov.integrity;
  const e = ov.evaluation;
  const running = job?.status === "running";
  const allPass = h.built > 0 && h.passed === h.built;
  const notes = h.policy_notes + h.warnings;
  const unbuilt = h.not_built + h.not_verified;
  const ledgerOk = i.ledger_ok && i.artifacts_ok;

  // while the Verify agent works, the bar shows this run filling up (same colours, plus what is still pending)
  const fk = [...fresh.values()].map(freshKind);
  const fPass = fk.filter((k) => k === "pass").length;
  const fNote = fk.filter((k) => k === "note").length;
  const fFail = fk.filter((k) => k === "fail").length;
  const parts = running
    ? [
        { label: "PASS", value: fPass, color: "var(--color-pass)" },
        ...(fNote > 0 ? [{ label: "PASS with note", value: fNote, color: "var(--color-warn)" }] : []),
        { label: "FAIL", value: fFail, color: "var(--color-fail)" },
        { label: "pending", value: Math.max(0, h.built - fresh.size), color: "color-mix(in srgb, var(--color-fg-4) 55%, transparent)" },
      ]
    : [
        { label: "PASS", value: h.passed, color: "var(--color-pass)" },
        ...(notes > 0 ? [{ label: "PASS with note", value: notes, color: "var(--color-warn)" }] : []),
        { label: "FAIL", value: h.failed, color: "var(--color-fail)" },
        ...(unbuilt > 0 ? [{ label: "not verified", value: unbuilt, color: "var(--color-fg-4)" }] : []),
      ];

  return (
    <section className={cn("card @container flex h-full min-w-0 flex-col", className)} aria-label="Portfolio health">
      <header className="flex items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <h2 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">Portfolio health</h2>
          <p className="mt-0.5 text-[13px] leading-snug text-fg-3">Latest version of every label</p>
        </div>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={running ? "run" : h.built === 0 ? "empty" : allPass ? "pass" : h.failed ? "fail" : "look"}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.9 }}
            transition={{ duration: 0.18, ease: EASE }}
          >
            {running ? (
              <Pill tone="info">re-verifying</Pill>
            ) : h.built === 0 ? (
              <Pill tone="neutral">no labels built</Pill>
            ) : allPass ? (
              <Pill tone="pass">all PASS</Pill>
            ) : h.failed > 0 ? (
              <Pill tone="fail">{h.failed} FAIL</Pill>
            ) : (
              <Pill tone="warn">{h.built - h.passed} need a look</Pill>
            )}
          </motion.span>
        </AnimatePresence>
      </header>

      <div className="px-5 pt-3.5">
        <HeroStat
          label={running ? "Re-verified in this run" : "Latest versions verified"}
          value={
            running ? (
              <Count value={fresh.size} />
            ) : (
              <Count
                value={h.passed}
                immediate
                start={play}
                ease={TRACK}
                delay={INTRO.start + INTRO.dot}
                duration={INTRO_END - INTRO.start - INTRO.dot}
              />
            )
          }
          unit={<span className="tnum">/ {fmtInt(h.built)}</span>}
          sub={<span className="[text-wrap:balance]">Verified blind: the checker sees only the artwork</span>}
        />
      </div>

      <div className="px-5 pt-4">
        <motion.div
          initial={reduce ? false : { clipPath: "inset(0 100% 0 0 round 999px)" }}
          animate={{ clipPath: play || reduce ? "inset(0 0% 0 0 round 999px)" : "inset(0 100% 0 0 round 999px)" }}
          transition={{ delay: INTRO.start + INTRO.dot, duration: INTRO_END - INTRO.start - INTRO.dot, ease: [...TRACK] }}
          className="**:transition-[width] **:duration-300 **:ease-out"
        >
          <SegBar height={8} legend={false} parts={parts} />
        </motion.div>
        <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1 text-[12.5px]">
          {parts.map((p) => (
            <span key={p.label} className="inline-flex items-center gap-2 text-fg-2">
              <i className="size-2 rounded-[3px]" style={{ background: p.color }} />
              {p.label}
              <b className="font-semibold text-fg">
                {p.label === "PASS" ? (
                  <Count
                    value={p.value}
                    immediate
                    start={play}
                    ease={TRACK}
                    delay={INTRO.start + INTRO.dot}
                    duration={INTRO_END - INTRO.start - INTRO.dot}
                  />
                ) : (
                  <span className="tnum">{p.value}</span>
                )}
              </b>
            </span>
          ))}
        </div>
      </div>

      <div className="relative mt-3.5 flex-1 border-t border-line px-5 pt-1.5 pb-2.5">
        <AnimatePresence mode="wait" initial={false}>
          {job ? (
            <motion.div
              key="job"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25, ease: EASE }}
              className="pt-2.5"
            >
              <JobProgress
                job={jobView}
                title="Blind re-verification"
                expectedSeconds={14}
                showRecords={false}
                doneText={job.result ? `${job.result.count} labels` : "completed"}
              />
              {running || job.status === "done" ? (
                <LiveVerdicts
                  recs={revealed}
                  running={running}
                  total={h.built}
                  action={
                    !running && (
                      <Button size="xs" variant="ghost" icon={<X className="size-3.5" />} onClick={onDismissJob} className="-mr-2">
                        Back to health facts
                      </Button>
                    )
                  }
                />
              ) : (
                <div className="mt-2 flex items-center justify-end gap-1">
                  <Button size="xs" variant="ghost" icon={<RotateCw className="size-3.5" />} onClick={onRetry}>
                    Try again
                  </Button>
                  <Button size="xs" variant="ghost" icon={<X className="size-3.5" />} onClick={onDismissJob}>
                    Back to health facts
                  </Button>
                </div>
              )}
            </motion.div>
          ) : (
            <motion.ul
              key="facts"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25, ease: EASE }}
              className="pt-1"
            >
              <Fact
                icon={<ListChecks />}
                label="Elements traced"
                sub="each to a source record and a clause"
                title="Every printed element on every label is traced to a master-data record and a requirement (Label-BOM)"
                value={
                  <>
                    <CountUp value={h.traced} /> <span className="font-normal text-fg-3">/ {fmtInt(h.printed)}</span>
                  </>
                }
                href="/knowledge-graph"
              />
              <Fact
                icon={<Blocks />}
                label="Audit ledger"
                sub={
                  i.ledger_ok && !i.artifacts_ok
                    ? (i.artifact_problems[0] ?? "a signed label file changed on disk")
                    : !i.ledger_ok
                      ? (i.problems[0] ?? `chain broken at record #${i.first_bad_index ?? "?"}`)
                      : `${fmtInt(i.records)} records · ${fmtInt(i.artifacts_checked)} e-signed files match`
                }
                title={`${fmtInt(i.records)} hash-chained records, ${fmtInt(i.anchors)} anchors · every e-signed label PDF on disk matches its signature`}
                value={
                  <Pill tone={ledgerOk ? "pass" : "fail"}>
                    {!i.ledger_ok ? `BROKEN at #${i.first_bad_index ?? "?"}` : i.artifacts_ok ? "INTACT" : "FILE CHANGED"}
                  </Pill>
                }
                href="/audit-trail"
              />
              <Fact
                icon={<Gauge />}
                label="Critical-defect recall"
                sub={
                  e
                    ? `95 % lower bound · synthetic set · ${fmtInt(e.false_alarms)} false alarms`
                    : "not evaluated in this demo state"
                }
                short={e ? "95 % lower bound · synthetic set" : undefined}
                title={
                  e
                    ? `Label level, in-distribution synthetic labels: ${fmtInt(e.caught)} of ${fmtInt(e.n)} seeded critical defects caught; ${fmtInt(e.false_alarms)} of ${fmtInt(e.n_clean)} clean labels flagged. A lower bound on a synthetic test set, not a guarantee.`
                    : undefined
                }
                value={e?.lower_95 != null ? `≥ ${(e.lower_95 * 100).toFixed(2)} %` : <span className="font-normal text-fg-3">not run</span>}
                href="/validation"
              />
              <Fact
                icon={<Waypoints />}
                label="Knowledge graph"
                sub={`${fmtInt(ov.graph.edges)} edges · clauses, symbols, sources`}
                short={`${fmtInt(ov.graph.edges)} edges`}
                value={
                  <>
                    <CountUp value={ov.graph.nodes} /> <span className="font-normal text-fg-3">nodes</span>
                  </>
                }
                href="/knowledge-graph"
              />
            </motion.ul>
          )}
        </AnimatePresence>
      </div>
    </section>
  );
}
