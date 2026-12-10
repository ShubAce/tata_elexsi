"""Audit trail routes: chain blocks, record inspector, e-signatures, re-verification and the tamper test on a copy.

The tamper test must never touch the ledger file: every attack is checked against the file's bytes before/after.
The last test appends one ordinary record to the (sandbox) ledger to reach a head that is not anchored.
"""
from __future__ import annotations

import hashlib

import pytest

GENESIS = "0" * 64


def _ledger_bytes() -> bytes:
    from labeltwin import config as C
    return C.LEDGER_PATH.read_bytes()


def _anchor_bytes() -> bytes:
    from labeltwin import ledger
    return ledger.anchor_path().read_bytes()


def test_overview(client):
    o = client.get("/api/audit-trail/overview").json()
    assert o["integrity"]["ok"] is True and o["integrity"]["first_bad_index"] is None
    assert o["integrity"]["count"] >= 94 and o["integrity"]["problem_count"] == 0
    assert o["integrity"]["anchors"]["count"] >= 4                       # demo_reset, 2 approvals, release
    assert o["artifacts"]["ok"] is True and o["artifacts"]["checked"] == 45
    ev = {e["event"]: e["count"] for e in o["events"]}
    assert ev["compile"] == 45 and ev["verify"] == 45 and ev["approved"] >= 2 and ev["released"] >= 1
    assert o["esignatures"] == o["actors"]["human"] >= 2
    assert o["genesis"] == GENESIS and o["newest"]["seq"] == o["integrity"]["count"] - 1
    assert "Synthetic" in o["synthetic_notice"]


def test_records_are_a_chain(client):
    d = client.get("/api/audit-trail/records").json()
    recs = d["records"]
    o = client.get("/api/audit-trail/overview").json()
    assert d["count"] == len(recs) == o["integrity"]["count"]
    assert recs[0]["prev_hash"] == GENESIS and recs[0]["event"] == "demo_reset"
    for a, b in zip(recs, recs[1:]):
        assert b["prev_hash"] == a["hash"]
    assert all(r["hash_ok"] and r["link_ok"] and r["seq_ok"] and r["malformed"] is None for r in recs)
    anchored = [r for r in recs if r["anchored_event"]]
    assert anchored and all(r["anchor"] == "ok" for r in anchored)
    assert d["head"] == recs[-1]["hash"] == o["integrity"]["head"]
    assert "payload" not in recs[0]                                        # blocks stay small
    qa = [r for r in recs if r["esign"] and r["actor_short"] == "QA reviewer"]
    assert qa and qa[-1]["event"] == "approved" and "labels" in qa[-1]["subject"]
    v = next(r for r in recs if r["event"] == "verify")
    assert v["verdict"] == "PASS" and v["subject"].startswith("MTC-PB-")


def test_record_inspector(client):
    recs = client.get("/api/audit-trail/records").json()["records"]
    qa = [r for r in recs if r["event"] == "approved"][-1]
    d = client.get(f"/api/audit-trail/records/{qa['seq']}").json()
    assert d["record"]["hash"] == qa["hash"] and d["record"]["actor"]["type"] == "human"
    c = d["checks"]
    assert c["content"]["ok"] and c["content"]["recomputed"] == c["content"]["stored"]
    assert c["prev"]["ok"] and c["prev"]["seq"] == qa["seq"] - 1 and not c["prev"]["genesis"]
    assert c["next"]["ok"] and c["next"]["seq"] == qa["seq"] + 1
    assert c["anchor"]["applies"] and c["anchor"]["ok"] and c["anchor"]["anchored_hash"] == qa["hash"]
    assert d["esign"]["method"].startswith("simulated")
    assert d["prev"]["seq"] == qa["seq"] - 1 and d["next"]["seq"] == qa["seq"] + 1
    g = client.get("/api/audit-trail/records/0").json()
    assert g["checks"]["prev"]["genesis"] and g["checks"]["prev"]["expected"] == GENESIS and g["prev"] is None
    head = client.get(f"/api/audit-trail/records/{recs[-1]['seq']}").json()
    assert head["checks"]["next"]["ok"] is None and head["checks"]["next"]["head"] is True and head["next"] is None
    v = client.get("/api/audit-trail/records/50").json()
    assert v["checks"]["anchor"]["applies"] is False and v["esign"] is None
    assert client.get("/api/audit-trail/records/99999").status_code == 404


