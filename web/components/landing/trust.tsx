import { Bot, Check, ListChecks, PenLine, X } from "lucide-react";
import { Reveal } from "@/components/ui/reveal";
import { cn } from "@/lib/utils";
import { SectionHead } from "./section-head";
import type { Evidence } from "./types";

const PILLARS = [
  {
    icon: Bot,
    title: "AI proposes",
    text: "Six agents, three of which use a language model: Reg‑Watch reads notices, Author turns requests into change requests and drafts phrases, Translate explains QA findings. They run on Google’s Gemini API (when a key is set — about 1–2 s per model call, about 6–7 s for a batch of translation notes) or a local Gemma 4 model, with a rules‑only fallback. Impact, Design and Verify are deterministic code. Every model output is schema‑validated and tagged with the model that produced it.",
  },
  {
    icon: ListChecks,
    title: "Rules verify",
    text: "Versioned rule packs encode EU MDR 2017/745 (Annex I 23.2–23.3, Art. 10(11), Art. 20), FDA 21 CFR 801 and 830 (UDI), Japan’s PMD Act (simplified), GS1 and EN ISO 15223‑1, each clause with its source. A blind verifier re‑reads the finished artwork (text layer, GS1 barcodes, symbols) instead of trusting the generator.",
  },
  {
    icon: PenLine,
    title: "Humans sign",
    text: "Nothing prints without a person: RA approves change orders, RA and QA release, linguists sign translations. The compiler refuses unapproved text, so a GenAI‑drafted warning stays PENDING until RA and a linguist sign it, and a prompt without an approved change order is refused. Every signature is a ledger record.",
    gold: true,
  },
];

const ISNT = [
  [
    "Real products or labels",
    "the company, products, lots, stock and translations are fictitious; regulatory notices are our paraphrased summaries of real instruments, not their text",
  ],
  [
    "Tested on real‑world artwork",
    "recall was measured on labels LabelTwin rendered itself; third‑party files, scans and photos were not evaluated",
  ],
  [
    "21 CFR Part 11 compliant",
    "e‑signatures are simulated (no identity check) and the ledger anchor is a local file, not an external time stamp",
  ],
  ["Regulatory advice", "rule packs are simplified encodings to be validated by RA (the Japanese pack by JP RA)"],
] as const;

export function Trust({ qa2 }: { qa2: Evidence["qa2"] }) {
  const IS: [string, string][] = [
    ["A working engine", "compiler, knowledge graph, blind verifier and ledger, all running"],
    ["Measured on this prototype", "the recall, timing and throughput figures are reproducible from the repository"],
    ["Runs on one laptop", "with the Gemini API (cloud), or fully offline with a local Gemma 4"],
  ];
  if (qa2 && qa2.n > qa2.blocked)
    IS.push(["Open about its misses", `before its fixes, a second QA pass got ${qa2.n - qa2.blocked} of ${qa2.n} new defect types past the checker`]);
  return (
    <section id="trust" className="relative mx-auto max-w-[1200px] scroll-mt-[-32px] px-6 pt-32">
      <SectionHead eyebrow="Trust & limits" title="Automation you can audit">
        Language models draft, deterministic rules decide and people sign. Each layer checks the one before it.
      </SectionHead>
      <div className="mt-14 grid grid-cols-3 gap-4 max-lg:grid-cols-1">
        {PILLARS.map((p, i) => (
          <Reveal key={p.title} inView delay={i * 0.07}>
            <div className={cn("card h-full p-6 transition-colors duration-200", p.gold ? "border-gold-line" : "hover:border-line-2")}>
              <span
                className={cn(
                  "grid size-10 place-items-center rounded-[14px] ring-1",
                  p.gold ? "bg-card text-gold-2 shadow-glow-gold ring-gold-line" : "bg-tint/[.04] text-accent-2 ring-line-2",
                )}
              >
                <p.icon className="size-5" strokeWidth={1.8} />
              </span>
              <h3 className="mt-5 text-[17px] font-semibold tracking-[-0.01em] text-fg">{p.title}</h3>
              <p className="mt-2 text-[14px] leading-relaxed text-fg-2">{p.text}</p>
            </div>
          </Reveal>
        ))}
      </div>
      <Reveal inView delay={0.1}>
        <div className="card mt-4 grid grid-cols-2 divide-x divide-line overflow-hidden max-lg:grid-cols-1 max-lg:divide-x-0 max-lg:divide-y">
          <div className="p-6">
            <h3 className="label-xs">What this prototype is</h3>
            <ul className="mt-4 space-y-3">
              {IS.map(([k, t]) => (
                <li key={k} className="flex gap-3 text-[14px] leading-snug text-fg-2">
                  <Check className="mt-0.5 size-4 shrink-0 text-pass-2" aria-hidden />
                  <span>
                    <span className="font-medium text-fg">{k}:</span> {t}
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div className="p-6">
            <h3 className="label-xs">What it is not</h3>
            <ul className="mt-4 space-y-3">
              {ISNT.map(([k, t]) => (
                <li key={k} className="flex gap-3 text-[14px] leading-snug text-fg-2">
                  <X className="mt-0.5 size-4 shrink-0 text-fg-3" aria-hidden />
                  <span>
                    <span className="font-medium text-fg">{k}:</span> {t}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Reveal>
    </section>
  );
}
