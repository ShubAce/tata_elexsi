"use client";

import { animate, AnimatePresence, motion, useMotionValue, useReducedMotion, useTransform, type MotionValue } from "motion/react";
import { Minimize2, MousePointerClick } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ImageFrame } from "@/components/ui/image-frame";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";
import { boxKey, padBox, PIN_R, placePins, SWEEP_S, type PinRoom, type PinSpot, type RevealPlan } from "./format";
import type { Area, Artwork, Box, InspectResult } from "./types";

const PAD = 28;
const EASE = [0.22, 1, 0.36, 1] as const;

export type StageMode = "empty" | "staging" | "scanning" | "reveal" | "done" | "still";
export interface Focus {
  area: number;
  finding?: number;
}

interface FailBox {
  box: Box;
  area: number;
  findings: number[];
  policy: boolean;
}

/**
 * The light table: the raster the verifier read, large, on the dotted well. While the blind check runs a scan line
 * sweeps the artwork; when the result lands one last sweep leaves the evidence behind it (verified elements flash
 * green, failed clauses stay red) and the problem-area pins drop onto the artwork one by one. Selecting an area
 * glides the proof to it (real pixels, magnified); drag to pan while zoomed.
 */
export function ProofStage({
  mode,
  artwork,
  result,
  runId,
  plan,
  view,
  focus,
  onFocus,
  onSelectArea,
  zoomBox,
  onFit,
  showVerified,
  statusText,
  empty,
  onDropFile,
  className,
}: {
  mode: StageMode;
  artwork: Artwork | null;
  result: InspectResult | null;
  /** one id per check run: the reveal replays for every run, also for a cached result */
  runId: string | null;
  plan: RevealPlan | null;
  view: "overlay" | "engine";
  focus: Focus | null;
  onFocus: (f: Focus | null) => void;
  onSelectArea: (id: number) => void;
  zoomBox: Box | null;
  onFit: () => void;
  showVerified: boolean;
  statusText?: string;
  empty?: React.ReactNode;
  onDropFile?: (f: File) => void;
  className?: string;
}) {
  const reduce = useReducedMotion();
  const vpRef = useRef<HTMLDivElement>(null);
  const [vp, setVp] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = vpRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setVp({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const [natural, setNatural] = useState<{ src: string; dims: [number, number] } | null>(null);
  const src = artwork?.raster_url ?? null;
  const dims: [number, number] | null =
    (result && result.artwork.raster_url === src ? result.artifact.raster_px : null) ??
    (artwork?.raster_w && artwork.raster_h ? [artwork.raster_w, artwork.raster_h] : natural && natural.src === src ? natural.dims : null);

  // fit the artwork into the viewport (width-limited on wide labels; the rest is light table)
  const fit = useMemo(() => {
    if (!dims || !vp.w || !vp.h) return null;
    const [rw, rh] = dims;
    const s = Math.min((vp.w - 2 * PAD) / rw, (vp.h - 2 * PAD) / rh);
    const w = rw * s;
    const h = rh * s;
    return { w, h, ox: (vp.w - w) / 2, oy: (vp.h - h) / 2 };
  }, [dims, vp.w, vp.h]);

  // zoom: translate + scale of the artboard (origin top-left), animated
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const scale = useMotionValue(1);
  const [zoomed, setZoomed] = useState(1);
  useEffect(() => {
    if (!fit) return;
    let t = { x: 0, y: 0, s: 1 };
    if (zoomBox && view === "overlay") {
      const b = padBox(zoomBox, 0.35, 0.04);
      const bw = (b[2] - b[0]) * fit.w;
      const bh = (b[3] - b[1]) * fit.h;
      const s = Math.max(1, Math.min(3.4, (vp.w * 0.8) / bw, (vp.h * 0.74) / bh));
      const cx = ((b[0] + b[2]) / 2) * fit.w;
      const cy = ((b[1] + b[3]) / 2) * fit.h;
      let tx = vp.w / 2 - fit.ox - s * cx;
      let ty = vp.h / 2 - fit.oy - s * cy;
      // keep the paper on screen: never pull an edge further in than the canvas padding
      const sw = s * fit.w;
      const sh = s * fit.h;
      tx = sw <= vp.w - 2 * PAD ? 0 : Math.min(PAD - fit.ox, Math.max(vp.w - PAD - fit.ox - sw, tx));
      ty = sh <= vp.h - 2 * PAD ? 0 : Math.min(PAD - fit.oy, Math.max(vp.h - PAD - fit.oy - sh, ty));
      t = { x: tx, y: ty, s };
    }
    setZoomed(t.s);
    const opts = { duration: reduce ? 0 : 0.6, ease: EASE };
    const anims = [animate(x, t.x, opts), animate(y, t.y, opts), animate(scale, t.s, opts)];
    return () => anims.forEach((a) => a.stop());
  }, [zoomBox, fit, vp.w, vp.h, view, reduce, x, y, scale]);

  const [dragOver, setDragOver] = useState(false);
  const acceptDrops = !!onDropFile && mode !== "empty";
  const busy = mode === "scanning" || mode === "staging";

  return (
    <div
      ref={vpRef}
      className={cn("relative min-h-0 flex-1 overflow-hidden rounded-xl bg-well bg-dots ring-1 ring-line", className)}
      onDragOver={(e) => {
        if (!acceptDrops) return;
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget.contains(e.relatedTarget as Node)) return;
        setDragOver(false);
      }}
      onDrop={(e) => {
        if (!acceptDrops) return;
        e.preventDefault();
        setDragOver(false);
        const f = e.dataTransfer.files?.[0];
        if (f) onDropFile?.(f);
      }}
    >
      {mode === "empty" && <div className="absolute inset-0">{empty}</div>}

      {mode !== "empty" && view === "engine" && result?.images.annotated_url && (
        <div className="absolute inset-0 grid place-items-center overflow-auto p-6" style={{ ["--stage-h" as string]: `${Math.max(240, vp.h - 48)}px` }}>
          <ImageFrame
            src={result.images.annotated_url}
            alt={`Annotated proof of ${result.report.variant_id} (engine output)`}
            well={false}
            className="w-full"
            imgClassName="mx-auto w-auto max-w-full max-h-[var(--stage-h)]"
          />
        </div>
      )}

      {/* no raster yet (a PDF is being uploaded): a paper-shaped placeholder */}
      {mode === "staging" && !src && (
        <div className="absolute inset-0 grid place-items-center p-10">
          <Skeleton className="aspect-[5/3] w-[min(520px,80%)] rounded-[4px]" />
        </div>
      )}

      {mode !== "empty" && view === "overlay" && src && (
        <>
          {fit ? (
            <motion.div
              className={cn("absolute", zoomed > 1.01 ? "cursor-grab active:cursor-grabbing" : "")}
              style={{ left: fit.ox, top: fit.oy, width: fit.w, height: fit.h, x, y, scale, transformOrigin: "0 0" }}
              drag={zoomed > 1.01}
              dragMomentum={false}
              dragElastic={0}
            >
              {/* the artwork lands on the light table (once per document: a preview swapped for the verifier's raster
                  of the same file does not land again) */}
              <motion.div
                key={artwork?.name ?? src}
                className="absolute inset-0"
                initial={reduce ? { opacity: 0 } : { opacity: 0, scale: 0.965, y: 8 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                transition={{ duration: 0.45, ease: EASE }}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={src}
                  alt={artwork ? `Label artwork ${artwork.name}` : "Label artwork"}
                  draggable={false}
                  className={cn(
                    "block size-full rounded-[3px] bg-paper shadow-artwork select-none transition-[filter] duration-500",
                    (mode === "still" || mode === "staging") && "brightness-[.86] saturate-50",
                  )}
                />
              </motion.div>
              {busy && <ScanLoop reduce={!!reduce} />}
              {result && result.artwork.raster_url === src && (mode === "reveal" || mode === "done") && (
                <Overlay
                  key={runId ?? result.key}
                  result={result}
                  plan={plan}
                  scale={scale}
                  animateIn={mode === "reveal" && !reduce}
                  focus={focus}
                  onFocus={onFocus}
                  onSelectArea={onSelectArea}
                  showVerified={showVerified}
                  fitW={fit.w}
                  fitH={fit.h}
                  roomX={fit.ox}
                  roomY={fit.oy}
                />
              )}
            </motion.div>
          ) : (
            <div className="absolute inset-0 grid place-items-center">
              <Spinner className="size-5 text-fg-3" />
            </div>
          )}
          {/* load the raster once to learn its pixel size (portfolio labels) */}
          {!dims && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={src}
              alt=""
              className="hidden"
              onLoad={(e) => setNatural({ src, dims: [e.currentTarget.naturalWidth, e.currentTarget.naturalHeight] })}
            />
          )}
        </>
      )}

      {/* scanning status, floating on the light table */}
      <AnimatePresence>
        {busy && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.25, ease: EASE }}
            className="pointer-events-none absolute top-3.5 left-1/2 z-10 flex h-8 -translate-x-1/2 items-center gap-2.5 rounded-full border border-accent-line bg-overlay/90 px-3.5 text-[12.5px] font-medium whitespace-nowrap text-fg shadow-overlay backdrop-blur"
            role="status"
          >
            <Spinner className="size-3.5 text-accent" />
            {statusText ?? (mode === "staging" ? "Preparing the artwork" : "Blind Verify agent is reading the artwork")}
          </motion.div>
        )}
      </AnimatePresence>

      {/* zoom state */}
      <AnimatePresence>
        {zoomed > 1.01 && view === "overlay" && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            className="absolute top-3 right-3 z-10 flex items-center gap-1 rounded-[10px] border border-line-2 bg-overlay/90 p-1 shadow-overlay backdrop-blur"
          >
            <span className="tnum mono px-2 text-[12px] text-fg-3">{zoomed.toFixed(1)}×</span>
            <button
              type="button"
              onClick={onFit}
              className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md px-2.5 text-[12.5px] font-medium text-fg-2 transition-colors hover:bg-tint/[.06] hover:text-fg"
            >
              <Minimize2 className="size-3.5" /> Fit
              <span className="text-[11px] text-fg-4">Esc</span>
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {mode === "done" && view === "overlay" && result && result.areas.some((a) => a.box) && zoomed <= 1.01 && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3, ease: EASE, delay: 0.2 }}
            className="pointer-events-none absolute bottom-3 left-1/2 z-10 flex -translate-x-1/2 items-center gap-2 rounded-full border border-line bg-overlay/85 px-3 py-1 text-[12px] whitespace-nowrap text-fg-2 shadow-overlay backdrop-blur"
          >
            <MousePointerClick className="size-3.5 text-fg-3" /> Select a pin or a comment to zoom in
          </motion.div>
        )}
      </AnimatePresence>

      {/* drop a new file anywhere on the light table */}
      {dragOver && (
        <div className="absolute inset-2 z-20 grid place-items-center rounded-lg border-2 border-dashed border-accent bg-accent-soft backdrop-blur-[2px]">
          <span className="text-[14px] font-medium text-fg">Drop to inspect this file</span>
        </div>
      )}
    </div>
  );
}

