"use client";

import { AnimatePresence, LayoutGroup, motion, useReducedMotion } from "motion/react";
import { LayoutGrid, Ruler, ScanLine, X } from "lucide-react";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { EmptyState } from "@/components/ui/empty";
import { Pill } from "@/components/ui/pill";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";
import { KIND_DOT, KIND_TONE, KIND_WORD, PACK_WORD, barcodeText, diameterOf, shortUtc, sizeText, verdictKind, type VerdictKind } from "./format";
import { Count, EASE, INTRO, INTRO_END, TRACK, tileDelay } from "./motion";
import type { Group, Portfolio, WallLabel } from "./types";

/** Fallback physical sizes (mm) if the API has no template size for a pack. */
const MM_FALLBACK: Record<string, [number, number]> = { UNIT: [100, 60], BOX: [150, 90], SHIPPER: [150, 100] };

const PING: Record<VerdictKind, string> = {
  pass: "bg-pass-2/60",
  policy: "bg-warn-2/60",
  warn: "bg-warn-2/60",
  fail: "bg-fail-2/60",
  none: "bg-fg-3/50",
  unbuilt: "bg-transparent",
};

interface Col {
  id: string;
  head: string;
  /** relative column width (mm of the widest label that sits in it) */
  fr: number;
}

interface Tray {
  id: string;
  code: string;
  name: string;
  sub: string;
  /** tooltip of the sub line (says when new versions await release) */
  subTitle?: string;
  passed: number;
  count: number;
  cols: Col[];
  /** labels per size row (top to bottom) x column */
  rows: (WallLabel | null)[][];
}

function mmOf(l: Pick<WallLabel, "size_mm" | "pack">): [number, number] {
  const s = l.size_mm;
  return s && s.length === 2 && s[0] > 0 && s[1] > 0 ? [s[0], s[1]] : (MM_FALLBACK[l.pack] ?? [150, 90]);
}

/**
 * Arrange the 45 labels into 3 trays x 5 size rows x 3 columns, drawn to scale: by market, a tray's columns are the
 * pack levels (widths in proportion to the real label widths); by pack level, the columns are the markets.
 */
function arrange(data: Portfolio, group: Group): Tray[] {
  const by = new Map(data.labels.map((l) => [`${l.sku}|${l.market}|${l.pack}`, l]));
  const pick = (sku: string, market: string, pack: string) => by.get(`${sku}|${market}|${pack}`) ?? null;
  const packW = (id: string) => data.packs.find((p) => p.id === id)?.size_mm?.[0] ?? MM_FALLBACK[id]?.[0] ?? 150;
  const maxW = Math.max(...data.packs.map((p) => packW(p.id)));
  if (group === "market") {
    return data.markets.map((m) => ({
      id: m.id,
      code: m.id,
      name: m.name,
      // the pack of the labels in force; a symbol change waiting for gate 3 is named in the tooltip and the legend
      sub: m.rep ? `${m.symbol_label} · ${m.rep}` : m.symbol_label,
      subTitle: m.pending
        ? `In force: ${m.symbol_label}${m.rep ? ` · ${m.rep}` : ""}. New ${m.pending.versions.join(", ") || "versions"} print ${m.pending.rep} (${m.pending.symbol_label}) and await release — RA + QA e-signatures.`
        : undefined,
      passed: m.passed,
      count: m.count,
      cols: data.packs.map((p) => ({ id: p.id, head: p.short, fr: packW(p.id) })),
      rows: data.sizes.map((s) => data.packs.map((p) => pick(s.sku, m.id, p.id))),
    }));
  }
  return data.packs.map((p) => {
    const mine = data.labels.filter((l) => l.pack === p.id);
    const [w, h] = p.size_mm ?? MM_FALLBACK[p.id] ?? [150, 90];
    return {
      id: p.id,
      code: PACK_WORD[p.id] ?? p.short,
      name: `${w} × ${h} mm`,
      sub: barcodeText(p.barcode),
      passed: mine.filter((l) => l.verdict === "PASS").length,
      count: mine.length,
      cols: data.markets.map((m) => ({ id: m.id, head: m.id, fr: maxW })),
      rows: data.sizes.map((s) => data.markets.map((m) => pick(s.sku, m.id, p.id))),
    };
  });
}

