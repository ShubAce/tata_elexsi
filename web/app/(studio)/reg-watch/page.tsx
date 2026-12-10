import type { Metadata } from "next";
import { RegWatchView } from "@/components/reg-watch/view";

export const metadata: Metadata = { title: "Reg-Watch" };

export default function Page() {
  return <RegWatchView />;
}
