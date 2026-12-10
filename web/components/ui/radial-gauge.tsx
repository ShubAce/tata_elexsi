import { cn } from "@/lib/utils";

const TONE = { pass: "var(--color-pass)", warn: "var(--color-warn)", fail: "var(--color-fail)", info: "var(--color-accent)", gold: "var(--color-gold)" } as const;

/** 270° radial gauge (risk score, coverage). The number is always printed in the centre. */
export function RadialGauge({
  value,
  max = 100,
  label,
  sub,
  tone = "info",
  size = 140,
  className,
  smooth = true,
}: {
  value: number;
  max?: number;
  label?: React.ReactNode;
  sub?: React.ReactNode;
  tone?: keyof typeof TONE;
  size?: number;
  className?: string;
  /** ease value changes with a CSS transition (default); pass false when the caller animates `value` per frame */
  smooth?: boolean;
}) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const arc = c * 0.75;
  const frac = Math.max(0, Math.min(1, value / max));
  return (
    <div className={cn("relative inline-grid place-items-center", className)} style={{ width: size, height: size }}>
      <svg viewBox="0 0 120 120" width={size} height={size} className="-rotate-[225deg]" aria-hidden>
        <circle cx="60" cy="60" r={r} fill="none" stroke="var(--color-line-2)" strokeWidth="9" strokeLinecap="round" strokeDasharray={`${arc} ${c}`} />
        <circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke={TONE[tone]}
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={`${arc * frac} ${c}`}
          style={{ filter: `drop-shadow(0 0 6px color-mix(in srgb, ${TONE[tone]} 40%, transparent))`, transition: smooth ? "stroke-dasharray .9s cubic-bezier(.22,1,.36,1)" : undefined }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <div className="tnum text-[34px] leading-none font-semibold tracking-[-0.03em] text-fg">{Math.round(value)}</div>
          {label && <div className="mt-1.5 text-[11.5px] font-medium tracking-[.06em] text-fg-3 uppercase">{label}</div>}
          {sub && <div className="mt-0.5 text-[11.5px] text-fg-3">{sub}</div>}
        </div>
      </div>
    </div>
  );
}
