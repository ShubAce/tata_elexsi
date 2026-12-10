import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export type StepState = "done" | "now" | "todo" | "fail";

/**
 * Horizontal process stepper (e.g. Notice -> Impact -> Approve -> Recompile -> Verify).
 * done = cyan check, now = gold pulsing ring, todo = faint number, fail = red.
 */
export function Steps({
  steps,
  className,
}: {
  steps: { label: React.ReactNode; sub?: React.ReactNode; state: StepState }[];
  className?: string;
}) {
  return (
    <ol className={cn("flex w-full items-start", className)}>
      {steps.map((s, i) => (
        <li key={i} className="relative flex min-w-0 flex-1 flex-col items-center text-center">
          {i > 0 && (
            <span
              className={cn(
                "absolute top-[13px] right-1/2 h-px w-full",
                s.state === "todo" ? "bg-line-2" : "bg-[linear-gradient(90deg,rgb(34_184_240/.65),rgb(34_184_240/.35))]",
              )}
              aria-hidden
            />
          )}
          <span
            className={cn(
              "relative z-[1] grid size-[27px] place-items-center rounded-full text-[12px] font-semibold ring-1 transition-all",
              s.state === "done" && "bg-[color-mix(in_srgb,var(--color-accent)_16%,var(--color-card))] text-accent-2 ring-accent/50",
              s.state === "now" && "bg-[color-mix(in_srgb,var(--color-gold)_16%,var(--color-card))] text-gold-2 ring-gold/70 shadow-[0_0_0_4px_rgb(244_169_12/.12),0_0_18px_-2px_rgb(244_169_12/.55)]",
              s.state === "todo" && "bg-card text-fg-4 ring-line-2",
              s.state === "fail" && "bg-fail-soft text-fail-2 ring-fail/60",
            )}
          >
            {s.state === "done" ? <Check className="size-3.5" strokeWidth={3} /> : i + 1}
          </span>
          <span className={cn("mt-2.5 px-2 text-[13px] font-medium", s.state === "todo" ? "text-fg-3" : "text-fg")}>{s.label}</span>
          {s.sub && <span className="mt-0.5 px-2 text-[12px] leading-snug text-fg-3">{s.sub}</span>}
        </li>
      ))}
    </ol>
  );
}
