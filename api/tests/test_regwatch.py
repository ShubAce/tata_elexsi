"""Reg-Watch routes: notices, rule delta (rules provider), impact map, the three human gates (approve CO-0001 ->
recompile & verify C1 as a background job -> RA + QA release), redline evidence, glyphs and refusals.

The tests run in order on the session sandbox. They start from the baseline (reset first if an earlier test module
moved the demo state) and reset again at the end, so other test modules still see a baseline."""
from __future__ import annotations

import pytest

BOX = "MTC-PB-3015_EU_BOX"


def _baseline(client, wait) -> None:
    job = client.post("/api/system/reset").json()
    done = wait(client, job)
    assert done["status"] == "done", done


@pytest.fixture(scope="module", autouse=True)
def baseline(client, wait):
    if client.get("/api/reg-watch/change").json()["stage"] != "analyse":
        _baseline(client, wait)
    yield
    _baseline(client, wait)


def _analyse(client, wait, nid: str) -> dict:
    job = client.post(f"/api/reg-watch/notices/{nid}/analyse", json={"provider": "rules"})
    assert job.status_code == 200, job.text
    assert job.json()["status"] == "running" and job.json()["mutating"] is True
    done = wait(client, job.json())
    assert done["status"] == "done", done
    return done


def test_notices_inbox(client):
    d = client.get("/api/reg-watch/notices").json()
    ids = [n["id"] for n in d["notices"]]
    assert ids == ["RW-001", "RW-002", "RW-003", "RW-004"]
    assert d["default"] == "RW-001" and d["change_notice"] == "RW-001"
    rw1 = d["notices"][0]
    assert rw1["headline"].startswith("ISO 15223-1") and rw1["subject"]
    assert rw1["analysed"] is False and rw1["record"] is None


def test_notice_detail_and_404(client):
    d = client.get("/api/reg-watch/notices/RW-001").json()
    assert "EU REP" in d["notice"]["body"] and d["delta"] is None and d["is_change_notice"] is True
    assert d["estimates"]["analyse_s"]["rules"] > 0
    assert client.get("/api/reg-watch/notices/RW-999").status_code == 404
    assert client.post("/api/reg-watch/notices/RW-999/analyse", json={}).status_code == 404


def test_change_before_analysis(client):
    d = client.get("/api/reg-watch/change").json()
    assert d["stage"] == "analyse" and d["impact"] is None and d["result"] is None
    assert d["co"]["status"] == "DRAFT"
    cells = d["map"]["cells"]
    assert len(cells) == 45 and all(c["thumb"] and c["px"] and c["mm"] for c in cells)
    assert {c["market"] for c in cells} == {"US", "EU", "JP"} and len(d["map"]["skus"]) == 5
    assert d["estimates"]["implement_s"] > 0


def test_glyphs(client):
    r = client.get("/api/reg-watch/glyph/ec_rep?h=96")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    assert client.get("/api/reg-watch/glyph/eu_rep").status_code == 200
    assert client.get("/api/reg-watch/glyph/not_a_glyph").status_code == 404


def test_glyphs_render_concurrently():
    # the page asks for both glyphs at once: first renders used to race inside fontTools (KeyError 'cmap')
    from concurrent.futures import ThreadPoolExecutor

    from api.routes import regwatch as rw
    sizes = [(g, h) for g in ("ec_rep", "eu_rep") for h in (37, 41, 43, 47, 53)]
    with ThreadPoolExecutor(len(sizes)) as ex:
        pngs = list(ex.map(lambda a: rw._glyph_png(*a), sizes))
    assert all(p[1:4] == b"PNG" for p in pngs)


