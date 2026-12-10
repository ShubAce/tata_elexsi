import { cn } from "@/lib/utils";

const COLOR = { pass: "text-pass-2", fail: "text-fail-2", warn: "text-warn-2", info: "text-accent", gold: "text-gold", neutral: "text-fg-3" } as const;

/** Small status dot; ``live`` adds a soft pulse (running jobs, online model). */
export function StatusDot({ tone = "pass", live, className }: { tone?: keyof typeof COLOR; live?: boolean; className?: string }) {
  return (
    <span className={cn("relative inline-flex size-2 shrink-0 rounded-full bg-current", COLOR[tone], live && "animate-pulse-dot", className)} aria-hidden />
  );
}
