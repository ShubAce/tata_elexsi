"use client";

import { animate, AnimatePresence, motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { CircleCheck, FingerprintPattern, Info, ListChecks, OctagonX, Receipt, ScanText, TriangleExclamationPoint } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useDemoState } from "@/components/shell/studio-context";
import { Callout } from "@/components/ui/callout";
import { CountUp } from "@/components/ui/count-up";
import { JobProgress } from "@/components/ui/job-progress";
import { Kbd } from "@/components/ui/kbd";
import { Pill } from "@/components/ui/pill";
import { RadialGauge } from "@/components/ui/radial-gauge";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { Tip } from "@/components/ui/tooltip";
import { packLabel } from "@/lib/text";
import type { JobView } from "@/lib/types";
import { cn, shortHash } from "@/lib/utils";
import { fmtMs, GAUGE_DELAY_S, plural, verdictText, verdictToneOf, type RevealPlan } from "./format";
import { AreaPin, ClauseChip, cutTitle, prose, Prose, SeverityTag } from "./parts";
import type { Area, Counts, Finding, InspectResult, MdrItems, SourcesView, Ticket } from "./types";

const ENTER = [0.22, 1, 0.36, 1] as const;

/* --------------------------------------------------------------------------------------------- result */

/** Verdict + risk, then one review comment per problem area (pinned to the proof), then the ledger receipt. */
export function ReviewResult({
  result,
  plan,
  active,
  hot,
  onSelect,
  onHover,
  animateIn,
  seeded,
}: {
  result: InspectResult;
  plan: RevealPlan | null;
  /** the demo file's planted errors (only for a demo-file result) */
  seeded?: string[] | null;
  active: number | null;
  hot: number | null;
  onSelect: (area: number) => void;
  onHover: (area: number | null) => void;
  animateIn: boolean;
}) {
  const reduce = useReducedMotion();
  const byN = useMemo(() => new Map(result.findings.map((f) => [f.n, f])), [result]);
  const cards = useRef(new Map<number, HTMLElement>());
  const list = useRef<HTMLDivElement>(null);
  const more = useMoreBelow(list, result);
  useEffect(() => {
    if (active == null) return;
    cards.current.get(active)?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [active, reduce]);

  const r = result.report;
  const art = result.artifact;
  const play = animateIn && !reduce;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <VerdictHeader result={result} animateIn={play} />

      <div className="flex items-center justify-between gap-3 px-5 pt-3 pb-2">
        <h3 className="text-[13px] font-semibold text-fg">
          Review comments <span className="tnum ml-1 font-normal text-fg-3">{result.areas.length}</span>
        </h3>
        {result.areas.length > 1 && (
          <span className="hidden items-center gap-1.5 text-[12px] text-fg-3 xl:flex">
            <Kbd>J</Kbd>
            <Kbd>K</Kbd>
            step through
          </span>
        )}
      </div>

      {seeded && seeded.length > 0 && result.findings.length > 0 && (
        <SeededLine seeded={seeded} findings={result.findings} areas={result.areas} ticket={result.ticket} />
      )}

      {/* fades out at the bottom while more lies below its fold, so a card the fold cuts reads as "scroll for more" */}
      <div ref={list} className="min-h-0 flex-1 space-y-1 overflow-y-auto px-3 pb-2" style={more ? FADE_BOTTOM : undefined}>
        {art.text_source === "none" && (
          <Callout tone="warn" title="No text layer — text clauses were not checked" className="px-3.5 py-2.5">
            {prose(r.inconclusive_reason) || "This raster has no text layer, so the text-based clauses could not be read."} Barcodes and symbols
            were still read from the pixels; upload the PDF for the complete check.
          </Callout>
        )}
        {result.hidden_text.length > 0 && (
          <Callout tone="warn" title={`${plural(result.hidden_text.length, "text run")} in the file that the print would not show`} className="px-3.5 py-2.5">
            {result.hidden_text
              .slice(0, 2)
              .map((h) => `“${h.text}” (${h.reason})`)
              .join(" · ")}
          </Callout>
        )}
        {r.verdict_note && (
          <Callout tone="neutral" className="px-3.5 py-2.5">
            {prose(r.verdict_note)}
          </Callout>
        )}

        {result.areas.length === 0 ? (
          <NoFindings result={result} />
        ) : (
          result.areas.map((a) => (
            <CommentCard
              key={a.id}
              ref={(el) => {
                if (el) cards.current.set(a.id, el);
                else cards.current.delete(a.id);
              }}
              area={a}
              findings={a.findings.map((n) => byN.get(n)).filter((f): f is Finding => !!f)}
              active={active === a.id}
              hot={hot === a.id}
              onSelect={() => onSelect(a.id)}
              onHover={onHover}
              delay={play ? (plan?.at.get(a.id) ?? 0) : null}
            />
          ))
        )}
      </div>

      <LedgerReceipt result={result} />
    </div>
  );
}

