"use client";

import * as T from "@radix-ui/react-tabs";
import { useLayoutEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

export const Tabs = T.Root;
export const TabsContent = ({ className, ...p }: React.ComponentProps<typeof T.Content>) => (
  <T.Content className={cn("outline-none data-[state=active]:animate-[fade-in_.18s_ease-out_both]", className)} {...p} />
);

type Box = { left: number; top: number; width: number; height: number };

/**
 * variant "line" = page-level tabs (gold underline); "pill" = compact switcher on a raised track.
 * The active marker is one element that slides between triggers (measured from the active trigger, so it follows
 * keyboard, click and programmatic changes).
 */
export function TabsList({
  className,
  variant = "line",
  children,
  ...p
}: React.ComponentProps<typeof T.List> & { variant?: "line" | "pill" }) {
  const ref = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<Box | null>(null);
  const [ready, setReady] = useState(false);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const a = el.querySelector<HTMLElement>(':scope > [role="tab"][data-state="active"]');
      setBox(a ? { left: a.offsetLeft, top: a.offsetTop, width: a.offsetWidth, height: a.offsetHeight } : null);
    };
    update();
    const raf = requestAnimationFrame(() => setReady(true));
    const mo = new MutationObserver(update);
    mo.observe(el, { subtree: true, attributes: true, attributeFilter: ["data-state"] });
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => {
      cancelAnimationFrame(raf);
      mo.disconnect();
      ro.disconnect();
    };
  }, []);

  return (
    <T.List
      ref={ref}
      data-variant={variant}
      className={cn(
        "group/tabs relative flex items-center",
        variant === "line" && "gap-6 border-b border-line",
        variant === "pill" && "inline-flex gap-1 rounded-[10px] bg-tint/[.04] p-1 ring-1 ring-line",
        className,
      )}
      {...p}
    >
      {box && (
        <span
          aria-hidden
          className={cn(
            "pointer-events-none absolute",
            ready && "transition-[left,width,top,height] duration-300 ease-[cubic-bezier(.22,1,.36,1)]",
            variant === "line" ? "-bottom-px h-[2px] rounded-full bg-gold" : "rounded-[7px] bg-raised shadow-control",
          )}
          style={variant === "line" ? { left: box.left, width: box.width } : { left: box.left, top: box.top, width: box.width, height: box.height }}
        />
      )}
      {children}
    </T.List>
  );
}

export function TabsTrigger({ className, children, ...p }: React.ComponentProps<typeof T.Trigger>) {
  return (
    <T.Trigger
      className={cn(
        "relative z-[1] inline-flex cursor-pointer items-center gap-2 text-[13.5px] font-medium whitespace-nowrap text-fg-3 transition-colors outline-none hover:text-fg-2 data-[state=active]:text-fg [&_svg]:size-4",
        "group-data-[variant=line]/tabs:h-10",
        "group-data-[variant=pill]/tabs:h-8 group-data-[variant=pill]/tabs:rounded-[7px] group-data-[variant=pill]/tabs:px-3",
        className,
      )}
      {...p}
    >
      {children}
    </T.Trigger>
  );
}
