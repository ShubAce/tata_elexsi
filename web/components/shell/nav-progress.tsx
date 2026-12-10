"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { mutate } from "swr";
import { apiGet } from "@/lib/api";
import { cn } from "@/lib/utils";
import { NAV_FLAT, PAGE_DATA } from "./nav";

const PendingCtx = createContext<string | null>(null);

/* ---------------------------------------------------------------- page-data warming */
const warmedAt = new Map<string, number>();
/** Fetch a page's first-render data into the SWR cache (at most every 15 s per key). Pages revalidate on mount. */
export function warmPage(pathname: string) {
  const keys = PAGE_DATA[pathname];
  if (!keys) return;
  const now = Date.now();
  for (const key of keys) {
    if (now - (warmedAt.get(key) ?? 0) < 15000) continue;
    warmedAt.set(key, now);
    apiGet(key)
      .then((data) => mutate(key, data, { revalidate: false }))
      .catch(() => warmedAt.delete(key));
  }
}

/* ---------------------------------------------------------------- route-code warming (dev server only) */
const WARM_KEY = "labeltwin.warm";

/**
 * `next dev` compiles a route the first time it is requested, so the first click on each page used to wait for a
 * compile. Once per tab session, when the browser is idle, request every studio route in the background (one at a
 * time, body read to the end) so each is compiled before anyone clicks it. Production needs none of this: the layout
 * is static and the nav links prefetch complete routes. Skipped for automated browsers (screenshot tooling waits for
 * network idle) unless localStorage "labeltwin.warm" = "force".
 */
async function warmRoutes() {
  try {
    if (navigator.webdriver && localStorage.getItem(WARM_KEY) !== "force") return;
    if (sessionStorage.getItem(WARM_KEY)) return;
    sessionStorage.setItem(WARM_KEY, "1");
  } catch {
    return;
  }
  for (const { href } of NAV_FLAT) {
    if (href === window.location.pathname) continue;
    try {
      const res = await fetch(href, { credentials: "same-origin", cache: "no-store" });
      await res.text();
    } catch {}
  }
}

/**
 * The pathname the user just clicked, before the new route has committed (null when idle).
 * Navigation chrome uses ``usePendingHref() ?? usePathname()`` so the active item moves on click, not seconds later.
 */
export function usePendingHref() {
  return useContext(PendingCtx);
}

/**
 * Watches same-origin link clicks (capture phase) and exposes the pending pathname until the route changes. Also the
 * one place that warms what a tab switch needs: page data (on hover / focus of a link, and once for every page when
 * idle) and, in development, the route code (once per tab session).
 */
export function NavPendingProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [pending, setPending] = useState<string | null>(null);

  useEffect(() => setPending(null), [pathname]);
  useEffect(() => {
    if (!pending) return;
    const t = setTimeout(() => setPending(null), 15000); // safety net (failed / cancelled navigation)
    return () => clearTimeout(t);
  }, [pending]);
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin || url.pathname === window.location.pathname) return;
      if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/files/")) return;
      setPending(url.pathname);
    };
    const onPop = () => setPending(null);
    // intent: pointer over / keyboard focus on a nav link -> warm that page's data before the click lands
    const onIntent = (e: Event) => {
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin === window.location.origin && url.pathname !== window.location.pathname) warmPage(url.pathname);
    };
    document.addEventListener("click", onClick, true);
    document.addEventListener("pointerover", onIntent, true);
    document.addEventListener("focusin", onIntent, true);
    window.addEventListener("popstate", onPop);
    // once per session, when the browser is idle: warm every page's data so first visits open complete; in
    // development also the route code (see warmRoutes)
    const w = window as Window & { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number };
    const idle = (cb: () => void) => (w.requestIdleCallback ? w.requestIdleCallback(cb, { timeout: 4000 }) : window.setTimeout(cb, 2500));
    const pages = Object.keys(PAGE_DATA);
    const timers: number[] = [];
    timers.push(
      window.setTimeout(() => {
        pages.forEach((path, i) => timers.push(window.setTimeout(() => idle(() => warmPage(path)), i * 350)));
        if (process.env.NODE_ENV === "development") {
          timers.push(window.setTimeout(() => idle(() => void warmRoutes()), pages.length * 350 + 500));
        }
      }, 2500),
    );
    return () => {
      timers.forEach((t) => window.clearTimeout(t));
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("pointerover", onIntent, true);
      document.removeEventListener("focusin", onIntent, true);
      window.removeEventListener("popstate", onPop);
    };
  }, []);

  return <PendingCtx.Provider value={pending}>{children}</PendingCtx.Provider>;
}

/**
 * Thin accent line while a route loads; completes and fades when it commits. By default it runs along the top of the
 * window; the studio frame places it on its band hairline (``className``).
 */
export function NavProgress({ className }: { className?: string }) {
  const pending = usePendingHref();
  const [state, setState] = useState<"idle" | "loading" | "done">("idle");
  const prev = useRef<string | null>(null);

  useEffect(() => {
    const was = prev.current;
    prev.current = pending;
    if (pending) {
      setState("loading");
      return;
    }
    if (was) {
      setState("done");
      const t = setTimeout(() => setState("idle"), 420);
      return () => clearTimeout(t);
    }
  }, [pending]);

  return (
    <div aria-hidden className={cn("pointer-events-none fixed inset-x-0 top-0 z-[70] h-[2px] overflow-hidden", className)}>
      <AnimatePresence>
        {state !== "idle" && (
          <motion.div
            key="nav-progress"
            className="h-full origin-left rounded-r-full bg-[linear-gradient(90deg,var(--color-accent),var(--color-accent-2))]"
            initial={{ scaleX: 0.04, opacity: 1 }}
            animate={
              state === "loading"
                ? { scaleX: 0.86, transition: { duration: 2.4, ease: [0.08, 0.72, 0.2, 1] } }
                : { scaleX: 1, transition: { duration: 0.18, ease: "easeOut" } }
            }
            exit={{ opacity: 0, transition: { duration: 0.24, delay: 0.05 } }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