/** The last 28 px of a scrolling list fade out (a mask, so it works on any surface, in both themes). */
const FADE_BOTTOM: React.CSSProperties = { maskImage: "linear-gradient(to bottom, black calc(100% - 28px), transparent)" };

/** True while a scrolling list has more below its fold than its own bottom padding (scroll, resize, a card that
 *  expands or collapses, a new result). */
function useMoreBelow(ref: React.RefObject<HTMLElement | null>, content: unknown) {
  const [more, setMore] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => {
      const pad = parseFloat(getComputedStyle(el).paddingBottom) || 0;
      setMore(el.scrollHeight - el.scrollTop - el.clientHeight > pad + 1);
    };
    check();
    el.addEventListener("scroll", check, { passive: true });
    const ro = new ResizeObserver(check);
    ro.observe(el);
    for (const c of Array.from(el.children)) ro.observe(c);
    return () => {
      el.removeEventListener("scroll", check);
      ro.disconnect();
    };
  }, [ref, content]);
  return more;
}

/** Changes that alter the text the demo file carries. Implemented after the file was made, they add clause findings of
 *  their own: C3's new RBP-warning version (the file's v1 text no longer matches the approved phrase library). C2 (shelf
 *  life 36 → 60 months) applies to lots made from 2026-12-01 only, so the file's own lot gets no finding from it; C1, the
 *  adopted symbol pack, only adds the company-policy flag, which the line names apart. */
const TEXT_CHANGES = ["C3"];

