import { cn } from "@/lib/utils";

/** Definition list: quiet labels left, values right (details in sheets and side panels). */
export function KeyValue({
  rows,
  className,
  labelWidth = 150,
}: {
  rows: { label: React.ReactNode; value: React.ReactNode; mono?: boolean }[];
  className?: string;
  labelWidth?: number;
}) {
  return (
    <dl className={cn("divide-y divide-line", className)}>
      {rows.map((r, i) => (
        <div key={i} className="grid gap-4 py-2.5 text-[13.5px]" style={{ gridTemplateColumns: `${labelWidth}px minmax(0,1fr)` }}>
          <dt className="text-fg-3">{r.label}</dt>
          <dd className={cn("min-w-0 text-fg", r.mono && "mono text-[12.5px] break-all")}>{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}
