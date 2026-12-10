"use client";

import { Signature } from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";
import { Button } from "./button";
import { Modal } from "./dialog";

export interface Signer {
  role: string;
  name: string;
}

/**
 * Human gate: a simulated electronic signature (signer, meaning, time, hash-chained record) — not Part 11 compliant.
 * ``onSign`` performs the engine call; the dialog closes when it resolves and stays open (showing the error)
 * when it throws.
 */
export function ESignDialog({
  open,
  onOpenChange,
  title,
  meaning,
  signers,
  onSign,
  children,
  confirmLabel = "Sign & approve",
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  title: React.ReactNode;
  /** what the signature means, e.g. "Approve change order CO-0001 for implementation" */
  meaning: React.ReactNode;
  signers: Signer[];
  onSign: () => Promise<unknown>;
  children?: React.ReactNode;
  confirmLabel?: React.ReactNode;
}) {
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const close = (v: boolean) => {
    if (busy) return;
    onOpenChange(v);
    if (!v) {
      setAck(false);
      setErr(null);
    }
  };
  return (
    <Modal
      open={open}
      onOpenChange={close}
      dismissable={!busy}
      icon={<Signature />}
      title={title}
      description={meaning}
      width={540}
      footer={
        <>
          <Button variant="ghost" onClick={() => close(false)} disabled={busy}>
            Cancel
          </Button>
          <Button
            variant="gold"
            loading={busy}
            disabled={!ack}
            onClick={async () => {
              setBusy(true);
              setErr(null);
              try {
                await onSign();
                setBusy(false);
                setAck(false);
                onOpenChange(false);
              } catch (e) {
                setBusy(false);
                setErr(e instanceof Error ? e.message : String(e));
              }
            }}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {children && <div className="mb-4">{children}</div>}
      <div className="space-y-2">
        {signers.map((s) => (
          <div key={s.role + s.name} className="flex items-center gap-3 rounded-lg border border-line bg-tint/[.02] px-3 py-2.5">
            <span className="grid size-8 place-items-center rounded-full bg-[linear-gradient(135deg,#173d6e,#0a1b36)] text-[11.5px] font-semibold text-gold-300 ring-1 ring-gold/30">
              {s.name
                .split(/\s+/)
                .map((w) => w[0])
                .join("")
                .slice(0, 2)
                .toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[13.5px] font-medium text-fg">{s.name}</div>
              <div className="text-[12px] text-fg-3">{s.role}</div>
            </div>
            <span className="text-[12px] text-fg-3">signs now</span>
          </div>
        ))}
      </div>
      <label className="mt-4 flex cursor-pointer items-start gap-3 rounded-lg border border-line-2 px-3 py-3 text-[13.5px] text-fg-2 has-[:checked]:border-gold-line has-[:checked]:bg-gold-soft/50">
        <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} className="mt-0.5 size-4 accent-gold" />
        <span>I have reviewed the evidence and approve. The signature is recorded with my name, its meaning and the time, and chained into the audit ledger.</span>
      </label>
      {err && <div className="mt-3 rounded-lg border border-fail/30 bg-fail-soft px-3 py-2 text-[13px] text-fail-2">{err}</div>}
      <p className={cn("mt-3 text-[12px] leading-snug text-fg-3")}>
        Simulated e-signature for the prototype — no identity verification or re-authentication.
      </p>
    </Modal>
  );
}