const andList = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}` : (xs[0] ?? ""));

/** Demo file only: how the planted artwork errors relate to the header's clause findings (one error can break several
 *  clauses), so the two counts agree at a glance: "its 4 planted errors explain 7 of the 8 clause findings; E is a
 *  company-policy flag". Every number and letter comes from the result; the flags depend on the demo state (an adopted
 *  symbol-pack version flags the older symbol on this artwork), and a text change implemented since is named with them.
 *  Checked against a job ticket, a mismatch with the ticket is a finding too: the line then counts but attributes nothing. */
function SeededLine({ seeded, findings, areas, ticket }: { seeded: string[]; findings: Finding[]; areas: Area[]; ticket?: Ticket | null }) {
  const { data: demo } = useDemoState();
  const total = findings.length; // the header's "N clause findings"
  const nPolicy = findings.filter((f) => f.policy).length;
  const letters = areas.filter((a) => a.policy_only).map((a) => a.letter);
  const clause = total - nPolicy;
  const ticketed = !!(ticket?.variant_hint || ticket?.lot);
  const since = TEXT_CHANGES.filter((id) => demo?.changes.some((c) => c.id === id && c.status !== "open"));
  const explained = clause === total ? (total === 1 ? "the clause finding" : `all ${total} clause findings`) : `${clause} of the ${total} clause findings`;
  const flags =
    nPolicy === 0
      ? null
      : letters.length > 0
        ? `${andList(letters)} ${letters.length > 1 ? "are company-policy flags" : "is a company-policy flag"}`
        : nPolicy === 1
          ? "1 finding is a company-policy flag"
          : `${nPolicy} findings are company-policy flags`;
  const b = "font-semibold text-fg-2";
  return (
    <Tip
      side="left"
      content={
        <span className="block">
          <span className="block font-medium text-fg">Planted in the demo file (presenter notes — the verifier never reads them)</span>
          <ol className="mt-1.5 list-decimal space-y-0.5 pl-4">
            {seeded.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ol>
          <span className="mt-1.5 block text-fg-3">
            One artwork error can break several clauses.{" "}
            {since.length > 0
              ? `${since.length > 1 ? "Changes" : "Change"} ${andList(since)}, implemented since the file was made, can add findings of ${since.length > 1 ? "their" : "its"} own.`
              : "A text change implemented after the file was made (a new phrase version) can add findings of its own."}
            {ticketed && " This check ran against a job ticket: a mismatch with the ticket is a finding of its own."}
          </span>
          {letters.length > 0 && (
            <span className="mt-1 block text-fg-3">
              {andList(letters)}: company policy, not a regulatory finding
              {ticketed ? "." : " — it follows the rule and symbol packs active in this demo state."}
            </span>
          )}
        </span>
      }
    >
      <p tabIndex={0} className="mx-5 -mt-1 mb-2 flex cursor-help items-start gap-1.5 text-[12px] leading-snug text-fg-3 outline-none">
        <Info className="mt-px size-3.5 shrink-0" />
        <span className="min-w-0">
          {clause > 0 && !ticketed ? (
            <>
              Demo file: its <b className={b}>{plural(seeded.length, "planted error")}</b>
              {since.length > 0 && ` and ${since.length > 1 ? "changes" : "change"} ${andList(since)}`} explain <b className={b}>{explained}</b>
            </>
          ) : (
            <>
              Demo file with <b className={b}>{plural(seeded.length, "planted error")}</b>
              {ticketed && ", checked against a job ticket"}
            </>
          )}
          {flags && `; ${flags}`}
        </span>
      </p>
    </Tip>
  );
}

function VerdictHeader({ result, animateIn }: { result: InspectResult; animateIn: boolean }) {
  const r = result.report;
  const tone = verdictToneOf(r);
  const risk = useSweep(r.risk_score, animateIn);
  const nF = result.findings.length;
  const nA = result.areas.length;
  const VIcon = tone === "pass" ? CircleCheck : tone === "fail" ? OctagonX : TriangleExclamationPoint;
  const status = statusParts(r.regulatory_status);
  return (
    <div className="flex items-center gap-4 border-b border-line px-5 pt-3.5 pb-3.5">
      <RadialGauge value={risk} tone={tone} size={94} label="Risk" sub={r.risk_partial ? "partial" : undefined} className="shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <motion.span
            initial={animateIn ? { opacity: 0, scale: 0.9 } : false}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: GAUGE_DELAY_S, duration: 0.3, ease: ENTER }}
            className="inline-flex"
          >
            <Pill tone={tone} size="lg" icon={<VIcon />}>
              {verdictText(r)}
            </Pill>
          </motion.span>
          {status.main && (
            <span className="min-w-0 truncate text-[12.5px] text-fg-3" title={prose(r.regulatory_status)}>
              {status.main}
              {status.note && <span className="text-warn-2"> · {status.note}</span>}
            </span>
          )}
        </div>
        <div className="mt-2 text-[17px] leading-tight font-semibold tracking-[-0.015em] text-fg">
          {nF === 0 ? (
            "No findings raised"
          ) : (
            <>
              <CountUp value={nF} duration={0.7} /> clause {nF === 1 ? "finding" : "findings"} in <CountUp value={nA} duration={0.7} /> problem{" "}
              {nA === 1 ? "area" : "areas"}
            </>
          )}
        </div>
        <CountsLine counts={r.counts} mdr={r.mdr_23_2} />
      </div>
    </div>
  );
}

/** "non-compliance found (verification incomplete: 20 check(s) not run)" -> main + short note, so it fits one line. */
function statusParts(s: string | null): { main: string; note: string | null } {
  if (!s) return { main: "", note: null };
  const tidy = (t: string) => t.replace(/check\(s\)/g, "checks").replace(/^INCONCLUSIVE\b/, "Inconclusive");
  const m = s.match(/^(.*?)\s*\(verification incomplete: (.+)\)$/);
  return m ? { main: prose(tidy(m[1])), note: tidy(m[2]) } : { main: prose(tidy(s)), note: null };
}

function CountsLine({ counts, mdr }: { counts: Counts; mdr: MdrItems | null }) {
  const items: [number, string][] = [
    [counts.pass, "passed"],
    [counts.na, "not applicable"],
  ];
  if (counts.nc) items.push([counts.nc, "not checked"]);
  if (counts.warn) items.push([counts.warn, "warnings"]);
  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-fg-3">
      {items.map(([n, w]) => (
        <span key={w}>
          <CountUp value={n} duration={0.8} className="font-semibold text-fg-2" /> {w}
        </span>
      ))}
      {mdr && mdr.applicable > 0 && (
        <span title="MDR Annex I 23.2 — information on the label: applicable items present / applicable items. A present item can still fail another clause.">
          MDR Annex I 23.2 items present{" "}
          <b className="tnum font-semibold text-fg-2">
            {mdr.applicable_passed}/{mdr.applicable}
          </b>
        </span>
      )}
    </div>
  );
}

/** The gauge sweeps from 0 to the risk score once, as the pins land; final value at once with reduced motion. */
function useSweep(target: number, run: boolean) {
  const reduce = useReducedMotion();
  const [v, setV] = useState(run && !reduce ? 0 : target);
  useEffect(() => {
    if (!run || reduce) {
      setV(target);
      return;
    }
    setV(0);
    const c = animate(0, target, { duration: 0.95, delay: GAUGE_DELAY_S, ease: ENTER, onUpdate: setV });
    return () => c.stop();
  }, [target, run, reduce]);
  return v;
}

function CommentCard({
  ref,
  area,
  findings,
  active,
  hot,
  onSelect,
  onHover,
  delay,
}: {
  ref: (el: HTMLElement | null) => void;
  area: Area;
  findings: Finding[];
  active: boolean;
  hot: boolean;
  onSelect: () => void;
  onHover: (area: number | null) => void;
  delay: number | null;
}) {
  const lead = findings[0];
  const refs = [...new Map(findings.map((f) => [f.ref, f])).values()];
  return (
    <motion.article
      ref={ref}
      initial={delay != null ? { opacity: 0, x: 22 } : false}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: delay ?? 0, duration: 0.42, ease: ENTER }}
      onMouseEnter={() => onHover(area.id)}
      onMouseLeave={() => onHover(null)}
      className={cn(
        "scroll-my-2 rounded-[10px] border transition-[border-color,background-color,box-shadow] duration-150",
        active
          ? "border-accent-line bg-accent-soft/40 shadow-[0_0_0_3px_var(--color-accent-soft)]"
          : hot
            ? "border-line-3 bg-tint/[.035]"
            : "border-line bg-tint/[.015] hover:border-line-2",
      )}
    >
      <div
        role="button"
        tabIndex={0}
        aria-expanded={active}
        aria-label={`Problem area ${area.letter}: ${area.name}`}
        onClick={onSelect}
        onFocus={() => onHover(area.id)}
        onBlur={() => onHover(null)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onSelect();
          }
        }}
        className="flex cursor-pointer items-start gap-3 rounded-[10px] px-3 py-2 outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <AreaPin area={area} className="mt-[3px] size-[22px] text-[11.5px]" />
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <h4 className="max-w-[62%] shrink-0 truncate text-[13.5px] font-semibold tracking-[-0.006em] text-fg" {...cutTitle(area.name)}>
              {area.name}
            </h4>
            <div className="ml-auto flex min-w-0 items-center justify-end gap-1">
              {refs.slice(0, 1).map((f) => (
                <ClauseChip key={f.ref} refText={f.ref} title={f.title} basis={f.basis} pack={f.pack} focusable={false} short size="sm" />
              ))}
              {refs.length > 1 && (
                <span
                  className="mono inline-flex h-[22px] shrink-0 items-center rounded-md border border-line-2 px-1.5 text-[11.5px] text-fg-3"
                  title={refs.map((f) => f.ref).join("\n")}
                >
                  +{refs.length - 1}
                </span>
              )}
            </div>
          </div>
          <div className="mt-1 flex min-w-0 items-start gap-2 text-[12.5px] leading-[1.45]">
            <SeverityTag severity={area.severity} policy={area.policy_only} className="text-[12px]" />
            <span className="text-fg-4">·</span>
            {lead && (
              // one line while collapsed: the full summary is its tooltip whenever it is cut
              <p className={cn("min-w-0 text-fg-2", !active && "truncate")} {...cutTitle(prose(lead.message))}>
                <Prose text={lead.message} />
              </p>
            )}
          </div>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {active && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.24, ease: ENTER }}
            className="overflow-hidden"
          >
            <ol className="mr-3 mb-3 ml-[45px] space-y-2.5 border-t border-line pt-2.5">
              {findings.map((f) => (
                <li key={f.n}>
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px]">
                    <span className="tnum font-medium text-fg-3">#{f.n}</span>
                    {/* the full reference: it wraps here instead of being cut */}
                    <ClauseChip refText={f.ref} title={f.title} basis={f.basis} pack={f.pack} size="sm" wrap className="max-w-[260px]" />
                    <span className="text-fg-3">{f.basis_short}</span>
                    <SeverityTag severity={f.severity} policy={f.policy} className="ml-auto text-[12px]" />
                  </div>
                  <p className="mt-1 text-[13px] leading-snug text-fg">
                    <Prose text={f.title} />
                  </p>
                  {(findings.length > 1 || f.message !== lead?.message) && (
                    <p className="mt-0.5 text-[12.5px] leading-snug text-fg-3">
                      <Prose text={f.message} />
                    </p>
                  )}
                </li>
              ))}
            </ol>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.article>
  );
}

function NoFindings({ result }: { result: InspectResult }) {
  const r = result.report;
  const clean = r.verdict === "PASS";
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: ENTER, delay: 0.3 }}
      className={cn("rounded-xl border px-4 py-4", clean ? "border-pass/25 bg-pass-soft/50" : "border-line bg-tint/[.02]")}
    >
      <div className="flex items-center gap-2 text-[14px] font-semibold text-fg">
        {clean ? <CircleCheck className="size-4 text-pass-2" /> : <TriangleExclamationPoint className="size-4 text-warn-2" />}
        {clean ? "The Verify agent raised no findings" : "No located findings"}
      </div>
      <p className="mt-1.5 text-[13px] leading-relaxed text-fg-2">
        <span className="tnum">{r.counts.pass}</span> checks passed for <span className="mono text-[12.5px]">{r.variant_id}</span>
        {r.counts.na ? `, ${r.counts.na} not applicable with a recorded justification` : ""}.{" "}
        {result.evidence_ok.length > 0 && `The green outlines on the proof mark the ${plural(result.evidence_ok.length, "verified element")}.`}
      </p>
    </motion.div>
  );
}

function LedgerReceipt({ result }: { result: InspectResult }) {
  const l = result.ledger;
  return (
    <div className="flex items-center gap-2.5 border-t border-line px-5 py-2.5 text-[12.5px] text-fg-3">
      <Receipt className="size-4 shrink-0" />
      <span className="min-w-0 flex-1 truncate">
        {l ? (
          <>
            {l.new ? "Recorded in the ledger as " : "Already in the ledger as "}
            <Link href="/audit-trail" className="font-medium text-fg-2 underline-offset-2 hover:text-accent-2 hover:underline">
              #{l.seq} {l.event}
            </Link>{" "}
            <span className="mono text-[12px]" title={l.hash}>
              {shortHash(l.hash, 6)}
            </span>
          </>
        ) : (
          "Read-only check of a released label — nothing recorded"
        )}
      </span>
      <span className="tnum shrink-0" title="Engine time: load + vision + checks">
        {fmtMs(result.report.timing_ms.total)}
        {result.cached && " · cached"}
      </span>
    </div>
  );
}

/* ------------------------------------------------------------------------------------- other states */

/** Before the first check: what the blind Verify agent does, with the live rule-pack versions. */
export function ReviewIdle({ sources }: { sources?: SourcesView }) {
  const packs = sources?.config.rule_packs ?? {};
  const markets = Object.keys(packs);
  const steps = [
    { icon: <FingerprintPattern />, title: "Identify", text: "Finds the label control number: variant, market and pack level." },
    { icon: <ScanText />, title: "Read", text: "PDF text layer, GS1 DataMatrix and ISO 15223-1 symbols on the 300 dpi raster." },
    { icon: <ListChecks />, title: "Check", text: "Every clause of the market's rule packs; each finding carries its basis." },
    { icon: <Receipt />, title: "Record", text: "One verify record in the hash-chained audit ledger. Released labels are checked read-only." },
  ];
  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto px-5 pt-5 pb-4 [@media(max-height:800px)]:pt-4">
      <h3 className="text-[14.5px] font-semibold tracking-[-0.01em] text-fg">How the blind check reads a proof</h3>
      <p className="mt-1 text-[13px] leading-relaxed text-fg-3">
        The Verify agent gets only the file — not the design data behind it. Each problem it locates becomes a review comment pinned to the
        proof.
      </p>
      <ol className="relative mt-5 space-y-3.5 [@media(max-height:800px)]:mt-3.5 [@media(max-height:800px)]:space-y-2.5">
        <motion.span
          aria-hidden
          className="absolute top-4 bottom-4 left-[15.5px] w-px origin-top bg-line-2"
          initial={{ scaleY: 0 }}
          animate={{ scaleY: 1 }}
          transition={{ duration: 0.6, ease: ENTER, delay: 0.2 }}
        />
        {steps.map((s, i) => (
          <motion.li
            key={s.title}
            className="relative flex gap-3"
            initial={{ opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.4, ease: ENTER, delay: 0.15 + i * 0.07 }}
          >
            <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-card text-accent-2 ring-1 ring-line-2 [&_svg]:size-4">
              {s.icon}
            </span>
            <div className="min-w-0 pt-0.5">
              <div className="text-[13.5px] font-medium text-fg">{s.title}</div>
              <p className="mt-0.5 text-[13px] leading-snug text-fg-3">{s.text}</p>
            </div>
          </motion.li>
        ))}
      </ol>
      {markets.length > 0 ? (
        <div className="mt-auto pt-5 [@media(max-height:800px)]:pt-3.5">
          <div className="label-xs mb-2">Rule packs it checks against</div>
          <ul className="divide-y divide-line rounded-lg border border-line">
            {markets.map((m) => (
              <li key={m} className="grid grid-cols-[30px_minmax(0,1fr)] items-baseline gap-2 px-3 py-2 [@media(max-height:800px)]:py-1.5">
                <span className="text-[12.5px] font-medium text-fg-2">{m}</span>
                <span className="mono flex flex-wrap gap-x-2.5 gap-y-0.5 text-[11.5px] text-fg-3">
                  {Object.entries(packs[m]).map(([k, v]) => (
                    <span key={k} className="whitespace-nowrap">
                      {k} <span className="text-fg-2">{v}</span>
                    </span>
                  ))}
                  {sources?.config.symbol_packs[m] && <span className="whitespace-nowrap">{packLabel(sources.config.symbol_packs[m])}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="mt-auto space-y-2 pt-5" aria-hidden>
          <Skeleton className="h-3 w-40" />
          <Skeleton className="h-[108px] w-full rounded-lg" />
        </div>
      )}
    </div>
  );
}

/** While the job runs: the live job (timer, ledger record) and the shape of the comments to come. */
export function ReviewChecking({ job, title, note }: { job: JobView | null; title: string; note?: React.ReactNode }) {
  return (
    <div className="flex h-full min-h-0 flex-col gap-3 p-4" aria-busy="true">
      {job ? (
        <JobProgress
          job={job}
          title={title}
          expectedSeconds={1.4}
          maxRecords={2}
          doneText={(job.result as { cached?: boolean } | null)?.cached ? "cached result — placing the pins" : "done — placing the pins"}
        />
      ) : (
        <div className="flex h-[54px] items-center gap-3 rounded-xl border border-accent-line bg-card px-4 text-[13.5px] font-medium text-fg">
          <Spinner className="size-4 text-accent" />
          {title}
        </div>
      )}
      {note && <p className="px-1 text-[12.5px] leading-snug text-fg-3">{note}</p>}
      <div className="space-y-1.5" aria-hidden>
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="flex gap-3 rounded-[10px] border border-line px-3 py-3" style={{ opacity: 1 - i * 0.22 }}>
            <Skeleton className="size-[22px] rounded-full" />
            <div className="flex-1 space-y-2">
              <div className="flex justify-between gap-3">
                <Skeleton className="h-3.5 w-2/5" />
                <Skeleton className="h-3.5 w-24" />
              </div>
              <Skeleton className="h-3 w-11/12" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Busy / refused / failed: one plain explanation and the way forward. */
export function ReviewNotice({
  tone,
  title,
  children,
  actions,
  icon,
}: {
  tone: "info" | "warn" | "fail";
  title: React.ReactNode;
  children?: React.ReactNode;
  actions?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <motion.div
      className="flex h-full min-h-0 flex-col gap-3 p-4"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: ENTER }}
    >
      <Callout tone={tone} title={title} icon={icon}>
        {children}
      </Callout>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </motion.div>
  );
}
