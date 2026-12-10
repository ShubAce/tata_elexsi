"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Maximize2, X } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Label artwork on a "lightbox": the white label sits on a dark well with a soft drop shadow, like a proof on a
 * light table. Click to open full size.
 */
export function ImageFrame({
  src,
  full,
  alt,
  caption,
  className,
  imgClassName,
  zoom = true,
  well = true,
  overlay,
}: {
  src: string | null | undefined;
  full?: string | null;
  alt: string;
  caption?: React.ReactNode;
  className?: string;
  imgClassName?: string;
  zoom?: boolean;
  /** draw the dark well around the artwork (turn off inside a card that already is one) */
  well?: boolean;
  /** absolutely positioned elements over the artwork (badges, markers) */
  overlay?: React.ReactNode;
}) {
  if (!src) return null;
  const img = (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      loading="lazy"
      className={cn("block h-auto w-full rounded-[4px] bg-paper shadow-artwork", imgClassName)}
    />
  );
  return (
    <figure className={cn("group min-w-0", className)}>
      <div className={cn("relative", well && "rounded-xl bg-well p-4 ring-1 ring-line bg-dots")}>
        {zoom ? (
          <Dialog.Root>
            <Dialog.Trigger asChild>
              <button className="relative block w-full cursor-zoom-in" aria-label={`Open ${alt} full size`}>
                {img}
                {overlay}
                <span className="absolute top-2.5 right-2.5 grid size-8 place-items-center rounded-lg bg-black/60 text-white opacity-0 backdrop-blur transition-opacity group-hover:opacity-100">
                  <Maximize2 className="size-4" />
                </span>
              </button>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-50 animate-overlay-in bg-black/75 backdrop-blur-sm" />
              <Dialog.Content className="fixed inset-6 z-50 flex animate-fade-in flex-col rounded-2xl border border-line-2 bg-overlay p-3 shadow-overlay outline-none">
                <Dialog.Title className="flex items-center justify-between px-2 pb-3 text-[14px] font-semibold text-fg">
                  {alt}
                  <Dialog.Close className="grid size-8 cursor-pointer place-items-center rounded-lg text-fg-2 hover:bg-tint/[.06] hover:text-fg" aria-label="Close">
                    <X className="size-4" />
                  </Dialog.Close>
                </Dialog.Title>
                <div className="min-h-0 flex-1 overflow-auto rounded-xl bg-well p-6 bg-dots">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={full ?? src} alt={alt} className="mx-auto h-auto max-w-full rounded bg-paper shadow-artwork" />
                </div>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        ) : (
          <div className="relative">
            {img}
            {overlay}
          </div>
        )}
      </div>
      {caption && <figcaption className="mt-2.5 text-center text-[12.5px] text-fg-3">{caption}</figcaption>}
    </figure>
  );
}
