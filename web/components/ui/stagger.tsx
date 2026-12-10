"use client";

import { motion, type Variants } from "motion/react";

const EASE = [0.22, 1, 0.36, 1] as const;

/**
 * Staggered entrance for a group (bento grid, list, row of cards): children fade up one after another.
 *   <Stagger className="grid grid-cols-12 gap-4">
 *     <StaggerItem className="col-span-8">…</StaggerItem>
 *     <StaggerItem className="col-span-4">…</StaggerItem>
 *   </Stagger>
 * ``inView`` starts it when the group scrolls into view (once). Reduced motion: opacity only (MotionConfig).
 */
export function Stagger({
  children,
  className,
  step = 0.06,
  delay = 0,
  inView = false,
  as = "div",
}: {
  children: React.ReactNode;
  className?: string;
  /** seconds between children */
  step?: number;
  delay?: number;
  inView?: boolean;
  as?: "div" | "ul" | "ol" | "section";
}) {
  const variants: Variants = { hidden: {}, show: { transition: { staggerChildren: step, delayChildren: delay } } };
  const M = motion[as];
  return inView ? (
    <M className={className} variants={variants} initial="hidden" whileInView="show" viewport={{ once: true, margin: "-40px" }}>
      {children}
    </M>
  ) : (
    <M className={className} variants={variants} initial="hidden" animate="show">
      {children}
    </M>
  );
}

const ITEM: Variants = {
  hidden: { opacity: 0, y: 12, scale: 0.985 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.45, ease: EASE } },
};

export function StaggerItem({
  children,
  className,
  as = "div",
}: {
  children: React.ReactNode;
  className?: string;
  as?: "div" | "li" | "section" | "article";
}) {
  const M = motion[as];
  return (
    <M className={className} variants={ITEM}>
      {children}
    </M>
  );
}
