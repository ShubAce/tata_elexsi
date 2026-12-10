/* eslint-disable @next/next/no-img-element */
import { cn } from "@/lib/utils";
import type { Glyph } from "./types";

const H = { xs: 13, sm: 18, md: 30, lg: 40 } as const;
const BOX = { xs: "h-[19px] px-1", sm: "h-6 px-1.5", md: "h-12 px-3", lg: "h-[60px] px-4" } as const;

/**
 * An ISO 15223-1 glyph exactly as the label compiler prints it (PNG rendered by labeltwin.symbols), on label paper.
 * Falls back to the glyph text when the symbol library has no rendering for it.
 */
export function GlyphTile({ glyph, size = "md", className }: { glyph?: Glyph | null; size?: keyof typeof H; className?: string }) {
  if (!glyph) return null;
  const h = H[size];
  return (
    <span
      title={`${glyph.text} — as the label compiler prints it`}
      className={cn("inline-grid shrink-0 place-items-center rounded-[6px] bg-paper ring-1 ring-line-2 shadow-raised", BOX[size], className)}
    >
      {glyph.url ? (
        <img src={`${glyph.url}?h=${h * 3}`} alt={glyph.text} style={{ height: h }} className="w-auto mix-blend-multiply" draggable={false} />
      ) : (
        <span className="mono text-[11px] font-semibold text-midnight-900">{glyph.text}</span>
      )}
    </span>
  );
}