/** Looping scanner while the job runs: a cyan light bar with a soft trail, plus viewfinder corners. */
function ScanLoop({ reduce }: { reduce: boolean }) {
  return (
    <div className="pointer-events-none absolute inset-0">
      <motion.div
        className="absolute inset-0 rounded-[3px] bg-accent/[.04]"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.3 }}
      />
      {["top-[-7px] left-[-7px] border-t-2 border-l-2", "top-[-7px] right-[-7px] border-t-2 border-r-2", "bottom-[-7px] left-[-7px] border-b-2 border-l-2", "right-[-7px] bottom-[-7px] border-r-2 border-b-2"].map((c, i) => (
        <motion.span
          key={c}
          className={cn("absolute size-5 rounded-[3px] border-accent", c)}
          initial={reduce ? false : { opacity: 0, scale: 1.6 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.35, ease: EASE, delay: i * 0.04 }}
        />
      ))}
      {!reduce && (
        <div className="absolute inset-0 overflow-hidden rounded-[3px]">
          <motion.div
            className="absolute inset-x-0 h-24 -translate-y-full"
            initial={{ top: "0%" }}
            animate={{ top: ["0%", "100%"] }}
            transition={{ duration: 1.2, ease: [0.45, 0, 0.55, 1], repeat: Infinity, repeatDelay: 0.08 }}
          >
            <ScanBeam />
          </motion.div>
        </div>
      )}
    </div>
  );
}

