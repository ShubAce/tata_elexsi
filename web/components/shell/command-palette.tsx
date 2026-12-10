"use client";

import * as D from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { ArrowRight, Check, House, Moon, PanelLeft, RotateCcw, Search, Sun } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { modelStatus, PROVIDER_ICON } from "@/components/model/meta";
import { useChooseModel } from "@/components/model/model-picker";
import { Kbd } from "@/components/ui/kbd";
import { useTheme } from "@/components/theme/theme";
import { useProvider } from "@/lib/api";
import type { DemoState, GeminiModel } from "@/lib/types";
import { NAV } from "./nav";
import { useShell } from "./studio-context";

const ITEM =
  "group flex h-11 cursor-pointer items-center gap-3 rounded-lg px-3 text-[13.5px] text-fg-2 data-[selected=true]:bg-tint/[.06] data-[selected=true]:text-fg data-[disabled=true]:cursor-default [&_svg]:size-4 [&_svg]:shrink-0";

interface ModelEntry {
  key: string;
  /** cmdk search text */
  value: string;
  provider: string;
  name: string;
  sub: string;
  /** the model this tab uses now: marked, so a search that re-sorts the list cannot hide it */
  inUse: boolean;
  /** the model in use cannot answer: listed (marked) but not selectable */
  warn?: string;
  gemini?: GeminiModel;
}

/** The palette's model entries: every Gemini model usable on this key, Gemma 4 and Rules only; the one in use first. */
function modelEntries(state: DemoState | undefined, provider: string): ModelEntry[] {
  if (!state) return [];
  const offered = new Set(state.providers.map((p) => p.id));
  const g = state.gemini;
  const out: ModelEntry[] = [];
  if (offered.has("gemini") && g) {
    const usable = g.models.filter((m) => m.ok && !m.alias);
    const inUse = provider === "gemini" ? g.model : null;
    if (inUse && !usable.some((m) => m.id === inUse)) {
      // the model in use is not among the usable ones: still listed (and marked), so the palette never hides which
      // model answers; if it failed its check (or the check failed) it cannot be chosen again
      const row = g.models.find((m) => m.id === inUse);
      const failed = row ? !row.ok : !!g.probe_error;
      out.push({
        key: `gemini:${inUse}`,
        value: `In use model ${g.label} gemini cloud ${inUse}`,
        provider: "gemini",
        name: g.label,
        sub: failed ? "Gemini API · cloud" : "Gemini API · cloud · not checked on this key yet",
        inUse: true,
        warn: failed ? (modelStatus("gemini", state).word ?? "unavailable") : undefined,
      });
    }
    for (const m of usable)
      out.push({
        key: `gemini:${m.id}`,
        value: `${m.id === inUse ? "In use " : ""}Use model ${m.label} gemini cloud ${m.id}`,
        provider: "gemini",
        name: m.label,
        sub: `Gemini API · cloud${m.latency_s ? ` · ${m.latency_s.toFixed(1)} s` : ""}`,
        inUse: m.id === inUse,
        gemini: m,
      });
    // no usable Gemini model: offer the plain entry only while the key has not been checked yet (a rejected key, no
    // connection, or every model failing its check would only end in the rules fallback)
    if (!out.length && g.configured && !g.probe_error && !g.models.some((m) => !m.alias))
      out.push({
        key: "gemini",
        value: `${provider === "gemini" ? "In use " : ""}Use model ${g.label} gemini cloud`,
        provider: "gemini",
        name: g.label || "Gemini",
        sub: "Gemini API · cloud · not checked on this key yet",
        inUse: provider === "gemini",
      });
  }
  if (offered.has("ollama"))
    out.push({
      key: "ollama",
      value: `${provider === "ollama" ? "In use " : ""}Use model Gemma 4 12B local ollama private`,
      provider: "ollama",
      name: "Gemma 4 12B · local",
      sub: state.ollama.up ? "private, on this machine" : "offline · the rules engine answers",
      inUse: provider === "ollama",
    });
  if (offered.has("rules"))
    out.push({
      key: "rules",
      value: `${provider === "rules" ? "In use " : ""}Use model Rules only deterministic`,
      provider: "rules",
      name: "Rules only",
      sub: "deterministic, no language model",
      inUse: provider === "rules",
    });
  return out.sort((a, b) => Number(b.inUse) - Number(a.inUse));
}

