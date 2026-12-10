"""Hash-chained ledger: integrity and tamper detection."""
import json

from labeltwin import ledger


def _make(tmp_path, n=5):
    path = tmp_path / "ledger.jsonl"
    for i in range(n):
        ledger.append("compile", {"variant_id": f"V{i}", "version": "v1"}, path=path)
    return path


def _rewrite(path, recs):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in recs:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def test_chain_is_intact(tmp_path):
    path = _make(tmp_path)
    res = ledger.verify_chain(path)
    assert res["ok"] and res["count"] == 5
    recs = ledger.read(path)
    assert recs[0]["prev_hash"] == ledger.GENESIS
    assert all(recs[i]["prev_hash"] == recs[i - 1]["hash"] for i in range(1, 5))


def test_payload_edit_is_detected(tmp_path):
    path = _make(tmp_path)
    recs = ledger.read(path)
    recs[2]["payload"]["variant_id"] = "FORGED"
    _rewrite(path, recs)
    res = ledger.verify_chain(path)
    assert not res["ok"] and res["first_bad_index"] == 2


def test_recomputed_hash_still_breaks_the_next_link(tmp_path):
    path = _make(tmp_path)
    recs = ledger.read(path)
    recs[2]["payload"]["variant_id"] = "FORGED"
    recs[2]["hash"] = ledger.record_hash(recs[2])          # attacker re-hashes the edited record
    _rewrite(path, recs)
    res = ledger.verify_chain(path)
    assert not res["ok"] and res["first_bad_index"] == 3


def test_deletion_and_reordering_are_detected(tmp_path):
    path = _make(tmp_path)
    recs = ledger.read(path)
    _rewrite(path, recs[:2] + recs[3:])
    assert not ledger.verify_chain(path)["ok"]
    _rewrite(path, [recs[1], recs[0]] + recs[2:])
    assert not ledger.verify_chain(path)["ok"]


def test_e_signature_manifest(tmp_path):
    path = tmp_path / "l.jsonl"
    rec = ledger.append("approved", {"variants": ["X"], "version": "v1"},
                        actor=ledger.e_signature("a.user", "Regulatory Affairs", "Approved for release"), path=path)
    sig = rec["actor"]["signature"]
    assert sig["signed_by"] == "a.user" and sig["meaning"] == "Approved for release" and sig["signed_at"]
    assert ledger.verify_chain(path)["ok"]