def test_esignatures(client):
    d = client.get("/api/audit-trail/esignatures").json()
    assert d["count"] >= 2 and d["anchored"] == d["count"]
    s = d["signatures"][0]                                                 # newest first: the QA release approval
    assert s["signed_by"].startswith("QA reviewer") and s["role"] == "Quality Assurance"
    assert s["meaning"] == "Approved for release" and s["method"].startswith("simulated")
    assert s["bound"] == 45 and s["bound_kind"] == "label PDF" and s["hash_ok"] and s["anchored"]
    assert s["signs"] == "BASELINE-V1 · 45 labels v1"                       # what it signs, without the meaning again
    assert s["what"] == "BASELINE-V1 · 45 labels v1 · Approved for release"
    assert {r["role"] for r in d["by_role"]} >= {"Regulatory Affairs", "Quality Assurance"}
    assert "Not a validated system" in d["note"] and "not Part 11 compliant" in d["note"]


def test_display_text_is_tidy(client):
    """Summaries are display text: plain plurals and em dashes; the stored records keep their own wording."""
    from api.routes import audit
    assert audit.tidy("45 label(s) released - C1") == "45 labels released — C1"
    assert audit.tidy("C1: 1 variant(s) in 2 s") == "C1: 1 variant in 2 s"
    assert audit.tidy("RW-001: symbol_version_change - LLM rules") == "RW-001: symbol version change — LLM rules"
    assert audit.tidy("2 label version(s) compiled; MTC-PB-3015 2026-12-01") == "2 label versions compiled; MTC-PB-3015 2026-12-01"
    co = {"event": "approved", "payload": {"object": "regulatory delta RW-001", "change_order": "CO-0001"},
          "actor": {"type": "human", "signature": {"meaning": "Approved - regulatory delta"}}}
    assert audit.summary(co) == "CO-0001 / C1 · RW-001 rule delta approved"
    assert audit.signs(co) == "CO-0001 / C1 · RW-001 rule delta"
    rw = {"event": "regwatch", "payload": {"notice_id": "RW-001", "change_type": "symbol_version_change",
                                           "llm": {"provider": "gemini", "model": "gemini-3.5-flash-lite"}}}
    assert audit.summary(rw) == "RW-001: symbol version change · read by Gemini 3.5 Flash-Lite (cloud)"
    done = {"event": "change_implemented", "payload": {"change_id": "C1", "variants": 15, "timing_s": {"total": 34.35}}}
    assert audit.summary(done) == "C1: 15 labels in 34.4 s"
    imp = {"event": "impact_assessed", "payload": {"change_id": "C1", "variant_count": 15, "by_market": {"EU": 15}}}
    assert audit.summary(imp) == "C1: 15 affected labels · EU 15"
    # an older change_proposed record names its agent with an ASCII arrow; the Studio shows "→" (stored text unchanged)
    old = {"event": "change_proposed", "actor": {"type": "agent", "id": "Reg-Watch RW-001 -> LabelTwin"}}
    assert audit.actor_text(old) == audit._actor_short(old) == "Reg-Watch RW-001 → LabelTwin"
    recs = client.get("/api/audit-trail/records").json()["records"]
    assert all("(s)" not in r["summary"] and " - " not in r["summary"] for r in recs)


