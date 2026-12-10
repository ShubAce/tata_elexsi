"use client";

import * as Popover from "@radix-ui/react-popover";
import { Command } from "cmdk";
import { Check, ChevronDown, Layers, Search, Ticket } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Pill, verdictTone } from "@/components/ui/pill";
import { Select } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { cap } from "./parts";
import type { PortfolioLabel, Ticket as JobTicketValue } from "./types";

const POPOVER = "z-50 animate-fade-in overflow-hidden rounded-xl border border-line-2 bg-overlay shadow-overlay outline-none";
const LOT_RE = /^[A-Za-z0-9][A-Za-z0-9-]{1,23}$/;

/* ------------------------------------------------------------------------------------ portfolio label */

/** Pick one of the released portfolio labels (thumbnail, market, pack, current version, last verdict). */
export function PortfolioPicker({
  labels,
  current,
  onPick,
  disabled,
}: {
  labels: PortfolioLabel[];
  current: string | null;
  onPick: (variantId: string) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [market, setMarket] = useState("all");
  const markets = useMemo(() => [...new Set(labels.map((l) => l.market))], [labels]);
  const groups = useMemo(
    () => markets.filter((m) => market === "all" || m === market).map((m) => ({ market: m, items: labels.filter((l) => l.market === m) })),
    [labels, markets, market],
  );
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button
          variant="secondary"
          icon={<Layers className="size-4" />}
          trailing={<ChevronDown className="size-3.5 text-fg-3" />}
          disabled={disabled || labels.length === 0}
          aria-label="Inspect a released portfolio label"
        >
          Portfolio label
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} collisionPadding={12} className={POPOVER} style={{ width: "min(470px, calc(100vw - 24px))" }}>
          <Command loop>
            <div className="flex items-center gap-2.5 border-b border-line px-3.5">
              <Search className="size-4 shrink-0 text-fg-3" />
              <Command.Input
                autoFocus
                placeholder={`Search ${labels.length} released labels…`}
                className="h-11 w-full bg-transparent text-[14px] text-fg outline-none placeholder:text-fg-4"
              />
            </div>
            <div role="radiogroup" aria-label="Market" className="flex items-center gap-1 border-b border-line px-2.5 py-2">
              {["all", ...markets].map((m) => (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={market === m}
                  onClick={() => setMarket(m)}
                  className={cn(
                    "h-7 cursor-pointer rounded-md px-2.5 text-[12.5px] font-medium transition-colors",
                    market === m ? "bg-raised text-fg shadow-control ring-1 ring-line-2" : "text-fg-3 hover:bg-tint/[.04] hover:text-fg-2",
                  )}
                >
                  {m === "all" ? "All markets" : m}
                </button>
              ))}
            </div>
            <Command.List className="max-h-[min(400px,52vh)] overflow-y-auto overscroll-contain p-1.5 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:pt-2.5 [&_[cmdk-group-heading]]:pb-1.5 [&_[cmdk-group-heading]]:text-[11.5px] [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:tracking-[.05em] [&_[cmdk-group-heading]]:text-fg-3 [&_[cmdk-group-heading]]:uppercase">
              <Command.Empty className="px-3 py-8 text-center text-[13px] text-fg-3">No released label matches.</Command.Empty>
              {groups.map((g) => (
                <Command.Group key={g.market} heading={`${g.market} · ${g.items.length} labels`}>
                  {g.items.map((l) => (
                    <Command.Item
                      key={l.variant_id}
                      value={`${l.variant_id} ${l.sku} ${l.market} ${l.pack}`}
                      onSelect={() => {
                        onPick(l.variant_id);
                        setOpen(false);
                      }}
                      className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-1.5 data-[selected=true]:bg-tint/[.06]"
                    >
                      <span className="grid h-9 w-[60px] shrink-0 place-items-center overflow-hidden rounded-[4px] bg-paper ring-1 ring-line-2">
                        {l.thumb_url && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={l.thumb_url} alt="" loading="lazy" className="max-h-full max-w-full object-contain" />
                        )}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="mono block truncate text-[12.5px] text-fg">{l.variant_id}</span>
                        <span className="block truncate text-[12px] text-fg-3">
                          {l.sku} · {cap(l.pack)} · {l.latest}
                        </span>
                      </span>
                      {l.verdict && (
                        <Pill tone={verdictTone(l.verdict)} size="sm">
                          {l.verdict}
                        </Pill>
                      )}
                      <Check className={cn("size-4 shrink-0 text-accent-2", current === l.variant_id ? "opacity-100" : "opacity-0")} />
                    </Command.Item>
                  ))}
                </Command.Group>
              ))}
            </Command.List>
          </Command>
          <div className="border-t border-line px-3.5 py-2.5 text-[12px] leading-snug text-fg-3">
            Released labels are checked read-only against their own variant and ERP lot. Nothing is written to the ledger.
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/* ----------------------------------------------------------------------------------------- job ticket */

