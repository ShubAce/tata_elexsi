"use client";

import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { useState } from "react";
import { cn, fmtTime } from "@/lib/utils";
import { KIND, TYPE_ICON, fmtPack, kindOf, kindOfGroup } from "./kinds";
import { DIM } from "./layout";
import { LabelThumb } from "./label-art";
import { EASE_OUT, remaining, type NodeReveal } from "./reveal";
import type { KgGroup, KgNode } from "./types";

/* ------------------------------------------------------------------------------------------------ node data */
export type Emphasis = "idle" | "hot" | "dim";

export type TypedNodeData = {
  node: KgNode;
  col: number;
  emphasis: Emphasis;
  selected: boolean;
  /** the slot pulse etc. run only once the fan-out has settled, and never with reduced motion */
  live: boolean;
  /** signature fan-out entrance (null = static) */
  reveal: NodeReveal | null;
};
export type CaptionNodeData = { text: string; count: number; group: KgGroup; col: number; dim: boolean; reveal: NodeReveal | null };

export type TypedFlowNode = Node<TypedNodeData, "typed">;
export type FocusFlowNode = Node<TypedNodeData, "focus">;
export type LabelFlowNode = Node<TypedNodeData, "label">;
export type CaptionFlowNode = Node<CaptionNodeData, "caption">;
export type KgFlowNode = TypedFlowNode | FocusFlowNode | LabelFlowNode | CaptionFlowNode;

/* invisible anchors: edges attach left (in) and right (out); nothing is connectable */
const HANDLE_STYLE: React.CSSProperties = { opacity: 0, width: 2, height: 2, minWidth: 0, minHeight: 0, border: 0, background: "transparent" };

function Handles() {
  return (
    <>
      <Handle type="target" position={Position.Left} isConnectable={false} style={HANDLE_STYLE} />
      <Handle type="source" position={Position.Right} isConnectable={false} style={HANDLE_STYLE} />
    </>
  );
}

/**
 * Entrance of one node in the fan-out. Lives on an outer layer so the node's own hover / press transforms keep
 * working after the keyframe has filled forwards. Keyed per run by the caller: a new pick remounts it and replays.
 */
function Entrance({ r, className, children }: { r: NodeReveal | null; className?: string; children: React.ReactNode }) {
  const [delay] = useState(() => (r ? remaining(r) : 0));
  return (
    <div className={cn("h-full w-full", className)} style={r ? { animation: `${r.anim} ${r.dur}ms ${EASE_OUT} ${delay}ms both` } : undefined}>
      {children}
    </div>
  );
}

/** One line above the title: the node's type plus its most telling attribute. */
export function overline(n: KgNode): string {
  switch (n.type) {
    case "Clause":
      return n.meta.pseudo ? "QMS requirement" : `Clause${n.meta.severity ? ` · ${n.meta.severity}` : ""}`;
    case "SourceRecord":
      return `${n.meta.system} · master data`;
    case "Symbol":
      return n.meta.other_version ? "Not on this label" : "ISO 15223-1 symbol";
    case "Phrase":
      return `Phrase · ${n.meta.language_neutral ? "any language" : n.meta.lang.toUpperCase()}`;
    case "RiskControl":
      return "Risk control · ISO 14971";
    case "LabelVariant":
      return `Label · ${n.meta.market} · ${n.meta.pack_name}`;
    case "Approval":
      return `E-signature · #${n.meta.ledger_seq}`;
    case "Element":
      return "Printed element";
  }
}

/**
 * Keep the distinctive end of a long dotted path: "technical.rated_burst_pressure_atm" -> "technical.rated_b…_pressure_atm".
 * A short last segment stays whole and the readable start of the path is kept:
 * "eu_authorised_representative.name" -> "eu_authorised_re….name".
 */
export function midTrunc(s: string, max: number): string {
  if (s.length <= max) return s;
  const dot = s.lastIndexOf(".");
  const last = dot > 0 ? s.slice(dot) : "";
  if (last && last.length <= 12 && max - last.length - 1 >= 8) return `${s.slice(0, max - last.length - 1)}…${last}`;
  const tail = Math.min(Math.max(8, Math.ceil(max * 0.55)), s.length - 1);
  return `${s.slice(0, max - tail - 1)}…${s.slice(-tail)}`;
}