def test_analyse_estimate_follows_the_model_check(monkeypatch):
    # The same rule as the Studio's progress bars (web/components/model/meta.ts expectedSeconds, task "notice"): Gemini
    # scales with the selected model's CHECK latency (the row's latency_s; a later real task is last_s and never
    # counts), clamped to 0.7-1.5 x of 4 s; a selected model that failed costs what its failure costs before the rules
    # answer. Faked status: no network.
    from api.routes import regwatch as rw
    from labeltwin import llm
    monkeypatch.setattr(rw.core, "ollama_status", lambda: {"up": True})
    row = {"id": "gemini-x", "ok": True, "latency_s": 1.4, "last_s": 9.0}       # a real task took 9 s: not used
    st = {"configured": True, "model": "gemini-x", "models": [row], "probe_error": None}
    monkeypatch.setattr(llm, "gemini_status", lambda *a, **k: st)
    timeout = round(llm.GEMINI_TIMEOUT_S + rw.ANALYSE_S["rules"], 1)
    assert rw._analyse_s() == {"gemini": 4.0, "ollama": 27.0, "rules": 1.0}
    row["latency_s"] = 2.1
    assert rw._analyse_s()["gemini"] == 6.0                            # 1.5 x
    row["latency_s"] = 0.2
    assert rw._analyse_s()["gemini"] == 2.8                            # clamped low (0.7 x)
    row["latency_s"] = 30.0
    assert rw._analyse_s()["gemini"] == 6.0                            # clamped high (1.5 x)
    row.update(ok=False, kind="timeout", latency_s=1.4)
    assert rw._analyse_s()["gemini"] == timeout                        # waits for the time-out, then the rules
    for kind in ("server", "rate", None):                               # None: an unknown failure
        row["kind"] = kind
        assert rw._analyse_s()["gemini"] == timeout, kind
    for kind in ("quota", "auth", "retired", "bad_request", "network"):  # Google refuses at once
        row["kind"] = kind
        assert rw._analyse_s()["gemini"] == 3.0, kind
    for kind in ("wrong", "blocked", "incomplete"):                     # an answer, unusable: its time + the rules
        row["kind"] = kind
        assert rw._analyse_s()["gemini"] == 5.0, kind
    st.update(model="gemini-y", probe_error="auth: the API key was rejected")   # not checked: the check's failure
    assert rw._analyse_s()["gemini"] == 3.0
    st.update(probe_error=None)
    assert rw._analyse_s()["gemini"] == 4.0                            # not checked yet: the typical time
    st.update(configured=False)
    assert rw._analyse_s()["gemini"] == 1.0                            # no key: the rules answer
    monkeypatch.setattr(rw.core, "ollama_status", lambda: {"up": False})
    assert rw._analyse_s()["ollama"] == 2.0                            # Ollama down: the rules answer at once


def test_gates_refused_before_analysis(client):
    for path in ("/api/reg-watch/approve", "/api/reg-watch/implement", "/api/reg-watch/release"):
        r = client.post(path, json={})
        assert r.status_code == 409, (path, r.text)
        assert r.json()["detail"]["refused"] is True and r.json()["detail"]["message"]
    assert client.get("/api/reg-watch/redline/" + BOX).status_code == 404


def test_no_label_impact_notice(client, wait):
    done = _analyse(client, wait, "RW-004")
    assert done["result"]["change_type"] == "rule_change" and done["result"]["has_target"] is False
    assert done["result"]["provenance"]["provider"] == "rules"
    assert any(r["event"] == "regwatch" for r in done["records"])           # the ledger record streamed in
    d = client.get("/api/reg-watch/notices/RW-004").json()["delta"]
    assert d["outcome"] == "no_impact" and d["target"] is None
    assert d["rule_check"]["consistent"] is True and "2031-06-16" in d["rule_check"]["summary"]
    assert d["record"]["event"] == "regwatch" and d["provenance"]["pills"]
    r = client.post("/api/reg-watch/approve", json={"notice_id": "RW-004"})
    assert r.status_code == 409 and "no label-content impact" in r.json()["detail"]["message"]
    assert client.get("/api/reg-watch/change").json()["stage"] == "analyse"     # C1 untouched


