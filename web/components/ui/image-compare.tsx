"use client";

import { animate, useInView, useReducedMotion } from "motion/react";
import { ChevronsLeftRight } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/** The divider: a white hairline with a dark edge, legible on any artwork. */
const LINE = "pointer-events-none absolute w-px bg-white shadow-[0_0_0_1px_rgb(10_27_54/.35),0_0_14px_rgb(0_0_0/.45)]";

/**
 * Before / after compare slider (drag the handle, or ← → on it). Both images should have the same size
 * (e.g. label v1 vs v2). The "after" image is the base; the "before" image is clipped from the left.
 * ``autoSweep`` glides the handle across once when it scrolls into view (stops on any interaction); ``sweep`` = the
 * two extremes it visits, in % (default 2 and 98, so both images are shown almost whole - e.g. a symbol at the label edge).
 * ``handle`` = where the knob sits: on the divider at mid-height ("center"), or on a track just below the image
 * ("below"), where it never covers the artwork - for a rest position at the label's edge, where every height holds text.
 */
export function ImageCompare({
  before,
  after,
  beforeLabel = "Before",
  afterLabel = "After",
  alt,
  initial = 50,
  autoSweep = false,
  sweep = [2, 98],
  handle = "center",
  className,
}: {
  before: string;
  after: string;
  beforeLabel?: React.ReactNode;
  afterLabel?: React.ReactNode;
  alt: string;
  initial?: number;
  autoSweep?: boolean;
  sweep?: [number, number];
  handle?: "center" | "below";
  className?: string;
}) {
  const [pos, setPos] = useState(initial);
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef(false);
  const touched = useRef(false);
  const inView = useInView(box, { once: true, margin: "-120px" });
  const reduce = useReducedMotion();
  const below = handle === "below";

  const [lo, hi] = sweep;
  useEffect(() => {
    if (!autoSweep || !inView || reduce) return;
    const ctl = animate(initial, [initial, lo, hi, initial], {
      duration: 3.4,
      ease: "easeInOut",
      delay: 0.5,
      onUpdate: (v) => !touched.current && setPos(v),
    });
    return () => ctl.stop();
  }, [autoSweep, inView, reduce, initial, lo, hi]);

  const move = useCallback((clientX: number) => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)));
  }, []);

  const knob = (
    <button
      type="button"
      role="slider"
      aria-label="Compare before and after"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pos)}
      onKeyDown={(e) => {
        const step = e.shiftKey ? 10 : 2;
        const next: Record<string, (p: number) => number> = {
          ArrowLeft: (p) => p - step,
          ArrowDown: (p) => p - step,
          ArrowRight: (p) => p + step,
          ArrowUp: (p) => p + step,
          Home: () => 0,
          End: () => 100,
        };
        const f = next[e.key];
        if (!f) return;
        e.preventDefault();
        touched.current = true;
        setPos((p) => Math.min(100, Math.max(0, f(p))));
      }}
      // below the image the knob follows the divider but stays whole at the extremes: its ring and focus outline
      // (22 px from its centre) stay inside the card's 16 px padding; a control's small shadow, which stays off the label
      style={below ? { left: `clamp(8px, ${pos}%, calc(100% - 8px))` } : undefined}
      className={cn(
        "pointer-events-auto absolute top-1/2 grid size-9 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize place-items-center rounded-full bg-white text-[#0a1b36] ring-2 ring-gold",
        below ? "shadow-control" : "left-1/2 shadow-[0_4px_16px_rgb(0_0_0/.45)]",
      )}
    >
      <ChevronsLeftRight className="size-4" />
    </button>
  );

  return (
    <div className={cn("rounded-xl bg-well px-4 pt-3 ring-1 ring-line bg-dots", below ? "pb-1.5" : "pb-4", className)}>
      <div className="mb-2.5 flex items-center justify-between text-[12px] font-medium">
        <span className="flex items-center gap-2 text-fg-2">
          <i className="size-1.5 rounded-full bg-fg-3" />
          {beforeLabel}
        </span>
        <span className="flex items-center gap-2 text-gold-2">
          {afterLabel}
          <i className="size-1.5 rounded-full bg-gold" />
        </span>
      </div>
      {/* drag anywhere on the image (or on the knob's track below it) */}
      <div
        className="cursor-ew-resize touch-pan-y select-none"
        onPointerDown={(e) => {
          drag.current = true;
          touched.current = true;
          (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
          move(e.clientX);
        }}
        onPointerMove={(e) => drag.current && move(e.clientX)}
        onPointerUp={() => (drag.current = false)}
        onPointerCancel={() => (drag.current = false)}
      >
        <div ref={box} className="relative overflow-hidden rounded-[4px] bg-paper shadow-artwork">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={after} alt={`${alt} — after`} draggable={false} className="block h-auto w-full" />
          <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={before} alt={`${alt} — before`} draggable={false} className="block h-auto w-full" />
          </div>
          <div className={cn(LINE, "inset-y-0")} style={{ left: `${pos}%` }}>
            {!below && knob}
          </div>
        </div>
        {below && (
          // 48 px: the knob (36) sits 6 px below the label, so even its focus outline keeps clear of the artwork
          <div className="relative h-12">
            <span aria-hidden className="absolute inset-x-0 top-1/2 h-0.5 -translate-y-1/2 rounded-full bg-line-3" />
            {/* the divider runs on to the knob */}
            <span aria-hidden className={cn(LINE, "top-0 h-1/2")} style={{ left: `${pos}%` }} />
            {knob}
          </div>
        )}
      </div>
    </div>
  );
}
