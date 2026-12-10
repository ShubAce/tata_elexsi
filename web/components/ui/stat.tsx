import { cn } from "@/lib/utils";
import type { Tone } from "@/lib/types";

const VALUE_TONE: Partial<Record<Tone, string>> = {
  pass: "text-pass-2",
  fail: "text-fail-2",
  warn: "text-warn-2",
  info: "text-accent-2",
  gold: "text-gold-2",
};

/**
 * StatStrip - ONE card split into cells by hairlines (Stripe/Vercel style), instead of a row of separate KPI tiles.
 *   <StatStrip><Stat label="Labels" value={45} /> ... </StatStrip>
 */
export function StatStrip({ children, className, cols }: { children: React.ReactNode; className?: string; cols?: number }) {
  return (
    <div
      className={cn("card grid divide-line overflow-hidden max-md:divide-y md:divide-x", className)}
      style={{ gridTemplateColumns: cols ? `repeat(${cols}, minmax(0, 1fr))` : undefined }}
    >
      {children}
    </div>
  );
}

export function Stat({
  label,
  value,
  unit,
  sub,
  icon,
  tone,
  className,
  right,
}: {
  label: React.ReactNode;
  value: React.ReactNode;
  unit?: React.ReactNode;
  sub?: React.ReactNode;
  icon?: React.ReactNode;
  tone?: Tone;
  className?: string;
  /** e.g. a sparkline or a badge, top-right */
  right?: React.ReactNode;
}) {
  return (
    <div className={cn("relative min-w-0 px-5 py-4", className)}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[12.5px] font-medium text-fg-3 [&_svg]:size-3.5">
          {icon}
          {label}
        </div>
        {right}
      </div>
      <div className="mt-2 flex items-baseline gap-1.5">
        <span className={cn("tnum text-[26px] leading-none font-semibold tracking-[-0.025em] text-fg", tone && VALUE_TONE[tone])}>
          {value}
        </span>
        {unit && <span className="text-[13px] font-medium text-fg-3">{unit}</span>}
      </div>
      {sub && <div className="mt-2 text-[12.5px] leading-snug text-fg-3">{sub}</div>}
    </div>
  );
}

/** One big number for a bento hero cell (use once per page at most). */
export function HeroStat({
  label,
  value,
  unit,
  sub,
  className,
}: {
  label: React.ReactNode;
  value: React.ReactNode;
  unit?: React.ReactNode;
  sub?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("min-w-0", className)}>
      <div className="label-xs">{label}</div>
      <div className="mt-3 flex items-baseline gap-2">
        <span className="tnum text-gradient text-[52px] leading-none font-semibold tracking-[-0.04em]">{value}</span>
        {unit && <span className="text-[16px] font-medium text-fg-3">{unit}</span>}
      </div>
      {sub && <div className="mt-3 text-[13px] leading-snug text-fg-2">{sub}</div>}
    </div>
  );
}
