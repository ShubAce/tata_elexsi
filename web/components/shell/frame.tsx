"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { NavProgress, usePendingHref } from "./nav-progress";
import { Sidebar } from "./sidebar";
import { useShell } from "./studio-context";
import { Topbar } from "./topbar";

/**
 * The studio frame - "one plane". The sidebar and the content are ONE surface (no inset panel): a single 52 px header
 * band runs the full width (brand cell | page context + actions) under one hairline, and one vertical hairline marks
 * the sidebar column below it, so the two lines meet in a T. Cards sit straight on the plane.
 * Geometry and states live in globals.css ("Studio shell"); the sidebar state is html[data-sidebar].
 *
 * Contract for pages: render inside the centred max-w-[1440px] column (32 px side padding) of #studio-scroll, the
 * scroll container. It starts UNDER the band and nothing in it is sticky, so a scroll offset needs no top-bar height.
 */
export function Frame({ children }: { children: React.ReactNode }) {
  const pending = usePendingHref();
  const pathname = usePathname();
  const waiting = pending !== null && pending !== pathname;
  const root = useRef<HTMLDivElement>(null);
  useScrollbarGutter(root);
  useSidebarShortcut();

  return (
    <div ref={root} data-shell="studio" className="sh-plane relative flex h-dvh overflow-hidden">
      <Sidebar />
      <div className="relative flex min-w-0 flex-1 flex-col">
        <Topbar />
        {/* the route-loading line runs along the band hairline, out of the T junction */}
        <NavProgress className="absolute inset-x-0 top-[calc(var(--band)_-_1px)] z-30" />
        <main
          id="studio-scroll"
          data-pending={waiting || undefined}
          aria-busy={waiting || undefined}
          className="min-h-0 flex-1 overflow-y-auto [scrollbar-gutter:stable]"
        >
          <div className="sh-page">{children}</div>
        </main>
      </div>
      {/* the one band hairline, full width (drawn out of the T junction on first paint) */}
      <span aria-hidden className="sh-hline" />
    </div>
  );
}

/**
 * The band reserves the scroll container's scrollbar width (--gutter) so its inner box matches the page column
 * exactly. 10 px is Chrome with the studio's scrollbar style; other browsers / overlay scrollbars are measured.
 */
function useScrollbarGutter(root: React.RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const el = document.getElementById("studio-scroll");
    const frame = root.current;
    if (!el || !frame) return;
    const measure = () => frame.style.setProperty("--gutter", `${Math.max(0, el.offsetWidth - el.clientWidth)}px`);
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [root]);
}

/** Ctrl / Cmd + B collapses or expands the sidebar (not while typing). */
function useSidebarShortcut() {
  const { collapsed, setCollapsed } = useShell();
  const cur = useRef(collapsed);
  useEffect(() => {
    cur.current = collapsed;
  }, [collapsed]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "b") return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      e.preventDefault();
      setCollapsed(!cur.current);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setCollapsed]);
}
