import { cn } from "@/lib/utils";

/** Proportion bar (parts of a whole) with a 2 px gap between parts and a legend that carries the numbers. */
export function SegBar({
  parts,
  className,
  height = 10,
  legend = true,
}: {
  parts: { label: string; value: number; color: string }[];
  className?: string;
  height?: number;
  legend?: boolean;
}) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  return (
    <div className={cn("w-full", className)}>
      <div className="flex w-full gap-[2px] overflow-hidden rounded-full" style={{ height }}>
        {parts
          .filter((p) => p.value > 0)
          .map((p) => (
            <div
              key={p.label}
              title={`${p.label}: ${p.value}`}
              className="h-full first:rounded-l-full last:rounded-r-full"
              style={{ width: `${(100 * p.value) / total}%`, background: p.color }}
            />
          ))}
      </div>
      {legend && (
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12.5px]">
          {parts.map((p) => (
            <span key={p.label} className="inline-flex items-center gap-2 text-fg-2">
              <i className="size-2 rounded-[3px]" style={{ background: p.color }} />
              {p.label}
              <b className="tnum font-semibold text-fg">{p.value}</b>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