/** The node's main line. */
export function titleOf(n: KgNode): string {
  switch (n.type) {
    case "Clause":
      return n.meta.pseudo ? n.title.replace(/^ISO 14971 risk control\s*/, "ISO 14971 · ") : n.title;
    case "SourceRecord":
      return midTrunc(n.meta.field || n.title, 22);
    case "Phrase":
      return `${n.meta.phrase} · v${n.meta.version}`;
    case "Approval":
      return n.meta.role;
    default:
      return n.title;
  }
}

/** Second line under the title. */
export function subline(n: KgNode): string {
  switch (n.type) {
    case "Clause":
      return (n.meta.pack ?? "").replace("@", " ");
    case "SourceRecord":
      return [n.meta.file, n.meta.record].filter(Boolean).join(" · ");
    case "Symbol":
      return fmtPack(n.meta.pack);
    case "Phrase":
      return n.meta.text ?? "";
    case "RiskControl":
      return n.meta.hazard.replace(/^H-\d+\s*/, "");
    case "LabelVariant":
      return n.subtitle;
    case "Approval":
      return `signed ${n.meta.signed_version ?? "?"} · ${fmtTime(n.meta.ts)}`;
    case "Element":
      return n.meta.rendered;
  }
}

function shell(d: TypedNodeData, k: ReturnType<typeof kindOf>, extra?: string) {
  return cn(
    "relative h-full w-full rounded-[12px] border bg-card shadow-card transition-[opacity,box-shadow,border-color,transform,background-color] duration-200 ease-out",
    d.node.dashed ? "border-dashed border-line-3 bg-card/60" : "border-line-2",
    "cursor-pointer hover:-translate-y-px hover:border-line-3 hover:bg-raised hover:shadow-raised active:translate-y-0 active:scale-[.985]",
    d.selected && ["ring-2", KIND[k].ring, KIND[k].glow, "border-transparent"],
    d.emphasis === "dim" && "opacity-35",
    extra,
  );
}

/* ------------------------------------------------------------------------------------------------ typed node */
/** Header line shared by the small nodes: kind icon + overline in the kind's hue. */
function Overline({ n, muted }: { n: KgNode; muted?: boolean }) {
  const k = kindOf(n);
  const Icon = TYPE_ICON[n.type];
  return (
    <div
      className={cn(
        "flex min-w-0 items-center gap-1.5 text-[11px] leading-[13px] font-semibold tracking-[0.06em] uppercase [&_svg]:size-[13px] [&_svg]:shrink-0",
        muted ? "text-fg-3" : KIND[k].text,
      )}
    >
      <Icon strokeWidth={2} />
      <span className="truncate">{overline(n)}</span>
    </div>
  );
}

export function TypedNode({ data }: NodeProps<TypedFlowNode>) {
  const n = data.node;
  const k = kindOf(n);
  const stale = n.type === "Approval" && n.meta.matches_version === false;
  const mono = n.type === "SourceRecord";
  return (
    <Entrance key={data.reveal?.key ?? "static"} r={data.reveal}>
      <div className={shell(data, k, "px-3.5 py-[9px]")} title={`${n.type === "SourceRecord" ? n.meta.field : n.title} — ${subline(n)}`}>
        <Handles />
        <Overline n={n} muted={n.dashed} />
        <div
          className={cn(
            "mt-1 truncate leading-[19px] font-semibold",
            mono ? "mono text-[12.5px]" : "text-[14px] tracking-[-0.006em]",
            n.dashed ? "text-fg-2" : "text-fg",
          )}
        >
          {titleOf(n)}
        </div>
        <div className="truncate text-[12.5px] leading-4 text-fg-3">
          {stale ? <span className="font-medium text-warn-2">signed {n.meta.signed_version} · not this version</span> : subline(n)}
        </div>
      </div>
    </Entrance>
  );
}

