import { CircleCheck, CircleDashed, CircleMinus, OctagonX, TriangleExclamationPoint } from "lucide-react";
import { Tip } from "@/components/ui/tooltip";
import { isoRuns } from "@/lib/text";
import { cn } from "@/lib/utils";
import { shortRef } from "./format";
import type { Area, CheckStatus, Severity } from "./types";

/** Engine text -> display text: sentence case, typographic dash, pack ids as the standard writes them
 *  ("ISO15223-1:2021+A1:2025" -> "ISO 15223-1:2021+A1:2025"; display only, the verifier's text is unchanged). A check
 *  id keeps its form ("EN-ISO15223-DATES"), as in the API's audit.tidy. */
export function prose(s?: string | null) {
  if (!s) return "";
  const t = s.replace(/ - /g, " — ").replace(/(?<![\w-])ISO(?=\d{4,5}-\d)/g, "ISO ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/** prose() as running text: ISO numbers and pack ids stay on one line ("ISO 15223-1:2021+A1:2025" never breaks at
 *  its hyphen). */
export function Prose({ text }: { text?: string | null }) {
  return (
    <>
      {isoRuns(prose(text)).map((r, i) =>
        r.iso ? (
          <span key={i} className="whitespace-nowrap">
            {r.text}
          </span>
        ) : (
          r.text
        ),
      )}
    </>
  );
}

/** The full text as the tooltip of a truncated or line-clamped element (shared helper, also used by the cockpit). */
export { cutTitle } from "@/lib/text";

export function cap(s?: string | null) {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : "";
}

const STATUS: Record<CheckStatus, { Icon: React.ElementType; cls: string; word: string }> = {
  pass: { Icon: CircleCheck, cls: "text-pass-2", word: "Pass" },
  fail: { Icon: OctagonX, cls: "text-fail-2", word: "Fail" },
  warn: { Icon: TriangleExclamationPoint, cls: "text-warn-2", word: "Warning" },
  na: { Icon: CircleMinus, cls: "text-fg-3", word: "Not applicable" },
  nc: { Icon: CircleDashed, cls: "text-fg-3", word: "Not checked" },
};

/** Status as icon + word (never colour alone). */
export function StatusTag({ status, className, short }: { status: CheckStatus; className?: string; short?: boolean }) {
  const s = STATUS[status] ?? STATUS.nc;
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-[13px] whitespace-nowrap text-fg-2", className)}>
      <s.Icon className={cn("size-3.5 shrink-0", s.cls)} strokeWidth={2.2} />
      {short && status === "na" ? "N/A" : s.word}
    </span>
  );
}

/** Severity of a failed clause: icon + word. Company-policy findings say so instead. */
export function SeverityTag({ severity, policy, className }: { severity: Severity; policy?: boolean; className?: string }) {
  const Icon = policy ? TriangleExclamationPoint : severity === "critical" ? OctagonX : severity === "major" ? TriangleExclamationPoint : CircleMinus;
  const cls = policy ? "text-warn-2" : severity === "critical" ? "text-fail-2" : severity === "major" ? "text-warn-2" : "text-fg-3";
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-[12.5px] font-medium whitespace-nowrap text-fg-2", className)}>
      <Icon className={cn("size-3.5 shrink-0", cls)} strokeWidth={2.2} />
      {policy ? "Company policy" : cap(severity)}
    </span>
  );
}

/** A clause reference as a provenance chip; hover shows the full reference first, then the requirement and its basis. */
export function ClauseChip({
  refText,
  title,
  basis,
  pack,
  className,
  focusable = true,
  short = false,
  wrap = false,
  size = "md",
}: {
  refText: string;
  title?: string | null;
  basis?: string | null;
  pack?: string | null;
  className?: string;
  /** false inside a clickable card (the card is the control; the chip only shows its tooltip on hover) */
  focusable?: boolean;
  /** show the short form of long references (GS1 GenSpecs · HRI rules) */
  short?: boolean;
  /** a long reference wraps onto more lines instead of being cut (an expanded card shows it in full) */
  wrap?: boolean;
  size?: "sm" | "md";
}) {
  const text = short ? shortRef(refText) : refText;
  const chip = (
    <span
      tabIndex={focusable ? 0 : undefined}
      className={cn(
        "mono inline-flex max-w-full min-w-0 cursor-default items-center rounded-md border border-accent-line bg-accent-soft/60 text-accent-2 outline-none",
        size === "md" ? "h-6 px-2 text-[12px]" : "h-[22px] px-1.5 text-[11.5px]",
        wrap && ["h-auto py-0.5 leading-snug", size === "md" ? "min-h-6" : "min-h-5.5"],
        className,
      )}
    >
      <span className={wrap ? "min-w-0 wrap-break-word" : "truncate"}>{text}</span>
    </span>
  );
  if (!title && !basis && text === refText) return chip;
  return (
    <Tip
      content={
        <span className="block">
          <span className="mono mb-1 block text-[12px] text-accent-2">{refText}</span>
          {title && <span className="block text-fg">{title}</span>}
          {(basis || pack) && (
            <span className="mt-1 block text-[12px] text-fg-3">
              {cap(basis)}
              {pack && <span className="mono"> · {pack}</span>}
            </span>
          )}
        </span>
      }
    >
      {chip}
    </Tip>
  );
}

/** The lettered pin of a problem area (same look on the proof and in the review). */
export function AreaPin({ area, className }: { area: Pick<Area, "letter" | "policy_only">; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid size-6 shrink-0 place-items-center rounded-full text-[12px] font-semibold shadow-control",
        area.policy_only ? "bg-warn text-on-gold" : "bg-fail text-white",
        className,
      )}
    >
      {area.letter}
    </span>
  );
}

/** Small legend swatch (box outline in a status colour). */
export function Swatch({ tone, label }: { tone: "fail" | "warn" | "pass"; label: React.ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-fg-3">
      <i
        className={cn(
          "size-2.5 rounded-[3px] border-[1.5px]",
          tone === "fail" && "border-fail bg-fail/15",
          tone === "warn" && "border-warn bg-warn/15",
          tone === "pass" && "border-pass bg-pass/10",
        )}
      />
      {label}
    </span>
  );
}
