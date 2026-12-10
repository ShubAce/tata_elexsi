import { useId } from "react";
import { cn } from "@/lib/utils";

/** LabelTwin mark: a gold label and its cyan digital twin on a midnight tile. */
export function LogoMark({ size = 28, className }: { size?: number; className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={className} aria-hidden>
      <defs>
        <linearGradient id={`bg${id}`} x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop stopColor="#173D6E" />
          <stop offset="1" stopColor="#0A1B36" />
        </linearGradient>
        <linearGradient id={`gd${id}`} x1="7" y1="10" x2="20" y2="26" gradientUnits="userSpaceOnUse">
          <stop stopColor="#FFD56B" />
          <stop offset="1" stopColor="#F4A90C" />
        </linearGradient>
      </defs>
      <rect x="0.5" y="0.5" width="31" height="31" rx="8.5" fill={`url(#bg${id})`} stroke="rgba(150,180,225,.3)" />
      <rect x="12.2" y="5.6" width="12.6" height="15.6" rx="2.6" stroke="#22B8F0" strokeWidth="1.6" />
      <rect x="7.2" y="10.4" width="12.6" height="15.6" rx="2.6" fill={`url(#gd${id})`} />
      <rect x="9.7" y="14.2" width="7.6" height="1.7" rx=".85" fill="#0A1B36" fillOpacity=".8" />
      <rect x="9.7" y="17.6" width="5.6" height="1.7" rx=".85" fill="#0A1B36" fillOpacity=".55" />
      <rect x="9.7" y="21" width="6.6" height="1.7" rx=".85" fill="#0A1B36" fillOpacity=".4" />
    </svg>
  );
}

export function Wordmark({ className, sub = "Studio" }: { className?: string; sub?: string | null }) {
  return (
    <span className={cn("flex items-baseline gap-1.5 leading-none", className)}>
      <span className="text-[15px] font-semibold tracking-[-0.015em] text-fg">LabelTwin</span>
      {sub && <span className="text-[12px] font-medium text-fg-3">{sub}</span>}
    </span>
  );
}
