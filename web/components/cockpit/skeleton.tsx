import { Skeleton } from "@/components/ui/skeleton";

/** First-load placeholder that mirrors the cockpit: header, the to-scale wall (3 trays x 5 rows x unit/box/shipper),
 *  the health card, the agent rail and the two cards below. */
export function CockpitSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the cockpit">
      <div className="flex items-end justify-between gap-8 pb-7">
        <div className="space-y-3">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-8 w-44" />
          <Skeleton className="h-4 w-[640px] max-w-full" />
          <div className="flex gap-2 pt-1">
            <Skeleton className="h-6 w-36 rounded-full" />
            <Skeleton className="h-6 w-64 rounded-full" />
            <Skeleton className="h-6 w-44 rounded-full" />
          </div>
        </div>
        <Skeleton className="h-9 w-52 rounded-[9px]" />
      </div>
      <div className="grid grid-cols-12 gap-4">
        <div className="card-lit col-span-12 p-5 pt-4 xl:col-span-8">
          <div className="flex items-start justify-between">
            <div className="space-y-2">
              <Skeleton className="h-5 w-36" />
              <Skeleton className="h-3.5 w-72" />
            </div>
            <Skeleton className="h-8 w-64 rounded-[9px]" />
          </div>
          <div className="mt-4 grid grid-cols-[26px_repeat(3,minmax(0,1fr))] gap-x-[18px] rounded-xl bg-well px-4 py-3.5 ring-1 ring-line">
            <div />
            {[0, 1, 2].map((g) => (
              <div key={g} className="space-y-[7px]">
                <Skeleton className="mb-2.5 h-4 w-28" />
                {Array.from({ length: 5 }).map((_, r) => (
                  <div key={r} className="grid grid-cols-[2fr_3fr_3fr] items-center gap-2">
                    <Skeleton className="aspect-[5/3] w-full rounded-[3px]" />
                    <Skeleton className="aspect-[5/3] w-full rounded-[3px]" />
                    <Skeleton className="aspect-[3/2] w-full rounded-[3px]" />
                  </div>
                ))}
              </div>
            ))}
          </div>
          <Skeleton className="mt-3.5 h-3.5 w-80" />
        </div>
        <div className="card col-span-12 space-y-4 p-5 pt-4 xl:col-span-4">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-3 w-28" />
          <Skeleton className="h-12 w-36" />
          <Skeleton className="h-3.5 w-64" />
          <Skeleton className="h-2 w-full rounded-full" />
          <div className="space-y-3.5 pt-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="flex items-center gap-3">
                <Skeleton className="size-8 rounded-lg" />
                <div className="flex-1 space-y-1.5">
                  <Skeleton className="h-3.5 w-32" />
                  <Skeleton className="h-3 w-48" />
                </div>
                <Skeleton className="h-4 w-16" />
              </div>
            ))}
          </div>
        </div>
        <div className="card col-span-12 p-5">
          <Skeleton className="h-5 w-52" />
          <div className="mt-6 grid grid-cols-7 gap-4">
            {Array.from({ length: 7 }).map((_, i) => (
              <div key={i} className="flex flex-col items-center gap-2.5">
                <Skeleton className="size-11 rounded-xl" />
                <Skeleton className="h-3.5 w-20" />
                <Skeleton className="h-3 w-28" />
                <Skeleton className="h-5 w-12" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