function ScanBeam() {
  return (
    <>
      <div className="absolute inset-0 bg-linear-to-b from-transparent to-accent/25" />
      <div className="absolute inset-x-0 bottom-0 h-[2px] bg-accent-2 shadow-glow-accent" />
    </>
  );
}

const RING = {
  fail: "shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-fail)_22%,transparent)]",
  warn: "shadow-[0_0_0_4px_color-mix(in_srgb,var(--color-warn)_24%,transparent)]",
};

function Overlay({
  result,
  plan,
  scale,
  animateIn,
  focus,
  onFocus,
  onSelectArea,
  showVerified,
  fitW,
  fitH,
  roomX,
  roomY,
}: {
  result: InspectResult;
  plan: RevealPlan | null;
  scale: MotionValue<number>;
  animateIn: boolean;
  focus: Focus | null;
  onFocus: (f: Focus | null) => void;
  onSelectArea: (id: number) => void;
  showVerified: boolean;
  fitW: number;
  fitH: number;
  /** the light table left / right and above / below the fitted artwork (px) */
  roomX: number;
  roomY: number;
}) {
  const inv = useTransform(scale, (v) => 1 / v);
  const thin = useTransform(scale, (v) => 1.5 / v);
  const thick = useTransform(scale, (v) => 2.25 / v);
  const hair = useTransform(scale, (v) => 1 / v);

  const failBoxes = useMemo(() => {
    const m = new Map<string, FailBox>();
    for (const f of result.findings)
      for (const b of f.boxes) {
        const k = boxKey(b);
        const e = m.get(k);
        if (e) e.findings.push(f.n);
        else m.set(k, { box: b, area: f.area, findings: [f.n], policy: f.policy });
      }
    // larger boxes first, so small ones stay on top (hover-able)
    return [...m.values()].sort((a, b) => (b.box[2] - b.box[0]) * (b.box[3] - b.box[1]) - (a.box[2] - a.box[0]) * (a.box[3] - a.box[1]));
  }, [result]);

  // one pin per located area, OUTSIDE its union box (an outer corner, or a side when no corner is free), so it never
  // covers the mark it flags; it stays clear of the other boxes and pins and, where it can, of the verified elements
  const room: PinRoom = useMemo(
    () => ({
      left: Math.max(0, Math.min(PIN_R, roomX - 4)),
      right: Math.max(0, Math.min(PIN_R, roomX - 4)),
      top: Math.max(0, Math.min(PIN_R, roomY - 50)), // the Review / Engine proof switch floats above the artwork
      bottom: Math.max(0, Math.min(PIN_R, roomY - 42)), // the "Select a pin" hint floats below it
    }),
    [roomX, roomY],
  );
  const spots = useMemo(
    () =>
      placePins(
        result.areas,
        { fail: result.findings.flatMap((f) => f.boxes), ok: result.evidence_ok.flatMap((e) => (e.box ? [e.box] : [])) },
        fitW,
        fitH,
        room,
      ),
    [result, fitW, fitH, room],
  );

  const stateOf = (area: number, findings?: number[]) => {
    if (!focus) return "idle" as const;
    if (area !== focus.area) return "off" as const;
    if (focus.finding != null && findings && !findings.includes(focus.finding)) return "off" as const;
    return "on" as const;
  };
  const pct = (v: number) => `${v * 100}%`;

  return (
    <div className="absolute inset-0" onMouseLeave={() => onFocus(null)}>
      {/* verified elements (green), behind the findings: they flash as the sweep passes */}
      <AnimatePresence>
        {showVerified &&
          result.evidence_ok.map((e, i) =>
            e.box ? (
              <motion.div
                key={`ok-${i}`}
                className={cn("pointer-events-none absolute rounded-[2px] border-pass transition-opacity duration-300", focus && "!opacity-[.12]")}
                style={{ left: pct(e.box[0]), top: pct(e.box[1]), width: pct(e.box[2] - e.box[0]), height: pct(e.box[3] - e.box[1]), borderWidth: hair }}
                initial={animateIn ? { opacity: 0 } : { opacity: 0 }}
                animate={animateIn ? { opacity: [0, 0.95, 0.45] } : { opacity: 0.45 }}
                exit={{ opacity: 0, transition: { duration: 0.2 } }}
                transition={animateIn ? { delay: e.box[1] * SWEEP_S, duration: 0.8, times: [0, 0.25, 1] } : { duration: 0.25 }}
              />
            ) : null,
          )}
      </AnimatePresence>

      {/* failed clauses (red; company policy amber) stay behind the sweep */}
      {failBoxes.map((fb) => {
        const st = stateOf(fb.area, fb.findings);
        return (
          <motion.div
            key={boxKey(fb.box)}
            role="button"
            tabIndex={-1}
            aria-label={`Finding ${fb.findings.join(", ")}`}
            onMouseEnter={() => onFocus({ area: fb.area })}
            onClick={(e) => {
              e.stopPropagation();
              onSelectArea(fb.area);
            }}
            className={cn(
              "absolute cursor-pointer rounded-[3px] transition-[opacity,background-color,box-shadow] duration-200",
              fb.policy ? "border-warn" : "border-fail",
              st === "on" ? (fb.policy ? cn("bg-warn/15", RING.warn) : cn("bg-fail/15", RING.fail)) : fb.policy ? "bg-warn/[.07]" : "bg-fail/[.07]",
            )}
            style={{
              left: pct(fb.box[0]),
              top: pct(fb.box[1]),
              width: pct(fb.box[2] - fb.box[0]),
              height: pct(fb.box[3] - fb.box[1]),
              borderWidth: st === "on" ? thick : thin,
            }}
            initial={animateIn ? { opacity: 0, scale: 1.15 } : false}
            animate={{ opacity: st === "off" ? 0.25 : 1, scale: 1 }}
            transition={animateIn ? { delay: fb.box[1] * SWEEP_S + 0.04, duration: 0.35, ease: EASE } : { duration: 0.2 }}
          />
        );
      })}

      {/* problem-area pins: they drop onto the artwork one by one, in review order, each beside the box it flags */}
      {result.areas.map((area) => {
        const spot = spots.get(area.id);
        return spot ? (
          <Pin
            key={`pin-${area.id}`}
            area={area}
            spot={spot}
            scale={scale}
            inv={inv}
            st={stateOf(area.id)}
            at={plan?.at.get(area.id) ?? 0}
            animateIn={animateIn}
            onFocus={onFocus}
            onSelectArea={onSelectArea}
          />
        ) : null;
      })}

      {/* the final sweep */}
      {animateIn && (
        <motion.div
          className="pointer-events-none absolute inset-x-0 h-20 -translate-y-full"
          initial={{ top: "0%", opacity: 1 }}
          animate={{ top: "100%", opacity: 0 }}
          transition={{ top: { duration: SWEEP_S, ease: "linear" }, opacity: { delay: SWEEP_S, duration: 0.3 } }}
        >
          <ScanBeam />
        </motion.div>
      )}
    </div>
  );
}

