"use client";

import Link from "next/link";
import { motion } from "motion/react";
import { ArrowUpRight, Crosshair, FileText, ScanBarcode, Search, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/ui/count-up";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Hash } from "@/components/ui/hash";
import { KeyValue } from "@/components/ui/kv";
import { SegBar } from "@/components/ui/seg-bar";
import { Sheet } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SERIES } from "@/lib/chart";
import { packLabel } from "@/lib/text";
import { cn, fmtUtc } from "@/lib/utils";
import { PixelCrop } from "./crop";
import { fmtBytes, fmtMs, humanize, plural } from "./format";
import { AreaPin, cap, ClauseChip, cutTitle, prose, Prose, SeverityTag, StatusTag } from "./parts";
import type { BarcodeView, CheckRow, CheckStatus, Evidence, InspectResult, SymbolView } from "./types";

const ENTER = [0.22, 1, 0.36, 1] as const;
const FILTERS: { key: "all" | CheckStatus; label: string }[] = [
  { key: "all", label: "All" },
  { key: "fail", label: "Fail" },
  { key: "nc", label: "Not checked" },
  { key: "warn", label: "Warning" },
  { key: "pass", label: "Pass" },
  { key: "na", label: "N/A" },
];

/** Everything behind the review: every check with its clause, the decoded barcodes, the symbols, the artifact. */
export function InspectionDetails({ result, onShowArea }: { result: InspectResult; onShowArea: (area: number) => void }) {
  return (
    <motion.section
      aria-label="Inspection details"
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 8, transition: { duration: 0.15 } }}
      transition={{ duration: 0.45, ease: ENTER, delay: 0.15 }}
      className="mt-8"
    >
      <Tabs defaultValue="checks">
        <TabsList aria-label="Inspection details">
          <TabsTrigger value="checks">
            All checks <Count n={result.checks.length} />
          </TabsTrigger>
          <TabsTrigger value="barcodes">
            Barcodes <Count n={result.barcodes.length} />
          </TabsTrigger>
          <TabsTrigger value="symbols">
            Symbols <Count n={result.symbols.length} />
          </TabsTrigger>
          <TabsTrigger value="artifact">Artifact &amp; ledger</TabsTrigger>
        </TabsList>
        <TabsContent value="checks" className="pt-5">
          <ChecksTab result={result} onShowArea={onShowArea} />
        </TabsContent>
        <TabsContent value="barcodes" className="pt-5">
          <BarcodesTab result={result} />
        </TabsContent>
        <TabsContent value="symbols" className="pt-5">
          <SymbolsTab result={result} />
        </TabsContent>
        <TabsContent value="artifact" className="pt-5">
          <ArtifactTab result={result} />
        </TabsContent>
      </Tabs>
    </motion.section>
  );
}

function Count({ n }: { n: number }) {
  return (
    <span className="tnum rounded-full bg-tint/[.06] px-1.5 py-px text-[11.5px] font-medium text-fg-3">
      <CountUp value={n} duration={0.6} />
    </span>
  );
}

/* ------------------------------------------------------------------------------------------ all checks */

