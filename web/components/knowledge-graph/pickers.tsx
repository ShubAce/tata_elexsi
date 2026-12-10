"use client";

import * as Popover from "@radix-ui/react-popover";
import { Command } from "cmdk";
import { Check, ChevronsUpDown, Crosshair, Languages, Search, Shapes, Tag } from "lucide-react";
import { useMemo, useState } from "react";
import { cn } from "@/lib/utils";
import { KIND, LEGEND, type Kind } from "./kinds";
import type { BomElement, GraphResponse, VariantRow } from "./types";

const TRIGGER =
  "group flex h-9 min-w-0 cursor-pointer items-center gap-2.5 rounded-[10px] border border-line-2 bg-raised/70 pr-2.5 pl-3 text-[13.5px] text-fg transition-[border-color,background-color,box-shadow] hover:border-line-3 hover:bg-raised data-[state=open]:border-accent-line data-[state=open]:shadow-[0_0_0_3px_var(--color-accent-soft)] disabled:cursor-wait disabled:opacity-60";

const LIST =
  "max-h-[min(380px,52vh)] overflow-y-auto overscroll-contain p-1.5 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:pt-2.5 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:tracking-[.07em] [&_[cmdk-group-heading]]:text-fg-4 [&_[cmdk-group-heading]]:uppercase";

const ITEM =
  "flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-fg-2 data-[selected=true]:bg-tint/[.06] data-[selected=true]:text-fg";

