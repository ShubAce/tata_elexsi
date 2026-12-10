"""Cockpit smoke tests: every page script renders without an exception (Streamlit AppTest, no browser),
the job runner reports refusals instead of crashing, and the tamper simulation on a copy is detected.

The page tests need compiled labels under out/labels (``python -m labeltwin demo-reset``); they are skipped
otherwise. They read the demo output but never press a button, so they change no demo state.
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted((ROOT / "screens").glob("*.py"))
HAS_LABELS = (ROOT / "out" / "labels" / "MTC-PB-3015_EU_BOX" / "label_bom.json").exists()


@pytest.mark.skipif(not HAS_LABELS, reason="run `python -m labeltwin demo-reset` first")
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_renders_without_exception(page):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(page), default_timeout=120)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    html = " ".join(m.value for m in at.markdown)
    assert "SYNTHETIC DEMO DATA" in html                     # banner on every page


def test_all_eight_pages_exist():
    assert [p.stem.split("_", 1)[0] for p in PAGES] == [str(i) for i in range(1, 9)]


def test_job_runner_reports_refusal_not_crash(tmp_path):
    """Implementing a change whose change order is not approved is refused with a reason (C1 needs RA approval)."""
    from cockpit import jobs
    from labeltwin import changes
    cr = changes.change_request_for("C1")
    with pytest.raises(changes.ChangeRefused):
        changes.check_change_order(cr)                       # CO-0001 is DRAFT in the isolated test state
    res = jobs._job("unknown-job", None)
    assert res["ok"] is False and "unknown job" in res["error"]


def test_tamper_simulation_on_a_copy_is_detected(tmp_path):
    from labeltwin import ledger
    path = tmp_path / "ledger.jsonl"
    for i in range(4):
        ledger.append("note", {"i": i}, path=path)
    ledger.append("approved", {"decision": "approved"}, actor=ledger.e_signature("RA", "Regulatory Affairs", "ok"),
                  path=path)
    ledger.append("note", {"i": 9}, path=path)
    recs = ledger.read(path)
    assert ledger.verify_chain(records=recs)["ok"]
    forged = copy.deepcopy(recs)
    forged[4]["actor"]["signature"]["signed_by"] = "QA manager (forged)"
    forged[4]["hash"] = ledger.record_hash(forged[4])         # attacker re-hashes the edited record
    res = ledger.verify_chain(records=forged)
    assert not res["ok"] and res["first_bad_index"] == 5      # the next record still points to the old hash
    assert ledger.verify_chain(path)["ok"]                    # the file itself is untouched


def test_ledger_summaries_cover_every_event_type():
    from cockpit import views
    from labeltwin import ledger
    for ev in sorted(ledger.EVENTS):
        rec = {"seq": 0, "ts": "2026-11-30T00:00:00Z", "event": ev, "actor": {"type": "agent", "id": "x"},
               "payload": {}, "prev_hash": "0" * 64, "hash": "0" * 64}
        assert isinstance(views.event_summary(rec), str)
    assert len(views.ledger_df([rec], group_batches=True)) == 1
