"use client";

import { AnimatePresence, motion } from "motion/react";
import { ChevronRight, CircleCheck, Lock, RefreshCw, Signature } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ESignDialog } from "@/components/ui/esign-dialog";
import { Hash } from "@/components/ui/hash";
import { JobProgress } from "@/components/ui/job-progress";
import { Spinner } from "@/components/ui/spinner";
import { ledgerSummary, marketCounts, packLabel, plural, secText, tidyLedgerText } from "@/lib/text";
import type { JobView } from "@/lib/types";
import { cn } from "@/lib/utils";
import { IsoText } from "./audit";
import { hms } from "./format";
import type { ChangeView, SignatureView } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
export type GateState = "locked" | "ready" | "running" | "done";

/**
 * The recompile job as people follow it: per-step counts from the ledger (n / 15 compiled, n / 15 verified) instead of
 * a bar that guesses, the step that runs while no record lands named (compiling, checking, re-checking the released
 * labels and the redlines), seconds to one decimal and tidy ledger lines.
 */
function implementView(job: JobView, n: number): JobView {
  const running = job.status === "running";
  const at = (ev: string) => job.progress.find((p) => p.event === ev);
  const done = job.records.find((r) => r.event === "change_implemented");
  const total = (done?.payload?.timing_s as Record<string, number> | undefined)?.total;
  const impact = job.records.find((r) => r.event === "impact_assessed")?.payload;
  const progress = job.progress.map((p) => {
    if (p.event === "impact_assessed" && typeof impact?.variant_count === "number") {
      const mk = marketCounts(impact.by_market, ", ");
      return { ...p, text: `Impact agent: ${plural(impact.variant_count, "affected label")}${mk ? ` (${mk})` : ""}` };
    }
    if (p.event === "compile") return { ...p, text: `Design agent: ${Math.min(p.count, n)} / ${n} new label versions compiled` };
    if (p.event === "verify") return { ...p, text: `Verify agent (blind): ${Math.min(p.count, n)} / ${n} new versions verified` };
    if (p.event === "change_implemented") return { ...p, text: `Done: ${plural(n, "label")} · machine time ${secText(total)}` };
    return { ...p, text: tidyLedgerText(p.text) };
  });
  // the engine writes each step's records when the step ends: name the step that runs meanwhile, so the spinner never
  // sits on a step that is already done
  if (running) {
    const compiled = at("compile")?.count ?? 0;
    const verified = at("verify")?.count ?? 0;
    if (!at("compile") && at("impact_assessed")) {
      progress.push({ event: "compile-running", text: `Design agent: compiling ${n} new label versions`, count: 0 });
    } else if (compiled >= n && !at("verify")) {
      progress.push({ event: "verify-running", text: `Verify agent (blind): checking ${n} new versions`, count: 0 });
    } else if (verified >= n && !at("redline")) {
      progress.push({ event: "reverify-redline", text: `Re-checking the ${n} released labels under the new pack, then ${n} redlines`, count: 0 });
    }
  }
  return { ...job, progress, records: job.records.map((r) => ({ ...r, summary: ledgerSummary(r) })) };
}

/** Gate 2's expected machine time, with its basis (the median of the measured showcase runs on an idle laptop); the
 *  same run can take about twice as long while other heavy programs share the machine, as the result may then show. */
function implementEstimate(e: ChangeView["estimates"]) {
  const s = Math.round(e.implement_s);
  const busy = "; longer while other heavy programs run.";
  if (e.implement_basis === "median") return `About ${s} s on an idle laptop (measured median)${busy}`;
  if (e.implement_basis === "measured") return `About ${s} s on an idle laptop (measured)${busy}`;
  return `About ${s} s (typical).`;
}

/** "e-sign", "e-signs", "e-signature" never break at their hyphen ("e-" / "signs"). */
function Nb({ children }: { children: React.ReactNode }) {
  return <span className="whitespace-nowrap">{children}</span>;
}

/** A human sign-off: a gold seal that draws itself (circle, then the check). */
function Seal({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 28 28" className={cn("size-7 text-gold-2", className)} aria-hidden>
      <motion.circle
        cx="14"
        cy="14"
        r="12"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        initial={{ pathLength: 0, rotate: -90 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 0.5, ease: EASE }}
        style={{ originX: "50%", originY: "50%" }}
      />
      <motion.path
        d="M9 14.6l3.3 3.3L19.2 11"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ delay: 0.38, duration: 0.3, ease: EASE }}
      />
    </svg>
  );
}

