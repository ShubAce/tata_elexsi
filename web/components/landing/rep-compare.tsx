"use client";

import { animate, useInView, type AnimationPlaybackControls } from "motion/react";
import { ArrowRight, ChevronsLeftRight, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

const useIsoLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;

/**
 * Geometry measured on the real artefacts (1772 x 1063 px; v1 and v2 differ only in the "C" -> "U" of the symbol at
 * x 4.63-5.81 %, y 82.9-85.3 % and in the revision line at x 78 %). Percentages, so they hold at any rendered size.
 */
const SYMBOL_LEFT = 4.63; // first changed column: the symbol reads EU REP when the handle is left of it
const SYMBOL_RIGHT = 5.81; // last changed column: it reads EC REP when the handle is right of it
const REST = 1.6; // the sweep lands here: just left of the symbol box (2.7 %), the whole label shows v2
const RING = { left: "2.05%", top: "79.9%", width: "10.05%", height: "8.3%" }; // around the symbol box
/** loupe window: x 1.57-12.57 %, y 79.6-88.6 % of the label (aspect 195 : 95) */
const LOUPE = { backgroundSize: "909.1% auto", backgroundPosition: "1.77% 87.44%" };

/** full-resolution artefact (the original PNG is sharper and smaller than the ?w= re-encode) */
const fullRes = (u: string) => u.replace(/([?&])w=\d+&?/, "$1").replace(/[?&]$/, "");

/**
 * The landing's signature: a real EU box label, v1 (EC REP) on the left of the handle, v2 (EU REP) on the right.
 * When it scrolls into view the handle sweeps from right to left and lands just left of the symbol, so the label reads
 * EU REP inside a gold focus ring, and the magnified pair below shows the one symbol that changed.
 * Drag, click or use the keyboard (arrows, Page Up/Down, Home/End) on the handle; "Replay" runs the sweep again.
 * Reduced motion: no sweep, the result is shown at once.
 */
export function RepCompare({ before, after, product }: { before: string; after: string; product: string }) {
  const v1 = fullRes(before);
  const v2 = fullRes(after);
  const [pos, setPos] = useState(100);
  const [ping, setPing] = useState(0);
  const [failed, setFailed] = useState(false);
  const [run, setRun] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef(false);
  const ctl = useRef<AnimationPlaybackControls | null>(null);
  const inView = useInView(box, { once: true, margin: "-140px" });
  const showsEU = pos < SYMBOL_LEFT;
  const showsEC = pos > SYMBOL_RIGHT;

  // reduced motion: show the result before the first paint (server HTML starts at v1, no hydration mismatch)
  useIsoLayoutEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) setPos(REST);
  }, []);

  const stop = useCallback(() => {
    ctl.current?.stop();
    ctl.current = null;
  }, []);

  useEffect(() => {
    if (!inView || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const c = animate(100, REST, {
      duration: 2.8,
      ease: [0.6, 0, 0.3, 1],
      delay: run ? 0.2 : 0.7,
      onUpdate: setPos,
    });
    ctl.current = c;
    return () => c.stop();
  }, [inView, run]);

  // the focus ring pings once each time the symbol flips to EU REP
  const wasEU = useRef(false);
  useEffect(() => {
    if (showsEU && !wasEU.current) setPing((p) => p + 1);
    wasEU.current = showsEU;
  }, [showsEU]);

  const move = useCallback((clientX: number) => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)));
  }, []);

  const key = (e: React.KeyboardEvent) => {
    const s = e.shiftKey ? 10 : 2;
    const to: Record<string, number> = { ArrowLeft: pos - s, ArrowDown: pos - s, ArrowRight: pos + s, ArrowUp: pos + s, PageDown: pos - 10, PageUp: pos + 10, Home: 0, End: 100 };
    if (!(e.key in to)) return;
    e.preventDefault();
    stop();
    setPos(Math.min(100, Math.max(0, to[e.key])));
  };

  return (
    <div>
      <div className="rounded-[16px] bg-well bg-dots px-4 pt-3 pb-4 ring-1 ring-line">
        <div className="mb-2.5 flex items-center justify-between gap-3 text-[12px] font-medium">
          <span className={cn("flex items-center gap-2 transition-colors duration-300", showsEC ? "text-fg-2" : "text-fg-3")}>
            <i className="size-1.5 rounded-full bg-fg-3" />
            v1 · EC REP<span className="text-fg-3 max-sm:hidden"> · EN ISO 15223‑1:2021</span>
          </span>
          <span className={cn("flex items-center gap-2 transition-colors duration-300", showsEU ? "text-fg" : "text-fg-2")}>
            v2 · EU REP<span className="text-fg-3 max-sm:hidden"> · 2021/A1:2025</span>
            <i className="size-1.5 rounded-full bg-accent" />
          </span>
        </div>

        {failed ? (
          <div className="grid aspect-[1772/1063] place-items-center rounded-[4px] bg-paper/80 px-6 text-center text-[12.5px] text-midnight-900/70">
            Label preview unavailable: the engine file server is offline.
          </div>
        ) : (
          <div
            ref={box}
            className="relative aspect-[1772/1063] cursor-ew-resize touch-pan-y overflow-hidden rounded-[4px] bg-paper shadow-artwork select-none"
            onPointerDown={(e) => {
              drag.current = true;
              stop();
              (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
              move(e.clientX);
            }}
            onPointerMove={(e) => drag.current && move(e.clientX)}
            onPointerUp={() => (drag.current = false)}
            onPointerCancel={() => (drag.current = false)}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={v2}
              alt={`${product}, v2: EU REP symbol`}
              draggable={false}
              loading="lazy"
              decoding="async"
              onError={() => setFailed(true)}
              className="absolute inset-0 size-full"
            />
            <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={v1}
                alt={`${product}, v1: EC REP symbol`}
                draggable={false}
                loading="lazy"
                decoding="async"
                onError={() => setFailed(true)}
                className="absolute inset-0 size-full"
              />
            </div>

            {/* gold focus ring on the one symbol that changes (solid when it reads EU REP) */}
            <div className="pointer-events-none absolute" style={RING}>
              <div
                className={cn(
                  "absolute inset-0 rounded-[5px] transition-[box-shadow,opacity] duration-300",
                  showsEU
                    ? "shadow-[0_0_0_2px_var(--color-gold),0_0_0_6px_color-mix(in_srgb,var(--color-gold)_22%,transparent)]"
                    : "shadow-[0_0_0_1.5px_color-mix(in_srgb,var(--color-midnight-900)_45%,transparent)]",
                )}
              />
              {ping > 0 && (
                <div key={ping} className="absolute inset-0 animate-[lt-ping_1s_cubic-bezier(.22,1,.36,1)_both] rounded-[5px] shadow-[0_0_0_2px_var(--color-gold)]" />
              )}
            </div>

            {/* handle: hairline at the split + a knob that never leaves the frame */}
            <div
              className="pointer-events-none absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-midnight-900)_30%,transparent),0_0_16px_color-mix(in_srgb,var(--color-midnight-950)_40%,transparent)]"
              style={{ left: `${pos}%` }}
            />
            <div
              role="slider"
              tabIndex={0}
              aria-label="Compare label v1 (EC REP) with v2 (EU REP)"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(pos)}
              aria-valuetext={showsEU ? `${Math.round(pos)} %: the symbol reads EU REP (v2)` : showsEC ? `${Math.round(pos)} %: the symbol reads EC REP (v1)` : `${Math.round(pos)} %`}
              onKeyDown={key}
              onFocus={stop}
              className="absolute top-1/2 grid size-9 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize place-items-center rounded-full bg-white text-midnight-900 shadow-[0_4px_16px_color-mix(in_srgb,var(--color-midnight-950)_45%,transparent)] ring-1 ring-midnight-900/15 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-midnight-900"
              style={{ left: `clamp(18px, ${pos}%, calc(100% - 18px))` }}
            >
              <ChevronsLeftRight className="size-4" />
            </div>
          </div>
        )}

        {/* the one symbol that changed, magnified from the same two artefacts */}
        {!failed && (
          <div className="mt-4 flex items-center gap-3 max-sm:flex-wrap">
            <div role="img" aria-label="Magnified: the EC REP symbol of v1 becomes EU REP in v2" className="flex items-center gap-2.5">
              <Loupe src={v1} tag="v1" name="EC REP" />
              <ArrowRight className="size-4 shrink-0 text-fg-3" aria-hidden />
              <Loupe src={v2} tag="v2" name="EU REP" hot={showsEU} />
            </div>
            <p className="min-w-0 flex-1 text-[12.5px] leading-snug text-fg-3 max-sm:basis-full">
              <span className="font-medium text-fg-2">ISO 15223‑1 symbol 5.1.2</span>, magnified. The redline finds exactly two changes per
              label: this symbol and the revision line.
            </p>
          </div>
        )}
      </div>
      <div className="mt-3 flex items-center justify-between gap-4 px-1">
        <p className="text-[12.5px] leading-snug text-fg-3">
          Real engine output: {product} (synthetic product). Drag the handle to compare.
        </p>
        {/* hidden by CSS (not by a client-only branch) under reduced motion, so server and client HTML match */}
        {!failed && (
          <button
            type="button"
            onClick={() => {
              stop();
              setPos(100);
              setRun((r) => r + 1);
            }}
            className="group inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-2.5 text-[12.5px] font-medium text-fg-2 transition-colors hover:bg-tint/[.05] hover:text-fg motion-reduce:hidden"
          >
            <RotateCcw className="size-3.5 transition-transform duration-300 group-hover:-rotate-90" /> Replay
          </button>
        )}
      </div>
    </div>
  );
}

function Loupe({ src, tag, name, hot = false }: { src: string; tag: string; name: string; hot?: boolean }) {
  return (
    <figure className="w-[clamp(120px,16vw,176px)] shrink-0">
      <div
        className={cn(
          "aspect-[195/95] rounded-md bg-paper bg-no-repeat transition-[box-shadow] duration-500",
          hot
            ? "shadow-[0_0_0_2px_var(--color-gold),0_0_0_6px_color-mix(in_srgb,var(--color-gold)_18%,transparent)]"
            : "shadow-[0_0_0_1px_var(--color-line-3)]",
        )}
        style={{ ...LOUPE, backgroundImage: `url(${src})` }}
      />
      <figcaption className="mt-1.5 flex items-center justify-between text-[11.5px]">
        <span className="text-fg-3">{tag}</span>
        <span className={cn("mono font-medium", hot ? "text-gold-2" : "text-fg-2")}>{name}</span>
      </figcaption>
    </figure>
  );
}
