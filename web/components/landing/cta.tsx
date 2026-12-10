import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Reveal } from "@/components/ui/reveal";
import { LogoMark } from "@/components/shell/logo";
import { NAV } from "@/components/shell/nav";

/** The one gold action of the page. Only a cyan top light behind it (warm glows turn grey over midnight). */
export function FinalCta({ machineS, affected }: { machineS: number | null; affected: number | null }) {
  const how =
    machineS != null && affected != null
      ? `recompile and verify ${affected === 15 ? "fifteen" : affected} labels in about ${Math.round(machineS)} seconds`
      : "recompile and verify every affected label in seconds";
  return (
    <section className="relative mx-auto max-w-[1200px] px-6 pt-32">
      <Reveal inView>
        <div className="ring-gradient relative overflow-hidden rounded-[28px] bg-card px-10 py-20 text-center shadow-raised max-md:px-6 max-md:py-14">
          <div
            className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_85%_at_50%_0%,color-mix(in_srgb,var(--color-accent)_16%,transparent),transparent)] light:opacity-70"
            aria-hidden
          />
          <div className="bg-grid pointer-events-none absolute inset-0 [mask-image:radial-gradient(50%_70%_at_50%_40%,#000,transparent)]" aria-hidden />
          <div className="relative">
            <LogoMark size={44} className="mx-auto animate-[float_6s_ease-in-out_infinite]" />
            <h2 className="mx-auto mt-7 max-w-[760px] text-[44px] leading-[1.08] font-semibold tracking-[-0.035em] max-md:text-[32px]">
              <span className="text-gradient box-decoration-clone">A regulation changes. Every affected label follows.</span>
            </h2>
            <p className="mx-auto mt-5 max-w-[600px] text-[17px] leading-relaxed text-fg-2">
              The Studio runs on the real engine: analyze a notice, e‑sign the change order, then {how}.
            </p>
            <div className="mt-9 flex justify-center">
              <Link
                href="/cockpit"
                className="group relative inline-flex h-12 items-center gap-2 overflow-hidden rounded-[11px] bg-[linear-gradient(180deg,var(--color-gold-300),var(--color-gold-500))] px-6 text-[15px] font-semibold whitespace-nowrap text-on-gold shadow-glow-gold transition-[filter,transform] duration-150 hover:brightness-[1.06] active:scale-[.98]"
              >
                Open the Studio <ArrowRight className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
              </Link>
            </div>
          </div>
        </div>
      </Reveal>
    </section>
  );
}

export function Footer({ notice }: { notice: string }) {
  return (
    <footer className="mx-auto mt-28 max-w-[1200px] px-6">
      <div className="border-t border-line pt-12 pb-14">
        <div className="grid grid-cols-12 gap-8 max-lg:grid-cols-3 max-sm:grid-cols-2">
          <div className="col-span-6 max-lg:col-span-full">
            <div className="flex items-center gap-2.5">
              <LogoMark size={26} />
              <span className="text-[15px] font-semibold text-fg">LabelTwin</span>
              <span className="text-[13px] text-fg-3">Labeling‑as‑Code</span>
            </div>
            <p className="mt-4 max-w-md text-[13.5px] leading-relaxed text-fg-2">
              Team Praise · IIT Kharagpur. Prototype for Tata Elxsi Teliport Season 4, Case Study 4: End‑to‑End Labeling Automation
              Management for Medical Devices.
            </p>
            <p className="mt-3 max-w-md text-[12.5px] leading-relaxed text-fg-3">{notice}</p>
          </div>
          {NAV.map((g) => (
            <div key={g.group} className="col-span-2 max-lg:col-span-1">
              <h3 className="label-xs">{g.group}</h3>
              <ul className="mt-3 space-y-2">
                {g.items.map((i) => (
                  <li key={i.href}>
                    <Link href={i.href} className="text-[13.5px] text-fg-2 transition-colors hover:text-fg">
                      {i.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </footer>
  );
}
