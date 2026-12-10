"use client";

import { Anchor, ArrowDown, FileCheck, FingerprintPattern, Info, Link as LinkIcon, Signature, UserCheck } from "lucide-react";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { MeterList } from "@/components/ui/meter";
import { Skeleton } from "@/components/ui/skeleton";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { tidyLedgerText } from "@/lib/text";
import { cn, fmtInt, fmtUtc } from "@/lib/utils";
import { hex } from "./parts";
import type { SignaturesResp } from "./types";

function initials(name: string) {
  const clean = name.replace(/\s*\([^)]*\)/g, "").trim();
  const tokens = clean.split(/\s+/);
  const acr = tokens.find((t) => /^[A-Z]{2,3}$/.test(t));
  return (acr ?? `${tokens[0]?.[0] ?? "?"}${tokens[1]?.[0] ?? ""}`).toUpperCase();
}

const BINDS = [
  { icon: Signature, title: "Signature manifest", text: "signer, role, meaning and UTC time" },
  { icon: FileCheck, title: "Artefact hashes", text: "sha256 of every signed label PDF, text or rule delta" },
  { icon: LinkIcon, title: "Ledger record", text: "hashed together with the previous record's hash" },
  { icon: Anchor, title: "Anchor file", text: "seq + hash written to a second file" },
];

/** Every human e-signature in the ledger, as signature manifests, plus what a signature binds. */
export function ESignTab({ data, onOpen }: { data?: SignaturesResp; onOpen: (seq: number) => void }) {
  if (!data) {
    return (
      <div className="grid grid-cols-12 gap-4">
        <Skeleton className="col-span-8 h-72 rounded-lg max-xl:col-span-12" />
        <Skeleton className="col-span-4 h-72 rounded-lg max-xl:col-span-12" />
      </div>
    );
  }
  return (
    <div className="grid grid-cols-12 items-stretch gap-4">
      <Card
        className="col-span-8 flex flex-col max-xl:col-span-12"
        bodyClassName="flex min-h-0 flex-1 flex-col"
        pad="none"
        icon={<UserCheck />}
        title="Signature manifests"
        description={`${fmtInt(data.count)} e-signatures, newest first · ${fmtInt(data.anchored)} of ${fmtInt(data.count)} anchored · click one to inspect its record`}
      >
        {data.count === 0 ? (
          <EmptyState icon={<Signature />} title="No e-signatures yet">
            Approvals on Reg-Watch, Prompt-to-Label and Translation QA add signed records here.
          </EmptyState>
        ) : (
          <Stagger as="ul" step={0.05} className="max-h-[520px] flex-1 divide-y divide-line overflow-y-auto border-t border-line">
            {data.signatures.map((s) => (
              <StaggerItem as="li" key={s.seq}>
                <button
                  type="button"
                  onClick={() => onOpen(s.seq)}
                  className="grid w-full cursor-pointer grid-cols-[minmax(0,230px)_minmax(0,1fr)_auto] items-start gap-5 px-5 py-3.5 text-left transition-colors hover:bg-tint/[.03] focus-visible:bg-tint/[.04] focus-visible:outline-none active:bg-tint/[.05]"
                >
                  <span className="flex min-w-0 items-center gap-3">
                    <span className="grid size-9 shrink-0 place-items-center rounded-full bg-[linear-gradient(135deg,color-mix(in_srgb,var(--color-accent)_16%,transparent),color-mix(in_srgb,var(--color-tint)_3%,transparent))] text-[11.5px] font-semibold text-fg ring-1 ring-line-2">
                      {initials(s.signed_by)}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-[13.5px] font-medium text-fg">{s.signed_by}</span>
                      <span className="block truncate text-[12.5px] text-fg-3">{s.role ?? "—"}</span>
                    </span>
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-[13.5px] text-fg">{tidyLedgerText(s.meaning) || "—"}</span>
                    {/* what was signed (change order / change, object) - the meaning is on the line above, not repeated */}
                    <span className="block truncate text-[12.5px] text-fg-2" title={tidyLedgerText(s.what)}>
                      {s.signs ?? tidyLedgerText(s.what)}
                    </span>
                    {s.bound > 0 && (
                      <span className="mt-0.5 block text-[12px] text-fg-3">
                        binds {fmtInt(s.bound)} {s.bound_kind}
                        {s.bound === 1 || s.bound_kind?.endsWith("text") || s.bound_kind?.endsWith("delta") ? "" : " hashes"}
                      </span>
                    )}
                  </span>
                  <span className="flex flex-col items-end gap-1 text-right">
                    <span className="tnum text-[12.5px] whitespace-nowrap text-fg-2">{fmtUtc(s.signed_at)}</span>
                    <span className="flex items-center gap-2">
                      <span className="mono text-[11.5px] text-fg-3">
                        #{s.seq} · {hex(s.hash)}
                      </span>
                      <span
                        className={cn(
                          "inline-flex h-5 items-center gap-1 rounded-full px-1.5 text-[11px] font-medium ring-1 ring-inset [&_svg]:size-3",
                          s.anchored && s.hash_ok ? "bg-accent-soft text-accent-2 ring-accent/30" : "bg-fail-soft text-fail-2 ring-fail/30",
                        )}
                      >
                        <Anchor /> {s.anchored && s.hash_ok ? "anchored" : "not anchored"}
                      </span>
                    </span>
                  </span>
                </button>
              </StaggerItem>
            ))}
          </Stagger>
        )}
        <p className="mt-auto flex items-start gap-2.5 border-t border-line px-5 py-3.5 text-[12.5px] leading-snug text-fg-3">
          <Info className="mt-px size-4 shrink-0 text-fg-3" strokeWidth={1.8} aria-hidden />
          {data.note}
        </p>
      </Card>

      <Card
        className="col-span-4 h-full max-xl:col-span-12"
        icon={<FingerprintPattern />}
        title="What a signature binds"
        description="Change any of it and the chain or the anchor file disagrees."
      >
        <Stagger as="ol" step={0.07} delay={0.1}>
          {BINDS.map((b, i) => (
            <StaggerItem as="li" key={b.title}>
              <div className="flex items-start gap-3 rounded-lg bg-tint/[.02] px-3 py-2.5 ring-1 ring-line">
                <b.icon className="mt-0.5 size-4 shrink-0 text-accent-2" strokeWidth={1.8} />
                <span className="min-w-0">
                  <span className="block text-[13px] font-medium text-fg">{b.title}</span>
                  <span className="block text-[12.5px] leading-snug text-fg-3">{b.text}</span>
                </span>
              </div>
              {i < BINDS.length - 1 && <ArrowDown className="mx-auto my-1 size-3.5 text-fg-3" aria-hidden />}
            </StaggerItem>
          ))}
        </Stagger>
        {data.by_role.length > 0 && (
          <div className="mt-5">
            <div className="label-xs mb-3">Signatures by role</div>
            <MeterList items={data.by_role.map((r) => ({ label: r.role, value: r.count }))} />
          </div>
        )}
      </Card>
    </div>
  );
}
