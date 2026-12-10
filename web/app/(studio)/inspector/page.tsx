import type { Metadata } from "next";
import { Suspense } from "react";
import { InspectorView } from "@/components/inspector/view";
import { PageSkeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Label Inspector",
  description: "Any label artwork checked blind against the active rule packs: an annotated proof with every finding pinned to its clause.",
};

export default function Page() {
  // the view reads the ?variant= deep link (useSearchParams), which needs a Suspense boundary
  return (
    <Suspense fallback={<PageSkeleton />}>
      <InspectorView />
    </Suspense>
  );
}
