import type { GraphResponse, KgGroup, KgNode } from "./types";

/**
 * Deterministic column layout (no physics): information flows left -> right like a compiler.
 *
 *   col 0  REQUIRED BY (clauses) + SOURCED FROM (master data)
 *   col 1  the focus element
 *   col 2  RENDERS (symbol / phrase) + MITIGATES (risk controls) + APPEARS ON (label artwork)
 *   col 3  OTHER SYMBOL VERSION (next to its symbol) + APPROVED BY (next to the label)
 *
 * Every column is centred on y = 0; column-3 items sit level with their anchor and are pushed apart if they collide.
 */
export const DIM = {
  small: { w: 206, h: 70 },
  focus: { w: 244, h: 170 },
  label: { w: 222 },
  /** padding of the lightbox well the label thumbnail sits on (bottom part of the label node) */
  wellPad: 10,
  labelHeader: 70,
  caption: 26,
  gapNode: 10,
  gapGroup: 22,
  colGap: [52, 52, 44],
} as const;

export interface Box {
  id: string;
  kind: "node" | "caption";
  x: number;
  y: number;
  w: number;
  h: number;
  col: number;
  group: KgGroup;
  node?: KgNode;
  caption?: { text: string; count: number; group: KgGroup };
}

const CAPTION: Record<Exclude<KgGroup, "focus">, string> = {
  clause: "Required by",
  source: "Sourced from",
  render: "Renders",
  risk: "Mitigates",
  label: "Appears on",
  approval: "Approved by",
  version: "Other symbol version",
};

export function labelNodeHeight(n: KgNode): number {
  if (n.type !== "LabelVariant") return DIM.small.h;
  const art = n.meta.art;
  // node border (2 x 1 px) + well padding on both sides; the well adds a 1 px hairline on top
  const tw = DIM.label.w - 2 - 2 * DIM.wellPad;
  const th = art ? Math.round((tw * art.height_mm) / art.width_mm) : 0;
  return DIM.labelHeader + (th ? th + 2 * DIM.wellPad + 1 + 2 : 0);
}

function sizeOf(n: KgNode): { w: number; h: number } {
  if (n.group === "focus") return { w: DIM.focus.w, h: DIM.focus.h };
  if (n.type === "LabelVariant") return { w: DIM.label.w, h: labelNodeHeight(n) };
  return { w: DIM.small.w, h: DIM.small.h };
}

export function columnX(): number[] {
  const w = [DIM.small.w, DIM.focus.w, DIM.label.w, DIM.small.w];
  const xs = [0];
  for (let i = 1; i < 4; i++) xs.push(xs[i - 1] + w[i - 1] + DIM.colGap[i - 1]);
  return xs;
}

/** Stack groups of nodes vertically (caption above each non-empty group), centred on y = 0. */
function stack(groups: { group: KgGroup; nodes: KgNode[] }[], col: number, x: number, colW: number): Box[] {
  const out: Box[] = [];
  let y = 0;
  groups
    .filter((g) => g.nodes.length > 0)
    .forEach((g, gi) => {
      if (gi > 0) y += DIM.gapGroup;
      out.push({
        id: `caption:${g.group}`,
        kind: "caption",
        x,
        y,
        w: colW,
        h: DIM.caption,
        col,
        group: g.group,
        caption: { text: CAPTION[g.group as Exclude<KgGroup, "focus">], count: g.nodes.length, group: g.group },
      });
      y += DIM.caption;
      g.nodes.forEach((n, i) => {
        if (i > 0) y += DIM.gapNode;
        const s = sizeOf(n);
        out.push({ id: n.id, kind: "node", x, y, w: s.w, h: s.h, col, group: g.group, node: n });
        y += s.h;
      });
    });
  const shift = -y / 2;
  return out.map((b) => ({ ...b, y: b.y + shift }));
}

export function layout(data: GraphResponse): Box[] {
  const by = (g: KgGroup) => data.nodes.filter((n) => n.group === g);
  const xs = columnX();
  const boxes: Box[] = [];

  boxes.push(...stack([{ group: "clause", nodes: by("clause") }, { group: "source", nodes: by("source") }], 0, xs[0], DIM.small.w));

  const focus = data.nodes.find((n) => n.group === "focus");
  if (focus) boxes.push({ id: focus.id, kind: "node", x: xs[1], y: -DIM.focus.h / 2, w: DIM.focus.w, h: DIM.focus.h, col: 1, group: "focus", node: focus });

  boxes.push(
    ...stack(
      [
        { group: "render", nodes: by("render") },
        { group: "risk", nodes: by("risk") },
        { group: "label", nodes: by("label") },
      ],
      2,
      xs[2],
      DIM.label.w,
    ),
  );

  // column 3: items level with their anchor (symbol -> other version, label -> e-signatures)
  const centre = (id: string | null) => {
    const b = boxes.find((x) => x.id === id);
    return b ? b.y + b.h / 2 : 0;
  };
  const items: { group: KgGroup; nodes: KgNode[]; want: number }[] = [];
  const versions = by("version");
  const anchors = Array.from(new Set(versions.map((v) => v.anchor)));
  for (const a of anchors) items.push({ group: "version", nodes: versions.filter((v) => v.anchor === a), want: centre(a) });
  const approvals = by("approval");
  if (approvals.length) items.push({ group: "approval", nodes: approvals, want: centre(approvals[0].anchor) });

  let floor = -Infinity;
  items
    .sort((a, b) => a.want - b.want)
    .forEach((it) => {
      const nodesH = it.nodes.reduce((s, n, i) => s + sizeOf(n).h + (i ? DIM.gapNode : 0), 0);
      // centre the nodes (not the caption) on the anchor, but never overlap the previous item
      let top = it.want - nodesH / 2 - DIM.caption;
      top = Math.max(top, floor + DIM.gapGroup);
      let y = top;
      boxes.push({
        id: `caption:${it.group}:${it.nodes[0].id}`,
        kind: "caption",
        x: xs[3],
        y,
        w: DIM.small.w,
        h: DIM.caption,
        col: 3,
        group: it.group,
        caption: { text: CAPTION[it.group as Exclude<KgGroup, "focus">], count: it.nodes.length, group: it.group },
      });
      y += DIM.caption;
      it.nodes.forEach((n, i) => {
        if (i > 0) y += DIM.gapNode;
        const s = sizeOf(n);
        boxes.push({ id: n.id, kind: "node", x: xs[3], y, w: s.w, h: s.h, col: 3, group: it.group, node: n });
        y += s.h;
      });
      floor = y;
    });

  return boxes;
}

/** Flow stage of an edge (for the travelling pulse): inputs -> element -> artwork -> signatures. */
export function stageOf(type: string): number | null {
  if (type === "REQUIRES" || type === "SOURCED_FROM") return 0;
  if (type === "RENDERS" || type === "MITIGATES" || type === "APPEARS_ON") return 1;
  if (type === "APPROVED_BY") return 2;
  return null;
}
