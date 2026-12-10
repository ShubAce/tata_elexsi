"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { toast } from "sonner";
import { Callout } from "@/components/ui/callout";
import { Dropzone } from "@/components/ui/dropzone";
import { ApiError, apiUpload } from "@/lib/api";
import { EASE } from "./choreo";
import { RichText } from "./findings-card";
import { Token, plural } from "./segments";
import type { QaView } from "./types";

const SAMPLE: [number, string, string][] = [
  [0, "job", "TJ-2026-031"],
  [0, "target_langs", "[de, fr, it, es, ja]"],
  [0, "phrases", ""],
  [1, "PH-WARN-RBP", ""],
  [2, "source", "Do not exceed the rated burst pressure …"],
  [2, "target", ""],
  [3, "de", "Den Nennberstdruck (RBP) von {rbp} atm …"],
  [3, "fr", "Ne pas dépasser la pression de rupture …"],
  [3, "ja", "定格破裂圧（RBP）{rbp} atmを超え …"],
];

/** Upload a translation job (YAML): dropzone + the structure the engine expects; an invalid file says why. */
export function UploadPanel({ onChecked, notice }: { onChecked: (v: QaView) => void; notice?: React.ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<{ name: string; message: string; problems: string[] } | null>(null);

  const onFile = async (f: File) => {
    setBusy(true);
    setErr(null);
    try {
      const fd = new FormData();
      fd.append("file", f);
      const v = await apiUpload<QaView>("/api/translation-qa/upload", fd);
      toast.success(`${f.name} checked`, {
        description: `${v.verdict} · ${plural(v.errors, "error")} on ${plural(v.pairs_checked, "pair")} · ${(v.machine_ms / 1000).toFixed(2)} s`,
      });
      onChecked(v);
    } catch (e) {
      const d = e instanceof ApiError ? (e.detail as { problems?: string[] } | null) : null;
      const problems = (d?.problems ?? []).filter(Boolean);
      setErr({ name: f.name, message: e instanceof Error ? e.message : String(e), problems });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-12 gap-x-8 gap-y-5 px-5 py-5">
      <div className="col-span-12 flex flex-col gap-4 lg:col-span-7">
        {notice}
        <Dropzone
          accept=".yaml,.yml,text/yaml,application/x-yaml"
          onFile={onFile}
          busy={busy}
          title="Drop a translation job (YAML)"
          hint="Checked by the same 10 rules and the termbase in force · max 512 KB · held in memory only"
          className="min-h-62 flex-1"
        />
        <AnimatePresence initial={false}>
        {err && (
          <motion.div
            key={err.name + err.message}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4, transition: { duration: 0.15 } }}
            transition={{ duration: 0.3, ease: EASE }}
          >
          <Callout tone="fail" title={err.problems.length ? `${err.name} is not a valid translation job` : `${err.name} was not checked`}>
            {err.problems.length > 1 ? (
              <ul className="list-disc space-y-0.5 pl-5">
                {err.problems.slice(0, 6).map((p) => (
                  <li key={p}>
                    <RichText text={p} />
                  </li>
                ))}
              </ul>
            ) : (
              <RichText className="text-fg" text={err.problems[0] ?? err.message} />
            )}
            <span className="mt-1 block text-[12.5px] text-fg-3">Fix the file and drop it again — nothing was stored.</span>
          </Callout>
          </motion.div>
        )}
        </AnimatePresence>
      </div>
      <div className="col-span-12 lg:col-span-5">
        <div className="label-xs mb-2.5">Expected structure</div>
        <pre className="mono overflow-x-auto rounded-xl border border-line bg-canvas px-4 py-3.5 text-[12.5px] leading-[1.75] text-fg-2">
          {SAMPLE.map(([depth, k, v], i) => (
            <div key={i} className="whitespace-pre">
              {"  ".repeat(depth)}
              <span className="text-fg">{k}</span>
              <span className="text-fg-3">:</span>
              {v && " "}
              {v &&
                v.split(/(\{\w+\})/).map((p, j) =>
                  /^\{\w+\}$/.test(p) ? (
                    <Token key={j} className="text-[1em]">
                      {p}
                    </Token>
                  ) : (
                    <span key={j}>{p}</span>
                  ),
                )}
            </div>
          ))}
        </pre>
        <p className="mt-3 text-[12.5px] leading-relaxed text-fg-3">
          Same structure as <span className="mono text-fg-2">data/demo_translations/*.yaml</span>. Every{" "}
          <Token>{"{placeholder}"}</Token> must survive translation unchanged — values come from master data at compile time.
        </p>
      </div>
    </div>
  );
}
