# LabelTwin - Labeling-as-Code for Medical Devices (PoC)

Team Praise (IIT Kharagpur) - Tata Elxsi Teliport Season 4, Case Study 4
"End-to-End Labeling Automation Management for Medical Devices" - Round 2 proof of concept.

> **SYNTHETIC DEMO DATA.** "Medtec Company", "EU Rep GmbH", "Medtec Japan K.K.", all products,
> lots, dates, the notified-body number **0000**, the JP approval number, the QMS change orders,
> studies and CAPAs and every translation are fictitious. GTINs use the GS1 documentation company
> prefix 0614141 (example use only). Translations are demo translations - linguist approval required
> in production. Regulatory notices in `data/reg_updates/` are short paraphrased summaries written for
> this PoC, not the official texts. Nothing here is real labeling.

**Core idea.** A label is not artwork but a *compiled artifact*. Product master data, markets, pack
levels, regulatory clauses (rule packs = regulations as code), versioned symbols and approved phrases
are compiled into print-ready label PDFs; every label is verified blindly, every element is traceable
(per-version Label-BOM + Label Knowledge Graph) and every action lands in a hash-chained, anchored audit
ledger. **AI proposes, rules verify, humans approve.**

## Judge path: about 5 minutes after the install, no Node.js, no API key

Windows 10/11 and Python 3.12 (tested 3.12.7); internet only for pip. Get the code with
`git clone https://github.com/ShubAce/tata_elexsi.git` (or *Code -> Download ZIP* on GitHub), then in PowerShell, in
its folder:

    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m labeltwin demo-reset      # 45 labels compiled + blind-verified (~10 s; up to 20 s on fewer cores)
    New-Item -ItemType Directory -Force out\eval | Out-Null; Copy-Item docs\evidence_2026-11-30\eval\* out\eval\
                                                      # frozen evaluation for the Validation page
    .venv\Scripts\python -m streamlit run app.py --server.headless true --server.port 8501

Open http://localhost:8501/ (the root URL first; Ctrl+C stops the server). Without an API key or a local model the
language steps use the rules engine, so nothing leaves the laptop. RA = Regulatory Affairs, CO = change order;
e-signatures are simulated. Three pages show the core claims, in this order:

1. **Reg-Watch & Impact** - notice RW-001 -> *Analyse notice* (the button below the notice text) -> 15 of 45 labels
   affected, EU only -> *1 · Approve CO-0001 (RA e-signature)* -> *2 · Recompile & verify 15 labels* (about 12 s;
   the progress box appears below the buttons) -> 15 x v2, 15 PASS, redline EC REP -> EU REP. The tile
   "15 policy deviations" is about the released v1 labels: company policy only, no regulatory finding.
2. **Label Inspector** (after step 1) - *Use the demo file* -> FAIL, risk 100, 8 clause findings in 5 problem areas
   (before step 1 or after a demo reset: 7 in 4; the 8th is the company-policy finding for EC REP under the new EU
   symbol pack).
3. **Validation** - the frozen evaluation: 1,620 of 1,620 seeded critical defects caught, label level and artwork
   level side by side.

