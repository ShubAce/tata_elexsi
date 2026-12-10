import { cn } from "@/lib/utils";
import type { Tone } from "@/lib/types";

const DOT: Record<Tone, string> = {
  pass: "bg-pass-2 shadow-[0_0_0_4px_rgb(16_183_127/.15)]",
  fail: "bg-fail-2 shadow-[0_0_0_4px_rgb(239_71_87/.15)]",
  warn: "bg-warn-2 shadow-[0_0_0_4px_rgb(240_138_36/.15)]",
  info: "bg-accent shadow-[0_0_0_4px_rgb(34_184_240/.15)]",
  gold: "bg-gold shadow-[0_0_0_4px_rgb(244_169_12/.18)]",
  navy: "bg-fg-2 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-tint)_6%,transparent)]",
  neutral: "bg-fg-3 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-tint)_5%,transparent)]",
};

export interface TimelineItem {
  key: string;
  title: React.ReactNode;
  meta?: React.ReactNode;
  body?: React.ReactNode;
  tone?: Tone;
  icon?: React.ReactNode;
}

/** Vertical timeline / activity feed (audit events, approvals, change history). */
export function Timeline({ items, className }: { items: TimelineItem[]; className?: string }) {
  return (
    <ol className={cn("relative", className)}>
      {items.map((it, i) => (
        <li key={it.key} className="relative flex gap-3.5 pb-5 last:pb-0">
          {i < items.length - 1 && <span className="absolute top-5 bottom-0 left-[9.5px] w-px bg-line-2" aria-hidden />}
          <span className="relative mt-1 grid size-5 shrink-0 place-items-center">
            {it.icon ? (
              <span className="grid size-5 place-items-center rounded-full bg-raised text-fg-2 ring-1 ring-line-2 [&_svg]:size-3">{it.icon}</span>
            ) : (
              <i className={cn("size-2 rounded-full", DOT[it.tone ?? "neutral"])} />
            )}
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
              <div className="min-w-0 text-[13.5px] font-medium text-fg">{it.title}</div>
              {it.meta && <div className="shrink-0 text-[12px] text-fg-3">{it.meta}</div>}
            </div>
            {it.body && <div className="mt-1 text-[13px] leading-snug text-fg-2">{it.body}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}
