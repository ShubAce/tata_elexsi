"use client";

import "@xyflow/react/dist/style.css";
import {
  Background,
  BackgroundVariant,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  type FitViewOptions,
} from "@xyflow/react";
import { Maximize, Minus, Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTheme } from "@/components/theme/theme";
import { Tip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { edgeTypes, type KgFlowEdge } from "./flow-edge";
import { kindOf, type Kind } from "./kinds";
import { layout, stageOf } from "./layout";
import { nodeTypes, type Emphasis, type KgFlowNode } from "./nodes";
import { FAN, KEYFRAMES, schedule, type Run } from "./reveal";
import type { GraphResponse, KgEdge } from "./types";

/** Fit the neighbourhood with room for the legend (bottom) and an optional notice (top). */
function fitOptions(insetTop: number): FitViewOptions {
  return { padding: { top: `${20 + insetTop}px`, right: "18px", bottom: "64px", left: "18px" }, maxZoom: 1.05, minZoom: 0.4 };
}

/** Edges on the path between the focus element and ``id`` (the neighbourhood is a tree rooted at the focus). */
function pathEdges(edges: KgEdge[], focus: string, id: string): Set<string> {
  const prev = new Map<string, { node: string; edge: string }>();
  const seen = new Set([focus]);
  const queue = [focus];
  while (queue.length) {
    const cur = queue.shift()!;
    if (cur === id) break;
    for (const e of edges) {
      const other = e.source === cur ? e.target : e.target === cur ? e.source : null;
      if (other && !seen.has(other)) {
        seen.add(other);
        prev.set(other, { node: cur, edge: e.id });
        queue.push(other);
      }
    }
  }
  const out = new Set<string>();
  let cur = id;
  while (prev.has(cur)) {
    const p = prev.get(cur)!;
    out.add(p.edge);
    cur = p.node;
  }
  return out;
}

export interface GraphCanvasProps {
  data: GraphResponse;
  hidden: Set<Kind>;
  selectedId: string;
  onSelect: (id: string) => void;
  reduced: boolean;
  busy?: boolean;
  /** rendered bottom-left over the canvas (legend) */
  legend?: React.ReactNode;
  /** px kept free at the top (a notice floats there) */
  insetTop?: number;
}

export function GraphCanvas(props: GraphCanvasProps) {
  return (
    <ReactFlowProvider>
      <Canvas {...props} />
    </ReactFlowProvider>
  );
}

/** information flows left -> right: a source record feeds the element (graph edge: element SOURCED_FROM record) */
const drawn = (e: KgEdge) => (e.type === "SOURCED_FROM" ? { id: e.id, source: e.target, target: e.source } : { id: e.id, source: e.source, target: e.target });

function Canvas({ data, hidden, selectedId, onSelect, reduced, busy, legend, insetTop = 0 }: GraphCanvasProps) {
  const rf = useReactFlow<KgFlowNode, KgFlowEdge>();
  const { theme } = useTheme();
  const fit = useMemo(() => fitOptions(insetTop), [insetTop]);
  const [hover, setHover] = useState<string | null>(null);
  const boxes = useMemo(() => layout(data), [data]);
  const byId = useMemo(() => new Map(data.nodes.map((n) => [n.id, n])), [data]);

  // ---- the signature fan-out: one run per picked element (variant + element + version); a new pick restarts it
  const runKey = `${data.variant}|${data.focus}|${data.version}`;
  const run: Run = useMemo(() => ({ key: runKey, clock: { t0: null } }), [runKey]);
  const plan = useMemo(() => schedule(boxes, data.edges.map(drawn), data.focus), [boxes, data]);
  const [settled, setSettled] = useState(false);
  // a pointer that really moved since this pick: a node appearing under a resting pointer fires mouseenter, which must
  // not dim the fresh neighbourhood - with reduced motion the run is settled at once, so the settle gate is not enough.
  // "Moved" = a new pointer position (window-wide, so the click in the picker popover counts as the last position).
  const moved = useRef(false);
  useEffect(() => {
    let last: { x: number; y: number } | null = null;
    const onMove = (e: PointerEvent) => {
      if (!last || last.x !== e.clientX || last.y !== e.clientY) moved.current = true;
      last = { x: e.clientX, y: e.clientY };
    };
    window.addEventListener("pointermove", onMove, { capture: true, passive: true });
    return () => window.removeEventListener("pointermove", onMove, { capture: true });
  }, []);
  useEffect(() => {
    setHover(null);
    moved.current = false;
    if (reduced) {
      setSettled(true);
      return;
    }
    setSettled(false);
    const t = setTimeout(() => setSettled(true), FAN.settle);
    return () => clearTimeout(t);
  }, [run, reduced]);

  const isHidden = useCallback(
    (id: string) => {
      const n = byId.get(id);
      return !!n && n.group !== "focus" && hidden.has(kindOf(n));
    },
    [byId, hidden],
  );

  // which edges are "hot" (accent + pulse) and which nodes stay bright
  const active = hover ?? (selectedId !== data.focus ? selectedId : null);
  const { hotEdges, brightNodes } = useMemo(() => {
    if (!active) return { hotEdges: new Set(data.edges.map((e) => e.id)), brightNodes: null as Set<string> | null };
    const hot = pathEdges(data.edges, data.focus, active);
    for (const e of data.edges) if (e.source === active || e.target === active) hot.add(e.id);
    const bright = new Set<string>([active, data.focus]);
    for (const e of data.edges) if (hot.has(e.id)) [e.source, e.target].forEach((x) => bright.add(x));
    return { hotEdges: hot, brightNodes: bright };
  }, [active, data]);
  const dimming = hover != null && brightNodes != null;

  const nodes: KgFlowNode[] = useMemo(
    () =>
      boxes.map((b) => {
        const common = {
          id: b.id,
          position: { x: b.x, y: b.y },
          width: b.w,
          height: b.h,
          draggable: false,
          selectable: false,
          connectable: false,
        };
        const when = plan.nodeAt.get(b.id);
        const reveal = !reduced && when ? { ...run, ...when } : null;
        if (b.kind === "caption" && b.caption) {
          const capKind = b.group === "version" ? "render" : (b.group as Kind);
          return {
            ...common,
            type: "caption" as const,
            focusable: false,
            hidden: b.group !== "focus" && hidden.has(capKind),
            data: { ...b.caption, col: b.col, dim: dimming, reveal },
          };
        }
        const n = b.node!;
        const emphasis: Emphasis = dimming ? (brightNodes!.has(n.id) ? "hot" : "dim") : "idle";
        const d = { node: n, col: b.col, emphasis, selected: selectedId === n.id, live: settled && !reduced, reveal };
        const type = n.group === "focus" ? ("focus" as const) : n.type === "LabelVariant" ? ("label" as const) : ("typed" as const);
        return { ...common, type, hidden: isHidden(n.id), ariaLabel: `${n.type} ${n.title}`, data: d } as KgFlowNode;
      }),
    [boxes, hidden, dimming, brightNodes, selectedId, reduced, isHidden, plan, run, settled],
  );

  const edges: KgFlowEdge[] = useMemo(
    () =>
      data.edges.map((e) => {
        const d = drawn(e);
        const hot = hotEdges.has(e.id);
        const when = plan.edgeAt.get(e.id);
        return {
          ...d,
          type: "flow" as const,
          hidden: isHidden(e.source) || isHidden(e.target),
          selectable: false,
          focusable: false,
          data: {
            type: e.type,
            dashed: e.dashed,
            state: hot ? "hot" : dimming ? "dim" : "idle",
            stage: stageOf(e.type),
            pulse: !reduced && settled,
            reveal: !reduced && when ? { ...run, ...when } : null,
          },
        };
      }),
    [data, hotEdges, dimming, reduced, isHidden, plan, run, settled],
  );

  // fit the neighbourhood: instantly for a new pick (the fan-out tells the story), animated for a refit of the same
  // pick (versions toggle, notice), and again whenever the canvas resizes
  const initialized = useNodesInitialized();
  const fitKey = `${runKey}|${data.nodes.length}|${insetTop}`;
  const fitted = useRef<{ fit: string; run: string } | null>(null);
  useEffect(() => {
    if (!initialized || fitted.current?.fit === fitKey) return;
    const sameRun = fitted.current?.run === runKey;
    fitted.current = { fit: fitKey, run: runKey };
    const t = requestAnimationFrame(() => rf.fitView({ ...fit, duration: sameRun && !reduced ? 420 : 0 }));
    return () => cancelAnimationFrame(t);
  }, [initialized, fitKey, runKey, rf, reduced, fit]);

  const wrap = useRef<HTMLDivElement>(null);
  const fitRef = useRef(fit);
  fitRef.current = fit;
  useEffect(() => {
    const el = wrap.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    let t: ReturnType<typeof setTimeout> | undefined;
    const ro = new ResizeObserver(() => {
      clearTimeout(t);
      t = setTimeout(() => rf.fitView({ ...fitRef.current, duration: 0 }), 120);
    });
    ro.observe(el);
    return () => {
      clearTimeout(t);
      ro.disconnect();
    };
  }, [rf]);

  // keyboard: Enter / Space on a focused node inspects it
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const el = (e.target as HTMLElement).closest<HTMLElement>(".react-flow__node");
    const id = el?.dataset.id;
    if (id && byId.has(id)) {
      e.preventDefault();
      onSelect(id);
    }
  };

  return (
    <div ref={wrap} className="@container/canvas relative h-full w-full" onKeyDown={onKeyDown}>
      <style>{KEYFRAMES}</style>
      {/* the light table: a soft accent wash behind the dot grid (the dots pan and zoom with the graph) */}
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_55%_at_45%_45%,var(--color-accent-soft),transparent_70%)] opacity-50" />
      <ReactFlow<KgFlowNode, KgFlowEdge>
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        colorMode={theme}
        fitView
        fitViewOptions={fit}
        minZoom={0.3}
        maxZoom={1.8}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        edgesFocusable={false}
        zoomOnScroll={false}
        zoomOnDoubleClick={false}
        preventScrolling={false}
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_, n) => {
          if (n.type !== "caption") onSelect(n.id);
        }}
        // hover tracing only once the fan-out has settled, and only for a pointer that really moves: a node that
        // appears under a resting pointer (right after a pick) must not dim the rest of the neighbourhood
        onNodeMouseEnter={(_, n) => {
          if (settled && moved.current && n.type !== "caption") setHover(n.id);
        }}
        onNodeMouseMove={(_, n) => {
          if (settled && moved.current && n.type !== "caption" && hover !== n.id) setHover(n.id);
        }}
        onNodeMouseLeave={() => setHover(null)}
        onPaneClick={() => onSelect(data.focus)}
        style={{ background: "transparent" }}
        className={cn("transition-opacity duration-300", busy && "opacity-60")}
        aria-label={`Knowledge graph neighbourhood of ${data.element} on ${data.variant}`}
      >
        <Background id="kg-dots" variant={BackgroundVariant.Dots} gap={18} size={2.2} color="var(--dot)" bgColor="transparent" className="mask-radial" />
        {legend && (
          <Panel position="bottom-left" style={{ margin: 12 }}>
            {legend}
          </Panel>
        )}
        <Panel position="bottom-right" style={{ margin: 12 }}>
          <ZoomControls fit={fit} />
        </Panel>
      </ReactFlow>
      {busy && (
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-[2px] overflow-hidden">
          <div className="h-full w-1/3 animate-progress bg-accent" />
        </div>
      )}
    </div>
  );
}

