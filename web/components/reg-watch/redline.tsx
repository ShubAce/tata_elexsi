"use client";

/* eslint-disable @next/next/no-img-element */
import { AnimatePresence, motion } from "motion/react";
import { ArrowDown, ArrowUpRight, FileDiff, ZoomIn } from "lucide-react";
import { useEffect, useMemo, useRef } from "react";
import { Callout } from "@/components/ui/callout";
import { Hash } from "@/components/ui/hash";
import { ImageCompare } from "@/components/ui/image-compare";
import { ImageFrame } from "@/components/ui/image-frame";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useApi } from "@/lib/api";
import { plural } from "@/lib/text";
import { cn } from "@/lib/utils";
import { packWord, skuShort, wordDiff } from "./format";
import type { RedlineChange, RedlineDetail, RedlineListItem } from "./types";

const EASE = [0.22, 1, 0.36, 1] as const;
type Box = { x: number; y: number; w: number; h: number };

/** Expand a change region for the loupe: an even margin (a share of the mark's height, in pixels) on every side,
 *  so a wide mark like EC REP keeps a calm frame instead of pulling in the neighbouring text; clamped to the artwork. */
function padBox(b: Box, img: { w: number; h: number }, k = 0.3): Box {
  const px = (k * b.h * img.h) / img.w;
  const py = k * b.h;
  const x0 = Math.max(0, b.x - px);
  const y0 = Math.max(0, b.y - py);
  const x1 = Math.min(1, b.x + b.w + px);
  const y1 = Math.min(1, b.y + b.h + py);
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}

/** Margins around the mark, as a share of its height: the outline sits just off the mark's own frame, and beyond the
 *  clear zone the loupe is masked with label stock (white), so text next to the mark never pokes into the frame. */
const RING_K = 0.07;
const CLEAR_K = 0.16;

/** One region of a label, magnified (CSS crop of the full-resolution 300-dpi PNG), with the change outlined. */
function Crop({ src, box, mark, img, label, tone }: { src: string; box: Box; mark: Box; img: { w: number; h: number }; label: string; tone: "before" | "after" }) {
  const aspect = (box.w * img.w) / (box.h * img.h);
  const at = (b: Box) => ({
    left: `${((b.x - box.x) / box.w) * 100}%`,
    top: `${((b.y - box.y) / box.h) * 100}%`,
    width: `${(b.w / box.w) * 100}%`,
    height: `${(b.h / box.h) * 100}%`,
  });
  return (
    <figure className="min-w-0">
      <figcaption className={cn("mb-1.5 flex items-center gap-1.5 text-[11.5px] font-medium", tone === "after" ? "text-gold-2" : "text-fg-3")}>
        <i className={cn("size-1.5 rounded-full", tone === "after" ? "bg-gold" : "bg-fg-3")} />
        {label}
      </figcaption>
      <div className="relative overflow-hidden rounded-md bg-paper shadow-artwork ring-1 ring-line-2" style={{ aspectRatio: aspect }}>
        <img
          src={src}
          alt=""
          draggable={false}
          className="absolute max-w-none select-none"
          style={{ width: `${100 / box.w}%`, left: `${(-box.x / box.w) * 100}%`, top: `${(-box.y / box.h) * 100}%` }}
        />
        <span aria-hidden className="pointer-events-none absolute" style={{ ...at(padBox(mark, img, CLEAR_K)), boxShadow: "0 0 0 100vmax #fff" }} />
        <span
          aria-hidden
          className={cn("absolute rounded-[3px] border-[1.5px]", tone === "after" ? "border-gold" : "border-fg-3/70 border-dashed")}
          style={at(padBox(mark, img, RING_K))}
        />
      </div>
    </figure>
  );
}

function Diff({ before, after }: { before: string; after: string }) {
  const d = wordDiff(before, after);
  return (
    <span className="text-[12px] leading-relaxed text-fg-3">
      {d.head} <del className="rounded bg-fail-soft px-1 text-fail-2 no-underline">{d.a || "∅"}</del>{" "}
      <ins className="rounded bg-pass-soft px-1 text-pass-2 no-underline">{d.b || "∅"}</ins> {d.tail}
    </span>
  );
}

function ChangeRow({ ch }: { ch: RedlineChange }) {
  return (
    <li className="flex gap-2.5">
      <span className="grid size-5 shrink-0 place-items-center rounded-full bg-gold-soft text-[11px] font-semibold text-gold-2 ring-1 ring-gold/40">{ch.n}</span>
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap gap-1">
          {ch.kinds.map((k) => (
            <Pill key={k} tone="neutral" size="sm" dot={false}>
              {k}
            </Pill>
          ))}
        </div>
        {ch.items.map((it, i) =>
          it.kind === "symbol" ? (
            <div key={i} className="flex items-center gap-1.5 text-[12.5px]">
              <span className="mono text-fg-3 line-through decoration-fail-2/60">{it.before}</span>
              <span className="text-fg-3">→</span>
              <span className="mono font-medium text-fg">{it.after}</span>
            </div>
          ) : (
            <Diff key={i} before={it.before} after={it.after} />
          ),
        )}
      </div>
    </li>
  );
}

