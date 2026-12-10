"use client";

import { motion } from "motion/react";

/**
 * Fade-up on mount (or when scrolled into view with ``inView``). Use ``delay`` = index * 0.05 for a stagger.
 * Reduced motion is handled by the root MotionConfig (reducedMotion="user": no movement, opacity still fades), so the
 * server and client render the same initial style (no hydration mismatch).
 */
export function Reveal({
  children,
  delay = 0,
  className,
  inView = false,
  y = 10,
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
  inView?: boolean;
  y?: number;
}) {
  const from = { opacity: 0, y };
  const to = { opacity: 1, y: 0 };
  const transition = { duration: 0.5, ease: [0.22, 1, 0.36, 1] as const, delay };
  return inView ? (
    <motion.div className={className} initial={from} whileInView={to} viewport={{ once: true, margin: "-60px" }} transition={transition}>
      {children}
    </motion.div>
  ) : (
    <motion.div className={className} initial={from} animate={to} transition={transition}>
      {children}
    </motion.div>
  );
}
