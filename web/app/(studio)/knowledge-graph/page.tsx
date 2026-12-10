import type { Metadata } from "next";
import { Suspense } from "react";
import { KnowledgeGraphView } from "@/components/knowledge-graph/view";
import { PageSkeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Knowledge graph",
  description: "Every printed element of every label traced to the clause that requires it, its source record, its artwork and its e-signatures.",
};

export default function Page() {
  // the view reads ?variant=&element= deep links (useSearchParams), which needs a Suspense boundary
  return (
    <Suspense fallback={<PageSkeleton />}>
      <KnowledgeGraphView />
    </Suspense>
  );
}
