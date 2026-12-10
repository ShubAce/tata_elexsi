import { cn } from "@/lib/utils";

export interface Column<T> {
  key: string;
  header: React.ReactNode;
  align?: "left" | "right" | "center";
  width?: number | string;
  nowrap?: boolean;
  /** render the cell; default = String(row[key]) */
  render?: (row: T, index: number) => React.ReactNode;
  /** emphasise this column (primary text colour, medium weight) */
  strong?: boolean;
  mono?: boolean;
}

/**
 * Dark data table: quiet header, 44 px rows, hairline separators, hover wash, optional row click + selection
 * (pair it with <Sheet> for a detail view). ``bare`` drops the outer border when it sits inside a Card.
 */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  selectedKey,
  maxHeight,
  dense,
  bare,
  empty,
  className,
  rowClassName,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  onRowClick?: (row: T, index: number) => void;
  selectedKey?: string | null;
  maxHeight?: number | string;
  dense?: boolean;
  bare?: boolean;
  empty?: React.ReactNode;
  className?: string;
  rowClassName?: (row: T, index: number) => string | undefined;
}) {
  return (
    <div
      className={cn("relative overflow-auto", !bare && "rounded-lg border border-line bg-card", className)}
      style={maxHeight ? { maxHeight } : undefined}
    >
      <table className="w-full border-separate border-spacing-0 text-left">
        <thead>
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                style={{ width: c.width }}
                className={cn(
                  "sticky top-0 z-[1] h-10 border-b border-line bg-card/95 px-4 text-[12px] font-medium whitespace-nowrap text-fg-3 backdrop-blur",
                  c.align === "right" && "text-right",
                  c.align === "center" && "text-center",
                )}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-4 py-10 text-center text-[13px] text-fg-3">
                {empty ?? "Nothing to show yet."}
              </td>
            </tr>
          )}
          {rows.map((row, i) => {
            const k = rowKey(row, i);
            const selected = selectedKey != null && selectedKey === k;
            return (
              <tr
                key={k}
                onClick={onRowClick ? () => onRowClick(row, i) : undefined}
                className={cn(
                  "group transition-colors",
                  onRowClick && "cursor-pointer",
                  selected ? "bg-accent-soft/60" : "hover:bg-tint/[.025]",
                  rowClassName?.(row, i),
                )}
              >
                {columns.map((c, ci) => (
                  <td
                    key={c.key}
                    className={cn(
                      "border-b border-line/70 px-4 align-middle text-[13.5px] text-fg-2 group-last:border-b-0",
                      dense ? "h-9" : "h-11",
                      c.align === "right" && "text-right tnum",
                      c.align === "center" && "text-center",
                      c.nowrap && "whitespace-nowrap",
                      c.strong && "font-medium text-fg",
                      c.mono && "mono text-[12.5px]",
                      ci === 0 && selected && "shadow-[inset_2px_0_0_var(--color-accent)]",
                    )}
                  >
                    {c.render ? c.render(row, i) : String((row as Record<string, unknown>)[c.key] ?? "")}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
