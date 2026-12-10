import { Bento } from "@/components/landing/bento";
import { ChangeStory } from "@/components/landing/change-story";
import { FinalCta, Footer } from "@/components/landing/cta";
import { Flow } from "@/components/landing/flow";
import { Hero } from "@/components/landing/hero";
import { Metrics } from "@/components/landing/metrics";
import { LandingMotionCss } from "@/components/landing/motion-css";
import { LandingNav } from "@/components/landing/nav";
import { Trust } from "@/components/landing/trust";
import type { Evidence, Showcase, TqaMatrix, TqaRaw, ValidationRaw } from "@/components/landing/types";

export const dynamic = "force-dynamic";

const API = process.env.LABELTWIN_API ?? "http://127.0.0.1:8765";

/** GET with a hard timeout: a stalled API must never leave the front page spinning. */
async function getJson<T>(path: string): Promise<T | null> {
  try {
    const r = await fetch(`${API}${path}`, { cache: "no-store", signal: AbortSignal.timeout(2500) });
    return r.ok ? ((await r.json()) as T) : null;
  } catch {
    return null;
  }
}

const num = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

/** Every field the measured sections read. A partial payload (e.g. eval not run yet) renders the degraded page. */
function complete(d: Showcase | null): d is Showcase {
  if (!d) return false;
  const { change: c, eval: e, throughput: t, ledger: l, artefacts: a, portfolio: p } = d;
  return (
    !!p && num(p.labels) && num(p.skus) && Array.isArray(p.markets) &&
    Array.isArray(d.thumbs) && d.thumbs.length > 0 &&
    !!c && num(c.affected) && num(c.of) && num(c.machine_s) && num(c.stock) && typeof c.use_up_until === "string" && !!c.by_pack_level &&
    !!e && num(e.critical_n) && num(e.critical_caught) && num(e.critical_recall_lb) && num(e.gate) && num(e.labels) && num(e.clean) && num(e.defective) && num(e.false_alarm_ub) &&
    !!t?.projection && num(t.projection.variants) && num(t.projection.reverify_minutes) && num(t.projection.recompile_and_reverify_minutes) &&
    !!l && Array.isArray(l.tail) && num(l.count) &&
    !!a?.v1 && !!a?.v2 && !!a?.inspected
  );
}

function toEvidence(v: ValidationRaw | null): Evidence {
  const g = v?.gate;
  const q = v?.qa?.find((x) => x.key === "qa2")?.before;
  return {
    artwork:
      g && num(g.artwork?.fa_ub) && num(g.fa_target) && num(g.min_clean_artworks)
        ? { faUb: g.artwork!.fa_ub!, faTarget: g.fa_target!, minClean: g.min_clean_artworks!, nClean: v?.clean?.artwork?.n ?? 0 }
        : null,
    qa2: q && num(q.n) && num(q.blocked) ? { n: q.n, blocked: q.blocked } : null,
  };
}

function toMatrix(q: TqaRaw | null): TqaMatrix | null {
  if (!q?.cells?.length || !q.phrases?.length || !q.languages?.length || !num(q.errors)) return null;
  const cells: TqaMatrix["cells"] = {};
  for (const c of q.cells) {
    const s = c.status === "error" || c.status === "warn" || c.status === "pass" ? c.status : "na";
    cells[`${c.phrase_id}|${c.lang}`] = s;
  }
  const t = q.termbase_findings?.[0];
  return {
    job: q.job ?? "",
    verdict: q.verdict ?? "",
    errors: q.errors,
    pairs: q.pairs_checked ?? 0,
    langs: q.languages.map((l) => l.code),
    phrases: q.phrases.map((p) => p.id),
    cells,
    term: t ? { lang: t.lang, bad: t.non_approved, good: t.approved, id: t.term_id } : null,
  };
}

/** Honest scope of the data (replaces the API's generic notice, which says "numbers" are fictitious too). */
const NOTICE =
  "Synthetic demo data: fictitious company, products, lots, stock and translations; regulatory notices are paraphrased. Performance figures are measured on this prototype.";

/** Product page: what LabelTwin is, shown with real engine artifacts and measured numbers. */
export default async function Landing() {
  const [raw, val, tqa] = await Promise.all([
    getJson<Showcase>("/api/system/showcase"),
    getJson<ValidationRaw>("/api/validation/summary"),
    getJson<TqaRaw>("/api/translation-qa/qa?job=returned"),
  ]);
  const data = complete(raw) ? raw : null;
  const evidence = toEvidence(val);
  const sections = data ? ["how", "change", "studio", "trust"] : ["how", "trust"];
  return (
    <div className="relative min-h-dvh overflow-x-hidden bg-canvas">
      <LandingMotionCss />
      {/* without JavaScript nothing may stay invisible (motion renders its initial frame on the server) */}
      <noscript>
        <style dangerouslySetInnerHTML={{ __html: '[style*="opacity:0"]{opacity:1!important;transform:none!important;filter:none!important}' }} />
      </noscript>
      <LandingNav sections={sections} />
      <main>
        <Hero data={data} thumbs={raw?.thumbs?.length ? raw.thumbs : null} portfolio={raw?.portfolio ?? null} />
        {data && <Metrics data={data} />}
        <Flow />
        {data && <ChangeStory data={data} />}
        {data && <Bento data={data} evidence={evidence} matrix={toMatrix(tqa)} />}
        <Trust qa2={evidence.qa2} />
        <FinalCta machineS={data?.change.machine_s ?? null} affected={data?.change.affected ?? null} />
      </main>
      <Footer notice={NOTICE} />
    </div>
  );
}
