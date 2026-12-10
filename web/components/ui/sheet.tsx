"use client";

import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Right-hand side sheet for details (a label, a finding, a ledger record). Controlled via open/onOpenChange. */
export function Sheet({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  width = 560,
  className,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  width?: number;
  className?: string;
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 animate-overlay-in bg-black/55 backdrop-blur-[2px]" />
        <D.Content
          className={cn(
            "fixed top-2 right-2 bottom-2 z-50 flex animate-sheet-in flex-col rounded-2xl border border-line-2 bg-overlay shadow-overlay outline-none",
            className,
          )}
          style={{ width: `min(${width}px, calc(100vw - 16px))` }}
        >
          <header className="flex items-start justify-between gap-4 border-b border-line px-6 pt-5 pb-4">
            <div className="min-w-0">
              <D.Title className="text-[16px] font-semibold tracking-[-0.01em] text-fg">{title}</D.Title>
              {description ? (
                <D.Description className="mt-1 text-[13px] text-fg-3">{description}</D.Description>
              ) : (
                <D.Description className="sr-only">Details</D.Description>
              )}
            </div>
            <D.Close className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg text-fg-3 hover:bg-tint/[.06] hover:text-fg" aria-label="Close">
              <X className="size-4" />
            </D.Close>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">{children}</div>
          {footer && <footer className="flex items-center justify-end gap-2 border-t border-line px-6 py-4">{footer}</footer>}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
