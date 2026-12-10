import { Reveal } from "@/components/ui/reveal";
import { cn } from "@/lib/utils";

/**
 * Eyebrow + H2 (+ lead). The gradient sits on an inner span with box-decoration-clone, so every line of a wrapped
 * heading gets the full white -> grey gradient (not a disabled-looking grey second line). ``data-anchor`` is where a
 * nav click lands.
 */
export function SectionHead({
  eyebrow,
  title,
  children,
  className,
  center = true,
}: {
  eyebrow: string;
  title: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
  center?: boolean;
}) {
  return (
    <Reveal inView className={cn("max-w-[760px]", center && "mx-auto text-center", className)}>
      <div data-anchor className="eyebrow">
        {eyebrow}
      </div>
      <h2 className="mt-3 text-[44px] leading-[1.08] font-semibold tracking-[-0.035em] max-md:text-[32px]">
        <span className="text-gradient box-decoration-clone">{title}</span>
      </h2>
      {children && <p className="mt-4 text-[17px] leading-relaxed text-fg-2">{children}</p>}
    </Reveal>
  );
}
