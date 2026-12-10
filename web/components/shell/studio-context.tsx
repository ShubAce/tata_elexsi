"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Toaster } from "sonner";
import { useTheme } from "@/components/theme/theme";
import { PROVIDER_KEY, ProviderContext, useApi } from "@/lib/api";
import type { DemoState } from "@/lib/types";
import { SIDEBAR_KEY } from "./prefs";

let resizeTimer = 0;
let resizeEnd: ((e: TransitionEvent) => void) | null = null;

/**
 * Applies the sidebar state to the DOM. Width and label fades are CSS keyed on html[data-sidebar] (set before the first
 * paint by SIDEBAR_SCRIPT). While the column animates, the frame carries data-resizing: the page is laid out ONCE at
 * its final width and slides with the column, instead of re-flowing (wall, graph canvas, charts) on every frame.
 * ``animate = false`` (syncing the stored state) applies it without any transition.
 */
function applySidebar(collapsed: boolean, animate: boolean) {
  const html = document.documentElement;
  const next = collapsed ? "collapsed" : "expanded";
  const cur = html.dataset.sidebar === "collapsed" ? "collapsed" : "expanded";
  const frame = document.querySelector<HTMLElement>("[data-shell]");
  if (cur !== next && frame) {
    const side = frame.querySelector<HTMLElement>(".sh-side");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (animate && !reduce && side) {
      window.clearTimeout(resizeTimer);
      if (resizeEnd) side.removeEventListener("transitionend", resizeEnd);
      const done = () => {
        window.clearTimeout(resizeTimer);
        if (resizeEnd) side.removeEventListener("transitionend", resizeEnd);
        resizeEnd = null;
        delete frame.dataset.resizing;
      };
      resizeEnd = (e) => {
        if (e.target === side && e.propertyName === "width") done();
      };
      side.addEventListener("transitionend", resizeEnd);
      resizeTimer = window.setTimeout(done, 700); // safety net (interrupted transition)
      frame.dataset.resizing = "";
    } else if (!animate) {
      frame.dataset.instant = "";
      requestAnimationFrame(() => requestAnimationFrame(() => delete frame.dataset.instant));
    }
  }
  html.dataset.sidebar = next;
}

interface Shell {
  collapsed: boolean;
  setCollapsed: (v: boolean) => void;
  paletteOpen: boolean;
  setPaletteOpen: (v: boolean | ((o: boolean) => boolean)) => void;
  resetOpen: boolean;
  setResetOpen: (v: boolean) => void;
  /** the last state the engine sent (kept while it is offline: show it only as secondary text then) */
  state?: DemoState;
  /**
   * the engine (API) is not answering: the latest state request failed (at once on first load, after 2.5 s of failed
   * retries once it has answered). The shell says "offline · retrying" and keeps the last values as secondary text.
   */
  stateDown: boolean;
}

const ShellContext = createContext<Shell | null>(null);

export function useShell() {
  const s = useContext(ShellContext);
  if (!s) throw new Error("useShell outside StudioProviders");
  return s;
}

/**
 * Demo state shared by the shell (ledger, providers, open changes); refreshes every 15 s and after actions. If the
 * engine does not answer, it retries after 2, 4, then every 8 s (SWR's default back-off grows to minutes, and the
 * interval refresh pauses while a request is failing), so the shell recovers within seconds of an API restart.
 */
export function useDemoState() {
  return useApi<DemoState>("/api/system/state", {
    refreshInterval: 15000,
    onErrorRetry: (_err, _key, _config, revalidate, { retryCount }) => {
      setTimeout(() => void revalidate({ retryCount }), Math.min(8000, 2000 * 2 ** Math.max(0, retryCount - 1)));
    },
  });
}

export function StudioProviders({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsedState] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [provider, setProviderState] = useState("");
  const { data: state, error } = useDemoState();
  // based on the LATEST request (SWR keeps the last data when a refresh fails): an outage after the first answer shows
  // too. With data on screen, one failed refresh that the 2 s retry repairs does not flash "offline".
  const failing = !!error;
  const [failingLong, setFailingLong] = useState(false);
  useEffect(() => {
    setFailingLong(false);
    if (!failing) return;
    const t = window.setTimeout(() => setFailingLong(true), 2500);
    return () => window.clearTimeout(t);
  }, [failing]);
  const stateDown = failing && (!state || failingLong); // SWR keeps retrying (2, 4, then every 8 s): it recovers by itself

  useEffect(() => {
    let stored = false;
    try {
      stored = localStorage.getItem(SIDEBAR_KEY) === "collapsed";
    } catch {}
    setCollapsedState(stored);
    applySidebar(stored, false);
  }, []);
  const setCollapsed = useCallback((v: boolean) => {
    setCollapsedState(v);
    try {
      localStorage.setItem(SIDEBAR_KEY, v ? "collapsed" : "expanded");
    } catch {}
    applySidebar(v, true);
  }, []);

  // provider: the choice made in this tab while it is still offered, else the engine's default. The API remembers
  // every choice (POST /api/system/llm -> out/llm/settings.json), so the default IS the last choice from any tab or
  // session; without one it is Gemini while its key works, else local Gemma 4. No per-browser copy any more: one
  // saved before Gemini existed would have kept an old browser on the slower model.
  const ids = state?.providers.map((p) => p.id).join(",");
  useEffect(() => {
    if (!state) return;
    const valid = state.providers.map((p) => p.id);
    setProviderState((cur) => (cur && valid.includes(cur) ? cur : ""));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids]);
  useEffect(() => {
    try {
      localStorage.removeItem(PROVIDER_KEY); // the old per-browser choice (before 7 Dec 2026)
    } catch {}
  }, []);
  const setProvider = useCallback((p: string) => setProviderState(p), []);

  const shell = useMemo(
    () => ({ collapsed, setCollapsed, paletteOpen, setPaletteOpen, resetOpen, setResetOpen, state, stateDown }),
    [collapsed, setCollapsed, paletteOpen, resetOpen, state, stateDown],
  );
  const prov = useMemo(
    () => ({ provider: provider || state?.default_provider || "rules", choice: provider, setProvider }),
    [provider, state?.default_provider, setProvider],
  );

  const { theme } = useTheme();
  return (
    <ShellContext.Provider value={shell}>
      <ProviderContext.Provider value={prov}>
        {children}
        <Toaster
          theme={theme}
          position="bottom-right"
          gap={10}
          style={
            {
              "--normal-bg": "var(--color-overlay)",
              "--normal-border": "var(--color-line-2)",
              "--normal-text": "var(--color-fg)",
              "--border-radius": "12px",
              fontFamily: "var(--font-inter)",
            } as React.CSSProperties
          }
          toastOptions={{ classNames: { description: "!text-fg-2" } }}
        />
      </ProviderContext.Provider>
    </ShellContext.Provider>
  );
}
