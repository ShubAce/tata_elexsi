"use client";

import { cn } from "@/lib/utils";
import type { BBoxPct, LabelArt } from "./types";

/**
 * Spotlight around the printed slot: the rest of the artwork is dimmed. Dark theme: a midnight veil (canvas colour);
 * light theme: a soft midnight shade at a lower strength - a white veil on a white label would only look foggy.
 */
const SPOT = {
  strong: "[--kg-spot:color-mix(in_srgb,var(--color-canvas)_42%,transparent)] light:[--kg-spot:color-mix(in_srgb,var(--color-tint)_20%,transparent)]",
  soft: "[--kg-spot:color-mix(in_srgb,var(--color-canvas)_30%,transparent)] light:[--kg-spot:color-mix(in_srgb,var(--color-tint)_13%,transparent)]",
} as const;
/** Halo of the gold outline: a soft glow on the dark lightbox, a crisp tinted ring in light (a blur looks muddy there). */
const HALO = "[--kg-halo:0_0_16px_2px_var(--color-gold-line)] light:[--kg-halo:0_0_0_3px_color-mix(in_srgb,var(--color-gold)_28%,transparent)]";

/** Gold outline of the printed slot + a soft spotlight that dims the rest of the artwork. */
export function SlotBox({
  box,
  pulse,
  spotlight = "strong",
  className,
}: {
  box: BBoxPct;
  pulse?: boolean;
  spotlight?: keyof typeof SPOT | false;
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cn("pointer-events-none absolute rounded-[2px]", HALO, spotlight && SPOT[spotlight], className)}
      style={{
        left: `${box.x}%`,
        top: `${box.y}%`,
        width: `${box.w}%`,
        height: `${box.h}%`,
        boxShadow: spotlight ? "0 0 0 1.5px var(--color-gold), var(--kg-halo), 0 0 0 9999px var(--kg-spot)" : "0 0 0 1.5px var(--color-gold), var(--kg-halo)",
      }}
    >
      {pulse && <span className="absolute inset-0 animate-pulse-dot rounded-[2px] text-gold" />}
    </span>
  );
}

/** The whole label (thumbnail) on paper, the element's printed slot outlined in gold. Put it on a ``bg-well``. */
export function LabelThumb({ art, box, pulse, className }: { art: LabelArt; box: BBoxPct | null; pulse?: boolean; className?: string }) {
  if (!art.thumb) return null;
  return (
    <div
      className={cn("relative overflow-hidden rounded-[3px] bg-paper shadow-artwork", className)}
      style={{ aspectRatio: `${art.width_mm} / ${art.height_mm}` }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={art.thumb} alt="" draggable={false} className="absolute inset-0 size-full object-contain select-none" />
      {box && <SlotBox box={box} pulse={pulse} />}
    </div>
  );
}

/**
 * "As printed": a magnified crop of the real artwork around the element's slot (2.5 mm margin left/right, 1 mm
 * above/below, aspect kept between 1.5:1 and 4.4:1 so a symbol row or a single date both read well), on the
 * lightbox well, the slot itself outlined in gold.
 */
export function AsPrinted({ art, bboxMm, className }: { art: LabelArt; bboxMm: number[]; className?: string }) {
  const W = art.width_mm;
  const H = art.height_mm;
  const [bx0, by0, bx1, by1] = bboxMm;
  let x0 = Math.max(0, bx0 - 2.5);
  let y0 = Math.max(0, by0 - 1);
  let x1 = Math.min(W, bx1 + 2.5);
  let y1 = Math.min(H, by1 + 1);
  const grow = (lo: number, hi: number, need: number, max: number): [number, number] => {
    const c = (lo + hi) / 2;
    let a = c - need / 2;
    let b = c + need / 2;
    if (a < 0) [a, b] = [0, Math.min(max, need)];
    if (b > max) [a, b] = [Math.max(0, max - need), max];
    return [a, b];
  };
  if ((x1 - x0) / (y1 - y0) > 4.4) [y0, y1] = grow(y0, y1, (x1 - x0) / 4.4, H);
  if ((x1 - x0) / (y1 - y0) < 1.5) [x0, x1] = grow(x0, x1, (y1 - y0) * 1.5, W);
  const cw = x1 - x0;
  const ch = y1 - y0;
  const src = art.hi ?? art.png;
  if (!src) return null;
  return (
    <div className={cn("bg-dots rounded-[10px] bg-well p-2.5 ring-1 ring-line", className)}>
      <div className="relative w-full overflow-hidden rounded-[4px] bg-paper shadow-artwork" style={{ aspectRatio: `${cw} / ${ch}` }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={src}
          alt=""
          draggable={false}
          className="absolute max-w-none select-none"
          style={{ width: `${(100 * W) / cw}%`, left: `${(-100 * x0) / cw}%`, top: `${(-100 * y0) / ch}%` }}
        />
        <SlotBox
          spotlight="soft"
          box={{ x: (100 * (bx0 - x0)) / cw, y: (100 * (by0 - y0)) / ch, w: (100 * (bx1 - bx0)) / cw, h: (100 * (by1 - by0)) / ch }}
        />
      </div>
    </div>
  );
}