function PickerShell({
  trigger,
  placeholder,
  children,
  width,
  label,
  disabled,
}: {
  trigger: React.ReactNode;
  placeholder: string;
  children: (close: () => void) => React.ReactNode;
  width: number;
  label: string;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button type="button" className={TRIGGER} aria-label={label} disabled={disabled}>
          {trigger}
          <ChevronsUpDown className="size-3.5 shrink-0 text-fg-3 group-hover:text-fg-2" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={6}
          className="z-50 origin-[var(--radix-popover-content-transform-origin)] animate-pop-in overflow-hidden rounded-xl border border-line-2 bg-overlay shadow-overlay outline-none"
          style={{ width: `min(${width}px, calc(100vw - 24px))` }}
        >
          <Command loop>
            <div className="flex items-center gap-2.5 border-b border-line px-3.5">
              <Search className="size-4 shrink-0 text-fg-3" />
              <Command.Input autoFocus placeholder={placeholder} className="h-11 w-full bg-transparent text-[14px] text-fg outline-none placeholder:text-fg-4" />
            </div>
            <Command.List className={LIST}>
              <Command.Empty className="px-3 py-8 text-center text-[13px] text-fg-3">No match.</Command.Empty>
              {children(() => setOpen(false))}
            </Command.List>
          </Command>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/* ------------------------------------------------------------------------------------------------ variants */
export function VariantPicker({
  variants,
  value,
  onChange,
  disabled,
}: {
  variants: VariantRow[];
  value: string;
  onChange: (v: string) => void;
  disabled?: boolean;
}) {
  const cur = variants.find((v) => v.variant_id === value);
  const groups = useMemo(() => {
    const m = new Map<string, VariantRow[]>();
    for (const v of variants) m.set(v.sku, [...(m.get(v.sku) ?? []), v]);
    return Array.from(m.entries());
  }, [variants]);
  return (
    <PickerShell
      label="Choose a label variant"
      width={400}
      placeholder={`Search ${variants.length} label variants…`}
      disabled={disabled}
      trigger={
        <>
          <Tag className="size-4 shrink-0 text-fg-3" />
          <span className="min-w-0 truncate">
            {cur ? (
              <>
                <span className="mono text-[13px] font-medium">{cur.sku}</span>
                <span className="text-fg-3"> · {cur.market} · {cur.pack_name}</span>
              </>
            ) : (
              value
            )}
          </span>
          {cur && <span className="mono rounded-md bg-tint/[.06] px-1.5 text-[11.5px] leading-5 text-fg-2 ring-1 ring-line">{cur.latest}</span>}
        </>
      }
    >
      {(close) =>
        groups.map(([sku, rows]) => (
          <Command.Group key={sku} heading={`${sku} · ${rows[0].size ?? ""}`}>
            {rows.map((v) => (
              <Command.Item
                key={v.variant_id}
                value={`${v.variant_id} ${v.market} ${v.pack_name} ${v.part_no ?? ""}`}
                onSelect={() => {
                  onChange(v.variant_id);
                  close();
                }}
                className={ITEM}
              >
                <span className="mono w-7 shrink-0 text-[12px] font-semibold text-fg">{v.market}</span>
                <span className="w-16 shrink-0 text-fg">{v.pack_name}</span>
                <span className="mono min-w-0 flex-1 truncate text-[12px] text-fg-3">{v.part_no}</span>
                <span className="mono text-[11.5px] text-fg-3">{v.latest}</span>
                <Check className={cn("size-4 shrink-0 text-accent-2", v.variant_id === value ? "opacity-100" : "opacity-0")} />
              </Command.Item>
            ))}
          </Command.Group>
        ))
      }
    </PickerShell>
  );
}

/* ------------------------------------------------------------------------------------------------ elements */
function section(e: BomElement): string {
  if (!e.printed) return "Whole-label requirements";
  if (e.slot === "symbols") return "Symbol row";
  if (e.slot === "lang_block" || e.slot?.startsWith("lang")) return "Language block";
  return "Label fields";
}
const SECTIONS = ["Label fields", "Language block", "Symbol row", "Whole-label requirements"];

export function ElementPicker({
  elements,
  value,
  onChange,
  disabled,
}: {
  elements: BomElement[];
  value: string;
  onChange: (v: string) => void;
  disabled?: boolean;
}) {
  const groups = useMemo(
    () => SECTIONS.map((s) => [s, elements.filter((e) => section(e) === s)] as const).filter(([, l]) => l.length > 0),
    [elements],
  );
  return (
    <PickerShell
      label="Choose a printed element"
      width={460}
      placeholder={`Search ${elements.length} elements of this label…`}
      disabled={disabled || elements.length === 0}
      trigger={
        <>
          <Crosshair className="size-4 shrink-0 text-gold-2" />
          <span className="mono min-w-0 truncate text-[13px] font-medium">{value}</span>
        </>
      }
    >
      {(close) =>
        groups.map(([name, rows]) => (
          <Command.Group key={name} heading={name}>
            {rows.map((e) => (
              <Command.Item
                key={e.element_id}
                value={`${e.element_id} ${e.type} ${e.rendered}`}
                onSelect={() => {
                  onChange(e.element_id);
                  close();
                }}
                className={ITEM}
              >
                <span className="mono w-[168px] shrink-0 truncate text-[12.5px] font-medium text-fg">{e.element_id}</span>
                <span className="min-w-0 flex-1 truncate text-[12.5px] text-fg-3">{e.rendered || "—"}</span>
                {e.symbol && <Shapes className="size-3.5 shrink-0 text-series-4" aria-label="renders a symbol" />}
                {e.phrases.length > 0 && <Languages className="size-3.5 shrink-0 text-series-4" aria-label="renders a phrase" />}
                <Check className={cn("size-4 shrink-0 text-accent-2", e.element_id === value ? "opacity-100" : "opacity-0")} />
              </Command.Item>
            ))}
          </Command.Group>
        ))
      }
    </PickerShell>
  );
}

/* ------------------------------------------------------------------------------------------------ legend */
export function Legend({
  counts,
  hidden,
  onToggle,
}: {
  counts: GraphResponse["counts"];
  hidden: Set<Kind>;
  onToggle: (k: Kind) => void;
}) {
  const n = (k: Kind) => (k === "render" ? counts.render + counts.version : (counts[k as keyof typeof counts] ?? 0));
  return (
    <div
      role="group"
      aria-label="Show or hide node types"
      className="flex max-w-full flex-wrap items-center gap-0.5 rounded-[11px] border border-line-2 bg-overlay/85 p-1 shadow-raised backdrop-blur"
    >
      <span
        className="flex h-7 items-center gap-1.5 rounded-[7px] px-2 text-[12px] font-medium text-fg @max-[880px]/canvas:hidden"
        title="The element you are tracing (always shown)"
      >
        <i className={cn("size-2 rounded-[3px]", KIND.focus.dot)} />
        Element
      </span>
      {LEGEND.map((k) => {
        const count = n(k);
        const on = !hidden.has(k);
        return (
          <button
            key={k}
            type="button"
            aria-pressed={on}
            disabled={count === 0}
            onClick={() => onToggle(k)}
            title={count === 0 ? `No ${KIND[k].name.toLowerCase()} for this element` : on ? `Hide ${KIND[k].name.toLowerCase()}` : `Show ${KIND[k].name.toLowerCase()}`}
            className={cn(
              "flex h-7 cursor-pointer items-center gap-1.5 rounded-[7px] px-2 text-[12px] font-medium transition-[color,background-color,transform] duration-150 enabled:active:scale-95 disabled:cursor-default @max-[880px]/canvas:px-1.5",
              on ? "text-fg-2 hover:bg-tint/[.06] hover:text-fg" : "text-fg-4 line-through decoration-fg-4/60 hover:bg-tint/[.04]",
              count === 0 && "text-fg-4 no-underline hover:bg-transparent",
            )}
          >
            <i className={cn("size-2 rounded-[3px] transition-opacity", KIND[k].dot, (!on || count === 0) && "opacity-30")} />
            {KIND[k].name}
            <span className="tnum text-[11px] text-fg-3 @max-[880px]/canvas:hidden">{count}</span>
          </button>
        );
      })}
    </div>
  );
}
