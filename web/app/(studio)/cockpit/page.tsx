import type { Metadata } from "next";
import { CockpitView } from "@/components/cockpit/view";

export const metadata: Metadata = { title: "Cockpit" };

export default function Page() {
  return <CockpitView />;
}
