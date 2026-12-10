"use client";

import Link from "next/link";
import { ArrowRight, Network } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ImageFrame } from "@/components/ui/image-frame";
import { KeyValue } from "@/components/ui/kv";
import { Pill, verdictTone } from "@/components/ui/pill";
import { Sheet } from "@/components/ui/sheet";
import { packLabel } from "@/lib/text";
import { MARKET_WORD, packWord, vidWords } from "./format";
import type { Hit, MapCell } from "./types";

/** One label of the impact map, large: artwork (with the changing element outlined), facts and where to go next. */
export function CellSheet({
  cell,
  hit,
  affected,
  hasRedline,
  onClose,
  onRedline,
}: {
  cell: MapCell | null;
  hit?: Hit;
  affected: boolean;
  hasRedline: boolean;
  onClose: () => void;
  onRedline: (vid: string) => void;
}) {
  return (
    <Sheet
      open={!!cell}
      onOpenChange={(v) => !v && onClose()}
      title={cell ? vidWords(cell.variant_id) : ""}
      description={cell ? `${cell.variant_id} · ${MARKET_WORD[cell.market] ?? cell.market} · ${packWord(cell.pack)} label` : undefined}
      width={640}
      footer={
        cell && (
          <>
            <Link href="/knowledge-graph" className="mr-auto inline-flex items-center gap-1.5 text-[13px] text-accent-2 transition-colors hover:text-fg">
              <Network className="size-3.5" /> Knowledge graph
            </Link>
            {hasRedline && (
              <Button variant="primary" size="sm" trailing={<ArrowRight className="size-3.5" />} onClick={() => onRedline(cell.variant_id)}>
                Open redline
              </Button>
            )}
          </>
        )
      }
    >
      {cell && (
        <div className="space-y-5">
          <ImageFrame
            src={cell.preview}
            full={cell.preview}
            alt={`${cell.variant_id} ${cell.version ?? ""}`}
            overlay={
              affected && hit ? (
                <span
                  aria-hidden
                  className="pointer-events-none absolute rounded-[3px] border-2 border-gold bg-gold/10 shadow-glow-gold"
                  style={{ left: `${hit.x * 100}%`, top: `${hit.y * 100}%`, width: `${hit.w * 100}%`, height: `${hit.h * 100}%` }}
                />
              ) : undefined
            }
            caption={affected && hit ? `Outlined: element ${hit.element} — the mark this change replaces` : undefined}
          />
          <div className="flex flex-wrap gap-1.5">
            {affected ? <Pill tone="gold">affected by change C1</Pill> : <Pill tone="neutral">not affected</Pill>}
            <Pill tone={verdictTone(cell.verdict)}>{cell.verdict ?? "not verified"}</Pill>
            {cell.verdict_note && (
              <Pill tone="neutral" dot={false}>
                {cell.verdict_note}
              </Pill>
            )}
          </div>
          <KeyValue
            labelWidth={140}
            rows={[
              { label: "Label part no.", value: cell.part_no ?? "–", mono: true },
              { label: "Version", value: `${cell.version ?? "–"}${cell.versions.length > 1 ? ` (history ${cell.versions.join(", ")})` : ""}`, mono: true },
              { label: "Size", value: cell.mm ? `${cell.mm[0]} × ${cell.mm[1]} mm · ${cell.px?.[0]} × ${cell.px?.[1]} px` : "–" },
              { label: "Symbol pack", value: packLabel(cell.symbol_pack), mono: true },
              { label: "Risk score", value: cell.risk ?? "–" },
              ...(affected && hit ? [{ label: "Changing element", value: `${hit.element} · ${hit.glyph?.toUpperCase().replace("_", " ") ?? "symbol"}`, mono: true }] : []),
            ]}
          />
        </div>
      )}
    </Sheet>
  );
}
