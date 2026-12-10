import Link from "next/link";
import { ArrowRight, Radar, TriangleExclamationPoint } from "lucide-react";
import { cn } from "@/lib/utils";
import { LabelWall } from "./label-wall";
import type { Showcase } from "./types";

/** Entrance choreography (CSS, so it plays before hydration): pill -> line 1 -> line 2 -> copy -> CTAs -> meta -> wall. */
const RISE = "animate-[lt-rise_.85s_cubic-bezier(.16,1,.3,1)_both]";
const MARKET_ORDER = ["EU", "US", "JP"];
/** taller viewports (1600x1000, 1920x1080) get more air; the 1536x820 recording viewport is the compact base */

export function Hero({
  data,
  thumbs,
  portfolio,
}: {
  data: Showcase | null;
  thumbs: Showcase["thumbs"] | null;
  portfolio: Showcase["portfolio"] | null;
}) {
  const p = portfolio;
  const markets = p ? [...p.markets].sort((a, b) => MARKET_ORDER.indexOf(a) - MARKET_ORDER.indexOf(b)).join(", ") : null;
  return (
    <section className="relative overflow-hidden pt-[92px] max-md:pt-[88px] [@media(min-height:940px)_and_(min-width:768px)]:pt-[136px]">
      {/* light: one cyan top glow + a masked grid (gold stays crisp: text only) */}
      <div className="pointer-events-none absolute inset-0" aria-hidden>
        <div className="absolute top-[-380px] left-1/2 h-[800px] w-[1320px] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,color-mix(in_srgb,var(--color-accent)_22%,transparent),transparent)] light:opacity-60" />
        <div className="bg-grid absolute inset-0 [mask-image:radial-gradient(58%_48%_at_50%_16%,#000,transparent)]" />
      </div>

      <div className="relative mx-auto max-w-[1200px] px-6 text-center">
        <div
          className={cn(
            "inline-flex max-w-full items-center gap-2 rounded-full border border-line-2 bg-tint/[.03] py-1 pr-3.5 pl-1.5 text-[12.5px] text-fg-2 backdrop-blur max-sm:text-[11.5px]",
            RISE,
          )}
        >
          <span className="shrink-0 rounded-full bg-tint/[.07] px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-fg ring-1 ring-line-3">
            Teliport Season 4
          </span>
          <span className="truncate">
            Tata Elxsi · Case Study 4<span className="max-sm:hidden"> · End‑to‑End Labeling Automation</span>
          </span>
        </div>

        <h1 className="mx-auto mt-5 max-w-[980px] text-[72px] leading-[1.02] font-semibold tracking-[-0.045em] max-md:text-[44px] [@media(min-height:940px)_and_(min-width:768px)]:text-[78px]">
          {/* each line is its own block so it can rise on its own and carries the full gradient (pb/-mb keep descenders painted) */}
          <span className={cn("text-gradient -mb-[.1em] block pb-[.1em] [animation-delay:90ms]", RISE)}>Every label compiled.</span>
          <span
            className={cn(
              "-mb-[.1em] block bg-[linear-gradient(180deg,var(--color-gold-300)_12%,var(--color-gold-500)_100%)] bg-clip-text pb-[.1em] text-transparent [animation-delay:200ms]",
              "light:bg-[linear-gradient(180deg,color-mix(in_srgb,var(--color-gold-500)_42%,var(--color-gold-700))_0%,var(--color-gold-700)_100%)]",
              RISE,
            )}
          >
            Every change proven.
          </span>
        </h1>

        <p className={cn("mx-auto mt-5 max-w-[720px] text-[17.5px] leading-[1.6] text-fg-2 max-md:text-[16px] [animation-delay:300ms]", RISE)}>
          <span className="font-medium text-fg">Labeling‑as‑Code</span> for medical‑device labeling teams.{" "}
          <span className="text-fg">Change a rule once:</span> LabelTwin finds every affected label, rebuilds it after Regulatory Affairs
          signs, re‑checks it with an independent verifier and logs every step in a tamper‑evident ledger.
        </p>

        <div
          className={cn(
            "mt-7 flex items-center justify-center gap-3 max-sm:flex-col max-sm:items-stretch max-sm:px-4 [animation-delay:380ms]",
            RISE,
          )}
        >
          <Link
            href="/cockpit"
            className="group relative inline-flex h-12 items-center justify-center gap-2 overflow-hidden rounded-[11px] bg-fg px-5 text-[15px] font-medium whitespace-nowrap text-fg-inverse shadow-raised transition-[background-color,transform] duration-150 hover:bg-fg/90 active:scale-[.98]"
          >
            <span
              aria-hidden
              className="pointer-events-none absolute inset-0 animate-[lt-glint_1.2s_cubic-bezier(.65,0,.35,1)_1.6s_both] bg-[linear-gradient(100deg,transparent_38%,color-mix(in_srgb,var(--color-accent)_30%,transparent)_50%,transparent_62%)] light:bg-[linear-gradient(100deg,transparent_38%,color-mix(in_srgb,var(--color-paper)_38%,transparent)_50%,transparent_62%)]"
            />
            Open the Studio <ArrowRight className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
          </Link>
          <Link
            href="/reg-watch"
            className="group inline-flex h-12 items-center justify-center gap-2 rounded-[11px] border border-line-2 bg-tint/[.04] px-5 text-[15px] font-medium whitespace-nowrap text-fg backdrop-blur transition-[background-color,border-color] duration-150 hover:border-line-3 hover:bg-tint/[.07]"
          >
            <Radar className="size-4 text-accent-2 transition-transform duration-300 group-hover:rotate-45" /> Walk through a regulation change
          </Link>
        </div>

        <p className="mt-4 animate-[fade-in_.7s_ease-out_both] text-[13px] text-fg-3 [animation-delay:520ms]">
          {p && markets ? (
            <>
              <span className="tnum">{p.labels}</span> label variants · <span className="tnum">{p.skus}</span> SKUs of one balloon catheter · {markets} ·
              6 languages ·{" "}
            </>
          ) : null}
          runs on one laptop · Gemini (cloud) or local Gemma 4 · synthetic demo data
        </p>
      </div>

      {thumbs ? (
        <LabelWall thumbs={thumbs} />
      ) : (
        <div className="relative mx-auto mt-10 mb-24 w-fit px-6">
          <p
            role="status"
            className="flex items-center gap-2 rounded-full border border-warn/40 bg-warn-soft px-3.5 py-1.5 text-[12.5px] text-warn-2"
          >
            <TriangleExclamationPoint className="size-4 shrink-0" />
            Live engine data unavailable. Start the API on :8765 and reload.
          </p>
        </div>
      )}
      {!data && thumbs && <div className="h-10" />}
    </section>
  );
}