def test_display_actors_clause_labels_and_pack_ids(client):
    """Display text only (stored records unchanged): the system actor reads 'LabelTwin'; a drafting agent names its
    model; an Inspector record names the file without folders and its failed checks by clause; pack ids are spaced."""
    import re

    from api.routes import audit
    system = {"event": "released", "actor": {"type": "system", "id": "labeltwin"}, "payload": {"variants": ["a"]}}
    assert audit.actor_text(system) == audit._actor_short(system) == "LabelTwin"
    author = {"event": "phrase_drafted", "actor": {"type": "agent", "id": "Author agent (gemini)"},
              "payload": {"phrase_id": "PH-X", "llm": {"provider": "gemini", "model": "gemini-3.5-flash-lite"}}}
    assert audit.actor_text(author) == "Author agent · Gemini 3.5 Flash-Lite (cloud)"
    assert audit._actor_short(author) == "Author agent"
    local = {**author, "actor": {"type": "agent", "id": "Author agent (ollama)"},
             "payload": {"llm": {"provider": "ollama", "model": "gemma4:12b"}}}
    assert audit.actor_text(local) == "Author agent · Gemma 4 12B (local)"
    rules = {**author, "actor": {"type": "agent", "id": "Author agent (rules)"},
             "payload": {"llm": {"provider": "rules", "model": "deterministic rules"}}}
    assert audit.actor_text(rules) == "Author agent · rules"
    assert author["actor"]["id"] == "Author agent (gemini)"                                 # never rewritten
    rw = {"event": "regwatch", "payload": {"notice_id": "RW-001", "change_type": "symbol_version_change",
                                           "llm": {"provider": "ollama", "model": "gemma4:12b"}}}
    assert audit.summary(rw) == "RW-001: symbol version change · read by Gemma 4 12B (local)"

    ins = {"event": "verify", "actor": {"type": "agent", "id": "Verify agent (blind)"},
           "payload": {"variant_id": "MTC-PB-3015_EU_BOX", "version": "uploaded artwork", "verdict": "FAIL",
                       "artifact": "demo file data/demo_uploads/EU_BOX_MTC-PB-3015_defective_DEMO.pdf",
                       "failed_checks": ["EU-MDR-ART20", "EN-ISO15223-DATES", "EU-MDR-ART10.11", "GS1-HRI",
                                         "LS-001-4.1", "LS-001-5.1", "QMS-RC-003"]}}
    assert audit.summary(ins) == ("MTC-PB-3015_EU_BOX — demo file EU_BOX_MTC-PB-3015_defective_DEMO.pdf → FAIL "
                                  "(failed: MDR Art. 20(5), EN ISO 15223-1:2021 5.1.3 / 5.1.4, MDR Art. 10(11) +4 more)")
    assert audit._subject(ins) == "MTC-PB-3015_EU_BOX · demo file EU_BOX_MTC-PB-3015_defective_DEMO.pdf"
    assert [audit.clause_label(c) for c in ("GS1-HRI", "QMS-RC-003", "LS-001-5.1", "NO-SUCH-CHECK")] == \
        ["GS1 GenSpecs · HRI rules", "ISO 14971 risk control RC-003", "LS-001 5.1", "NO-SUCH-CHECK"]
    up = {**ins, "payload": {**ins["payload"], "artifact": "uploaded file label.pdf", "failed_checks": ["EU-MDR-ART20"]}}
    assert audit.summary(up) == "MTC-PB-3015_EU_BOX — uploaded file label.pdf → FAIL (failed: MDR Art. 20(5))"

    assert audit.tidy("MTC-PB-2015_US_UNIT v1 compiled - baseline v1 (ISO15223-1:2021 symbol pack)") == \
        "MTC-PB-2015_US_UNIT v1 compiled — baseline v1 (ISO 15223-1:2021 symbol pack)"
    assert audit.tidy("adopted symbol pack ISO15223-1:2021+A1:2025") == "adopted symbol pack ISO 15223-1:2021+A1:2025"
    assert audit.tidy("Union language(s); MDR Annex I 23.2(s); EN-ISO15223-DATES") == \
        "Union languages; MDR Annex I 23.2(s); EN-ISO15223-DATES"                           # a clause letter, a check id

    recs = client.get("/api/audit-trail/records").json()["records"]
    assert {r["actor"] for r in recs if r["event"] in ("demo_reset", "released")} == {"LabelTwin"}
    assert not any(re.search(r"(?<![\w-])ISO\d", r["summary"]) for r in recs)
    compiled = next(r for r in recs if r["event"] == "compile")
    assert "(ISO 15223-1:2021 symbol pack)" in compiled["summary"]
    raw = client.get(f"/api/audit-trail/records/{compiled['seq']}").json()["record"]
    assert "ISO15223-1:2021" in raw["payload"]["reason"]                                    # the stored text is kept


def test_tamper_options(client):
    d = client.get("/api/audit-trail/tamper/options").json()
    assert [a["id"] for a in d["attacks"]] == ["edit", "edit_rehash", "delete", "forge_rechain", "truncate",
                                               "append_forged"]
    t = d["targets"][0]
    assert t["event"] == "approved" and t["kind"] == "release e-signature" and t["actor"] == "QA reviewer"
    assert d["default"] == {"seq": t["seq"], "attack": "edit"}
    assert d["targets"][-1]["kind"] == "newest record"


