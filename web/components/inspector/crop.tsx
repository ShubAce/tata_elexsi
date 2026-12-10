import { cn } from "@/lib/utils";
import { padBox } from "./format";
import type { Box } from "./types";

/**
 * A magnified crop of the raster the verifier read - real pixels, no re-render. The crop keeps the box's aspect
 * ratio (raster width / height in pixels) and is placed on the label "paper". Give ``maxW``/``maxH`` (px) to size it
 * explicitly inside a fixed slot (the crop then fits the slot without ever distorting); without them it fills the
 * width of its container.
 */
export function PixelCrop({
  src,
  box,
  raster,
  pad = 0.14,
  className,
  maxAspect = 6,
  minAspect = 0.6,
  maxW,
  maxH,
  alt,
  pixelated,
}: {
  src: string | null | undefined;
  box: Box | null | undefined;
  raster: [number, number];
  pad?: number;
  className?: string;
  /** keep extreme strips readable: clamp the crop's aspect ratio */
  maxAspect?: number;
  minAspect?: number;
  maxW?: number;
  maxH?: number;
  alt: string;
  /** nearest-neighbour scaling (barcodes: keep the modules crisp) */
  pixelated?: boolean;
}) {
  if (!src || !box) return null;
  let b = padBox(box, pad);
  const [rw, rh] = raster;
  // clamp the aspect ratio by growing the shorter side around the centre
  let aspect = ((b[2] - b[0]) * rw) / ((b[3] - b[1]) * rh);
  if (aspect > maxAspect) {
    const hNeed = ((b[2] - b[0]) * rw) / maxAspect / rh;
    const cy = (b[1] + b[3]) / 2;
    b = [b[0], Math.max(0, cy - hNeed / 2), b[2], Math.min(1, cy + hNeed / 2)];
  } else if (aspect < minAspect) {
    const wNeed = ((b[3] - b[1]) * rh * minAspect) / rw;
    const cx = (b[0] + b[2]) / 2;
    b = [Math.max(0, cx - wNeed / 2), b[1], Math.min(1, cx + wNeed / 2), b[3]];
  }
  const bw = b[2] - b[0];
  const bh = b[3] - b[1];
  aspect = (bw * rw) / (bh * rh);
  let size: React.CSSProperties = { aspectRatio: `${aspect}` };
  if (maxW || maxH) {
    const W = maxW ?? (maxH as number) * aspect;
    const H = maxH ?? (maxW as number) / aspect;
    const w = Math.min(W, H * aspect);
    size = { width: Math.round(w), height: Math.round(w / aspect) };
  }
  return (
    <div role="img" aria-label={alt} className={cn("relative shrink-0 overflow-hidden rounded-[5px] bg-paper ring-1 ring-line", className)} style={size}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt=""
        draggable={false}
        className="absolute max-w-none select-none"
        style={{
          width: `${100 / bw}%`,
          height: `${100 / bh}%`,
          left: `${(-b[0] / bw) * 100}%`,
          top: `${(-b[1] / bh) * 100}%`,
          imageRendering: pixelated ? "pixelated" : undefined,
        }}
      />
    </div>
  );
}
