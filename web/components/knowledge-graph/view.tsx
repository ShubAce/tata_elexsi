"use client";

import { ChevronRight, Info, LinkHorizontal, RefreshCw, RotateCcw, Waypoints, X } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { useShell } from "@/components/shell/studio-context";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { CountUp } from "@/components/ui/count-up";
import { EmptyState } from "@/components/ui/empty";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { Switch } from "@/components/ui/switch";
import { ApiError, useApi } from "@/lib/api";
import { BomFacts, BomSkeleton, GraphStats, LabelBom } from "./bom";
import { GraphCanvas } from "./graph-canvas";
import { Inspector } from "./inspector";
import { kindOf, type Kind } from "./kinds";
import { ElementPicker, Legend, VariantPicker } from "./pickers";
import type { BomResponse, GraphResponse, Market, Overview } from "./types";

/**
 * The graph stage fills the first screen under the header (measured, so a wrapping header never pushes it below the
 * fold): at least STAGE_MIN, at most STAGE_MAX px, STAGE_GAP px above the fold. CSS fallback before the first measure.
 */
const STAGE_MIN = 460;
const STAGE_MAX = 660;
const STAGE_GAP = 18;
const STAGE_FALLBACK = `clamp(${STAGE_MIN}px, calc(100dvh - 268px), ${STAGE_MAX}px)`;

function qs(p: Record<string, string | null | undefined>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) if (v != null && v !== "") u.set(k, v);
  const s = u.toString();
  return s ? `?${s}` : "";
}

/** Height that lets the stage end just above the fold of the studio scroller. */
function useStageHeight(ref: React.RefObject<HTMLElement | null>, key: string): number | null {
  const [h, setH] = useState<number | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const sc = document.getElementById("studio-scroll");
    const measure = () => {
      const r = el.getBoundingClientRect();
      const s = sc?.getBoundingClientRect();
      const top = sc && s ? r.top - s.top + sc.scrollTop : r.top + window.scrollY;
      const view = sc ? sc.clientHeight : window.innerHeight;
      setH(Math.round(Math.min(STAGE_MAX, Math.max(STAGE_MIN, view - top - STAGE_GAP))));
    };
    measure();
    const ro = new ResizeObserver(measure);
    if (sc) ro.observe(sc);
    const header = document.querySelector('[data-slot="page-header"]');
    if (header) ro.observe(header);
    document.fonts?.ready.then(measure).catch(() => {});
    return () => ro.disconnect();
  }, [ref, key]);
  return h;
}

/* ------------------------------------------------------------------------------------------------ states */
function StageSkeleton() {
  const ghost = (n: number, extra?: React.ReactNode) => (
    <div className="space-y-2.5">
      <Skeleton className="h-2.5 w-20" />
      {Array.from({ length: n }).map((_, i) => (
        <Skeleton key={i} className="h-[58px] w-[172px] rounded-[12px]" />
      ))}
      {extra}
    </div>
  );
  return (
    <div className="card-lit @container overflow-hidden" aria-busy="true" aria-label="Loading the knowledge graph">
      <div className="flex flex-col @min-[900px]:flex-row">
        <div className="relative flex h-[var(--kg-h)] min-w-0 flex-none flex-col @min-[900px]:flex-1">
          <div className="flex h-[56px] shrink-0 items-center gap-2.5 border-b border-line px-3">
            <Skeleton className="h-9 w-[290px] max-w-[40%] rounded-[10px]" />
            <Skeleton className="h-9 w-[180px] max-w-[30%] rounded-[10px]" />
          </div>
          <div className="relative min-h-0 flex-1 overflow-hidden">
            <div aria-hidden className="bg-dots mask-radial absolute inset-0" />
            <div className="absolute inset-0 flex items-center justify-center gap-10 opacity-80">
              {ghost(3)}
              <Skeleton className="h-[164px] w-[210px] rounded-[14px]" />
              {ghost(1, <Skeleton className="mt-5 h-[180px] w-[196px] rounded-[12px]" />)}
              {ghost(2)}
            </div>
          </div>
        </div>
        <div className="space-y-3 border-t border-line p-5 @min-[900px]:w-[280px] @min-[900px]:shrink-0 @min-[900px]:border-t-0 @min-[900px]:border-l @min-[1180px]:w-[304px]">
          <Skeleton className="h-3 w-40" />
          <Skeleton className="h-5 w-56 max-w-full" />
          <Skeleton className="mt-4 h-[104px] w-full rounded-[10px]" />
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-11 w-full" />
          ))}
        </div>
      </div>
    </div>
  );
}

/** An API message as a sentence: capital first letter, closing full stop. */
function sentence(msg: string) {
  const t = msg.trim();
  return t.charAt(0).toUpperCase() + t.slice(1) + (/[.!?]$/.test(t) ? "" : ".");
}

function LoadError({ what, error, onRetry }: { what: string; error: unknown; onRetry: () => void }) {
  return (
    <Callout
      tone="fail"
      title={`The ${what} could not be loaded`}
      action={
        <Button size="sm" variant="secondary" icon={<RefreshCw />} onClick={onRetry}>
          Retry
        </Button>
      }
    >
      {sentence(error instanceof Error && error.message ? error.message : "The LabelTwin API did not answer")} Check that the API is running, then retry.
    </Callout>
  );
}