function ZoomControls({ fit }: { fit: FitViewOptions }) {
  const rf = useReactFlow();
  const btn =
    "grid size-8 cursor-pointer place-items-center text-fg-3 transition-[color,background-color,transform] duration-150 hover:bg-tint/[.06] hover:text-fg active:scale-90 focus-visible:outline-2 focus-visible:outline-accent [&_svg]:size-4 @max-[880px]/canvas:size-7 @max-[880px]/canvas:[&_svg]:size-3.5";
  return (
    <div className="flex items-center overflow-hidden rounded-[10px] border border-line-2 bg-overlay/85 shadow-raised backdrop-blur">
      <Tip content="Zoom out">
        <button type="button" className={btn} aria-label="Zoom out" onClick={() => rf.zoomOut({ duration: 200 })}>
          <Minus />
        </button>
      </Tip>
      <span className="h-4 w-px bg-line-2" />
      <Tip content="Fit the neighbourhood">
        <button type="button" className={btn} aria-label="Fit to view" onClick={() => rf.fitView({ ...fit, duration: 400 })}>
          <Maximize />
        </button>
      </Tip>
      <span className="h-4 w-px bg-line-2" />
      <Tip content="Zoom in (or pinch / Ctrl + scroll)">
        <button type="button" className={btn} aria-label="Zoom in" onClick={() => rf.zoomIn({ duration: 200 })}>
          <Plus />
        </button>
      </Tip>
    </div>
  );
}
