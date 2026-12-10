"use client";

import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Centered modal (confirmations, e-signature, reset). Controlled via open/onOpenChange. */
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  width = 520,
  icon,
  dismissable = true,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  children?: React.ReactNode;
  footer?: React.ReactNode;
  width?: number;
  icon?: React.ReactNode;
  dismissable?: boolean;
}) {
  return (
    <D.Root open={open} onOpenChange={(v) => (dismissable || v ? onOpenChange(v) : undefined)}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 animate-overlay-in bg-black/60 backdrop-blur-[3px]" />
        <D.Content
          onEscapeKeyDown={(e) => !dismissable && e.preventDefault()}
          onPointerDownOutside={(e) => !dismissable && e.preventDefault()}
          className="fixed top-1/2 left-1/2 z-50 flex max-h-[86vh] -translate-x-1/2 -translate-y-1/2 animate-dialog-in flex-col rounded-2xl border border-line-2 bg-overlay shadow-overlay outline-none"
          style={{ width: `min(${width}px, calc(100vw - 32px))` }}
        >
          <header className="flex items-start gap-3.5 px-6 pt-6">
            {icon && (
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-tint/[.05] text-fg-2 ring-1 ring-line-2 [&_svg]:size-5">{icon}</span>
            )}
            <div className="min-w-0 flex-1">
              <D.Title className="text-[16.5px] font-semibold tracking-[-0.01em] text-fg">{title}</D.Title>
              {description ? (
                <D.Description className="mt-1.5 text-[13.5px] leading-relaxed text-fg-2">{description}</D.Description>
              ) : (
                <D.Description className="sr-only">Dialog</D.Description>
              )}
            </div>
            {dismissable && (
              <D.Close className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg text-fg-3 hover:bg-tint/[.06] hover:text-fg" aria-label="Close">
                <X className="size-4" />
              </D.Close>
            )}
          </header>
          {children && <div className={cn("min-h-0 overflow-y-auto px-6 pt-5", !footer && "pb-6")}>{children}</div>}
          {footer && <footer className="mt-6 flex items-center justify-end gap-2 rounded-b-2xl border-t border-line bg-tint/[.015] px-6 py-4">{footer}</footer>}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
