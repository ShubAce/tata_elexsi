"""Cockpit routes: overview, portfolio wall, label detail sheet, blind re-verification job (end to end).

The conftest sandbox is ONE demo state per pytest process, shared by every test module. Run alone, this file sees the
pristine baseline (45 v1 labels, all PASS, C1-C3 open, the baseline release as the newest ledger record); in a full
run, modules that run earlier may already have appended records (test_audit's 'note' probe) or implemented a change.
So the tests compare the API with the engine's own read of the sandbox, and check the exact baseline facts only while
the sandbox still is the baseline (no change implemented, nothing but notes appended after the baseline release).
"""
from collections import Counter

VID = "MTC-PB-3015_EU_BOX"
AGENTS = ["Reg-Watch", "Impact", "Author (GenAI)", "Design", "Translate", "Verify"]


def _agent(d: dict, key: str) -> dict:
    return next(a for a in d["agents"] if a["key"] == key)


def _engine() -> tuple[list[dict], dict, int]:
    """The sandbox state as the engine reads it (read-only): ledger records, implemented changes, and the index of
    the baseline release record (-1 if there is none)."""
    from labeltwin import ledger, state
    recs = ledger.read()
    rel = next((i for i, r in enumerate(recs) if r.get("event") == "released"), -1)
    return recs, state.changes(), rel


def _pristine(recs: list[dict], changes: dict, rel: int) -> bool:
    return rel >= 0 and not changes and all(r.get("event") == "note" for r in recs[rel + 1:])


def test_overview(client):
    r = client.get("/api/cockpit/overview")
    assert r.status_code == 200
    d = r.json()
    recs, changes, rel = _engine()
    h = d["health"]
    assert (h["variants"], h["built"], h["not_built"], h["failed"]) == (45, 45, 0, 0)
    assert (h["skus"], h["markets"], h["packs"]) == (5, 3, 3)
    assert h["passed"] + h["policy_notes"] + h["warnings"] + h["failed"] + h["not_verified"] == h["built"]
    assert h["printed"] == h["traced"] > 0 and h["elements"] >= h["printed"] and h["last_verified"]
    labels = client.get("/api/cockpit/portfolio").json()["labels"]
    assert h["passed"] == sum(1 for x in labels if x["verdict"] == "PASS" and not x["verdict_note"])
    assert h["changed"] == sum(1 for x in labels if x["changed"])

    i = d["integrity"]
    assert i["ledger_ok"] is True and i["records"] == len(recs) and i["first_bad_index"] is None
    assert i["head"] == recs[-1]["hash"] and i["anchors"] >= 1
    assert i["artifacts_ok"] is True and i["artifacts_checked"] >= 45
    assert d["graph"]["nodes"] > 0 and d["graph"]["edges"] > 0

    assert [a["name"] for a in d["agents"]] == AGENTS
    assert all(a["href"].startswith("/") for a in d["agents"])
    assert _agent(d, "design")["events"] >= 45 and _agent(d, "verify")["events"] >= 45
    gates = {g["key"]: g for g in d["gates"]}
    assert list(gates) == ["delta", "phrase", "translation", "release"]
    humans = [x for x in recs if x.get("event") == "approved" and x.get("actor", {}).get("type") == "human"]
    assert d["signatures"] == len(humans) == sum(g["count"] for g in d["gates"])   # every e-signature sits at one gate
    assert gates["release"]["count"] >= 2 and d["released"]["labels"] >= 45       # the baseline release (RA + QA)

    assert [(c["id"], c["change_order"], c["href"]) for c in d["changes"]] == [
        ("C1", "CO-0001", "/reg-watch"), ("C2", "CO-0002", "/prompt"), ("C3", "CO-0003", "/translation-qa")]
    assert {c["id"]: c["status"] != "open" for c in d["changes"]} == {k: k in changes for k in ("C1", "C2", "C3")}

    ev = d["events"]
    assert [e["seq"] for e in ev] == [x["seq"] for x in reversed(recs[-8:])]      # the ledger tail, newest first
    assert all("payload" not in e for e in ev)

    if _pristine(recs, changes, rel):          # run alone, or after modules that only appended notes
        assert (h["passed"], h["changed"]) == (45, 0)
        assert d["header"]["eu_rep"] == "EC REP" and d["header"]["eu_label"].startswith("ISO 15223-1:2021")
        assert d["header"]["eu_label_pending"] is None and d["header"]["eu_rep_pending"] is None   # nothing awaits release
        assert _agent(d, "regwatch")["events"] == 0 and _agent(d, "regwatch")["last"] is None
        assert (gates["release"]["count"], gates["delta"]["count"]) == (2, 0)       # baseline RA + QA e-signatures
        assert d["signatures"] == 2 and d["released"] == {"events": 1, "labels": 45}
        assert [c["status"] for c in d["changes"]] == ["open"] * 3
        assert d["changes"][0]["co_status"] == "DRAFT" and d["changes"][1]["co_status"] == "APPROVED"
        after = len(recs) - 1 - rel            # records appended after the release (0 when this file runs alone)
        if after + 1 < len(ev):
            assert ev[after]["event"] == "released" and ev[after + 1]["gate"] == "release"
    if d["evaluation"] is not None:            # copied from the real out/eval when it exists
        e = d["evaluation"]
        assert 0 < e["lower_95"] <= 1 and e["caught"] <= e["n"] and e["false_alarms"] <= e["n_clean"]


