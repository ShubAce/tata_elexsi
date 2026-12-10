import { cn } from "@/lib/utils";

type Variant = "default" | "lit" | "gold" | "ghost" | "inset";
const VARIANT: Record<Variant, string> = {
  default: "card",
  lit: "card-lit",
  gold: "card-gold",
  ghost: "rounded-lg border border-line",
  inset: "rounded-lg bg-canvas/60 border border-line",
};
const PAD = { none: "", sm: "p-4", md: "p-5", lg: "p-6" } as const;

/**
 * Card - the basic container. Header (icon, eyebrow, title, description, actions) is optional.
 * variant: default | lit (hero/focus) | gold (the ONE signature element of a view) | ghost | inset
 * interactive: adds the shared hover affordance (.card-hover) - use on cards that open something.
 */
export function Card({
  title,
  description,
  eyebrow,
  icon,
  actions,
  children,
  className,
  bodyClassName,
  pad = "md",
  variant = "default",
  interactive = false,
  id,
}: {
  title?: React.ReactNode;
  description?: React.ReactNode;
  eyebrow?: React.ReactNode;
  icon?: React.ReactNode;
  actions?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  pad?: keyof typeof PAD;
  variant?: Variant;
  /** hover affordance (border brightens, soft accent ring) for cards that are clickable / open a drawer */
  interactive?: boolean;
  id?: string;
}) {
  const hasHeader = title || description || actions || eyebrow;
  return (
    <section id={id} className={cn(VARIANT[variant], "relative min-w-0", interactive && "card-hover", className)}>
      {hasHeader && (
        <header className={cn("flex items-start justify-between gap-4", pad === "none" ? "px-5 pt-4 pb-3" : "px-5 pt-4")}>
          <div className="flex min-w-0 items-start gap-3">
            {icon && (
              <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-fg-2 ring-1 ring-line [&_svg]:size-4">
                {icon}
              </span>
            )}
            <div className="min-w-0">
              {eyebrow && <div className="eyebrow mb-1">{eyebrow}</div>}
              {title && <h3 className="text-[14.5px] leading-6 font-semibold tracking-[-0.01em] text-fg">{title}</h3>}
              {description && <p className="mt-0.5 text-[13px] leading-snug text-fg-3">{description}</p>}
            </div>
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn(PAD[pad], hasHeader && pad !== "none" && "pt-4", bodyClassName)}>{children}</div>
    </section>
  );
}
