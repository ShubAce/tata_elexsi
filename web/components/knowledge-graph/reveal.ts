import type { Box } from "./layout";

/**
 * The page's signature moment: when an element is picked, its neighbourhood fans out.
 *
 *   0 ms     the element pops in (gold ripple)
 *   ~110 ms  edges draw FROM the element to its requirements / sources (left) and renders / label (right),
 *            top to bottom; each node fades in as its edge arrives, sliding away from the element
 *   ~450 ms  the second ring draws: label -> e-signatures, symbol -> other symbol-pack version
 *   ~1 s     settled; the travelling pulses start
 *
 * Times are offsets from the moment the new neighbourhood is mounted: the run's clock starts with the first node or
 * edge that mounts (React Flow mounts them a few frames after the canvas renders), so the choreography always plays
 * in full. A node or edge that mounts late (a node type shown again from the legend) plays its entrance at once.
 * A new pick restarts the whole run (interruptible). Reduced motion: no run at all (final state); the global CSS
 * rule would collapse the keyframes anyway.
 */
export const FAN = {
  focus: { at: 0, dur: 380 },
  inner: { edgeAt: 110, step: 34, edgeDur: 340, nodeLag: 170, nodeDur: 340 },
  outer: { edgeAt: 450, step: 40, edgeDur: 300, nodeLag: 150, nodeDur: 340, afterParent: 120 },
  /** when the travelling pulses may start (after the canvas render that started the run) */
  settle: 1250,
} as const;

export type NodeAnim = "kg-pop" | "kg-in-l" | "kg-in-r" | "kg-fade";

/** One run of the fan-out: ``key`` changes with every new focus; ``clock.t0`` is set by the first mount of the run. */
export interface Run {
  key: string;
  clock: { t0: number | null };
}

export interface NodeReveal extends Run {
  at: number;
  dur: number;
  anim: NodeAnim;
}

export interface EdgeReveal extends Run {
  at: number;
  dur: number;
  /** draw from the path's end (the element is the target: requirement -> element, source -> element) */
  reverse: boolean;
}

/** A flow edge as drawn (source = left end, target = right end). */
export interface DrawnEdge {
  id: string;
  source: string;
  target: string;
}

/** Schedule every node, caption and edge of one neighbourhood. */
export function schedule(boxes: Box[], edges: DrawnEdge[], focus: string) {
  const box = new Map(boxes.map((b) => [b.id, b]));
  const nodeAt = new Map<string, { at: number; dur: number; anim: NodeAnim }>();
  const edgeAt = new Map<string, { at: number; dur: number; reverse: boolean }>();
  nodeAt.set(focus, { at: FAN.focus.at, dur: FAN.focus.dur, anim: "kg-pop" });

  const y = (id: string) => box.get(id)?.y ?? 0;
  const inner = edges.filter((e) => e.source === focus || e.target === focus);
  const outer = edges.filter((e) => e.source !== focus && e.target !== focus);

  // ring 1: per side, top to bottom
  for (const side of ["l", "r"] as const) {
    const mine = inner
      .map((e) => ({ e, far: e.source === focus ? e.target : e.source }))
      .filter(({ far }) => ((box.get(far)?.col ?? 2) < 1 ? "l" : "r") === side)
      .sort((a, b) => y(a.far) - y(b.far));
    mine.forEach(({ e, far }, i) => {
      const at = FAN.inner.edgeAt + i * FAN.inner.step;
      edgeAt.set(e.id, { at, dur: FAN.inner.edgeDur, reverse: e.target === focus });
      if (!nodeAt.has(far)) nodeAt.set(far, { at: at + FAN.inner.nodeLag, dur: FAN.inner.nodeDur, anim: side === "l" ? "kg-in-l" : "kg-in-r" });
    });
  }

  // ring 2: from a ring-1 node outwards, once that node is there
  outer
    .slice()
    .sort((a, b) => y(a.target) - y(b.target))
    .forEach((e, i) => {
      const parent = nodeAt.get(e.source)?.at ?? FAN.outer.edgeAt;
      const at = Math.max(FAN.outer.edgeAt + i * FAN.outer.step, parent + FAN.outer.afterParent);
      edgeAt.set(e.id, { at, dur: FAN.outer.edgeDur, reverse: false });
      if (!nodeAt.has(e.target)) nodeAt.set(e.target, { at: at + FAN.outer.nodeLag, dur: FAN.outer.nodeDur, anim: "kg-in-r" });
    });

  // column captions arrive just before the first node of their group; anything unscheduled simply fades in
  for (const b of boxes) {
    if (b.kind === "caption") {
      const first = boxes
        .filter((x) => x.kind === "node" && x.col === b.col && x.group === b.group)
        .reduce((m, x) => Math.min(m, nodeAt.get(x.id)?.at ?? Infinity), Infinity);
      nodeAt.set(b.id, { at: Number.isFinite(first) ? Math.max(0, first - 40) : 300, dur: 300, anim: "kg-fade" });
    } else if (!nodeAt.has(b.id)) {
      nodeAt.set(b.id, { at: 300, dur: 300, anim: "kg-fade" });
    }
  }
  return { nodeAt, edgeAt };
}

/** Keyframes of the fan-out (scoped names; rendered once by the canvas). */
export const KEYFRAMES = `
@keyframes kg-draw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
@keyframes kg-draw-rev { from { stroke-dashoffset: -1; } to { stroke-dashoffset: 0; } }
@keyframes kg-pop { from { opacity: 0; transform: scale(.9); } to { opacity: 1; transform: none; } }
@keyframes kg-in-l { from { opacity: 0; transform: translateX(14px); } to { opacity: 1; transform: none; } }
@keyframes kg-in-r { from { opacity: 0; transform: translateX(-14px); } to { opacity: 1; transform: none; } }
@keyframes kg-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes kg-ripple {
  0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--color-gold) 55%, transparent); }
  100% { box-shadow: 0 0 0 26px color-mix(in srgb, var(--color-gold) 0%, transparent); }
}
`;

export const EASE_OUT = "cubic-bezier(.22,1,.36,1)";

/** Delay left for an entrance scheduled at ``at`` ms of its run (starts the run's clock on the first mount). */
export function remaining(r: { clock: { t0: number | null }; at: number }): number {
  const now = performance.now();
  if (r.clock.t0 == null) r.clock.t0 = now;
  return Math.max(0, Math.round(r.at - (now - r.clock.t0)));
}
