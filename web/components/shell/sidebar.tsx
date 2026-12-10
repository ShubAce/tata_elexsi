"use client";

import * as T from "@radix-ui/react-tooltip";
import { Info, PanelLeft, Search, Shield, ShieldCheck, ShieldX } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Kbd } from "@/components/ui/kbd";
import { StatusDot } from "@/components/ui/status-dot";
import { cn, fmtInt } from "@/lib/utils";
import { LogoMark, Wordmark } from "./logo";
import { NAV } from "./nav";
import { usePendingHref } from "./nav-progress";
import { useShell } from "./studio-context";

/** layout spring for the active pill (DESIGN.md s10) */
const GLIDE = { type: "spring", stiffness: 520, damping: 42, mass: 0.9 } as const;
const EASE = [0.22, 1, 0.36, 1] as const;

const TIP =
  "z-[60] max-w-[300px] animate-fade-in rounded-lg border border-line-2 bg-overlay px-3 py-2 text-[12.5px] leading-snug text-fg-2 shadow-overlay";

/** hover = a lighter step of the active pill's material (card), in both themes */
const HOVER = "hover:bg-card/60 hover:text-fg";

/**
 * Tooltip that opens only while ``on`` (nav labels need one only in the collapsed rail). Always mounted, so collapsing
 * never re-mounts a link (which would restart the active pill's glide); a hover made while it was off never pops it
 * open later.
 */
function RailTip({
  on,
  content,
  children,
  side = "right",
}: {
  on: boolean;
  content: React.ReactNode;
  children: React.ReactElement;
  side?: "right" | "bottom";
}) {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [on]);
  return (
    <T.Root open={on && open} onOpenChange={(o) => setOpen(on && o)}>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content side={side} sideOffset={side === "right" ? 14 : 8} collisionPadding={8} className={TIP}>
          {content}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}

/**
 * The sidebar column of the one-plane shell. Its top cell is the left end of the header band (the band hairline runs
 * under it); below, the column is a translucent shade of the plane with one hairline on its right.
 * Every glyph (logo, search icon, nav icons, footer icons, rail button) is centred on x = 32 in both widths, so
 * collapsing (240 -> 64 px) only fades the labels - nothing jumps. The search field sits on the page title's line.
 * The active pill, the search field and the hover are made of the cards' material (bg-card), so the selected tab
 * reads as part of the page it opens. Geometry and states: DESIGN.md s4.
 */
