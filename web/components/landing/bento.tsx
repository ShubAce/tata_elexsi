"use client";

import Link from "next/link";
import { ArrowRight, ArrowUpRight, Blocks, Languages, PenLine, Radar, ScanSearch, ShieldCheck, Waypoints } from "lucide-react";
import { motion, useInView } from "motion/react";
import { useRef } from "react";
import { Reveal } from "@/components/ui/reveal";
import { actorText } from "@/lib/text";
import { cn, shortHash } from "@/lib/utils";
import { SectionHead } from "./section-head";
import type { Evidence, Showcase, TqaMatrix } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
const pct = (x: number, d = 2) => `${(x * 100).toFixed(d)} %`;

/** A bento tile = one link to a Studio page. Hover: hairline brightens, a cyan spotlight follows the cursor, the visual
 *  plays its micro-animation. The visual is aria-hidden; the link is named by its title and described by its text. */
function Tile({
  id,
  href,
  icon: Icon,
  title,
  text,
  className,
  children,
  delay = 0,
}: {
  id: string;
  href: string;
  icon: React.ElementType;
  title: string;
  text: React.ReactNode;
  className?: string;
  children: React.ReactNode;
  delay?: number;
}) {
  return (
    <Reveal inView delay={delay} className={className}>
      <Link
        href={href}
        aria-labelledby={`${id}-t`}
        aria-describedby={`${id}-d`}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
          e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
        }}
        className="group card card-hover relative flex h-full flex-col overflow-hidden p-6"
      >
        <span
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(340px_circle_at_var(--mx,50%)_var(--my,0px),color-mix(in_srgb,var(--color-accent)_9%,transparent),transparent_70%)] opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        />
        <div className="relative flex items-start justify-between">
          <span className="grid size-9 place-items-center rounded-[13px] bg-tint/[.04] text-accent-2 ring-1 ring-line-2 transition-colors duration-200 group-hover:ring-accent-line">
            <Icon className="size-[18px]" strokeWidth={1.8} />
          </span>
          <ArrowUpRight className="size-4 text-fg-3 transition-[color,transform] duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-fg" />
        </div>
        <h3 id={`${id}-t`} className="relative mt-4 text-[17px] font-semibold tracking-[-0.01em] text-fg">
          {title}
        </h3>
        <p id={`${id}-d`} className="relative mt-1.5 text-[14px] leading-relaxed text-fg-2">
          {text}
        </p>
        <div aria-hidden className="relative mt-6 flex min-h-0 flex-1 flex-col">
          {children}
        </div>
      </Link>
    </Reveal>
  );
}

// ------------------------------------------------------------------------------------------------ impact grid
const MARKETS = ["EU", "US", "JP"];
const PACKS = ["UNIT", "BOX", "SHIPPER"];

/** Real portfolio structure: SKUs (rows) x market · pack level. The 15 EU labels light up one after another on view
 *  (the impact fan-out) and ripple on hover. */
