"""Label Inspector routes: sources, staged uploads, the blind verification job (demo file, uploaded PDF / PNG,
released portfolio label), the ledger record, the job ticket, refusals and the one-writer rule."""
import threading
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[2]
DEMO_PDF = ROOT / "data" / "demo_uploads" / "EU_BOX_MTC-PB-3015_defective_DEMO.pdf"
DEMO_PNG = DEMO_PDF.with_suffix(".png")


def _ledger_count(client):
    return client.get("/api/system/state").json()["ledger"]["count"]


def _inspect(client, wait, **body):
    r = client.post("/api/inspector/inspect", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["artwork"]["raster_url"].startswith("/files/")
    assert out["job"]["kind"] == "inspect"
    return out, wait(client, out["job"])


def _upload(client, name, raw, mime):
    return client.post("/api/inspector/uploads", files={"file": (name, raw, mime)})


def test_sources(client):
    s = client.get("/api/inspector/sources").json()
    assert s["demo"]["name"] == DEMO_PDF.name and s["demo"]["pdf_url"].startswith("/files/proj/data/demo_uploads/")
    assert len(s["portfolio"]) == 45 and all(p["latest"] == "v1" for p in s["portfolio"])
    eu_box = next(p for p in s["portfolio"] if p["variant_id"] == "MTC-PB-3015_EU_BOX")
    assert eu_box["verdict"] == "PASS" and "w=240" in eu_box["thumb_url"]
    assert len(s["variants"]) == 45
    assert s["config"]["rule_packs"]["EU"]["EU-MDR"] == "1.2.1"
    assert s["config"]["symbol_packs"]["EU"] == "ISO15223-1:2021"
    assert client.get(s["demo"]["preview_url"]).status_code == 200
    assert "w=640" in s["demo"]["thumb_url"] and client.get(s["demo"]["thumb_url"]).status_code == 200
    assert s["limits"] == {"max_mb": 20, "types": ["pdf", "png"]}
    seeded = s["demo"]["seeded"]                                               # presenter notes of the demo file
    assert len(seeded) == 4 and seeded[0].startswith("Italian language block missing")
    assert any("26J0481" in e for e in seeded) and seeded[-1].startswith("CE marking")


def test_upload_validation(client):
    assert _upload(client, "notes.txt", b"hello", "text/plain").status_code == 415
    assert _upload(client, "empty.pdf", b"", "application/pdf").status_code == 422
    assert _upload(client, "broken.pdf", b"%PDF-1.7 this is not a pdf", "application/pdf").status_code == 422
    assert _upload(client, "broken.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 40, "image/png").status_code == 422
    huge = _upload(client, "huge.pdf", b"%PDF-1.7\n" + b"0" * (20 * 1024 * 1024), "application/pdf")
    assert huge.status_code == 413 and "20 MB" in huge.json()["detail"]
    doc = fitz.open()
    doc.new_page(width=1400, height=900)                                     # ~494 mm wide: a poster, not a label
    big = _upload(client, "poster.pdf", doc.tobytes(), "application/pdf")
    assert big.status_code == 422 and "too large for a label" in big.json()["detail"]


def test_upload_pdf_is_rasterised_like_the_verifier(client):
    r = _upload(client, DEMO_PDF.name, DEMO_PDF.read_bytes(), "application/pdf")
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["kind"] == "pdf" and len(a["upload_id"]) == 16 and a["pages"] == 1
    assert (a["raster_w"], a["raster_h"]) == (1772, 1063)                     # 150 x 90 mm at 300 dpi
    img = client.get(a["raster_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert client.get(a["file_url"]).headers["content-type"] == "application/pdf"


def test_demo_file_job_end_to_end(client, wait):
    before = _ledger_count(client)
    out, job = _inspect(client, wait, source="demo")
    assert job["status"] == "done", job
    res = job["result"]
    rep = res["report"]
    assert rep["variant_id"] == "MTC-PB-3015_EU_BOX" and rep["identified_by"] == "label control number"
    assert rep["verdict"] == "FAIL" and rep["risk_score"] == 100
    assert rep["regulatory_status"] == "non-compliance found"
    refs = {f["ref"] for f in res["findings"]}
    # the four seeded artwork errors, each with its basis
    assert "MDR Art. 20(5)" in refs and "MDR Art. 10(11)" in refs and "LS-001 5.1 (ISO 8601)" in refs
    assert any(f["id"] == "GS1-HRI" and "26J0481" in f["message"] for f in res["findings"])
    assert len(res["findings"]) == rep["counts"]["fail"] >= 7
    assert len(res["areas"]) >= 4 and sorted(n for a in res["areas"] for n in a["findings"]) == \
        [f["n"] for f in res["findings"]]
    names = {a["name"] for a in res["areas"]}
    assert {"CE marking", "Barcode text (HRI)", "Language coverage", "Date format"} <= names
    for f in res["findings"]:
        assert f["area"] is not None and f["severity"] in ("critical", "major", "minor")
        assert all(0 <= v <= 1 for b in f["boxes"] for v in b)
    assert [c["status"] for c in res["checks"][:len(res["findings"])]] == ["fail"] * len(res["findings"])
    assert len(res["checks"]) == sum(rep["counts"].values())
    assert res["barcodes"][0]["label"] == "GS1 DataMatrix"
    lots = [e["value"] for e in res["barcodes"][0]["elements"] if e["ai"] == "10"]
    assert lots == ["26J0418"]                                                   # encoded lot (HRI says 26J0481)
    assert any(s["glyph"] == "ec_rep" and s["ref"] == "ISO 15223-1 5.1.2" for s in res["symbols"])
    assert res["artifact"]["text_source"] == "pdf" and res["evidence_ok"]
    assert client.get(res["images"]["annotated_url"]).status_code == 200
    # the inspection is in the ledger - once
    assert res["ledger"]["new"] is True and res["ledger"]["event"] == "verify"
    assert _ledger_count(client) == before + 1
    rec = client.get(f"/api/jobs/{job['id']}").json()["records"]
    assert any(r["event"] == "verify" and "demo file" in r["summary"] for r in rec)
    # display: the file without its folders, the failed checks by the clause the review shows
    v = next(r for r in rec if r["event"] == "verify")
    assert f"demo file {DEMO_PDF.name} → FAIL (failed: MDR Art. 20(5), " in v["summary"]
    assert "data/demo_uploads" not in v["summary"] and "EU-MDR-ART20" not in v["summary"]
    _, again = _inspect(client, wait, source="demo")
    assert again["status"] == "done" and again["result"]["cached"] is True
    assert again["result"]["ledger"]["new"] is False and again["result"]["ledger"]["seq"] == res["ledger"]["seq"]
    assert _ledger_count(client) == before + 1


def test_review_text_is_tidy_for_display(client, wait):
    """Finding texts, clause titles, clause references and basis labels read as the Studio writes (plain plurals, em
    dashes, spaced pack ids); check ids, verdicts and counts are untouched, the review's clause chip still shortens the
    tidied reference (web/components/inspector/format.ts shortRef, as audit.short_ref) and the ledger keeps the
    engine's report hash and the file's path."""
    import re

    from api.routes import audit, inspector
    _, job = _inspect(client, wait, source="demo")
    assert job["status"] == "done", job
    res = job["result"]
    texts = [t for f in res["findings"] for t in (f["title"], f["message"], f["basis"], f["ref"],
                                                  *(e["message"] for e in f["evidence"]))]
    texts += [t for c in res["checks"] for t in (c["title"], c["message"], c["basis"], c["ref"],
                                                 *(e["message"] for e in c["evidence"]))]
    texts += [a["name"] for a in res["areas"]] + [h["reason"] for h in res["hidden_text"]]
    bad = [t for t in texts if t and (re.search(r"[A-Za-z]\(s\)", t) or " - " in t or re.search(r"(?<![\w-])ISO\d", t))]
    assert bad == []
    f = {x["id"]: x for x in res["findings"]}
    c = {x["id"]: x for x in res["checks"]}
    assert f["EU-MDR-ART10.11"]["title"] == \
        "Information in the official Union languages determined by the Member States of sale"
    hri = "GS1 General Specifications — human readable interpretation (HRI) rules"
    assert f["GS1-HRI"]["ref"] == c["GS1-HRI"]["ref"] == hri          # the chip's full text = the detail's (em dash)
    assert audit.short_ref(hri) == audit.short_ref(hri.replace(" — ", " - ")) == "GS1 GenSpecs · HRI rules"
    assert {x["ref"] for x in res["findings"]} >= {"MDR Art. 20(5)", "MDR Art. 10(11)", "LS-001 5.1 (ISO 8601)"}
    assert all(x["ref"] == c[x["id"]]["ref"] for x in res["findings"])   # the review's clauses = the checks' clauses
    assert any(x["ref"] == "MDR Annex I 23.2(s)" for x in res["checks"])                # a clause letter, not a plural
    assert inspector._txt("MDR Annex I 23.2(s)") == "MDR Annex I 23.2(s)"
    assert f["EN-ISO15223-DATES"]["basis_short"] == "harmonised standard" and " — " in f["EN-ISO15223-DATES"]["basis"]
    assert inspector._txt("adopted symbol pack ISO15223-1:2021+A1:2025: new label versions use EU REP") == \
        "adopted symbol pack ISO 15223-1:2021+A1:2025: new label versions use EU REP"
    assert inspector._txt(None) is None
    rep = res["report"]
    assert rep["verdict"] == "FAIL" and len(res["findings"]) == rep["counts"]["fail"]
    assert set(f) == {x["id"] for x in res["checks"] if x["status"] == "fail"}
    d = client.get(f"/api/audit-trail/records/{res['ledger']['seq']}").json()
    p = d["record"]["payload"]
    assert p["failed_checks"] == [x["id"] for x in res["findings"]] and p["report_sha256"] == res["report_sha256"]
    assert p["artifact"] == f"demo file data/demo_uploads/{DEMO_PDF.name}"                # stored with its path
    assert d["summary"].startswith(f"MTC-PB-3015_EU_BOX — demo file {DEMO_PDF.name} → FAIL (failed: MDR Art. 20(5), ")
    assert d["block"]["subject"] == f"MTC-PB-3015_EU_BOX · demo file {DEMO_PDF.name}"


def test_job_ticket_variant_and_lot(client, wait):
    _, job = _inspect(client, wait, source="demo", variant_hint="MTC-PB-3015_US_BOX", lot="26j0418")
    res = job["result"]
    assert res["ticket"] == {"variant_hint": "MTC-PB-3015_US_BOX", "lot": "26J0418"}
    assert res["report"]["batch_identified_by"] == "job ticket (work order lot)"
    ident = next(f for f in res["findings"] if f["id"] == "LABEL-IDENTITY")
    assert "MTC-PB-3015_EU_BOX" in ident["message"] and ident["severity"] == "critical"


def test_png_without_text_layer_is_inconclusive(client, wait):
    up = _upload(client, DEMO_PNG.name, DEMO_PNG.read_bytes(), "image/png").json()
    assert up["kind"] == "png"
    _, job = _inspect(client, wait, source="upload", upload_id=up["upload_id"])
    assert job["status"] == "done", job
    res = job["result"]
    rep = res["report"]
    assert res["artifact"]["text_source"] == "none"
    assert rep["counts"]["nc"] > 0 and rep["risk_partial"] is True
    assert rep["regulatory_status"].startswith("INCONCLUSIVE") or "not run" in rep["regulatory_status"]
    assert rep["inconclusive_reason"]
    assert any(c["status"] == "nc" for c in res["checks"])
    assert res["ledger"]["artifact"] == f"uploaded file {DEMO_PNG.name}"


def test_portfolio_label_is_read_only(client, wait):
    before = _ledger_count(client)
    out, job = _inspect(client, wait, source="portfolio", variant="MTC-PB-3015_EU_BOX")
    assert out["job"]["mutating"] is False and out["artwork"]["variant_id"] == "MTC-PB-3015_EU_BOX"
    res = job["result"]
    assert job["status"] == "done" and res["report"]["verdict"] == "PASS" and res["findings"] == []
    assert res["ticket"]["variant_hint"] == "MTC-PB-3015_EU_BOX" and res["ticket"]["lot"]
    assert res["ledger"] is None and _ledger_count(client) == before


def test_unidentifiable_artwork_is_refused(client, wait):
    doc = fitz.open()
    doc.new_page(width=300, height=200).insert_text((24, 60), "Quarterly sales report")
    up = _upload(client, "report.pdf", doc.tobytes(), "application/pdf").json()
    _, job = _inspect(client, wait, source="upload", upload_id=up["upload_id"])
    assert job["status"] == "refused" and "cannot identify the label variant" in job["error"]


def test_inspect_validation(client):
    post = lambda **b: client.post("/api/inspector/inspect", json=b).status_code  # noqa: E731
    assert post(source="upload", upload_id="0123456789abcdef") == 404
    assert post(source="upload", upload_id="../../etc") == 422
    assert post(source="portfolio", variant="NOPE_EU_BOX") == 404
    assert post(source="demo", variant_hint="NOPE_EU_BOX") == 422
    assert post(source="demo", lot="26J 0418; drop") == 422
    assert post(source="nonsense") == 422


def test_one_writer_at_a_time(client, wait):
    from api import jobs
    gate = threading.Event()
    blocker = jobs.start_call("test", "blocking writer", lambda: gate.wait(20) and {"ok": True})
    try:
        r = client.post("/api/inspector/inspect", json={"source": "demo"})
        assert r.status_code == 409 and r.json()["detail"]["busy"] is True
        # a released portfolio label is read-only and still runs
        _, job = _inspect(client, wait, source="portfolio", variant="MTC-PB-2015_US_UNIT")
        assert job["status"] == "done"
    finally:
        gate.set()
        wait(client, blocker)