function ChecksTab({ result, onShowArea }: { result: InspectResult; onShowArea: (area: number) => void }) {
  const [filter, setFilter] = useState<"all" | CheckStatus>("all");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const counts = result.report.counts;
  const areaOfN = useMemo(() => new Map(result.findings.map((f) => [f.n, result.areas[f.area]])), [result]);
  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return result.checks.filter(
      (c) =>
        (filter === "all" || c.status === filter) &&
        (!needle || [c.ref, c.title, c.message, c.pack, c.basis].some((v) => (v ?? "").toLowerCase().includes(needle))),
    );
  }, [result, filter, q]);
  const sel = result.checks.find((c) => c.id === open) ?? null;

  const columns: Column<CheckRow>[] = [
    {
      key: "status",
      header: "Status",
      width: 132,
      render: (c) => (
        <span className="flex items-center gap-2">
          <StatusTag status={c.status} short />
          {c.n != null && areaOfN.get(c.n) && <AreaPin area={areaOfN.get(c.n)!} className="size-5 text-[10.5px]" />}
        </span>
      ),
    },
    {
      key: "clause",
      header: "Clause",
      width: 236,
      render: (c) => (
        <span className="block min-w-0">
          <span className="mono block truncate text-[12.5px] text-fg" title={c.ref}>
            {c.ref}
          </span>
          {c.pack && <span className="mono block truncate text-[11.5px] text-fg-3">{c.pack}</span>}
        </span>
      ),
    },
    {
      key: "title",
      header: "Requirement",
      render: (c) => (
        <span className="line-clamp-2 text-[13px] leading-snug text-fg-2" {...cutTitle(prose(c.title))}>
          <Prose text={c.title} />
        </span>
      ),
    },
    {
      key: "basis",
      header: "Basis · severity",
      width: 168,
      render: (c) => (
        <span className="block">
          <span className="block truncate text-[12.5px] text-fg-2">{cap(c.basis_short)}</span>
          <span className="block text-[12px] text-fg-3">{cap(c.severity)}</span>
        </span>
      ),
    },
    {
      key: "message",
      header: "Result / evidence",
      render: (c) => (
        <span className={cn("line-clamp-2 text-[13px] leading-snug", c.status === "fail" ? "text-fg" : "text-fg-3")} {...cutTitle(prose(c.message))}>
          <Prose text={c.message} />
        </span>
      ),
    },
  ];

  return (
    <Card pad="none" className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div role="radiogroup" aria-label="Filter by status" className="flex flex-wrap items-center gap-1">
          {FILTERS.filter((f) => f.key === "all" || counts[f.key] > 0).map((f) => {
            const n = f.key === "all" ? result.checks.length : counts[f.key];
            const on = filter === f.key;
            return (
              <button
                key={f.key}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setFilter(f.key)}
                className={cn(
                  "inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2.5 text-[13px] font-medium transition-colors",
                  on ? "bg-raised text-fg shadow-control ring-1 ring-line-2" : "text-fg-3 hover:bg-tint/[.04] hover:text-fg-2",
                )}
              >
                {f.label}
                <span className="tnum text-[12px] text-fg-3">{n}</span>
              </button>
            );
          })}
        </div>
        <label className="relative block w-[min(280px,100%)]">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-3" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter clauses and results" className="field h-8 pl-9 text-[13px]" aria-label="Filter checks" />
        </label>
      </div>
      <DataTable
        bare
        className="[&_table]:table-fixed"
        columns={columns}
        rows={rows}
        rowKey={(c) => c.id}
        onRowClick={(c) => setOpen(c.id)}
        selectedKey={open}
        maxHeight={520}
        empty="No check matches this filter."
      />
      <div className="border-t border-line px-4 py-2.5 text-[12.5px] text-fg-3">
        Every applicable clause of the active rule packs; not-applicable clauses carry their written justification. Select a row for the evidence.
      </div>
      <CheckSheet check={sel} result={result} onClose={() => setOpen(null)} onShowArea={onShowArea} />
    </Card>
  );
}

