"use client";

import { Braces, Languages, MessageSquareText, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { CodeBlock } from "@/components/ui/code";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError, apiPost, refreshAll, useApi, useJob, useProvider } from "@/lib/api";
import type { JobView, Provenance } from "@/lib/types";
import { C2Panel } from "./c2";
import { DecisionLog, GateStops } from "./decision-log";
import { GenAIPanel } from "./genai";
import { Signature } from "./signature";
import type { Decision, Draft, DraftsResponse, ImplementResult, Overview, Preview } from "./types";

type JobKey = "interpret" | "implement" | "draft" | "preview";
const KIND: Record<string, JobKey> = {
  "prompt-interpret": "interpret",
  "implement-prompt": "implement",
  "phrase-draft": "draft",
  "phrase-preview": "preview",
};

function errText(e: unknown) {
  return e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e);
}

const ASKED: Record<string, string> = { gemini: "Gemini", ollama: "Gemma 4 12B" };

/** Why the rules engine wrote a draft the user asked a model for, e.g. "Gemini's draft was rejected: duplicates
 *  existing phrase PH-WARN-POWER-INJECTORS"; null when the requested model's draft was used. */
function fallbackNote(prov: Provenance | null | undefined) {
  if (!prov || prov.provider !== "rules" || !prov.fallback_reason) return null;
  const who = ASKED[prov.requested ?? ""] ?? "The model";
  const why = prov.fallback_reason;
  const m = /^rule checks rejected the LLM output: (.+)$/.exec(why);
  if (m) return `${who}'s draft was rejected: ${m[1]}`;
  if (/^schema validation failed/.test(why) || /^output is not JSON/.test(why)) return `${who}'s draft was rejected: ${why}`;
  return `${who} was not used: ${why}`;
}

