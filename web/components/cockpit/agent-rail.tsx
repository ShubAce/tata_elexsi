"use client";

import Link from "next/link";
import { motion, useReducedMotion, type Variants } from "motion/react";
import { Languages, PackageCheck, PenTool, Radar, ScanSearch, Signature, WandSparkles, Waypoints, type LucideIcon } from "lucide-react";
import { Pill } from "@/components/ui/pill";
import { Tip } from "@/components/ui/tooltip";
import { cn, fmtInt } from "@/lib/utils";
import { shortUtc } from "./format";
import { Count, EASE } from "./motion";
import type { Agent, Gate, Overview } from "./types";

const ICON: Record<string, LucideIcon> = {
  regwatch: Radar,
  impact: Waypoints,
  author: WandSparkles,
  design: PenTool,
  translate: Languages,
  verify: ScanSearch,
};

/** One-line job of each agent (the full role from the engine is the tooltip). */
const BLURB: Record<string, string> = {
  regwatch: "notice → validated rule delta",
  impact: "graph traversal → affected labels",
  author: "prompt → change request, new phrases",
  design: "constraint layout → PDF, PNG, Label-BOM",
  translate: "termbase, placeholder and fit QA",
  verify: "blind check of the artwork + redline",
};

const RAIL_S = 0.9; // the rail draws left -> right in this time; nodes and gates appear as it passes them

/** The most frequent ledger events of an agent, e.g. "45 compile". */
function topKinds(kinds: Record<string, number>) {
  return Object.entries(kinds)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 2)
    .map(([k, n]) => `${fmtInt(n)} ${k.replace(/_/g, " ")}`)
    .join(" · ");
}

const nodeVariants = (i: number, n: number): Variants => ({
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.42, ease: EASE, delay: 0.08 + (RAIL_S * i) / n } },
});

function Node({ agent, live, liveCount, i, n }: { agent: Agent; live: boolean; liveCount: number; i: number; n: number }) {
  const Icon = ICON[agent.key] ?? ScanSearch;
  const events = agent.events + liveCount;
  const active = events > 0;
  return (
    <motion.div variants={nodeVariants(i, n)} className="min-w-0">
      <Link
        href={agent.href}
        className="group/node relative flex min-w-0 flex-col items-center rounded-xl px-1.5 pt-0 pb-1 text-center outline-none focus-visible:ring-2 focus-visible:ring-accent"
        aria-label={`${agent.name} agent: ${events} ledger events. Open its page`}
        title={agent.role}
      >
        <span
          className={cn(
            "relative z-[1] grid size-11 place-items-center rounded-xl ring-1 transition-[box-shadow,transform,background-color] duration-200 group-hover/node:-translate-y-0.5 group-active/node:scale-95",
            // opaque fills: the rail line runs behind the nodes and must not show through the soft tint
            active
              ? "[background:linear-gradient(var(--color-accent-soft),var(--color-accent-soft)),var(--color-card)] text-accent-2 ring-accent-line"
              : "bg-card text-fg-3 ring-line-2 group-hover/node:text-fg-2",
            live && "shadow-glow-accent",
          )}
        >
          <Icon className="size-[18px]" strokeWidth={1.8} />
          {live && <span className="absolute -top-1 -right-1 size-2.5 animate-pulse-dot rounded-full bg-accent text-accent ring-2 ring-card" />}
        </span>
        <span className="mt-3 text-[13.5px] leading-5 font-semibold text-fg transition-colors group-hover/node:text-accent-2">{agent.name}</span>
        <span className="mt-0.5 line-clamp-2 min-h-[33px] max-w-[150px] text-[12px] leading-snug text-fg-3">{BLURB[agent.key] ?? agent.role}</span>
        <span className="mt-2.5 flex items-baseline gap-1">
          <span className={cn("text-[20px] leading-none font-semibold tracking-[-0.02em]", active ? "text-fg" : "text-fg-3")}>
            <Count value={events} delay={0.15 + (RAIL_S * i) / n} duration={0.8} />
          </span>
          <span className="text-[12px] text-fg-3">event{events === 1 ? "" : "s"}</span>
        </span>
        <span className="mt-1 max-w-[160px] truncate text-[11.5px] text-fg-3">
          {live ? <span className="text-accent-2">running now</span> : active ? topKinds(agent.kinds) || shortUtc(agent.last) : "standing by"}
        </span>
        {active && !live && agent.last && <span className="mt-0.5 text-[11px] text-fg-3">{shortUtc(agent.last)}</span>}
      </Link>
    </motion.div>
  );
}

function GateMarker({ gate, left, delay }: { gate: Gate; left: string; delay: number }) {
  return (
    <div className="absolute top-[22px] z-[2] -translate-x-1/2 -translate-y-1/2" style={{ left }}>
      <motion.div
        variants={{
          hidden: { opacity: 0, scale: 0.6 },
          show: { opacity: 1, scale: 1, transition: { delay, type: "spring", stiffness: 480, damping: 22 } },
        }}
      >
      <Tip
        content={
          <span className="block max-w-[260px]">
            <b className="font-semibold text-fg">Human gate · {gate.title}</b>
            <span className="mt-1 block">{gate.text}</span>
            <span className="mt-1.5 block text-fg-3">
              {gate.count} simulated e-signature{gate.count === 1 ? "" : "s"} in the ledger
            </span>
          </span>
        }
      >
        <button
          type="button"
          className={cn(
            "flex h-[22px] cursor-help items-center gap-1 rounded-full border bg-card pr-2 pl-1.5 text-[11px] font-medium whitespace-nowrap transition-colors",
            gate.count > 0 ? "border-line-3 text-fg" : "border-line-2 text-fg-3 hover:text-fg-2",
          )}
          aria-label={`Human gate: ${gate.title}, ${gate.count} e-signatures`}
        >
          <Signature className="size-3" />
          <span className="hidden min-[1440px]:inline">{gate.who}</span>
          <span className={cn("tnum", gate.count > 0 ? "text-pass-2" : "text-fg-3")}>{gate.count}</span>
        </button>
      </Tip>
      </motion.div>
    </div>
  );
}