/* ------------------------------------------------------------------------------------------------ focus element */
export function FocusNode({ data }: NodeProps<FocusFlowNode>) {
  const n = data.node;
  if (n.type !== "Element") return null;
  const m = n.meta;
  const Icon = TYPE_ICON.Element;
  const pending = /pending/i.test(m.approval_status);
  return (
    <Entrance key={data.reveal?.key ?? "static"} r={data.reveal}>
      <div
        className={cn(
          "relative flex h-full w-full cursor-pointer flex-col rounded-[14px] border border-gold-line bg-card p-3.5 transition-[opacity,box-shadow,transform] duration-200 ease-out",
          "bg-[radial-gradient(120%_90%_at_0%_0%,var(--color-gold-soft),transparent_60%)] shadow-glow-gold hover:-translate-y-px active:translate-y-0 active:scale-[.99]",
          "light:shadow-[0_0_0_1px_var(--color-gold-line),0_12px_32px_-16px_color-mix(in_srgb,var(--color-gold)_45%,transparent)]",
          data.selected && "ring-2 ring-gold/60",
          data.emphasis === "dim" && "opacity-50",
        )}
      >
        {/* the moment of picking: one gold ripple leaves the element as its neighbourhood fans out */}
        {data.reveal && (
          <span aria-hidden className="pointer-events-none absolute inset-0 rounded-[14px]" style={{ animation: `kg-ripple 900ms ${EASE_OUT} 160ms both` }} />
        )}
        <Handles />
        <div className="flex items-center gap-2.5">
          <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-gold-soft text-gold-2 ring-1 ring-gold/40 ring-inset [&_svg]:size-[18px]">
            <Icon strokeWidth={2} />
          </span>
          <div className="min-w-0">
            <div className="text-[10.5px] leading-[13px] font-semibold tracking-[0.07em] text-gold-2 uppercase">Printed element · {m.version}</div>
            <div className="mono mt-1 truncate text-[16px] leading-5 font-semibold tracking-[-0.01em] text-fg">{m.element_id}</div>
          </div>
        </div>
        <div className="mt-3 border-t border-gold/20 pt-2.5">
          <p className="line-clamp-3 text-[13px] leading-[18px] text-fg-2">
            {m.printed ? m.rendered || "—" : <span className="text-fg-3">Not printed: a whole-label requirement, checked on the finished artwork.</span>}
          </p>
        </div>
        <div className="mt-auto flex items-center gap-1.5 pt-2 text-[11.5px] text-fg-3">
          <i className={cn("size-1.5 shrink-0 rounded-full", pending ? "bg-warn" : "bg-pass")} />
          <span className="truncate">{m.approval_status}</span>
        </div>
      </div>
    </Entrance>
  );
}

/* ------------------------------------------------------------------------------------------------ label variant */
export function LabelNode({ data }: NodeProps<LabelFlowNode>) {
  const n = data.node;
  if (n.type !== "LabelVariant") return null;
  const k = kindOf(n);
  const m = n.meta;
  return (
    <Entrance key={data.reveal?.key ?? "static"} r={data.reveal}>
      <div className={shell(data, k, "flex flex-col overflow-hidden")} title={`${m.variant_id} ${m.version ?? ""}`}>
        <Handles />
        <div className="shrink-0 px-3.5 pt-[9px]" style={{ height: DIM.labelHeader }}>
          <Overline n={n} />
          <div className="mono mt-1 truncate text-[13px] leading-[19px] font-semibold text-fg">{m.variant_id}</div>
          <div className="truncate text-[12.5px] leading-4 text-fg-3">{n.subtitle}</div>
        </div>
        {m.art && (
          // the label sits on its lightbox well (dark in dark, soft grey in light), the printed slot outlined in gold
          <div className="bg-dots min-h-0 flex-1 border-t border-line bg-well" style={{ padding: DIM.wellPad }}>
            <LabelThumb art={m.art} box={m.bbox_pct ?? null} pulse={data.live} />
          </div>
        )}
      </div>
    </Entrance>
  );
}

/* ------------------------------------------------------------------------------------------------ column caption */
export function CaptionNode({ data }: NodeProps<CaptionFlowNode>) {
  const k = kindOfGroup(data.group);
  return (
    <Entrance key={data.reveal?.key ?? "static"} r={data.reveal}>
      <div
        className={cn(
          "pointer-events-none flex h-full items-end gap-2 pb-[7px] text-[11px] font-semibold tracking-[0.08em] text-fg-3 uppercase transition-opacity duration-200",
          data.dim && "opacity-40",
        )}
      >
        <i className={cn("size-1.5 rounded-full", KIND[k].dot, data.group === "version" && "opacity-60")} />
        <span>{data.text}</span>
        <span className="tnum font-medium text-fg-4">{data.count}</span>
      </div>
    </Entrance>
  );
}

export const nodeTypes = { typed: TypedNode, focus: FocusNode, label: LabelNode, caption: CaptionNode };
