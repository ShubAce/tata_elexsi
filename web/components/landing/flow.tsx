"use client";

import Link from "next/link";
import { ArrowUpRight, FileCheck, PenLine, Radar, ShieldCheck, Waypoints } from "lucide-react";
import { motion, useInView } from "motion/react";
import { useRef } from "react";
import { cn } from "@/lib/utils";
import { SectionHead } from "./section-head";

const EASE = [0.22, 1, 0.36, 1] as const;

const STEPS = [
  {
    icon: Radar,
    title: "Read the notice",
    text: "The Reg‑Watch agent turns a notice into a structured rule change, checked against a schema and the current rule packs.",
    who: "AI · checked by rules",
    href: "/reg-watch",
  },
  {
    icon: Waypoints,
    title: "Trace the impact",
    text: "One knowledge‑graph search finds every label, pack level and language the rule touches.",
    who: "deterministic",
    href: "/knowledge-graph",
  },
  {
    icon: PenLine,
    title: "RA approves",
    text: "Regulatory Affairs e‑signs the change order. Nothing is rebuilt before that.",
    who: "human gate",
    href: "/reg-watch",
    gold: true,
  },
  {
    icon: FileCheck,
    title: "Recompile & verify blind",
    text: "Each label is rebuilt, then re‑read by a verifier that sees only the artwork, never the data that made it.",
    who: "deterministic",
    href: "/inspector",
  },
  {
    icon: ShieldCheck,
    title: "RA + QA release",
    text: "Regulatory Affairs and QA sign the release. Every step, agent or human, becomes a ledger record.",
    who: "human gate · tamper‑evident",
    href: "/audit-trail",
    gold: true,
  },
];

/** The governed flow. When it scrolls into view the rail draws from step 1 to 5 and the steps arrive in step with it;
 *  then one pulse runs along the rail twice and stops (clipped to the rail). */
export function Flow() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-120px" });
  return (
    <section id="how" className="relative mx-auto max-w-[1200px] scroll-mt-[-32px] px-6 pt-32">
      <SectionHead eyebrow="How it works" title="From notice to released label">
        One governed flow. Labels stop being documents edited by hand: they become build artifacts, generated, checked, approved and
        traceable.
      </SectionHead>
      <div ref={ref} className="relative mt-14">
        {/* the rail: draws on view, then a pulse travels it twice */}
        <div className="absolute top-[27px] right-[10%] left-[10%] h-px bg-line-2 max-lg:hidden" aria-hidden>
          <motion.div
            className="absolute inset-0 origin-left bg-[linear-gradient(90deg,var(--color-accent-line),var(--color-accent),var(--color-gold-line))]"
            initial={{ scaleX: 0 }}
            animate={inView ? { scaleX: 1 } : undefined}
            transition={{ duration: 1.5, ease: [0.65, 0, 0.35, 1], delay: 0.15 }}
          />
          <div className="absolute inset-x-0 -top-px h-[3px] overflow-hidden">
            {inView && (
              <span className="absolute inset-0 animate-[lt-track_3.4s_cubic-bezier(.45,0,.55,1)_1.9s_2_both]">
                <span className="absolute inset-y-0 right-full w-28 rounded-full bg-[linear-gradient(90deg,transparent,var(--color-accent-2),transparent)]" />
              </span>
            )}
          </div>
        </div>
        <ol className="relative grid grid-cols-5 gap-5 max-lg:grid-cols-1 max-lg:gap-8">
          {STEPS.map((s, i) => (
            <motion.li
              key={s.title}
              initial={{ opacity: 0, y: 14 }}
              animate={inView ? { opacity: 1, y: 0 } : undefined}
              transition={{ duration: 0.5, ease: EASE, delay: 0.1 + i * 0.3 }}
            >
              <Link
                href={s.href}
                aria-label={`Step ${i + 1}: ${s.title}`}
                aria-describedby={`flow-step-${i}`}
                className="group block rounded-xl px-1 pb-2 text-center"
              >
                <span
                  className={cn(
                    "relative mx-auto grid size-14 place-items-center rounded-[20px] ring-1 transition-[transform,box-shadow] duration-200 group-hover:-translate-y-1",
                    s.gold
                      ? "bg-card text-gold-2 shadow-glow-gold ring-gold-line"
                      : "bg-card text-accent-2 shadow-raised ring-line-2 group-hover:shadow-glow-accent",
                  )}
                >
                  <s.icon className="size-6" strokeWidth={1.7} />
                  <span
                    aria-hidden
                    className="absolute -top-2 -right-2 grid size-5 place-items-center rounded-full bg-canvas text-[11px] font-semibold text-fg-3 ring-1 ring-line-2"
                  >
                    {i + 1}
                  </span>
                </span>
                <h3 className="mt-5 inline-flex items-center gap-1 text-[15.5px] font-semibold text-fg transition-colors duration-150 group-hover:text-accent-2">
                  {s.title}
                  <ArrowUpRight className="size-3.5 -translate-x-1 opacity-0 transition-[opacity,transform] duration-200 group-hover:translate-x-0 group-hover:opacity-100" />
                </h3>
                <p id={`flow-step-${i}`} className="mx-auto mt-2 max-w-[224px] text-[13.5px] leading-relaxed text-fg-2">
                  {s.text}
                </p>
                <div className={cn("mt-3 text-[11.5px] font-medium tracking-[.06em] uppercase", s.gold ? "text-gold-2" : "text-fg-3")}>{s.who}</div>
              </Link>
            </motion.li>
          ))}
        </ol>
      </div>
    </section>
  );
}
