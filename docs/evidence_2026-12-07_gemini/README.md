# Gemini API timings (7 Dec 2026)

Source of the Gemini numbers on slides 6–7, in the video script and in `docs/DEMO.md`. Everything else on the
slides still comes from `docs/evidence_2026-11-30/` (frozen evaluation and the local-model timings).

- `showcase_runs_gemini.jsonl`: three `python -m labeltwin showcase --approve --provider gemini` runs,
  2026-12-07 05:25–05:30 UTC, each from a fresh copy of the baseline demo state in a private folder
  (`LABELTWIN_OUT`), never the real `out/`. Every language call was answered by `gemini-3.5-flash-lite` (the model
  version Google reports, as written to the ledger).

| Language step (model call only) | Gemini 3.5 Flash-Lite, 7 Dec | Local Gemma 4 12B, 30 Nov |
|---|---|---|
| Reg-Watch: notice → rule delta | median **1.5 s** (1.1–2.0 s, 12 calls) | median 28 s (25–30 s) |
| Prompt-to-Label: request → structured change | median **1.2 s** (0.9–1.5 s, 6 calls) | median 9 s (8.1–9.7 s) |
| GenAI: new warning drafted | median **1.8 s** (1.6–2.0 s, 3 calls) | median 14 s (14–16 s) |

Caveats:

- The C1–C3 machine times in these runs (14–18 s for C1) are **not** used: other programs were running on the
  laptop at the time. The 30 Nov medians (C1 12.9 s) stay the reference for compile + verify.
- Through the Studio a step shows its result within about 1 s of the model's answer. In the final check (7 Dec,
  after the fix pass) Analyse RW-001 showed its result 1.7–2.5 s after the click for a 1.5 s model call, and the
  GenAI card had all six language tiles in 2.2 s after the click (model 1.5 s). An earlier build the same day
  needed 2.4–3.5 s and 5–6 s for the same steps.
- Gemini is a cloud service: latency depends on Google's load and the free-tier quota. Gemini 3 models run at
  Google's default temperature, so a rerun can word a draft differently; schema and rule checks, refusals and the
  human approvals do not depend on that. The local model decodes greedily (temperature 0, seed 7).
- All data is synthetic.
