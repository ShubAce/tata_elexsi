"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { cn, shortHash } from "@/lib/utils";

/** A hash / id in mono with click-to-copy. */
export function Hash({ value, n = 8, className }: { value?: string | null; n?: number; className?: string }) {
  const [done, setDone] = useState(false);
  if (!value) return <span className="text-fg-4">–</span>;
  return (
    <button
      type="button"
      title={value}
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard?.writeText(value).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1200);
        });
      }}
      className={cn(
        "mono inline-flex cursor-pointer items-center gap-1.5 rounded-md px-1.5 py-0.5 text-[12px] text-fg-2 ring-1 ring-line transition-colors hover:bg-tint/[.04] hover:text-fg",
        className,
      )}
    >
      {shortHash(value, n)}
      {done ? <Check className="size-3 text-pass-2" /> : <Copy className="size-3 opacity-50" />}
    </button>
  );
}
