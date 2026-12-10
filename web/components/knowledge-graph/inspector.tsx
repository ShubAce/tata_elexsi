"use client";

import Link from "next/link";
import { ArrowLeft, ArrowUpRight, ChevronRight } from "lucide-react";
import { AnimatePresence, motion, type Variants } from "motion/react";
import { Callout } from "@/components/ui/callout";
import { CountUp } from "@/components/ui/count-up";
import { Hash } from "@/components/ui/hash";
import { ImageFrame } from "@/components/ui/image-frame";
import { KeyValue } from "@/components/ui/kv";
import { Pill, verdictTone } from "@/components/ui/pill";
import { cn, fmtInt, fmtUtc } from "@/lib/utils";
import { KIND, MARKETS, TYPE_ICON, TYPE_NAME, dash, fmtPack, kindOf } from "./kinds";
import { AsPrinted, SlotBox } from "./label-art";
import type { GraphResponse, KgGroup, KgNode, Market, Reach } from "./types";

type MarketTotals = Record<Market, number>;

const EASE = [0.22, 1, 0.36, 1] as const;
/** The answer assembles itself section by section, in step with the graph fanning out next to it. */
const LIST: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.05, delayChildren: 0.08 } } };
const ITEM: Variants = {
  hidden: { opacity: 0, y: 6 },
  show: { opacity: 1, y: 0, transition: { duration: 0.32, ease: EASE } },
};

/* ------------------------------------------------------------------------------------------------ helpers */
/** A dotted / snake_case path that may wrap only after "." or "_" (never mid-word). */
function Path({ text }: { text: string }) {
  const parts = text.split(/(?<=[._/:+])/);
  return (
    <>
      {parts.map((p, i) => (
        <span key={i}>
          {p}
          {i < parts.length - 1 && <wbr />}
        </span>
      ))}
    </>
  );
}

function primary(n: KgNode): string {
  switch (n.type) {
    case "Clause":
      return n.meta.ref;
    case "SourceRecord":
      return n.meta.field || n.meta.source_id;
    case "Symbol":
      return `ISO 15223-1 ${n.meta.symbol} · ${n.meta.glyph_label}`;
    case "Phrase":
      return `${n.meta.phrase} [${n.meta.language_neutral ? "language-neutral" : n.meta.lang}] v${n.meta.version}`;
    case "RiskControl":
      return `${n.meta.risk_control} · ${n.meta.hazard.replace(/^H-\d+\s*/, "")}`;
    case "Approval":
      return `${n.meta.role_short} e-signature · ${dash(n.meta.meaning)}`;
    case "LabelVariant":
      return `${n.meta.variant_id} · ${n.meta.version ?? ""}`;
    case "Element":
      return n.meta.element_id;
  }
}

function secondary(n: KgNode): string {
  switch (n.type) {
    case "Clause":
      return [dash(n.meta.title), (n.meta.pack ?? "").replace("@", " ")].filter(Boolean).join(" · ");
    case "SourceRecord":
      return [n.meta.system, n.meta.file, n.meta.record].filter(Boolean).join(" · ") + (n.meta.value ? ` = ${n.meta.value}` : "");
    case "Symbol":
      return `${n.meta.title} · ${fmtPack(n.meta.pack)}`;
    case "Phrase":
      return n.meta.text ?? "";
    case "RiskControl":
      return n.meta.control;
    case "Approval":
      return `${fmtUtc(n.meta.ts)} · ledger #${n.meta.ledger_seq}`;
    case "LabelVariant":
      return [n.meta.label_part_no, n.meta.market_name, n.meta.pack_level_name].filter(Boolean).join(" · ");
    case "Element":
      return n.meta.rendered;
  }
}

function Tile({ n, size = "md" }: { n: KgNode; size?: "sm" | "md" }) {
  const Icon = TYPE_ICON[n.type];
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center ring-1 ring-inset",
        size === "md" ? "size-9 rounded-[10px] [&_svg]:size-[17px]" : "size-7 rounded-lg [&_svg]:size-3.5",
        KIND[kindOf(n)].tile,
      )}
    >
      <Icon strokeWidth={1.9} />
    </span>
  );
}