/** Optional job ticket: the label the operator expects and the work-order lot (mismatches become findings). */
export function JobTicket({
  variants,
  ticket,
  onApply,
  disabled,
  applyLabel,
  note,
  open: openProp,
  onOpenChange,
}: {
  variants: string[];
  ticket: JobTicketValue;
  onApply: (t: JobTicketValue) => void;
  disabled?: boolean;
  applyLabel: string;
  /** shown instead of the form when the ticket does not apply (released labels) */
  note?: string | null;
  /** controlled popover (the refused state opens it) */
  open?: boolean;
  onOpenChange?: (v: boolean) => void;
}) {
  const [openState, setOpenState] = useState(false);
  const open = openProp ?? openState;
  const setOpen = (v: boolean) => {
    setOpenState(v);
    onOpenChange?.(v);
  };
  const [hint, setHint] = useState("");
  const [lot, setLot] = useState("");
  // opened from outside (the refused state): start from the current ticket
  useEffect(() => {
    if (!openProp) return;
    setHint(ticket.variant_hint ?? "");
    setLot(ticket.lot ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openProp]);
  const lotOk = !lot.trim() || LOT_RE.test(lot.trim());
  const set = !!(ticket.variant_hint || ticket.lot);
  const summary = [ticket.variant_hint, ticket.lot].filter(Boolean).join(" · ");
  return (
    <Popover.Root
      open={open}
      onOpenChange={(v) => {
        if (v) {
          setHint(ticket.variant_hint ?? "");
          setLot(ticket.lot ?? "");
        }
        setOpen(v);
      }}
    >
      <Popover.Trigger asChild>
        <button
          type="button"
          disabled={disabled}
          className={cn(
            "group inline-flex h-8 max-w-[300px] min-w-0 cursor-pointer items-center gap-2 rounded-lg border px-2.5 text-[12.5px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
            set ? "border-accent-line bg-accent-soft/50 text-fg" : "border-line-2 text-fg-2 hover:border-line-3 hover:text-fg",
            "data-[state=open]:border-accent-line",
          )}
        >
          <Ticket className={cn("size-3.5 shrink-0", set ? "text-accent-2" : "text-fg-3")} />
          <span className="shrink-0">Job ticket</span>
          {set ? <span className="mono min-w-0 truncate text-[12px] text-accent-2">{summary}</span> : <span className="font-normal text-fg-3">optional</span>}
          <ChevronDown className="size-3.5 shrink-0 text-fg-3" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} collisionPadding={12} className={cn(POPOVER, "p-4")} style={{ width: "min(370px, calc(100vw - 24px))" }}>
          <div className="text-[14px] font-semibold text-fg">Job ticket</div>
          <p className="mt-1 text-[12.5px] leading-relaxed text-fg-3">
            Optional, like the ticket on a print job: the label you expect and the lot on the work order. The Verify agent still reads the artwork
            blind; a mismatch becomes a finding.
          </p>
          {note ? (
            <p className="mt-3 rounded-lg border border-line bg-tint/[.02] px-3 py-2.5 text-[12.5px] leading-snug text-fg-2">{note}</p>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!lotOk) return;
                onApply({ variant_hint: hint || null, lot: lot.trim().toUpperCase() || null });
                setOpen(false);
              }}
            >
              <Select
                label="Expected label"
                value={hint}
                onChange={setHint}
                className="mt-4"
                options={[{ value: "", label: "Identify from the artwork" }, ...variants.map((v) => ({ value: v, label: v }))]}
              />
              <label className="mt-3 block">
                <span className="mb-1.5 block text-[12.5px] font-medium text-fg-3">ERP lot on the work order</span>
                <input
                  value={lot}
                  onChange={(e) => setLot(e.target.value)}
                  placeholder="Read from the label"
                  spellCheck={false}
                  autoComplete="off"
                  aria-invalid={!lotOk}
                  className={cn("field mono uppercase placeholder:normal-case placeholder:font-sans", !lotOk && "border-fail/60")}
                />
              </label>
              {!lotOk && <p className="mt-1.5 text-[12px] text-fail-2">Letters, digits and “-” only (2–24 characters).</p>}
              <div className="mt-4 flex items-center justify-between gap-2">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setHint("");
                    setLot("");
                  }}
                >
                  Clear
                </Button>
                <Button type="submit" variant="primary" size="sm" disabled={!lotOk}>
                  {applyLabel}
                </Button>
              </div>
            </form>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
