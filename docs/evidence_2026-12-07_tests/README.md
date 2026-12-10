# Test evidence - 7 Dec 2026 (the "296 automated tests pass" on deck slide 8)

Both suites were run one after the other on the demo laptop (Windows 11, Python 3.12.7, pytest 8.3.4) after the final
deck, README and test edits of 7 Dec. The tests never call a language model (each conftest sets `LABELTWIN_LLM=rules`
and `LABELTWIN_GEMINI=off`) and work on a temporary copy of the demo state (`LABELTWIN_OUT`), never on the real `out/`.

| Suite | Command (from the package root) | Result |
|---|---|---|
| Engine + cockpit | `python -m pytest tests -q -p no:cacheprovider` | `201 passed, 5 warnings in 87.92s (0:01:27)` |
| API (Studio bridge) | `python -m pytest api/tests -q -p no:cacheprovider` | `95 passed, 8 warnings in 452.27s (0:07:32)` |
| **Total** | | **296 passed, 0 failed** |

The warnings are deprecation notices from third-party packages (SWIG bindings of PyMuPDF, pytest-asyncio's
`asyncio_default_fixture_loop_scope` option, an anyio alias used by the FastAPI test client), not from LabelTwin code.

Run the two suites one at a time: each compile/verify pool starts up to 16 worker processes, and two suites in
parallel can run a laptop out of memory. The API tests need a full evaluation in `out/eval` (`python -m labeltwin eval`, about 6.5 min); the frozen
copy in the README's clean-laptop block is enough for the Validation page only.
