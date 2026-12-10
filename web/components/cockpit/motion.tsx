"use client";

import { animate, motion, useInView, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

export const EASE = [0.22, 1, 0.36, 1] as const;

/**
 * The cockpit's signature choreography (seconds), in one place so the wall, its tray counters, the health number
 * and the verdict bar land together: the 45 labels develop tray by tray (US -> EU -> JP) in a diagonal wave, each
 * verdict dot pops a beat after its label, and the counters reach their value as the last dot lands.
 */
export const INTRO = {
  start: 0.06, // after the cue (page painted, main thread idle): the cards are already up
  tray: 0.15, // between trays
  wave: 0.03, // diagonal wave inside a tray (row + column)
  tile: 0.42, // one label: fade, rise, settle
  dot: 0.24, // its verdict dot pops this long after the label starts
} as const;

/** When the label at (tray, row, col) starts to develop. */
export const tileDelay = (tray: number, row: number, col: number) => INTRO.start + tray * INTRO.tray + (row + col) * INTRO.wave;

/** The whole signature: last label + its dot (about 1.1 s after the cue). */
export const INTRO_END = tileDelay(2, 4, 2) + INTRO.dot + 0.3;

/** Near-linear ease for numbers and bars that must track the constant-rate cascade (a strong ease-out would run ahead). */
export const TRACK = [0.3, 0.15, 0.25, 1] as const;

const nf = (decimals: number) => new Intl.NumberFormat("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

/**
 * A count-up that can be choreographed: counts 0 -> value once it is in view (after ``delay``, over ``duration``),
 * then follows later changes with a spring - live counters while a job streams records, without the flash of the
 * shared CountUp (which would fire on every record). Screen readers get the real value; the final width is reserved,
 * so counting never reflows. Reduced motion: the value, as is.
 */
export function Count({
  value,
  delay = 0,
  duration = 0.9,
  decimals = 0,
  ease = EASE,
  immediate = false,
  start = true,
  className,
}: {
  value: number;
  delay?: number;
  duration?: number;
  decimals?: number;
  ease?: readonly [number, number, number, number];
  /** start at mount (above-the-fold numbers in step with the wall) instead of when scrolled into view */
  immediate?: boolean;
  /** hold the count at 0 until this turns true (the signature's cue) */
  start?: boolean;
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const seen = useInView(ref, { once: true, margin: "0px 0px -24px 0px" });
  const inView = immediate || seen;
  const reduce = useReducedMotion();
  const mv = useMotionValue(0);
  const introDone = useRef(false);
  const fmt = nf(decimals);
  const text = useTransform(mv, (v) => fmt.format(decimals ? v : Math.round(v)));

  useEffect(() => {
    if (reduce) {
      mv.set(value);
      introDone.current = true;
      return;
    }
    if (!inView || !start) return;
    if (!introDone.current) {
      // (re)start the intro - also after React's dev double-invoke, which stops the first run at 0
      const fresh = mv.get() === 0;
      const c = animate(mv, value, {
        delay: fresh ? delay : 0,
        duration: fresh ? duration : 0.4,
        ease: [...ease],
        onComplete: () => {
          introDone.current = true;
        },
      });
      return () => c.stop();
    }
    const c = animate(mv, value, { type: "spring", stiffness: 240, damping: 30, restDelta: 0.4 });
    return () => c.stop();
  }, [inView, start, value, reduce, delay, duration, mv, ease]);

  const final = fmt.format(value);
  return (
    <span ref={ref} className={cn("tnum inline-grid", className)}>
      <span className="sr-only">{final}</span>
      <span aria-hidden className="invisible col-start-1 row-start-1">
        {final}
      </span>
      <motion.span aria-hidden className="col-start-1 row-start-1 text-right">
        {reduce ? final : text}
      </motion.span>
    </span>
  );
}
