"""Translation QA routes: demo jobs, the QA view (matrix, marks, rule fixes), upload, termbase, LLM explanations
(rules provider) and change C3 end to end (implement -> approve & release) on the sandbox state."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RETURNED = ROOT / "data" / "demo_translations" / "TJ-2026-031_returned.yaml"
P = "/api/translation-qa"


def _cell(view, pid, lang):
    return next(c for c in view["cells"] if c["phrase_id"] == pid and c["lang"] == lang)


def test_jobs(client):
    d = client.get(f"{P}/jobs").json()
    jobs = {j["key"]: j for j in d["jobs"]}
    assert jobs["returned"]["verdict"] == "BLOCKED" and jobs["returned"]["errors"] == 10
    assert jobs["corrected"]["verdict"] == "PASS" and jobs["corrected"]["errors"] == 0
    assert d["termbase"]["id"] == "TB-MTC-001" and d["termbase"]["terms"] == 8
    assert len(d["checks"]) == 10


def test_qa_returned_matrix(client):
    v = client.get(f"{P}/qa", params={"job": "returned"}).json()
    assert v["verdict"] == "BLOCKED" and v["errors"] == 10 and v["warnings"] == 0
    assert v["pairs_checked"] == 13 and v["phrases_count"] == 5
    assert v["languages_with_errors"] == ["de", "es", "fr", "it", "ja"]
    assert len(v["cells"]) == 25 and sum(c["status"] != "na" for c in v["cells"]) == 13
    assert sum(len(c.get("finding_ids", [])) for c in v["cells"]) == 10

    de = _cell(v, "PH-WARN-RBP", "de")                      # the demo moment: non-approved term + suggestion
    bad = next(s for s in de["segments"] if s["kind"] == "bad")
    assert (bad["text"], bad["insert"]) == ("Nenn-Berstdruck", "Nennberstdruck")
    assert de["fixed"]["text"] == "Den Nennberstdruck (RBP) von {rbp} atm nicht überschreiten."
    assert de["fixed"]["recheck"] == "pass"                 # the rule suggestion re-checked by the same rules

    assert _cell(v, "PH-WARN-RBP", "it")["missing"] is True
    assert _cell(v, "PH-WARN-RBP", "es")["flag"] == "untranslated"
    ph = _cell(v, "PH-PRESSURE-LINE", "de")
    assert any(s["kind"] == "ph_bad" and s["text"] == "{rpb}" and s["insert"] == "{rbp}" for s in ph["segments"])
    assert ph["fixed"]["recheck"] == "pass"
    fr = _cell(v, "PH-PRESSURE-LINE", "fr")                 # hard-coded values: no mechanical fix offered
    assert fr["fixed"] is None and fr["checks"] == ["placeholder", "number_format"]
    assert _cell(v, "PH-DEV-DESC", "es")["fixed"]["text"] == "Catéter balón para ACTP, de intercambio rápido"
    fit = _cell(v, "PH-SYM-5.2.8", "ja")["overflow"]
    assert (fit["needed"], fit["allowed"]) == (4, 2)
    assert _cell(v, "PH-DEV-DESC", "de")["status"] == "na"

    tb = v["termbase_findings"][0]
    assert (tb["finding_id"], tb["term_id"], tb["non_approved"], tb["approved"]) == \
        ("F1", "TB-006", "Nenn-Berstdruck", "Nennberstdruck")
    checks = {c["check"]: c["count"] for c in v["by_check"]}
    assert checks["termbase"] == 3 and checks["placeholder"] == 2 and checks["number_format"] == 2
    assert len(v["by_check"]) == 10 and v["by_check"][0]["check"] == "termbase"
    langs = {x["code"]: x for x in v["languages"]}
    assert langs["fr"]["errors"] == 3 and langs["ja"]["pairs"] == 4


def test_qa_corrected_and_unknown(client):
    v = client.get(f"{P}/qa", params={"job": "corrected"}).json()
    assert v["verdict"] == "PASS" and v["findings"] == [] and v["pairs_checked"] == 5
    assert {c["status"] for c in v["cells"]} == {"pass"}
    usage = next(t for t in v["term_usage"] if t["term_id"] == "TB-006")
    assert set(usage["langs"].values()) == {"ok"} and len(usage["langs"]) == 5
    r = client.get(f"{P}/qa", params={"job": "upload-doesnotexist"})
    assert r.status_code == 404 and "upload the file again" in r.json()["detail"]["message"]


def test_upload(client):
    r = client.post(f"{P}/upload", files={"file": ("vendor.yaml", RETURNED.read_bytes(), "application/x-yaml")})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["key"].startswith("upload-") and v["upload"] is True and v["label"] == "vendor.yaml"
    assert v["verdict"] == "BLOCKED" and v["errors"] == 10
    again = client.get(f"{P}/qa", params={"job": v["key"]}).json()
    assert again["sha"] == v["sha"]

    bad = client.post(f"{P}/upload", files={"file": ("x.yaml", b"- just\n- a list\n", "application/x-yaml")})
    assert bad.status_code == 422 and "not a valid translation job" in bad.json()["detail"]["message"]
    broken = client.post(f"{P}/upload", files={"file": ("y.yaml", b"job: [unclosed\n", "application/x-yaml")})
    assert broken.status_code == 422 and "YAML" in broken.json()["detail"]["message"]


def test_termbase(client):
    d = client.get(f"{P}/termbase").json()
    assert d["meta"]["id"] == "TB-MTC-001" and len(d["terms"]) == 8
    tb6 = next(t for t in d["terms"] if t["id"] == "TB-006")
    assert tb6["approved"]["de"] == "Nennberstdruck" and "Nenn-Berstdruck" in tb6["forbidden"]["de"]


def test_explain_rules(client, wait):
    job = client.post(f"{P}/explain", json={"job": "returned", "provider": "rules"}).json()
    assert job["status"] == "running" and job["mutating"] is False
    done = wait(client, job)
    assert done["status"] == "done", done
    res = done["result"]
    assert res["findings_unchanged"] is True and len(res["explanations"]) == 10
    assert all(len(t) >= 10 for t in res["explanations"].values())
    assert res["provenance"]["provider"] == "rules" and res["provenance"]["pills"]
    v = client.get(f"{P}/qa", params={"job": "returned"}).json()
    assert v["explained"]["explanations"]["F1"] == res["explanations"]["F1"]
    nothing = client.post(f"{P}/explain", json={"job": "corrected", "provider": "rules"})
    assert nothing.status_code == 409


def test_c3_end_to_end(client, wait):
    c = client.get(f"{P}/c3").json()
    assert c["status"] == "open" and c["gate"]["verdict"] == "PASS"
    assert c["change_order"]["status"] == "APPROVED" and c["impact"]["variant_count"] == 15
    assert client.post(f"{P}/c3/approve").status_code == 409          # nothing implemented yet

    job = client.post(f"{P}/c3/implement").json()
    assert job["status"] == "running"
    assert client.post(f"{P}/c3/implement").status_code == 409        # one writer at a time
    done = wait(client, job)
    assert done["status"] == "done", done
    assert done["result"]["variants"] == 15
    assert any(p["event"] == "approved" for p in done["progress"])     # linguist e-signatures streamed

    c = client.get(f"{P}/c3").json()
    assert c["status"] == "implemented"
    r = c["result"]
    assert r["compiled"] == 15 and r["verdicts"] == {"PASS": 15} and len(r["redlines"]) == 15
    feat = r["featured"]
    assert feat["variant_id"] == "MTC-PB-3015_EU_BOX" and feat["versions"] == ["v1", "v2"]
    for url in (feat["before_url"], feat["after_url"], feat["redline_url"]):
        assert url and client.get(url).status_code == 200
    assert len([s for s in c["signatures"] if s["kind"] == "linguist"]) == 5
    assert client.post(f"{P}/c3/implement").status_code == 409        # already implemented

    rel = client.post(f"{P}/c3/approve")
    assert rel.status_code == 200, rel.text
    c = rel.json()
    assert c["status"] == "released" and c["released_at"]
    assert {s["role"] for s in c["signatures"] if s["kind"] == "release"} == {"Regulatory Affairs", "Quality Assurance"}
    again = client.post(f"{P}/c3/approve")
    assert again.status_code == 409 and "already approved" in again.json()["detail"]["message"]
