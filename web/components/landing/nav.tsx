"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { LogoMark, Wordmark } from "@/components/shell/logo";
import { ThemeToggle } from "@/components/theme/theme";
import { cn } from "@/lib/utils";

const LINKS = [
  { id: "how", label: "How it works" },
  { id: "change", label: "Example change" },
  { id: "studio", label: "The Studio" },
  { id: "trust", label: "Trust & limits" },
];

/** Glide to a section so its eyebrow lands just under the bar (instant with reduced motion). */
export function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  const head = el.querySelector<HTMLElement>("[data-anchor]") ?? el;
  const y = head.getBoundingClientRect().top + window.scrollY - 96;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.scrollTo({ top: Math.max(0, y), behavior: reduce ? "auto" : "smooth" });
  history.replaceState(null, "", `#${id}`);
}

export function LandingNav({ sections }: { sections: string[] }) {
  const [scrolled, setScrolled] = useState(false);
  const [active, setActive] = useState<string | null>(null);
  const links = LINKS.filter((l) => sections.includes(l.id));

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 12);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  // scroll-spy: the section crossing the middle band of the viewport is "active"
  useEffect(() => {
    const els = sections.map((id) => document.getElementById(id)).filter((e): e is HTMLElement => !!e);
    if (!els.length) return;
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(e.target.id);
      },
      { rootMargin: "-45% 0px -50% 0px" },
    );
    els.forEach((e) => io.observe(e));
    const top = () => window.scrollY < 300 && setActive(null);
    window.addEventListener("scroll", top, { passive: true });
    return () => {
      io.disconnect();
      window.removeEventListener("scroll", top);
    };
  }, [sections]);

  return (
    <header
      className={cn(
        "fixed inset-x-0 top-0 z-50 animate-[fade-in_.5s_ease-out_both] border-b transition-[background-color,border-color,backdrop-filter] duration-300",
        scrolled ? "border-line bg-canvas/75 backdrop-blur-xl backdrop-saturate-150" : "border-transparent",
      )}
    >
      <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between gap-4 px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label="LabelTwin, home">
          <LogoMark size={28} />
          <Wordmark sub={null} />
        </Link>
        {links.length > 0 && (
          <nav aria-label="Sections" className="hidden items-center gap-0.5 text-[13.5px] md:flex">
            {links.map((l) => (
              <a
                key={l.id}
                href={`#${l.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  scrollToSection(l.id);
                }}
                aria-current={active === l.id ? "location" : undefined}
                className={cn("relative isolate rounded-full px-3 py-1.5 transition-colors duration-150", active === l.id ? "text-fg" : "text-fg-2 hover:text-fg")}
              >
                {active === l.id && (
                  <motion.span
                    layoutId="landing-nav-pill"
                    className="absolute inset-0 -z-10 rounded-full bg-tint/[.07] ring-1 ring-line-2"
                    transition={{ type: "spring", stiffness: 500, damping: 40 }}
                  />
                )}
                {l.label}
              </a>
            ))}
          </nav>
        )}
        <div className="flex shrink-0 items-center gap-2">
          <ThemeToggle className="size-9" />
          <Link
            href="/cockpit"
            className="group inline-flex h-9 items-center gap-2 rounded-[9px] bg-fg px-3.5 text-[13.5px] font-medium whitespace-nowrap text-fg-inverse shadow-control transition-[background-color,transform] duration-150 hover:bg-fg/90 active:scale-[.97]"
          >
            Open the Studio <ArrowRight className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
          </Link>
        </div>
      </div>
    </header>
  );
}