export function AgentRail({
  ov,
  liveAgent,
  liveCount,
  className,
}: {
  ov: Overview;
  /** agent key that is running a job started on this page (e.g. "verify") */
  liveAgent: string | null;
  /** ledger events that agent has written in the running job (not yet in the overview) */
  liveCount: number;
  className?: string;
}) {
  const reduce = useReducedMotion();
  const agents = ov.agents;
  const n = agents.length + 1; // + released
  const center = (i: number) => (i + 0.5) / n;
  const pct = (x: number) => `${x * 100}%`;
  const gateAt = (key: string) => (agents.findIndex((a) => a.key === key) + 1) / n;
  const firstActive = agents.findIndex((a) => a.events > 0);
  const lineLeft = center(0);
  const lineRight = 1 - center(n - 1);

  return (
    <section className={cn("card min-w-0", className)} aria-label="Agent pipeline">
      <header className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <h2 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">Six agents, human-gated</h2>
          <p className="mt-0.5 text-[13px] leading-snug text-fg-3">
            AI proposes, rules verify, humans approve — every step is a ledger event; a person e-signs at each gate
          </p>
        </div>
        <Pill tone="neutral" icon={<Signature />}>
          <span className="tnum">{fmtInt(ov.signatures)}</span> human e-signature{ov.signatures === 1 ? "" : "s"} · simulated
        </Pill>
      </header>

      <motion.div
        className="relative mx-5 mt-6 mb-5"
        initial={reduce ? false : "hidden"}
        whileInView="show"
        viewport={{ once: true, margin: "0px 0px -60px 0px" }}
      >
        {/* the rail */}
        <motion.div
          className="absolute top-[22px] h-px origin-left bg-line-2"
          style={{ left: pct(lineLeft), right: pct(lineRight) }}
          variants={{ hidden: { scaleX: 0 }, show: { scaleX: 1, transition: { duration: RAIL_S, ease: EASE } } }}
          aria-hidden
        />
        {firstActive >= 0 && (
          <>
            <motion.div
              className="absolute top-[22px] h-px origin-left bg-linear-to-r from-accent/10 via-accent/50 to-accent/80"
              style={{ left: pct(center(firstActive)), right: pct(lineRight) }}
              variants={{ hidden: { scaleX: 0 }, show: { scaleX: 1, transition: { duration: RAIL_S, ease: EASE, delay: 0.2 } } }}
              aria-hidden
            />
            {/* one soft light travels along the active part of the pipeline */}
            {!reduce && (
              <div className="pointer-events-none absolute top-[20.5px] h-1 overflow-hidden" style={{ left: pct(center(firstActive)), right: pct(lineRight) }} aria-hidden>
                <span className="absolute top-0 h-1 w-16 animate-flow rounded-full bg-linear-to-r from-transparent via-accent to-transparent opacity-80 [animation-delay:1.2s]" />
              </div>
            )}
          </>
        )}
        {ov.gates.map((g) => (
          <GateMarker key={g.key} gate={g} left={pct(gateAt(g.after))} delay={0.1 + RAIL_S * gateAt(g.after)} />
        ))}

        <div className="relative grid" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}>
          {agents.map((a, i) => (
            <Node key={a.key} agent={a} i={i} n={n} live={liveAgent === a.key} liveCount={liveAgent === a.key ? liveCount : 0} />
          ))}
          <motion.div variants={nodeVariants(n - 1, n)} className="min-w-0">
            <Link
              href="/audit-trail"
              className="group/node relative flex min-w-0 flex-col items-center rounded-xl px-1.5 pb-1 text-center outline-none focus-visible:ring-2 focus-visible:ring-accent"
              aria-label="Released labels: open the audit trail"
            >
              <span className="relative z-[1] grid size-11 place-items-center rounded-xl text-pass-2 ring-1 ring-pass/40 transition-transform duration-200 [background:linear-gradient(var(--color-pass-soft),var(--color-pass-soft)),var(--color-card)] group-hover/node:-translate-y-0.5 group-active/node:scale-95">
                <PackageCheck className="size-[18px]" strokeWidth={1.8} />
              </span>
              <span className="mt-3 text-[13.5px] leading-5 font-semibold text-fg transition-colors group-hover/node:text-accent-2">Released</span>
              <span className="mt-0.5 line-clamp-2 min-h-[33px] max-w-[150px] text-[12px] leading-snug text-fg-3">to production after RA + QA sign</span>
              <span className="mt-2.5 flex items-baseline gap-1">
                <span className="text-[20px] leading-none font-semibold tracking-[-0.02em] text-fg">
                  <Count value={ov.released.labels} delay={0.15 + RAIL_S} duration={0.8} />
                </span>
                <span className="text-[12px] text-fg-3">labels</span>
              </span>
              <span className="mt-1 text-[11.5px] text-fg-3">
                in {ov.released.events} release{ov.released.events === 1 ? "" : "s"}
              </span>
            </Link>
          </motion.div>
        </div>
      </motion.div>
    </section>
  );
}
