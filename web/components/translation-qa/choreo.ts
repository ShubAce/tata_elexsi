"use client";

import { useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import type { Cell, QaView } from "./types";

/**
 * The page's signature animation, choreographed once per job result: the checked phrase x language cells fill in
 * reading order (row by row) with their worst severity, the verdict band tallies errors / pairs / languages in
 * step with the cells that have landed, then the verdict lands. Everything is declarative (motion delays) except
 * the tally, which ticks on timers - so clicks, hovers and job switches are never blocked (a new job = a new run).
 * Reduced motion: no run at all, the final state is shown at once.
 */

export const EASE = [0.22, 1, 0.36, 1] as const;
const START = 0.12; // s before the first cell fills (lets the hero settle after the route fade)
const STEP = 0.05; // s between two cells
export const LAND = 0.16; // s after its start when a cell counts as landed (tint mostly in)
export const CELL_IN = 0.34; // s a cell takes to fill

export interface FillPlan {
  /** key of this run (job + result): a different job or a new result replays the fill */
  run: string;
  /** false under reduced motion: everything renders in its final state */
  animate: boolean;
  /** checked cells (not "not in this job") in reading order */
  order: Cell[];
  /** fill start of a cell in seconds (0 when not animated) */
  delay: (phrase: string, lang: string) => number;
  /** when the verdict lands (s) */
  verdictAt: number;
}

const k = (p: string, l: string) => `${p}|${l}`;

export function useFillPlan(view: QaView | undefined): FillPlan | null {
  const reduce = useReducedMotion();
  const run = view ? `${view.key}:${view.sha}:${view.errors}:${view.warnings}:${view.pairs_checked}` : "";
  return useMemo(() => {
    if (!view) return null;
    const col = new Map(view.languages.map((l, i) => [l.code, i]));
    const row = new Map(view.phrases.map((p, i) => [p.id, i]));
    const order = view.cells
      .filter((c) => c.status !== "na")
      .sort((a, b) => (row.get(a.phrase_id)! - row.get(b.phrase_id)!) * 100 + (col.get(a.lang)! - col.get(b.lang)!));
    const animate = !reduce;
    const at = new Map(order.map((c, i) => [k(c.phrase_id, c.lang), START + i * STEP]));
    const last = order.length ? START + (order.length - 1) * STEP : 0;
    return {
      run,
      animate,
      order,
      delay: (p: string, l: string) => (animate ? (at.get(k(p, l)) ?? 0) : 0),
      verdictAt: animate ? last + LAND + 0.08 : 0,
    };
    // the plan only changes with the run (job + result) and the motion preference
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run, reduce]);
}

/** How many cells of the plan have landed so far (ticks with the fill; all of them at once when not animated). */
export function useLanded(plan: FillPlan | null): number {
  const total = plan?.order.length ?? 0;
  const [st, setSt] = useState<{ run: string; n: number }>({ run: plan?.run ?? "", n: plan?.animate ? 0 : total });
  useEffect(() => {
    if (!plan) return;
    if (!plan.animate) {
      setSt({ run: plan.run, n: plan.order.length });
      return;
    }
    setSt({ run: plan.run, n: 0 });
    const timers = plan.order.map((c, i) =>
      window.setTimeout(() => setSt({ run: plan.run, n: i + 1 }), (plan.delay(c.phrase_id, c.lang) + LAND) * 1000),
    );
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [plan]);
  if (!plan) return 0;
  if (st.run !== plan.run) return plan.animate ? 0 : total; // first render of a new run: nothing landed yet
  return st.n;
}

/** The tally the verdict band shows after ``n`` cells have landed (the real totals once every cell has). */
export function tally(view: QaView, plan: FillPlan | null, n: number) {
  const all = !plan || n >= plan.order.length;
  if (all) {
    const blocked = view.languages_with_errors.length;
    return { errors: view.errors, warnings: view.warnings, pairs: view.pairs_checked, blocked, passing: view.target_langs.length - blocked, done: true };
  }
  const landed = plan.order.slice(0, n);
  const errLangs = new Set(landed.filter((c) => (c.errors ?? 0) > 0).map((c) => c.lang));
  const doneLangs = view.languages.filter((l) => {
    const cells = plan.order.filter((c) => c.lang === l.code);
    return cells.length > 0 && cells.every((c) => landed.includes(c)) && !errLangs.has(l.code);
  }).length;
  return {
    errors: landed.reduce((s, c) => s + (c.errors ?? 0), 0),
    warnings: landed.reduce((s, c) => s + (c.warnings ?? 0), 0),
    pairs: n,
    blocked: errLangs.size,
    passing: doneLangs,
    done: false,
  };
}
