import { cn } from "@/lib/utils";

/** Option cards in a radio group (e.g. choose a regulatory notice or a demo prompt). */
export function Segmented<V extends string>({
  value,
  onChange,
  options,
  className,
  size = "md",
}: {
  value: V;
  onChange: (v: V) => void;
  options: { value: V; label: React.ReactNode; hint?: React.ReactNode; icon?: React.ReactNode }[];
  className?: string;
  size?: "sm" | "md";
}) {
  return (
    <div role="radiogroup" className={cn("flex flex-wrap gap-2", className)}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={cn(
              "flex cursor-pointer items-start gap-2.5 rounded-[10px] border text-left transition-all [&_svg]:size-4",
              size === "md" ? "px-3.5 py-2.5 text-[13.5px]" : "px-3 py-1.5 text-[13px]",
              on
                ? "border-accent-line bg-accent-soft text-fg shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-accent)_8%,transparent)]"
                : "border-line-2 bg-tint/[.02] text-fg-2 hover:border-line-3 hover:bg-tint/[.04]",
            )}
          >
            {o.icon && <span className={cn("mt-0.5", on ? "text-accent-2" : "text-fg-3")}>{o.icon}</span>}
            <span className="min-w-0">
              <span className="block font-medium">{o.label}</span>
              {o.hint && <span className="mt-0.5 block text-[12px] text-fg-3">{o.hint}</span>}
            </span>
          </button>
        );
      })}
    </div>
  );
}
