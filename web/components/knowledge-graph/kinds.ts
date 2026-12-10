import { Crosshair, Database, Languages, Scale, Shapes, ShieldHalf, Signature, Tag, type LucideIcon } from "lucide-react";
import type { KgGroup, KgNode, KgNodeType } from "./types";

/**
 * Visual language of the graph: one hue per node type (the focus element is the page's gold signature).
 * Element gold · Clause cyan · Source teal · Symbol/Phrase violet · Risk control amber · Label neutral · E-signature green.
 * Class strings are written out in full so Tailwind can see them.
 */
export type Kind = "focus" | "clause" | "source" | "render" | "risk" | "label" | "approval";

export interface KindStyle {
  /** legend / caption name */
  name: string;
  /** relation from the focus element's point of view (column captions) */
  relation: string;
  text: string;
  tile: string;
  dot: string;
  ring: string;
  /** soft halo when the node is hovered / selected */
  glow: string;
}

export const KIND: Record<Kind, KindStyle> = {
  focus: {
    name: "Printed element",
    relation: "Element",
    text: "text-gold-2",
    tile: "bg-gold-soft text-gold-2 ring-gold/40",
    dot: "bg-gold",
    ring: "ring-gold/45",
    glow: "shadow-glow-gold",
  },
  clause: {
    name: "Clause",
    relation: "Required by",
    text: "text-accent-2",
    tile: "bg-accent-soft text-accent-2 ring-accent/30",
    dot: "bg-accent",
    ring: "ring-accent/45",
    glow: "shadow-glow-accent",
  },
  source: {
    name: "Source record",
    relation: "Sourced from",
    text: "text-series-3",
    tile: "bg-series-3/12 text-series-3 ring-series-3/35",
    dot: "bg-series-3",
    ring: "ring-series-3/50",
    glow: "shadow-glow-accent",
  },
  render: {
    name: "Symbol · phrase",
    relation: "Renders",
    text: "text-series-4",
    tile: "bg-series-4/14 text-series-4 ring-series-4/35",
    dot: "bg-series-4",
    ring: "ring-series-4/50",
    glow: "shadow-glow-accent",
  },
  risk: {
    name: "Risk control",
    relation: "Mitigates",
    text: "text-warn-2",
    tile: "bg-warn-soft text-warn-2 ring-warn/30",
    dot: "bg-warn",
    ring: "ring-warn/45",
    glow: "shadow-glow-accent",
  },
  label: {
    name: "Label",
    relation: "Appears on",
    text: "text-fg-2",
    tile: "bg-tint/[.06] text-fg-2 ring-tint/[.12]",
    dot: "bg-fg-3",
    ring: "ring-tint/25",
    glow: "shadow-glow-accent",
  },
  approval: {
    name: "E-signature",
    relation: "Approved by",
    text: "text-pass-2",
    tile: "bg-pass-soft text-pass-2 ring-pass/30",
    dot: "bg-pass",
    ring: "ring-pass/45",
    glow: "shadow-glow-accent",
  },
};

/** Legend order (the focus element is always shown). */
export const LEGEND: Exclude<Kind, "focus">[] = ["clause", "source", "render", "risk", "label", "approval"];

export function kindOfGroup(g: KgGroup): Kind {
  return g === "version" ? "render" : g;
}

export function kindOf(n: Pick<KgNode, "group">): Kind {
  return kindOfGroup(n.group);
}

export const TYPE_ICON: Record<KgNodeType, LucideIcon> = {
  Element: Crosshair,
  Clause: Scale,
  SourceRecord: Database,
  Symbol: Shapes,
  Phrase: Languages,
  RiskControl: ShieldHalf,
  LabelVariant: Tag,
  Approval: Signature,
};

export const TYPE_NAME: Record<KgNodeType, string> = {
  Element: "Printed element",
  Clause: "Clause",
  SourceRecord: "Source record",
  Symbol: "ISO 15223-1 symbol",
  Phrase: "Phrase",
  RiskControl: "Risk control",
  LabelVariant: "Label variant",
  Approval: "E-signature",
};

/** The relation as the knowledge graph names it (edge type), for the inspector. */
export const GROUP_EDGE: Record<Exclude<KgGroup, "focus">, string> = {
  clause: "REQUIRES",
  source: "SOURCED_FROM",
  render: "RENDERS",
  risk: "MITIGATES",
  label: "APPEARS_ON",
  approval: "APPROVED_BY",
  version: "same symbol · other pack",
};

export const MARKETS = ["US", "EU", "JP"] as const;

/** "ISO15223-1:2021+A1:2025" -> "ISO 15223-1:2021+A1:2025": symbol-pack ids as people read them. */
export const fmtPack = (p?: string | null) => (p ?? "").replace(/ISO15223-1/g, "ISO 15223-1");
/** Rule-pack and ledger prose keeps a spaced hyphen ("... Union - name and address", "Approved - regulatory content"); the
 * Studio shows a dash. Display only: the packs and signed records keep their exact text. */
export const dash = (s?: string | null) => (s ?? "").replace(/ - /g, " — ");
