import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

/** Native select, styled for dark (robust with keyboard, screen readers and Playwright). */
export function Select({
  value,
  onChange,
  options,
  label,
  className,
  id,
  disabled,
}: {
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
  label?: React.ReactNode;
  className?: string;
  id?: string;
  disabled?: boolean;
}) {
  return (
    <label className={cn("block", className)}>
      {label && <span className="mb-1.5 block text-[12.5px] font-medium text-fg-3">{label}</span>}
      <span className="relative block">
        <select id={id} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} className="field cursor-pointer appearance-none pr-9">
          {options.map((o) => (
            <option key={o.value} value={o.value} className="bg-overlay text-fg">
              {o.label}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-fg-3" />
      </span>
    </label>
  );
}