/**
 * One problem-area pin. It is attached to a point of its box and pushed off it by a fixed SCREEN offset (placePins):
 * the artboard scales, the pin counter-scales and its offset shrinks in artwork units, so while zoomed it keeps its
 * size and its distance to the box, still outside it.
 */
function Pin({
  area,
  spot,
  scale,
  inv,
  st,
  at,
  animateIn,
  onFocus,
  onSelectArea,
}: {
  area: Area;
  spot: PinSpot;
  scale: MotionValue<number>;
  inv: MotionValue<number>;
  st: "idle" | "on" | "off";
  /** seconds until it lands (the reveal) */
  at: number;
  animateIn: boolean;
  onFocus: (f: Focus | null) => void;
  onSelectArea: (id: number) => void;
}) {
  const x = useTransform(scale, (v) => spot.ox / v);
  const y = useTransform(scale, (v) => spot.oy / v);
  const warn = area.policy_only;
  return (
    <motion.button
      type="button"
      onMouseEnter={() => onFocus({ area: area.id })}
      onFocus={() => onFocus({ area: area.id })}
      onClick={(e) => {
        e.stopPropagation();
        onSelectArea(area.id);
      }}
      aria-label={`Problem area ${area.letter}: ${area.name}`}
      className="group absolute z-[2] -mt-3 -ml-3 size-6 cursor-pointer rounded-full outline-none"
      style={{ left: spot.x, top: spot.y, x, y, scale: inv }}
    >
      {animateIn && (
        <motion.span
          aria-hidden
          className={cn("absolute inset-0 rounded-full border-2", warn ? "border-warn" : "border-fail")}
          initial={{ opacity: 0, scale: 1 }}
          animate={{ opacity: [0, 0.8, 0], scale: [0.9, 1.2, 2.7] }}
          transition={{ delay: at + 0.16, duration: 0.75, times: [0, 0.15, 1], ease: "easeOut" }}
        />
      )}
      <motion.span
        className={cn(
          "grid size-full place-items-center rounded-full text-[12px] font-semibold ring-2 ring-paper shadow-control transition-shadow duration-200 group-hover:scale-110 group-focus-visible:ring-accent",
          warn ? "bg-warn text-on-gold" : "bg-fail text-white",
          st === "on" && (warn ? RING.warn : RING.fail),
        )}
        initial={animateIn ? { opacity: 0, y: -30, scale: 0.4 } : false}
        animate={{ opacity: st === "off" ? 0.4 : 1, y: 0, scale: st === "on" ? 1.15 : 1 }}
        transition={
          animateIn
            ? { delay: at, type: "spring", stiffness: 560, damping: 21, mass: 0.9, opacity: { delay: at, duration: 0.12 } }
            : { type: "spring", stiffness: 500, damping: 40 }
        }
      >
        {area.letter}
      </motion.span>
    </motion.button>
  );
}
