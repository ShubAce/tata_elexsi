"use client";

import { getBezierPath, type Edge, type EdgeProps } from "@xyflow/react";
import { useId, useState } from "react";
import { EASE_OUT, remaining, type EdgeReveal } from "./reveal";
import type { KgEdgeType } from "./types";

export type FlowEdgeData = {
  type: KgEdgeType;
  dashed: boolean;
  /** hot = on the traced path (accent + travelling pulse), dim = another node is hovered */
  state: "idle" | "hot" | "dim";
  /** 0 inputs -> element, 1 element -> artwork, 2 artwork -> signatures; null = no pulse */
  stage: number | null;
  pulse: boolean;
  /** signature fan-out: draw this edge in (null = static, e.g. reduced motion) */
  reveal: EdgeReveal | null;
};
export type KgFlowEdge = Edge<FlowEdgeData, "flow">;

/** One pulse cycle: each stage travels for STEP seconds, then the next stage takes over (a relay left -> right). */
const STEP = 1.1;
const CYCLE = 4.6;

/**
 * Draws its children in along ``path`` (from the start, or from the end when ``reverse``) with an alpha mask whose
 * stroke grows - one technique for solid and dashed edges alike, arrowhead and halo included. Mounted per run (key),
 * so a new pick replays it; the delay is fixed at mount.
 */
function DrawIn({ path, r, bounds, children }: { path: string; r: EdgeReveal; bounds: [number, number, number, number]; children: React.ReactNode }) {
  const id = `kgm${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [delay] = useState(() => remaining(r));
  const [x0, y0, x1, y1] = bounds;
  return (
    <>
      <defs>
        <mask id={id} maskUnits="userSpaceOnUse" x={x0 - 24} y={y0 - 24} width={x1 - x0 + 48} height={y1 - y0 + 48} style={{ maskType: "alpha" }}>
          <path
            d={path}
            pathLength={1}
            fill="none"
            stroke="currentColor"
            strokeWidth={20}
            strokeLinecap="butt"
            style={{ strokeDasharray: "1 1", animation: `${r.reverse ? "kg-draw-rev" : "kg-draw"} ${r.dur}ms ${EASE_OUT} ${delay}ms both` }}
          />
        </mask>
      </defs>
      <g mask={`url(#${id})`}>{children}</g>
    </>
  );
}

/** Smooth bezier edge in token colours; on the traced path it turns accent and carries a small pulse. */
export function FlowEdge({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data }: EdgeProps<KgFlowEdge>) {
  const [path] = getBezierPath({ sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition, curvature: 0.34 });
  const hot = data?.state === "hot";
  const dim = data?.state === "dim";
  const dashed = !!data?.dashed;
  const stroke = hot && !dashed ? "var(--color-accent)" : dashed ? "var(--color-series-4)" : "var(--color-line-3)";
  const stage = data?.stage;
  const travel = STEP / CYCLE;
  const body = (
    <>
      {hot && !dashed && (
        <path d={path} fill="none" style={{ stroke: "var(--color-accent)", strokeOpacity: 0.14, strokeWidth: 7, transition: "stroke-opacity 200ms ease-out" }} />
      )}
      <path
        d={path}
        fill="none"
        strokeLinecap="round"
        strokeDasharray={dashed ? "3 5" : undefined}
        style={{ stroke, strokeWidth: hot ? 1.6 : 1.25, strokeOpacity: dashed ? 0.75 : 1, transition: "stroke 200ms ease-out, stroke-width 200ms ease-out" }}
      />
      {!dashed && (
        <path
          d={`M ${targetX - 7} ${targetY - 4} L ${targetX - 1.5} ${targetY} L ${targetX - 7} ${targetY + 4}`}
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
          style={{ stroke, strokeWidth: 1.5, transition: "stroke 200ms ease-out" }}
        />
      )}
    </>
  );
  const bounds: [number, number, number, number] = [Math.min(sourceX, targetX), Math.min(sourceY, targetY), Math.max(sourceX, targetX), Math.max(sourceY, targetY)];
  return (
    <g style={{ opacity: dim ? 0.22 : 1, transition: "opacity 200ms ease-out" }}>
      {data?.reveal ? (
        <DrawIn key={data.reveal.key} path={path} r={data.reveal} bounds={bounds}>
          {body}
        </DrawIn>
      ) : (
        body
      )}
      {data?.pulse && hot && stage != null && !dashed && (
        <g opacity={0}>
          <circle r={5} style={{ fill: "var(--color-accent)", fillOpacity: 0.22 }} />
          <circle r={2.4} style={{ fill: "var(--color-accent-2)" }} />
          <animateMotion
            dur={`${CYCLE}s`}
            begin={`${stage * STEP}s`}
            repeatCount="indefinite"
            calcMode="linear"
            keyPoints="0;1;1"
            keyTimes={`0;${travel.toFixed(3)};1`}
            path={path}
          />
          <animate
            attributeName="opacity"
            dur={`${CYCLE}s`}
            begin={`${stage * STEP}s`}
            repeatCount="indefinite"
            values="0;1;1;0;0"
            keyTimes={`0;0.03;${(travel * 0.85).toFixed(3)};${travel.toFixed(3)};1`}
          />
        </g>
      )}
    </g>
  );
}

export const edgeTypes = { flow: FlowEdge };
