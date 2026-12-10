"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useSearchParams } from "next/navigation";
import { Ban, Eye, EyeOff, FileText, FileUp, Hourglass, RotateCw, ScanLine, ScanSearch, Ticket as TicketIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Dropzone } from "@/components/ui/dropzone";
import { PageHeader, SyntheticChip } from "@/components/ui/page-header";
import { Stagger, StaggerItem } from "@/components/ui/stagger";
import { ApiError, apiPost, apiUpload, refreshAll, useApi, useJob } from "@/lib/api";
import type { JobView } from "@/lib/types";
import { cn } from "@/lib/utils";
import { InspectionDetails } from "./details";
import { fmtBytes, MIN_SCAN_MS, revealPlan } from "./format";
import { cap, Swatch } from "./parts";
import { ProofStage, type Focus, type StageMode } from "./proof";
import { ReviewChecking, ReviewIdle, ReviewNotice, ReviewResult } from "./review";
import { JobTicket, PortfolioPicker } from "./source-picker";
import type { Artwork, BusyDetail, InspectRequest, InspectResult, InspectStart, SourcesView, Ticket } from "./types";

type Phase = "idle" | "staging" | "checking" | "done" | "busy" | "refused" | "failed" | "error";
interface Problem {
  title: string;
  message: string;
}

const ENTER = [0.22, 1, 0.36, 1] as const;
const ACCEPT = ".pdf,.png,application/pdf,image/png";
/** the bento row fills the recording viewport (1536 x 820) below the header, so the whole signature is above the fold */
const ROW_H = "lg:h-[clamp(520px,calc(100dvh-236px),690px)]";

function errText(e: unknown) {
  if (e instanceof ApiError || e instanceof Error) return e.message;
  return String(e);
}

function isBusy(d: unknown): d is BusyDetail {
  return !!d && typeof d === "object" && (d as BusyDetail).busy === true;
}