@pytest.mark.parametrize("attack", ["edit", "edit_rehash", "delete", "forge_rechain", "truncate", "append_forged"])
def test_tamper_attacks_on_a_copy(client, attack):
    before = hashlib.sha256(_ledger_bytes()).hexdigest(), hashlib.sha256(_anchor_bytes()).hexdigest()
    opts = client.get("/api/audit-trail/tamper/options").json()
    seq = opts["default"]["seq"]                                           # the QA release e-signature
    r = client.post("/api/audit-trail/tamper", json={"seq": seq, "attack": attack})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["detected"] is True                                           # the baseline head is anchored
    assert d["ledger_file"]["ok"] is True and d["ledger_file"]["count"] == opts["count"]
    assert (hashlib.sha256(_ledger_bytes()).hexdigest(), hashlib.sha256(_anchor_bytes()).hexdigest()) == before
    assert d["window"]["before"] and d["attack"]["id"] == attack
    keys = [b["key"] for b in d["window"]["after"]]
    assert len(keys) == len(set(keys))
    if attack == "edit":
        assert d["first_bad_index"] == seq and d["mechanisms"] == ["hash"]
        assert d["edit"] == {"field": "actor.signature.signed_by", "old": "QA reviewer (simulated)",
                             "new": "QA manager (forged)"}
        assert not d["chain_only"]["ok"] and not d["anchors"]["caught"]
        bad = next(b for b in d["window"]["after"] if b["seq"] == seq)
        assert bad["changed"] == "edited" and not bad["hash_ok"] and bad["issues"][0]["kind"] == "hash"
    elif attack == "edit_rehash":
        assert {"link", "anchor"} <= set(d["mechanisms"]) and not d["chain_only"]["ok"]
        nxt = next(b for b in d["window"]["after"] if b["seq"] == seq + 1)
        assert not nxt["link_ok"] and any(i["kind"] == "link" for i in nxt["issues"])
        assert next(b for b in d["window"]["after"] if b["seq"] == seq)["old_hash"]
    elif attack == "delete":
        assert d["copy"]["count"] == opts["count"] - 1 and "sequence" in d["mechanisms"]
        assert all(b["seq"] != seq for b in d["window"]["after"])
        assert d["dangling_anchors"]                                       # the anchored head moved up one place
    elif attack == "forge_rechain":
        assert d["chain_only"]["ok"] is True and d["anchors"]["caught"] is True
        assert d["mechanisms"] == ["anchor"]
        after = {b["seq"]: b for b in d["window"]["after"]}
        assert after[seq + 1]["changed"] == "rechained" and after[seq + 1]["link_ok"]
    elif attack == "truncate":
        assert d["chain_only"]["ok"] is True and d["anchors"]["caught"] is True
        assert d["copy"]["count"] < opts["count"] and d["dangling_anchors"]
        assert "truncated" in d["dangling_anchors"][0]["issue"] and "(s)" not in d["change"]
    elif attack == "append_forged":
        assert d["chain_only"]["ok"] is True and d["anchors"]["caught"] is True
        forged = d["window"]["after"][-1]
        assert forged["key"] == "forged" and forged["changed"] == "appended" and forged["link_ok"]
        assert forged["anchor"] == "unanchored" and forged["issues"][0]["kind"] == "anchor"


def test_tamper_errors(client):
    assert client.post("/api/audit-trail/tamper", json={"seq": 99999, "attack": "edit"}).status_code == 404
    assert client.post("/api/audit-trail/tamper", json={"seq": 1, "attack": "melt"}).status_code == 422
    assert client.post("/api/audit-trail/tamper", json={"attack": "edit"}).status_code == 422
    ok = client.post("/api/audit-trail/tamper", json={"attack": "truncate"})          # no target needed
    assert ok.status_code == 200 and ok.json()["detected"] is True


def test_tamper_refused_on_an_empty_ledger(client, monkeypatch):
    """Nothing to tamper with: 409 'refused' (the page disables the action); the options list no targets."""
    from api import core
    monkeypatch.setattr(core, "ledger_records", lambda sig: ())
    r = client.post("/api/audit-trail/tamper", json={"seq": 1, "attack": "edit"})
    assert r.status_code == 409 and r.json()["detail"]["refused"] is True
    opts = client.get("/api/audit-trail/tamper/options").json()
    assert opts["targets"] == [] and opts["count"] == 0 and opts["default"]["seq"] is None

def test_verify_now(client):
    d = client.post("/api/audit-trail/verify").json()
    assert d["integrity"]["ok"] is True and d["artifacts"]["ok"] is True and d["artifacts"]["checked"] == 45
    assert d["elapsed_ms"]["chain"] >= 0 and d["checked_at"].endswith("Z")


def test_unanchored_head_can_hide_a_rehash(client):
    """Runs last: append an ordinary record (sandbox ledger), so the head is not anchored. Re-hashing the head is
    then NOT detected - the honest limit of a hash chain without external anchoring."""
    from labeltwin import ledger
    before = client.get("/api/audit-trail/overview").json()["integrity"]["count"]
    ledger.append("note", {"object": "pytest probe", "note": "audit-trail test"},
                  actor={"type": "system", "id": "pytest"})
    o = client.get("/api/audit-trail/overview").json()
    assert o["integrity"]["count"] == before + 1 and o["integrity"]["ok"] is True      # cache follows the state
    head = client.get("/api/audit-trail/records").json()["records"][-1]
    assert head["event"] == "note" and head["anchor"] is None
    d = client.post("/api/audit-trail/tamper", json={"seq": head["seq"], "attack": "edit_rehash"}).json()
    assert d["detected"] is False and d["chain_only"]["ok"] is True and d["ledger_file"]["ok"] is True
    assert d["change"].startswith("payload.note added")
    opts = client.get("/api/audit-trail/tamper/options").json()
    assert opts["targets"][-1]["seq"] == head["seq"]
