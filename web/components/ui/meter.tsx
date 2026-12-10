import { cn } from "@/lib/utils";

/** Labelled horizontal bars (share of a whole, coverage, per-class recall). Colour = one hue; value always printed. */
export function MeterList({
  items,
  max,
  color = "var(--color-accent)",
  format = (v: number) => String(v),
  className,
}: {
  items: { label: React.ReactNode; value: number; hint?: React.ReactNode; color?: string }[];
  max?: number;
  color?: string;
  format?: (v: number) => React.ReactNode;
  className?: string;
}) {
  const top = max ?? Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className={cn("space-y-3", className)}>
      {items.map((it, i) => (
        <li key={i}>
          <div className="mb-1.5 flex items-baseline justify-between gap-3 text-[13px]">
            <span className="min-w-0 truncate text-fg-2">{it.label}</span>
            <span className="tnum shrink-0 font-medium text-fg">
              {format(it.value)}
              {it.hint && <span className="ml-1.5 font-normal text-fg-3">{it.hint}</span>}
            </span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-tint/[.06]">
            <div
              className="h-full rounded-full transition-[width] duration-700 ease-out"
              style={{ width: `${Math.max(1.5, (100 * it.value) / top)}%`, background: it.color ?? color }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}
