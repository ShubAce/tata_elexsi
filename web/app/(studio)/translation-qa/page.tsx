import type { Metadata } from "next";
import { Suspense } from "react";
import { TranslationQaView } from "@/components/translation-qa/view";
import { PageSkeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Translation QA",
  description: "Rules check every returned translation (termbase, placeholders, number format, script, fit) before a linguist signs.",
};

export default function Page() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <TranslationQaView />
    </Suspense>
  );
}
