"use client";

import { RotateCcw } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ThemeToggle } from "@/components/theme/theme";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { ActiveJob } from "./active-job";
import { findNav } from "./nav";
import { usePendingHref } from "./nav-progress";
import { ProviderMenu } from "./provider-menu";
import { useShell } from "./studio-context";

const EASE = [0.22, 1, 0.36, 1] as const;

/**
 * Where the page's own H1 ([data-slot=page-title]) is: ``none`` = not rendered yet (skeleton), ``docked`` = scrolled
 * under the band. ``scrolled``: #studio-scroll is off the top. ``path`` = the route the values were measured on (right
 * after a route change they are stale until the next check).
 */
function useTitleState(pathname: string) {
  const [s, setS] = useState({ path: pathname, scrolled: false, none: false, docked: false });
  useEffect(() => {
    const sc = document.getElementById("studio-scroll");
    if (!sc) return;
    let raf = 0;
    const check = () => {
      raf = 0;
      const title = sc.querySelector<HTMLElement>('[data-slot="page-title"]');
      const top = sc.getBoundingClientRect().top;
      const next = {
        path: pathname,
        scrolled: sc.scrollTop > 1,
        none: !title,
        docked: !!title && title.getBoundingClientRect().bottom < top + 6,
      };
      setS((p) => (p.path === next.path && p.scrolled === next.scrolled && p.none === next.none && p.docked === next.docked ? p : next));
    };
    const schedule = () => {
      if (!raf) raf = requestAnimationFrame(check);
    };
    sc.addEventListener("scroll", schedule, { passive: true });
    const mo = new MutationObserver(schedule); // the page swaps skeleton -> header when its data arrives
    mo.observe(sc, { childList: true, subtree: true });
    check();
    return () => {
      sc.removeEventListener("scroll", schedule);
      mo.disconnect();
      if (raf) cancelAnimationFrame(raf);
    };
  }, [pathname]);
  return s;
}

/**
 * The content part of the header band. Same height as the brand cell and under the same hairline; its inner box has
 * the page's geometry (scrollbar gutter + centred 1440 px column + 32 px padding), so the breadcrumb starts where the
 * page title and the cards start, and the last action ends where the cards end.
 * The breadcrumb names the page only when the page cannot: while a clicked route loads (after 100 ms, with a spinner),
 * until the new page's header has rendered, and once its H1 has scrolled under the band (the title "docks" here). At
 * rest the H1 right below says it, so the band stays quiet - no repeated title. (On a full page load the skeleton
 * phase shows no crumb: it would only flash in and out.)
 */
export function Topbar() {
  const pending = usePendingHref();
  const pathname = usePathname();
  const waiting = pending !== null && pending !== pathname;
  const item = findNav(waiting && pending ? pending : pathname);
  const { setResetOpen } = useShell();
  const t = useTitleState(pathname);
  const [navigated, setNavigated] = useState(false);
  useEffect(() => {
    if (waiting) setNavigated(true);
  }, [waiting]);
  const fresh = t.path === pathname;
  // after a click, keep naming the page until its header is on screen (no gap between "loading" and "loaded")
  const loading = navigated && (!fresh || t.none);
  const show = !!item && (waiting || loading || (fresh && t.docked));

  return (
    <header className="relative z-20 flex h-[var(--band)] shrink-0 pr-[var(--gutter)]">
      <div className="sh-bandbox flex min-w-0 items-center justify-between gap-6">
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center text-[13.5px] leading-none">
          <AnimatePresence initial={false}>
            {show && item && (
              <motion.span
                key="crumb"
                initial={{ opacity: 0, y: 5 }}
                animate={{ opacity: 1, y: 0, transition: { duration: 0.22, ease: EASE, delay: waiting ? 0.1 : 0 } }}
                exit={{ opacity: 0, y: -3, transition: { duration: 0.12 } }}
                className="flex min-w-0 items-center"
              >
                <AnimatePresence initial={false} mode="popLayout">
                  <motion.span
                    key={item.href}
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, transition: { duration: 0.08 } }}
                    transition={{ duration: 0.2, ease: EASE }}
                    className="flex min-w-0 items-center"
                    aria-current="page"
                  >
                    <span className="shrink-0 text-fg-3">{item.group}</span>
                    <span aria-hidden className="mx-2.5 text-fg-4">
                      /
                    </span>
                    <item.icon className="mr-2 size-4 shrink-0 text-accent-2" strokeWidth={1.8} />
                    <span className="truncate font-medium text-fg">{item.label}</span>
                  </motion.span>
                </AnimatePresence>
                {waiting && <Spinner className="ml-2.5 size-3 shrink-0 text-fg-3" />}
              </motion.span>
            )}
          </AnimatePresence>
        </nav>
        <div className="sh-enter flex shrink-0 items-center gap-1.5">
          <ActiveJob />
          <ProviderMenu />
          <ThemeToggle />
          <span aria-hidden className="mx-1.5 h-4 w-px bg-line-2" />
          <Button variant="ghost" size="sm" className="-mr-2.5" icon={<RotateCcw className="size-3.5" />} onClick={() => setResetOpen(true)}>
            Reset demo
          </Button>
        </div>
      </div>
      {/* once scrolled, content dissolves just before the hairline (same plane background, masked) */}
      <span
        aria-hidden
        data-on={t.scrolled || undefined}
        className="sh-plane sh-scrollfade pointer-events-none absolute top-full right-[var(--gutter)] left-0 h-5"
      />
    </header>
  );
}
