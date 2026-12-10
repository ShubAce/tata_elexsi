import { Check, OctagonX, TriangleExclamationPoint } from "lucide-react";
import { cn } from "@/lib/utils";
import type { CellStatus, Segment } from "./types";

/** {placeholder} token: mono, cyan-tinted - the value is filled from master data at compile time. */
export function Token({ children, tone = "ph", className }: { children: React.ReactNode; tone?: "ph" | "bad" | "fix" | "missing"; className?: string }) {
  return (
    <span
      className={cn(
        "mono mx-px inline-block rounded-[4px] px-[3px] text-[0.86em] leading-[1.4] whitespace-nowrap ring-1 ring-inset",
        tone === "ph" && "bg-accent/10 text-accent-2 ring-accent/25",
        tone === "bad" && "bg-fail/15 text-fail-2 line-through decoration-fail-2/80 ring-fail/40",
        tone === "fix" && "bg-pass/15 text-pass-2 ring-pass/40",
        tone === "missing" && "bg-fail/10 text-fail-2 ring-fail/50 outline-1 outline-offset-1 outline-fail/40 outline-dashed",
        className,
      )}
    >
      {children}
    </span>
  );
}

/**
 * A phrase text as segments: plain text, {placeholder} tokens and the spans a finding points at, drawn like a
 * tracked change (the defect struck through, the rule's suggestion inserted after it). ``inserts`` = false shows
 * the defect only.
 */
export function Segments({ segments, inserts = true, focus }: { segments: Segment[]; inserts?: boolean; focus?: string | null }) {
  return (
    <>
      {segments.map((s, i) => {
        const hot = focus != null && s.finding === focus;
        switch (s.kind) {
          case "text":
            return <span key={i}>{s.text}</span>;
          case "ph":
            return <Token key={i}>{s.text}</Token>;
          case "ph_bad":
            return (
              <span key={i} className={cn(hot && "rounded-[5px] ring-2 ring-accent/60")}>
                <Token tone="bad">{s.text}</Token>
                {inserts && s.insert && <Token tone="fix">{s.insert}</Token>}
              </span>
            );
          case "ph_missing":
            return (
              <Token key={i} tone="missing" className={cn(hot && "ring-2 ring-accent/60")}>
                {s.text}
              </Token>
            );
          case "need":
            return (
              <span key={i} className="underline decoration-warn-2 decoration-dotted decoration-[1.5px] underline-offset-[3px]">
                {s.text}
              </span>
            );
          case "bad":
            return (
              <span key={i} className={cn(hot && "rounded-[4px] ring-2 ring-accent/60")}>
                {/* a short term stays in one piece, so "Nenn-Berstdruck" never splits at its hyphen */}
                <del className={cn("rounded-[3px] bg-fail/15 px-[2px] text-fail-2 decoration-fail-2/80 decoration-[1.5px]", s.text.length <= 24 && "whitespace-nowrap")}>
                  {s.text}
                </del>
                {inserts && s.insert && (
                  <>
                    {" "}
                    <ins className={cn("rounded-[3px] bg-pass/15 px-[2px] text-pass-2 no-underline", s.insert.length <= 24 && "whitespace-nowrap")}>{s.insert}</ins>
                  </>
                )}
              </span>
            );
          case "ws":
            return (
              <span key={i} className="rounded-[2px] bg-fail/30 text-fail-2" title="stray whitespace">
                {"·".repeat(Math.max(1, s.text.length))}
              </span>
            );
          case "ins":
            return inserts && s.insert ? (
              <ins key={i} className="rounded-[3px] bg-pass/15 px-[2px] text-pass-2 no-underline">
                {s.insert}
              </ins>
            ) : null;
          case "fix":
            return (
              <mark key={i} className="rounded-[3px] bg-pass/15 px-[2px] text-pass-2">
                {s.text}
              </mark>
            );
          default:
            return <span key={i}>{s.text}</span>;
        }
      })}
    </>
  );
}

/** Keep the defect visible in a 3-line cell: when the first marked span starts late, cut the lead-in ("… RBP {rpb}"). */
export function excerpt(segs: Segment[], maxLead = 30): Segment[] {
  const first = segs.findIndex((s) => s.kind !== "text" && s.kind !== "ph");
  if (first <= 0) return segs;
  const lead = segs.slice(0, first).reduce((n, s) => n + s.text.length, 0);
  if (lead <= maxLead) return segs;
  let budget = maxLead;
  const kept: Segment[] = [];
  for (let i = first - 1; i >= 0 && budget > 0; i--) {
    const s = segs[i];
    if (s.text.length <= budget) {
      kept.unshift(s);
      budget -= s.text.length;
    } else {
      if (s.kind === "text") {
        let t = s.text.slice(s.text.length - budget);
        const sp = t.indexOf(" ");
        if (sp >= 0 && sp < t.length - 1) t = t.slice(sp + 1);
        kept.unshift({ ...s, text: t });
      }
      budget = 0;
    }
  }
  return [{ text: "… ", kind: "text" }, ...kept, ...segs.slice(first)];
}

/** Language code chip (mono). */
export function LangCode({ code, className }: { code: string; className?: string }) {
  return (
    <span className={cn("mono inline-flex h-5 min-w-7 items-center justify-center rounded-[5px] bg-tint/[.05] px-1.5 text-[11px] font-semibold text-fg-2 ring-1 ring-line-2 ring-inset", className)}>
      {code.toUpperCase()}
    </span>
  );
}

export const STATUS_META: Record<Exclude<CellStatus, "na">, { word: string; text: string; Icon: React.ElementType }> = {
  error: { word: "Error", text: "text-fail-2", Icon: OctagonX },
  warning: { word: "Warning", text: "text-warn-2", Icon: TriangleExclamationPoint },
  pass: { word: "Pass", text: "text-pass-2", Icon: Check },
};

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
