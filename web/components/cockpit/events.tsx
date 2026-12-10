"use client";

import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, Blocks, PackageCheck, RotateCcw, Signature } from "lucide-react";
import { EmptyState } from "@/components/ui/empty";
import { verdictTone } from "@/components/ui/pill";
import type { TimelineItem } from "@/components/ui/timeline";
import type { Tone } from "@/lib/types";
import { actorText, cutTitle, tidyLedgerText } from "@/lib/text";
import { cn, fmtTime, trunc } from "@/lib/utils";
import { EASE } from "./motion";
import type { EventBrief } from "./types";

function toneOf(e: EventBrief): Tone {
  if (e.event === "verify") return verdictTone(e.verdict);
  if (e.event === "rejected") return "fail";
  if (e.event === "demo_reset" || e.event === "note") return "neutral";
  return "info";
}

function iconOf(e: EventBrief) {
  if (e.event === "approved" && e.actor_type === "human") return <Signature />;
  if (e.event === "released") return <PackageCheck />;
  if (e.event === "demo_reset") return <RotateCcw />;
  return undefined;
}

/** Ledger records as timeline items (event name in mono, actor, seq + UTC time, one-line summary; a cut summary shows
 *  in full on hover). */
export function eventItems(events: EventBrief[], summaryLen = 140): TimelineItem[] {
  return events.map((e) => {
    const full = tidyLedgerText(e.summary);
    const shown = trunc(full, summaryLen);
    return {
      key: String(e.seq),
      tone: toneOf(e),
      icon: iconOf(e),
      title: (
        <span className="flex min-w-0 items-baseline gap-2">
          <span className="mono shrink-0 text-[12.5px] text-accent-2">{e.event}</span>
          <span className="truncate font-normal text-fg-2">{actorText(e.actor)}</span>
        </span>
      ),
      meta: (
        <span className="mono tnum text-[11.5px]">
          #{e.seq} · {fmtTime(e.ts)}
        </span>
      ),
      body: (
        <span className="line-clamp-1 text-fg-3" {...cutTitle(full, shown !== full)}>
          {shown}
        </span>
      ),
    };
  });
}

/* Same marks as the shared <Timeline>, so the two read as one system. */
const DOT: Record<Tone, string> = {
  pass: "bg-pass-2 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-pass)_15%,transparent)]",
  fail: "bg-fail-2 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-fail)_15%,transparent)]",
  warn: "bg-warn-2 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-warn)_15%,transparent)]",
  info: "bg-accent shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-accent)_15%,transparent)]",
  gold: "bg-gold shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-gold)_18%,transparent)]",
  navy: "bg-fg-2 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-tint)_6%,transparent)]",
  neutral: "bg-fg-3 shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-tint)_5%,transparent)]",
};

/** The shared Timeline look, with motion: records that arrive while a job runs slide in at the top. */
function LiveTimeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="relative">
      <AnimatePresence initial={false} mode="popLayout">
        {items.map((it, i) => (
          <motion.li
            key={it.key}
            layout="position"
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, transition: { duration: 0.15 } }}
            transition={{ duration: 0.32, ease: EASE, layout: { type: "spring", stiffness: 420, damping: 40 } }}
            className="relative flex gap-3.5 pb-5 last:pb-0"
          >
            {i < items.length - 1 && <span className="absolute top-5 bottom-0 left-[9.5px] w-px bg-line-2" aria-hidden />}
            <span className="relative mt-1 grid size-5 shrink-0 place-items-center">
              {it.icon ? (
                <span className="grid size-5 place-items-center rounded-full bg-raised text-fg-2 ring-1 ring-line-2 [&_svg]:size-3">{it.icon}</span>
              ) : (
                <i className={cn("size-2 rounded-full", DOT[it.tone ?? "neutral"])} />
              )}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                <div className="min-w-0 text-[13.5px] font-medium text-fg">{it.title}</div>
                {it.meta && <div className="shrink-0 text-[12px] text-fg-3">{it.meta}</div>}
              </div>
              {it.body && <div className="mt-1 text-[13px] leading-snug text-fg-2">{it.body}</div>}
            </div>
          </motion.li>
        ))}
      </AnimatePresence>
    </ol>
  );
}

export function RecentEvents({ events, live, className }: { events: EventBrief[]; live: boolean; className?: string }) {
  const items = eventItems(events);

  return (
    <section className={cn("card flex h-full min-w-0 flex-col", className)} aria-label="Recent audit events">
      <header className="flex items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">
            Recent audit events
            <AnimatePresence>
              {live && (
                <motion.span
                  key="live"
                  initial={{ opacity: 0, scale: 0.6 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.6 }}
                  className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2 text-[11px] leading-5 font-medium text-accent-2 ring-1 ring-accent-line"
                >
                  <span className="inline-block size-1.5 animate-pulse-dot rounded-full bg-accent text-accent" aria-hidden />
                  live
                </motion.span>
              )}
            </AnimatePresence>
          </h2>
          <p className="mt-0.5 text-[13px] leading-snug text-fg-3">Newest first · hash-chained ledger · times in UTC</p>
        </div>
        <Link
          href="/audit-trail"
          className="group/link inline-flex shrink-0 items-center gap-1 rounded-md pt-1 text-[12.5px] font-medium text-accent-2 outline-none hover:text-fg focus-visible:ring-2 focus-visible:ring-accent"
        >
          Audit trail
          <ArrowRight className="size-3.5 transition-transform group-hover/link:translate-x-0.5" />
        </Link>
      </header>
      <div className="flex-1 overflow-hidden px-5 pt-4 pb-5">
        {items.length ? (
          <LiveTimeline items={items} />
        ) : (
          <EmptyState icon={<Blocks />} title="No ledger records yet" className="py-8">
            The first record is written when the portfolio is compiled.
          </EmptyState>
        )}
      </div>
    </section>
  );
}
