"use client";

import Link from "next/link";
import { ArrowRight, GitCommitHorizontal } from "lucide-react";
import { Pill } from "@/components/ui/pill";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import type { Tone } from "@/lib/types";
import { cn, fmtSec } from "@/lib/utils";
import type { Change, ChangeStatus } from "./types";

// one wording across the Studio: implemented changes are "awaiting release" until RA + QA e-sign (gate 3)
const STATUS: Record<ChangeStatus, { word: string; tone: Tone; title: string }> = {
  open: { word: "Open", tone: "neutral", title: "Not implemented in this demo state" },
  implemented: { word: "Awaiting release", tone: "info", title: "Awaiting release (RA + QA e-signatures)" },
  done: { word: "Released", tone: "pass", title: "Released after RA + QA e-signatures (simulated)" },
};

function coWord(s?: string | null) {
  if (!s) return "not in register";
  if (s === "APPROVAL INVALID") return "approval invalid";
  return s.toLowerCase();
}

export function ChangesCard({ changes, className }: { changes: Change[]; className?: string }) {
  const done = changes.filter((c) => c.status === "done").length;
  return (
    <section className={cn("card flex h-full min-w-0 flex-col", className)} aria-label="Change requests">
      <header className="flex items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <h2 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">Change requests</h2>
          <p className="mt-0.5 text-[13px] leading-snug text-fg-3">QMS change orders in this demo · act on the page shown</p>
        </div>
        <span className="tnum shrink-0 pt-1 text-[12.5px] text-fg-3">
          {done} / {changes.length} released
        </span>
      </header>
      <Stagger as="ul" inView step={0.07} delay={0.1} className="mt-3 flex-1 divide-y divide-line px-5">
        {changes.map((c) => {
          const st = STATUS[c.status];
          return (
            <StaggerItem as="li" key={c.id} className="flex gap-3.5 py-3.5">
              <span
                className={cn(
                  "mono mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg text-[12px] font-semibold ring-1",
                  c.status === "open" ? "bg-tint/[.04] text-fg-2 ring-line-2" : "bg-accent-soft text-accent-2 ring-accent-line",
                )}
              >
                {c.id}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-3">
                  <span className="min-w-0 text-[13.5px] leading-5 font-medium text-fg">{c.title}</span>
                  <Pill tone={st.tone} size="sm" className="mt-px shrink-0" title={st.title}>
                    {st.word}
                  </Pill>
                </div>
                <div className="mt-1 truncate text-[12.5px] text-fg-3">
                  <span className="mono text-fg-2">{c.change_order}</span> · {coWord(c.co_status)} · {c.trigger}
                </div>
                <div className="mt-2 flex items-center justify-between gap-3 text-[12.5px]">
                  <span className="tnum text-fg-3">
                    {c.status === "open" ? (
                      "Not implemented in this demo state"
                    ) : (
                      <>
                        <GitCommitHorizontal className="mr-1 inline size-3.5 -translate-y-px text-fg-4" />
                        {c.variants ?? "–"} label{c.variants === 1 ? "" : "s"} · {fmtSec(c.machine_s)} machine time
                      </>
                    )}
                  </span>
                  <Link
                    href={c.href}
                    className="group/link inline-flex shrink-0 items-center gap-1 rounded-md font-medium text-accent-2 outline-none hover:text-fg focus-visible:ring-2 focus-visible:ring-accent"
                  >
                    {c.page}
                    <ArrowRight className="size-3.5 transition-transform group-hover/link:translate-x-0.5" />
                  </Link>
                </div>
              </div>
            </StaggerItem>
          );
        })}
      </Stagger>
    </section>
  );
}
