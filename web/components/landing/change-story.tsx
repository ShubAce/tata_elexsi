"use client";

import Link from "next/link";
import { ArrowRight, Check } from "lucide-react";
import { Reveal } from "@/components/ui/reveal";
import { RepCompare } from "./rep-compare";
import type { Showcase } from "./types";

const WORDS: Record<number, string> = { 10: "Ten", 12: "Twelve", 15: "Fifteen", 20: "Twenty" };
const PACK_ORDER = ["UNIT", "BOX", "SHIPPER"];
/** keep ids and ISO dates on one line (non-breaking hyphens) */
const nb = (s: string) => s.replace(/-/g, "‑");

/** The landing's signature: one real change (notice RW-001, change C1) shown on a real label, v1 (EC REP) -> v2 (EU REP). */
export function ChangeStory({ data }: { data: Showcase }) {
  const c = data.change;
  const packs = PACK_ORDER.filter((k) => c.by_pack_level?.[k])
    .map((k) => `${c.by_pack_level[k]} ${k.toLowerCase()}`)
    .join(" · ");
  const pass = c.verdicts?.PASS ?? 0;
  const facts = [
    <>
      <span className="tnum font-medium text-fg">
        {c.affected} of {c.of}
      </span>{" "}
      labels affected: {packs}, EU only
    </>,
    <>
      <span className="tnum font-medium text-fg">{pass}</span> new versions verified PASS by the blind verifier
    </>,
    <>
      <span className="tnum font-medium text-fg">{c.stock.toLocaleString("en-US")}</span> pre‑printed labels in stock stay usable until{" "}
      <span className="tnum whitespace-nowrap">{nb(c.use_up_until)}</span>, so nothing is scrapped
    </>,
  ];
  return (
    <section id="change" className="relative scroll-mt-[-32px] pt-32">
      <div className="relative mx-auto max-w-[1200px] px-6">
        <Reveal inView className="max-w-[900px]">
          <div data-anchor className="eyebrow">
            A standard changes
          </div>
          <h2 className="mt-3 text-[44px] leading-[1.08] font-semibold tracking-[-0.035em] max-md:text-[32px]">
            <span className="text-gradient box-decoration-clone">EC REP becomes EU REP.</span>{" "}
            <span className="text-fg-3 md:block">{WORDS[c.affected] ?? c.affected} labels follow, none by hand.</span>
          </h2>
        </Reveal>

        <div className="mt-10 grid grid-cols-12 items-start gap-12 max-lg:grid-cols-1 max-lg:gap-10">
          <Reveal inView delay={0.05} className="col-span-5 max-lg:col-span-1 lg:pt-2">
            <p className="text-[17px] leading-relaxed text-fg-2">
              Amendment 1 to EN ISO 15223‑1 (notice RW‑001) replaces the EC REP symbol for the EU authorised representative with EU REP.
              EC REP keeps its presumption of conformity until <span className="whitespace-nowrap">{nb(c.use_up_until)}</span>, so switching
              now is a planned company change, not a recall. Once Regulatory Affairs signs change order{" "}
              <span className="mono text-[15px] whitespace-nowrap text-fg">{nb(c.change_order)}</span>, LabelTwin recompiles and
              re‑verifies every label that prints the symbol.
            </p>
            <ul className="mt-7 space-y-3">
              {facts.map((f, i) => (
                <li key={i} className="flex gap-3 text-[14.5px] leading-snug text-fg-2">
                  <span className="mt-px grid size-5 shrink-0 place-items-center rounded-full bg-pass-soft text-pass-2 ring-1 ring-pass/30">
                    <Check className="size-3" strokeWidth={3} />
                  </span>
                  <span>{f}</span>
                </li>
              ))}
            </ul>
            <Link
              href="/reg-watch"
              className="group mt-8 inline-flex items-center gap-2 text-[14.5px] font-medium text-accent-2 transition-colors hover:text-accent"
            >
              Run it yourself in the Studio <ArrowRight className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
            </Link>
            <p className="mt-6 text-[12.5px] leading-snug text-fg-3">
              Change {c.id} / {nb(c.change_order)}; machine time measured on this prototype. The notice is paraphrased for the demo; the{" "}
              {nb(c.use_up_until)} date follows Implementing Decision (EU) 2026/1231 as corrected and must be confirmed by RA. Products and
              stock are synthetic.
            </p>
          </Reveal>
          <Reveal inView delay={0.12} className="col-span-7 max-lg:col-span-1">
            <div className="ring-gradient rounded-[22px] bg-card/60 p-2 shadow-[0_40px_120px_-40px_color-mix(in_srgb,var(--color-accent)_30%,transparent)] light:bg-card light:shadow-raised">
              <RepCompare before={data.artefacts.v1} after={data.artefacts.v2} product="EU box label MTC‑PB‑3015" />
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
