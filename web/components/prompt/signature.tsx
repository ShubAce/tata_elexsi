"use client";

import { useReducedMotion } from "motion/react";
import { ChevronRight, Sparkles } from "lucide-react";
import { useState } from "react";
import { Card } from "@/components/ui/card";
import type { JobView } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Composer } from "./composer";
import { ColumnHead, GatePanel, RequestPanel, stepTime, useRevealClock, useRevealPlan } from "./decision";
import { jobModelName } from "@/components/model/meta";
import { useDemoState } from "@/components/shell/studio-context";
import { expectedSeconds } from "./model-chip";
import { RegisterList, type CoMark } from "./register";
import type { ChangeOrder, Decision, Example } from "./types";

function ExampleChips({ items, value, onPick, disabled }: { items: Example[]; value: string; onPick: (t: string) => void; disabled?: boolean }) {
  return (
    <div className="mt-3 flex flex-wrap items-center gap-1.5">
      <span className="mr-0.5 text-[12px] text-fg-3">Try</span>
      {items.map((x) => {
        const on = x.text === value.trim();
        return (
          <button
            key={x.id}
            type="button"
            disabled={disabled}
            title={`${x.hint} — “${x.text}”`}
            onClick={() => onPick(x.text)}
            className={cn(
              "h-7 cursor-pointer rounded-full border px-2.5 text-[12.5px] font-medium transition-[background-color,border-color,color,transform] duration-150 active:scale-[.96] disabled:cursor-not-allowed disabled:opacity-50",
              on ? "border-accent-line bg-accent-soft text-fg" : "border-line-2 bg-tint/[.02] text-fg-2 hover:border-line-3 hover:bg-tint/[.05] hover:text-fg",
            )}
          >
            {x.label}
          </button>
        );
      })}
    </div>
  );
}

/** chevron on the hairline between two columns of the flow */
function Joint({ lit }: { lit: boolean }) {
  return (
    <span
      aria-hidden
      className={cn(
        "absolute top-0.5 -left-[11px] z-[1] hidden size-[21px] place-items-center rounded-full bg-card ring-1 transition-colors duration-300 xl:grid",
        lit ? "text-accent-2 ring-accent-line" : "text-fg-4 ring-line-2",
      )}
    >
      <ChevronRight className="size-3" strokeWidth={2.6} />
    </span>
  );
}

export type FlowState = "idle" | "running" | "failed" | "done";

/**
 * THE signature of the page: one lit card, three steps left to right -
 * 1 Your words (composer, examples, the QMS register) -> 2 Change request (the prompt with every grounded value
 * highlighted, the structured request typing in field by field) -> 3 QMS gate (rules light up in order, the scope
 * locks against the approved change order, the verdict lands). Choreographed once per new decision (interruptible);
 * reduced motion shows the final state at once.
 */
export function Signature({
  register,
  examples,
  current,
  fresh,
  onRevealed,
  text,
  setText,
  onInterpret,
  job,
  launching,
  provider,
  c2Status,
  onUseSuggestion,
  onGoC2,
  onOpenJson,
}: {
  register: ChangeOrder[];
  examples: Example[];
  current: Decision | null;
  /** id of a decision that just arrived (plays the reveal) */
  fresh: string | null;
  onRevealed: () => void;
  text: string;
  setText: (t: string) => void;
  onInterpret: () => void;
  job: JobView | null;
  /** the interpretation was requested; its job has not reported yet */
  launching?: boolean;
  provider: string;
  c2Status?: string;
  onUseSuggestion: (t: string) => void;
  onGoC2: () => void;
  onOpenJson: () => void;
}) {
  const reduce = useReducedMotion();
  const { data: demo } = useDemoState();
  const state: FlowState = job?.status === "running" ? "running" : job && job.status !== "done" ? "failed" : current ? "done" : "idle";
  const d = state === "done" ? current : null;
  const play = !!d && fresh === d.id && !reduce;
  const plan = useRevealPlan(d);
  const t = useRevealClock(play, plan.total, d?.id ?? null, onRevealed);
  const [hot, setHot] = useState<string | null>(null);

  const verdictShown = !!d && t >= plan.verdictAt;
  let mark: CoMark = null;
  if (d?.change_order && d.change_order_known) {
    if (verdictShown)
      mark = d.accepted
        ? { id: d.change_order, state: "locked", note: "scope locked" }
        : { id: d.change_order, state: "refused", note: d.refusal === "co_not_approved" ? "not approved" : d.refusal === "scope_mismatch" ? "outside scope" : "refused" };
    else if (t >= stepTime(2)) mark = { id: d.change_order, state: "checking", note: "checking…" };
  }

  return (
    <Card variant="lit" pad="none" className="overflow-visible">
      <div className="grid gap-x-12 gap-y-7 p-5 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.12fr)] xl:gap-x-0">
        {/* 1 · your words */}
        <div className="min-w-0 lg:col-span-2 xl:col-span-1 xl:pr-6">
          <ColumnHead n={1} title="Your words" lit={state !== "idle"} aside="plain language" />
          <Composer
            id="prompt-request"
            label="Change request in plain language"
            value={text}
            onChange={setText}
            onSubmit={onInterpret}
            busy={state === "running" || launching}
            rows={3}
            kbd={false}
            submitLabel="Interpret"
            submitIcon={<Sparkles className="size-4" />}
            placeholder="e.g. Implement approved change CO-0002: extend shelf life from 36 to 60 months"
          />
          <ExampleChips items={examples} value={text} onPick={(x) => setText(x)} disabled={state === "running" || launching} />
          <RegisterList items={register} mark={mark} className="mt-5" />
        </div>

        {/* 2 · change request */}
        <div className="relative min-w-0 xl:border-l xl:border-line xl:px-6">
          <Joint lit={state !== "idle"} />
          <RequestPanel
            d={d}
            state={state}
            t={t}
            hot={hot}
            setHot={setHot}
            job={job}
            jobTitle={`Author agent · ${jobModelName(provider, demo)}`}
            expectedSeconds={expectedSeconds(provider, "interpret", demo)}
            onOpenJson={onOpenJson}
          />
        </div>

        {/* 3 · QMS gate */}
        <div className="relative min-w-0 xl:border-l xl:border-line xl:pl-6">
          <Joint lit={!!d && t >= stepTime(0)} />
          <GatePanel d={d} state={state} t={t} plan={plan} c2Status={c2Status} onUseSuggestion={onUseSuggestion} onGoC2={onGoC2} onOpenJson={onOpenJson} />
        </div>
      </div>
    </Card>
  );
}