function CheckSheet({
  check,
  result,
  onClose,
  onShowArea,
}: {
  check: CheckRow | null;
  result: InspectResult;
  onClose: () => void;
  onShowArea: (area: number) => void;
}) {
  const finding = check?.n != null ? result.findings.find((f) => f.n === check.n) : null;
  const area = finding ? result.areas[finding.area] : null;
  return (
    <Sheet
      open={!!check}
      onOpenChange={(v) => !v && onClose()}
      width={600}
      title={check ? <span className="mono text-[15px]">{check.ref}</span> : ""}
      description={check ? prose(check.title) : undefined}
      footer={
        area && area.box ? (
          <Button
            variant="secondary"
            size="sm"
            icon={<Crosshair className="size-4" />}
            onClick={() => {
              onClose();
              onShowArea(area.id);
            }}
          >
            Show area {area.letter} on the proof
          </Button>
        ) : undefined
      }
    >
      {check && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <StatusTag status={check.status} />
            {check.status === "fail" && <SeverityTag severity={check.severity} policy={finding?.policy} />}
            {area && (
              <span className="inline-flex items-center gap-1.5 text-[13px] text-fg-2">
                <AreaPin area={area} className="size-5 text-[10.5px]" /> {area.name}
              </span>
            )}
          </div>
          <KeyValue
            labelWidth={120}
            rows={[
              { label: "Requirement", value: <Prose text={check.title} /> },
              { label: "Basis", value: cap(check.basis) || "–" },
              { label: "Severity", value: cap(check.severity) },
              { label: "Rule pack", value: check.pack ?? "–", mono: true },
              { label: "Result", value: check.message ? <Prose text={check.message} /> : "–" },
            ]}
          />
          {check.evidence.length > 0 && (
            <div>
              <div className="label-xs mb-2.5">Evidence the verifier located</div>
              <ul className="space-y-2.5">
                {check.evidence.map((e, i) => (
                  <EvidenceItem key={i} e={e} result={result} />
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Sheet>
  );
}

function EvidenceItem({ e, result }: { e: Evidence; result: InspectResult }) {
  const st = (e.status as CheckStatus | null) ?? null;
  const data = Object.entries(e.data ?? {}).filter(([, v]) => v != null && v !== "" && typeof v !== "object");
  return (
    <li className="rounded-lg border border-line bg-tint/[.015] p-3">
      <div className="flex items-center justify-between gap-3">
        <span className="text-[13.5px] font-medium text-fg">{humanize(e.element) || "Evidence"}</span>
        {st && ["pass", "fail", "warn", "na", "nc"].includes(st) && <StatusTag status={st} className="text-[12.5px]" />}
      </div>
      {e.message && (
        <p className="mt-1 text-[13px] leading-snug text-fg-2">
          <Prose text={e.message} />
        </p>
      )}
      {data.length > 0 && (
        <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px]">
          {data.slice(0, 6).map(([k, v]) => (
            <div key={k} className="flex gap-1.5">
              <dt className="text-fg-3">{humanize(k)}</dt>
              <dd className="mono text-fg-2">{String(v)}</dd>
            </div>
          ))}
        </dl>
      )}
      {e.box && (
        <PixelCrop
          src={result.images.raster_url}
          box={e.box}
          raster={result.artifact.raster_px}
          alt={`Crop of the artwork: ${humanize(e.element) || "evidence"}`}
          className="mt-3 shadow-artwork"
          maxAspect={5}
          maxW={500}
          maxH={150}
        />
      )}
    </li>
  );
}

/* ------------------------------------------------------------------------------------------- barcodes */

function parseGs1(s?: string | null) {
  const m = new Map<string, string>();
  for (const [, ai, v] of (s ?? "").matchAll(/\((\d{2,4})\)([^()]+)/g)) m.set(ai, v);
  return m;
}

function BarcodesTab({ result }: { result: InspectResult }) {
  if (!result.barcodes.length)
    return (
      <Callout tone="neutral" title="No barcode decoded">
        zxing-cpp found no barcode on the 300 dpi raster. The UDI clauses report what is missing.
      </Callout>
    );
  // the HRI check knows what the printed text says (the lot mismatch of the demo file)
  const hri = result.findings.find((f) => f.id === "GS1-HRI")?.evidence.find((e) => e.data && "hri" in e.data)?.data as
    | { hri?: string; encoded?: string }
    | undefined;
  return (
    <div className="grid grid-cols-12 gap-4">
      {result.barcodes.map((b, i) => (
        <BarcodeCard key={i} b={b} result={result} printed={hri ? parseGs1(hri.hri) : null} />
      ))}
    </div>
  );
}

function BarcodeCard({ b, result, printed }: { b: BarcodeView; result: InspectResult; printed: Map<string, string> | null }) {
  const mismatch = printed ? b.elements.filter((e) => printed.has(e.ai) && printed.get(e.ai) !== e.value) : [];
  const columns: Column<BarcodeView["elements"][number]>[] = [
    { key: "ai", header: "AI", width: 64, mono: true, render: (e) => `(${e.ai})` },
    { key: "name", header: "Element", render: (e) => <span className="text-fg">{e.name}</span> },
    {
      key: "value",
      header: "Encoded",
      mono: true,
      render: (e) => (
        <span>
          {e.value}
          {e.iso && <span className="ml-2 text-fg-3">{e.iso}</span>}
        </span>
      ),
    },
    ...(printed
      ? [
          {
            key: "printed",
            header: "Printed text (HRI)",
            mono: true,
            render: (e: BarcodeView["elements"][number]) => {
              const p = printed.get(e.ai);
              const bad = p != null && p !== e.value;
              return <span className={cn(bad ? "font-medium text-fail-2" : "text-fg-3")}>{p ?? "–"}{bad && " ≠"}</span>;
            },
          } as Column<BarcodeView["elements"][number]>,
        ]
      : []),
  ];
  return (
    <Card
      className="col-span-12"
      icon={<ScanBarcode />}
      title={b.label}
      description={b.modules ? `${b.modules[0]} × ${b.modules[1]} modules · decoded by zxing-cpp on the 300 dpi raster` : "decoded by zxing-cpp on the 300 dpi raster"}
    >
      <div className="grid grid-cols-12 items-start gap-5">
        <div className="col-span-12 md:col-span-3">
          <div className="rounded-xl bg-well bg-dots p-4 ring-1 ring-line">
            <PixelCrop
              src={result.images.raster_url}
              box={b.box}
              raster={result.artifact.raster_px}
              alt={`${b.label} as printed`}
              pad={0.18}
              minAspect={0.9}
              maxAspect={1.2}
              pixelated
              maxW={150}
              maxH={150}
              className="mx-auto shadow-artwork"
            />
          </div>
        </div>
        <div className="col-span-12 min-w-0 md:col-span-9">
          <div className="label-xs mb-1.5">GS1 element string</div>
          <div className="mono rounded-lg border border-line bg-tint/[.02] px-3 py-2 text-[13px] break-all text-fg">{b.hri ?? "–"}</div>
          <DataTable className="mt-3" dense columns={columns} rows={b.elements} rowKey={(e) => e.ai} />
          {mismatch.length > 0 && (
            <Callout tone="fail" className="mt-3" title="The printed text does not match the barcode">
              {mismatch.map((e) => `${e.name}: printed ${printed!.get(e.ai)}, encoded ${e.value}`).join(" · ")}. A scanner and a person would read
              different lots — finding GS1 HRI.
            </Callout>
          )}
        </div>
      </div>
    </Card>
  );
}

/* -------------------------------------------------------------------------------------------- symbols */

function SymbolsTab({ result }: { result: InspectResult }) {
  if (!result.symbols.length)
    return (
      <Callout tone="neutral" title="No symbol recognised">
        Template matching found no ISO 15223-1 symbol on the raster.
      </Callout>
    );
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(178px,1fr))] gap-3">
      {result.symbols.map((s, i) => (
        <SymbolCard key={`${s.glyph}-${i}`} s={s} result={result} />
      ))}
    </div>
  );
}

function SymbolCard({ s, result }: { s: SymbolView; result: InspectResult }) {
  return (
    <div className="card card-hover flex flex-col p-3">
      <div className="grid h-[92px] place-items-center rounded-lg bg-well bg-dots ring-1 ring-line">
        <PixelCrop
          src={result.images.raster_url}
          box={s.box}
          raster={result.artifact.raster_px}
          alt={`${s.title} as printed`}
          pad={0.25}
          minAspect={0.8}
          maxAspect={2.4}
          maxW={136}
          maxH={66}
          className="shadow-artwork"
        />
      </div>
      <div className="mt-2.5 min-w-0 flex-1">
        <div className="line-clamp-2 text-[13px] leading-snug font-medium text-fg" title={s.title}>
          {s.title}
        </div>
        <div className="mono mt-0.5 truncate text-[11.5px] text-fg-3">
          {s.ref ?? (s.glyph === "ce" ? "MDR Art. 20 · Annex V" : "outside ISO 15223-1")}
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2 border-t border-line pt-2 text-[12px]">
        <span className="text-fg-3">match</span>
        <span className="tnum mono text-fg-2">{s.score.toFixed(3)}</span>
      </div>
      {s.runner_up_title && (
        <div className="mt-0.5 truncate text-[11.5px] text-fg-3" title={`Runner-up: ${s.runner_up_title}`}>
          next: {s.runner_up_title}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------------------------ artifact & ledger */

function ArtifactTab({ result }: { result: InspectResult }) {
  const r = result.report;
  const a = result.artwork;
  const art = result.artifact;
  const t = r.timing_ms;
  const sourceText =
    result.source === "demo" ? "Demo file (data/demo_uploads)" : result.source === "upload" ? "Uploaded file" : "Released portfolio label (read-only)";
  return (
    <div className="grid grid-cols-12 gap-4">
      <Card className="col-span-12 lg:col-span-7" icon={<FileText />} title="The artifact the verifier read" description={r.blind}>
        <KeyValue
          labelWidth={150}
          rows={[
            { label: "Source", value: sourceText },
            { label: "File", value: <span className="mono text-[12.5px] break-all">{a.name}</span> },
            { label: "Format", value: `${a.kind.toUpperCase()} · ${plural(a.pages, "page")} · ${fmtBytes(a.size_bytes)}` },
            { label: "Page", value: `${art.page_mm[0]} × ${art.page_mm[1]} mm` },
            { label: "Raster", value: `${art.raster_px[0]} × ${art.raster_px[1]} px at ${Math.round(art.dpi)} dpi${art.raster_from_pdf ? " (rendered from the PDF)" : ""}` },
            { label: "Text read from", value: art.text_from },
            { label: "Identified as", value: <span><span className="mono text-[12.5px]">{r.variant_id}</span> <span className="text-fg-3">· by {r.identified_by}</span></span> },
            { label: "Lot", value: <span><span className="mono text-[12.5px]">{r.lot ?? "–"}</span>{r.batch_identified_by && <span className="text-fg-3"> · {r.batch_identified_by}</span>}</span> },
            { label: "File sha256", value: <Hash value={a.sha256} n={10} /> },
            { label: "Report sha256", value: <Hash value={result.report_sha256} n={10} /> },
          ]}
        />
        <div className="mt-4 flex flex-wrap gap-2">
          {a.file_url && (
            <Button size="sm" variant="outline" icon={<ArrowUpRight className="size-3.5" />} onClick={() => window.open(a.file_url!, "_blank", "noopener")}>
              Open the file
            </Button>
          )}
          {result.images.annotated_url && (
            <Button size="sm" variant="outline" icon={<ArrowUpRight className="size-3.5" />} onClick={() => window.open(result.images.annotated_url!, "_blank", "noopener")}>
              Engine proof (PNG)
            </Button>
          )}
        </div>
      </Card>

      <div className="col-span-12 flex flex-col gap-4 lg:col-span-5">
        <Card icon={<ShieldCheck />} title="Recorded in the audit ledger">
          {result.ledger ? (
            <KeyValue
              labelWidth={110}
              rows={[
                {
                  label: "Record",
                  value: (
                    <Link href="/audit-trail" className="font-medium text-fg hover:text-accent-2">
                      #{result.ledger.seq} {result.ledger.event} <ArrowUpRight className="inline size-3.5 text-fg-3" />
                    </Link>
                  ),
                },
                { label: "Hash", value: <Hash value={result.ledger.hash} n={10} /> },
                { label: "Time", value: <span className="tnum">{fmtUtc(result.ledger.ts)}</span> },
                { label: "Actor", value: "Verify agent (blind)" },
                { label: "Job ticket", value: ticketText(result) },
              ]}
            />
          ) : (
            <p className="text-[13.5px] leading-relaxed text-fg-2">
              A released portfolio label is checked read-only against its own variant and the current ERP lot — nothing is written to the
              ledger. Its release is already recorded there.
            </p>
          )}
        </Card>
        <Card title="Engine time" description={`${fmtMs(t.total)} in total${result.cached ? " (this result came from the cache)" : ""}`}>
          <SegBar
            parts={[
              { label: `Load ${fmtMs(t.load)}`, value: Math.round(t.load), color: SERIES[0] },
              { label: `Vision ${fmtMs(t.vision)}`, value: Math.round(t.vision), color: SERIES[1] },
              { label: `Checks ${fmtMs(t.checks)}`, value: Math.round(t.checks), color: SERIES[2] },
            ]}
            legend
          />
        </Card>
        <Card title="Configuration checked against">
          <ul className="space-y-2">
            {Object.entries(r.active_rule_packs).map(([p, v]) => (
              <li key={p} className="flex items-center justify-between gap-3 text-[13px]">
                <ClauseChip refText={`${p} ${v}`} size="sm" focusable={false} />
                <Hash value={r.active_rule_pack_sha256[p]} n={6} />
              </li>
            ))}
            <li className="flex items-center justify-between gap-3 text-[13px]">
              <span className="text-fg-3">Symbol pack</span>
              <span className="mono text-[12.5px] whitespace-nowrap text-fg-2">{packLabel(r.active_symbol_pack)}</span>
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}

function ticketText(result: InspectResult) {
  const t = result.ticket;
  if (!t.variant_hint && !t.lot) return "none — label and lot read from the artwork";
  return [t.variant_hint && `expected ${t.variant_hint}`, t.lot && `lot ${t.lot}`].filter(Boolean).join(" · ");
}
