import { Children, isValidElement } from "react";
import { NAV } from "@/components/shell/nav";
import { cn } from "@/lib/utils";

/** sidebar group names: the shell already shows them, so an eyebrow that only names the group adds nothing */
const GROUPS = new Set(NAV.map((g) => g.group.toLowerCase()));

/** plain text of a node (strings and numbers, recursively; icons and other empty elements give "") */
function textOf(node: React.ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement(node)) return textOf((node.props as { children?: React.ReactNode }).children);
  return "";
}

/** The page-specific part of an eyebrow: "Assurance" -> null, "Assurance · Translate agent" -> "Translate agent". */
function eyebrowRest(eyebrow: React.ReactNode): string | null {
  const parts = textOf(eyebrow)
    .split(/[·|/]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const rest = parts.filter((p) => !GROUPS.has(p.toLowerCase()));
  return rest.length ? rest.join(" · ") : null;
}

/** the eyebrow's icon, if it starts with one (<><Languages /> Assurance · …</>) */
function eyebrowIcon(eyebrow: React.ReactNode): React.ReactNode {
  const kids = isValidElement(eyebrow) ? Children.toArray((eyebrow.props as { children?: React.ReactNode }).children) : [];
  return kids.find((k) => isValidElement(k) && typeof k.type !== "string" && textOf(k) === "") ?? null;
}

/**
 * Page header - compact and editorial, NOT a banner (no coloured block, no hero image; the page's signature visual
 * carries the drama). Row 1: the H1 (26/36) with the meta chips on its line, the actions aligned to that line on the
 * right. Row 2: one 14/21 line of purpose. The shell's band and sidebar already name the group, so an ``eyebrow``
 * that only repeats it is not shown; a page-specific eyebrow ("Assurance · Translate agent") becomes a neutral chip
 * on the title row. data-slot hooks: page-header, page-heading, page-eyebrow, page-title, page-meta,
 * page-description, page-actions.
 */
export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  meta,
  className,
}: {
  /** a group name alone is dropped (the shell shows it); anything more becomes a chip on the title row */
  eyebrow?: React.ReactNode;
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  /** small chips on the title row (state, counts) */
  meta?: React.ReactNode;
  className?: string;
}) {
  const rest = eyebrow ? eyebrowRest(eyebrow) : null;
  const chips = rest || meta;
  return (
    <header data-slot="page-header" className={cn("flex flex-wrap items-start justify-between gap-x-8 gap-y-3 pb-[22px]", className)}>
      <div
        data-slot="page-heading"
        className="grid min-w-0 flex-[1_1_420px] animate-fade-up grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3.5"
      >
        <h1 data-slot="page-title" className="col-start-1 row-start-1 text-[26px] leading-9 font-semibold tracking-[-0.022em] text-fg">
          {title}
        </h1>
        {chips && (
          // the first chip row (24 px) sits centred on the 36 px title line; extra rows flow below
          <div data-slot="page-meta" className="col-start-2 row-start-1 mt-1.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1.5">
            {rest && (
              <span
                data-slot="page-eyebrow"
                className="inline-flex h-6 items-center gap-1.5 rounded-full bg-tint/[.045] px-2.5 text-[12px] font-medium whitespace-nowrap text-fg-2 ring-1 ring-tint/[.09] ring-inset [&_svg]:size-3.5 [&_svg]:text-fg-3"
              >
                {eyebrowIcon(eyebrow)}
                {rest}
              </span>
            )}
            {meta}
          </div>
        )}
        {description && (
          <p data-slot="page-description" className="col-span-2 row-start-2 mt-1 max-w-[900px] text-[14px] leading-[21px] text-fg-2">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div data-slot="page-actions" className="flex min-h-9 shrink-0 animate-fade-in flex-wrap items-center gap-2">
          {actions}
        </div>
      )}
    </header>
  );
}

/** "Synthetic data" disclosure chip (every page that shows label data carries it once). */
export function SyntheticChip({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1.5 rounded-full border border-gold-line bg-gold-soft px-2.5 text-[11.5px] font-medium text-gold-2",
        className,
      )}
      title="All products, labels and regulatory notices in this prototype are synthetic."
    >
      <i className="size-1.5 rounded-full bg-gold" />
      Synthetic demo data
    </span>
  );
}