/** ⌘K / Ctrl K: jump to any page or run a demo action. */
export function CommandPalette() {
  const router = useRouter();
  const { paletteOpen, setPaletteOpen, setResetOpen, collapsed, setCollapsed, state } = useShell();
  const { provider } = useProvider();
  const choose = useChooseModel(); // the same choice as the header band's model menu (remembered by the API)
  const { theme, toggle } = useTheme();
  const models = modelEntries(state, provider);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setPaletteOpen]);

  const run = (fn: () => void) => {
    setPaletteOpen(false);
    fn();
  };

  return (
    <D.Root open={paletteOpen} onOpenChange={setPaletteOpen}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 animate-overlay-in bg-black/55 backdrop-blur-[3px]" />
        <D.Content className="fixed top-[14vh] left-1/2 z-50 w-[min(640px,calc(100vw-32px))] -translate-x-1/2 animate-fade-in overflow-hidden rounded-2xl border border-line-2 bg-overlay shadow-overlay outline-none">
          <D.Title className="sr-only">Command menu</D.Title>
          <D.Description className="sr-only">Search pages and actions</D.Description>
          <Command loop className="flex flex-col">
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search className="size-4.5 shrink-0 text-fg-3" />
              <Command.Input
                autoFocus
                placeholder="Search pages and actions…"
                className="h-13 w-full bg-transparent text-[15px] text-fg outline-none placeholder:text-fg-4"
              />
              <Kbd>Esc</Kbd>
            </div>
            <Command.List className="max-h-[min(420px,60vh)] overflow-y-auto p-2 [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-2.5 [&_[cmdk-group-heading]]:pb-1.5 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:tracking-[.07em] [&_[cmdk-group-heading]]:text-fg-3 [&_[cmdk-group-heading]]:uppercase">
              <Command.Empty className="px-3 py-8 text-center text-[13.5px] text-fg-3">No match.</Command.Empty>
              {NAV.map((g) => (
                <Command.Group key={g.group} heading={g.group}>
                  {g.items.map((it) => (
                    <Command.Item key={it.href} value={`${it.label} ${it.blurb}`} onSelect={() => run(() => router.push(it.href))} className={ITEM}>
                      <it.icon className="text-fg-3 group-data-[selected=true]:text-accent-2" />
                      <span className="font-medium text-fg">{it.label}</span>
                      <span className="min-w-0 flex-1 truncate text-[12.5px] text-fg-3">{it.blurb}</span>
                      <ArrowRight className="opacity-0 group-data-[selected=true]:opacity-60" />
                    </Command.Item>
                  ))}
                </Command.Group>
              ))}
              {models.length > 0 && (
                <Command.Group heading="Language model">
                  {models.map((m) => {
                    const Icon = PROVIDER_ICON[m.provider] ?? PROVIDER_ICON.ollama;
                    return (
                      <Command.Item
                        key={m.key}
                        value={m.value}
                        disabled={!!m.warn}
                        onSelect={() => run(() => (m.inUse ? undefined : void choose(m.provider, m.gemini)))}
                        className={ITEM}
                      >
                        <Icon className="text-fg-3" />
                        <span className="font-medium text-fg">{m.inUse ? m.name : `Use ${m.name}`}</span>
                        <span className="min-w-0 flex-1 truncate text-[12.5px] text-fg-3">
                          {m.sub}
                          {m.warn && <span className="text-warn-2"> · {m.warn}</span>}
                        </span>
                        {m.inUse && (
                          <span className="flex shrink-0 items-center gap-1 text-[12px] font-medium text-accent-2">
                            <Check className="size-3.5!" strokeWidth={2.6} />
                            in use
                          </span>
                        )}
                      </Command.Item>
                    );
                  })}
                </Command.Group>
              )}
              <Command.Group heading="Actions">
                <Command.Item value="Switch theme light dark appearance" onSelect={() => run(() => toggle())} className={ITEM}>
                  {theme === "dark" ? <Sun className="text-fg-3" /> : <Moon className="text-fg-3" />}
                  <span className="font-medium text-fg">Switch to {theme === "dark" ? "light" : "dark"} theme</span>
                </Command.Item>
                <Command.Item value="Toggle sidebar" onSelect={() => run(() => setCollapsed(!collapsed))} className={ITEM}>
                  <PanelLeft className="text-fg-3" />
                  <span className="flex-1 font-medium text-fg">{collapsed ? "Expand" : "Collapse"} sidebar</span>
                  <Kbd>Ctrl B</Kbd>
                </Command.Item>
                <Command.Item value="About LabelTwin landing home" onSelect={() => run(() => router.push("/"))} className={ITEM}>
                  <House className="text-fg-3" />
                  <span className="font-medium text-fg">About LabelTwin</span>
                  <span className="flex-1 truncate text-[12.5px] text-fg-3">the product overview page</span>
                </Command.Item>
                {/* last, away from the model entries: it rebuilds the demo state (asks for confirmation first) */}
                <Command.Item value="Reset demo to baseline" onSelect={() => run(() => setResetOpen(true))} className={ITEM}>
                  <RotateCcw className="text-fg-3" />
                  <span className="font-medium text-fg">Reset demo to baseline</span>
                  <span className="flex-1 truncate text-[12.5px] text-fg-3">rebuild and re-verify the 45 baseline labels</span>
                </Command.Item>
              </Command.Group>
            </Command.List>
            <div className="flex items-center gap-4 border-t border-line px-4 py-2.5 text-[11.5px] text-fg-3">
              <span className="flex items-center gap-1.5"><Kbd>↑</Kbd><Kbd>↓</Kbd> navigate</span>
              <span className="flex items-center gap-1.5"><Kbd>↵</Kbd> open</span>
              <span className="ml-auto">LabelTwin Studio</span>
            </div>
          </Command>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