/* ------------------------------------------------------------------------------------------------ view */
export function KnowledgeGraphView() {
  const params = useSearchParams();
  const reduced = !!useReducedMotion();
  const { state, setResetOpen } = useShell();

  // what the user asked for (deep link or pickers); the API resolves it and says so when it had to fall back
  const [variant, setVariant] = useState<string | null>(() => params.get("variant"));
  const [element, setElement] = useState<string | null>(() => params.get("element"));
  const [versions, setVersions] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<Kind>>(() => new Set());
  const [dismissed, setDismissed] = useState<string | null>(null);

  const ov = useApi<Overview>("/api/knowledge-graph/overview");
  const g = useApi<GraphResponse>(`/api/knowledge-graph/graph${qs({ variant, element, versions: versions ? null : "false" })}`);
  const data = g.data;
  const bom = useApi<BomResponse>(data ? `/api/knowledge-graph/bom${qs({ variant: data.variant })}` : null);

  // engine state changed elsewhere (a change implemented, a reset): re-read everything
  const sig = state?.sig;
  const lastSig = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!sig) return;
    if (lastSig.current && lastSig.current !== sig) {
      void ov.mutate();
      void g.mutate();
      void bom.mutate();
    }
    lastSig.current = sig;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sig]);

  // the address bar always names the trace on screen (shareable deep link)
  useEffect(() => {
    if (!data) return;
    const u = new URL(window.location.href);
    if (u.searchParams.get("variant") === data.variant && u.searchParams.get("element") === data.element) return;
    u.searchParams.set("variant", data.variant);
    u.searchParams.set("element", data.element);
    window.history.replaceState(null, "", `${u.pathname}?${u.searchParams.toString()}`);
  }, [data?.variant, data?.element, data]);

  // a new focus element starts with its own answer in the inspector
  const focusId = data?.focus;
  useEffect(() => setSelected(null), [focusId]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const selectedId = data ? (selected && data.nodes.some((n) => n.id === selected) ? selected : data.focus) : "";
  const select = useCallback((id: string) => setSelected(id), []);

  const toggleKind = (k: Kind) => {
    setHidden((h) => {
      const next = new Set(h);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });
    const sel = data?.nodes.find((n) => n.id === selected);
    if (sel && kindOf(sel) === k) setSelected(null);
  };

  const pickVariant = (vid: string) => {
    // keep the element: the API shows it when the new label has it, otherwise falls back and says so
    setVariant(vid);
    setSelected(null);
  };
  const pickElement = (el: string) => {
    if (data) setVariant(data.variant);
    setElement(el);
    setSelected(null);
  };
  const traceFromBom = (el: string) => {
    pickElement(el);
    document.getElementById("studio-scroll")?.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
  };

  const totals = useMemo(() => {
    const t: Record<Market, number> = { US: 0, EU: 0, JP: 0 };
    for (const v of ov.data?.variants ?? []) t[v.market] = (t[v.market] ?? 0) + 1;
    return t;
  }, [ov.data]);

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      toast.success("Link copied", { description: data ? `Opens ${data.element} on ${data.variant}.` : undefined });
    } catch {
      toast.error("Could not copy the link", { description: "The browser blocked clipboard access." });
    }
  };

  const empty = g.error instanceof ApiError && g.error.status === 404 && !!(g.error.detail as { empty?: boolean } | null)?.empty;
  const notice = data?.notice && data.notice !== dismissed ? data.notice : null;
  const bomHere = bom.data && data && bom.data.variant_id === data.variant ? bom.data : undefined;
  // while another label's BOM loads, keep the previous table on screen (no layout jump)
  const bomShown = bomHere ?? bom.data;
  const approvals = data ? data.nodes.filter((n) => n.type === "Approval") : [];
  const busy = !!data && g.isValidating;

  const stageRef = useRef<HTMLDivElement>(null);
  const stageH = useStageHeight(stageRef, `${!!ov.data}|${!!data}|${empty}`);
  const stageVars = { "--kg-h": stageH ? `${stageH}px` : STAGE_FALLBACK } as React.CSSProperties;

  return (
    <>
      <PageHeader
        eyebrow="Portfolio"
        title="Knowledge graph"
        description="Pick any element of any label and see why it is there: requirement, data, artwork, signatures."
        actions={
          <>
            <SyntheticChip />
            {ov.data && (
              <Pill tone="neutral" icon={<Waypoints className="text-accent-2" />} title="The whole knowledge graph behind the 45 labels">
                <CountUp value={ov.data.stats.nodes} /> nodes · <CountUp value={ov.data.stats.edges} /> edges
              </Pill>
            )}
            <Button size="sm" variant="outline" icon={<LinkHorizontal />} onClick={copyLink} disabled={!data}>
              Copy link
            </Button>
          </>
        }
      />

      <div ref={stageRef} style={stageVars}>
        {empty ? (
          <div className="card">
            <EmptyState
              icon={<Waypoints />}
              title="No compiled labels yet"
              action={
                <Button variant="secondary" size="sm" icon={<RotateCcw />} onClick={() => setResetOpen(true)}>
                  Open Reset demo…
                </Button>
              }
            >
              The graph is built from the Label-BOMs of compiled labels. Rebuild the 45 demo labels with Reset demo, then come back.
            </EmptyState>
          </div>
        ) : g.error && !data ? (
          <LoadError what="knowledge graph" error={g.error} onRetry={() => void g.mutate()} />
        ) : !data ? (
          <StageSkeleton />
        ) : (
          <section
            className="card-lit @container relative overflow-hidden"
            aria-label={`Why ${data.element} is on ${data.variant} ${data.version}`}
          >
            <div className="flex flex-col @min-[900px]:flex-row">
              <div className="relative flex h-[var(--kg-h)] min-w-0 flex-none flex-col @min-[900px]:flex-1">
                <div className="relative z-10 flex h-[56px] shrink-0 items-center gap-1.5 border-b border-line px-3">
                  <VariantPicker variants={ov.data?.variants ?? []} value={data.variant} onChange={pickVariant} />
                  <ChevronRight className="size-4 shrink-0 text-fg-4" aria-hidden />
                  <ElementPicker elements={bomHere?.elements ?? []} value={data.element} onChange={pickElement} />
                  <div className="ml-auto flex shrink-0 items-center pl-3">
                    <Switch
                      checked={versions}
                      onCheckedChange={setVersions}
                      label={<span className="text-[12.5px] whitespace-nowrap">Other symbol versions</span>}
                    />
                  </div>
                </div>
                <div className="relative min-h-0 flex-1">
                  <GraphCanvas
                    data={data}
                    hidden={hidden}
                    selectedId={selectedId}
                    onSelect={select}
                    reduced={reduced}
                    busy={busy}
                    insetTop={notice ? 52 : 0}
                    legend={<Legend counts={data.counts} hidden={hidden} onToggle={toggleKind} />}
                  />
                  <AnimatePresence>
                    {notice && (
                      <motion.div
                        key={notice}
                        initial={{ opacity: 0, y: -10 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -10 }}
                        transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
                        className="pointer-events-none absolute inset-x-0 top-3 z-10 flex justify-center px-4"
                      >
                        <div
                          role="status"
                          className="pointer-events-auto flex max-w-[620px] items-center gap-2.5 rounded-[10px] border border-accent-line bg-overlay/90 py-1.5 pr-1.5 pl-3 text-[12.5px] text-fg-2 shadow-overlay backdrop-blur"
                        >
                          <Info className="size-4 shrink-0 text-accent-2" />
                          <span className="min-w-0">{notice}</span>
                          <button
                            type="button"
                            aria-label="Dismiss"
                            onClick={() => setDismissed(notice)}
                            className="grid size-6 shrink-0 cursor-pointer place-items-center rounded-md text-fg-3 transition-[color,background-color,transform] hover:bg-tint/[.06] hover:text-fg active:scale-90"
                          >
                            <X className="size-3.5" />
                          </button>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              </div>
              <Inspector
                data={data}
                selectedId={selectedId}
                onSelect={select}
                totals={totals}
                className="border-t border-line bg-card/70 @min-[900px]:h-[var(--kg-h)] @min-[900px]:w-[280px] @min-[900px]:shrink-0 @min-[900px]:border-t-0 @min-[900px]:border-l @min-[1180px]:w-[304px]"
              />
            </div>
          </section>
        )}
      </div>

      {/* nothing below a failed graph: the BOM is fetched for the graph's variant, a skeleton there would wait forever */}
      {!empty && !(g.error && !data) && (
        <div className="@container mt-6">
          {bom.error && !bom.data ? (
            <LoadError what="Label-BOM" error={bom.error} onRetry={() => void bom.mutate()} />
          ) : !bomShown || !data ? (
            <BomSkeleton />
          ) : (
            <div className="space-y-4">
              <Stagger inView step={0.08} className="grid grid-cols-12 items-stretch gap-4">
                {/* the BOM table takes the height of the facts card next to it and scrolls inside (no dead space) */}
                <StaggerItem className="relative col-span-12 h-[640px] @min-[1100px]:col-span-8 @min-[1100px]:h-auto @min-[1100px]:min-h-[560px]">
                  <LabelBom className="h-full @min-[1100px]:absolute @min-[1100px]:inset-0" bom={bomShown} focus={data.element} onFocus={traceFromBom} />
                </StaggerItem>
                <StaggerItem className="col-span-12 @min-[1100px]:col-span-4">
                  <BomFacts className="h-full" bom={bomShown} approvals={bomHere ? approvals : []} />
                </StaggerItem>
              </Stagger>
              {ov.data && (
                <Stagger inView className="grid grid-cols-12 gap-4">
                  <StaggerItem className="col-span-12">
                    <GraphStats stats={ov.data.stats} variants={ov.data.variants.length} />
                  </StaggerItem>
                </Stagger>
              )}
            </div>
          )}
        </div>
      )}
    </>
  );
}
