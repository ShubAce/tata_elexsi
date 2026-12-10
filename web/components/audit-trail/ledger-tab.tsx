"use client";

import { motion } from "motion/react";
import { Check, Search, SearchX, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { type Column, DataTable } from "@/components/ui/data-table";
import { Hash } from "@/components/ui/hash";
import { EmptyState } from "@/components/ui/empty";
import { actorText, tidyLedgerText } from "@/lib/text";
import { cn, fmtInt } from "@/lib/utils";
import { ActorIcon, realIssues } from "./parts";
import type { ChainBlock, Overview } from "./types";

type Who = "all" | "agent" | "human" | "system";
const WHO: { id: Who; label: string }[] = [
  { id: "all", label: "All" },
  { id: "agent", label: "Agents" },
  { id: "human", label: "Humans" },
  { id: "system", label: "System" },
];

/** The full ledger as a filterable table (newest first); a row opens the record inspector. */
export function LedgerTab({
  records,
  overview,
  selectedSeq,
  onOpen,
}: {
  records: ChainBlock[];
  overview: Overview;
  selectedSeq: number | null;
  onOpen: (seq: number) => void;
}) {
  const [events, setEvents] = useState<string[]>([]);
  const [who, setWho] = useState<Who>("all");
  const [q, setQ] = useState("");

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase().replace(/^#/, "");
    return [...records]
      .reverse()
      .filter((r) => (events.length === 0 || (r.event && events.includes(r.event))) && (who === "all" || r.actor_type === who))
      .filter(
        (r) =>
          !needle ||
          String(r.seq) === needle ||
          tidyLedgerText(r.summary).toLowerCase().includes(needle) ||
          r.summary.toLowerCase().includes(needle) ||
          actorText(r.actor).toLowerCase().includes(needle) ||
          (r.event ?? "").toLowerCase().includes(needle) ||
          (r.hash ?? "").startsWith(needle),
      );
  }, [records, events, who, q]);

  const filtered = events.length > 0 || who !== "all" || q.trim() !== "";
  const clear = () => {
    setEvents([]);
    setWho("all");
    setQ("");
  };
  const toggle = (e: string) => setEvents((cur) => (cur.includes(e) ? cur.filter((x) => x !== e) : [...cur, e]));

  const columns: Column<ChainBlock>[] = [
    {
      key: "seq",
      header: "#",
      width: 64,
      render: (r) => <span className="mono tnum text-[12.5px] text-fg-3">#{r.seq}</span>,
    },
    {
      key: "ts",
      header: "Time (UTC)",
      width: 168,
      nowrap: true,
      render: (r) => (
        <span className="tnum text-[13px] text-fg-2">
          <span className="text-fg-3">{r.ts?.slice(0, 10)}</span> {r.ts?.slice(11, 19)}
        </span>
      ),
    },
    {
      key: "event",
      header: "Event",
      width: 170,
      nowrap: true,
      render: (r) => (
        <span className="mono text-[12.5px] text-fg">{r.malformed ? "unreadable line" : r.event}</span>
      ),
    },
    {
      key: "actor",
      header: "Actor",
      width: 220,
      render: (r) => (
        <span className={cn("flex min-w-0 items-center gap-2", r.esign ? "text-fg" : "text-fg-2")}>
          <ActorIcon type={r.actor_type} className="size-3.5 shrink-0 text-fg-3" />
          <span className="truncate">{actorText(r.actor)}</span>
        </span>
      ),
    },
    {
      key: "summary",
      header: "Summary",
      render: (r) => (
        <span className="line-clamp-1 max-w-[560px] text-fg-2" title={tidyLedgerText(r.summary)}>
          {tidyLedgerText(r.summary)}
        </span>
      ),
    },
    {
      key: "verdict",
      header: "Verdict",
      width: 84,
      nowrap: true,
      render: (r) =>
        r.verdict ? (
          <span
            className={cn(
              "text-[11.5px] font-semibold tracking-[.04em]",
              r.verdict === "PASS" ? "text-pass-2" : r.verdict === "FAIL" ? "text-fail-2" : "text-warn-2",
            )}
          >
            {r.verdict}
          </span>
        ) : (
          <span className="text-fg-4">—</span>
        ),
    },
    {
      key: "hash",
      header: "Hash",
      width: 150,
      nowrap: true,
      render: (r) => (r.hash ? <Hash value={r.hash} n={6} className="text-[11.5px] whitespace-nowrap text-fg-3" /> : <span className="text-fg-4">—</span>),
    },
    {
      key: "link",
      header: "Link",
      width: 72,
      align: "center",
      render: (r) =>
        realIssues(r).length === 0 ? (
          <Check className="mx-auto size-4 text-pass-2" strokeWidth={2.4} aria-label="hash and link verified" />
        ) : (
          <X className="mx-auto size-4 text-fail-2" strokeWidth={2.4} aria-label="problem" />
        ),
    },
  ];

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5" role="group" aria-label="Filter by event type">
          {overview.events.map((e) => {
            const on = events.includes(e.event);
            return (
              <button
                key={e.event}
                type="button"
                aria-pressed={on}
                onClick={() => toggle(e.event)}
                className={cn(
                  "inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-full px-2.5 text-[12px] ring-1 ring-inset transition-[background-color,color,box-shadow,scale] duration-150 active:scale-[.97]",
                  on ? "bg-accent-soft text-accent-2 ring-accent-line" : "text-fg-2 ring-line-2 hover:text-fg hover:ring-line-3",
                )}
              >
                <span className="mono">{e.event}</span>
                <span className={cn("tnum", on ? "text-accent-2/80" : "text-fg-3")}>{fmtInt(e.count)}</span>
              </button>
            );
          })}
        </div>
        <div className="flex items-center gap-2">
          <div role="radiogroup" aria-label="Actor type" className="inline-flex gap-0.5 rounded-[9px] bg-tint/[.04] p-0.5 ring-1 ring-line">
            {WHO.map((w) => (
              <button
                key={w.id}
                type="button"
                role="radio"
                aria-checked={who === w.id}
                onClick={() => setWho(w.id)}
                className={cn(
                  "relative h-7 cursor-pointer rounded-[7px] px-2.5 text-[12.5px] font-medium transition-[color,scale] duration-150 active:scale-[.97]",
                  who === w.id ? "text-fg" : "text-fg-3 hover:text-fg-2",
                )}
              >
                {who === w.id && (
                  <motion.span
                    layoutId="ledger-who-pill"
                    aria-hidden
                    className="absolute inset-0 rounded-[7px] bg-raised shadow-control light:bg-card"
                    transition={{ type: "spring", stiffness: 500, damping: 40 }}
                  />
                )}
                <span className="relative">{w.label}</span>
              </button>
            ))}
          </div>
          <label className="relative block w-[260px]">
            <span className="sr-only">Search the ledger</span>
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-3" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search: C1, MTC-PB-3015_EU_BOX, FAIL, #92"
              className="field h-8 pr-8 pl-9 text-[13px]"
            />
            {q && (
              <button
                type="button"
                onClick={() => setQ("")}
                aria-label="Clear search"
                className="absolute top-1/2 right-2 grid size-5 -translate-y-1/2 cursor-pointer place-items-center rounded text-fg-3 hover:text-fg"
              >
                <X className="size-3.5" />
              </button>
            )}
          </label>
        </div>
      </div>
      <DataTable
        bare
        dense
        columns={columns}
        rows={rows}
        rowKey={(r) => String(r.index)}
        selectedKey={selectedSeq != null ? String(records.find((r) => r.seq === selectedSeq)?.index ?? "") : null}
        onRowClick={(r) => r.seq != null && onOpen(r.seq)}
        maxHeight={480}
        empty={
          <EmptyState
            icon={<SearchX />}
            title="No record matches these filters"
            action={
              <Button size="sm" variant="secondary" onClick={clear}>
                Clear filters
              </Button>
            }
            className="py-6"
          >
            The ledger has {fmtInt(records.length)} records — widen the filters or search for a change id, a variant or a verdict.
          </EmptyState>
        }
      />
      <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-[12.5px] text-fg-3">
        <span>
          <span className="tnum text-fg-2">{fmtInt(rows.length)}</span> of <span className="tnum">{fmtInt(records.length)}</span> records ·
          newest first · click a row to inspect it
        </span>
        {filtered && (
          <button type="button" onClick={clear} className="cursor-pointer text-accent-2 hover:underline">
            Clear filters
          </button>
        )}
      </div>
    </div>
  );
}