function Heading({ children, count, right }: { children: React.ReactNode; count?: number; right?: React.ReactNode }) {
  return (
    <div className="mb-1.5 flex items-center justify-between gap-2 px-2">
      <h4 className="label-xs flex items-center gap-2">
        {children}
        {count != null && <span className="tnum font-medium text-fg-3">{count}</span>}
      </h4>
      {right}
    </div>
  );
}

function WhyRow({ n, onSelect }: { n: KgNode; onSelect: (id: string) => void }) {
  const stale = n.type === "Approval" && n.meta.matches_version === false;
  return (
    <button
      type="button"
      onClick={() => onSelect(n.id)}
      className="group flex w-full cursor-pointer items-start gap-3 rounded-lg px-2 py-2 text-left transition-[background-color,transform] duration-150 hover:bg-tint/[.04] focus-visible:bg-tint/[.04] active:scale-[.985]"
    >
      <Tile n={n} size="sm" />
      <span className="min-w-0 flex-1">
        <span
          className={cn(
            "block text-[13px] font-medium text-fg",
            n.type === "SourceRecord" ? "mono text-[12.5px]" : "truncate",
          )}
        >
          {n.type === "SourceRecord" ? <Path text={primary(n)} /> : primary(n)}
        </span>
        <span className="mt-0.5 line-clamp-2 text-[12px] leading-snug text-fg-3">{secondary(n)}</span>
        {stale && (
          <Pill tone="warn" size="sm" className="mt-1.5">
            signed {n.meta.signed_version} · not this version
          </Pill>
        )}
      </span>
      <ChevronRight className="mt-1.5 size-3.5 shrink-0 -translate-x-1 text-fg-3 opacity-0 transition-[opacity,transform] duration-200 group-hover:translate-x-0 group-hover:opacity-100 group-focus-visible:translate-x-0 group-focus-visible:opacity-100" />
    </button>
  );
}

