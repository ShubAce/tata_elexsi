"use client";

import { RotateCw } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { LogoMark } from "@/components/shell/logo";
import { Button } from "@/components/ui/button";

/** Route error boundary: a server or render error shows a branded retry instead of the framework error page. */
export default function RouteError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="grid min-h-dvh place-items-center bg-canvas px-6 text-fg">
      <div className="w-full max-w-[440px] animate-fade-up text-center">
        <LogoMark size={36} className="mx-auto" />
        <h1 className="mt-6 text-[22px] font-semibold tracking-[-0.015em]">This page could not load</h1>
        <p className="mt-2 text-[14px] leading-relaxed text-fg-2">
          The LabelTwin API may be starting or busy. Your data is safe: nothing was changed. Try again in a moment.
        </p>
        {error.digest && <p className="mt-3 font-mono text-[12px] text-fg-3">ref {error.digest}</p>}
        <div className="mt-7 flex items-center justify-center gap-2">
          <Button variant="primary" icon={<RotateCw />} onClick={reset}>
            Try again
          </Button>
          <Link href="/cockpit" className="inline-flex h-9 items-center rounded-[9px] px-3.5 text-[13.5px] text-fg-2 transition-colors hover:bg-tint/[.05] hover:text-fg">
            Open the Studio
          </Link>
        </div>
      </div>
    </main>
  );
}
