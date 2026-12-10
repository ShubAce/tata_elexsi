"use client";

import { useEffect } from "react";

/**
 * Page enter transition for every studio route (a template re-mounts on navigation): a short fade-up (CSS `.sh-route`
 * in globals.css, so it also runs before hydration on a full load), and the page starts at the top.
 */
export default function StudioTemplate({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    document.getElementById("studio-scroll")?.scrollTo({ top: 0 });
  }, []);
  return <div className="sh-route">{children}</div>;
}
