"use client";

import * as S from "@radix-ui/react-switch";
import { cn } from "@/lib/utils";

export function Switch({
  checked,
  onCheckedChange,
  label,
  className,
  disabled,
}: {
  checked: boolean;
  onCheckedChange: (v: boolean) => void;
  label?: React.ReactNode;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <label className={cn("inline-flex cursor-pointer items-center gap-2.5 text-[13.5px] text-fg-2", disabled && "opacity-50", className)}>
      <S.Root
        checked={checked}
        disabled={disabled}
        onCheckedChange={onCheckedChange}
        className="relative h-5 w-9 shrink-0 cursor-pointer rounded-full bg-tint/[.1] ring-1 ring-line-2 transition-colors data-[state=checked]:bg-accent data-[state=checked]:ring-accent"
      >
        <S.Thumb className="block size-4 translate-x-0.5 rounded-full bg-white shadow-control transition-transform duration-200 data-[state=checked]:translate-x-[18px]" />
      </S.Root>
      {label}
    </label>
  );
}