function Evidence({ d }: { d: RedlineDetail }) {
  const rows: { label: string; value: React.ReactNode }[] = [
    {
      label: "Pixel diff",
      value: (
        <>
          <span className="tnum">{d.changed_pixels_pct?.toFixed(3) ?? "–"} %</span> changed · {plural(d.regions ?? 0, "region")}
        </>
      ),
    },
    { label: "PDF text", value: d.text_changes.length ? plural(d.text_changes.length, "change") : "unchanged" },
    { label: "Barcodes", value: d.barcode_changes.length ? plural(d.barcode_changes.length, "data change") : "GS1 data unchanged" },
    {
      label: "Symbols",
      value: d.symbol_changes.length ? d.symbol_changes.map((s) => `${s.before ?? "∅"} → ${s.after ?? "∅"}`).join(", ") : "unchanged",
    },
  ];
  return (
    <dl className="divide-y divide-line rounded-lg border border-line">
      {rows.map((r) => (
        <div key={r.label} className="flex items-baseline justify-between gap-3 px-3 py-2 text-[12.5px]">
          <dt className="text-fg-3">{r.label}</dt>
          <dd className="text-right text-fg">{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Change kinds of a redline, most telling first: "symbol + revision". */
const KIND_RANK: Record<string, number> = { symbol: 0, barcode: 1, text: 2, graphic: 3, revision: 9 };
const kindsText = (kinds: string[]) => [...kinds].sort((a, b) => (KIND_RANK[a] ?? 5) - (KIND_RANK[b] ?? 5)).join(" + ");

/**
 * Redline gallery: per variant, v1 (released) vs v2 (proposed) as a draggable compare (the divider rests just left of
 * the changed symbol, so the mark shows the proposed v2 under the "v2 · proposed" tag; the one-off sweep returns
 * there; its knob runs on a track below the label, so at that edge it covers no label text), a magnified loupe of the
 * symbol region, the numbered changes and the diff evidence (pixel / PDF text / barcode data / symbol recognition).
 */
export function RedlineGallery({ items, selected, onSelect }: { items: RedlineListItem[]; selected: string; onSelect: (vid: string) => void }) {
  const q = useApi<RedlineDetail>(selected ? `/api/reg-watch/redline/${selected}` : null);
  const d = q.data && q.data.variant_id === selected ? q.data : undefined;
  const sym = d?.changes.find((c) => c.magnify && c.kinds.includes("symbol")) ?? d?.changes.find((c) => c.magnify);
  const loupe = useMemo(() => (sym && d ? padBox(sym.bbox, d.image) : null), [sym, d]);
  // left of the handle is v1, right of it v2: rest just left of the mark so it shows v2 (the sweep ends here too)
  const start = sym ? Math.min(90, Math.max(1.5, sym.bbox.x * 100 - 0.6)) : 50;

  // a pick from elsewhere (a map cell's "Open redline") can land below the list's fold: bring it into view - the
  // list only, never the page
  const listRef = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const ul = listRef.current;
    const li = ul?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!ul || !li) return;
    const a = ul.getBoundingClientRect();
    const b = li.getBoundingClientRect();
    if (b.top < a.top || b.bottom > a.bottom) ul.scrollTo({ top: ul.scrollTop + (b.top - a.top) - (a.height - b.height) / 2, behavior: "smooth" });
  }, [selected]);

  return (
    <div className="grid gap-5 lg:grid-cols-[208px_minmax(0,1fr)] xl:grid-cols-[220px_minmax(0,1fr)_280px]">
      {/* variants */}
      <div className="min-w-0">
        <div className="label-xs mb-2">{items.length} redlines · v1 → v2</div>
        <ul ref={listRef} className="-mx-1 max-h-[520px] space-y-0.5 overflow-y-auto px-1 pb-1" role="listbox" aria-label="Variants with a redline">
          {items.map((it) => {
            const on = it.variant_id === selected;
            return (
              <li key={it.variant_id} role="option" aria-selected={on}>
                <button
                  type="button"
                  onClick={() => onSelect(it.variant_id)}
                  className={cn(
                    "relative flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-left transition-colors",
                    on ? "text-fg" : "text-fg-2 hover:bg-tint/[.035]",
                  )}
                >
                  {on && (
                    <motion.span
                      layoutId="rw-redline-pick"
                      transition={{ type: "spring", stiffness: 500, damping: 40 }}
                      className="absolute inset-0 rounded-lg bg-accent-soft ring-1 ring-accent-line"
                    />
                  )}
                  <span className="relative grid h-8 w-12 shrink-0 place-items-center overflow-hidden rounded-[3px] bg-paper shadow-artwork">
                    {it.thumb && <img src={it.thumb} alt="" className="size-full object-cover" draggable={false} />}
                  </span>
                  <span className="relative min-w-0 flex-1">
                    <span className="block truncate text-[13px] font-medium">
                      {skuShort(it.sku)} · {packWord(it.pack)}
                    </span>
                    <span className="block truncate text-[11.5px] text-fg-3" title={`${plural(it.changes, "change")}: ${it.kinds.join(", ")}`}>
                      {kindsText(it.kinds)}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>

      {/* compare */}
      <div className="min-w-0">
        <Tabs defaultValue="compare">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <TabsList variant="pill">
              <TabsTrigger value="compare">
                <FileDiff /> Compare v1 ⇄ v2
              </TabsTrigger>
              <TabsTrigger value="engine">Engine redline</TabsTrigger>
            </TabsList>
            {d?.report.url && (
              <a
                href={d.report.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[12.5px] text-accent-2 transition-colors hover:text-fg"
              >
                Full-resolution redline <ArrowUpRight className="size-3.5" />
              </a>
            )}
          </div>
          <TabsContent value="compare">
            {d?.before.preview && d.after.preview ? (
              <ImageCompare
                key={d.variant_id}
                before={d.before.preview}
                after={d.after.preview}
                // the release state as it stands now (API): "v1 · released" / "v2 · proposed" until gate 3
                beforeLabel={d.labels[0] ?? `${d.before.version} · released`}
                afterLabel={d.labels[1] ?? `${d.after.version} · proposed`}
                alt={`${d.variant_id} label`}
                initial={start}
                autoSweep
                // the rest position is at the label's edge, where text runs at every height: the knob sits below it
                handle="below"
              />
            ) : (
              <Skeleton className="aspect-[1.6] w-full rounded-xl" />
            )}
            <p className="mt-2 text-[12px] text-fg-3">
              Drag the handle below the label: left of the line {d?.before.version ?? "the previous version"}, right of it{" "}
              {d?.after.version ?? "the new version"}.
              {sym && d ? ` At rest the line sits just left of the changed mark, so the mark shows ${d.after.version}.` : ""}
            </p>
          </TabsContent>
          <TabsContent value="engine">
            {d?.report.preview ? (
              <ImageFrame src={d.report.preview} full={d.report.url} alt={`Redline ${d.variant_id}`} caption={d.subtitle ?? undefined} />
            ) : (
              <Skeleton className="aspect-[1.9] w-full rounded-xl" />
            )}
          </TabsContent>
        </Tabs>
      </div>

      {/* loupe + changes + evidence */}
      <div className="min-w-0 space-y-4 lg:col-span-2 xl:col-span-1">
        <AnimatePresence mode="wait" initial={false}>
          {d ? (
            <motion.div key={d.variant_id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE }} className="space-y-4">
              {sym && loupe && d.before.url && d.after.url ? (
                <div className="rounded-xl bg-well bg-dots p-3 ring-1 ring-line">
                  <div className="mb-2 flex items-center gap-1.5 text-[11.5px] font-medium text-fg-2">
                    <ZoomIn className="size-3.5 text-fg-3" /> Change {sym.n} · magnified
                  </div>
                  <div className="space-y-1.5">
                    <Crop src={d.before.url} box={loupe} mark={sym.bbox} img={d.image} label={`${d.before.version} · ${sym.items[0]?.before ?? "before"}`} tone="before" />
                    <div className="flex justify-center">
                      <ArrowDown className="size-3.5 text-gold-2" />
                    </div>
                    <Crop src={d.after.url} box={loupe} mark={sym.bbox} img={d.image} label={`${d.after.version} · ${sym.items[0]?.after ?? "after"}`} tone="after" />
                  </div>
                </div>
              ) : null}
              <div>
                <div className="label-xs mb-2">Changes</div>
                <ol className="space-y-2.5">
                  {d.changes.map((ch) => (
                    <ChangeRow key={ch.n} ch={ch} />
                  ))}
                </ol>
              </div>
              <Evidence d={d} />
              <div className="flex flex-wrap items-center gap-1.5 text-[12px] text-fg-3">
                PDF sha256 <Hash value={d.before.pdf_sha256} n={6} /> → <Hash value={d.after.pdf_sha256} n={6} />
              </div>
            </motion.div>
          ) : q.error ? (
            <Callout key="err" tone="fail" title="Redline unavailable">
              {q.error instanceof Error ? q.error.message : String(q.error)}
            </Callout>
          ) : (
            <motion.div key="sk" className="space-y-3">
              <Skeleton className="h-40 w-full rounded-xl" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-28 w-full" />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
