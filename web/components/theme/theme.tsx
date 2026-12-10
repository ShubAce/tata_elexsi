"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

export type Theme = "dark" | "light";
export const THEME_KEY = "labeltwin.theme";

/**
 * Runs in <head> before the first paint: applies the stored theme (or ?theme=light|dark from the URL, which is
 * also stored) so there is never a flash of the wrong theme. Dark is the default.
 */
export const THEME_SCRIPT = `(function(){try{var d=document.documentElement,q=new URLSearchParams(location.search).get('theme'),t=(q==='light'||q==='dark')?q:localStorage.getItem('${THEME_KEY}');if(q==='light'||q==='dark'){localStorage.setItem('${THEME_KEY}',q)}if(t!=='light'){t='dark'}d.dataset.theme=t;d.style.colorScheme=t}catch(e){}})();`;

type Origin = { x: number; y: number };
type Ctx = { theme: Theme; setTheme: (t: Theme, origin?: Origin) => void; toggle: (origin?: Origin) => void };
const ThemeContext = createContext<Ctx | null>(null);

function applyToDom(t: Theme) {
  const el = document.documentElement;
  el.dataset.theme = t;
  el.style.colorScheme = t;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", t === "light" ? "#eceff4" : "#050a14");
  try {
    localStorage.setItem(THEME_KEY, t);
  } catch {}
}

type VTDocument = Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } };

/** Theme state for the whole app (landing + studio). Switching uses the View Transitions API: the new theme is
 *  revealed by a circle that grows from the click point (instant when reduced motion is on or unsupported). */
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<Theme>("dark");

  useEffect(() => {
    setThemeState(document.documentElement.dataset.theme === "light" ? "light" : "dark");
    const onStorage = (e: StorageEvent) => {
      if (e.key === THEME_KEY && (e.newValue === "light" || e.newValue === "dark")) {
        setThemeState(e.newValue);
        applyToDom(e.newValue);
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const setTheme = useCallback((next: Theme, origin?: Origin) => {
    const commit = () => {
      flushSync(() => setThemeState(next));
      applyToDom(next);
    };
    const doc = document as VTDocument;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!doc.startViewTransition || reduce) {
      commit();
      return;
    }
    const x = origin?.x ?? window.innerWidth - 140;
    const y = origin?.y ?? 28;
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    const vt = doc.startViewTransition(commit);
    vt.ready
      .then(() => {
        document.documentElement.animate(
          { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
          { duration: 620, easing: "cubic-bezier(.22,1,.36,1)", pseudoElement: "::view-transition-new(root)" },
        );
      })
      .catch(() => {});
  }, []);

  const toggle = useCallback((origin?: Origin) => setTheme(theme === "dark" ? "light" : "dark", origin), [theme, setTheme]);

  // MotionConfig lives at the root so every page (landing + studio) honours "reduce motion" the same way:
  // transforms are skipped, opacity still fades - nothing stays hidden.
  return (
    <ThemeContext.Provider value={{ theme, setTheme, toggle }}>
      <MotionConfig reducedMotion="user">{children}</MotionConfig>
    </ThemeContext.Provider>
  );
}

export function useTheme(): Ctx {
  return useContext(ThemeContext) ?? { theme: "dark", setTheme: () => {}, toggle: () => {} };
}

/** Sun / moon button: the icon shows the theme you switch TO, and morphs on change. */
export function ThemeToggle({ className, iconClassName }: { className?: string; iconClassName?: string }) {
  const { theme, toggle } = useTheme();
  const toLight = theme === "dark";
  return (
    <button
      type="button"
      onClick={(e) => toggle({ x: e.clientX, y: e.clientY })}
      aria-label={toLight ? "Switch to light theme" : "Switch to dark theme"}
      title={toLight ? "Light theme" : "Dark theme"}
      className={cn(
        "relative grid size-8 cursor-pointer place-items-center overflow-hidden rounded-lg text-fg-2 transition-colors hover:bg-tint/[.06] hover:text-fg",
        className,
      )}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={theme}
          initial={{ y: -16, opacity: 0, rotate: -90, scale: 0.6 }}
          animate={{ y: 0, opacity: 1, rotate: 0, scale: 1 }}
          exit={{ y: 16, opacity: 0, rotate: 90, scale: 0.6 }}
          transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
          className="grid place-items-center"
        >
          {toLight ? <Sun className={cn("size-4", iconClassName)} /> : <Moon className={cn("size-4", iconClassName)} />}
        </motion.span>
      </AnimatePresence>
    </button>
  );
}
