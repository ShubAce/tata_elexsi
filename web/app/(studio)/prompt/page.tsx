import type { Metadata } from "next";
import { PromptView } from "@/components/prompt/view";

export const metadata: Metadata = { title: "Prompt-to-Label" };

export default function Page() {
  return <PromptView />;
}
