"use client";

import { Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Hash } from "@/components/ui/hash";
import { KeyValue } from "@/components/ui/kv";
import { MeterList } from "@/components/ui/meter";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import { HeroStat } from "@/components/ui/stat";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn, fmtInt } from "@/lib/utils";
import { KIND, fmtPack, type Kind } from "./kinds";
import type { BomElement, BomResponse, KgNode, Overview } from "./types";

/* ------------------------------------------------------------------------------------------------ cells */
function Head({ kind, children }: { kind?: Kind; children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      {kind && <i className={cn("size-1.5 rounded-[2px]", KIND[kind].dot)} />}
      {children}
    </span>
  );
}

function Lines({ items, mono, max = 2 }: { items: string[]; mono?: boolean; max?: number }) {
  if (!items.length) return <span className="text-fg-4">—</span>;
  const shown = items.slice(0, max);
  return (
    <span className="flex min-w-0 flex-col gap-0.5" title={items.join("\n")}>
      {shown.map((t, i) => (
        <span key={i} className={cn("block truncate", mono ? "mono text-[12px] text-fg-2" : "text-[12.5px] text-fg-2")}>
          {t}
        </span>
      ))}
      {items.length > max && <span className="text-[11.5px] text-fg-3">+{items.length - max} more</span>}
    </span>
  );
}

const sourceText = (s: BomElement["sources"][number]) => `${s.system} · ${s.field || s.record}`;

function renders(e: BomElement): string[] {
  const out: string[] = [];
  if (e.symbol) out.push(`${e.symbol.ref ?? ""} ${e.symbol.glyph_label}`.trim());
  for (const p of e.phrases) out.push(p.id);
  return out;
}

function haystack(e: BomElement): string {
  return [
    e.element_id,
    e.type,
    e.rendered,
    e.value,
    e.content_hash,
    ...e.clauses.map((c) => `${c.ref} ${c.id}`),
    ...e.sources.map((s) => `${s.system} ${s.file} ${s.field} ${s.record}`),
    e.symbol ? `${e.symbol.ref} ${e.symbol.glyph_label} ${e.symbol.title}` : "",
    ...e.phrases.map((p) => p.id),
    ...e.risk_controls,
  ]
    .join(" ")
    .toLowerCase();
}