/** Label Inspector: any artwork on the light table, checked blind; findings become review comments pinned to the proof. */
export function InspectorView() {
  const params = useSearchParams();
  const reduce = useReducedMotion();
  const src = useApi<SourcesView>("/api/inspector/sources");
  const sources = src.data;

  const [phase, setPhase] = useState<Phase>("idle");
  const [artwork, setArtwork] = useState<Artwork | null>(null);
  const [req, setReq] = useState<InspectRequest | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [result, setResult] = useState<InspectResult | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [revealing, setRevealing] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState<BusyDetail | null>(null);
  const [ticket, setTicket] = useState<Ticket>({ variant_hint: null, lot: null });
  const [ticketOpen, setTicketOpen] = useState(false);
  const [view, setView] = useState<"overlay" | "engine">("overlay");
  const [showVerified, setShowVerified] = useState(true);
  const [active, setActive] = useState<number | null>(null);
  const [hot, setHot] = useState<number | null>(null);
  const [stagingName, setStagingName] = useState<string | null>(null);

  const fileInput = useRef<HTMLInputElement>(null);
  const startedAt = useRef(0);
  const handled = useRef(new Set<string>());
  const timers = useRef<number[]>([]);
  const objectUrl = useRef<string | null>(null);
  const autoRan = useRef(false);

  const clearTimers = () => {
    timers.current.forEach((t) => window.clearTimeout(t));
    timers.current = [];
  };
  useEffect(
    () => () => {
      clearTimers();
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    },
    [],
  );

  const plan = useMemo(() => (result ? revealPlan(result) : null), [result]);

  /* ------------------------------------------------------------------------------- the job lands */
  const onDone = useCallback(
    (j: JobView<InspectResult>) => {
      if (handled.current.has(j.id)) return; // refreshAll() re-fetches the job too - act once
      handled.current.add(j.id);
      // a cached (instant) result still shows the verifier reading for a moment
      const wait = Math.max(0, MIN_SCAN_MS - (Date.now() - startedAt.current));
      timers.current.push(
        window.setTimeout(() => {
          if (j.status === "done" && j.result) {
            const res = j.result;
            const p = revealPlan(res);
            setResult(res);
            setArtwork(res.artwork);
            setRunId(j.id);
            setActive(null);
            setHot(null);
            setRevealing(!reduce);
            setPhase("done");
            timers.current.push(window.setTimeout(() => setRevealing(false), reduce ? 0 : p.total * 1000));
            if (j.mutating) void refreshAll();
          } else if (j.status === "refused") {
            setProblem({ title: "The Verify agent cannot tell which label this is", message: (j.error ?? "").replace(/^Cannot verify this file:\s*/, "") });
            setPhase("refused");
          } else {
            setProblem({ title: "The check failed", message: j.error ?? "The engine stopped without a result." });
            setPhase("failed");
          }
        }, wait),
      );
    },
    [reduce],
  );
  const { data: job } = useJob<InspectResult>(phase === "checking" ? jobId : null, onDone);

  /* ------------------------------------------------------------------------------- start a check */
  const run = useCallback(async (body: InspectRequest, pending?: Artwork | null) => {
    clearTimers();
    setProblem(null);
    setBusy(null);
    setActive(null);
    setHot(null);
    setView("overlay");
    setResult(null);
    setRevealing(false);
    setReq(body);
    if (pending !== undefined) setArtwork(pending);
    setPhase("staging");
    try {
      const out = await apiPost<InspectStart>("/api/inspector/inspect", body);
      startedAt.current = Date.now();
      setArtwork(out.artwork);
      setJobId(out.job.id);
      setPhase("checking");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && isBusy(e.detail)) {
        setBusy(e.detail);
        setPhase("busy");
      } else {
        setProblem({ title: "The check could not start", message: errText(e) });
        setPhase("error");
      }
    }
  }, []);

  // the demo file is on the light table the moment it is chosen (its PNG twin is the same 300-dpi raster)
  const demoPreview = useMemo<Artwork | null>(
    () =>
      sources?.demo.preview_url
        ? {
            source: "demo", upload_id: null, name: sources.demo.name, kind: "pdf", size_bytes: sources.demo.size_bytes ?? 0,
            sha256: "", pages: 1, raster_url: sources.demo.preview_url, raster_w: null, raster_h: null,
            file_url: sources.demo.pdf_url, page_mm: null, variant_id: null, version: null,
          }
        : null,
    [sources],
  );
  const runDemo = useCallback(() => {
    void run({ source: "demo", variant_hint: ticket.variant_hint, lot: ticket.lot }, demoPreview);
  }, [run, ticket, demoPreview]);

  const runPortfolio = useCallback((variant: string) => void run({ source: "portfolio", variant }, null), [run]);

  const onFile = useCallback(
    async (f: File) => {
      const ext = f.name.toLowerCase().split(".").pop() ?? "";
      const okType = ["pdf", "png"].includes(ext) || ["application/pdf", "image/png"].includes(f.type);
      const maxMb = sources?.limits.max_mb ?? 20;
      if (!okType || f.size > maxMb * 1024 * 1024) {
        clearTimers();
        setResult(null);
        setArtwork(null);
        setProblem({
          title: "This file cannot be inspected",
          message: !okType
            ? `“${f.name}” is not a PDF or PNG. Export the artwork as a PDF (with its text layer) or as a PNG raster.`
            : `“${f.name}” is ${fmtBytes(f.size)} — larger than ${maxMb} MB. Label artwork is usually well under 1 MB.`,
        });
        setPhase("error");
        return;
      }
      clearTimers();
      setProblem(null);
      setResult(null);
      setStagingName(f.name);
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = null;
      // a PNG can be shown right away; a PDF is rasterised by the API exactly like the verifier reads it
      let preview: Artwork | null = null;
      if (ext === "png" || f.type === "image/png") {
        objectUrl.current = URL.createObjectURL(f);
        preview = {
          source: "upload", upload_id: null, name: f.name, kind: "png", size_bytes: f.size, sha256: "", pages: 1,
          raster_url: objectUrl.current, raster_w: null, raster_h: null, file_url: null, page_mm: null, variant_id: null, version: null,
        };
      }
      setArtwork(preview);
      setReq({ source: "upload" });
      setPhase("staging");
      try {
        const form = new FormData();
        form.append("file", f);
        const a = await apiUpload<Artwork>("/api/inspector/uploads", form);
        await run({ source: "upload", upload_id: a.upload_id, variant_hint: ticket.variant_hint, lot: ticket.lot }, a);
      } catch (e) {
        setArtwork(null);
        setProblem({ title: "This file cannot be inspected", message: errText(e) });
        setPhase("error");
      } finally {
        setStagingName(null);
      }
    },
    [run, sources?.limits.max_mb, ticket],
  );

  const applyTicket = useCallback(
    (t: Ticket) => {
      setTicket(t);
      const changed = t.variant_hint !== ticket.variant_hint || t.lot !== ticket.lot;
      if (req && req.source !== "portfolio" && (req.source === "demo" || req.upload_id) && (changed || phase === "refused")) {
        void run({ ...req, variant_hint: t.variant_hint, lot: t.lot });
      } else if (changed) {
        toast.message("Job ticket set", { description: "It applies to the next uploaded file or the demo file." });
      }
    },
    [req, run, ticket, phase],
  );

  /* ------------------------------------------------------------------------------- busy: wait and retry */
  // poll the blocking job itself (not the shared "active" slot, whose cached answer may be stale) and retry once it ends
  const { data: blocker } = useJob(phase === "busy" ? (busy?.job.id ?? null) : null);
  useEffect(() => {
    if (phase !== "busy" || !req || !blocker || blocker.id !== busy?.job.id) return;
    if (blocker.status !== "running") void run(req);
  }, [phase, req, blocker, busy, run]);

  /* ------------------------------------------------------------------------------- deep link ?variant= */
  const wanted = params.get("variant");
  useEffect(() => {
    if (!sources || !wanted || autoRan.current) return;
    autoRan.current = true;
    if (sources.portfolio.some((p) => p.variant_id === wanted)) runPortfolio(wanted);
    else toast.warning("No released label with that id", { description: wanted });
  }, [sources, wanted, runPortfolio]);

  /* ------------------------------------------------------------------------------- keyboard: J / K / Esc */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t?.closest("input, textarea, select, [contenteditable=true], [role=dialog], [data-radix-popper-content-wrapper]")) return;
      if (phase !== "done" || !result || !result.areas.length) return;
      const ids = result.areas.map((a) => a.id);
      const k = e.key.toLowerCase();
      if (k === "j" || k === "k") {
        e.preventDefault();
        setView("overlay");
        setActive((cur) => {
          if (cur == null) return k === "j" ? ids[0] : ids[ids.length - 1];
          const i = ids.indexOf(cur);
          return ids[(i + (k === "j" ? 1 : ids.length - 1)) % ids.length];
        });
      } else if (e.key === "Escape") {
        setActive(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [phase, result]);

  const selectArea = useCallback((id: number) => {
    setView("overlay");
    setActive((cur) => (cur === id ? null : id));
  }, []);
  const showArea = useCallback((id: number) => {
    setView("overlay");
    setActive(id);
    document.getElementById("studio-scroll")?.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  /* ------------------------------------------------------------------------------- derived view state */
  const working = phase === "staging" || phase === "checking";
  const mode: StageMode =
    phase === "staging"
      ? "staging"
      : phase === "checking"
        ? "scanning"
        : phase === "done"
          ? revealing
            ? "reveal"
            : "done"
          : (phase === "refused" || phase === "failed" || phase === "busy") && artwork
            ? "still"
            : "empty";
  const zoomBox = active != null ? (result?.areas.find((a) => a.id === active)?.box ?? null) : null;
  const focus: Focus | null = hot != null ? { area: hot } : active != null ? { area: active } : null;
  const isPortfolio = req?.source === "portfolio";
  const label = result?.artwork.name ?? artwork?.name ?? (req?.source === "demo" ? sources?.demo.name : stagingName) ?? null;
  const checkTitle =
    req?.source === "portfolio" ? `Checking ${req.variant} (read-only)` : req?.source === "demo" ? "Checking the demo file" : `Checking ${label ?? "the upload"}`;
  const stagingText =
    phase === "staging" ? (stagingName ? `Uploading ${stagingName}` : req?.source === "portfolio" ? "Loading the released label" : "Preparing the artwork") : undefined;

  if (src.error && !sources) {
    return (
      <>
        <Header />
        <Callout
          tone="fail"
          title="The inspector could not reach the LabelTwin API"
          action={
            <Button size="sm" icon={<RotateCw className="size-3.5" />} loading={src.isValidating} onClick={() => void src.mutate()}>
              Try again
            </Button>
          }
        >
          {errText(src.error)}. The rule packs, the demo file and the released labels are read live from the engine.
        </Callout>
      </>
    );
  }

  return (
    <>
      <Header
        actions={
          <>
            <PortfolioPicker labels={sources?.portfolio ?? []} current={isPortfolio ? (req?.variant ?? null) : null} onPick={runPortfolio} disabled={working || !sources} />
            <Button variant="secondary" icon={<FileUp className="size-4" />} onClick={() => fileInput.current?.click()} disabled={working}>
              Upload
            </Button>
            <Button
              variant="gold"
              icon={<ScanSearch className="size-4" />}
              onClick={runDemo}
              loading={working && req?.source === "demo"}
              disabled={working || !sources}
            >
              Use the demo file
            </Button>
          </>
        }
      />
      <input
        ref={fileInput}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) void onFile(f);
          e.target.value = "";
        }}
      />

      <Stagger className="grid grid-cols-12 gap-4" step={0.08}>
        {/* ------------------------------------------------------------------ the proof (signature) */}
        <StaggerItem className={cn("col-span-12 lg:col-span-7", ROW_H)}>
          <section className="card-lit flex h-full min-h-[460px] flex-col lg:min-h-0" aria-label="Proof">
            <header className="flex min-h-[58px] items-center justify-between gap-3 px-5 pt-3.5 pb-3">
              <div className="flex min-w-0 items-center gap-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-tint/[.05] text-fg-2 ring-1 ring-line [&_svg]:size-4">
                  {artwork || result ? <FileText /> : <ScanLine />}
                </span>
                <div className="min-w-0">
                  <div className={cn("truncate text-[14px] leading-5 font-semibold text-fg", (artwork || result) && "mono text-[13px]")} title={label ?? undefined}>
                    {mode === "empty" ? "Light table" : (label ?? "Artwork")}
                  </div>
                  <div className="truncate text-[12.5px] leading-5 text-fg-3">
                    <ProofSubtitle phase={phase} result={result} artwork={artwork} />
                  </div>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <JobTicket
                  variants={sources?.variants ?? []}
                  ticket={isPortfolio && result ? result.ticket : ticket}
                  onApply={applyTicket}
                  disabled={working}
                  applyLabel={req && req.source !== "portfolio" && phase !== "idle" ? "Apply and re-check" : "Apply"}
                  note={isPortfolio ? "A released label is checked against its own variant and the current ERP lot — no ticket needed." : null}
                  open={ticketOpen}
                  onOpenChange={setTicketOpen}
                />
              </div>
            </header>

            <div className="relative flex min-h-0 flex-1 px-3">
              <AnimatePresence>
                {result && phase === "done" && result.images.annotated_url && (
                  <motion.div
                    role="radiogroup"
                    aria-label="Proof view"
                    initial={{ opacity: 0, y: -4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.3, ease: ENTER, delay: revealing ? 0.6 : 0 }}
                    className="absolute top-3 left-6 z-10 inline-flex rounded-[10px] border border-line-2 bg-overlay/90 p-0.5 shadow-overlay backdrop-blur"
                  >
                    {(["overlay", "engine"] as const).map((v) => (
                      <button
                        key={v}
                        type="button"
                        role="radio"
                        aria-checked={view === v}
                        onClick={() => setView(v)}
                        className={cn(
                          "relative h-7 cursor-pointer rounded-[8px] px-2.5 text-[12.5px] font-medium transition-colors",
                          view === v ? "text-fg" : "text-fg-3 hover:text-fg-2",
                        )}
                      >
                        {view === v && (
                          <motion.span
                            layoutId="proof-view"
                            className="absolute inset-0 rounded-[8px] bg-raised shadow-control ring-1 ring-line-2"
                            transition={{ type: "spring", stiffness: 500, damping: 40 }}
                          />
                        )}
                        <span className="relative">{v === "overlay" ? "Review" : "Engine proof"}</span>
                      </button>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
              <ProofStage
                mode={mode}
                artwork={artwork}
                result={result}
                runId={runId}
                plan={plan}
                view={view}
                focus={focus}
                onFocus={(f) => setHot(f?.area ?? null)}
                onSelectArea={selectArea}
                zoomBox={zoomBox}
                onFit={() => setActive(null)}
                showVerified={showVerified}
                statusText={stagingText}
                onDropFile={(f) => void onFile(f)}
                empty={<LightTableIdle sources={sources} onFile={(f) => void onFile(f)} onDemo={runDemo} busyNote={phase === "busy"} />}
              />
            </div>

            <footer className="flex min-h-[44px] flex-wrap items-center justify-between gap-x-4 gap-y-1 px-5 py-2.5">
              {result && phase === "done" ? (
                <>
                  <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1">
                    {result.findings.some((f) => !f.policy) && <Swatch tone="fail" label="Failed clause" />}
                    {result.findings.some((f) => f.policy) && <Swatch tone="warn" label="Company policy" />}
                    {result.evidence_ok.length > 0 && (
                      <button
                        type="button"
                        aria-pressed={showVerified}
                        onClick={() => setShowVerified((v) => !v)}
                        className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md px-1.5 text-[12px] text-fg-3 transition-colors hover:bg-tint/[.05] hover:text-fg-2"
                        title={showVerified ? "Hide the verified elements" : "Show the verified elements"}
                      >
                        <Swatch tone="pass" label={`${result.evidence_ok.length} verified elements`} />
                        {showVerified ? <Eye className="size-3.5" /> : <EyeOff className="size-3.5" />}
                      </button>
                    )}
                  </div>
                  <span className="text-[12px] text-fg-3">
                    {result.artifact.text_from} · <span className="tnum">{Math.round(result.artifact.dpi)}</span> dpi ·{" "}
                    <span className="tnum">
                      {result.artifact.page_mm[0]} × {result.artifact.page_mm[1]}
                    </span>{" "}
                    mm
                  </span>
                </>
              ) : (
                <span className="min-w-0 truncate text-[12px] text-fg-3">
                  Up to {sources?.limits.max_mb ?? 20} MB · read at 300 dpi, exactly like the verifier · uploads are recorded in the audit ledger
                </span>
              )}
            </footer>
          </section>
        </StaggerItem>

        {/* ------------------------------------------------------------------ the review */}
        <StaggerItem className={cn("col-span-12 lg:col-span-5", ROW_H)}>
          <section className="card relative h-full min-h-[560px] overflow-hidden lg:min-h-0" aria-label="Review" aria-live="polite">
            <AnimatePresence initial={false}>
              <motion.div
                key={phase === "done" ? `done-${runId}` : phase === "checking" || phase === "staging" ? "checking" : phase}
                className="absolute inset-0"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, transition: { duration: 0.18 } }}
                transition={{ duration: 0.3, ease: ENTER }}
              >
                {phase === "done" && result ? (
                  <ReviewResult
                    result={result}
                    plan={plan}
                    active={active}
                    hot={hot}
                    onSelect={selectArea}
                    onHover={setHot}
                    animateIn={revealing}
                    seeded={result.source === "demo" ? sources?.demo.seeded : null}
                  />
                ) : phase === "staging" || phase === "checking" ? (
                  <ReviewChecking
                    job={phase === "checking" ? (job ?? null) : null}
                    title={phase === "staging" ? (stagingText ?? "Preparing the check") : checkTitle}
                    note={
                      isPortfolio
                        ? "A released label is read-only: checked against its own variant and the current ERP lot, nothing is recorded."
                        : "Inspections of uploaded files and of the demo file are recorded in the audit ledger."
                    }
                  />
                ) : phase === "busy" ? (
                  <ReviewNotice
                    tone="info"
                    icon={<Hourglass />}
                    title="Waiting for another job to finish"
                    actions={
                      <Button size="sm" variant="ghost" onClick={() => setPhase(artwork ? "failed" : "idle")}>
                        Cancel
                      </Button>
                    }
                  >
                    “{busy?.job.label ?? "Another job"}” is writing the audit ledger. Inspections are recorded there too, so this check starts by itself
                    as soon as it finishes.
                  </ReviewNotice>
                ) : phase === "refused" ? (
                  <ReviewNotice
                    tone="warn"
                    icon={<Ban />}
                    title={problem?.title}
                    actions={
                      <>
                        <Button size="sm" variant="primary" icon={<TicketIcon className="size-3.5" />} onClick={() => setTicketOpen(true)}>
                          Name the expected label
                        </Button>
                        <Button size="sm" variant="ghost" onClick={runDemo}>
                          Use the demo file instead
                        </Button>
                      </>
                    }
                  >
                    <span className="block">{cap(problem?.message)}.</span>
                    <span className="mt-1.5 block">
                      The blind check picks the rule packs from the label control number on the artwork. Name the expected label in the job ticket
                      and the verifier checks the file against it — a mismatch then becomes a finding.
                    </span>
                  </ReviewNotice>
                ) : phase === "failed" || phase === "error" ? (
                  <ReviewNotice
                    tone="fail"
                    title={problem?.title}
                    actions={
                      <>
                        {phase === "failed" && req && (
                          <Button size="sm" variant="primary" icon={<RotateCw className="size-3.5" />} onClick={() => void run(req)}>
                            Try again
                          </Button>
                        )}
                        <Button size="sm" variant={phase === "failed" ? "ghost" : "primary"} icon={<FileUp className="size-3.5" />} onClick={() => fileInput.current?.click()}>
                          Choose another file
                        </Button>
                        <Button size="sm" variant="ghost" onClick={runDemo}>
                          Use the demo file
                        </Button>
                      </>
                    }
                  >
                    {problem?.message}
                  </ReviewNotice>
                ) : (
                  <ReviewIdle sources={sources} />
                )}
              </motion.div>
            </AnimatePresence>
          </section>
        </StaggerItem>
      </Stagger>

      <AnimatePresence>
        {result && phase === "done" && <InspectionDetails key={runId ?? result.key} result={result} onShowArea={showArea} />}
      </AnimatePresence>
    </>
  );
}

function Header({ actions }: { actions?: React.ReactNode }) {
  return (
    <PageHeader
      eyebrow="Assurance"
      title={
        <span className="inline-flex flex-wrap items-center gap-x-3.5 gap-y-1">
          Label Inspector
          <SyntheticChip className="translate-y-[2px]" />
        </span>
      }
      description="Drop in any artwork. The blind Verify agent pins every finding to its clause."
      actions={actions}
    />
  );
}

function ProofSubtitle({ phase, result, artwork }: { phase: Phase; result: InspectResult | null; artwork: Artwork | null }) {
  if (phase === "done" && result) {
    const r = result.report;
    return (
      <>
        <span className="mono text-fg-2">{r.variant_id}</span> · identified by {r.identified_by}
        {result.ticket.variant_hint && result.source !== "portfolio" ? " (job ticket)" : ""}
      </>
    );
  }
  if (phase === "staging") return <>Preparing the 300 dpi raster</>;
  if (phase === "checking") return <>Identifying the label from the artwork…</>;
  if (phase === "refused") return <>Not identified — no label control number the verifier knows</>;
  if (phase === "busy") return <>Queued behind another job</>;
  if (artwork && (phase === "failed" || phase === "error")) return <>{fmtBytes(artwork.size_bytes)}</>;
  return <>Drop a PDF or PNG anywhere on it</>;
}

/** Before the first check: the light table is one big drop target, with the demo artwork ready to inspect. */
function LightTableIdle({
  sources,
  onFile,
  onDemo,
  busyNote,
}: {
  sources?: SourcesView;
  onFile: (f: File) => void;
  onDemo: () => void;
  busyNote?: boolean;
}) {
  const demo = sources?.demo;
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 overflow-y-auto p-6">
      <motion.div
        className="w-full max-w-[460px]"
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, ease: ENTER, delay: 0.12 }}
      >
        <Dropzone
          accept={ACCEPT}
          onFile={onFile}
          disabled={busyNote}
          title="Drop label artwork to inspect"
          hint="A PDF with its text layer, or a PNG raster"
          className="bg-card/85 shadow-card [&>span:first-child]:animate-float"
        />
      </motion.div>
      <div className="flex w-full max-w-[460px] items-center gap-3 text-[11.5px] font-medium tracking-[.08em] text-fg-3 uppercase">
        <span className="h-px flex-1 bg-line-2" />
        or
        <span className="h-px flex-1 bg-line-2" />
      </div>
      <motion.button
        type="button"
        onClick={onDemo}
        disabled={!demo || busyNote}
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, ease: ENTER, delay: 0.22 }}
        className="group card card-hover flex w-full max-w-[460px] cursor-pointer items-center gap-4 p-3 text-left disabled:cursor-not-allowed disabled:opacity-60"
      >
        <span className="relative grid h-[66px] w-[110px] shrink-0 place-items-center overflow-hidden rounded-[4px] bg-paper shadow-artwork ring-1 ring-line transition-transform duration-300 group-hover:-rotate-1 group-hover:scale-[1.03]">
          {demo?.thumb_url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={demo.thumb_url} alt="" className="size-full object-contain" />
          )}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[13.5px] font-semibold text-fg">Inspect the demo file</span>
          <span className="mono mt-0.5 block truncate text-[12px] text-fg-2">{demo?.name ?? "…"}</span>
          <span className="mt-0.5 block text-[12px] leading-snug text-fg-3">
            {demo
              ? `${cap(demo.description.split(" - ")[0])}${demo.seeded.length ? ` · ${demo.seeded.length} planted errors` : ""} · ${fmtBytes(demo.size_bytes)}`
              : "Loading…"}
          </span>
        </span>
        <ScanSearch className="mr-1 size-4 shrink-0 text-fg-3 transition-colors group-hover:text-accent-2" />
      </motion.button>
    </div>
  );
}
