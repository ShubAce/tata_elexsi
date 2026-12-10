"use client";

import { useRef } from "react";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { cn } from "@/lib/utils";
import { ModelChip } from "./model-chip";

/**
 * AI composer: a gradient-ringed prompt frame with the model chip and the run action inside it
 * (Ctrl/⌘ + Enter submits). Used for change requests and for GenAI drafting requests.
 */
export function Composer({
  id,
  label,
  value,
  onChange,
  onSubmit,
  busy,
  submitLabel,
  submitIcon,
  placeholder,
  rows = 2,
  maxLength = 600,
  hint,
  kbd = true,
  className,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  busy?: boolean;
  submitLabel: React.ReactNode;
  submitIcon?: React.ReactNode;
  placeholder?: string;
  rows?: number;
  maxLength?: number;
  hint?: React.ReactNode;
  /** show the Ctrl + Enter hint (off in narrow columns; the button keeps it as a tooltip) */
  kbd?: boolean;
  className?: string;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const empty = !value.trim();
  return (
    <div
      className={cn(
        "ring-gradient group/composer rounded-xl bg-canvas/60 shadow-card transition-shadow duration-200 light:bg-panel",
        "focus-within:shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-accent)_12%,transparent)]",
        className,
      )}
      onClick={() => ref.current?.focus()}
    >
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <textarea
        id={id}
        ref={ref}
        rows={rows}
        value={value}
        maxLength={maxLength}
        spellCheck={false}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            if (!busy && !empty) onSubmit();
          }
        }}
        className="block w-full resize-none bg-transparent px-4 pt-3 pb-1 text-[15px] leading-[1.55] text-fg outline-none placeholder:text-fg-4"
      />
      <div className="flex items-center justify-between gap-2 px-3 pt-1 pb-3" onClick={(e) => e.stopPropagation()}>
        {/* the model chip's room: everything left of the run button (8 px gap). The chip shrinks into it (container
            queries pick its label), the hint takes only what the chip leaves */}
        <div className="@container flex min-w-0 flex-1 items-center gap-2.5">
          <ModelChip disabled={busy} />
          {hint && <span className="hidden min-w-0 flex-1 truncate text-[12px] text-fg-3 2xl:block">{hint}</span>}
        </div>
        <div className="flex shrink-0 items-center gap-2.5">
          {kbd && (
            <span className="hidden items-center gap-1 text-fg-3 2xl:inline-flex" aria-hidden>
              <Kbd>Ctrl</Kbd>
              <Kbd>↵</Kbd>
            </span>
          )}
          <Button variant="accent" icon={submitIcon} loading={busy} disabled={empty} onClick={onSubmit} title="Ctrl + Enter">
            {submitLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
