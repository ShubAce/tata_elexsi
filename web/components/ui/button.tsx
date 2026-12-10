import * as React from "react";
import { cn } from "@/lib/utils";
import { Spinner } from "./spinner";

type Variant = "primary" | "gold" | "accent" | "secondary" | "ghost" | "outline" | "danger";
type Size = "xs" | "sm" | "md" | "lg";

/**
 * primary   - light button (the default main action, Vercel/Linear style)
 * gold      - THE signature action of a view (max one per page: approve, run the hero flow)
 * accent    - cyan, for "run AI / analyse" actions
 * secondary - raised surface + hairline
 * ghost / outline / danger
 */
const VARIANT: Record<Variant, string> = {
  primary:
    "bg-fg text-fg-inverse hover:bg-fg/90 shadow-control",
  gold:
    "text-on-gold bg-[linear-gradient(180deg,var(--color-gold-300)_0%,var(--color-gold-500)_100%)] shadow-[inset_0_1px_0_rgb(255_255_255/.45),0_0_0_1px_color-mix(in_srgb,var(--color-gold-500)_65%,transparent),0_10px_28px_-12px_color-mix(in_srgb,var(--color-gold-500)_60%,transparent)] hover:brightness-[1.07]",
  accent:
    "text-on-accent bg-accent hover:brightness-110 shadow-glow-accent",
  secondary:
    "bg-raised text-fg border border-line-2 hover:border-line-3 hover:bg-raised-2 shadow-control",
  ghost: "text-fg-2 hover:text-fg hover:bg-tint/[.05]",
  outline: "border border-line-2 text-fg-2 hover:text-fg hover:border-line-3 hover:bg-tint/[.03]",
  danger: "text-white bg-fail/90 hover:bg-fail shadow-[inset_0_1px_0_rgb(255_255_255/.2)]",
};
const SIZE: Record<Size, string> = {
  xs: "h-7 px-2.5 text-[12.5px] gap-1.5 rounded-md",
  sm: "h-8 px-3 text-[13px] gap-1.5 rounded-lg",
  md: "h-9 px-3.5 text-[13.5px] gap-2 rounded-[9px]",
  lg: "h-11 px-5 text-[14.5px] gap-2.5 rounded-[11px]",
};

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: React.ReactNode;
  /** trailing element, e.g. <Kbd>⌘K</Kbd> or an arrow icon */
  trailing?: React.ReactNode;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", loading, icon, trailing, className, children, disabled, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        "inline-flex items-center justify-center font-medium whitespace-nowrap transition-[background,border-color,color,box-shadow,filter,transform] duration-150 select-none",
        "disabled:cursor-not-allowed disabled:opacity-50 enabled:active:scale-[.97] cursor-pointer [&_svg]:shrink-0",
        VARIANT[variant],
        SIZE[size],
        className,
      )}
      {...rest}
    >
      {loading ? <Spinner className="size-4" /> : icon}
      {children}
      {trailing}
    </button>
  );
});
