import type { Provenance } from "@/lib/types";
import { Pill } from "./pill";

/** Who produced a language-task result (LLM or rules) and which checks it passed. */
export function ProvenancePills({ prov, className }: { prov?: Provenance | null; className?: string }) {
  if (!prov) return null;
  return (
    <div className={`flex flex-wrap gap-1.5 ${className ?? ""}`}>
      {prov.pills.map((p, i) => (
        <Pill key={i} tone={p.tone}>
          {p.text}
        </Pill>
      ))}
    </div>
  );
}
