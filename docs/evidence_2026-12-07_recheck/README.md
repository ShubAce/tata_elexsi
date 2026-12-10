# Evaluation re-check after the 7 Dec display-text fixes

The jury numbers stay those of the frozen run in `docs/evidence_2026-11-30/` (30 Nov 2026). On 7 Dec 2026 the
human-readable text of five verifier files changed (plurals, dashes, wording of finding summaries in `artifact.py`,
`checks.py`, `evidence.py`, `masterdata.py`, `verify.py`), which changes the verifier fingerprint
(`755cea8d…` → `d06bc73e…`). To show that no decision changed, the final evaluation was run again with the same
protocol on a fresh copy of the baseline demo state in a private folder (never the real `out/`):

    LABELTWIN_GEMINI=off LABELTWIN_OUT=<private folder> python -m labeltwin eval --no-bench

(seed 20261230, 90 cases per class, 6 clean lots per variant, hold-out classes included; 2,520 labels, 198 s with
16 workers; the throughput benchmark was skipped).

Result (`compare.txt`, made with `eval_compare.py frozen new`): **all 548 verdict-level values are identical** -
case counts, every per-class row, critical / hold-out / major recall and their bounds, false alarms (0 / 270,
upper bound 1.10 %), artwork-level bounds, gate decisions, and every case of both QA regression sets (verdict,
failed checks, blocked, localised). Only the fingerprint differs.

- `summary.json`: the re-check run (`protocol.verifier_sources_sha256` = the new fingerprint).
- `compare.txt`: the comparison output.
- `eval_compare.py`: the comparison script.

All data is synthetic.