The video shows LabelTwin Studio (Next.js) on the same engine; to run it, see [Try it on a clean
laptop](#try-it-on-a-clean-laptop) (Node.js 20.9+; the first start runs npm install and a 1-2 min build). Real model
output without running a model: the ledger records with `raw_excerpt` in `docs/evidence_2026-11-30/ledger/ledger.jsonl`.
Tests: the engine suite (201 tests) needs only the demo-reset above; the API suite (95 tests) also needs a full
`python -m labeltwin eval` run first (about 6.5 min).

## Status

| Stage | Built | Where |
|---|---|---|
| 1 | Synthetic master data (ERP incl. batch records, PLM, RIM, organisations, QMS risk controls, GUDID/EUDAMED extract), versioned rule packs, phrase library + termbase, pack templates, compiler, blind verifier, knowledge graph, hash-chained ledger, 45 v1 labels | `data/` `rules/` `phrases/` `templates/` `labeltwin/` `out/` |
| 2 | Impact agent, automatic redline, Translation QA, LLM provider abstraction (Ollama / Gemini / rules), Prompt-to-Label with change-order gate, Reg-Watch, GenAI phrase drafting with RA + linguist approval gate, change implementation C1-C3, seeded-defect evaluation with exact confidence bounds, throughput benchmark, demo assets | `labeltwin/` `labeltwin/eval/` `data/reg_updates/` `data/demo_translations/` `data/demo_uploads/` `out/eval/` `docs/charts/` |
| 3 | **LabelTwin Cockpit** (Streamlit, 8 pages) on the real engine, Playwright screenshot tool, hero images, 75-second demo script, cockpit tests | `app.py` `screens/` `cockpit/` `tools/` `docs/screenshots/` `docs/labels/` `docs/DEMO.md` |
| 4 | QA fix stage 1 (2026-11-30) - every blocker / major QA finding and the quick minor ones fixed (see [QA fix stage 1](#what-changed-in-the-qa-fix-stage-1-2026-11-30)) | `tests/test_qa_fixes.py`, `labeltwin/copydeck.py`, `labeltwin/eval/adversarial.py`, `rules/released_packs.yaml` |
| 5 | **QA fix stage 2 (2026-11-30)** - all 23 findings of the second QA pass addressed, rule packs re-released, the whole pipeline re-run from a clean state with one frozen measurement (see [QA fix stage 2](#what-changed-in-the-qa-fix-stage-2-2026-11-30)) | `tests/test_qa2_fixes.py`, `labeltwin/specvalues.py`, `dates.py`, `integrity.py`, `eval/mutations_qa2.py`, `data/reg_updates/RW-004_*` |
| 6 | **LabelTwin Studio** (Next.js web app on a FastAPI bridge to the same engine, dark and light theme) and the **Gemini API** as a third language-model provider with a model menu (see [Language models](#language-models-gemini-api-cloud-gemma-4-local-or-rules)) | `web/` `api/` `start_studio.ps1` `labeltwin/llm.py` `tests/test_llm_gemini.py` |

## Try it on a clean laptop

Needs Windows 10/11 (labels use Windows fonts such as Arial and Yu Gothic), Python 3.12 (tested 3.12.7; Python
3.14+ has no wheels for the Pillow 10 that Streamlit 1.37.1 needs), Node.js 20.9+ (tested 24.19) and internet for
the installs. No API key or local model is needed: the language steps then use the rules engine. In PowerShell, in
this folder:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force   # this window only: lets the scripts run
    py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1                # or: python -m venv .venv
    python -m pip install -r requirements.txt
    python -m labeltwin demo-reset              # 45 labels compiled + blind-verified (10-20 s on our laptop)
    New-Item -ItemType Directory -Force out\eval | Out-Null; Copy-Item docs\evidence_2026-11-30\eval\* out\eval\
                                                # frozen evaluation for the Validation page (the API tests
                                                #   need a full run: python -m labeltwin eval, ~6.5 min)
    .\start_studio.ps1 -Prod                    # API :8765 + Studio :3000 (first start: npm install + build)

## Quick start

```bash
pip install -r requirements.txt
python -m labeltwin demo-reset              # baseline: 45 v1 labels compiled + verified, graph, ledger (9-11 s on our 24-thread laptop; longer on fewer cores)
python -m streamlit run app.py --server.headless true --server.port 8501
                                            # LabelTwin Cockpit -> open http://localhost:8501/ (the root URL)
python tools/screenshots.py --no-sidebar    # replays the demo story through the UI -> docs/screenshots/ (~5 min)
python tools/export_hero.py                 # hero label images, redlines, annotated verification, symbol legend
python -m labeltwin showcase --approve      # the whole Stage-2 story on the command line (Reg-Watch -> C1,
                                            #   prompt -> C2, C3, Translation QA, GenAI phrase flow), measured
python -m labeltwin eval                    # final seeded-defect evaluation + both QA sets (~6.5 min, 16 workers)
python -m pytest -q                         # engine + cockpit tests (no LLM needed; cockpit page tests need out/labels)
python -m pytest api/tests -q               # API tests (need the full eval run above, not the frozen copy; never call Gemini: LABELTWIN_GEMINI=off in conftest)
.\start_studio.ps1                          # Windows: API :8765 + LabelTwin Studio :3000 (-Prod for recording)
```

Run the two test suites one after the other, never in one pytest call and not in parallel: each conftest points
`LABELTWIN_OUT` at its own temporary copy of the demo state when the engine is first imported (`pytest.ini` keeps a
bare `python -m pytest` on `tests/`), and every compile/verify pool starts up to 16 processes, so two suites at once
can run out of memory. The API (`api/`, port 8765) warms the cockpit's caches at start-up and again after each state
change, pauses while an engine job runs and never calls the network for it (`LABELTWIN_API_WARM_CACHES=0` switches it
off); the Gemini model check at start-up is separate (`LABELTWIN_API_WARM=0` skips it). `LABELTWIN_OUT=<folder>`
moves the whole demo state; tests and helper scripts never write the real `out/`.
Latest run (7 Dec 2026): 201 engine + 95 API = 296 tests passed (`docs/evidence_2026-12-07_tests/`).

## Language models: Gemini API (cloud), Gemma 4 (local) or rules

Three steps read or write language: Reg-Watch reads a notice, the Author agent interprets a change request and
drafts a warning in six languages, Translation QA explains its findings. Each is ONE request to a language model,
and every answer is JSON-schema validated and rule-checked; on any failure the deterministic rules answer and the
result says why (`fallback_reason`). Impact, Design (compile) and Verify never use a language model.

| Provider | Where it runs | Model call, median of 3 `showcase --approve` runs (this laptop) |
|---|---|---|
| **Gemini API** - only when a key is configured | Google's cloud: the request text leaves this machine (synthetic demo data only) | Gemini 3.5 Flash-Lite (7 Dec 2026): notice 1.5 s (1.1-2.0 s), request 1.2 s (0.9-1.5 s), warning draft 1.8 s (1.6-2.0 s); translation notes 5.7-7.5 s. In the Studio the result shows within about 1 s of the model's answer (Analyse RW-001: 1.7-2.5 s on screen for a 1.5 s model call, final check 7 Dec) |
| **Gemma 4 12B** (`ollama`) | this machine, via Ollama (private, offline) | (30 Nov 2026) notice 28 s (25-30 s), request 9 s (8.1-9.7 s), draft 14 s (14-16 s); translation notes ~50-60 s |
| **Rules only** | this machine, no model | < 1 s; tailored to the demo notices and prompts |

Sources: `docs/evidence_2026-12-07_gemini/` (Gemini runs, each from a fresh copy of the baseline demo state) and
`docs/evidence_2026-11-30/` (frozen evaluation and the local-model runs).

**Gemini setup.** Put `GEMINI_API_KEY=...` (a Google AI Studio key) in `web/.env` or `.env` - or set it as an
environment variable. The key is read only by the Python API, sent only to `generativelanguage.googleapis.com` in
the `x-goog-api-key` header, never logged, never written to `out/` and never sent to the browser. Google repeats the
key inside some error messages, so every Gemini error text is scrubbed of it before it is stored, logged or shown, and
Gemini requests never follow a redirect (the key header cannot be re-sent to another host). Next.js also loads
`web/.env` into its own server process: variables without the `NEXT_PUBLIC_` prefix never reach the browser and the
Studio code never reads the key, but to keep it out of the Next.js process altogether, put it in the project-root
`.env` instead. **Never commit or zip `.env`** (both `.gitignore` files exclude it). `LABELTWIN_GEMINI=off` (or
`start_studio.ps1 -NoGemini`) switches Gemini off even when a key is present - the engine then does not even open the
`.env` files; the test suites set it and block every HTTP call to Google, so tests never call Google and never read
the real key.

**Model menu.** At start-up the API checks in the background which Gemini models answer on the key (one short
request per model, all models at once under one overall deadline - about 20 s - at most every 12 h: free-tier quotas
are per day) and stores the result in `out/llm/gemini_probe.json` with a one-way key fingerprint. The Studio's model
menu (top bar, the composer chip and Ctrl+K) lists the usable models with their check latency, marks the fastest,
folds duplicates (Google may answer a requested model with another one - e.g. `gemini-2.5-flash` and
`gemini-flash-lite-latest` were served by Gemini 3.5 Flash-Lite, `gemini-3.5-flash` by Gemini 3.6 Flash) and lists
the rest with the reason (timeout, no free-tier quota, key rejected, Google busy). The duration of the last real task
on a model is shown in its tooltip and never replaces the check latency. A transient failure (rate limit, timeout,
Google server error, dropped connection) takes a model out of use only until its `retry_at` (a rate limit: Google's
`retryDelay` or 60 s; the others 5 minutes); quota, key and retired-model failures last until the next check.
**Re-check** runs the check again (about 20 s; the one-minute wait before the next Re-check applies only once Google
has answered at least one model, so a check lost to a dropped connection can be repeated at once).
When the API cannot be reached, the sidebar says *Engine offline · retrying* and the model chip *offline*. The choice is remembered in `out/llm/settings.json`
(environment state: a demo reset keeps it). Without a choice, the default is Gemini while its key works (first
model in catalog order that answered within 5 s), else the `llm-probe` recommendation (Gemma 4), else rules.
`GEMINI_MODEL=<id>` pins a model; `LABELTWIN_LLM=gemini|ollama|rules` pins the provider.

Check of 7 Dec 2026 on a new free-tier key (04:38 UTC): usable - Gemini 3.1 Flash-Lite 1.3 s, 3.5 Flash-Lite 1.5 s,
3.6 Flash 2.4 s, 3 Flash (preview) 2.9 s; not usable - 3.8 Flash and Gemma 4 31B (hosted) busy or no answer within
20 s, Flash (latest) no answer within 20 s, 3.1 Pro (preview) no free-tier quota. These are single measurements:
latency and availability change from day to day.

Single steps: `llm-probe`, `regwatch [--notice RW-001 RW-004] [--approve] [--implement]`,
`prompt "Implement approved change CO-0002: extend shelf life from 36 to 60 months" [--apply]`,
`impact --change C1|C2|C3`, `change C1|C2|C3 [--approve]`, `approve-change C1|C2|C3`,
`redline --variant MTC-PB-3015_EU_UNIT --from v1 --to v2`, `translate-qa [--file ...] [--explain]`,
`author "add a warning not to use with power injectors"`, `approve-phrase --phrase PH-WARN-POWER-INJECTORS --lang en|de|fr|it|es|ja`,
`preview-phrase --phrase ... --variant ...`, `eval --dev`, `demo-assets`, `release-packs`. Stage-1 commands:
`compile` (only the initial v1 of a variant; `--proof` = scratch print proof in `out/proofs/`), `verify`,
`approve`, `ledger-verify` (chain + anchors + e-signed files on disk), `build-graph`, `gallery`. A refused
action prints `REFUSED: <reason>` and exits with code 2 (no traceback); output is UTF-8 in any console or pipe.

## What LabelTwin is - architecture

```
 SOURCES (synthetic files)          KNOWLEDGE + RULES                         ARTIFACTS AND EVIDENCE
 ERP master + batch records  --+    Label Knowledge Graph (networkx):          label PDF (vector, real text layer)
 PLM spec, RIM, MDM orgs     --+--> SKU, Market, PackLevel, LabelVariant,  --> label PNG 300 dpi (from the PDF)
 QMS risk controls, COs      --+    Element, Clause, Symbol@version,           Label-BOM per version (immutable)
 phrase library + termbase   --+    Phrase@lang, SourceRecord, RiskControl,    verify report + annotated proof
 ISO 15223-1 symbol packs    --+    Approval, ChangeOrder                      redline PNG (+ magnified insets)
 rule packs (YAML, versioned -+    REQUIRES / SOURCED_FROM / RENDERS /        hash-chained ledger (JSONL)
   + released content hash)         APPEARS_ON / MITIGATES / APPROVED_BY       + anchor file

 SIX HUMAN-GATED AGENTS (AI proposes, rules verify, humans approve)
   Reg-Watch  regulatory notice -> schema-validated rule delta (LLM or rules) -> rule-pack cross-check
              -> RA e-signs the change order
   Impact     graph traversal -> affected variants / elements / markets, actions, label stock (scrap or use-up)
   Author     prompt -> change request (accepted only with an APPROVED change order and its full scope);
              GenAI phrase drafts -> PENDING
   Design     constraint layout -> PDF + PNG + Label-BOM (text never overflows: a layout error instead)
   Translate  Translation QA rules: termbase, placeholders, number format, script, JA register, fit at minimum size
   Verify     BLIND check of the artifact only (PDF text layer confirmed on the pixels) -> per-clause results,
              risk score, redline

 LabelTwin Studio (Next.js) and Cockpit (Streamlit) = the same engine with a UI; LLM provider: Gemini API (cloud,
 when a key is set) | local gemma4:12b (Ollama) | rules
```

## LabelTwin Cockpit (Stage 3)

`python -m streamlit run app.py --server.headless true --server.port 8501`, then open **http://localhost:8501/**.
The sidebar shows the live demo state (active symbol pack per market, changes C1-C3, ledger integrity), the LLM
provider used for language tasks (default: Gemini while its key works, else `llm-probe`'s pick, local gemma4:12b;
"Rules only" always works; the Gemini model is chosen in the Studio's model menu) and **Reset demo to baseline** (runs `demo-reset`, about 15-20 s through the UI).
Every page carries the "Synthetic demo data" banner. The page scripts live in `screens/` (not `pages/`, so Streamlit
does not also run its legacy multipage discovery next to `st.navigation`).

| # | Page | What it shows and does | Engine behind it |
|---|---|---|---|
| 1 | Cockpit | KPIs (45 variants, latest versions verified, 1,200/1,200 elements traced, ledger integrity incl. anchors and the e-signed files on disk, graph size, critical-recall lower bound), portfolio matrix (version + verdict per variant, active symbol pack per market), QMS change orders, activity of the six agents, recent ledger events (UTC), label preview with Label-BOM facts | Label-BOMs and verify reports in `out/labels/`, `graph.build`, `ledger.verify_chain`, `integrity.verify_artifacts`, `out/eval/summary.json` |
| 2 | Knowledge Graph | Full-width graph neighbourhood of any printed element (requiring clauses with their rule pack -> element -> sources, rendered symbol / phrase version and the other symbol-pack version dashed, label -> e-signatures), "why does this element exist?", full Label-BOM and the written N/A justifications | `graph.why`, `st.graphviz_chart` |
| 3 | Reg-Watch & Impact | Four notices. RW-001: rule delta with provider pills (model, latency, schema valid, rule checks) and the rule-pack cross-check ("EU-MDR 1.2.1 already encodes 2031-06-16") -> impact (**15 of 45, EU only**, 13,750 pre-printed labels **use-up permitted until 2031-06-16, no scrap**) -> **1 RA e-signs CO-0001** -> **2 Recompile & verify** (child process, live progress from the ledger) -> results + machine time per step -> redline gallery with magnified insets -> **3 RA + QA e-sign & release** -> release record and audit trail. RW-004 (the corrigendum): rule change without label impact, confirmed against the rule packs | `regwatch.process/approve/implement`, `regwatch.rule_crosscheck`, `impact.assess`, `changes.approve_change` |
| 4 | Prompt-to-Label | Example prompts; a request without a change order is **refused** with the reason; "Implement approved change CO-0002 ..." is **accepted** (full scope: 45 variants, no artwork change, no UDI-DI change); a request that narrows the approved scope ("for MTC-PB-3015 only") is refused -> implement C2 (the accepted request stays pinned next to it) -> print proofs before/after, stale 36-month proofs blocked, draft label-change record -> release. Tab **GenAI phrase drafting**: draft EN + DE/FR/IT/ES/JA, all **PENDING** under a new, unique phrase id; preview refused until **RA** and **linguist** e-signatures (bound to the approved text); the EU box is refused by the layout engine (the text would not fit at the minimum type size) | `prompt.run/apply_decision`, `authoring.draft/approve_source/approve_translation/preview` |
| 5 | Label Inspector | Upload a PDF/PNG or **Use the demo file** (`data/demo_uploads/EU_BOX_MTC-PB-3015_defective_DEMO.pdf`) or pick a released label -> verdict, regulatory status, risk score, annotated proof, findings numbered like its callouts and grouped into problem areas, with clause references and basis, all checks, decoded barcodes, recognised symbols. A PNG without text layer is checked on pixels and barcodes only: text checks are **NOT CHECKED**, the regulatory status is **INCONCLUSIVE** and the risk score is marked partial - the page never says "no regulatory non-compliance" while checks did not run. Uploads are logged in the ledger | `verify.verify_bytes` |
| 6 | Translation QA | Vendor return TJ-2026-031 (10 seeded errors) or the corrected file (PASS) or an uploaded YAML job (a malformed job is refused with the expected structure, never a traceback); featured termbase inconsistency with the termbase suggestion, findings by check, all findings, optional LLM explanations (advisory), termbase. With the corrected file: **Implement C3** -> **RA + QA release** | `translate_qa.run_job`, `changes.implement/approve_change` |
| 7 | Validation | Label-level AND artwork-level (cluster) bounds side by side, honest gate and hold-out wording, both independent QA sets (before / after their fixes), per-class table, interval chart, throughput as median and range of 3 repetitions, scale-projection slider, C1-C3 machine time as median and range of 3 logged runs | `out/eval/summary.json`, `per_class.csv`, `runs.jsonl`, `showcase_runs.jsonl` |
| 8 | Audit Trail | Ledger with filters and search, record inspector (stored vs recomputed hash, prev_hash link), released-artifact check, e-signature manifest, **tamper test on an in-memory copy** (edit, edit + re-hash, delete, forge + re-chain, truncate the newest records, append a forged approval -> chain + anchors; the file stays intact); a damaged ledger file shows BROKEN with the record index instead of crashing | `ledger.read/verify_chain/record_hash`, `integrity.verify_artifacts` |

How it works: no number is typed into the UI - every figure is read from engine output under `out/` or computed by
the engine at click time. Loaders are cached (`st.cache_data`) on a *state signature* (size and mtime of the ledger
and `out/state/*`), so every action refreshes them. Long jobs (demo reset, C1 / C2 / C3) run as child processes
(`python -m cockpit.jobs ...`, the same worker pools and timings as the CLI); progress lines come from tailing the
ledger. All tables are rendered as static HTML (fixed column widths where long evidence must wrap).

Deliverables for the Round-2 deck and video:
* `docs/screenshots/01..20_*.png` - `python tools/screenshots.py --no-sidebar` resets the demo from the sidebar,
  opens the slow pages once (warm-up) and clicks through the whole story like a presenter (viewport 1600 x 900,
  device scale factor 2, sidebar hidden in the shots so the main area uses the full slide width, mouse parked
  before each shot); it stops on any Streamlit or front-end error.
* `docs/labels/` - `python tools/export_hero.py`: EU box label v1 (EC REP) and v2 (EU REP) as PNG + vector PDF, the
  v1 -> v2 redline with the magnified inset, the US unit label, the JP box label, the annotated blind verification
  of the defective demo upload (PDF, and the PNG without text layer) in the narrated configuration (baseline + C1),
  and `06_symbol_legend_ISO15223-1.png` for the label slide; `docs/redlines/` - the C1, C2 and C3 redlines quoted
  in the deck (copied from `out/changes/`).
* `docs/DEMO.md` - the Studio (Gemini) recording script for the video's 75-second demo: click path, on-screen text and measured waiting times.

Measured in the final screenshot run (2026-11-30 00:41-00:46 UTC, through the UI, LLM = local gemma4:12b, 20 screenshots in
252 s):

| Step in the cockpit | Result | Time |
|---|---|---|
| Reg-Watch RW-001 -> rule delta | gemma4:12b, JSON schema valid, rule checks passed, rule packs agree (2031-06-16), no fallback | 25.7 s (LLM) |
| C1 recompile + verify + redline (after RA e-signature) | 15 of 45 variants (EU only), 15 x v2, 15 PASS; released v1 = company-policy deviation only | 11.1 s machine time |
| Prompt without change order | refused with the validated-design-data reason (gemma4 parse) | 8.6 s |
| Prompt "Implement approved change CO-0002 ..." -> C2 | accepted (full scope); 45 variants, no artwork change, 45 new print proofs PASS, 45 stale proofs blocked | 7.1 s parse + 16.4 s machine time |
| GenAI warning draft | PH-WARN-POWER-INJECTORS, 6 languages PENDING -> preview refused -> RA + 5 linguist e-signatures -> US and JP previews PASS, EU box refused by the layout engine | 12.8 s (LLM) |
| "Use the demo file" (defective EU box PDF) | FAIL, risk 100, 8 clause findings in 5 problem areas, each with its basis | 0.17 s |
| Translation QA vendor return / corrected file -> C3 | 10 errors (BLOCKED) / PASS -> 15 box labels in 6 languages, 15 PASS | about 1 s / 13.7 s machine time |
| Audit ledger after the session | INTACT, 241 records, anchors match, e-signed files match; tamper test on a copy detected | - |

## Real vs simulated

| Real - computed by the code in this repository on every run | Simulated or synthetic |
|---|---|
| Compilation of 45 label variants (layout, PDF, PNG, Label-BOM), GS1 DataMatrix / GS1-128 encoding and decoding | Company, products, lots, dates, NB 0000, JP approval number; GTINs on the GS1 documentation prefix |
| Blind verification of artifacts (PDF text layer confirmed on the pixels), symbol recognition, approved-copy check, device characteristics against PLM / ERP, per-clause results, risk score | ERP / PLM / RIM / MDM / QMS "systems" are files in `data/` |
| Knowledge-graph traversal for impact, "why" queries, label-stock figures from the ERP file | QMS change orders, CAPA, ageing studies, design reviews, importer quality agreement (fictitious) |
| Redlines (OpenCV pixel diff + PDF text diff + barcode data diff + symbol recognition, magnified insets) | Regulatory notices (short paraphrased summaries, not the official texts) |
| Translation QA rules (termbase, placeholders, number formats, JA register, fit measured with the real fonts) | Translations (demo quality) and the vendor return with seeded issues |
| LLM calls to the local gemma4:12b (Ollama), JSON-schema validation, rule checks, fallback to rules | E-signatures: buttons pressed by the presenter, no identity check; demo-reset seeds a baseline approval |
| Seeded-defect evaluation, exact Clopper-Pearson bounds (label and artwork level), both QA sets, throughput (3 repetitions) | The defective demo upload (errors seeded on purpose) |
| Hash chain, anchor file, released-artifact check, tamper detection, inter-process locking, rule-pack content hashes, approvals bound to content hashes | No external anchoring of the ledger head (the anchor file is local) |

## The product portfolio (45 label variants)

* Device: Medtec PTCA Balloon Catheter, rapid exchange - sterile (ethylene oxide), single use,
  prescription device; EU class III (MDR Annex VIII rule 6, fictitious NB 0000); US Rx only;
  JP highly controlled medical device (fictitious approval number 30800BZX00000000).
* 5 SKUs: balloon 2.0 / 2.5 / 3.0 / 3.5 / 4.0 mm x 15 mm, REF MTC-PB-2015 ... MTC-PB-4015.
* GTIN-14 with GS1 mod-10 check digits: indicator 0 (unit), 1 (box of 5), 5 (shipper of 10 boxes).
* 3 markets (US = EN; EU = EN, DE, FR, IT, ES; JP = JA + English product name) x 3 pack levels
  (unit pouch 100x60 mm and box 150x90 mm with GS1 DataMatrix; shipper 150x100 mm with GS1-128).
* The unit pouch is the sterile barrier system: the EU unit label carries the MDR Annex I 23.3 particulars
  (single sterile barrier system symbol ISO 15223-1 5.2.11, sterile state + method, manufacturer, description,
  date of manufacture, use-by date, "do not use if package is damaged - consult IFU").
* ERP batch records (`data/erp_batches.csv`): 7 released lots per SKU (2025-2026) and 2 planned lots
  (Dec 2026 / Jan 2027). Expiry = manufacture date + the shelf life valid on the manufacture date.
* Number convention (LS-001 2.4.0): the device-characteristics line of the multilingual EU labels is ONE
  language-neutral line shared by EN/DE/FR/IT/ES, with a decimal point as in the IFU and catalogue (ISO 80000-1
  allows point or comma); translated running text uses the decimal sign of its language, which Translation QA
  enforces.

## Stage 1 - compile, verify, trace (summary)

```
master data + active rule packs + phrase & symbol libraries
   -> rules.py      applicable clauses per variant (safe expression language), N/A clauses with justification,
                    released content hash of every pack checked against rules/released_packs.yaml
   -> compiler.py   LabelSpec (elements with provenance + blocks), one ERP batch per print
   -> layout.py     constraint solver, one global type scale; text never overflows (LayoutError instead)
   -> render.py     PDF with real text layer + vector symbols/barcodes; PNG 300 dpi from the same PDF
   -> pipeline.py   immutable label versions (an existing version is never written again; latest only moves forward)
   -> Label-BOM     every element: value, source record, clauses, symbol/phrase version, content hash;
                    rule-pack versions AND content hashes
verify.py (blind)   artifact bytes (PDF text layer confirmed on the PNG pixels) + print job ticket (variant, lot)
                    + master data + active rule packs -> one result per clause, evidence, verdict, regulatory status,
                    risk score, annotated PNG
graph.py / ledger.py / integrity.py  Label Knowledge Graph (networkx), hash-chained JSONL ledger + anchor file,
                    e-signed files vs files on disk
```

The verifier never imports the compiler or the evaluation seeder and never reads a LabelSpec,
Label-BOM or ground truth (tests enforce the import boundary). Measurements after QA fix stage 2: 45/45 v1 labels
PASS; EU labels 12/12 applicable MDR Annex I 23.2 items (7 N/A with justification); EU unit pouches (sterile
packaging) additionally 8/8 applicable 23.3 items (23.3(f) clinical investigation and (g) custom-made N/A with
justification; on box and shipper 23.3 is N/A - not the sterile packaging); 1,200/1,200 printed elements traced;
knowledge graph 1,692 nodes / 6,868 edges at baseline (1,720 / 7,064 after the demo story with C1-C3).

## What changed in the QA fix stage 2 (2026-11-30)

A second independent QA pass found 23 issues (11 major, 12 minor). All of them were addressed; every verifier fix
has a regression test in `tests/test_qa2_fixes.py`. The rule packs were bumped (EU-MDR 1.2.1, LS-001 2.4.0,
GS1-UDI 1.1.1, released with new content hashes) and the whole pipeline was re-run from a clean state.

| Issue | Fix |
|---|---|
| QA2-01 device characteristics | The verifier reads EVERY device characteristic wherever it is printed - diameter, length, usable length, guidewire (in and mm), NP, RBP - and every quantity incl. the shipper breakdown (`QTY 50 (10 × 5)`, `入数 50本（5本×10箱）`) and compares them numerically with PLM / ERP (`labeltwin/specvalues.py`). The approved-copy deck fills `{np}`, `{gw_in}` ... with this variant's master data (exact literals, no number wildcards). "NP 8 atm", "0.018 in (0.46 mm)", "有効長 124 cm" and "(12 × 5)" now fail LS-001 4.1 (+ MDR 23.2(b) on EU labels) and LS-001 6.3 |
| QA2-02 variable data outside its field | A date is masked for LS-001 6.3 only where it is attributed: next to its symbol, or after an approved use-by / manufacture caption - and then it must equal ERP (LS-001 5.2; the use-by element fails on two different use-by dates). GS1 HRI tokens are masked only on the HRI lines of a decoded barcode. "Use-by date 2029-11-18" next to a correct hourglass date fails 4.2 + 5.2; a stray "(17)301018" fails 6.3 (`labeltwin/dates.py`) |
| QA2-03 text not printed | Every character of the PDF text layer is confirmed on the pixels: the raster is compared with the same artwork rendered without its text layer; covered, white or invisible (render mode 3) text is removed from the evidence and reported by the new clause **LS-001 6.4** (major). A covered "Rx only" now fails US 801.109 ("'Rx only' is in the PDF text layer but NOT printed") and 6.4 |
| QA2-04 released records | Label versions are immutable (`VersionExists`); `latest` never moves backwards; the `compile` command builds only the initial v1 (later versions only through an approved change; `--proof` writes scratch proofs to `out/proofs/`; `--no-ledger` only with `--proof`). `ledger-verify`, the Cockpit and the Audit Trail compare every e-signed label version's PDF on disk with the signed sha256 (`labeltwin/integrity.py`); approval records now carry the signed version per variant |
| QA2-05 / M1 EC REP date | Corrected to the corrigendum of Implementing Decision (EU) 2026/1231 (OJ L 2026/90511, 22.6.2026): EC REP keeps the presumption of conformity **until 2031-06-16**, the reference is withdrawn from 2031-06-17 (EU-MDR 1.2.1: `accepted_until`, `withdrawn_from`; RW-001, CO-0001, symbol-pack note, demo notes, tests). New notice **RW-004** (the corrigendum): Reg-Watch classifies it as a rule change without label impact and cross-checks the date against every rule-pack parameter that cites the decision ("EU-MDR 1.2.1 already encodes 2031-06-16"); a rule check rejects a `transition_end` equal to the withdrawal date |
| QA2-06 / M4 raster verdict | The Inspector never says "no regulatory non-compliance found" while checks were not run: the report has a `regulatory_status` (INCONCLUSIVE - n checks not run), the risk score is marked partial, the banner reads "FAIL (company policy) + regulatory INCONCLUSIVE". A cheap pixel check finds a CE marking without anything printed to its right (NB number missing): the demo PNG now FAILs on MDR Art. 20(5) |
| QA2-07 evaluation protocol | Wording corrected (hold-out classes: excluded from development runs, also seeded in earlier final-mode runs, same check families as D02 / D05). Every evaluation run is appended to `out/eval/runs.jsonl` (never wiped; historical seeds reconstructed and labelled) and to the ledger; the final run uses a seed no logged run used; `examples/` and the QA folders are cleared per run. The QA2 set (3 / 9 new defect types blocked before the fixes) is reported as the generalisation evidence |
| QA2-08 CLI | `python -m labeltwin` writes UTF-8 whatever the console (no crash on Japanese in Git Bash or a pipe); new `approve-change C1|C2|C3` |
| QA2-09 ledger | Docstring and cockpit text no longer over-claim. Approvals, releases and resets are also anchored in `out/ledger/anchors/` (seq + hash): truncation, re-chaining and a forged approval appended with a valid link are detected; rewriting BOTH files is not (external anchoring needed - LIMITATIONS) |
| QA2-10 approvals bound to content | Drafted phrases, approved phrase updates (C3) and change-order approvals store the sha256 of what was approved (state + ledger); an edited text or change-order overlay is no longer approved (compile refused, excluded from the copy deck, CO shown as APPROVAL INVALID) |
| QA2-11 prompt scope | The change-request schema has `skus` and `market`; a request that narrows the approved scope ("for MTC-PB-3015 only", "for the JP market only") is refused; an accepted request says "matches its full scope (shelf_life_months 36 -> 60, all SKUs, all markets)" |
| QA2-12 / M3 timings | Throughput is the median of 3 benchmark repetitions with min-max; the C1-C3 machine times are the median and range of 3 logged showcase runs (`out/eval/showcase_runs.jsonl`); chart footers and this README carry the run timestamps. One frozen measurement: showcase x3 and eval on an idle machine, then nothing wrote to `out/eval` |
| M2 clause basis | MDR 23.2(i) judges the value and an unambiguous year + month (18.10.2029 passes, 05.10.2029 is ambiguous and fails); the format is the new clause **EN-ISO15223-DATES** (EN ISO 15223-1:2021 5.1.3 / 5.1.4, harmonised standard) plus LS-001 5.1. A missing language block is Art. 10(11) + LS-001 4.1 + RC-003, no longer 23.2(b) / 23.3(e) (`language_scope: any`) |
| m1 annotated proof | The legend lists every failed check (up to 14, then "+N more"); the Inspector groups findings into problem areas ("8 clause findings in 5 problem areas"); the hero is exported in the narrated state (baseline + C1) whatever the session state |
| m2 demo script | DEMO.md: measured timings, laptop window (1536 x 820 at 125 %), "Use the demo file" button at 0:37, reset popover "about 15-20 s" |
| m3 redline | Redlines add a magnified before / after inset of every changed symbol / barcode / short text (EC REP -> EU REP at about 3x); the video slot is 6 s |
| m4 type size | LS-001 7.3 is tiered: warnings, precautions and instructions >= 6 pt (Japanese >= 5.5 pt), other text >= 5 pt, label control / proof line >= 4.5 pt (phrase categories `warning` / `instruction`); the JP unit statements were raised to 5.5-6.4 pt |
| m5 shipper GS1-128 | The GS1 pack names its symbol specification table (regulated healthcare, non-retail, not scanned in general distribution); the X-dimension / bar-height check reports it; LIMITATIONS state that general-distribution scanning is not met |
| m6 prompt page | "Latest decision" card; the accepted CO-0002 request stays pinned next to Implement C2 and its result |
| m7 number format | LS-001 2.4.0 documents that the characteristics line of EU labels is ONE language-neutral line with a decimal point (as in the IFU and catalogue); Translation QA enforces decimal commas in translated running text |
| m8 evidence | Evidence messages are de-duplicated per check |
| m9 slide crops | `tools/screenshots.py --no-sidebar`; ledger table hash columns shortened so the Audit Trail no longer overflows at 1366 px; symbol legend `docs/labels/06_symbol_legend_ISO15223-1.png` for the label slide |

## What changed in the QA fix stage 1 (2026-11-30)

An independent QA pass found 37 issues. All blockers and majors and the quick minor ones were fixed; every
fix has a regression test in `tests/test_qa_fixes.py`.

| Area | Fix |
|---|---|
| GenAI phrase gate (QA-01) | Draft ids are built from whole words and made unique against the library and other drafts (`add a warning not to use with rbp` -> `PH-WARN-RBP-2`); a draft can never take over a library phrase (`PhraseLibraryConflict`); the verifier reports "phrase library inconsistent" instead of crashing; CLI refusals print `REFUSED:` (QA-14) |
| Approved copy (QA-02) | New clause **LS-001 6.3** (`copydeck.py`): every printed line in every market must be attributable to an approved phrase of the label's languages or to master data. "MR Safe - no MRI restrictions" on a US box and 「MRI対応（条件なし）」 on a JP box now FAIL. LS-001 6.2 is the termbase rule only and says only what it checked |
| CE marking height (QA-03) | **EU-MDR-ANNEXV** check `ce_marking_height` (min 5 mm, small-device waiver as an explicit parameter); a test fails on any rule-pack parameter the verifier never reads |
| Sterile packaging (QA-04) | MDR Annex I **23.3(a)-(j)** encoded; the EU unit pouch now prints the date of manufacture and the single sterile barrier system symbol (ISO 15223-1 5.2.11, ISO 7000-3707); LS-001 4.8 justification corrected |
| Statistics (QA-05) | Artwork-level (cluster) bounds next to the label-level ones; gate wording "met at label level"; the QA adversarial set is reported (9/15 before, 15/15 after, now a regression set) |
| Ledger (QA-06/07) | Line-by-line parsing (a damaged line is a BROKEN record, never an exception), OS-level lock around read-head + append, one write per record, head record read backwards without a fixed window (UTF-8 safe, any record size) |
| Dates (QA-08) | Month names (EN/DE/FR/IT/ES), MM/YYYY, MM.YYYY, YYYY/MM, YYYY.MM.DD, "Nov 30, 2026" recognised; any non-ISO date fails US-801.18 / LS-001 5.1 |
| Severities, GS1 (QA-09/10) | GS1-XDIM major (blocks release) with a declared symbol specification (X-dimension, GS1-128 bar height); LS-001 4.6 major; AI (11) accepts DD=00 |
| Rule-pack versions (QA-11) | Content hash per released version in `rules/released_packs.yaml`; a changed pack without a version bump is refused; LabelSpecs, Label-BOMs, compile events and verify reports record the hashes |
| Provenance (QA-12, m8) | The EC REP coexistence date was cited from Commission Implementing Decision (EU) 2026/1231 - **superseded in QA fix stage 2**: that stage took the date from the uncorrected decision text (2031-06-15); the corrigendum of 22 June 2026 moves the withdrawal to 17 June 2031 |
| Impact wording (QA-15, M3) | Use-up disposition: reprint "not required now - no scrap: 13,750 labels on hand may be used up until <date>"; scrap only for a scrap disposition (C3: 5,190 labels, USD 415.20) |
| Raster uploads (M1) | Without text layer and OCR, text checks are NOT CHECKED (no false "missing" findings); completed in QA fix stage 2 (no "no regulatory non-compliance" claim while checks did not run) |
| Readable UI text (M2, m16) | No Python reprs anywhere; word-boundary truncation; fallback pills show the reason; numbers without `.0` |
| Cockpit (M4, M5, m1-m4, m7, m11-m16) | Malformed translation jobs refused cleanly; redline highlights no longer cross unchanged lines; verification callouts placed next to boxes; wrapping cards and fixed-width tables; demo-file selection no longer sticky; screenshots without hover artifacts; all times in UTC; JA register rule 「〜しないこと。」; `pages/` renamed `screens/` |
| Importer (m10, QA-13) | MDR Art. 13(3) clause with written N/A justification (the importer applies its own details); LIMITATIONS list the EU-as-one-market, importer and US symbols-glossary simplifications |

## Stage 2 - change management, language agents and evaluation

### EC REP vs EU REP: regulation vs company policy (rule-pack versions)
ISO 15223-1:2021/Amd 1:2025 replaced "EC" in symbol 5.1.2 with a jurisdiction placeholder (XX, never printed), so
the EU glyph reads **EU REP**. Commission Implementing Decision (EU) 2026/1231 (OJ L, 17 June 2026) lists
EN ISO 15223-1:2021/A1:2025; its Article 2, **as corrected by the corrigendum of 22 June 2026 (OJ L 2026/90511)**,
applies point (5) of the Annex - the deletion of the reference of EN ISO 15223-1:2021 - from **17 June 2031**. EC REP
therefore keeps the presumption of conformity **until 16 June 2031** (RA to confirm); during that window both glyphs are acceptable:
* rule pack **EU-MDR 1.2.1**, clause 23.2(d) accepts EC REP until 2031-06-16 (`withdrawn_from: 2031-06-17`) and
  EU REP (basis: the decision as corrected);
* company standard **LS-001 2.4.0**, clause 6.1 (basis "company policy") requires the *adopted* symbol-pack
  version for NEW label versions.

After change C1 (EU adopts A1:2025), an EC REP label passes MDR 23.2(d) and fails LS-001 6.1 with the message
"company policy / rule-pack version deviation, not a regulatory non-compliance"; the verdict carries the note
"blocked by company policy only". Released v1 stock: use-up permitted until 2031-06-16, no scrap (CO-0001). After
the withdrawal, EC REP no longer conforms to a harmonised standard, which MDR Annex I 23.1(h) requires of symbols (RA to confirm); the
rule pack then refuses it without an RA justification. Every check result carries its **basis** - regulation,
harmonised standard, standard (GS1), risk control, company standard (LS-001 content and legibility rules, which
implement MDR Annex I 23.1-23.3 and 21 CFR 801; 6.3 approved copy; 6.4 printed text) or company policy (6.1 symbol
version, 6.2 terminology). The "policy only" note appears only when every blocking failure is pure policy and no
check was skipped.

Clause attribution that RA reviewers will check: MDR 23.2(i) asks for the use-by date "at least in terms of year
and month" - it passes when the date equals the batch record and year and month are unambiguous (18.10.2029 yes,
05.10.2029 no). The ISO 8601 FORMAT is the separate clause **EN-ISO15223-DATES** (EN ISO 15223-1:2021 5.1.3 / 5.1.4,
harmonised standard: the date next to the symbol as YYYY-MM-DD or YYYY-MM) plus LS-001 5.1. A missing language block
is MDR Art. 10(11) + LS-001 4.1 (+ RC-003 for the warning) - not 23.2(b) / 23.3(e), whose details are still on the
label in the other languages (`language_scope: any`).

### Impact agent (`impact.py`)
A change request is resolved by a graph traversal: symbol change `Element -RENDERS-> Symbol`, master
data `Element -SOURCED_FROM-> SourceRecord`, phrase `Element -RENDERS-> Phrase`, rule
`Clause -REQUIRES-> Element`. Output: affected variants / elements / markets / pack levels / languages,
and the required actions - recompile (artwork) **or** regenerate variable data only, blind re-verify,
translation + linguist approval, RA/QA re-approval, UDI database update (only if the UDI-DI changes;
e.g. a quantity change needs a new GTIN), and the pre-printed label stock from ERP with its disposition: **use-up**
(no reprint now, no scrap value, "may be used up until <date>") or **scrap** (scrap value, reprint required).

### Change implementation C1 - C3 (`changes.py`)
Every change needs an **APPROVED** QMS change order whose scope matches (`data/qms_change_orders.yaml`,
simulated; a runtime approval is bound to the scope by a hash): otherwise it is refused with the reason. New label
versions are allocated only here (`state.next_version`); released versions are never overwritten.
* **C1 (CO-0001, from Reg-Watch RW-001)**: EU symbol pack -> ISO15223-1:2021+A1:2025; exactly the 15 EU
  variants recompiled as v2, verified, redlined (symbol EC REP -> EU REP + revision line); the released v1s are
  re-verified under the new pack (company-policy deviation only).
* **C2 (CO-0002, from a prompt)**: shelf life 36 -> 60 months for lots manufactured on/after 2026-12-01.
  No template/artwork change (static-content hash identical for 45/45 variants); use-by date and GS1 AI (17)
  recomputed for the planned lots; earlier lots keep 36 months; all 45 variants re-verified; a stale
  36-month print of a post-effectivity lot is blocked by the verifier. `approve-change C2` signs and releases it.
* **C3 (CO-0003, CAPA-driven)**: RBP warning PH-WARN-RBP v2 states the RBP value through a `{rbp}` placeholder
  filled from PLM; Translation QA of the corrected translation job, simulated linguist approvals per language
  (bound to the approved text), 15 box labels (US/EU/JP, 6 languages) recompiled, verified, redlined. Afterwards a
  label still carrying the v1 warning fails QMS-RC-003 and LS-001 6.3 in every language.

### Redline (`redline.py`)
Pixel diff (OpenCV) + text diff (PDF text layer) + GS1 barcode data diff + symbol recognition, merged into
numbered changes, rendered side by side with a change table: `out/changes/C1|C2|C3/redline/<variant>.png` (+ JSON).
Text changes are highlighted on tight, baseline-based line boxes with a change bar in the gutter, other changes
with an outline whose margins stay inside the free space. A row of **magnified before -> after insets** shows every
changed symbol, barcode or short text at 2-3x the panel scale (C1: EC REP -> EU REP is about 3 mm on the label and
would be invisible in a video frame); long text lines are only in the change table.

### Translation QA (`translate_qa.py`)
Missing / untranslated text, placeholder mismatch, termbase (approved term present, non-approved variant
absent), locale number format (decimal comma for DE/FR/IT/ES), script check, Japanese warning register
(「〜しないこと。」, never 「ください」), punctuation/whitespace and **overflow risk measured with the real fonts
and template geometry at the minimum type size**. The demo vendor return
`data/demo_translations/TJ-2026-031_returned.yaml` has 8 seeded issues -> 10 findings (exactly the seeded ones,
no false positives); the linguist-corrected file passes. Malformed job files are refused with the expected
structure. Optional LLM explanations never change a finding.

### LLM provider abstraction (`llm.py`)
`ollama` (local gemma4:12b = the private open-weights LLM), `gemini` (Google's Gemini API, only when a key is
configured - see [Language models](#language-models-gemini-api-cloud-gemma-4-local-or-rules); structured output via
`responseJsonSchema`, minimal thinking, HTTP errors mapped to auth / retired / quota / rate / timeout / busy, short
rate limits retried once) and `rules` (deterministic fallback). Every output is JSON-schema validated and then
checked by deterministic rules (e.g. grounding: every change-order number, value, SKU, market, symbol id, glyph and
date must appear in the source text; the intent must agree with the field); on any failure or timeout the rules
result is used and the reason recorded (the UI then shows the reason and the time of the failed attempt, not a
misleading latency). Provider, model and latency are written to the ledger. gemma4 is a "thinking" model;
LabelTwin sends `think: false`.

### Prompt-to-Label (`prompt.py`) - modelling regulatory reality
"Extend the shelf life to 60 months" is **refused**: shelf life is validated design data (stability/ageing
evidence, design verification, risk management, regulatory assessment) and needs an approved change order.
"Implement approved change CO-0002: extend shelf life from 36 to 60 months" is accepted ("matches its full scope:
shelf_life_months 36 -> 60, all SKUs, all markets") -> C2. Also refused with specific reasons: wrong value (72 vs
approved 60), CO not approved (CO-0004 IN REVIEW), unknown CO, and a request that narrows the approved scope
("... for MTC-PB-3015 only", "... for the JP market only": LabelTwin implements exactly the approved scope). A
draft label-change record (LCR) is written for RA/QA. During this stage gemma4 once labelled the CO-0002 request a
"phrase_change"; a deterministic intent/field consistency rule now catches that, and the system prompt names the
intents.

### Reg-Watch (`regwatch.py`)
Four paraphrased notices: ISO 15223-1 Amd 1:2025 + Implementing Decision (EU) 2026/1231 as corrected (symbol change
-> C1), Regulation (EU) 2024/1860 (Eudamed roll-out: no label-content impact), the FDA QMSR / 21 CFR 820.45
(process requirement: labeling inspection records - mapped to Verify reports + e-signatures) and **RW-004, the
corrigendum** (rule change, no label impact). Rule checks reject an effective date before the publication date, any
"XX REP" glyph or action, and a `transition_end` equal to the withdrawal date (the last day of acceptance is the day
before). The new symbol-pack version is resolved from the versioned symbol library, never taken from the LLM.
**Rule-pack cross-check:** a dated delta is compared with every rule-pack parameter whose basis cites the same
instrument - for RW-001 and RW-004: "rule pack EU-MDR 1.2.1 already encodes 2031-06-16 (23.2(d))"; a differing date
becomes a rule-pack update proposal for RA. With gemma4:12b RW-001, RW-002 and RW-003 passed schema and rule checks
in all three showcase runs (median 27.8 s per notice, 24.9-30.1 s); for RW-004 gemma4 added a glyph change "EC REP ->
EU REP" that the corrigendum notice does not mention - the grounding rule rejected it and the rules extractor was
used (recorded as the fallback reason). This is the PoC behaving as designed, and also an honest note: the first
QA pass's Reg-Watch had missed this corrigendum entirely.

### GenAI phrase drafting (`authoring.py`)
"Add a warning not to use the catheter with power injectors" -> the LLM drafts EN + DE/FR/IT/ES/JA (schema,
style, grounding and Translation QA checks) -> stored as **PENDING** under `PH-WARN-POWER-INJECTORS` (a new id,
never an existing one) -> preview compile refused ("only approved phrases can be compiled") -> simulated RA
e-signature on EN -> US box compiles -> simulated linguist e-signatures -> JP box compiles -> the EU box
(5 languages x 3 lines) is refused by the layout engine because it no longer fits 150 x 90 mm at the minimum type
size (6 pt for warnings) - text never overflows; the decision (template change or IFU-only warning) goes back to the
team. Every approval stores the sha256 of the approved text: a text edited after its approval is no longer approved
and cannot be compiled. A draft never enters released labels: that would need a phrase change through an approved
change order (like C3). Every step is in the ledger.

### Demo assets
* `data/demo_uploads/EU_BOX_MTC-PB-3015_defective_DEMO.pdf` - deliberately defective EU box label
  (missing IT block, HRI lot transposed vs DataMatrix, use-by date 18.10.2029 (right value, wrong format), CE
  without NB number); presenter notes in `data/demo_uploads/README.md` (never read by the verifier). After C1 it is
  reported as 8 clause findings in 5 problem areas (the fifth: EC REP as a company-policy deviation). The `.png` is
  the same artwork without text layer: pixel checks only - FAIL on the CE marking without NB number (nothing printed
  to its right), regulatory status INCONCLUSIVE for the 20 text checks that did not run.
* `data/demo_translations/TJ-2026-031_returned.yaml` (seeded issues) and `..._corrected.yaml`.

## Seeded-defect evaluation (pooled gate: >= 99.5 % recall at 95 % confidence, <= 5 % false alarms)

`labeltwin/eval/`: **seeder** (25 defect classes, mutates the LabelSpec BEFORE rendering = simulated human
artwork errors; layout defects are geometrically validated so every seeded case is a real defect), **runner**
(renders clean + defective labels for several ERP lots per variant, verifier gets only artifact bytes + job
ticket), **scorer** (the only reader of the ground truth), exact **Clopper-Pearson** bounds at label level and at
artwork (cluster) level, and the two **QA adversarial sets** (`adversarial.py`).
*Caught* = verdict FAIL (release blocked) **and** a failing check of the class's expected set (correct
localisation).

Protocol: every run is appended to `out/eval/runs.jsonl` (mode, seed, verifier sha256, headline numbers; never wiped
by `demo-reset`; the runs before the log existed are reconstructed and marked `historical`) and to the ledger. The
new classes D20-D23 were debugged on development seed 404 (hold-out classes excluded). The final run used seed
**20261230**, which no logged run had used (`seed_used_before: false`), 90 cases per class, 6 lots x 45 variants of
clean labels and the two hold-out classes, on an idle machine, after the three showcase runs; nothing wrote to
`out/eval` afterwards. Verifier and rule-pack sha256 are in `out/eval/summary.json` (`755cea8d4af9150b...`). Earlier
history, disclosed: the previous final seed 20261201 was run once before the last verifier edits of QA fix stage 1
and then repeated; QA2's re-run on a fresh seed (4242) with that frozen verifier gave the same numbers.

| Final run 2026-11-30 00:32 UTC (2,520 rendered labels, 225.7 s on 16 workers, seed 20261230) | Label level | Artwork level (clusters) |
|---|---|---|
| Critical seeded defects, 18 classes x 90 | **1,620 / 1,620 caught** - one-sided 95 % lower bound **99.81 %** (two-sided 95 % CI 99.77-100 %) | 750 / 750 (class, variant) units - lower bound **99.60 %** |
| Hold-out classes (H01 transposed HRI lot characters, H02 sterilisation symbol missing) | 180 / 180 - lower bound 98.35 % | 90 / 90 - 96.73 % |
| Major / company-policy classes (D06, D09, D10, D18, D19) | 450 / 450 - lower bound 99.34 % | 165 / 165 - 98.20 % |
| Clean labels: **45 artworks x 6 lots** (lots differ only in lot, dates and UDI) | **0 / 270 false alarms** - one-sided 95 % upper bound **1.10 %**; 0 warnings | 0 / 45 artworks - upper bound **6.44 %** |
| Label-level precision | 1.000 (depends on the prevalence of the test set: 2,250 defective vs 270 clean) | - |
| Pooled gate (critical lower bound >= 99.5 %, false-alarm upper bound <= 5 %; the Validation page's "Go-live gate" tile) | **met at label level, on in-distribution synthetic labels** | **not met**: the critical bound (99.60 %) passes, but 45 clean artworks cannot show <= 5 % false alarms (59 zero-alarm artworks are needed) |
| Per class (n = 90, 0 misses) | lower bound 96.7 % each - below the >= 99 % per-class floor that the client go-live gate adds (deck slide 6, checked at G1 on >= 600 seeded defects per class; at n = 600 one miss is allowed) | - |

Classes: D01 GTIN check digit, D02 HRI != barcode, D03 use-by != ERP, D04 MM/DD/YYYY, D05 LOT missing,
D07 market statement missing (Rx only / NB number / JP approval number), D08 EU language block missing, D11
GTIN of another pack level, D12 barcode from another batch, D13 wrong REF, D14 wrong diameter, D15 wrong
quantity, D16 manufacturer address line missing, D17 unapproved text or claim, **D20 wrong device characteristic
(NP / RBP / guidewire / usable length)**, **D21 shipper breakdown contradicts ERP**, **D22 conflicting duplicate
date or stray HRI token**, **D23 required text in the PDF but not printed (white box / white / invisible)**
(critical); D06 EC REP policy, D09 termbase, D10 layout/quiet zone, D18 CE marking < 5 mm, D19 extra date in a
non-ISO format (major); H01, H02 (hold-out: excluded from development runs, but also seeded in earlier final-mode
runs, and caught by the same check families as D02 and D05 - they show that those generic checks generalise to a new
mutation, not independent adversarial testing).

**Independent QA adversarial sets** (defect types the generator did not produce, written by the QA passes):
* QA set 1 (15 types): **9 / 15 blocked before its fixes**; 15 / 15 blocked and localised now; the control (a legal
  GS1 element order) passes.
* QA set 2 (9 new types + 3 task examples + 3 clean controls): **3 / 9 new types blocked before its fixes** - wrong
  NP, wrong guidewire, wrong usable length, an inconsistent shipper breakdown, a second conflicting use-by date and a
  covered "Rx only" all passed as PASS, risk 0. Now 9 / 9 blocked and localised, 3 / 3 task examples, controls pass.
The verifier was changed against exactly these findings and D20-D23 were derived from them, so both sets are
regression sets now. **The before-fix results (9/15, 3/9) are the honest evidence on generalisation**: an unseen
defect family can pass the verifier until someone writes a check for it.

Files: `out/eval/summary.json`, `per_class.csv`, `ground_truth.jsonl`, `verifier_reports.jsonl`, `runs.jsonl`,
`examples/` (one annotated report per class, cleared per run), `qa_adversarial/`, `qa2_adversarial/`; charts
`docs/charts/eval_per_class.png`, `eval_throughput.png` (run timestamp in the footer).

### Throughput (this laptop, 24 threads; median of 3 repetitions, min-max)

| Measure | 1 worker | 16-worker pool (wall per label) |
|---|---|---|
| Compile (layout + PDF + PNG) | 0.419 s/label (0.418-0.420; US 0.20, EU 0.21, JP 0.85 - CJK font subsetting) | 0.056 s (0.055-0.056) |
| Blind verify (incl. confirming every character on the pixels) | 0.144 s/label (0.144-0.144) | 0.023 s (0.023-0.024) |
| Projection, 50,000 label variants on 16 workers | | re-verify **19.2 min** (19.1-19.9); recompile + re-verify 65.5 min (65.2-66.6) |

Measured on an idle machine (2026-11-30 00:32 UTC). Earlier single measurements on a loaded machine were up to 40 %
slower (QA2 measured 0.643 s compile and 0.124 s verify per label, i.e. 22 / 91 min for 50,000) - quote the median
with its range and the caveat. Blind verification is about 20 % slower than in QA fix stage 1 because every
character of the text layer is now confirmed on the pixels and every device characteristic is parsed.

### Re-check after the 7 Dec text fixes

On 7 Dec 2026 the wording of finding summaries in five verifier files changed (plurals, dashes; no decision logic),
so the verifier fingerprint changed (`755cea8d…` → `d06bc73e…`). The final evaluation was run again with the same
protocol on a private copy of the baseline state: all 548 verdict-level values are identical to the frozen run -
every per-class row, the bounds, the gate decisions and every QA regression case (`docs/evidence_2026-12-07_recheck/`).
The numbers quoted on the slides stay those of `docs/evidence_2026-11-30/`, except the Gemini times (slides 6-7 and
the video: `docs/evidence_2026-12-07_gemini/`) and the test count (slide 8: `docs/evidence_2026-12-07_tests/`). Slide 7
shows ledger records #94, #95 and #129 (`change_implemented`, the 15 verified v2 labels) and stops before release;
the frozen index `docs/evidence_2026-11-30/README.md` still names #132, the simulated release later in the same
session, and is left unchanged on purpose.

## Change showcase - measured machine time

`python -m labeltwin showcase --approve`, three runs from a fresh `demo-reset` each, LLM = local gemma4:12b, 16
workers, idle laptop, 2026-11-30 00:17-00:28 UTC, logged in `out/eval/showcase_runs.jsonl` (median, min-max):

| Change | Impact (graph traversal) | Outcome | Machine time |
|---|---|---|---|
| **C1** symbol version - Reg-Watch RW-001 -> RA approval -> CO-0001 | exactly the **15 EU variants** (5 unit, 5 box, 5 shipper); 15 `authorised_rep` elements | 15 new v2 labels, 15 PASS; released v1s re-verified: 15 company-policy deviations (EC REP acceptable until 2031-06-16); redline = 2 changes per label (EC REP -> EU REP, revision line); 13,750 pre-printed labels: use-up permitted, no reprint now, no scrap | **12.9 s** (12.8-13.0; compile 2.0, verify 2.6, re-verify released 3.5, redline 4.3, graph 0.3) + LLM delta 27.8 s |
| **C2** shelf life 36 -> 60 months - prompt "Implement approved change CO-0002 ..." | **all 45 variants**; elements use-by date + UDI carrier | **no template/artwork change** (static content identical 45/45); use-by date and AI (17) recomputed for lots made on/after 2026-12-01 (10 planned batches, e.g. lot 26L0403: 2029-12-03 -> 2031-12-03); 45/45 print proofs PASS; 45/45 stale 36-month proofs blocked; 45/45 earlier lots unchanged; no reprint, UDI-DI unchanged | **20.2 s** (19.8-20.3; 45 x 2 proofs + 2 verifications + redline) + LLM parse 8.7 s |
| **C3** RBP warning v2 - CO-0003 (CAPA) | **15 box variants** (US/EU/JP), **6 languages** | Translation QA PASS, 5 simulated linguist approvals, 15 new versions PASS, redline 6 changes (EU: 5 languages + revision) or 2 (US, JP); 5,190 pre-printed labels (USD 415.20) - scrap | **15.9 s** (15.5-16.3) |

Also measured in the same runs: the prompt without a change order was refused (LLM parse 8-10 s); Reg-Watch deltas
24.9-30.1 s per notice; the GenAI warning draft took 13.8-15.7 s (JA 「パワーインジェクターを使用しないこと。」);
Translation QA of the vendor return: 10 errors in under 1 s; whole showcase 207-211 s including demo-reset (9.4-10.7 s)
and 7 LLM calls; ledger intact (246 records). Note: the LLM's Japanese draft says "do not use power injectors" rather
than "do not use *with* power injectors" - a nuance no rule caught; this is why linguist approval stays human. The
three runs share one code fingerprint; after them only chart / redline captions changed (cosmetic, no effect on the
measured steps).

## LIMITATIONS (read before quoting any number)

1. **Synthetic everything.** Fictitious organisations, device, registrations, change orders, studies; demo
   translations without linguist review; paraphrased regulatory notices.
2. **Rule packs are simplified encodings** of the cited clauses for one device family; clause references are
   indicative and must be validated by Regulatory Affairs. The JP pack is "simplified for PoC - to be
   validated by JP RA". LS-001 is a fictitious company standard. The EC REP date (presumption of conformity until
   2031-06-16, reference withdrawn from 2031-06-17) follows Implementing Decision (EU) 2026/1231 as corrected by the
   corrigendum OJ L 2026/90511 of 22.6.2026; the first QA fix stage had used the uncorrected date (2031-06-15) and
   claimed to have checked it - RA must confirm the date before production use.
3. **Regulatory scope simplifications.** (a) "EU" is one market with EN/DE/FR/IT/ES; MDR Art. 10(11) sets the
   languages per Member State, so these labels are not valid in e.g. NL, PL or SE. (b) The EU importer
   (MDR Art. 13(3); ISO 15223-1 importer symbol) is not printed: the clause is N/A with the justification that the
   importer applies its own details (sticker or accompanying document). (c) Stand-alone ISO symbols without
   captions on US unit and shipper labels are allowed under 21 CFR 801.15(c)(1) only with a symbols glossary in
   the labeling; that glossary (IFU) is outside the label scope and not encoded. (d) MDR Annex I 23.3 is applied to
   the unit pouch as the sterile barrier system; the box and shipper are treated as non-sterile packaging.
4. **The evaluation is in-distribution and clustered.** Clean and defective labels come from LabelTwin's own
   compiler (vector PDF with a real text layer, pixel-exact 300 dpi PNG); symbol templates come from the same
   library that drew the labels; one defect per label; defects are injected in the LabelSpec. The 270 clean labels
   are 45 artworks x 6 lots and the 45 artworks come from 9 templates; label-level bounds assume independence,
   artwork-level bounds are reported next to them and do NOT meet the false-alarm gate (45 artworks -> 6.44 %).
   Third-party artwork, scans, photos and printed labels were not evaluated - recall will be lower and false
   alarms higher there. The hold-out classes reuse the check families of D02 / D05, and the classes D17-D23 and both
   QA sets were written or fixed by the same team against known findings: the second QA pass still found 6 of 9 new
   defect types unblocked. "No miss in 2,250 synthetic seeded defects" does not mean "the verifier cannot miss".
5. **Text comes from the PDF text layer, confirmed on the pixels.** Text that is in the PDF but not printed (covered,
   white, invisible) is not evidence and fails LS-001 6.4 - the confirmation compares the raster with the same PDF
   rendered without text, so a separately supplied PNG must match the PDF (uploads render the raster from the PDF).
   A raster-only upload has no text unless an OCR engine (optional `rapidocr-onnxruntime`, not installed or
   evaluated) is present: then only pixel, symbol and barcode checks run (plus "nothing printed right of the CE
   marking"), every text check is NOT CHECKED, the regulatory status is INCONCLUSIVE and the risk score is partial.
   A raster without text and without job ticket is assigned to the EU only by its CE / REP symbols; US and JP labels
   share the GTIN, so the variant must then be chosen in the job ticket.
6. **Approved-copy check (LS-001 6.3)** attributes text line by line; a line may hold a fragment of an approved
   string (wrapped text), so a phrase truncated at a word boundary *without* a sentence-final full stop is accepted
   as a fragment - required texts (description, warnings, statements) are checked in full by their own clauses.
   Dates are attributed by position (next to their symbol) or by an approved caption; captions in other words
   ("EXP", "Mfg") are recognised for the consistency check but are not approved copy.
7. **Barcode checks** are decode, content, HRI, quiet zone and symbol dimensions on the 300 dpi proof against a
   *declared* symbol specification - the GS1 table for regulated healthcare non-retail trade items NOT scanned in
   general distribution (simplified, to be confirmed) - not an ISO/IEC 15415/15416 print-quality grade. The shipper
   GS1-128 (X 0.34 mm, 13 mm high) is sized for manual scanning; automated general-distribution scanning needs X >=
   0.495 mm and >= 31.75 mm bar height (two stacked symbols on a larger case label) - not implemented.
8. **LLM outputs are advisory.** gemma4:12b runs locally (RTX 4050 6 GB; 7-60 s per call warm, longer cold);
   all LLM answers are schema- and rule-checked and fall back to deterministic rules; the rules extractors are
   tailored to the demo notices and prompts. LLM-drafted translations are demo quality and need linguist
   approval. The measured numbers in this README (showcase, evaluation, screenshots) were made with gemma4:12b or
   rules; Gemini (added 7 Dec 2026) was measured separately (see [Language models](#language-models-gemini-api-cloud-gemma-4-local-or-rules)).
   With Gemini the request text goes to Google's cloud - acceptable for this synthetic data, not for real
   unreleased labeling without a data-processing agreement; free-tier quotas and model availability change daily.
9. **Ledger and e-signatures are simulations**: hash chain plus a LOCAL anchor file (approvals, releases, resets);
   truncation, re-chaining and forged appends are detected, but someone who rewrites both files is not - production
   needs external anchoring (RFC 3161 time stamps, WORM storage or a countersigned head). No identity verification
   or re-authentication - not a validated 21 CFR Part 11 system. Approvals are bound to the approved content by
   sha256 (phrases, change orders, signed PDFs). All approvals written by `demo-reset` / `showcase --approve` are
   labelled "simulated". The ledger appends are serialised by an OS-level file lock; the rest of the demo state under
   `out/` is not.
10. **Layout**: hand-written templates per pack level and market, one global type scale, no colour
    separations or packaging-CAD dielines. A longer warning reflows the whole label (one global scale); a
    too-long text raises a layout error instead of overflowing. Minimum type sizes follow LS-001 7.3 (warnings and
    instructions 6 pt, Japanese 5.5 pt, other text 5 pt, label control 4.5 pt) - a company choice; legibility at
    these sizes on the real substrate must be confirmed by print trials.
11. **Performance** numbers are machine time on one laptop (Windows 11, Python 3.12, 24 threads, 16 worker
    processes; pool speed-up 6-8x, not 16x), medians of 3 runs on an idle machine; on a loaded machine they were up to
    40 % slower. The 50,000-variant projection is a linear extrapolation without PLM/DAM I/O. They are not end-to-end
    labeling lead times (human review and approvals dominate those). Each story run writes about 120 MB to `out/`;
    on a OneDrive-synced folder, pause syncing while recording.
12. **Determinism** is byte-level on this machine; other font versions change PDF/PNG bytes (LabelSpec hashes
    do not change). Verification reports contain the verification date ("now", UTC).
13. **The cockpit is a single-user, local demo.** No login, roles or access control: whoever is at the keyboard
    can press "approve", and the e-signature records a simulated signer. Several browser sessions share one demo
    state under `out/`; run the recording on one machine with nothing else writing to `out/`.
14. **Streamlit 1.37 quirks.** Open the root URL first: a deep link (e.g. `/reg-watch`) as the very first request
    after a server start renders the page but also shows a "page not found" notice, because the page registry is
    only built by `st.navigation` during the first script run; later sessions are fine. Tables are static HTML (no
    column sorting). The server runs without a file watcher (`.streamlit/config.toml`): restart it after code changes.
15. **LLM steps block the page** while the local model answers (7-60 s on the RTX 4050 laptop; the first call
    after loading takes longest). The status box says what is running; "Rules only" answers instantly.
16. **Screens are designed for about 1536 x 820 and larger** (a maximised Chrome on the team laptop at 125 %
    scaling; the screenshots use 1600 x 900); at 1366 x 650 the portfolio matrix scrolls horizontally inside its
    card and the tiles wrap.