export function Sidebar() {
  const pending = usePendingHref();
  const committed = usePathname();
  const pathname = pending ?? committed; // optimistic: the active item moves on click, not when the route commits
  const { collapsed, setCollapsed, setPaletteOpen, state, stateDown } = useShell();
  const openChanges = new Set((state?.changes ?? []).filter((c) => c.status === "open").map((c) => c.id));

  const ledgerOk = !!state?.ledger.ok;
  // offline wins over the last known ledger state (DESIGN.md s4): that state is kept only as secondary text (tooltip)
  const ledger = stateDown
    ? { text: "Engine offline", icon: Shield, glyph: "text-fg-3", dot: "bg-warn", right: "retrying" }
    : state
      ? ledgerOk
        ? { text: "Ledger intact", icon: ShieldCheck, glyph: "text-fg-3", dot: "bg-pass", right: `${fmtInt(state.ledger.count)} records` }
        : { text: "Ledger broken", icon: ShieldX, glyph: "text-fail-2", dot: "bg-fail", right: `${fmtInt(state.ledger.count)} records` }
      : { text: "Ledger", icon: Shield, glyph: "text-fg-4", dot: "bg-fg-4", right: "…" };
  const ledgerTip = stateDown
    ? `The LabelTwin engine (API) is not answering · retrying${state ? ` · last known: ${ledgerOk ? "ledger intact" : "ledger broken"}, ${fmtInt(state.ledger.count)} records` : ""}`
    : state
      ? `${ledger.text} · ${fmtInt(state.ledger.count)} hash-chained records`
      : "Ledger";

  return (
    <T.Provider delayDuration={80} skipDelayDuration={300}>
      <aside aria-label="Studio navigation" className="sh-side relative flex h-dvh shrink-0 flex-col overflow-hidden">
        {/* brand cell = the left end of the header band */}
        <div className="sh-enter flex h-[var(--band)] shrink-0 items-center pr-3 pl-[18px]">
          <Link href="/" title="About LabelTwin" className="flex min-w-0 items-center gap-[7px] rounded-lg">
            <LogoMark size={28} className="shrink-0" />
            <Wordmark className="sh-fade whitespace-nowrap" />
          </Link>
          <RailTip
            on={!collapsed}
            side="bottom"
            content={
              <span className="flex items-center gap-2">
                Collapse sidebar <Kbd>Ctrl B</Kbd>
              </span>
            }
          >
            <button
              type="button"
              onClick={() => setCollapsed(true)}
              tabIndex={collapsed ? -1 : undefined}
              aria-label="Collapse sidebar"
              aria-keyshortcuts="Control+B"
              className="sh-fade sh-snap ml-auto grid size-7 shrink-0 cursor-pointer place-items-center rounded-md text-fg-3 transition-colors hover:bg-tint/[.06] hover:text-fg"
            >
              <PanelLeft className="size-4" strokeWidth={1.75} />
            </button>
          </RailTip>
        </div>

        {/* the column */}
        <div className="sh-col flex min-h-0 flex-1 flex-col">
          {/* 30 px under the band: the search field is centred on the page title's line (y = 98) */}
          <div className="shrink-0 px-3 pt-[30px]">
            <RailTip
              on={collapsed}
              content={
                <span className="flex items-center gap-2">
                  <b className="font-medium text-fg">Search or jump to</b> <Kbd>Ctrl K</Kbd>
                </span>
              }
            >
              <button
                type="button"
                onClick={() => setPaletteOpen(true)}
                aria-label="Search or jump to (Ctrl K)"
                aria-keyshortcuts="Control+K"
                className="sh-search flex h-8 w-full cursor-pointer items-center gap-2 overflow-hidden rounded-[9px] pr-1.5 pl-[11px] text-[13px] text-fg-3 transition-[border-color,background-color,color] duration-150 hover:text-fg-2"
              >
                <Search className="size-4 shrink-0" strokeWidth={1.9} />
                <span className="sh-fade flex-1 text-left whitespace-nowrap">Search or jump to</span>
                <Kbd className="sh-fade shrink-0 whitespace-nowrap">Ctrl K</Kbd>
              </button>
            </RailTip>
          </div>

          <nav className="mt-2 min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-3 pb-3" aria-label="Studio">
            {NAV.map((g) => (
              <div key={g.group} className="mt-3.5 first:mt-0">
                {/* z-[1] on everything an item shows: the gliding pill passes UNDER labels, never over them */}
                <div className="relative flex h-7 items-end pb-[6px] pl-[11px]">
                  <span className="sh-fade relative z-[1] text-[12px] font-medium tracking-[.005em] whitespace-nowrap text-fg-3">{g.group}</span>
                  <span aria-hidden className="sh-unfade absolute bottom-[13px] left-[12px] z-[1] h-px w-4 bg-line-3" />
                </div>
                <ul className="space-y-0.5">
                  {g.items.map((it) => {
                    const active = pathname === it.href || pathname.startsWith(it.href + "/");
                    const change = it.change && openChanges.has(it.change) ? it.change : null;
                    const ledgerAlarm = it.href === "/audit-trail" && !!state && !ledgerOk; // quiet when intact (the footer says so)
                    return (
                      <li key={it.href}>
                        <RailTip
                          on={collapsed}
                          content={
                            <span>
                              <b className="font-medium text-fg">{it.label}</b>
                              {change && <span className="text-accent-2"> · change {change} open</span>}
                              <span className="mt-0.5 block text-fg-3">{it.blurb}</span>
                            </span>
                          }
                        >
                          <Link
                            href={it.href}
                            prefetch
                            aria-current={active ? "page" : undefined}
                            className={cn(
                              "sh-link group relative flex h-[34px] items-center rounded-[9px] pr-2 pl-[11px] text-[13.5px] font-medium tracking-[-0.003em] transition-colors duration-150",
                              active ? "text-fg" : cn("text-fg-2", HOVER),
                            )}
                          >
                            {active && (
                              <motion.span layoutId="sh-nav-pill" transition={GLIDE} className="sh-pill absolute inset-0 rounded-[9px]">
                                <span className="sh-tick absolute top-1/2 left-0 h-3.5 w-[3px] -translate-y-1/2 rounded-r-full" />
                              </motion.span>
                            )}
                            <it.icon
                              className={cn(
                                "relative z-[1] size-[18px] shrink-0 transition-colors duration-150",
                                active ? "text-accent-2" : "text-fg-3 group-hover:text-fg-2",
                              )}
                              strokeWidth={1.75}
                            />
                            <span className="sh-fade relative z-[1] ml-3 flex-1 whitespace-nowrap">{it.label}</span>
                            {/* the open change request this page carries out (the cockpit lists C1-C3): pops in when the
                                engine reports it, shrinks away once the change is implemented */}
                            <AnimatePresence initial={false}>
                              {change && (
                                <motion.span
                                  key={change}
                                  initial={{ opacity: 0, scale: 0.6 }}
                                  animate={{ opacity: 1, scale: 1 }}
                                  exit={{ opacity: 0, scale: 0.6 }}
                                  transition={{ duration: 0.22, ease: EASE }}
                                  className="relative z-[1] ml-2 grid"
                                >
                                  <span
                                    title={`Change request ${change} is open: carry it out here`}
                                    className="sh-fade mono grid h-[18px] place-items-center rounded-[5px] bg-accent-soft px-[5px] text-[10.5px] font-medium text-accent-2 ring-1 ring-accent-line ring-inset"
                                  >
                                    {change}
                                  </span>
                                </motion.span>
                              )}
                            </AnimatePresence>
                            {/* rail: the tag becomes a dot on the icon */}
                            {change && <span aria-hidden className="sh-unfade sh-dot absolute top-[6px] left-[26px] z-[1] size-[7px] rounded-full bg-accent" />}
                            {ledgerAlarm && (
                              <>
                                <span className="sh-fade relative z-[1] ml-2 grid size-[18px] place-items-center">
                                  <StatusDot tone="fail" live />
                                </span>
                                <span aria-hidden className="sh-unfade sh-dot absolute top-[6px] left-[26px] z-[1] size-[7px] rounded-full bg-fail" />
                              </>
                            )}
                          </Link>
                        </RailTip>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </nav>

          {/* system: no box - an inset divider (it never touches the column hairline), then rows on the icon axis */}
          <div className="shrink-0 px-3 pt-1 pb-2.5">
            <div aria-hidden className="mx-3 mb-2 h-px bg-line-2" />
            <RailTip on={collapsed} content={ledgerTip}>
              <Link
                href="/audit-trail"
                prefetch
                title={collapsed ? undefined : ledgerTip}
                className={cn("sh-link group relative flex h-8 items-center rounded-[9px] pr-2 pl-[11px] text-[13px] text-fg-2 transition-colors", HOVER)}
              >
                <span className="relative grid size-[18px] shrink-0 place-items-center">
                  <ledger.icon className={cn("size-4", ledger.glyph)} strokeWidth={1.75} />
                  <span aria-hidden className={cn("sh-dot absolute -top-px -right-px size-[7px] rounded-full", ledger.dot)} />
                </span>
                <span className="sh-fade ml-3 flex-1 whitespace-nowrap">{ledger.text}</span>
                <span className={cn("sh-fade tnum text-[12px] whitespace-nowrap", state && !stateDown && !ledgerOk ? "text-fail-2" : "text-fg-3")}>{ledger.right}</span>
              </Link>
            </RailTip>
            <RailTip on={collapsed} content="Synthetic data · a prototype for Tata Elxsi Teliport S4">
              <div
                tabIndex={collapsed ? 0 : -1}
                title={collapsed ? undefined : "All products, labels and regulatory notices are synthetic: a prototype for Tata Elxsi Teliport S4"}
                className="flex h-8 items-center rounded-[9px] pr-2 pl-[11px] text-[13px] outline-none"
              >
                <span className="grid size-[18px] shrink-0 place-items-center text-fg-3">
                  <Info className="size-4" strokeWidth={1.75} />
                </span>
                <span className="sh-fade ml-3 flex-1 whitespace-nowrap text-fg-2">Synthetic data</span>
                <span className="sh-fade text-[12px] whitespace-nowrap text-fg-3">Teliport S4</span>
              </div>
            </RailTip>
            <div className="relative mt-1 h-8">
              <p className="sh-fade absolute inset-0 flex items-center pl-[11px] text-[12px] whitespace-nowrap text-fg-3">
                Team Praise · IIT Kharagpur
              </p>
              <RailTip
                on={collapsed}
                content={
                  <span className="flex items-center gap-2">
                    Expand sidebar <Kbd>Ctrl B</Kbd>
                  </span>
                }
              >
                <button
                  type="button"
                  onClick={() => setCollapsed(false)}
                  tabIndex={collapsed ? undefined : -1}
                  aria-label="Expand sidebar"
                  aria-keyshortcuts="Control+B"
                  className="sh-unfade absolute top-0 left-[4px] grid size-8 cursor-pointer place-items-center rounded-md text-fg-3 transition-colors hover:bg-tint/[.06] hover:text-fg"
                >
                  <PanelLeft className="size-4 rotate-180" strokeWidth={1.75} />
                </button>
              </RailTip>
            </div>
          </div>
        </div>
        {/* the column hairline: starts under the band, so the band is never cut (T junction) */}
        <span aria-hidden className="sh-vline" />
      </aside>
    </T.Provider>
  );
}
