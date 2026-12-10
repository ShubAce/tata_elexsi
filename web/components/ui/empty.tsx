import { cn } from "@/lib/utils";

export function EmptyState({
  icon,
  title,
  children,
  action,
  className,
}: {
  icon?: React.ReactNode;
  title: React.ReactNode;
  children?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center px-6 py-12 text-center", className)}>
      {icon && (
        <span className="mb-4 grid size-12 place-items-center rounded-xl bg-[radial-gradient(circle_at_50%_0%,color-mix(in_srgb,var(--color-accent)_18%,transparent),transparent_70%)] text-accent-2 ring-1 ring-line-2 [&_svg]:size-5">
          {icon}
        </span>
      )}
      <div className="text-[15px] font-semibold text-fg">{title}</div>
      {children && <p className="mt-1.5 max-w-md text-[13.5px] leading-relaxed text-fg-3">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
