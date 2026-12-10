export interface Showcase {
  portfolio: { labels: number; markets: string[]; packs: string[]; skus: number; verdicts: Record<string, number> };
  thumbs: { id: string; market: string; pack: string; verdict: string; thumb: string; png: string }[];
  eval: {
    labels: number;
    defective: number;
    clean: number;
    classes: number | null;
    critical_n: number;
    critical_caught: number;
    critical_recall_lb: number;
    gate: number;
    passed_label_level: boolean;
    passed_artwork_level: boolean;
    false_alarm_ub: number;
    scope: string;
  };
  change: {
    id: string;
    change_order: string;
    type: string;
    affected: number;
    of: number;
    by_pack_level: Record<string, number>;
    machine_s: number;
    verdicts: Record<string, number>;
    stock: number;
    use_up_until: string;
  };
  throughput: {
    compile_s_per_label: number;
    verify_s_per_label: number;
    projection: { variants: number; workers: number; reverify_minutes: number; recompile_and_reverify_minutes: number; basis: string };
  };
  ledger: { ok: boolean; count: number; tail: { seq: number; ts: string; event: string; actor: string; hash: string }[] };
  classes: { cls: string; title: string; severity: string; group: string; recall: number; lb: number }[];
  artefacts: { v1: string; v2: string; redline: string; inspected: string };
  synthetic_notice: string;
}

/** Extra evidence from /api/validation/summary (optional: the landing renders without it). */
export interface Evidence {
  /** artwork-level (one trial per artwork) false-alarm upper bound, its target and the clean artworks it would need */
  artwork: { faUb: number; faTarget: number; minClean: number; nClean: number } | null;
  /** second independent QA pass, before its fixes: new defect types blocked out of n */
  qa2: { n: number; blocked: number } | null;
}

/** The real phrase x language matrix of the demo vendor return (/api/translation-qa/qa?job=returned). */
export interface TqaMatrix {
  job: string;
  verdict: string;
  errors: number;
  pairs: number;
  langs: string[];
  phrases: string[];
  cells: Record<string, "pass" | "error" | "warn" | "na">;
  term: { lang: string; bad: string; good: string; id: string } | null;
}

// ---- raw API shapes (only the fields the landing reads; everything optional, validated in page.tsx) ----
export interface ValidationRaw {
  gate?: { fa_target?: number; artwork?: { fa_ub?: number }; min_clean_artworks?: number };
  clean?: { artwork?: { n?: number } };
  qa?: { key?: string; before?: { n?: number; blocked?: number } }[];
}

export interface TqaRaw {
  job?: string;
  verdict?: string;
  errors?: number;
  pairs_checked?: number;
  phrases?: { id: string }[];
  languages?: { code: string }[];
  cells?: { phrase_id: string; lang: string; status: string }[];
  termbase_findings?: { lang: string; non_approved: string; approved: string; term_id: string }[];
}
