import { cn } from "@/lib/utils";
import type { Showcase } from "./types";

const COLS = 6;
const ROWS = 4; // rows 5+ are never above the fold at any tested viewport

/**
 * The portfolio as a tilted lightbox wall of REAL compiled labels. It rises into place after the headline, then drifts
 * very slowly (26 s, alternate) while a cyan verification beam crosses it every 10 s (clipped to the wall).
 * Decorative (aria-hidden): the same labels are listed in the Studio.
 */
export function LabelWall({ thumbs }: { thumbs: Showcase["thumbs"] }) {
  const n = thumbs.length;
  // spread the 45 variants so neighbours differ in market and pack level
  const cells = Array.from({ length: COLS * ROWS }, (_, i) => thumbs[(i * 7 + 3) % n]);
  return (
    <div
      aria-hidden
      className="pointer-events-none relative mt-3 h-[500px] select-none [mask-image:linear-gradient(90deg,transparent,#000_13%,#000_87%,transparent)] max-md:mt-8 max-md:h-[300px] [@media(min-height:940px)]:mt-10"
    >
      <div className="absolute inset-0 animate-[lt-wall_1.4s_cubic-bezier(.16,1,.3,1)_both] [animation-delay:420ms]">
        <div className="absolute inset-0 [mask-image:linear-gradient(180deg,transparent_0%,#000_11%,#000_62%,transparent_100%)] [perspective:2200px]">
          <div className="absolute top-[-34px] left-1/2 w-[1880px] -translate-x-1/2 origin-top [transform:rotateX(44deg)_rotateZ(-9deg)] [transform-style:preserve-3d]">
            <div className="grid animate-[lt-drift_26s_ease-in-out_2.2s_infinite_alternate_both] grid-cols-6 items-start gap-[22px]">
              {cells.map((t, i) => (
                <div
                  key={i}
                  className={cn(
                    "relative overflow-hidden rounded-[6px] bg-paper shadow-artwork ring-1 ring-line-2",
                    t.pack === "SHIPPER" ? "aspect-[3/2]" : "aspect-[480/287]",
                  )}
                  style={{ animation: `fade-in .9s cubic-bezier(.22,1,.36,1) ${0.5 + (i % COLS) * 0.05 + Math.floor(i / COLS) * 0.09}s both` }}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={t.thumb}
                    alt=""
                    decoding="async"
                    fetchPriority={i < 12 ? "high" : "low"}
                    className="block size-full object-cover brightness-[.95] contrast-[1.03] light:brightness-100"
                  />
                  {i % 5 === 2 && t.verdict === "PASS" && (
                    <span className="absolute top-2 right-2 rounded-full bg-midnight-950/90 px-2 py-0.5 text-[11px] font-semibold text-pass-2 ring-1 ring-pass/40 light:bg-card light:shadow-control light:ring-pass/45">
                      ✓ PASS
                    </span>
                  )}
                </div>
              ))}
            </div>
            {/* verification beam: cyan, calm, clipped to the wall */}
            <div className="absolute inset-y-[-4%] left-0 w-full overflow-hidden">
              <div className="absolute inset-y-0 w-[300px] animate-[beam_10s_cubic-bezier(.45,0,.55,1)_1.9s_infinite_both] bg-[linear-gradient(90deg,transparent,color-mix(in_srgb,var(--color-accent)_7%,transparent)_32%,color-mix(in_srgb,var(--color-accent)_30%,transparent)_50%,color-mix(in_srgb,var(--color-accent)_7%,transparent)_68%,transparent)] mix-blend-screen light:mix-blend-multiply light:opacity-70" />
            </div>
          </div>
        </div>
      </div>
      <div className="absolute inset-x-0 bottom-0 h-44 bg-[linear-gradient(180deg,transparent,var(--color-canvas))]" />
    </div>
  );
}
