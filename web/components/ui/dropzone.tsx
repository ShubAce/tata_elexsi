"use client";

import { FileUp } from "lucide-react";
import { useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { Spinner } from "./spinner";

/** Drag-and-drop (or click-to-browse) file input. */
export function Dropzone({
  accept,
  onFile,
  title = "Drop a file here",
  hint,
  busy,
  disabled,
  className,
  compact,
}: {
  accept?: string;
  onFile: (file: File) => void;
  title?: React.ReactNode;
  hint?: React.ReactNode;
  busy?: boolean;
  disabled?: boolean;
  className?: string;
  compact?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const off = disabled || busy;
  return (
    <div
      role="button"
      tabIndex={off ? -1 : 0}
      aria-disabled={off}
      onClick={() => !off && input.current?.click()}
      onKeyDown={(e) => {
        if (!off && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          input.current?.click();
        }
      }}
      onDragOver={(e) => {
        e.preventDefault();
        if (!off) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const f = e.dataTransfer.files?.[0];
        if (f && !off) onFile(f);
      }}
      className={cn(
        "group flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed text-center transition-all",
        compact ? "gap-1.5 px-4 py-5" : "gap-2.5 px-6 py-9",
        over ? "border-accent bg-accent-soft shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-accent)_8%,transparent)]" : "border-line-3 bg-tint/[.015] hover:border-accent-line hover:bg-tint/[.03]",
        off && "cursor-not-allowed opacity-60",
        className,
      )}
    >
      <span
        className={cn(
          "grid place-items-center rounded-xl ring-1 transition-colors",
          compact ? "size-9" : "size-11",
          over ? "bg-accent/20 text-accent-2 ring-accent/40" : "bg-tint/[.04] text-fg-2 ring-line-2 group-hover:text-accent-2",
        )}
      >
        {busy ? <Spinner className="size-4.5" /> : <FileUp className="size-4.5" />}
      </span>
      <span className="text-[13.5px] font-medium text-fg">
        {title} <span className="font-normal text-accent-2">or browse</span>
      </span>
      {hint && <span className="text-[12px] text-fg-3">{hint}</span>}
      <input
        ref={input}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
    </div>
  );
}