function ImpactGrid({ thumbs, affected }: { thumbs: Showcase["thumbs"]; affected: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });
  const skus = [...new Set(thumbs.map((t) => t.id.split("_")[0]))].sort();
  const has = new Set(thumbs.map((t) => t.id));
  let k = 0;
  return (
    <div ref={ref} className="flex flex-1 flex-col justify-center gap-5">
      <div className="grid grid-cols-[92px_repeat(3,minmax(0,1fr))] gap-x-3 max-sm:grid-cols-[76px_repeat(3,minmax(0,1fr))]">
        <span />
        {MARKETS.map((m) => (
          <div key={m} className={cn("pb-2 text-center text-[11.5px] font-semibold tracking-[.06em]", m === "EU" ? "text-fg" : "text-fg-3")}>
            {m}
          </div>
        ))}
        {skus.map((sku) => (
          <div key={sku} className="contents">
            <div className="mono flex items-center text-[11.5px] text-fg-3">{sku}</div>
            {MARKETS.map((m) => (
              <div key={m} className="grid grid-cols-3 gap-1 py-1">
                {PACKS.map((pk) => {
                  const id = `${sku}_${m}_${pk}`;
                  if (!has.has(id)) return <span key={pk} />;
                  if (m !== "EU") return <span key={pk} className="h-4 rounded-[4px] bg-tint/[.06] ring-1 ring-line-2" />;
                  const n = k++;
                  return (
                    <span
                      key={pk}
                      className="relative h-4 overflow-hidden rounded-[4px] bg-tint/[.06] ring-1 ring-line-2 transition-transform duration-300 ease-out group-hover:-translate-y-[2px]"
                      style={{ transitionDelay: `${n * 22}ms` }}
                    >
                      <motion.span
                        className="absolute inset-0 bg-gold"
                        initial={{ opacity: 0 }}
                        animate={inView ? { opacity: 1 } : undefined}
                        transition={{ duration: 0.3, delay: 0.25 + n * 0.045 }}
                      />
                    </span>
                  );
                })}
              </div>
            ))}
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[12.5px] text-fg-3">
        <span className="flex items-center gap-2">
          <i className="size-2 rounded-[3px] bg-gold" /> affected ({affected}): unit · box · shipper
        </span>
        <span className="flex items-center gap-2">
          <i className="size-2 rounded-[3px] bg-tint/[.12] ring-1 ring-line-2" /> unchanged ({thumbs.length - affected})
        </span>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ graph schematic
/** Schematic of the real neighbourhood of authorised_rep on MTC-PB-3015_EU_BOX (node names from /api/knowledge-graph/graph).
 *  Edges draw out from the element on view; on hover they brighten. */
const GN = {
  clause: { x: 84, y: 46, t: "MDR Annex I 23.2(d)", s: "stroke-accent", f: "fill-accent" },
  el: { x: 84, y: 130, t: "authorised_rep", s: "stroke-accent", f: "fill-accent", focus: true, mono: true },
  sym: { x: 350, y: 22, t: "5.1.2 · EC REP", s: "stroke-series-4", f: "fill-series-4" },
  sym2: { x: 350, y: 60, t: "5.1.2 · EU REP", s: "stroke-series-4", f: "fill-series-4", dashed: true },
  src: { x: 350, y: 100, t: "MDM record", s: "stroke-series-3", f: "fill-series-3" },
  label: { x: 350, y: 140, t: "MTC-PB-3015_EU_BOX", s: "stroke-fg-3", f: "fill-fg-3", mono: true },
  appr: { x: 350, y: 178, t: "RA + QA e-signatures", s: "stroke-pass", f: "fill-pass" },
} as const;
type GKey = keyof typeof GN;
/** pill width from its label (11.5 px type; mono is wider) */
const W = (n: (typeof GN)[GKey]) => 28 + n.t.length * ("mono" in n && n.mono ? 7.05 : 6.45);
/** element -> its targets (curves); the clause -> element link and the same-column links are straight */
const GE: GKey[] = ["sym", "src", "label"];

function MiniGraph() {
  const ref = useRef<SVGSVGElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const E = GN.el;
  const curve = (b: GKey) => {
    const B = GN[b];
    const x1 = E.x + W(E) / 2;
    const x2 = B.x - W(B) / 2;
    const mx = (x1 + x2) / 2;
    return `M${x1},${E.y} C${mx},${E.y} ${mx},${B.y} ${x2},${B.y}`;
  };
  const vline = (a: GKey, b: GKey) => `M${GN[a].x},${GN[a].y + 12} L${GN[b].x},${GN[b].y - 12}`;
  const links: { d: string; dashed?: boolean; delay: number }[] = [
    { d: vline("clause", "el"), delay: 0.15 },
    ...GE.map((b, i) => ({ d: curve(b), delay: 0.35 + i * 0.12 })),
    { d: vline("sym", "sym2"), dashed: true, delay: 0.8 },
    { d: vline("label", "appr"), delay: 0.9 },
  ];
  return (
    <svg ref={ref} viewBox="0 0 440 196" className="h-auto w-full overflow-visible" role="presentation">
      {links.map((l) => (
        <motion.path
          key={l.d}
          d={l.d}
          fill="none"
          strokeWidth={1.3}
          strokeDasharray={l.dashed ? "3 3" : undefined}
          className="stroke-line-3 transition-[stroke] duration-300 group-hover:stroke-accent-line"
          initial={l.dashed ? { opacity: 0 } : { pathLength: 0, opacity: 0 }}
          animate={inView ? (l.dashed ? { opacity: 1 } : { pathLength: 1, opacity: 1 }) : undefined}
          transition={{ duration: 0.6, ease: EASE, delay: l.delay }}
        />
      ))}
      {(Object.keys(GN) as GKey[]).map((key, i) => {
        const n = GN[key];
        const w = W(n);
        const focus = "focus" in n && n.focus;
        const dashed = "dashed" in n && n.dashed;
        const mono = "mono" in n && n.mono;
        return (
          <motion.g
            key={key}
            initial={{ opacity: 0 }}
            animate={inView ? { opacity: 1 } : undefined}
            transition={{ duration: 0.35, delay: focus ? 0 : 0.25 + i * 0.08 }}
          >
            {focus && (
              <rect x={n.x - w / 2 - 4} y={n.y - 16} width={w + 8} height={32} rx={16} className="fill-accent-soft stroke-none" />
            )}
            <rect
              x={n.x - w / 2}
              y={n.y - 12}
              width={w}
              height={24}
              rx={12}
              strokeWidth={focus ? 1.5 : 1}
              strokeDasharray={dashed ? "4 3" : undefined}
              strokeOpacity={focus ? 1 : 0.75}
              className={cn(focus ? "fill-raised" : "fill-card", n.s)}
            />
            <circle cx={n.x - w / 2 + 12} cy={n.y} r={3.3} className={cn(n.f, dashed && "opacity-60")} />
            <text
              x={n.x - w / 2 + 21}
              y={n.y + 4}
              fontSize={11.5}
              className={cn(focus ? "fill-fg font-semibold" : dashed ? "fill-fg-3" : "fill-fg-2")}
              style={{ fontFamily: mono ? "var(--font-mono)" : "var(--font-sans)" }}
            >
              {n.t}
            </text>
          </motion.g>
        );
      })}
    </svg>
  );
}

// ------------------------------------------------------------------------------------------------ validation chart
function RecallChart({ e, evidence }: { e: Showcase["eval"]; evidence: Evidence }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });
  const clamp = (x: number) => Math.min(100, Math.max(0, x));
  const at = (v: number) => clamp(((v - 0.98) / 0.02) * 100);
  const lb = at(e.critical_recall_lb);
  const gate = at(e.gate);
  const art = evidence.artwork;
  const qa2 = evidence.qa2;
  return (
    <div ref={ref} className="flex flex-1 flex-col gap-4">
      <div className="rounded-lg border border-line bg-canvas/50 p-5 light:bg-raised/60">
        <div className="flex items-baseline justify-between gap-3 max-sm:flex-col-reverse max-sm:gap-0.5">
          <span className="text-[13px] text-fg-2">Critical planted defects caught (label level)</span>
          <span className="tnum text-[22px] font-semibold whitespace-nowrap text-fg">
            {e.critical_caught.toLocaleString("en-US")} <span className="text-fg-3">/ {e.critical_n.toLocaleString("en-US")}</span>
          </span>
        </div>
        {/* bar: 98 % ... 100 %; labels sit on their marks */}
        <div className="relative mt-9">
          <motion.span
            className="absolute bottom-[calc(100%+8px)] -translate-x-full text-[12.5px] whitespace-nowrap text-accent-2"
            style={{ left: `${lb}%` }}
            initial={{ opacity: 0 }}
            animate={inView ? { opacity: 1 } : undefined}
            transition={{ delay: 1.0, duration: 0.4 }}
          >
            95 % lower bound <span className="tnum font-medium">{pct(e.critical_recall_lb)}</span>
          </motion.span>
          <div className="relative h-2.5 rounded-full bg-tint/[.07]">
            <motion.div
              className="absolute inset-y-0 left-0 origin-left rounded-full bg-[linear-gradient(90deg,var(--color-azure-600),var(--color-accent))]"
              style={{ width: `${lb}%` }}
              initial={{ scaleX: 0 }}
              animate={inView ? { scaleX: 1 } : undefined}
              transition={{ duration: 1.1, ease: [0.65, 0, 0.35, 1], delay: 0.2 }}
            />
            <motion.div
              className="absolute -top-1.5 h-5.5 w-[2px] -translate-x-1/2 rounded bg-gold"
              style={{ left: `${gate}%` }}
              initial={{ opacity: 0, y: -6 }}
              animate={inView ? { opacity: 1, y: 0 } : undefined}
              transition={{ delay: 0.75, duration: 0.35, ease: EASE }}
            />
          </div>
          <div className="relative mt-2.5 h-4 text-[12px] text-fg-3 max-sm:h-9">
            <span className="tnum absolute left-0">98 %</span>
            {/* phones: the target sits on its own line so it never collides with the 100 % end label */}
            <span className="tnum absolute -translate-x-1/2 whitespace-nowrap text-gold-2 max-sm:top-5" style={{ left: `${gate}%` }}>
              target {pct(e.gate, 1)}
            </span>
            <span className="tnum absolute right-0">100 %</span>
          </div>
        </div>
        <p className="mt-4 text-[12.5px] leading-snug text-fg-3">
          Target met for single labels (false‑alarm bound {pct(e.false_alarm_ub)}, target ≤ 5 %).
          {art && (
            <>
              {" "}
              Counting each artwork once, {art.nClean ? `${art.nClean} clean artworks give` : "the clean artworks give"} a {pct(art.faUb)}{" "}
              false‑alarm bound, above the{" "}
              {pct(art.faTarget, 0)} target ({art.minClean} are needed).
            </>
          )}
          {qa2 && (
            <>
              {" "}
              Before its fixes, a second independent QA pass got {qa2.n - qa2.blocked} of {qa2.n} new defect types past the checker.
            </>
          )}
        </p>
      </div>
      <div className="mt-auto grid auto-cols-fr grid-flow-col gap-3 text-center">
        {[
          [e.defective.toLocaleString("en-US"), "planted defects"],
          ...(e.classes != null ? [[String(e.classes), "defect classes"]] : []),
          [e.clean.toLocaleString("en-US"), "clean controls"],
        ].map(([v, l]) => (
          <div key={l} className="rounded-lg border border-line bg-tint/[.02] px-3 py-3 transition-colors duration-300 group-hover:border-line-2">
            <div className="tnum text-[18px] font-semibold text-fg">{v}</div>
            <div className="mt-0.5 text-[11.5px] text-fg-3">{l}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ ledger
function LedgerChain({ data }: { data: Showcase }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const all = data.ledger.tail;
  const tail = all.slice(-4);
  const first = all.length - tail.length;
  // the chain is verified (ok): each record's previous hash IS the hash of the record before it
  const prevOf = (i: number) => (data.ledger.ok && first + i > 0 ? all[first + i - 1].hash.slice(0, 8) : null);
  return (
    <div ref={ref} className="flex flex-1 flex-col gap-5">
      {/* blocks and links are siblings so the blocks share the width; phones show the last two */}
      <div className="flex flex-1 items-center gap-2 max-sm:[&>*:nth-child(-n+4)]:hidden">
        {tail.flatMap((r, i) => {
          const human = r.event === "approved";
          const actor = actorText(r.actor); // "labeltwin" -> "LabelTwin", as everywhere in the Studio
          const [who, note] = actor.split(" · ")[0].split(/ (?=\()/);
          const prev = prevOf(i);
          const lit = "transition-colors duration-300 group-hover:text-accent-2";
          const block = (
            <motion.div
              key={r.seq}
              className={cn(
                "min-w-0 flex-1 rounded-lg border bg-canvas/60 px-3 py-2.5 transition-colors duration-300 light:bg-raised/70",
                human ? "border-gold-line" : "border-line-2 group-hover:border-line-3",
              )}
              initial={{ opacity: 0, x: -8 }}
              animate={inView ? { opacity: 1, x: 0 } : undefined}
              transition={{ duration: 0.4, ease: EASE, delay: 0.1 + i * 0.09 }}
            >
              <div className="mono flex items-center justify-between text-[11px] text-fg-3">
                #{r.seq}
                {human && <PenLine className="size-3 text-gold-2" />}
              </div>
              <div className="mono truncate text-[12px] text-accent-2">{r.event}</div>
              <div className="truncate text-[11.5px] leading-tight text-fg-2" title={actor}>
                {who}
              </div>
              <div className="truncate text-[11px] leading-tight text-fg-3">{note ?? " "}</div>
              <div className="mono mt-2 space-y-0.5 border-t border-line pt-2 text-[10.5px] leading-tight">
                <div className={cn("truncate text-fg-3", prev && lit)} style={{ transitionDelay: `${Math.max(0, i - 1) * 90}ms` }}>
                  <span className="text-fg-3/70">prev </span>
                  {prev ?? "…"}
                </div>
                <div className={cn("truncate text-fg-2", lit)} style={{ transitionDelay: `${i * 90}ms` }}>
                  <span className="text-fg-3/70">hash </span>
                  {r.hash.slice(0, 8)}
                </div>
              </div>
            </motion.div>
          );
          if (i === tail.length - 1) return [block];
          return [
            block,
            <span key={`l${r.seq}`} className="relative h-px w-4 shrink-0 overflow-hidden bg-line-3">
              <span
                className="absolute inset-0 origin-left scale-x-0 bg-accent transition-transform duration-300 ease-out group-hover:scale-x-100"
                style={{ transitionDelay: `${i * 90}ms` }}
              />
            </span>,
          ];
        })}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line pt-4 text-[12.5px] text-fg-3">
        <span className="flex items-center gap-2">
          <i className={cn("size-2 rounded-full", data.ledger.ok ? "bg-pass shadow-[0_0_0_3px_var(--color-pass-soft)]" : "bg-fail")} />
          <span className={data.ledger.ok ? "text-pass-2" : "text-fail-2"}>{data.ledger.ok ? "Chain intact" : "Chain broken"}</span> ·{" "}
          {data.ledger.count} records
        </span>
        <span className="mono">head {shortHash(data.ledger.tail.at(-1)?.hash, 8)}</span>
        <span>tamper test runs on a copy · anchor file is local in this prototype</span>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ translations
const LANG = (c: string) => c.toUpperCase();
const PHRASE = (id: string) => id.replace(/^PH-/, "");

function TranslationMatrix({ m }: { m: TqaMatrix }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  return (
    <div ref={ref} className="flex flex-1 flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <span className="mono text-[11.5px] text-fg-3">vendor return <span className="whitespace-nowrap">{m.job}</span></span>
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-fail-soft px-2 py-0.5 text-[11.5px] font-semibold whitespace-nowrap text-fail-2 ring-1 ring-fail/30">
          {m.verdict} · {m.errors} errors
        </span>
      </div>
      <div className="grid items-center gap-x-1.5 gap-y-1.5" style={{ gridTemplateColumns: `minmax(0,1fr) repeat(${m.langs.length}, 28px)` }}>
        <span />
        {m.langs.map((l) => (
          <span key={l} className="mono text-center text-[11px] text-fg-3">
            {LANG(l)}
          </span>
        ))}
        {m.phrases.map((p, r) => (
          <div key={p} className="contents">
            <span className="mono truncate text-[11px] text-fg-3">{PHRASE(p)}</span>
            {m.langs.map((l, c) => {
              const s = m.cells[`${p}|${l}`] ?? "na";
              return (
                <motion.span
                  key={l}
                  className={cn(
                    "h-4 rounded-[4px]",
                    s === "error" && "bg-fail-2/85",
                    s === "warn" && "bg-warn-2/85",
                    s === "pass" && "bg-pass/15 ring-1 ring-pass/35 ring-inset",
                    s === "na" && "ring-1 ring-line-2 ring-inset",
                  )}
                  initial={{ opacity: 0, scale: 0.6 }}
                  animate={inView ? { opacity: 1, scale: 1 } : undefined}
                  transition={{ duration: 0.25, delay: 0.15 + (r + c) * 0.05 }}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11.5px] text-fg-3">
        <span className="flex items-center gap-1.5">
          <i className="size-2 rounded-[2px] bg-fail-2/85" /> error
        </span>
        <span className="flex items-center gap-1.5">
          <i className="size-2 rounded-[2px] bg-pass/15 ring-1 ring-pass/35 ring-inset" /> pass
        </span>
        <span className="flex items-center gap-1.5">
          <i className="size-2 rounded-[2px] ring-1 ring-line-2 ring-inset" /> not in this job
        </span>
      </div>
      {m.term && (
        <div className="mt-auto rounded-lg border border-line bg-canvas/50 px-4 py-3 light:bg-raised/60">
          <div className="flex flex-wrap items-center gap-x-2 text-[14px]">
            <span className="text-fail-2 line-through decoration-fail-2/70">{m.term.bad}</span>
            <ArrowRight className="size-3.5 text-fg-3 transition-transform duration-200 group-hover:translate-x-0.5" />
            <span className="font-medium text-pass-2">{m.term.good}</span>
          </div>
          <div className="mt-1 text-[12px] text-fg-3">
            {LANG(m.term.lang)} · termbase {m.term.id} · suggested before the linguist signs
          </div>
        </div>
      )}
    </div>
  );
}

const CHECKS = ["Termbase", "Placeholders", "Number format", "Script", "Japanese register", "Text fit at minimum size"];

export function Bento({ data, evidence, matrix }: { data: Showcase; evidence: Evidence; matrix: TqaMatrix | null }) {
  const e = data.eval;
  const inspected = data.artefacts.inspected.replace(/([?&])w=\d+/, "$1w=800");
  return (
    <section id="studio" className="relative mx-auto max-w-[1200px] scroll-mt-[-32px] px-6 pt-32">
      <SectionHead eyebrow="The Studio" title="One studio for every label decision">
        Eight views on one engine: the portfolio, the graph behind it, change control, and the checks and evidence behind every release.
      </SectionHead>
      <div className="mt-14 grid grid-cols-12 gap-4">
        {/* row 1: 7 | 5 */}
        <Tile
          id="tile-impact"
          href="/reg-watch"
          icon={Radar}
          title="Impact in one search"
          text="A notice touches the EC REP symbol: the knowledge graph finds exactly the labels that print it."
          className="col-span-7 max-lg:col-span-12"
        >
          <ImpactGrid thumbs={data.thumbs} affected={data.change.affected} />
        </Tile>
        <Tile
          id="tile-graph"
          href="/knowledge-graph"
          icon={Waypoints}
          title="Why is this on the label?"
          text="Every printed element links to the clause that requires it, its source record and its approval."
          className="col-span-5 max-lg:col-span-12"
          delay={0.06}
        >
          <div className="flex flex-1 flex-col justify-between gap-3">
            <MiniGraph />
            <p className="text-[12.5px] leading-snug text-fg-3">
              Schematic of the real graph around <span className="mono">authorised_rep</span>. The Studio shows the live graph for any element.
            </p>
          </div>
        </Tile>

        {/* row 2: 5 | 7 */}
        <Tile
          id="tile-inspector"
          href="/inspector"
          icon={ScanSearch}
          title="Inspect any artwork"
          text="Upload a PDF proof: the blind verifier reads its text layer, GS1 barcodes and ISO 15223‑1 symbols and pins every finding to its clause. A PNG alone gets symbol, barcode and pixel checks; its text checks are reported as not run."
          className="col-span-5 max-lg:col-span-12"
        >
          <div className="relative mt-auto overflow-hidden rounded-lg bg-well p-3 ring-1 ring-line">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={inspected}
              alt=""
              loading="lazy"
              decoding="async"
              className="block aspect-[158/100] w-full rounded-[3px] object-cover object-top shadow-artwork"
            />
            {/* scan line while hovered */}
            <span className="pointer-events-none absolute inset-3 overflow-hidden rounded-[3px]">
              <span className="absolute inset-0 bg-[linear-gradient(180deg,transparent_70%,color-mix(in_srgb,var(--color-accent)_22%,transparent)_96%,var(--color-accent)_100%)] opacity-0 transition-opacity duration-200 group-hover:animate-[scan_2.2s_cubic-bezier(.65,0,.35,1)_infinite] group-hover:opacity-100" />
            </span>
          </div>
        </Tile>
        <Tile
          id="tile-validation"
          href="/validation"
          icon={ShieldCheck}
          title="Measured, not claimed"
          text="Planted defects and clean controls, judged on exact 95 % confidence bounds rather than point estimates."
          className="col-span-7 max-lg:col-span-12"
          delay={0.06}
        >
          <RecallChart e={e} evidence={evidence} />
        </Tile>

        {/* row 3: 7 | 5 */}
        <Tile
          id="tile-ledger"
          href="/audit-trail"
          icon={Blocks}
          title="A ledger that exposes edits"
          text={`${data.ledger.count} records, each chained to the previous hash; approvals and releases are also anchored in a second file. Edit one byte and the chain breaks; re‑chain the later records and the anchor still catches it.`}
          className="col-span-7 max-lg:col-span-12"
        >
          <LedgerChain data={data} />
        </Tile>
        <Tile
          id="tile-translation"
          href="/translation-qa"
          icon={Languages}
          title="Translations checked before signing"
          text="Termbase, placeholders, number formats and text fit, for every phrase and language, before a linguist signs."
          className="col-span-5 max-lg:col-span-12"
          delay={0.06}
        >
          {matrix ? (
            <TranslationMatrix m={matrix} />
          ) : (
            <div className="mt-auto flex flex-wrap gap-2">
              {CHECKS.map((c) => (
                <span key={c} className="rounded-full border border-line-2 px-2.5 py-1 text-[12px] text-fg-2">
                  {c}
                </span>
              ))}
            </div>
          )}
        </Tile>
      </div>
    </section>
  );
}