function ViewSkeleton() {
  return (
    <div className="grid grid-cols-12 gap-4" aria-busy="true" aria-label="Loading">
      <div className="card-lit col-span-12 grid gap-6 p-5 xl:grid-cols-3">
        {[0, 1, 2].map((c) => (
          <div key={c} className="space-y-3">
            <Skeleton className="h-5 w-40" />
            <Skeleton className={c === 0 ? "h-[124px] w-full rounded-xl" : "h-[92px] w-full rounded-lg"} />
            {c === 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {[0, 1, 2, 3, 4].map((i) => (
                  <Skeleton key={i} className="h-7 w-24 rounded-full" />
                ))}
              </div>
            ) : (
              <Skeleton className="h-[168px] w-full rounded-lg" />
            )}
            <Skeleton className="h-[150px] w-full rounded-lg" />
          </div>
        ))}
      </div>
      <Skeleton className="col-span-12 h-[260px] rounded-lg xl:col-span-8" />
      <Skeleton className="col-span-12 h-[260px] rounded-lg xl:col-span-4" />
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ view */
export function PromptView() {
  const ov = useApi<Overview>("/api/prompt/overview");
  const dr = useApi<DraftsResponse>("/api/prompt/drafts");
  const active = useApi<{ job: JobView | null }>("/api/jobs/active", { refreshInterval: 1500 });
  const { provider } = useProvider();

  const [tab, setTab] = useState<"change" | "genai">("change");
  const [text, setText] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const [jsonId, setJsonId] = useState<string | null>(null);
  const [jobIds, setJobIds] = useState<Partial<Record<JobKey, string>>>({});
  /** a job request is on its way (the POST can take a moment on a busy machine): its button shows loading at once */
  const [starting, setStarting] = useState<JobKey | null>(null);
  const [pid, setPid] = useState<string | null>(null);
  const [freshPid, setFreshPid] = useState<string | null>(null);
  const handled = useRef(new Set<string>());
  const tabRef = useRef(tab);
  tabRef.current = tab;
  const seen = useRef(new Set<string>());

  /* deep link: /prompt#genai */
  useEffect(() => {
    if (window.location.hash === "#genai") setTab("genai");
  }, []);
  const changeTab = (v: string) => {
    const t = v === "genai" ? "genai" : "change";
    setTab(t);
    window.history.replaceState(null, "", t === "genai" ? "#genai" : window.location.pathname + window.location.search);
  };

  /* re-attach to a running job of this page after navigation */
  useEffect(() => {
    const j = active.data?.job;
    if (!j || seen.current.has(j.id)) return;
    seen.current.add(j.id);
    const k = KIND[j.kind];
    if (k) setJobIds((s) => (s[k] === j.id ? s : { ...s, [k]: j.id }));
  }, [active.data]);

  const first = (job: JobView) => {
    if (handled.current.has(job.id)) return false;
    handled.current.add(job.id);
    return true;
  };

  /* ---------------- jobs */
  const interpretJob = useJob<Decision>(jobIds.interpret ?? null, (job) => {
    if (!first(job)) return;
    if (job.status === "done" && job.result) {
      const d = job.result;
      setSelected(d.id);
      setFresh(d.id);
      if (tabRef.current !== "change") {
        // the verdict is shown in place on the change-request tab; elsewhere a toast tells where it went
        if (d.accepted) toast.success(`Accepted · ${d.change_request?.change_id ?? d.change_order}`, { description: d.headline });
        else toast(`Refused · ${d.headline}`, { description: "The reason is stored with the decision and in the ledger." });
      }
    } else toast.error("The request could not be interpreted", { description: job.error ?? undefined });
    refreshAll();
  });
  const implementJob = useJob<ImplementResult>(jobIds.implement ?? null, (job) => {
    if (!first(job)) return;
    if (job.status === "done") toast.success("C2 implemented", { description: "Print proofs verified · pending RA and QA e-signatures" });
    else toast.error(job.status === "refused" ? "C2 refused" : "C2 failed", { description: job.error ?? undefined });
    refreshAll();
  });
  const draftJob = useJob<Draft>(jobIds.draft ?? null, (job) => {
    if (!first(job)) return;
    if (job.status === "done" && job.result) {
      setPid(job.result.phrase_id);
      setFreshPid(job.result.phrase_id);
      const fb = fallbackNote(job.result.provenance);
      if (fb) toast.warning(`${job.result.phrase_id} drafted by the rules engine`, { description: `${fb} · six languages PENDING` });
      else toast.success(`${job.result.phrase_id} drafted`, { description: "Six languages PENDING — nothing prints until RA and linguists sign" });
    } else toast.error("Drafting failed", { description: job.error ?? undefined });
    refreshAll();
  });
  const previewJob = useJob<Preview>(jobIds.preview ?? null, (job) => {
    if (!first(job)) return;
    const p = job.result;
    if (job.status === "done" && p) {
      if (p.compiled) toast.success(`${p.label ?? p.variant_id} compiled · ${p.verdict}`, { description: "Verified blind by the Verify agent" });
      else toast(`${p.label ?? p.variant_id} refused`, { description: p.reason ?? undefined });
    } else toast.error("Preview failed", { description: job.error ?? undefined });
    refreshAll();
  });

  const anyRunning = [interpretJob.data, implementJob.data, draftJob.data, previewJob.data].some((j) => j?.status === "running");
  const busy = anyRunning || !!active.data?.job || starting !== null;
  /** from the click until the job's first state arrives */
  const launching = (k: JobKey, data: JobView | undefined) => starting === k || (!!jobIds[k] && !data);

  const start = useCallback(async (key: JobKey, path: string, body: unknown) => {
    setStarting(key);
    try {
      const job = await apiPost<JobView>(path, body);
      setJobIds((s) => ({ ...s, [key]: job.id }));
      seen.current.add(job.id);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) toast.error("Not now", { description: errText(e) });
      else toast.error("Request failed", { description: errText(e) });
      return false;
    } finally {
      setStarting((k) => (k === key ? null : k));
    }
  }, []);

  /* ---------------- derived */
  const data = ov.data;
  const decisions = useMemo(() => {
    const list = data?.decisions ?? [];
    const r = interpretJob.data?.status === "done" ? interpretJob.data.result : null;
    return r && !list.some((d) => d.id === r.id) ? [r, ...list] : list;
  }, [data?.decisions, interpretJob.data]);
  const current = decisions.find((d) => d.id === selected) ?? decisions[0] ?? null;
  const interpretView = interpretJob.data && interpretJob.data.status !== "done" ? interpretJob.data : null;

  const c2 = data?.c2;
  const implJob = implementJob.data ?? null;
  /* once the overview shows C2 implemented, the result replaces the job box */
  useEffect(() => {
    if (c2 && (c2.status === "implemented" || c2.status === "released") && jobIds.implement && implJob?.status === "done") {
      setJobIds((s) => ({ ...s, implement: undefined }));
    }
  }, [c2, jobIds.implement, implJob?.status]);

  const drafts = useMemo<DraftsResponse | undefined>(() => {
    const base = dr.data;
    if (!base) return base;
    let list = base.drafts;
    const nd = draftJob.data?.status === "done" ? draftJob.data.result : null;
    if (nd && !list.some((x) => x.phrase_id === nd.phrase_id)) list = [nd, ...list];
    const pv = previewJob.data?.status === "done" ? previewJob.data.result : null;
    if (pv && (pv as Preview & { phrase_id?: string }).phrase_id) {
      const ppid = (pv as Preview & { phrase_id?: string }).phrase_id;
      list = list.map((x) => {
        if (x.phrase_id !== ppid) return x;
        const old = x.previews.find((p) => p.variant_id === pv.variant_id);
        if (old && (old.seq ?? 0) > (pv.seq ?? 0)) return x;
        const merged = { ...old, ...pv } as Preview;
        const order = base.previews.map((p) => p.variant_id);
        const next = [...x.previews.filter((p) => p.variant_id !== pv.variant_id), merged].sort((a, b) => order.indexOf(a.variant_id) - order.indexOf(b.variant_id));
        return { ...x, previews: next };
      });
    }
    return { ...base, drafts: list };
  }, [dr.data, draftJob.data, previewJob.data]);

  /* ---------------- actions */
  const interpret = () => {
    const t = text.trim();
    if (!t) return;
    start("interpret", "/api/prompt/interpret", { text: t, provider });
  };
  const focusComposer = (t?: string) => {
    if (t != null) setText(t);
    changeTab("change");
    requestAnimationFrame(() => {
      const el = document.getElementById("prompt-request") as HTMLTextAreaElement | null;
      el?.scrollIntoView({ behavior: "smooth", block: "center" });
      el?.focus({ preventScroll: true });
    });
  };
  const goC2 = () => document.getElementById("c2")?.scrollIntoView({ behavior: "smooth", block: "start" });
  const selectDecision = (id: string) => {
    const d = decisions.find((x) => x.id === id);
    if (d) setText(d.prompt);
    setSelected(id);
    setFresh(null);
    if (interpretJob.data && interpretJob.data.status !== "running") setJobIds((s) => ({ ...s, interpret: undefined }));
    document.getElementById("studio-scroll")?.scrollTo({ top: 0, behavior: "smooth" });
  };
  const approvedExample = data?.examples.find((x) => x.id === "co-0002")?.text;

  /* "Your words" starts with the prompt of the decision on show */
  const prefilled = useRef(false);
  useEffect(() => {
    if (prefilled.current || !data) return;
    prefilled.current = true;
    if (current) setText((t) => t || current.prompt);
  }, [data, current]);

  const json = useApi<Record<string, unknown>>(jsonId ? `/api/prompt/decisions/${jsonId}` : null);

  return (
    <Tabs value={tab} onValueChange={changeTab}>
      <PageHeader
        eyebrow="Change control"
        title="Prompt-to-Label"
        meta={<SyntheticChip />}
        description="Ask in plain words. The model drafts a change request; QMS rules decide; people sign."
        actions={
          <TabsList variant="pill" aria-label="Prompt-to-Label mode">
            <TabsTrigger value="change">
              <MessageSquareText /> Change request
            </TabsTrigger>
            <TabsTrigger value="genai">
              <Languages /> GenAI phrase drafting
            </TabsTrigger>
          </TabsList>
        }
      />

      {ov.error && !data ? (
        <Callout
          tone="fail"
          title="The Prompt-to-Label data could not be loaded"
          action={
            <Button size="sm" variant="secondary" icon={<RotateCcw className="size-3.5" />} onClick={() => ov.mutate()}>
              Retry
            </Button>
          }
        >
          {errText(ov.error)} — is the LabelTwin API running?
        </Callout>
      ) : !data || !c2 ? (
        <ViewSkeleton />
      ) : (
        <>
          <TabsContent value="change">
            <Stagger className="grid grid-cols-12 items-stretch gap-4" step={0.07}>
              <StaggerItem className="col-span-12">
                <Signature
                  register={data.register}
                  examples={data.examples}
                  current={current}
                  fresh={fresh}
                  onRevealed={() => setFresh(null)}
                  text={text}
                  setText={(t) => setText(t)}
                  onInterpret={interpret}
                  job={interpretView}
                  launching={launching("interpret", interpretJob.data)}
                  provider={provider}
                  c2Status={c2.status}
                  onUseSuggestion={(t) => focusComposer(t)}
                  onGoC2={goC2}
                  onOpenJson={() => current && setJsonId(current.id)}
                />
              </StaggerItem>
              <StaggerItem className="col-span-12 xl:col-span-8">
                <DecisionLog items={decisions} total={Math.max(data.decision_count, decisions.length)} selected={current?.id ?? null} onSelect={selectDecision} className="h-full" />
              </StaggerItem>
              <StaggerItem className="col-span-12 xl:col-span-4">
                <GateStops stops={data.stops} className="h-full" />
              </StaggerItem>
            </Stagger>

            <C2Panel
              className="mt-10"
              c2={c2}
              decisions={decisions}
              job={implJob}
              launching={launching("implement", implementJob.data)}
              onImplement={() => start("implement", "/api/prompt/implement", { decision_id: c2.candidate })}
              onUseApproved={() => focusComposer(approvedExample)}
            />
          </TabsContent>

          <TabsContent value="genai">
            {dr.error && !drafts ? (
              <Callout tone="fail" title="The phrase drafts could not be loaded">
                {errText(dr.error)}
              </Callout>
            ) : !drafts ? (
              <ViewSkeleton />
            ) : (
              <GenAIPanel
                data={drafts}
                draftJob={draftJob.data ?? null}
                previewJob={previewJob.data ?? null}
                draftLaunching={launching("draft", draftJob.data)}
                previewLaunching={launching("preview", previewJob.data)}
                busy={busy}
                pid={pid}
                setPid={setPid}
                freshPid={freshPid}
                onDraft={(request) => start("draft", "/api/prompt/draft", { request: request.trim(), provider })}
                onPreview={(p, variant) => start("preview", `/api/prompt/drafts/${p}/preview`, { variant })}
              />
            )}
          </TabsContent>
        </>
      )}

      <Sheet
        open={!!jsonId}
        onOpenChange={(v) => !v && setJsonId(null)}
        title={
          <span className="flex items-center gap-2">
            <Braces className="size-4 text-fg-3" /> Decision record
          </span>
        }
        description={jsonId ? `out/prompt/${jsonId}.json · as the engine stored it` : undefined}
        width={640}
      >
        {json.error ? (
          <Callout tone="fail">{errText(json.error)}</Callout>
        ) : json.data && jsonId ? (
          <CodeBlock value={json.data} />
        ) : (
          <Skeleton className="h-96 w-full rounded-lg" />
        )}
      </Sheet>
    </Tabs>
  );
}
