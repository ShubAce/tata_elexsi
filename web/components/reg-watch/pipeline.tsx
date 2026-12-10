"use client";

import { motion } from "motion/react";
import { Check, Minus } from "lucide-react";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

export type StageState = "done" | "now" | "running" | "todo" | "skip";

export interface Stage {
  key: string;
  label: string;
  state: StageState;
  fact?: React.ReactNode;
  /** short UTC time of the ledger record that completed the stage */
  time?: string | null;
  /** section to scroll to when the stage is clicked */
  target?: string;
}

const SPRING = { type: "spring", stiffness: 500, damping: 40 } as const;

function StageIcon({ state, n }: { state: StageState; n: number }) {
  const base = "grid size-5 shrink-0 place-items-center rounded-full text-[10.5px] font-semibold tnum";
  if (state === "done")
    return (
      <span key="done" className={cn(base, "animate-pop-in bg-accent-soft text-accent-2 ring-1 ring-accent/45")}>
        <Check className="size-3" strokeWidth={3} />
      </span>
    );
  if (state === "now") return <span className={cn(base, "animate-pulse-dot bg-gold-soft text-gold-2 ring-1 ring-gold/70")}>{n}</span>;
  if (state === "running")
    return (
      <span className={base}>
        <Spinner className="size-4 text-accent" />
      </span>
    );
  if (state === "skip")
    return (
      <span className={cn(base, "border border-dashed border-line-3 text-fg-4")}>
        <Minus className="size-3" />
      </span>
    );
  return <span className={cn(base, "text-fg-3 ring-1 ring-line-2")}>{n}</span>;
}

/**
 * The change pipeline across the top of the page: Notice -> Rule delta -> Impact -> Approve -> Recompile & verify ->
 * Release. Each stage carries the fact that completed it; the current stage is gold (its marker glides to the next
 * stage as the flow moves on), a running one cyan. Clicking a stage scrolls to its section.
 */
export function Pipeline({ stages, onSelect, className }: { stages: Stage[]; onSelect?: (target: string) => void; className?: string }) {
  return (
    <ol aria-label="Change pipeline" className={cn("card grid grid-cols-3 overflow-hidden lg:grid-cols-6", className)}>
      {stages.map((s, i) => {
        const muted = s.state === "todo" || s.state === "skip";
        const tip = s.time ? `${s.label} · ${typeof s.fact === "string" ? `${s.fact} · ` : ""}${s.time} UTC (ledger)` : undefined;
        const body = (
          <>
            <div className="flex min-w-0 items-center gap-2">
              <StageIcon state={s.state} n={i + 1} />
              <span className={cn("truncate text-[13px] font-medium", muted ? "text-fg-3" : "text-fg")}>{s.label}</span>
            </div>
            <div
              className={cn(
                "mt-1 truncate pl-7 text-[12.5px]",
                s.state === "now" ? "text-gold-2" : s.state === "running" ? "text-accent-2" : s.state === "done" ? "text-fg-2" : "text-fg-3",
              )}
            >
              {s.fact ?? "–"}
            </div>
          </>
        );
        return (
          <li
            key={s.key}
            aria-current={s.state === "now" ? "step" : undefined}
            className={cn(
              "relative min-w-0",
              i > 0 && "border-l border-line max-lg:[&:nth-child(4)]:border-l-0",
              i > 2 && "max-lg:border-t max-lg:border-t-line",
            )}
          >
            {/* the gliding highlight of the current stage (gold) or the running one (cyan) */}
            {(s.state === "now" || s.state === "running") && (
              <motion.span
                layoutId="rw-stage-now"
                transition={SPRING}
                aria-hidden
                className={cn(
                  "pointer-events-none absolute inset-0 bg-linear-to-b to-transparent",
                  s.state === "now" ? "from-gold-soft" : "from-accent-soft",
                )}
              >
                <span className={cn("absolute inset-x-0 top-0 h-[2px] overflow-hidden", s.state === "now" ? "bg-gold shadow-glow-gold" : "bg-accent/25")}>
                  {s.state === "running" && <span className="absolute inset-y-0 left-0 w-2/5 animate-progress bg-linear-to-r from-transparent via-accent to-transparent" />}
                </span>
              </motion.span>
            )}
            {s.state === "done" && <span aria-hidden className="absolute inset-x-0 top-0 h-[2px] bg-accent/55" />}
            {s.state === "todo" && <span aria-hidden className="absolute inset-x-0 top-0 h-[2px] bg-line-2" />}
            {onSelect && s.target ? (
              <button
                type="button"
                title={tip}
                onClick={() => onSelect(s.target!)}
                className="relative block w-full cursor-pointer px-4 pt-3 pb-2.5 text-left transition-colors hover:bg-tint/[.025] focus-visible:outline-offset-[-2px] max-2xl:px-3"
              >
                {body}
              </button>
            ) : (
              <div className="relative px-4 pt-3 pb-2.5 max-2xl:px-3" title={tip}>
                {body}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
