"use client";

import { animate, useInView, useReducedMotion } from "motion/react";
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { cn } from "@/lib/utils";

const useIsoLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;
const noSubscribe = () => () => {};

/**
 * Animated number with thousands separators.
 * - Server HTML and screen readers always get the real value (never "0 / 1,620").
 * - Counts up from 0 the first time it scrolls into view (client mounts, and server-rendered numbers that start
 *   off-screen); a server-rendered number already on screen is not reset (no flash).
 * - When ``value`` later changes (e.g. after a job) it rolls from the old value to the new one and briefly flashes.
 * - The final width is reserved, so counting never reflows the layout. Reduced motion: final value, no counting.
 */
export function CountUp({
  value,
  decimals = 0,
  duration = 0.9,
  prefix = "",
  suffix = "",
  className,
}: {
  value: number;
  decimals?: number;
  duration?: number;
  prefix?: string;
  suffix?: string;
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(value);
  const [flash, setFlash] = useState(0);
  const gradient = /\btext-gradient/.test(className ?? "");
  const armed = useRef(false); // count from 0 on first view
  const last = useRef<number | null>(null); // value last animated to (null = not yet seen)
  // true only when this instance is hydrating server HTML (React uses the server snapshot during hydration)
  const hydrating = useRef(useSyncExternalStore(noSubscribe, () => false, () => true)).current;

  useIsoLayoutEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let arm = !hydrating;
    if (!arm) {
      const r = ref.current?.getBoundingClientRect();
      arm = !!r && (r.top > window.innerHeight || r.bottom < 0);
    }
    if (arm) {
      armed.current = true;
      setShown(0);
    }
  }, []);
  useEffect(() => {
    if (!inView) {
      if (!armed.current) setShown(value);
      return;
    }
    const from = last.current;
    last.current = value;
    if (from === null) {
      if (!armed.current || reduce) {
        setShown(value);
        return;
      }
      const c = animate(0, value, { duration, ease: [0.22, 1, 0.36, 1], onUpdate: setShown });
      return () => c.stop();
    }
    if (from === value) return;
    if (reduce) {
      setShown(value);
      return;
    }
    setFlash((f) => f + 1);
    // gradient text (background-clip: text on this element): a highlight box on the inner span would paint over the
    // clipped gradient and hide the number, so pulse the brightness of the element that owns the gradient instead
    if (gradient) ref.current?.animate([{ filter: "brightness(1.6)" }, { filter: "brightness(1)" }], { duration: 1100, easing: "cubic-bezier(.22,1,.36,1)" });
    const c = animate(from, value, { duration: Math.min(0.7, duration), ease: [0.22, 1, 0.36, 1], onUpdate: setShown });
    return () => c.stop();
  }, [inView, value, duration, reduce, gradient]);

  const fmt = new Intl.NumberFormat("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  const final = `${prefix}${fmt.format(value)}${suffix}`;
  return (
    <span ref={ref} className={cn("tnum", className)}>
      <span className="sr-only">{final}</span>
      <span aria-hidden className="inline-grid justify-items-end">
        <span className="invisible col-start-1 row-start-1">{final}</span>
        <span key={flash} className={cn("col-start-1 row-start-1 -mx-0.5 rounded-[5px] px-0.5", flash > 0 && !gradient && "animate-flash")}>
          {prefix}
          {fmt.format(shown)}
          {suffix}
        </span>
      </span>
    </span>
  );
}
