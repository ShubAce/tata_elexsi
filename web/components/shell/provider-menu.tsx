"use client";

import * as Popover from "@radix-ui/react-popover";
import { ChevronDown, Cpu } from "lucide-react";
import { useRef, useState } from "react";
import { modelLabel, PROVIDER_ICON } from "@/components/model/meta";
import { focusCheckedOption, MENU_CONTENT, ModelList } from "@/components/model/model-picker";
import { useModelStatus } from "@/components/model/use-model-status";
import { StatusDot } from "@/components/ui/status-dot";
import { useProvider } from "@/lib/api";
import { cn } from "@/lib/utils";

/**
 * The header band's model chip: which language model runs the language tasks (drafting, notice reading, translation
 * hints). Green = it answers; amber + a word = it cannot (the rules engine answers instead), or the engine itself is
 * offline (the last known model stays, dimmed). The menu is the shared ModelList (also behind the composer chips), so
 * a choice made here shows everywhere.
 */
export function ProviderMenu() {
  const { provider } = useProvider();
  const { state, stateDown, status: st } = useModelStatus(provider);
  const [open, setOpen] = useState(false);
  const content = useRef<HTMLDivElement>(null);
  const Icon = PROVIDER_ICON[provider] ?? Cpu;

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          type="button"
          className="flex h-8 max-w-[440px] cursor-pointer items-center gap-2 rounded-full border border-line-2 bg-tint/[.03] pr-2.5 pl-3 text-[12.5px] font-medium whitespace-nowrap text-fg-2 transition-colors hover:border-line-3 hover:text-fg data-[state=open]:border-accent-line"
          aria-label="Choose the language model"
          title={st.why}
        >
          <StatusDot tone={st.tone} live={st.live} />
          <span className="text-fg-3">Model</span>
          {state && <Icon className="size-3.5 shrink-0 text-fg-3" aria-hidden />}
          {state ? (
            <span className={cn("truncate", stateDown ? "text-fg-3" : "text-fg")}>{modelLabel(provider, state)}</span>
          ) : (
            <span className={stateDown ? "text-warn-2" : "text-fg"}>{stateDown ? "offline" : "…"}</span>
          )}
          {state && provider === "gemini" && <span className="shrink-0 text-fg-3">· cloud</span>}
          {state && st.word && <span className="shrink-0 text-warn-2">· {st.word}</span>}
          <ChevronDown className="size-3.5 shrink-0 text-fg-3" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          ref={content}
          align="end"
          sideOffset={8}
          collisionPadding={12}
          onOpenAutoFocus={(e) => focusCheckedOption(e, content.current)}
          className={MENU_CONTENT}
        >
          <div className="px-2.5 pt-1.5 pb-1.5 text-[11px] font-medium tracking-[.06em] text-fg-3 uppercase">Language model for AI tasks</div>
          <ModelList onChosen={() => setOpen(false)} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
