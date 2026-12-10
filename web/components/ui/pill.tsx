import { cn } from "@/lib/utils";
import type { Tone } from "@/lib/types";

/** Soft badge tones for the dark UI (status tones only for verdicts - always with a word). */
export const TONE: Record<Tone, string> = {
  pass: "text-pass-2 bg-pass-soft ring-pass/30 [--dot:var(--color-pass-2)]",
  fail: "text-fail-2 bg-fail-soft ring-fail/30 [--dot:var(--color-fail-2)]",
  warn: "text-warn-2 bg-warn-soft ring-warn/30 [--dot:var(--color-warn-2)]",
  info: "text-accent-2 bg-accent-soft ring-accent/30 [--dot:var(--color-accent)]",
  gold: "text-gold-2 bg-gold-soft ring-gold/35 [--dot:var(--color-gold)]",
  navy: "text-fg bg-tint/[.07] ring-tint/[.12] [--dot:var(--color-fg-2)]",
  neutral: "text-fg-2 bg-tint/[.045] ring-tint/[.09] [--dot:var(--color-fg-3)]",
};

export function toneOf(t?: string | null): Tone {
  if (!t) return "neutral";
  if (t === "orange") return "gold";
  return (t in TONE ? t : "neutral") as Tone;
}

/** Verdict -> tone (PASS / FAIL / BLOCKED / WARN / anything else). */
export function verdictTone(v?: string | null): Tone {
  const s = (v ?? "").toUpperCase();
  if (s === "PASS" || s === "INTACT" || s === "ACCEPTED" || s === "MET" || s === "APPROVED" || s === "VERIFIED") return "pass";
  if (s.startsWith("FAIL") || s.startsWith("BLOCKED") || s.startsWith("REFUSED") || s.startsWith("BROKEN") || s.startsWith("REJECT")) return "fail";
  if (s.includes("WARN") || s.includes("INCONCLUSIVE") || s.includes("PENDING") || s.includes("REVIEW")) return "warn";
  return "neutral";
}

export function Pill({
  tone = "neutral",
  children,
  dot = true,
  size = "md",
  className,
  title,
  icon,
}: {
  tone?: Tone | string;
  children: React.ReactNode;
  dot?: boolean;
  size?: "sm" | "md" | "lg";
  className?: string;
  title?: string;
  icon?: React.ReactNode;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full font-medium whitespace-nowrap ring-1 ring-inset align-middle [&_svg]:size-3.5",
        size === "sm" && "h-5 px-2 text-[11px]",
        size === "md" && "h-6 px-2.5 text-[12px]",
        size === "lg" && "h-7 px-3 text-[13px]",
        TONE[toneOf(tone)],
        className,
      )}
    >
      {icon ?? (dot && <i className="inline-block size-1.5 shrink-0 rounded-full bg-[var(--dot)]" />)}
      {children}
    </span>
  );
}
