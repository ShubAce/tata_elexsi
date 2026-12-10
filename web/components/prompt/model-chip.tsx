"use client";

import * as Popover from "@radix-ui/react-popover";
import { ChevronDown, Cpu } from "lucide-react";
import { useRef, useState } from "react";
import { modelLabel, PROVIDER_ICON, shortModelName } from "@/components/model/meta";
import { focusCheckedOption, MENU_CONTENT, ModelList } from "@/components/model/model-picker";
import { useModelStatus } from "@/components/model/use-model-status";
import { StatusDot } from "@/components/ui/status-dot";
import { useProvider } from "@/lib/api";
import { cn } from "@/lib/utils";

export { expectedSeconds, providerName } from "@/components/model/meta";

/**
 * Compact model switcher inside a composer; shares the provider (and the Gemini model) with the top-bar menu.
 * It may shrink (the composer's left box is its @container): in a narrow composer the Gemini family name is dropped
 * ("3.5 Flash-Lite" - never "Gemini 3.5 Flash…", which is another model), and when the model cannot answer the warn
 * word takes the label's place. Never wider than the room left of the run button.
 */
export function ModelChip({ disabled }: { disabled?: boolean }) {
  const { provider } = useProvider();
  const { state, status: st } = useModelStatus(provider);
  const [open, setOpen] = useState(false);
  const content = useRef<HTMLDivElement>(null);
  const Icon = PROVIDER_ICON[provider] ?? Cpu;
  const full = state ? modelLabel(provider, state) : null;
  // the label in parts that a narrow composer drops (container widths measured: 160 px at 1366, 185 px at 1440, 215 px
  // at 1536): "Gemini " + "3.5 Flash-Lite", "Gemma 4 12B" + " · local"
  const core = !full ? null : provider === "gemini" ? shortModelName(full) : provider === "ollama" ? full.replace(/ · local$/, "") : full;
  const prefix = full && core && provider === "gemini" && core !== full ? "Gemini " : "";
  const suffix = provider === "ollama" ? " · local" : "";
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          type="button"
          disabled={disabled}
          aria-label="Language model for this request"
          title={full && st.why && !st.why.includes(full) ? `${full} · ${st.why}` : (st.why ?? full ?? undefined)}
          className="inline-flex h-7 max-w-[320px] min-w-0 cursor-pointer items-center gap-1.5 rounded-full border border-line-2 bg-tint/[.03] pr-2 pl-2.5 text-[12px] font-medium whitespace-nowrap text-fg-2 transition-colors hover:border-line-3 hover:text-fg disabled:cursor-not-allowed disabled:opacity-50 data-[state=open]:border-accent-line"
        >
          <StatusDot tone={st.tone} live={st.live} className="size-1.5" />
          <Icon className="size-3.5 shrink-0 text-fg-3" />
          {core ? (
            // with a warn word (the model cannot answer) the word has priority: below 270 px it stands alone
            <span className={cn("min-w-0 truncate", st.word && "hidden @min-[270px]:block")}>
              {prefix && <span className={st.word ? "hidden @min-[340px]:inline" : "hidden @min-[210px]:inline"}>{prefix}</span>}
              {core}
              {suffix && <span className="hidden @min-[170px]:inline">{suffix}</span>}
            </span>
          ) : (
            !st.word && <span className="text-fg-3">…</span>
          )}
          {st.word && (
            <span className="min-w-0 truncate text-warn-2">
              {core && <span className="hidden @min-[270px]:inline">· </span>}
              {st.word}
            </span>
          )}
          <ChevronDown className="size-3 shrink-0 text-fg-3" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          ref={content}
          align="start"
          sideOffset={8}
          collisionPadding={12}
          onOpenAutoFocus={(e) => focusCheckedOption(e, content.current)}
          className={MENU_CONTENT}
        >
          <div className="px-2.5 pt-1.5 pb-1.5 text-[11px] font-medium tracking-[.06em] text-fg-3 uppercase">Who reads the request</div>
          <ModelList onChosen={() => setOpen(false)} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
