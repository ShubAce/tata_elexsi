"use client";

import { Check, ChevronRight, Cloud, RefreshCw, TriangleAlert } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useState } from "react";
import { toast } from "sonner";
import { mutate } from "swr";
import { useShell } from "@/components/shell/studio-context";
import { ApiError, apiPost, useProvider } from "@/lib/api";
import type { DemoState, GeminiModel, LLMChoiceResult } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ago, type GeminiRow, PROVIDER_ICON, probeErrorWord, safeText, shortModelName, unavailableReason } from "./meta";

const STATE_KEY = "/api/system/state";

export { PROVIDER_ICON };

/**
 * The model menus' popover (top bar and composer chip): as tall as the room on its side allows (Radix flips it above
 * the trigger when there is more room there), never a fixed cap that scrolls a short list. 356 px wide: the longest
 * name with the FASTEST badge ("Gemini 3.1 Flash-Lite") fits beside the speed column - a model name is never cut.
 */
export const MENU_CONTENT =
  "z-50 max-h-[calc(var(--radix-popover-content-available-height)-8px)] w-[356px] animate-fade-in overflow-y-auto overscroll-contain rounded-xl border border-line-2 bg-overlay p-1.5 shadow-overlay outline-none";

/** Put an /api/system/llm answer into the cached demo state (no extra round trip). */
function merge(res: LLMChoiceResult) {
  return mutate<DemoState>(STATE_KEY, (s) => (s ? { ...s, ...res } : s), { revalidate: false });
}

/**
 * Choose the language model: switches this browser at once, then remembers the choice in the API
 * (out/llm/settings.json) so the next session, other browsers and the Streamlit cockpit start with it.
 */
export function useChooseModel() {
  const { choice, setProvider } = useProvider();
  return useCallback(
    async (provider: string, gemini?: GeminiModel) => {
      const before = choice ?? "";
      setProvider(provider);
      if (gemini) {
        // optimistic: the check mark moves before the API answers
        await mutate<DemoState>(
          STATE_KEY,
          (s) => (s?.gemini ? { ...s, gemini: { ...s.gemini, model: gemini.id, label: gemini.label, served_by: gemini.served_by ?? null } } : s),
          { revalidate: false },
        );
      }
      try {
        await merge(await apiPost<LLMChoiceResult>("/api/system/llm", { provider, gemini_model: gemini?.id ?? null }));
        return true;
      } catch (e) {
        // undo both halves of the optimistic switch: this tab's provider and the cached Gemini model
        setProvider(before);
        void mutate(STATE_KEY);
        const msg = safeText(e instanceof Error ? e.message : String(e));
        toast.error("Could not switch the model", { description: `${msg}${/[.!?)]$/.test(msg) ? "" : "."} The previous model stays in use.` });
        return false;
      }
    },
    [choice, setProvider],
  );
}