function ReachBlock({ reach, sentence, totals }: { reach: Reach; sentence: React.ReactNode; totals: MarketTotals }) {
  const all = MARKETS.reduce((s, m) => s + (totals[m] ?? 0), 0);
  return (
    <section className="rounded-xl border border-line bg-tint/[.02] p-4">
      <h4 className="label-xs">Reach across the portfolio</h4>
      <div className="mt-2 flex items-baseline gap-2">
        <span className="text-[28px] leading-none font-semibold tracking-[-0.03em] text-fg">
          <CountUp value={reach.labels} duration={0.7} />
        </span>
        <span className="text-[13px] text-fg-3">
          of <span className="tnum">{all}</span> labels
        </span>
      </div>
      <p className="mt-2 text-[12.5px] leading-snug text-fg-2">{sentence}</p>
      <div className="mt-3.5 grid grid-cols-3 gap-3">
        {MARKETS.map((m) => {
          const v = reach.by_market[m] ?? 0;
          const t = totals[m] || 1;
          return (
            <div key={m}>
              <div className="flex items-baseline justify-between text-[12px]">
                <span className="mono text-fg-3">{m}</span>
                <span className={cn("tnum font-medium", v ? "text-fg" : "text-fg-4")}>{v}</span>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-tint/[.06]">
                <motion.div
                  className="h-full origin-left rounded-full bg-accent"
                  initial={{ scaleX: 0 }}
                  animate={{ scaleX: v / t }}
                  transition={{ duration: 0.7, ease: EASE, delay: 0.15 }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/** An older symbol version the new label versions replaced: its reach is the released labels that still print it. */
function shownReach(n: KgNode, r: Reach): Reach {
  if (n.type === "Symbol" && n.meta.other_version && !r.labels && r.released?.labels) return { ...r, labels: r.released.labels, by_market: r.released.by_market };
  return r;
}

function reachSentence(n: KgNode, r: Reach): React.ReactNode {
  const els = r.elements ?? 0;
  const L = (x: number) => `${fmtInt(x)} label${x === 1 ? "" : "s"}`;
  switch (n.type) {
    case "Clause":
      return (
        <>
          Requires an element on {L(r.labels)} ({fmtInt(els)} elements). Change this rule and exactly these labels are affected — impact
          analysis is a graph traversal.
        </>
      );
    case "SourceRecord":
      return <>This master-data field feeds {fmtInt(els)} printed elements on {L(r.labels)}. Edit it once, every label follows.</>;
    case "Symbol":
      if (n.meta.other_version && !r.labels && r.released?.labels) {
        // the new label versions use the adopted symbol; the released ones still print this one
        const k = r.released.labels;
        const vers = Object.keys(r.released.versions).join(", ");
        const until = r.accepted_until ? ` · usable until ${r.accepted_until}${r.accepted_note ? `, ${r.accepted_note}` : ""}` : "";
        return (
          <>
            {fmtInt(k)} released {vers} label{k === 1 ? "" : "s"} still print {n.meta.glyph_label}
            {until}. No new label version uses this symbol version.
          </>
        );
      }
      return n.meta.other_version ? (
        <>
          No label renders this version; {L(r.any_version_labels ?? 0)} carry symbol {n.meta.symbol} in some version of the library.
        </>
      ) : (
        <>
          Rendered on {L(r.labels)} in this symbol-pack version; {L(r.any_version_labels ?? r.labels)} carry symbol {n.meta.symbol} in any
          version.
        </>
      );
    case "Phrase":
      return <>This phrase version is printed on {L(r.labels)} ({fmtInt(els)} elements).</>;
    case "RiskControl":
      return <>Implemented by {fmtInt(els)} printed elements on {L(r.labels)}.</>;
    case "Approval":
      return <>This e-signature covers {L(r.labels)}.</>;
    case "LabelVariant":
      return <>{fmtInt(els)} elements on this label version, each traced to a requirement and a source.</>;
    default:
      return null;
  }
}

/* ------------------------------------------------------------------------------------------------ element: the answer */
const WHY: { group: KgGroup; title: string }[] = [
  { group: "clause", title: "Required by" },
  { group: "source", title: "Sourced from" },
  { group: "render", title: "Renders" },
  { group: "risk", title: "Mitigates" },
  { group: "label", title: "Printed on" },
  { group: "approval", title: "Released with" },
];

function ElementAnswer({ data, onSelect }: { data: GraphResponse; onSelect: (id: string) => void }) {
  const focus = data.nodes.find((n) => n.id === data.focus);
  if (!focus || focus.type !== "Element") return null;
  const m = focus.meta;
  const art = data.label;
  const stale = !data.approvals.current_signed && data.approvals.shown > 0;
  return (
    <motion.div className="space-y-5" variants={LIST} initial="hidden" animate="show">
      <motion.div variants={ITEM}>
        {m.printed && art && m.bbox_mm ? (
          <figure>
            <AsPrinted art={art} bboxMm={m.bbox_mm} />
            <figcaption className="mt-2 flex items-center justify-between gap-2 px-0.5 text-[12px] text-fg-3">
              <span>
                As printed · <span className="mono">{data.version}</span>
              </span>
              <span className="mono truncate">slot {m.slot}</span>
            </figcaption>
          </figure>
        ) : (
          <Callout tone="neutral" title="Not printed as its own field">
            A whole-label requirement (here: {m.element_type.replaceAll("_", " ")}) that the blind Verify agent checks on the finished artwork.
          </Callout>
        )}
      </motion.div>

      {WHY.map(({ group, title }) => {
        const rows = data.nodes.filter((n) => n.group === group);
        if (!rows.length) {
          if (group !== "clause") return null;
          return (
            <motion.section key={group} variants={ITEM}>
              <Heading count={0}>{title}</Heading>
              <p className="px-2 text-[12.5px] text-fg-3">No clause — an informative element.</p>
            </motion.section>
          );
        }
        return (
          <motion.section key={group} variants={ITEM}>
            <Heading
              count={rows.length}
              right={
                group === "approval" && data.approvals.total > data.approvals.shown ? (
                  <span className="text-[11.5px] text-fg-3">
                    latest <span className="tnum">{data.approvals.shown}</span> of <span className="tnum">{data.approvals.total}</span>
                  </span>
                ) : undefined
              }
            >
              {title}
            </Heading>
            <div className="space-y-0.5">
              {rows.map((n) => (
                <WhyRow key={n.id} n={n} onSelect={onSelect} />
              ))}
            </div>
            {group === "approval" && stale && (
              <Callout tone="warn" className="mt-2">
                {data.version} is not e-signed yet — the latest signatures released an earlier version.
              </Callout>
            )}
          </motion.section>
        );
      })}

      <motion.section variants={ITEM}>
        <Heading>Element record</Heading>
        <KeyValue
          className="px-2"
          labelWidth={112}
          rows={[
            ...(m.value && m.value !== m.rendered ? [{ label: "Master-data value", value: <span className="mono text-[12px] break-all text-fg-2">{m.value}</span> }] : []),
            { label: "Element type", value: <span className="mono text-[12.5px]">{m.element_type}</span> },
            { label: "Approval", value: <Pill tone={/pending/i.test(m.approval_status) ? "warn" : "pass"} size="sm">{m.approval_status}</Pill> },
            { label: "Content hash", value: <Hash value={m.content_hash} n={10} /> },
          ]}
        />
      </motion.section>
    </motion.div>
  );
}

/* ------------------------------------------------------------------------------------------------ other nodes */
function NodeDetail({ n, data, totals }: { n: KgNode; data: GraphResponse; totals: MarketTotals }) {
  const rows: { label: React.ReactNode; value: React.ReactNode }[] = [];
  /** ids, paths, dates in mono - wrapping only after a separator or a space, never inside a token */
  const mono = (v: string) => (
    <span className="mono text-[12.5px] wrap-anywhere">
      <Path text={v} />
    </span>
  );
  /** a timestamp breaks only between the date and the time ("2026-11-30" / "02:04:40 UTC"), never after a colon */
  const stamp = (v: string) => {
    const i = v.indexOf(" ");
    return (
      <span className="mono text-[12.5px]">
        {i < 0 ? v : <>{v.slice(0, i)} <span className="whitespace-nowrap">{v.slice(i + 1)}</span></>}
      </span>
    );
  };
  let lead: React.ReactNode = null;
  switch (n.type) {
    case "Clause":
      lead = <p className="text-[13.5px] leading-relaxed text-fg">{dash(n.meta.title)}</p>;
      rows.push(
        { label: "Clause id", value: mono(n.meta.clause_id) },
        { label: n.meta.pseudo ? "Source" : "Rule pack", value: n.meta.pack_title ?? (n.meta.pack ?? "").replace("@", " ") },
        ...(n.meta.pack && n.meta.pack_title ? [{ label: "Version", value: mono(n.meta.pack.split("@")[1] ?? "") }] : []),
        ...(n.meta.severity ? [{ label: "Severity", value: <Pill tone="neutral" size="sm">{n.meta.severity}</Pill> }] : []),
        ...(n.meta.pack_status ? [{ label: "Pack status", value: n.meta.pack_status }] : []),
        ...(n.meta.pack_effective_from ? [{ label: "Effective from", value: mono(n.meta.pack_effective_from) }] : []),
        ...(n.meta.applies_if ? [{ label: "Applies if", value: mono(n.meta.applies_if) }] : []),
      );
      break;
    case "SourceRecord":
      rows.push(
        { label: "System", value: n.meta.system },
        { label: "File", value: mono(n.meta.file) },
        { label: "Record", value: mono(n.meta.record) },
        { label: "Field", value: mono(n.meta.field) },
        ...(n.meta.value ? [{ label: "Value", value: mono(n.meta.value) }] : []),
      );
      break;
    case "Symbol":
      lead = n.meta.other_version ? (
        <Callout tone="neutral" title="Not on this label">
          The same ISO 15223-1 symbol ({n.meta.symbol}) in the other symbol-pack version of the library — the version a symbol-pack change would
          switch to (or from).
        </Callout>
      ) : null;
      rows.push(
        { label: "ISO 15223-1", value: mono(n.meta.symbol) },
        { label: "Glyph", value: n.meta.glyph_label },
        { label: "Meaning", value: n.meta.title },
        { label: "Symbol pack", value: mono(fmtPack(n.meta.pack)) },
        { label: "Defined in", value: mono(fmtPack(n.meta.defined_in)) },
      );
      break;
    case "Phrase":
      lead = n.meta.text ? (
        <blockquote className="rounded-lg border-l-2 border-series-4/60 bg-tint/[.025] px-3.5 py-2.5 text-[13.5px] leading-relaxed text-fg">{n.meta.text}</blockquote>
      ) : null;
      rows.push(
        { label: "Phrase", value: mono(n.meta.phrase) },
        { label: "Language", value: n.meta.language_neutral ? "language-neutral template" : mono(n.meta.lang) },
        { label: "Version", value: mono(`v${n.meta.version}`) },
        ...(n.meta.status ? [{ label: "Status", value: <Pill tone={verdictTone(n.meta.status)} size="sm">{n.meta.status}</Pill> }] : []),
      );
      break;
    case "RiskControl":
      lead = <p className="text-[13.5px] leading-relaxed text-fg">{n.meta.control}</p>;
      rows.push({ label: "Risk control", value: mono(n.meta.risk_control) }, { label: "Hazard", value: n.meta.hazard });
      break;
    case "LabelVariant":
      lead = n.meta.art ? (
        <ImageFrame
          src={n.meta.art.thumb}
          full={n.meta.art.png}
          alt={`${n.meta.variant_id} ${n.meta.version ?? ""}`}
          className="-mx-1"
          overlay={n.meta.bbox_pct ? <SlotBox box={n.meta.bbox_pct} /> : undefined}
        />
      ) : null;
      rows.push(
        { label: "Part number", value: mono(n.meta.label_part_no ?? "–") },
        { label: "Version", value: mono(`${n.meta.version ?? "–"}${n.meta.versions.length > 1 ? ` (of ${n.meta.versions.join(", ")})` : ""}`) },
        { label: "Market", value: n.meta.market_name ?? n.meta.market },
        { label: "Pack level", value: n.meta.pack_level_name ?? n.meta.pack },
        ...(n.meta.symbol_pack ? [{ label: "Symbol pack", value: mono(fmtPack(n.meta.symbol_pack)) }] : []),
        ...(n.meta.languages.length ? [{ label: "Languages", value: mono(n.meta.languages.join(" · ")) }] : []),
        ...(n.meta.on_hand != null ? [{ label: "Printed stock", value: `${fmtInt(n.meta.on_hand)} labels on hand` }] : []),
      );
      break;
    case "Approval":
      rows.push(
        { label: "Signed by", value: n.meta.signed_by ?? "–" },
        { label: "Role", value: n.meta.role },
        { label: "Meaning", value: n.meta.meaning ? dash(n.meta.meaning) : "–" },
        { label: "Time", value: stamp(fmtUtc(n.meta.ts)) },
        {
          label: "Signed version",
          value:
            n.meta.matches_version === false ? (
              <Pill tone="warn" size="sm">
                {n.meta.signed_version} · not {data.version}
              </Pill>
            ) : (
              <span className="mono text-[12.5px]">{n.meta.signed_version ?? "–"}</span>
            ),
        },
        ...(n.meta.change_id ? [{ label: "For change", value: mono([n.meta.change_id, n.meta.change_order].filter(Boolean).join(" · ")) }] : []),
        { label: "Ledger record", value: mono(`#${n.meta.ledger_seq}`) },
        { label: "Record hash", value: <Hash value={n.meta.ledger_hash} n={10} /> },
      );
      lead = (
        <p className="text-[12.5px] leading-snug text-fg-3">
          {n.meta.method ?? "Simulated e-signature"} — recorded in the hash-chained ledger; not a Part 11 claim.
        </p>
      );
      break;
    case "Element":
      return null;
  }
  return (
    <motion.div className="space-y-5" variants={LIST} initial="hidden" animate="show">
      {lead && <motion.div variants={ITEM}>{lead}</motion.div>}
      <motion.div variants={ITEM}>
        <KeyValue className="px-0.5" labelWidth={108} rows={rows} />
      </motion.div>
      {n.reach && (
        <motion.div variants={ITEM}>
          <ReachBlock reach={shownReach(n, n.reach)} sentence={reachSentence(n, n.reach)} totals={totals} />
        </motion.div>
      )}
      {n.type === "Approval" && (
        <motion.div variants={ITEM}>
          <Link href="/audit-trail" className="group inline-flex items-center gap-1.5 text-[13px] font-medium text-accent-2 hover:underline">
            Verify it in the audit trail <ArrowUpRight className="size-3.5 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
          </Link>
        </motion.div>
      )}
    </motion.div>
  );
}

/* ------------------------------------------------------------------------------------------------ panel */
export function Inspector({
  data,
  selectedId,
  onSelect,
  totals,
  className,
}: {
  data: GraphResponse;
  selectedId: string;
  onSelect: (id: string) => void;
  totals: MarketTotals;
  className?: string;
}) {
  const node = data.nodes.find((n) => n.id === selectedId) ?? data.nodes.find((n) => n.id === data.focus);
  if (!node) return null;
  const isFocus = node.id === data.focus;
  const k = kindOf(node);
  // a new pick or a new node: the panel swaps its answer (quick exit, then the new one assembles)
  const swap = `${data.variant}|${data.focus}|${node.id}`;
  return (
    <aside className={cn("flex min-h-0 flex-col", className)} aria-label="Inspector">
      <header className="border-b border-line px-5 pt-4 pb-4">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={swap}
            initial={{ opacity: 0, x: 8 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -6 }}
            transition={{ duration: 0.2, ease: EASE }}
          >
            {isFocus ? (
              <div className="mb-2.5 text-[12px] font-medium text-fg-3">Why does this element exist?</div>
            ) : (
              <button
                type="button"
                onClick={() => onSelect(data.focus)}
                className="group mb-2.5 -ml-1 inline-flex cursor-pointer items-center gap-1.5 rounded-md px-1 text-[12px] font-medium text-fg-3 transition-colors hover:text-fg"
              >
                <ArrowLeft className="size-3.5 transition-transform group-hover:-translate-x-0.5" /> Back to <span className="mono">{data.element}</span>
              </button>
            )}
            <div className="flex items-start gap-3">
              <Tile n={node} />
              <div className="min-w-0 flex-1">
                <div className={cn("text-[10.5px] font-semibold tracking-[0.07em] uppercase", node.dashed ? "text-fg-3" : KIND[k].text)}>
                  {TYPE_NAME[node.type]}
                  {node.dashed ? " · other version" : ""}
                </div>
                <h3
                  className={cn(
                    "mt-0.5 text-[15.5px] leading-snug font-semibold tracking-[-0.01em] break-words text-fg",
                    (node.type === "Element" || node.type === "SourceRecord" || node.type === "LabelVariant") && "mono text-[14.5px]",
                  )}
                >
                  {node.type === "SourceRecord" ? <Path text={node.meta.field} /> : node.title}
                </h3>
                {!isFocus && node.type !== "Clause" && node.type !== "RiskControl" && (
                  <p className="mt-0.5 line-clamp-2 text-[12.5px] text-fg-3">{secondary(node)}</p>
                )}
                {isFocus && node.type === "Element" && (
                  <p className="mt-1 text-[12.5px] leading-snug text-fg-2">{node.meta.printed ? node.meta.rendered : "not printed"}</p>
                )}
              </div>
            </div>
          </motion.div>
        </AnimatePresence>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-4 [scrollbar-gutter:stable]">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={swap} exit={{ opacity: 0, transition: { duration: 0.12 } }}>
            {isFocus ? (
              <ElementAnswer data={data} onSelect={onSelect} />
            ) : (
              <div className="px-2">
                <NodeDetail n={node} data={data} totals={totals} />
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </aside>
  );
}