def test_portfolio(client):
    d = client.get("/api/cockpit/portfolio").json()
    _, changes, _ = _engine()
    labels = d["labels"]
    assert len(labels) == 45 and len({x["variant_id"] for x in labels}) == 45
    assert [m["id"] for m in d["markets"]] == ["US", "EU", "JP"] and all(m["count"] == 15 for m in d["markets"])
    assert [p["id"] for p in d["packs"]] == ["UNIT", "BOX", "SHIPPER"] and len(d["sizes"]) == 5
    assert [x["market"] for x in labels[:15]] == ["US"] * 15                     # wall order: market, pack, size
    assert [x["pack"] for x in labels[:6]] == ["UNIT"] * 5 + ["BOX"]
    assert all(x["latest"] in x["versions"] and x["verdict"] and x["changed"] == (x["latest"] != "v1") for x in labels)
    assert all(x["thumb"].startswith("/files/out/labels/") and "w=480" in x["thumb"] for x in labels)
    # physical label size from the engine's pack templates (the wall is drawn at true relative scale)
    assert {p["id"]: p["size_mm"] for p in d["packs"]} == {"UNIT": [100, 60], "BOX": [150, 90], "SHIPPER": [150, 100]}
    assert all(x["size_mm"] == next(p["size_mm"] for p in d["packs"] if p["id"] == x["pack"]) for x in labels)
    for m in d["markets"]:
        mine = [x for x in labels if x["market"] == m["id"]]
        assert m["passed"] == sum(x["verdict"] == "PASS" for x in mine) and m["changed"] == sum(x["changed"] for x in mine)
    eu = next(m for m in d["markets"] if m["id"] == "EU")
    assert eu["rep"] in ("EC REP", "EU REP") and eu["symbol_label"].startswith("ISO 15223-1:2021")
    if not changes:                            # the baseline portfolio
        assert all(x["latest"] == "v1" and x["verdict"] == "PASS" and not x["changed"] for x in labels)
        assert eu["rep"] == "EC REP" and eu["symbol_label"] == "ISO 15223-1:2021" and eu["passed"] == 15
        assert eu["pending"] is None
    t = client.get(labels[0]["thumb"])                                            # the lazy thumbnail itself
    assert t.status_code == 200 and t.headers["content-type"] == "image/png"


def test_label_detail(client):
    r = client.get(f"/api/cockpit/label/{VID}")
    assert r.status_code == 200
    d = r.json()
    _, changes, _ = _engine()
    assert d["variant_id"] == VID and d["market_name"] == "European Union" and d["pack"] == "BOX"
    assert d["description"].startswith("PTCA balloon catheter") and d["barcode"] == "GS1_DATAMATRIX"
    v = d["versions"][-1]
    assert v["latest"] and v["version"] == d["latest"] and "w=1400" in v["preview"] and "w=1400" in v["proof"]
    assert ".pdf?" in v["pdf"] and v["full"] and v["proof_full"]
    rep = d["report"]
    assert rep["verdict"] == "PASS" and rep["lot"] and rep["counts"]["fail"] == 0 and "EU-MDR" in rep["by_pack"]
    assert all(x["status"] in ("fail", "warn") for x in rep["findings"])
    f = d["facts"]
    assert f["printed"] == f["traced"] and f["rule_packs"]["EU-MDR"] and len(f["pdf_sha256"]) == 64
    assert d["links"] == {"knowledge_graph": f"/knowledge-graph?variant={VID}",
                          "inspector": f"/inspector?variant={VID}", "pdf": d["links"]["pdf"]}
    assert d["history"] and all("payload" not in x for x in d["history"]) and d["history_total"] >= len(d["history"])
    assert [x["seq"] for x in d["history"]] == sorted((x["seq"] for x in d["history"]), reverse=True)
    if not changes:                            # baseline: v1, clean report, compile -> verify -> approved -> released
        assert d["latest"] == "v1" and rep["risk"] == 0 and rep["findings"] == []
        assert {"compile", "verify", "approved", "released"} <= {x["event"] for x in d["history"]}
    assert client.get(v["preview"]).status_code == 200
    assert client.get("/api/cockpit/label/NOT-A-LABEL").status_code == 404