function Node({ n, state, human }: { n: number; state: GateState; human: boolean }) {
  if (state === "done")
    return human ? (
      <Seal />
    ) : (
      <span className="grid size-7 animate-pop-in place-items-center rounded-full bg-accent-soft text-accent-2 ring-1 ring-accent/45">
        <CircleCheck className="size-4" />
      </span>
    );
  if (state === "running")
    return (
      <span className="grid size-7 place-items-center rounded-full bg-accent-soft ring-1 ring-accent/45">
        <Spinner className="size-4 text-accent" />
      </span>
    );
  if (state === "ready")
    return (
      <span className="grid size-7 animate-pulse-dot place-items-center rounded-full bg-gold-soft text-[12.5px] font-semibold text-gold-2 ring-1 ring-gold/70">
        {n}
      </span>
    );
  return (
    <span className="grid size-7 place-items-center rounded-full text-fg-3 ring-1 ring-line-2">
      <Lock className="size-3.5" />
    </span>
  );
}

function SignedBy({ s }: { s: SignatureView }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="grid size-7 shrink-0 place-items-center rounded-full bg-gold-soft text-[10.5px] font-semibold text-gold-2 ring-1 ring-gold/30">
        {(s.role ?? "?")
          .split(/\s+/)
          .map((w) => w[0])
          .join("")
          .slice(0, 2)}
      </span>
      <div className="min-w-0 text-[12.5px] leading-snug">
        <div className="truncate text-fg">{s.signed_by}</div>
        <div className="truncate text-fg-3">
          {tidyLedgerText(s.meaning)} · <span className="tnum">{hms(s.signed_at)}</span> UTC · <span className="mono">#{s.seq}</span>
        </div>
      </div>
    </div>
  );
}