/** Re-run the Gemini model check (one short request per model, all in parallel: about 20 s). */
export function useRecheckModels() {
  const [busy, setBusy] = useState(false);
  const run = useCallback(async () => {
    setBusy(true);
    const id = toast.loading("Checking which Gemini models answer on this key…", {
      description: "One short request per model, all in parallel · about 20 s",
    });
    try {
      const res = await apiPost<LLMChoiceResult>("/api/system/llm/probe");
      await merge(res);
      const ok = res.gemini.models.filter((m) => m.ok && !m.alias);
      const best = ok.reduce<GeminiModel | undefined>((a, m) => (!a || (m.latency_s ?? 1e9) < (a.latency_s ?? 1e9) ? m : a), undefined);
      if (res.gemini.probe_error) toast.error("Model check failed", { id, description: safeText(res.gemini.probe_error) });
      else
        toast.success(`${ok.length} Gemini model${ok.length === 1 ? "" : "s"} usable on this key`, {
          id,
          description: best ? `Fastest: ${best.label} · ${best.latency_s?.toFixed(1)} s` : "Language tasks fall back to the rules engine",
        });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && /already running/i.test(e.message)) {
        void mutate(STATE_KEY); // shows "Checking…" from the state's probing flag
        toast.info("A model check is already running", { id, description: "Its results appear here within about 20 s." });
        return;
      }
      const msg = e instanceof ApiError && e.status === 429 ? "The models were checked less than a minute ago." : safeText(e instanceof Error ? e.message : String(e));
      toast.error("Model check not run", { id, description: msg });
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, run };
}

/**
 * Signal-style speed meter + seconds: the latency of the model check, or a typical range. Bars in the accent (a
 * measure, not a verdict: no pass/warn colours); the seconds sit in a fixed column so every row's bars line up.
 */
function Speed({ s, text, level: fixed, title }: { s?: number | null; text?: string; level?: 0 | 1 | 2 | 3; title?: string }) {
  if (!s && !text) return <span className="shrink-0 text-[11.5px] text-fg-3">not checked</span>;
  const level = fixed ?? (s! <= 2 ? 3 : s! <= 5 ? 2 : 1);
  return (
    <span className="flex shrink-0 items-center gap-2" title={title ?? (s ? `Answered the model check in ${s.toFixed(1)} s` : undefined)}>
      <span className="flex items-end gap-[2px]" aria-hidden>
        {[5, 8, 11].map((h, i) => (
          <span key={h} style={{ height: h }} className={cn("w-[3px] rounded-full", i < level ? "bg-accent" : "bg-line-3")} />
        ))}
      </span>
      <span className="min-w-[48px] text-right text-[12px] text-fg-2 tabular-nums">{text ?? `${s!.toFixed(1)} s`}</span>
    </span>
  );
}

/** "Answered the model check in 0.9 s · last task 1.9 s, 12 min ago" (the check's latency drives every estimate). */
function speedTitle(m: GeminiRow) {
  const check = m.latency_s ? `Answered the model check in ${m.latency_s.toFixed(1)} s` : "Not timed in the model check";
  return m.last_s ? `${check} · last task ${m.last_s.toFixed(1)} s${m.last_at ? `, ${ago(m.last_at)}` : ""}` : check;
}

/** Section title: icon tile, name, a muted qualifier, an optional action on the right and an optional note line under it. */
function SectionHead({ icon: Icon, name, sub, note, children }: { icon: React.ElementType; name: string; sub: string; note?: string; children?: React.ReactNode }) {
  return (
    <div className="px-2.5 pt-1.5 pb-1.5">
      <div className="flex items-center gap-2">
        <span className="grid size-6 shrink-0 place-items-center rounded-md bg-accent-soft text-accent-2 ring-1 ring-accent-line">
          <Icon className="size-3.5" />
        </span>
        <span className="min-w-0 flex-1 truncate whitespace-nowrap">
          <span className="text-[13px] font-semibold text-fg">{name}</span>{" "}
          <span className="ml-1 text-[11.5px] text-fg-3">{sub}</span>
        </span>
        {children}
      </div>
      {note && <p className="mt-0.5 pl-8 text-[11.5px] leading-snug text-fg-3">{note}</p>}
    </div>
  );
}

/** One choice of the radio group (a Gemini model, Gemma 4 12B or rules). ``unusable`` = shown, but cannot be picked. */
function Choice({ on, onPick, name, badge, sub, subTone, right, unusable }: {
  on: boolean;
  onPick: () => void;
  name: string;
  badge?: React.ReactNode;
  sub?: string;
  subTone?: "warn";
  right?: React.ReactNode;
  unusable?: boolean;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={on}
      aria-disabled={unusable || undefined}
      onClick={unusable ? undefined : onPick}
      title={sub ? `${name} · ${sub}` : name}
      className={cn(
        "group flex w-full items-center gap-3 rounded-lg px-2.5 py-[7px] text-left transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-accent",
        unusable ? "cursor-default" : "cursor-pointer",
        on ? "bg-accent-soft" : !unusable && "hover:bg-tint/[.05]",
      )}
    >
      <Radio on={on} />
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1.5 text-[13px] font-medium text-fg">
          <span className="truncate">{name}</span>
          {badge}
        </span>
        {sub && (
          <span className={cn("mt-px block text-[11.5px]", subTone === "warn" ? "leading-snug text-warn-2" : "truncate text-fg-3")}>{sub}</span>
        )}
      </span>
      {right}
    </button>
  );
}

function Radio({ on }: { on: boolean }) {
  return (
    <span
      className={cn(
        "grid size-4 shrink-0 place-items-center rounded-full ring-1 transition-colors duration-150",
        on ? "bg-accent text-fg-inverse ring-accent" : "ring-line-3 group-hover:ring-fg-4",
      )}
      aria-hidden
    >
      {on && <Check className="size-2.5" strokeWidth={3.5} />}
    </span>
  );
}

type Row = GeminiRow & { unchecked?: boolean; problem?: string };

/** When a model menu opens, put the keyboard focus on the chosen model (not on the Re-check button). */
export function focusCheckedOption(e: Event, root: HTMLElement | null) {
  const el = root?.querySelector<HTMLElement>('[role="radio"][aria-checked="true"]') ?? root?.querySelector<HTMLElement>('[role="radio"]');
  if (el) {
    e.preventDefault();
    el.focus();
  }
}

/**
 * The Gemini models usable on this key, then Gemma 4 12B (local) and Rules only. Shared by the top-bar menu and the composer
 * chip. The Gemini header says where the text goes (always on screen: the list below may scroll).
 */
export function ModelList({ onChosen, className }: { onChosen?: () => void; className?: string }) {
  const { provider } = useProvider();
  const { state, stateDown } = useShell();
  const choose = useChooseModel();
  const recheck = useRecheckModels();
  const [more, setMore] = useState(false);
  const offered = new Set((state?.providers ?? []).map((p) => p.id));
  const g = state?.gemini;
  const label = (id: string) => g?.models.find((m) => m.id === id)?.label ?? id;

  const usable: GeminiRow[] = (g?.models ?? []).filter((m) => m.ok && !m.alias);
  const fastest = usable.reduce<GeminiModel | undefined>((a, m) => (!a || (m.latency_s ?? 1e9) < (a.latency_s ?? 1e9) ? m : a), undefined);
  // the model in use is always listed first when it is not usable: never checked, out of quota, or the check failed
  const rows: Row[] = [...usable];
  if (g?.model && !usable.some((m) => m.id === g.model)) {
    const bad = g.models.find((m) => m.id === g.model && !m.ok);
    const fallback = "pick another model; until then the rules engine answers";
    rows.unshift(
      bad
        ? { ...bad, problem: `${unavailableReason(bad, label)} · ${fallback}` }
        : g.probe_error
          ? { id: g.model, label: g.label, ok: false, problem: `${probeErrorWord(g.probe_error)} · if Gemini does not answer, the rules engine does` }
          : { id: g.model, label: g.label, ok: true, unchecked: true },
    );
  }
  // models that cannot be picked (and aliases), minus the one already shown above
  const other = (g?.models ?? []).filter((m) => (!m.ok || m.alias) && !rows.some((r) => r.id === m.id));
  const checking = recheck.busy || !!g?.probing;
  const pick = (id: string, m?: GeminiModel) => {
    onChosen?.();
    void choose(id, m);
  };
  // arrow keys move between the options (Enter / Space chooses), as in a menu
  const onKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const radios = Array.from(e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]'));
    if (!radios.length) return;
    e.preventDefault();
    const i = radios.indexOf(document.activeElement as HTMLElement);
    const next =
      e.key === "Home" ? 0 : e.key === "End" ? radios.length - 1 : i < 0 ? 0 : (i + (e.key === "ArrowDown" ? 1 : -1) + radios.length) % radios.length;
    radios[next]?.focus();
  };

  if (!state)
    return (
      <p className={cn("px-2.5 py-3 text-[12px] leading-snug text-fg-3", className)}>
        {stateDown ? "The LabelTwin engine is not answering — retrying. The model can be chosen once it is back." : "Loading the models…"}
      </p>
    );

  return (
    <div role="radiogroup" aria-label="Language model for AI tasks" onKeyDown={onKeyDown} className={cn("flex flex-col", className)}>
      {stateDown && (
        <div className="mx-2.5 mb-1.5 flex items-start gap-2 rounded-lg bg-warn-2/10 px-2.5 py-2 text-[11.5px] leading-snug text-warn-2">
          <TriangleAlert className="mt-px size-3.5 shrink-0" />
          <span>Engine offline — retrying. These are the last known models; a choice works again once it is back.</span>
        </div>
      )}

      {g?.configured && offered.has("gemini") && (
        <section aria-label="Gemini models" className="pb-1">
          <SectionHead icon={Cloud} name="Gemini API" sub="Google · cloud" note="The request text goes to Google · synthetic data">
            <button
              type="button"
              onClick={recheck.run}
              disabled={checking}
              aria-label={checking ? "Checking the Gemini models" : `Re-check the Gemini models${g.probed_at ? ` (last check ${ago(g.probed_at)})` : ""}`}
              title={`Re-check: one short request to every Gemini model shows which answer on this key, and how fast${g.probed_at ? ` (last check ${ago(g.probed_at)})` : ""}`}
              className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-md px-1.5 py-1 text-[11.5px] whitespace-nowrap text-fg-3 transition-colors hover:bg-tint/[.05] hover:text-fg-2 disabled:cursor-default disabled:hover:bg-transparent"
            >
              <RefreshCw className={cn("size-3", checking && "animate-spin")} />
              {checking ? "Checking…" : g.probed_at ? ago(g.probed_at) : "Check models"}
            </button>
          </SectionHead>

          {g.probe_error && (
            <div className="mx-2.5 mb-1.5 flex items-start gap-2 rounded-lg bg-warn-2/10 px-2.5 py-2 text-[11.5px] leading-snug text-warn-2">
              <TriangleAlert className="mt-px size-3.5 shrink-0" />
              <span>Model check failed: {safeText(g.probe_error)}</span>
            </div>
          )}

          {rows.map((m) => {
            const on = provider === "gemini" && g.model === m.id;
            const sub = m.problem
              ? m.problem
              : m.unchecked
                ? checking
                  ? "checking this key…"
                  : "not checked on this key yet"
                : [m.note, m.served_by && m.served_by !== m.id ? `answered by ${label(m.served_by)}` : ""].filter(Boolean).join(" · ");
            return (
              <Choice
                key={m.id}
                on={on}
                onPick={() => pick("gemini", m)}
                unusable={!!m.problem}
                name={m.label}
                badge={
                  fastest && m.id === fastest.id && usable.length > 1 ? (
                    <span
                      title="Lowest latency in the last model check on this key"
                      className="shrink-0 rounded-full px-1.5 py-px text-[9.5px] font-semibold tracking-[.08em] text-fg-2 ring-1 ring-line-3"
                    >
                      FASTEST
                    </span>
                  ) : undefined
                }
                sub={sub}
                subTone={m.problem ? "warn" : undefined}
                right={!m.problem && !m.unchecked && <Speed s={m.latency_s} title={speedTitle(m)} />}
              />
            );
          })}

          {checking && rows.length === 0 && <div className="px-2.5 py-2 text-[12px] text-fg-3">Checking which models answer on this key…</div>}

          {other.length > 0 && (
            <div className="px-1 pt-0.5">
              <button
                type="button"
                aria-expanded={more}
                onClick={() => setMore((v) => !v)}
                className="flex w-full cursor-pointer items-center gap-1.5 rounded-md px-1.5 py-1 text-[11.5px] text-fg-3 transition-colors hover:text-fg-2"
              >
                <ChevronRight className={cn("size-3 transition-transform duration-200", more && "rotate-90")} />
                {other.length} other model{other.length === 1 ? "" : "s"} on this key
              </button>
              <AnimatePresence initial={false}>
                {more && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
                    className="overflow-hidden"
                  >
                    {/* its own scroll (5½ rows): expanding it never pushes Gemma, Rules and the footnote out of the menu */}
                    <ul className="max-h-[128px] overflow-y-auto overscroll-contain">
                      {other.map((m) => (
                        <li key={m.id} className="flex items-baseline justify-between gap-3 py-[3px] pr-2 pl-6 text-[11.5px]" title={m.error ? safeText(m.error) : undefined}>
                          <span className="shrink-0 text-fg-2">{shortModelName(m.label)}</span>
                          <span className="min-w-0 truncate text-right text-fg-3">{unavailableReason(m, (id) => shortModelName(label(id)))}</span>
                        </li>
                      ))}
                    </ul>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          )}
        </section>
      )}

      {(offered.has("ollama") || offered.has("rules")) && (
        <section aria-label="On this machine" className={cn(g?.configured && offered.has("gemini") && "mt-1 border-t border-line pt-1.5")}>
          <SectionHead icon={PROVIDER_ICON.ollama} name="On this machine" sub="private" />
          {offered.has("ollama") && (
            <Choice
              on={provider === "ollama"}
              onPick={() => pick("ollama")}
              name="Gemma 4 12B"
              badge={
                <span className={cn("shrink-0 text-[11px] font-normal", state.ollama.up ? "text-pass-2" : "text-warn-2")}>
                  {state.ollama.up ? "online" : "offline"}
                </span>
              }
              sub={state.ollama.up === false ? "Ollama is not running · the rules engine will answer" : "open-weights model via Ollama"}
              subTone={state.ollama.up === false ? "warn" : undefined}
              right={
                state.ollama.up !== false && (
                  <Speed text="10–50 s" level={1} title="Measured: about 9 s to interpret a request, 27 s to read a notice, 50 s to explain the translation findings" />
                )
              }
            />
          )}
          {offered.has("rules") && (
            <Choice
              on={provider === "rules"}
              onPick={() => pick("rules")}
              name="Rules only"
              sub="deterministic · no language model"
              right={<Speed text="< 1 s" level={3} title="Deterministic rules: no model call" />}
            />
          )}
        </section>
      )}

      <p className="mx-2.5 mt-1.5 mb-1 border-t border-line pt-2.5 text-[11.5px] leading-snug text-fg-3">
        Every answer is schema-validated and rule-checked — if a model fails, the rules engine answers and the result says so.
      </p>
    </div>
  );
}