def test_reverify_refused_without_labels(client, monkeypatch):
    """Nothing compiled (e.g. mid demo reset): the job is refused with a reason instead of verifying nothing."""
    from api import core
    monkeypatch.setattr(core, "portfolio", lambda sig: ({"variant_id": "X_EU_BOX", "latest": None},))
    r = client.post("/api/cockpit/reverify")
    assert r.status_code == 409 and r.json()["detail"]["refused"] is True
    assert "empty" in r.json()["detail"]["message"]
    assert client.get("/api/jobs/active").json()["job"] is None                   # no job was registered


def test_reverify_failure_is_reported(client, wait, monkeypatch):
    """A crash of the child process ends the job as 'failed' with the reason (the UI shows it); no records written."""
    from api.routes import cockpit

    def boom() -> dict:
        raise RuntimeError("verifier crashed (simulated)")
    monkeypatch.setattr(cockpit, "_run_reverify_child", boom)
    n = client.get("/api/cockpit/overview").json()["integrity"]["records"]
    done = wait(client, client.post("/api/cockpit/reverify").json())
    assert done["status"] == "failed" and "verifier crashed" in done["error"] and done["result"] is None
    assert client.get("/api/cockpit/overview").json()["integrity"]["records"] == n
    assert client.get("/api/jobs/active").json()["job"] is None


def test_reverify_job(client, wait):
    before = client.get("/api/cockpit/overview").json()
    job = client.post("/api/cockpit/reverify").json()
    assert job["status"] == "running" and job["kind"] == "cockpit-reverify" and "45" in job["label"]
    busy = client.post("/api/cockpit/reverify")                                  # one engine writer at a time
    assert busy.status_code == 409 and busy.json()["detail"]["busy"] is True
    assert busy.json()["detail"]["job"]["id"] == job["id"] and "still running" in busy.json()["detail"]["message"]
    for path in ("/api/cockpit/overview", "/api/cockpit/portfolio", f"/api/cockpit/label/{VID}"):
        assert client.get(path).status_code == 200                               # reads never wait for the writer
    done = wait(client, job)
    assert done["status"] == "done", done
    res = done["result"]
    labels = client.get("/api/cockpit/portfolio").json()["labels"]
    assert res["count"] == 45 and sum(res["verdicts"].values()) == 45 and res["workers"] >= 1 and res["wall_s"] > 0
    assert res["versions"] == dict(Counter(x["latest"] for x in labels))         # the latest version of every label
    assert res["verdicts"].get("PASS", 0) == sum(x["verdict"] == "PASS" for x in labels)
    recs = [r for r in done["records"] if r["event"] == "verify"]
    assert len(recs) == 45 and {r["payload"]["variant_id"] for r in recs} == {x["variant_id"] for x in labels}
    assert all(r["actor"] == "Verify agent (blind)" and r["payload"]["trigger"].startswith("LabelTwin Studio")
               for r in recs)
    assert any(p["event"] == "verify" for p in done["progress"])
    after = client.get("/api/cockpit/overview").json()
    assert _agent(after, "verify")["events"] == _agent(before, "verify")["events"] + 45
    assert after["integrity"]["ledger_ok"] is True and after["integrity"]["artifacts_ok"] is True   # signed PDFs untouched
    assert after["integrity"]["records"] == before["integrity"]["records"] + 45
    assert after["health"]["passed"] == before["health"]["passed"] and after["events"][0]["event"] == "verify"
    assert after["health"]["last_verified"] >= before["health"]["last_verified"]
    assert client.get("/api/jobs/active").json()["job"] is None
