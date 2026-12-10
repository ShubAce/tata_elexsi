"use client";

import * as T from "@radix-ui/react-tooltip";

export function Tip({ content, children, side = "top" }: { content: React.ReactNode; children: React.ReactNode; side?: "top" | "bottom" | "left" | "right" }) {
  return (
    <T.Provider delayDuration={150}>
      <T.Root>
        <T.Trigger asChild>{children}</T.Trigger>
        <T.Portal>
          <T.Content
            side={side}
            sideOffset={6}
            className="z-[60] max-w-[320px] animate-fade-in rounded-lg border border-line-2 bg-overlay px-3 py-2 text-[12.5px] leading-snug text-fg-2 shadow-overlay"
          >
            {content}
          </T.Content>
        </T.Portal>
      </T.Root>
    </T.Provider>
  );
}
