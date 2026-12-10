import { CircleCheck, CircleExclamationPoint, Info, OctagonX, TriangleExclamationPoint } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Tone } from "@/lib/types";

const STYLE: Record<Tone, { box: string; icon: string; Icon: React.ElementType }> = {
  info: { box: "border-accent/25 bg-accent-soft/60", icon: "text-accent-2", Icon: Info },
  pass: { box: "border-pass/25 bg-pass-soft/70", icon: "text-pass-2", Icon: CircleCheck },
  warn: { box: "border-warn/30 bg-warn-soft/70", icon: "text-warn-2", Icon: TriangleExclamationPoint },
  fail: { box: "border-fail/30 bg-fail-soft/70", icon: "text-fail-2", Icon: OctagonX },
  gold: { box: "border-gold-line bg-gold-soft/70", icon: "text-gold-2", Icon: CircleExclamationPoint },
  navy: { box: "border-line-2 bg-tint/[.03]", icon: "text-fg-2", Icon: Info },
  neutral: { box: "border-line-2 bg-tint/[.03]", icon: "text-fg-3", Icon: Info },
};

/** Inline message (explanations, honesty notes, refusals). Keep it short. */
export function Callout({
  tone = "info",
  title,
  children,
  icon,
  className,
  action,
}: {
  tone?: Tone;
  title?: React.ReactNode;
  children?: React.ReactNode;
  icon?: React.ReactNode;
  className?: string;
  action?: React.ReactNode;
}) {
  const s = STYLE[tone];
  return (
    <div role={tone === "fail" ? "alert" : undefined} className={cn("flex gap-3 rounded-lg border px-4 py-3", s.box, className)}>
      <span className={cn("mt-0.5 shrink-0 [&_svg]:size-4", s.icon)}>{icon ?? <s.Icon />}</span>
      <div className="min-w-0 flex-1 text-[13.5px] leading-relaxed text-fg-2">
        {title && <div className="mb-0.5 font-semibold text-fg">{title}</div>}
        {children}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </div>
  );
}