/* ------------------------------------------------------------------------------------------------ BOM table */
export function LabelBom({
  bom,
  focus,
  onFocus,
  className,
}: {
  bom: BomResponse;
  focus: string;
  onFocus: (elementId: string) => void;
  className?: string;
}) {
  const [q, setQ] = useState("");
  const [tab, setTab] = useState("elements");
  const needle = q.trim().toLowerCase();
  const rows = useMemo(() => (needle ? bom.elements.filter((e) => haystack(e).includes(needle)) : bom.elements), [bom.elements, needle]);
  const na = useMemo(
    () => (needle ? bom.not_applicable.filter((r) => `${r.ref} ${r.clause} ${r.justification}`.toLowerCase().includes(needle)) : bom.not_applicable),
    [bom.not_applicable, needle],
  );
  // the approval status of the elements, once (it is the same for most rows - a column would repeat it 33 times)
  const statuses = useMemo(() => {
    const m = new Map<string, number>();
    for (const e of bom.elements) m.set(e.approval_status, (m.get(e.approval_status) ?? 0) + 1);
    return Array.from(m.entries());
  }, [bom.elements]);

  const columns: Column<BomElement>[] = [
    {
      key: "element",
      header: <Head kind="focus">Element</Head>,
      width: "25%",
      render: (e) => (
        <span className="block min-w-0">
          <span className="flex min-w-0 items-center gap-2">
            <span className={cn("mono truncate text-[12.5px] font-medium", e.element_id === focus ? "text-gold-2" : "text-fg")}>{e.element_id}</span>
            {!e.printed && (
              <span className="shrink-0 rounded-[5px] bg-tint/[.05] px-1.5 text-[10.5px] leading-[18px] font-medium text-fg-3 ring-1 ring-line">whole label</span>
            )}
          </span>
          <span className="mt-0.5 block truncate text-[12px] text-fg-3" title={e.rendered}>
            {e.rendered || "—"}
          </span>
        </span>
      ),
    },
    {
      key: "clauses",
      header: <Head kind="clause">Required by</Head>,
      width: "19%",
      render: (e) => <Lines items={e.clauses.map((c) => c.ref)} />,
    },
    {
      key: "sources",
      header: <Head kind="source">Sourced from</Head>,
      width: "21%",
      render: (e) => <Lines items={e.sources.map(sourceText)} mono />,
    },
    {
      key: "renders",
      header: <Head kind="render">Renders</Head>,
      width: "15%",
      render: (e) => <Lines items={renders(e)} mono />,
    },
    {
      key: "risk",
      header: <Head kind="risk">Mitigates</Head>,
      width: "10%",
      render: (e) => <Lines items={e.risk_controls} mono />,
    },
    {
      key: "hash",
      header: <Head>Hash</Head>,
      width: "10%",
      render: (e) => (
        <span className="mono block truncate text-[11.5px] text-fg-3" title={`content hash ${e.content_hash}`}>
          {e.content_hash.slice(0, 6)}
        </span>
      ),
    },
  ];

  return (
    <Card
      pad="none"
      className={cn("flex flex-col", className)}
      bodyClassName="flex min-h-0 flex-1 flex-col"
      title="Label-BOM"
      description={
        <>
          Every element of <span className="mono text-fg-2">{bom.facts.label_part_no ?? bom.variant_id}</span> {bom.version}, in print order — the clause that
          requires it, the record it is compiled from, what it renders. Pick a row to trace it in the graph.
        </>
      }
      actions={
        <span className="hidden flex-wrap justify-end gap-1.5 @min-[640px]:flex">
          {statuses.map(([s, n]) => (
            <Pill key={s} size="sm" tone={/pending/i.test(s) ? "warn" : "pass"} title="Approval status of the elements' master data">
              <span className="tnum">{n}</span> {s}
            </Pill>
          ))}
        </span>
      }
    >
      <Tabs value={tab} onValueChange={setTab} className="flex min-h-0 flex-1 flex-col">
        <div className="flex shrink-0 flex-wrap items-end justify-between gap-x-6 gap-y-3 border-b border-line px-5">
          <TabsList className="border-b-0">
            <TabsTrigger value="elements">
              Elements <span className="tnum text-[12px] text-fg-3">{bom.elements.length}</span>
            </TabsTrigger>
            <TabsTrigger value="na">
              Not applicable <span className="tnum text-[12px] text-fg-3">{bom.not_applicable.length}</span>
            </TabsTrigger>
          </TabsList>
          <label className="relative mb-2 flex w-[260px] max-w-full items-center">
            <Search className="pointer-events-none absolute left-2.5 size-3.5 text-fg-3" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={tab === "na" ? "Search clauses and justifications" : "Search elements, clauses, sources…"}
              aria-label="Search the Label-BOM"
              className="field h-8 w-full pr-8 pl-8 text-[13px]"
            />
            {q && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => setQ("")}
                className="absolute right-1.5 grid size-5 cursor-pointer place-items-center rounded text-fg-3 transition-[color,background-color,transform] hover:bg-tint/[.06] hover:text-fg active:scale-90"
              >
                <X className="size-3.5" />
              </button>
            )}
          </label>
        </div>
        <TabsContent value="elements" className="min-h-0 flex-1">
          <DataTable
            bare
            dense
            columns={columns}
            rows={rows}
            rowKey={(e) => e.element_id}
            selectedKey={focus}
            onRowClick={(e) => onFocus(e.element_id)}
            className="h-full [&_table]:table-fixed [&_td]:px-3 [&_td]:py-2 [&_td]:align-top [&_th]:px-3"
            empty={
              <>
                No element matches <span className="mono text-fg-2">“{q}”</span>.{" "}
                <button type="button" className="cursor-pointer font-medium text-accent-2 hover:underline" onClick={() => setQ("")}>
                  Clear the search
                </button>
              </>
            }
          />
        </TabsContent>
        <TabsContent value="na" className="min-h-0 flex-1">
          <DataTable
            bare
            columns={[
              {
                key: "ref",
                header: <Head kind="clause">Clause</Head>,
                width: "28%",
                render: (r) => (
                  <span className="block">
                    <span className="block text-[13px] font-medium text-fg">{r.ref}</span>
                    <span className="mono mt-0.5 block text-[11.5px] text-fg-3">{r.clause}</span>
                  </span>
                ),
              },
              {
                key: "justification",
                header: "Written justification",
                render: (r) => <span className="block text-[13px] leading-relaxed whitespace-normal text-fg-2">{r.justification}</span>,
              },
            ]}
            rows={na}
            rowKey={(r) => r.clause}
            className="h-full [&_table]:table-fixed [&_td]:py-2.5 [&_td]:align-top"
            empty={
              bom.not_applicable.length === 0 ? (
                "Every clause of the applicable rule packs applies to this label — nothing to justify."
              ) : (
                <>
                  No justification matches <span className="mono text-fg-2">“{q}”</span>.
                </>
              )
            }
          />
        </TabsContent>
      </Tabs>
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ facts */
export function BomFacts({ bom, approvals, className }: { bom: BomResponse; approvals: KgNode[]; className?: string }) {
  const f = bom.facts;
  const printed = f.trace_coverage.printed ?? bom.elements.filter((e) => e.printed).length;
  const traced = f.trace_coverage.traced ?? 0;
  const signed = approvals.filter((a) => a.type === "Approval");
  return (
    <Card pad="lg" className={className}>
      <HeroStat
        label="Trace coverage"
        value={
          <>
            <CountUp value={traced} />
            <span className="text-fg-4"> / </span>
            <CountUp value={printed} />
          </>
        }
        sub="Printed elements that trace to a requirement and a master-data record."
      />
      <div className="mt-5 flex flex-wrap gap-1.5">
        {Object.entries(f.rule_packs).map(([p, v]) => (
          <Pill key={p} tone="neutral" size="sm">
            <span className="font-semibold text-fg">{p}</span>
            <span className="mono text-fg-3">{v}</span>
          </Pill>
        ))}
      </div>
      <KeyValue
        className="mt-4"
        labelWidth={104}
        rows={[
          { label: "Part number", value: f.label_part_no ?? "–", mono: true },
          { label: "Versions", value: f.versions.join(" → ") || "–", mono: true },
          { label: "Template", value: f.template ?? "–", mono: true },
          { label: "Symbol pack", value: f.symbol_pack ? fmtPack(f.symbol_pack) : "–", mono: true },
          {
            label: "Layout",
            value: (
              <span className="text-[13px]">
                scale <span className="tnum">{f.layout.scale ?? "–"}</span> · min font <span className="tnum">{f.layout.min_font_pt ?? "–"}</span>
                <span className="text-fg-3"> pt</span>
              </span>
            ),
          },
          {
            label: "E-signatures",
            value: signed.length ? (
              <span className="flex flex-wrap gap-1.5">
                {signed.map((a) =>
                  a.type === "Approval" ? (
                    <Pill key={a.id} tone={a.meta.matches_version === false ? "warn" : "pass"} size="sm" dot>
                      {a.meta.role_short} · {a.meta.signed_version ?? "?"}
                      {a.meta.matches_version === false ? ` · not ${bom.version}` : ""}
                    </Pill>
                  ) : null,
                )}
              </span>
            ) : (
              <span className="text-fg-3">none recorded</span>
            ),
          },
          { label: "Spec SHA-256", value: <Hash value={f.spec_sha256} n={10} /> },
          { label: "PDF SHA-256", value: <Hash value={f.pdf_sha256} n={10} /> },
        ]}
      />
      {Object.keys(f.master_data).length > 0 && (
        <div className="mt-4 border-t border-line pt-4">
          <div className="label-xs mb-2">Compiled from</div>
          <ul className="space-y-1.5">
            {Object.entries(f.master_data).map(([k, v]) => (
              <li key={k} className="flex items-baseline justify-between gap-3 text-[12.5px]">
                <span className="shrink-0 text-fg-3">{k.replaceAll("_", " ")}</span>
                <span className="mono min-w-0 truncate text-right text-[12px] text-fg-2" title={v}>
                  {v}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------------------------------------ the whole graph */
/** Node types in the graph's own colour language (the types the neighbourhood above shows come first). */
const NODE_TYPES: { type: string; name: string; dot: string }[] = [
  { type: "Element", name: "Label elements", dot: KIND.focus.dot },
  { type: "Clause", name: "Clauses", dot: KIND.clause.dot },
  { type: "SourceRecord", name: "Source records", dot: KIND.source.dot },
  { type: "Phrase", name: "Phrase versions", dot: KIND.render.dot },
  { type: "Symbol", name: "Symbol versions", dot: KIND.render.dot },
  { type: "RiskControl", name: "Risk controls", dot: KIND.risk.dot },
  { type: "LabelVariant", name: "Label variants", dot: KIND.label.dot },
  { type: "Approval", name: "E-signatures", dot: KIND.approval.dot },
];
const EDGE_ORDER = ["REQUIRES", "SOURCED_FROM", "APPEARS_ON", "RENDERS", "MITIGATES", "APPROVED_BY"];

export function GraphStats({ stats, variants, className }: { stats: Overview["stats"]; variants: number; className?: string }) {
  const known = new Set(NODE_TYPES.map((t) => t.type));
  const rest = Object.entries(stats.node_types).filter(([t]) => !known.has(t));
  const restN = rest.reduce((s, [, n]) => s + n, 0);
  const edges = EDGE_ORDER.filter((e) => stats.edge_types[e] != null).map((e) => ({ label: <span className="mono text-[12px]">{e}</span>, value: stats.edge_types[e] }));
  const other = stats.edges - edges.reduce((s, e) => s + e.value, 0);
  return (
    <Card
      className={className}
      title="The graph behind every answer"
      description="Master data, rule packs, Label-BOMs and e-signatures in one graph: each answer above is a traversal of it — and so is every impact analysis."
    >
      <div className="grid grid-cols-12 gap-x-8 gap-y-6">
        <div className="col-span-12 flex gap-8 @min-[900px]:col-span-3 @min-[900px]:flex-col @min-[900px]:gap-4">
          <div>
            <div className="label-xs">Nodes</div>
            <div className="mt-1.5 text-[30px] leading-none font-semibold tracking-[-0.03em] text-fg">
              <CountUp value={stats.nodes} />
            </div>
          </div>
          <div>
            <div className="label-xs">Edges</div>
            <div className="mt-1.5 text-[30px] leading-none font-semibold tracking-[-0.03em] text-fg">
              <CountUp value={stats.edges} />
            </div>
          </div>
          <p className="max-w-[220px] text-[12.5px] leading-snug text-fg-3">
            Built from the Label-BOMs of <span className="tnum text-fg-2">{variants}</span> compiled label variants.
          </p>
        </div>
        <div className="col-span-12 @min-[900px]:col-span-5">
          <div className="label-xs mb-2.5">Node types</div>
          <ul className="grid grid-cols-2 gap-x-6">
            {NODE_TYPES.filter((t) => stats.node_types[t.type] != null).map((t) => (
              <li key={t.type} className="flex items-baseline justify-between gap-3 border-b border-line/70 py-[7px] text-[13px]">
                <span className="flex min-w-0 items-center gap-2 text-fg-2">
                  <i className={cn("size-2 shrink-0 translate-y-[-1px] rounded-[3px]", t.dot)} />
                  <span className="truncate">{t.name}</span>
                </span>
                <span className="tnum shrink-0 font-medium text-fg">
                  {fmtInt(stats.node_types[t.type])}
                  {t.type === "Element" && stats.printed_elements != null && stats.printed_elements !== stats.node_types[t.type] && (
                    <span
                      className="ml-1 text-[12px] font-normal text-fg-3"
                      title="The other elements are whole-label requirements, such as language coverage, with no printed slot"
                    >
                      ({fmtInt(stats.printed_elements)} printed)
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
          {restN > 0 && (
            <p className="mt-2.5 text-[12px] text-fg-3" title={rest.map(([t, n]) => `${t} ${n}`).join(" · ")}>
              + <span className="tnum">{fmtInt(restN)}</span> structural nodes ({rest.map(([t]) => t.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase()).join(", ")})
            </p>
          )}
        </div>
        <div className="col-span-12 @min-[900px]:col-span-4">
          <div className="label-xs mb-2.5">Relations</div>
          <MeterList items={edges} format={(v) => fmtInt(v)} className="space-y-2.5" />
          {other > 0 && (
            <p className="mt-2.5 text-[12px] text-fg-3">
              + <span className="tnum">{fmtInt(other)}</span> structural edges (market, pack level, rule pack, change order)
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}

export function BomSkeleton() {
  return (
    <div className="grid grid-cols-12 gap-4" aria-busy="true" aria-label="Loading the Label-BOM">
      <div className="card col-span-12 space-y-3 p-5 @min-[1100px]:col-span-8">
        <Skeleton className="h-4 w-28" />
        <Skeleton className="h-3.5 w-[420px] max-w-full" />
        <div className="space-y-2 pt-4">
          {Array.from({ length: 7 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
      </div>
      <div className="card col-span-12 space-y-3 p-6 @min-[1100px]:col-span-4">
        <Skeleton className="h-3 w-24" />
        <Skeleton className="h-12 w-36" />
        <Skeleton className="h-3.5 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    </div>
  );
}