def test_c1_flow_end_to_end(client, wait):
    # notice -> validated rule delta
    done = _analyse(client, wait, "RW-001")
    assert done["result"]["has_target"] is True and done["result"]["change_type"] == "symbol_version_change"
    d = client.get("/api/reg-watch/notices/RW-001").json()["delta"]
    assert d["outcome"] == "change" and d["delta"]["glyph_change"] == {"from": "EC REP", "to": "EU REP"}
    assert d["delta"]["transition_end"] == "2031-06-16" and d["delta"]["effective_date"] == "2026-06-17"
    assert d["glyphs"]["from"]["url"].endswith("/ec_rep") and d["glyphs"]["to"]["url"].endswith("/eu_rep")
    assert d["target"]["to_pack"] == "ISO15223-1:2021+A1:2025" and d["rule_check"]["consistent"] is True
    texts = [p["text"] for p in d["provenance"]["pills"]]
    assert "JSON schema valid" in texts and "rule checks passed" in texts
    notices = client.get("/api/reg-watch/notices").json()["notices"]
    assert notices[0]["analysed"] is True and notices[0]["outcome"] == "change"

    # impact: graph traversal, 15 of 45, EU only, element positions for the map
    c = client.get("/api/reg-watch/change").json()
    assert c["stage"] == "approve" and c["facts"]["at"]["analysed"]["event"] == "regwatch"
    imp = c["impact"]
    assert imp["variant_count"] == 15 and imp["total"] == 45
    assert imp["by_market"] == {"US": 0, "EU": 15, "JP": 0}
    assert imp["by_pack_level"] == {"UNIT": 5, "BOX": 5, "SHIPPER": 5}
    assert imp["stock"]["status"] == "use-up" and imp["stock"]["use_up_until"] == "2031-06-16"
    assert "RENDERS" in imp["graph_query"] and imp["machine_ms"] >= 0
    assert len(imp["hits"]) == 15 and all(0 <= h["x"] < 1 and 0 < h["w"] <= 1 for h in imp["hits"].values())
    assert {a["id"] for a in imp["actions"] if a["required"]} == {"recompile", "reverify", "approval"}

    # gate 1: RA e-signs CO-0001
    r = client.post("/api/reg-watch/approve", json={"notice_id": "RW-001"})
    assert r.status_code == 200, r.text
    assert r.json()["change_order"]["status"] == "APPROVED"
    assert r.json()["signature"]["role"] == "Regulatory Affairs" and r.json()["signature"]["hash"]
    assert client.post("/api/reg-watch/approve", json={"notice_id": "RW-001"}).status_code == 409
    again = client.post("/api/reg-watch/notices/RW-001/analyse", json={"provider": "rules"})   # signed delta is frozen
    assert again.status_code == 409 and "e-signed" in again.json()["detail"]["message"]
    c = client.get("/api/reg-watch/change").json()
    assert c["stage"] == "implement" and c["co_signature"]["meaning"] == "Approved — regulatory delta"   # an em dash
    assert client.post("/api/reg-watch/release").status_code == 409                  # gate 3 still locked
    # the RA e-signature names its change order (display text; the stored record is unchanged)
    assert any(a["event"] == "approved" and a["summary"] == "CO-0001 / C1 · RW-001 rule delta approved" for a in c["audit"])
    assert any(a["event"] == "regwatch" and a["summary"] == "RW-001: symbol version change · read by deterministic rules"
               for a in c["audit"])
    est = c["estimates"]
    assert est["implement_basis"] in ("median", "measured", "typical") and 0 < est["implement_s"] < 120

    # gate 2: recompile + blind verify as a background job (one writer at a time)
    job = client.post("/api/reg-watch/implement")
    assert job.status_code == 200, job.text
    assert job.json()["status"] == "running" and "15 labels" in job.json()["label"]
    assert client.post("/api/reg-watch/implement").status_code == 409
    done = wait(client, job.json())
    assert done["status"] == "done", done
    assert done["result"]["verdicts"] == {"PASS": 15} and done["result"]["variants"] == 15
    assert {p["event"] for p in done["progress"]} >= {"compile", "verify", "change_implemented"}
    c = client.get("/api/reg-watch/change").json()
    assert c["stage"] == "release"
    res = c["result"]
    assert res["compiled"] == 15 and res["new_versions"] == ["v2"] and res["verdicts"] == {"PASS": 15}
    assert res["reverified"]["count"] == 15 and res["reverified"]["notes"]
    # released v1 under the new pack: company policy only, usable until the end of the transition (RA to confirm)
    assert res["reverified"]["policy_only"] is True and res["reverified"]["use_up_until"] == "2031-06-16"
    assert res["reverified"]["version"] == "v1" and res["status"].startswith("implemented — awaiting release")
    assert len(res["redlines"]) == 15 and abs(sum(t["s"] for t in res["timing"]) - res["total_s"]) < 0.05
    assert [t["label"] for t in res["timing"]] == ["Compile v2", "Verify v2", "Re-verify v1", "Redlines", "Impact + graph"]
    assert all("(s)" not in a["summary"] and " - " not in a["summary"] for a in c["audit"])   # plain plurals, em dashes
    # gate 2 done, gate 3 open: the EU labels in force are still the released v1 (EC REP); EU REP v2 awaits release
    s = client.get("/api/system/state").json()
    assert s["eu_label"].startswith("2021") and s["eu_label_pending"].startswith("A1:2025")
    h = client.get("/api/cockpit/overview").json()["header"]
    assert (h["eu_rep"], h["eu_rep_pending"], h["eu_pending_versions"]) == ("EC REP", "EU REP", ["v2"])
    assert h["eu_label"].startswith("ISO 15223-1:2021 ·") and h["eu_label_pending"].startswith("ISO 15223-1:2021+A1:2025")
    eu = next(m for m in client.get("/api/cockpit/portfolio").json()["markets"] if m["id"] == "EU")
    assert eu["rep"] == "EC REP" and eu["pending"]["rep"] == "EU REP" and eu["pending"]["versions"] == ["v2"]
    assert any(a["event"] == "change_implemented" for a in c["audit"])
    assert any(a["count"] > 1 for a in c["audit"])                                    # compile/verify runs folded
    box = next(cell for cell in c["map"]["cells"] if cell["variant_id"] == BOX)
    assert box["version"] == "v2" and box["verdict"] == "PASS"
    assert client.post("/api/reg-watch/implement").status_code == 409

    # redline evidence
    rd = client.get("/api/reg-watch/redline/" + BOX).json()
    assert rd["before"]["version"] == "v1" and rd["after"]["version"] == "v2"
    assert rd["before"]["url"] and rd["after"]["url"] and rd["report"]["url"]
    sym = [ch for ch in rd["changes"] if "symbol" in ch["kinds"]]
    assert sym and sym[0]["items"][0] == {"kind": "symbol", "before": "EC REP", "after": "EU REP"} and sym[0]["magnify"]
    assert rd["symbol_changes"] == [{"before": "EC REP", "after": "EU REP"}] and rd["barcode_changes"] == []
    assert all("Â" not in i["before"] for ch in rd["changes"] for i in ch["items"])   # mojibake cleaned
    assert client.get("/api/reg-watch/redline/MTC-PB-3015_US_BOX").status_code == 404

    # gate 3: RA + QA e-sign and release
    r = client.post("/api/reg-watch/release")
    assert r.status_code == 200, r.text
    recs = r.json()["records"]
    assert [x["event"] for x in recs] == ["approved", "approved", "released"]
    assert {x["role"] for x in recs[:2]} == {"Regulatory Affairs", "Quality Assurance"}
    c = client.get("/api/reg-watch/change").json()
    assert c["stage"] == "released" and c["result"]["released"] is True and len(c["release"]) == 3
    assert client.post("/api/reg-watch/release").status_code == 409
    s = client.get("/api/system/state").json()
    assert s["eu_label"].startswith("A1:2025") and s["eu_label_pending"] is None      # released: the new pack is in force
    h = client.get("/api/cockpit/overview").json()["header"]
    assert h["eu_rep"] == "EU REP" and h["eu_label_pending"] is None and h["eu_rep_pending"] is None