/** Variant ids in wall reading order (tray by tray, row by row) - prev / next in the label sheet. */
export function wallOrder(data: Portfolio, group: Group): string[] {
  return arrange(data, group).flatMap((c) => c.rows.flatMap((r) => r.flatMap((l) => (l ? [l.variant_id] : []))));
}

/* ------------------------------------------------------------------------------------------ group toggle */
function GroupToggle({ value, onChange }: { value: Group; onChange: (g: Group) => void }) {
  const opts: { v: Group; label: string }[] = [
    { v: "market", label: "Market" },
    { v: "pack", label: "Pack level" },
  ];
  return (
    <div role="radiogroup" aria-label="Group the wall by" className="inline-flex h-8 items-center gap-0.5 rounded-[9px] bg-tint/[.04] p-[3px] ring-1 ring-line">
      {opts.map((o) => {
        const on = o.v === value;
        return (
          <button
            key={o.v}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.v)}
            className={cn(
              "relative h-[26px] cursor-pointer rounded-[7px] px-2.5 text-[12.5px] font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-accent",
              on ? "text-fg" : "text-fg-3 hover:text-fg-2",
            )}
          >
            {on && (
              <motion.span
                layoutId="cockpit-group-pill"
                className="absolute inset-0 rounded-[7px] bg-raised shadow-control"
                transition={{ type: "spring", stiffness: 520, damping: 40 }}
              />
            )}
            <span className="relative">{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------------------------------ verdict dot */
/** The verdict dot of a label: pops (spring) with a one-shot ping when the label lands or is re-verified. */
// The pops animate the whole ``transform`` (not motion's x / scale shorthands) so they run as compositor animations:
// 45 tiles x (label + dot + ping) driven from JavaScript cost a style + paint pass per frame on the main thread.
function VerdictDot({
  kind,
  pop,
  go,
  delay,
  popKey,
}: {
  kind: VerdictKind;
  /** pop in (signature / a fresh verdict) instead of just being there */
  pop: boolean;
  /** the pop may start (the signature waits for its cue) */
  go: boolean;
  delay: number;
  popKey: string;
}) {
  const reduce = useReducedMotion();
  const animated = pop && !reduce;
  const show = !animated || go;
  return (
    <span className="pointer-events-none absolute -top-[4px] -right-[4px] z-[2] grid size-[10px] place-items-center" aria-hidden>
      {animated && show && kind !== "unbuilt" && (
        <motion.i
          key={`ping-${popKey}`}
          className={cn("absolute inset-0 rounded-full", PING[kind])}
          initial={{ transform: "scale(0.5)", opacity: 0.9 }}
          animate={{ transform: "scale(3.1)", opacity: 0 }}
          transition={{ delay, duration: 0.75, ease: "easeOut" }}
        />
      )}
      <motion.i
        key={`dot-${popKey}`}
        className={cn("relative size-[10px] rounded-full ring-2 ring-well", KIND_DOT[kind])}
        initial={animated ? { transform: "scale(0)" } : false}
        animate={{ transform: show ? "scale(1)" : "scale(0)" }}
        transition={{ delay, type: "spring", stiffness: 560, damping: 15 }}
      />
    </span>
  );
}

/* ------------------------------------------------------------------------------------------ one label */
const HIDDEN = { opacity: 0, transform: "translateY(12px) scale(0.9)" };
const SHOWN = { opacity: 1, transform: "translateY(0px) scale(1)" };

const Tile = memo(function Tile({
  label,
  widthPct,
  delay,
  intro,
  play,
  dim,
  running,
  freshVerdict,
  onOpen,
  onHover,
}: {
  label: WallLabel;
  /** width inside its column, in % (labels are drawn to scale) */
  widthPct: number;
  /** entrance delay of the signature cascade (s) */
  delay: number;
  /** play the entrance (first paint only) */
  intro: boolean;
  /** the signature's cue: the entrance starts (with its delay) when this turns true */
  play: boolean;
  dim: boolean;
  running: boolean;
  freshVerdict: string | undefined;
  onOpen: (vid: string) => void;
  onHover: (vid: string | null, el?: HTMLElement) => void;
}) {
  const [loaded, setLoaded] = useState(false);
  const [broken, setBroken] = useState(false);
  const [flash, setFlash] = useState(false);
  const isFresh = freshVerdict !== undefined;
  useEffect(() => {
    if (!isFresh) return;
    setFlash(true);
    const t = setTimeout(() => setFlash(false), 1100);
    return () => clearTimeout(t);
  }, [isFresh]);

  const kind: VerdictKind = isFresh
    ? verdictKind({ verdict: freshVerdict ?? null, verdict_note: label.verdict_note, latest: label.latest })
    : verdictKind(label);
  const pending = running && !isFresh;
  const [w, h] = mmOf(label);
  const name = `${label.ref} · ${label.market} · ${PACK_WORD[label.pack] ?? label.pack} label ${label.latest ?? ""}`;

  return (
    // outer: the FLIP between groupings (layout projection); inner: the entrance, as one compositor transform
    <motion.div
      layoutId={label.variant_id}
      transition={{ layout: { type: "spring", stiffness: 380, damping: 38 } }}
      className="relative mx-auto min-w-0"
      style={{ width: `${widthPct}%` }}
    >
      <motion.div
        initial={intro ? HIDDEN : false}
        animate={!intro || play ? SHOWN : HIDDEN}
        transition={{
          duration: INTRO.tile,
          ease: EASE,
          delay: intro ? delay : 0,
          opacity: { duration: INTRO.tile * 0.8, ease: EASE, delay: intro ? delay : 0 },
        }}
      >
        <button
          type="button"
          onClick={() => onOpen(label.variant_id)}
          onMouseEnter={(e) => onHover(label.variant_id, e.currentTarget)}
          onMouseLeave={() => onHover(null)}
          onFocus={(e) => onHover(label.variant_id, e.currentTarget)}
          onBlur={() => onHover(null)}
          aria-label={`${name} — ${KIND_WORD[kind]}. Open details`}
          style={{ aspectRatio: `${w} / ${h}` }}
          className={cn(
            "group/tile relative block w-full cursor-zoom-in rounded-[3px] outline-none",
            "transition-[opacity,transform,filter,box-shadow] duration-200 ease-out",
            "hover:z-10 hover:-translate-y-0.5 hover:scale-[1.07] active:scale-[1.02] focus-visible:z-10 focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-well",
            dim && "opacity-30 saturate-[.4]",
            pending && "opacity-45 saturate-50",
            flash && "z-[5] ring-2 ring-accent shadow-glow-accent",
          )}
        >
          {!loaded && !broken && <span className="skeleton absolute inset-0 rounded-[3px]" aria-hidden />}
          {broken || !label.thumb ? (
            <span className="absolute inset-0 grid place-items-center rounded-[3px] border border-dashed border-line-3 text-[10px] text-fg-3">
              {label.latest ? "no image" : "not built"}
            </span>
          ) : (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={label.thumb}
              alt=""
              loading="eager"
              decoding="async"
              draggable={false}
              onLoad={() => setLoaded(true)}
              onError={() => setBroken(true)}
              className={cn(
                "absolute inset-0 h-full w-full rounded-[2px] bg-paper object-contain shadow-artwork transition-opacity duration-300",
                loaded ? "opacity-100" : "opacity-0",
              )}
            />
          )}
          <VerdictDot
            kind={kind}
            pop={intro || isFresh}
            go={play || isFresh}
            delay={isFresh ? 0.05 : delay + INTRO.dot}
            popKey={isFresh ? `fresh-${freshVerdict}` : "base"}
          />
          {label.changed && (
            <span className="absolute -bottom-[6px] -left-[4px] z-[2] rounded-[4px] bg-accent px-[5px] text-[9.5px] leading-[15px] font-bold text-on-accent ring-2 ring-well">
              {label.latest}
            </span>
          )}
        </button>
      </motion.div>
    </motion.div>
  );
});

/* ------------------------------------------------------------------------------------------ loupe */
function Loupe({ label, rect, marketName }: { label: WallLabel; rect: DOMRect; marketName: string }) {
  const W = 400;
  const [mw, mh] = mmOf(label);
  const H = 24 + (W - 44) * (mh / mw) + 92; // well padding + image + text block
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const right = rect.right + 16 + W < vw - 8;
  const left = right ? rect.right + 16 : Math.max(8, rect.left - 16 - W);
  const top = Math.min(Math.max(rect.top + rect.height / 2 - H / 2, 64), vh - H - 12);
  const kind = verdictKind(label);
  const c = label.counts;
  return createPortal(
    <motion.div
      className="pointer-events-none fixed z-[60] rounded-xl border border-line-2 bg-overlay p-2.5 shadow-overlay"
      style={{ left, top, width: W, transformOrigin: right ? "left center" : "right center" }}
      initial={{ opacity: 0, scale: 0.96, x: right ? -6 : 6 }}
      animate={{ opacity: 1, scale: 1, x: 0 }}
      exit={{ opacity: 0, scale: 0.98, transition: { duration: 0.1 } }}
      transition={{ duration: 0.16, ease: EASE }}
      role="tooltip"
    >
      <div className="bg-dots rounded-lg bg-well px-3 py-3 ring-1 ring-line">
        {label.thumb && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={label.thumb} alt="" className="mx-auto block h-auto w-full rounded-[3px] bg-paper shadow-artwork" />
        )}
      </div>
      <div className="px-1.5 pt-2.5 pb-1">
        <div className="flex items-center justify-between gap-3">
          <span className="mono truncate text-[12.5px] font-medium text-fg">{label.variant_id}</span>
          <Pill tone={KIND_TONE[kind]} size="sm">
            {KIND_WORD[kind]}
          </Pill>
        </div>
        <div className="mt-1 text-[12.5px] text-fg-2">
          {sizeText(label.size)} · {marketName} · {PACK_WORD[label.pack] ?? label.pack} label · {mw} × {mh} mm
        </div>
        <div className="tnum mt-0.5 flex items-center justify-between gap-3 text-[12px] text-fg-3">
          <span>
            {label.latest ?? "–"}
            {c ? ` · risk ${label.risk ?? 0} · ${c.pass} checks pass · ${c.na} N/A` : ""}
          </span>
          <span>click for details</span>
        </div>
      </div>
    </motion.div>,
    document.body,
  );
}

/* ------------------------------------------------------------------------------------------ the wall */
export function PortfolioWall({
  data,
  group,
  onGroup,
  onOpen,
  running,
  fresh,
  starting,
  busyLabel,
  lastVerified,
  refusal,
  onDismissRefusal,
  onReverify,
  onPlay,
  className,
}: {
  data: Portfolio;
  group: Group;
  onGroup: (g: Group) => void;
  onOpen: (vid: string) => void;
  running: boolean;
  /** variant id -> verdict of the labels re-verified in the running / last job */
  fresh: Map<string, string>;
  starting: boolean;
  /** another engine job is writing (re-verify must wait) */
  busyLabel: string | null;
  lastVerified: string | null;
  /** why the last start was refused (409), shown in place */
  refusal: string | null;
  onDismissRefusal: () => void;
  onReverify: () => void;
  /** the signature has started (the health card counts along) */
  onPlay?: () => void;
  className?: string;
}) {
  const trays = useMemo(() => arrange(data, group), [data, group]);
  const built = data.labels.filter((l) => l.latest).length;
  const marketName = useMemo(() => new Map(data.markets.map((m) => [m.id, m.name])), [data.markets]);
  const reduce = useReducedMotion();

  // the signature plays once per visit; later re-groupings only fly (FLIP), re-verified labels re-pop their dot
  const [intro, setIntro] = useState(!reduce);
  // Cue: the cascade starts once the freshly mounted page has painted and the main thread is idle - mounting the
  // whole cockpit can block it for a few hundred ms (dev build, busy machine), which would eat the first labels.
  const [play, setPlay] = useState(!intro);
  useEffect(() => {
    if (play) return;
    let r2 = 0;
    let idle = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const go = () => setPlay(true);
    const r1 = requestAnimationFrame(() => {
      r2 = requestAnimationFrame(() => {
        if (typeof window.requestIdleCallback === "function") idle = window.requestIdleCallback(go, { timeout: 120 });
        else timer = setTimeout(go, 60);
      });
    });
    return () => {
      cancelAnimationFrame(r1);
      cancelAnimationFrame(r2);
      if (idle) window.cancelIdleCallback(idle);
      if (timer) clearTimeout(timer);
    };
  }, [play]);
  useEffect(() => {
    if (play) onPlay?.();
  }, [play, onPlay]);
  useEffect(() => {
    if (!intro || !play) return;
    const t = setTimeout(() => setIntro(false), (INTRO_END + 0.6) * 1000);
    return () => clearTimeout(t);
  }, [intro, play]);

  // hover loupe: short delay on first hover, instant while moving across the wall
  const [hover, setHover] = useState<{ vid: string; rect: DOMRect } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const warm = useRef(false);
  const onHover = useCallback((vid: string | null, el?: HTMLElement) => {
    if (timer.current) clearTimeout(timer.current);
    if (!vid || !el) {
      setHover(null);
      timer.current = setTimeout(() => (warm.current = false), 280);
      return;
    }
    const show = () => {
      setHover({ vid, rect: el.getBoundingClientRect() });
      warm.current = true;
    };
    if (warm.current) show();
    else timer.current = setTimeout(show, 110);
  }, []);
  useEffect(() => {
    const close = () => setHover(null);
    const scroller = document.getElementById("studio-scroll");
    scroller?.addEventListener("scroll", close, { passive: true });
    return () => scroller?.removeEventListener("scroll", close);
  }, []);
  const hovered = hover ? data.labels.find((l) => l.variant_id === hover.vid) : undefined;

  const kinds = new Set(data.labels.map((l) => verdictKind(l)));
  const legend = (["pass", "policy", "warn", "fail", "unbuilt"] as VerdictKind[]).filter((k) => k === "pass" || k === "fail" || kinds.has(k));
  const LEGEND_WORD: Partial<Record<VerdictKind, string>> = { pass: "PASS · no defect found" };

  return (
    <section className={cn("card-lit relative flex h-full min-w-0 flex-col", className)} aria-label="Portfolio wall">
      <header className="@container flex items-start justify-between gap-4 px-5 pt-4">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-accent-2 ring-1 ring-line [&_svg]:size-4">
            <LayoutGrid />
          </span>
          <div className="min-w-0">
            <h2 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">Portfolio wall</h2>
            <p className="mt-0.5 truncate text-[13px] leading-snug text-fg-3">
              <span className="tnum">{data.labels.length}</span>
              <span className="hidden @min-[720px]:inline"> label variants</span>
              <span className="@min-[720px]:hidden"> labels</span> · {data.sizes.length} sizes × {data.markets.length} markets ×{" "}
              {data.packs.length}
              <span className="hidden @min-[720px]:inline"> pack levels</span>
              <span className="@min-[720px]:hidden"> packs</span>
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <GroupToggle value={group} onChange={onGroup} />
          <Button
            size="sm"
            variant="secondary"
            icon={<ScanLine className="size-3.5 text-accent-2" />}
            loading={starting || running}
            disabled={!!busyLabel || built === 0}
            onClick={onReverify}
            title={busyLabel ? `Wait for “${busyLabel}” to finish` : "The blind Verify agent re-checks the latest version of every label"}
          >
            {running ? (
              <span className="tnum">
                Verifying {fresh.size}/{built}
              </span>
            ) : (
              "Re-verify all"
            )}
          </Button>
        </div>
      </header>

      <AnimatePresence initial={false}>
        {refusal && (
          <motion.div
            key="refusal"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25, ease: EASE }}
            className="overflow-hidden px-4"
          >
            <Callout
              tone="warn"
              title="Re-verification refused"
              className="mt-3 py-2.5"
              action={
                <Button size="xs" variant="ghost" aria-label="Dismiss" icon={<X className="size-3.5" />} onClick={onDismissRefusal} />
              }
            >
              {refusal}
            </Callout>
          </motion.div>
        )}
      </AnimatePresence>

      {/* the light table */}
      <div className="relative mx-4 mt-3.5 flex flex-1 flex-col justify-center overflow-hidden rounded-xl bg-well ring-1 ring-line">
        <div className="bg-dots mask-radial pointer-events-none absolute inset-0" aria-hidden />
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(70%_60%_at_50%_38%,color-mix(in_srgb,var(--color-accent)_7%,transparent),transparent_72%)] light:hidden"
          aria-hidden
        />
        {built === 0 ? (
          <EmptyState icon={<LayoutGrid />} title="No compiled labels yet" className="relative min-h-[300px]">
            The portfolio is being rebuilt (demo reset) or has not been compiled yet. The wall fills itself as soon as the Design agent
            writes the first label.
          </EmptyState>
        ) : (
          <LayoutGroup id="cockpit-wall">
            <div
              className="relative grid gap-x-[18px] px-4 pt-3 pb-3.5"
              style={{ gridTemplateColumns: `26px repeat(${trays.length}, minmax(0, 1fr))` }}
            >
              {/* trays behind each group (span every row) */}
              {trays.map((t, ti) => (
                <motion.div
                  key={`tray-${ti}`}
                  aria-hidden
                  className="-mx-2 -mt-1.5 -mb-1.5 rounded-[10px] bg-tint/[.025] ring-1 ring-tint/[.06]"
                  style={{ gridColumn: ti + 2, gridRow: `1 / span ${2 + data.sizes.length}` }}
                  initial={intro ? { opacity: 0 } : false}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.4, delay: intro ? ti * 0.08 : 0 }}
                />
              ))}

              {/* tray headers */}
              <div style={{ gridColumn: 1, gridRow: 1 }} />
              {trays.map((t, ti) => (
                <div key={`h-${t.id}`} className="@container relative min-w-0 pb-1.5" style={{ gridColumn: ti + 2, gridRow: 1 }} title={`${t.code} · ${t.name}`}>
                  <div className="flex items-baseline justify-between gap-2">
                    <div className="flex min-w-0 items-baseline gap-2">
                      <span className="text-[13.5px] font-semibold tracking-[-0.01em] text-fg">{t.code}</span>
                      <span className="hidden truncate text-[12px] text-fg-3 @min-[200px]:inline">{t.name}</span>
                    </div>
                    <span className={cn("tnum shrink-0 text-[11.5px] font-medium", t.passed === t.count ? "text-pass-2" : "text-warn-2")}>
                      {intro && group === "market" ? (
                        <Count
                          value={t.passed}
                          immediate
                          start={play}
                          ease={TRACK}
                          delay={tileDelay(ti, 0, 0) + INTRO.dot}
                          duration={6 * INTRO.wave + 0.16}
                        />
                      ) : (
                        t.passed
                      )}
                      /{t.count} PASS
                    </span>
                  </div>
                  <div className="mono mt-0.5 truncate text-[11px] text-fg-3" title={t.subTitle ?? t.sub}>
                    {t.sub}
                  </div>
                </div>
              ))}

              {/* column heads */}
              <div style={{ gridColumn: 1, gridRow: 2 }} />
              {trays.map((t, ti) => (
                <div
                  key={`ch-${t.id}`}
                  className="relative grid gap-2 pb-1"
                  style={{ gridColumn: ti + 2, gridRow: 2, gridTemplateColumns: t.cols.map((c) => `${c.fr}fr`).join(" ") }}
                >
                  {t.cols.map((c) => (
                    <span key={c.id} className="truncate text-center text-[10.5px] font-medium tracking-[.06em] text-fg-3 uppercase">
                      {c.head}
                    </span>
                  ))}
                </div>
              ))}

              {/* size rows */}
              {data.sizes.map((s, ri) => (
                <div key={`ax-${s.sku}`} className="contents">
                  <div
                    className="mono flex items-center justify-end pr-0.5 text-[11px] text-fg-3"
                    style={{ gridColumn: 1, gridRow: ri + 3 }}
                    title={`${s.ref} · ${s.description}`}
                  >
                    <span className="font-sans">Ø</span>
                    {diameterOf(`${s.diameter_mm} x ${s.length_mm} mm`)}
                  </div>
                  {trays.map((t, ti) => (
                    <div
                      key={`r-${t.id}-${ri}`}
                      className={cn("relative grid items-center gap-2", ri < data.sizes.length - 1 && "mb-[7px]")}
                      style={{ gridColumn: ti + 2, gridRow: ri + 3, gridTemplateColumns: t.cols.map((c) => `${c.fr}fr`).join(" ") }}
                    >
                      {t.rows[ri].map((l, k) =>
                        l ? (
                          <Tile
                            key={l.variant_id}
                            label={l}
                            widthPct={Math.min(100, (100 * mmOf(l)[0]) / t.cols[k].fr)}
                            delay={tileDelay(ti, ri, k)}
                            intro={intro}
                            play={play}
                            dim={!!hover && hover.vid !== l.variant_id}
                            running={running}
                            freshVerdict={fresh.get(l.variant_id)}
                            onOpen={onOpen}
                            onHover={onHover}
                          />
                        ) : (
                          <span key={`empty-${k}`} className="aspect-[5/3] rounded-[3px] border border-dashed border-line-2" />
                        ),
                      )}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </LayoutGroup>
        )}

        {/* blind re-verification: a scan line sweeps the table while the Verify agent works */}
        <AnimatePresence>
          {running && (
            <motion.div
              key="sweep"
              className="pointer-events-none absolute inset-0 overflow-hidden"
              aria-hidden
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.3 }}
            >
              <div className="relative h-full w-full animate-scan bg-linear-to-b from-transparent from-55% via-accent/[.05] to-accent/[.16]">
                <span className="absolute inset-x-0 bottom-0 h-px bg-accent shadow-glow-accent" />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <footer className="mt-auto flex flex-wrap items-center justify-between gap-x-5 gap-y-2 px-5 pt-3 pb-3.5 text-[12.5px]">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
          {legend.map((k) => (
            <span key={k} className="inline-flex items-center gap-1.5 text-fg-2">
              <i className={cn("size-2 rounded-full", KIND_DOT[k])} />
              {LEGEND_WORD[k] ?? KIND_WORD[k]}
            </span>
          ))}
          {data.labels.some((l) => l.changed) && (
            <span className="inline-flex items-center gap-1.5 text-fg-2">
              <span className="rounded-[3px] bg-accent px-1 text-[9.5px] leading-[14px] font-bold text-on-accent">v2</span>
              {data.markets.some((m) => m.pending) ? "new version, awaiting release" : "new version after a change"}
            </span>
          )}
          <span className="inline-flex items-center gap-1.5 text-fg-3" title="Unit 100 × 60 mm · box 150 × 90 mm · shipper 150 × 100 mm">
            <Ruler className="size-3.5" />
            drawn to scale
          </span>
        </div>
        <div className="flex items-center gap-2 text-fg-3" aria-live="polite">
          {running ? (
            <>
              <Spinner className="size-3.5 text-accent" />
              <span className="tnum text-fg-2">
                Verify agent (blind) · {fresh.size ? `${fresh.size} / ${built} re-verified` : "starting the verifier pool"}
              </span>
            </>
          ) : busyLabel ? (
            <>
              <Spinner className="size-3.5 text-fg-3" />
              <span>Engine busy: {busyLabel}</span>
            </>
          ) : (
            <span>
              Last verified <span className="text-fg-2">{shortUtc(lastVerified)}</span>
            </span>
          )}
        </div>
      </footer>

      <AnimatePresence>
        {hovered && hover && <Loupe key="loupe" label={hovered} rect={hover.rect} marketName={marketName.get(hovered.market) ?? hovered.market} />}
      </AnimatePresence>
    </section>
  );
}