function GateCard({
  n,
  title,
  who,
  children,
  state,
  human,
  action,
  done,
  lockedHint,
}: {
  n: number;
  title: string;
  who: React.ReactNode;
  children: React.ReactNode;
  state: GateState;
  human: boolean;
  action: React.ReactNode;
  done: React.ReactNode;
  lockedHint: React.ReactNode;
}) {
  return (
    <motion.div
      layout="position"
      className={cn(
        "relative flex h-full min-w-0 flex-col rounded-lg border p-5 transition-[border-color,box-shadow,background-color] duration-500",
        state === "ready" ? "card-gold" : "card",
        state === "running" && "border-accent/35 shadow-glow-accent",
      )}
      data-gate={n}
      data-state={state}
    >
      <div className="flex items-start gap-3">
        <Node n={n} state={state} human={human} />
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className={cn("text-[14.5px] leading-6 font-semibold tracking-[-0.01em]", state === "locked" ? "text-fg-2" : "text-fg")}>{title}</h3>
            <span
              className={cn(
                "shrink-0 text-[11.5px] font-medium tracking-[.04em] uppercase",
                state === "done" ? "text-fg-3" : state === "ready" ? "text-gold-2" : state === "running" ? "text-accent-2" : "text-fg-4",
              )}
            >
              {state === "done" ? "done" : state === "ready" ? "your turn" : state === "running" ? "running" : "locked"}
            </span>
          </div>
          <div className="text-[12.5px] text-fg-3">{who}</div>
        </div>
      </div>
      <p className={cn("mt-3 text-[13px] leading-relaxed", state === "locked" ? "text-fg-3" : "text-fg-2")}>{children}</p>
      <div className="mt-auto pt-4">
        <AnimatePresence mode="wait" initial={false}>
          {state === "done" ? (
            <motion.div key="done" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: EASE }} className="space-y-2.5 border-t border-line pt-3.5">
              {done}
            </motion.div>
          ) : (
            <motion.div key="act" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
              {action}
              {state === "locked" && <p className="mt-2 text-[12px] text-fg-3">{lockedHint}</p>}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

/** The rail between two gates: fills cyan once the gate on its left is done. */
function Rail({ on }: { on: boolean }) {
  return (
    <span aria-hidden className="absolute top-[34px] -right-4 z-[1] hidden w-4 items-center lg:flex">
      <span className="relative h-px w-full overflow-hidden bg-line-3">
        <motion.span
          className="absolute inset-0 origin-left bg-accent"
          initial={false}
          animate={{ scaleX: on ? 1 : 0 }}
          transition={{ duration: 0.5, ease: EASE }}
        />
      </span>
      <ChevronRight className={cn("-ml-2 size-3.5 transition-colors duration-500", on ? "text-accent-2" : "text-fg-4")} />
    </span>
  );
}

/**
 * Human gates: AI proposes, rules verify, people approve. Three sequential gates (locked until the previous one is
 * done): RA e-signs CO-0001 -> the engine recompiles and verifies blind (background job) -> RA + QA e-sign and release.
 */
export function Gates({
  change,
  job,
  starting,
  busyLabel,
  onApprove,
  onImplement,
  onRelease,
}: {
  change: ChangeView;
  job: JobView | null;
  starting: boolean;
  busyLabel: string | null;
  onApprove: () => Promise<unknown>;
  onImplement: () => void;
  onRelease: () => Promise<unknown>;
}) {
  const [sign, setSign] = useState<null | "co" | "release">(null);
  const f = change.facts;
  const imp = change.impact;
  const n = imp?.variant_count ?? change.result?.variants ?? 15;
  // the job has finished but the change view has not caught up yet: keep gate 2 busy for that moment instead of
  // flashing "your turn" with an enabled button (bounded, in case the refresh never lands)
  const settling =
    job?.status === "done" && !f.implemented && Date.now() / 1000 - (job.started + job.elapsed_s) < 20;
  const running = starting || job?.status === "running" || settling;
  const g1: GateState = f.approved ? "done" : f.stage === "approve" ? "ready" : "locked";
  const g2: GateState = f.implemented ? "done" : running ? "running" : f.stage === "implement" ? "ready" : "locked";
  const g3: GateState = f.released ? "done" : f.stage === "release" ? "ready" : "locked";
  const r = change.result;
  const relSigs = change.release.filter((s) => s.event === "approved");
  const relRec = change.release.find((s) => s.event === "released");
  const busy = busyLabel ? `“${busyLabel}” is running — one engine writer at a time.` : null;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="relative">
          <GateCard
            n={1}
            title={`Approve ${change.co.id}`}
            who={
              <>
                Regulatory Affairs · <Nb>e-signature</Nb>
              </>
            }
            state={g1}
            human
            lockedHint="Unlocks when the notice is analysed and its impact is traced."
            action={
              <Button
                variant={g1 === "ready" ? "gold" : "secondary"}
                className="w-full"
                icon={<Signature className="size-4" />}
                disabled={g1 !== "ready" || !!busyLabel}
                onClick={() => setSign("co")}
                data-testid="rw-approve"
              >
                Approve {change.co.id}
              </Button>
            }
            done={change.co_signature ? <SignedBy s={change.co_signature} /> : <p className="text-[12.5px] text-fg-3">Approved {change.co.approved_at_utc ? `${hms(change.co.approved_at_utc)} UTC` : ""}</p>}
          >
            RA reviews the validated delta and its impact, then <Nb>e-signs</Nb> the change order. The signature binds the
            delta{change.co.approval_sha256 ? " (sha256 below)" : ""} and authorises the recompile.
          </GateCard>
          <Rail on={g1 === "done"} />
        </div>

        <div className="relative">
          <GateCard
            n={2}
            title="Recompile & verify"
            who="Design agent + Verify agent (blind)"
            state={g2}
            human={false}
            lockedHint={
              <>
                Unlocks after RA <Nb>e-signs</Nb> {change.co.id}.
              </>
            }
            action={
              <Button
                variant={g2 === "ready" ? "gold" : "secondary"}
                className="w-full"
                icon={<RefreshCw className="size-4" />}
                loading={running}
                disabled={g2 !== "ready" || !!busyLabel}
                onClick={onImplement}
                data-testid="rw-implement"
              >
                Recompile & verify {n} labels
              </Button>
            }
            done={
              r ? (
                <div className="space-y-1.5 text-[12.5px]">
                  <div className="text-fg">
                    <span className="tnum font-semibold">{r.compiled}</span> × {r.new_versions.join(", ")} compiled ·{" "}
                    <span className="tnum font-semibold text-pass-2">{r.verdicts.PASS ?? 0}</span> <span className="text-pass-2">PASS</span>
                  </div>
                  <div className="text-fg-3">
                    {secText(r.total_s)} machine time · ledger{" "}
                    <span className="mono">
                      #{f.at.implemented?.seq ?? "–"}
                    </span>{" "}
                    · {hms(f.at.implemented?.ts)} UTC
                  </div>
                </div>
              ) : null
            }
          >
            The Design agent recompiles every affected label as a new version; the Verify agent checks each one blind;
            redlines are generated. {implementEstimate(change.estimates)}
          </GateCard>
          <Rail on={g2 === "done"} />
        </div>

        <GateCard
          n={3}
          title="Approve & release"
          who={
            <>
              RA + QA · two <Nb>e-signatures</Nb>
            </>
          }
          state={g3}
          human
          lockedHint="Unlocks when the new versions are compiled and verified."
          action={
            <Button
              variant={g3 === "ready" ? "gold" : "secondary"}
              className="w-full"
              icon={<Signature className="size-4" />}
              disabled={g3 !== "ready" || !!busyLabel}
              onClick={() => setSign("release")}
              data-testid="rw-release"
            >
              Approve & release
            </Button>
          }
          done={
            <>
              {relSigs.map((s) => (
                <SignedBy key={s.seq} s={s} />
              ))}
              {relRec && (
                <p className="text-[12px] text-fg-3">
                  Released <span className="tnum">{hms(relRec.ts)}</span> UTC · <span className="mono">#{relRec.seq}</span> · {relRec.variants} label versions
                </p>
              )}
            </>
          }
        >
          RA and QA <Nb>e-sign</Nb> the {n} new label versions — each signature bound to the label PDF&apos;s sha256 — and
          the labels are released.
        </GateCard>
      </div>

      {busy && (g1 === "ready" || g2 === "ready" || g3 === "ready") && <p className="text-[12.5px] text-fg-3">{busy}</p>}
      {g1 === "done" && change.co.approval_sha256 && (
        <p className="flex flex-wrap items-center gap-2 text-[12px] text-fg-3">
          {change.co.id} approval bound to sha256 <Hash value={change.co.approval_sha256} />
        </p>
      )}

      <AnimatePresence initial={false}>
        {job && (
          <motion.div
            key={job.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.35, ease: EASE }}
          >
            {/* live per-step counts; no time-based bar that parks short of the end */}
            <JobProgress
              job={implementView(job, n)}
              title={`Recompile & verify ${n} labels · change C1`}
              maxRecords={6}
              doneText={job.status === "done" && r ? `in ${secText(job.elapsed_s)} wall time` : undefined}
            />
          </motion.div>
        )}
      </AnimatePresence>

      <ESignDialog
        open={sign === "co"}
        onOpenChange={(v) => setSign(v ? "co" : null)}
        title={`Approve change order ${change.co.id}`}
        meaning={
          <>
            RA approves the validated rule delta of {change.notice_id} and change order {change.co.id}: new EU label versions adopt{" "}
            {/* a pack id never breaks at its hyphen ("ISO 15223-" / "1:2021+A1:2025") */}
            {imp?.to_pack ? <span className="whitespace-nowrap">{packLabel(imp.to_pack)}</span> : "the amended symbol pack"} (EU REP).
          </>
        }
        signers={change.signers.co.map((s) => ({ name: s.name, role: s.role }))}
        confirmLabel={`Sign & approve ${change.co.id}`}
        onSign={onApprove}
      >
        <div className="space-y-2 rounded-lg border border-line bg-tint/[.02] px-3.5 py-3 text-[13px]">
          <div className="font-medium text-fg">
            {/* the stored title as it is; its ISO number ("ISO 15223-1:2021/Amd 1:2025") stays on one line */}
            <IsoText text={change.co.title} />
          </div>
          <div className="text-fg-2">
            {imp ? (
              <>
                <span className="tnum font-medium text-fg">{imp.variant_count}</span> of <span className="tnum">{imp.total}</span> labels · {imp.market} only · element{" "}
                <span className="mono text-[12px]">{Object.keys(imp.element_types)[0]}</span>
              </>
            ) : (
              "Impact not traced yet"
            )}
          </div>
          {imp?.stock && (
            <div className="text-fg-3">
              Stock: {imp.stock.labels_on_hand.toLocaleString("en-US")} labels may be used up until {imp.stock.use_up_until ?? "–"} (to be confirmed by RA) — no scrap.
            </div>
          )}
        </div>
      </ESignDialog>

      <ESignDialog
        open={sign === "release"}
        onOpenChange={(v) => setSign(v ? "release" : null)}
        title={`Approve & release ${n} label versions`}
        meaning={`RA and QA approve the ${n} new EU label versions of change C1 (${change.co.id}); each signature is bound to the PDF sha256 of the label, then the labels are released.`}
        signers={change.signers.release.map((s) => ({ name: s.name, role: s.role }))}
        confirmLabel="Sign & release"
        onSign={onRelease}
      >
        {r && (
          <div className="space-y-1.5 rounded-lg border border-line bg-tint/[.02] px-3.5 py-3 text-[13px] text-fg-2">
            <div>
              <span className="tnum font-medium text-fg">{r.compiled}</span> × {r.new_versions.join(", ")} ·{" "}
              <span className="tnum font-medium text-pass-2">{r.verdicts.PASS ?? 0} PASS</span> (blind verification) · {r.redlines.length} redlines
            </div>
            {r.reverified.policy_only ? (
              <div className="text-fg-3">
                The {r.reverified.count} released {r.reverified.version ?? "v1"} labels may stay in use until {r.reverified.use_up_until ?? "the end of the transition"} (to
                be confirmed by RA) · company policy: new prints use EU REP.
              </div>
            ) : (
              r.reverified.notes[0] && <div className="text-fg-3">Released {r.reverified.version ?? "v1"} under the new pack: {tidyLedgerText(r.reverified.notes[0])}.</div>
            )}
          </div>
        )}
      </ESignDialog>
    </div>
  );
}
