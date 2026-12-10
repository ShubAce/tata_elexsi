"""Knowledge graph page: overview, the element neighbourhood ("why does this element exist?"), Label-BOM, node
inspection - on the baseline and, end to end, after change C1 (EU REP symbol) has been implemented by a job."""
from __future__ import annotations

EU_BOX = "MTC-PB-3015_EU_BOX"
NODE_TYPES = {"Element", "Clause", "SourceRecord", "Symbol", "Phrase", "RiskControl", "LabelVariant", "Approval"}


def _graph(client, **params):
    r = client.get("/api/knowledge-graph/graph", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_overview(client):
    o = client.get("/api/knowledge-graph/overview").json()
    assert len(o["variants"]) == 45
    assert o["default_variant"] == EU_BOX and o["default_element"] == "authorised_rep"
    v = next(x for x in o["variants"] if x["variant_id"] == EU_BOX)
    assert v["market"] == "EU" and v["pack"] == "BOX" and v["latest"] == "v1" and v["thumb"].startswith("/files/out/")
    st = o["stats"]
    assert st["nodes"] > 1000 and st["edges"] > st["nodes"]
    assert st["node_types"]["LabelVariant"] == 45 and st["node_types"]["Element"] > 1000
    assert {"REQUIRES", "SOURCED_FROM", "RENDERS", "APPEARS_ON", "APPROVED_BY"} <= set(st["edge_types"])
    assert o["markets"]["EU"] == "European Union"


def test_graph_default_focus_is_authorised_rep(client):
    g = _graph(client)
    assert (g["variant"], g["element"], g["version"]) == (EU_BOX, "authorised_rep", "v1")
    assert g["notice"] is None
    ids = {n["id"]: n for n in g["nodes"]}
    focus = ids[g["focus"]]
    assert focus["group"] == "focus" and focus["type"] == "Element" and g["nodes"][0]["id"] == g["focus"]
    assert focus["meta"]["printed"] is True and "EU Rep GmbH" in focus["meta"]["rendered"]
    box = focus["meta"]["bbox_pct"]                   # EC REP block, bottom left of the 150 x 90 mm box label
    assert 2 < box["x"] < 4 and 80 < box["y"] < 82 and 25 < box["w"] < 30
    # requiring clause with its rule pack, and its reach (only EU labels need an authorised representative)
    clause = ids["Clause:EU-MDR-23.2d"]
    assert clause["group"] == "clause" and clause["title"] == "MDR Annex I 23.2(d)"
    assert clause["meta"]["pack"] == "EU-MDR@1.2.1" and clause["meta"]["severity"] == "critical"
    assert clause["reach"]["labels"] == 15 and clause["reach"]["by_market"] == {"US": 0, "EU": 15, "JP": 0}
    # sourced from MDM, renders the EC REP symbol; the other symbol-pack version (EU REP) is dashed
    assert sum(n["group"] == "source" and n["meta"]["system"] == "MDM" for n in g["nodes"]) == 2
    sym = ids["Symbol:ISO15223-1:2021/5.1.2"]
    assert sym["group"] == "render" and sym["meta"]["glyph"] == "ec_rep" and not sym["dashed"]
    other = ids["Symbol:ISO15223-1:2021+A1:2025/5.1.2"]
    assert other["dashed"] and other["group"] == "version" and other["anchor"] == sym["id"]
    assert other["meta"]["glyph"] == "eu_rep" and other["reach"]["labels"] == 0
    # appears on the label (artwork + printed slot) -> the latest two e-signatures, signed for this version
    lab = ids[f"LabelVariant:{EU_BOX}"]
    assert lab["meta"]["art"]["thumb"].startswith("/files/out/labels/") and lab["meta"]["bbox_pct"] == box
    assert lab["meta"]["art"]["width_mm"] == 150.03 and lab["meta"]["slot"] == "authorised_rep"
    appr = [n for n in g["nodes"] if n["type"] == "Approval"]
    assert [a["meta"]["role_short"] for a in appr] == ["RA", "QA"]
    assert all(a["meta"]["signed_version"] == "v1" and a["meta"]["matches_version"] for a in appr)
    assert all(a["anchor"] == lab["id"] and a["reach"]["labels"] == 45 for a in appr)
    assert g["approvals"]["current_signed"] is True
    # well-formed: typed nodes, every edge between returned nodes, no duplicates
    assert {n["type"] for n in g["nodes"]} <= NODE_TYPES and len(ids) == len(g["nodes"])
    for e in g["edges"]:
        assert e["source"] in ids and e["target"] in ids, e
    kinds = {e["type"] for e in g["edges"]}
    assert kinds == {"REQUIRES", "SOURCED_FROM", "RENDERS", "APPEARS_ON", "APPROVED_BY", "OTHER_VERSION"}
    assert [e for e in g["edges"] if e["dashed"]] == [e for e in g["edges"] if e["type"] == "OTHER_VERSION"]


def test_graph_phrases_risk_controls_and_versions_toggle(client):
    g = _graph(client, variant=EU_BOX, element="device_size", versions="false")
    groups = [n["group"] for n in g["nodes"]]
    assert groups.count("source") == 4 and groups.count("render") == 2 and groups.count("risk") == 2
    assert "version" not in groups                      # no symbol here, and the toggle is off anyway
    phr = [n for n in g["nodes"] if n["type"] == "Phrase"]
    assert {p["meta"]["phrase"] for p in phr} == {"PH-SPEC-LINE", "PH-PRESSURE-LINE"}
    assert all(p["meta"]["language_neutral"] for p in phr)
    rc = [n for n in g["nodes"] if n["type"] == "RiskControl"]
    assert {r["title"] for r in rc} == {"RC-003", "RC-007"} and all(r["reach"]["labels"] > 0 for r in rc)
    lot = _graph(client, variant=EU_BOX, element="lot", versions="false")
    assert not any(n["dashed"] for n in lot["nodes"])
    erp = next(n for n in lot["nodes"] if n["type"] == "SourceRecord")
    assert erp["meta"]["system"] == "ERP" and erp["meta"]["value"] == "26J0418"


def test_graph_not_printed_element(client):
    g = _graph(client, variant=EU_BOX, element="language_coverage")
    f = g["nodes"][0]
    assert f["meta"]["printed"] is False and f["meta"]["bbox_pct"] is None
    assert any(n["type"] == "Clause" for n in g["nodes"])


def test_graph_fallbacks_for_deep_links(client):
    us = _graph(client, variant="MTC-PB-3015_US_BOX", element="authorised_rep")   # US labels have no EU rep
    assert us["variant"] == "MTC-PB-3015_US_BOX" and us["element"] == "device_name"
    assert "authorised_rep" in us["notice"]
    bad = _graph(client, variant="NOT-A-VARIANT", element="lot")
    assert bad["variant"] == EU_BOX and bad["element"] == "lot" and "NOT-A-VARIANT" in bad["notice"]
    jp = _graph(client, variant="MTC-PB-3015_JP_BOX")                              # no element: default / first
    assert jp["element"] == "device_name" and jp["notice"] is None


def test_bom(client):
    b = client.get("/api/knowledge-graph/bom", params={"variant": EU_BOX}).json()
    assert b["version"] == "v1" and len(b["elements"]) == 33
    f = b["facts"]
    assert f["trace_coverage"] == {"printed": 32, "traced": 32}
    assert f["symbol_pack"] == "ISO15223-1:2021" and f["rule_packs"]["EU-MDR"] == "1.2.1"
    assert len(f["spec_sha256"]) == 64 and f["versions"] == ["v1"]
    el = {e["element_id"]: e for e in b["elements"]}
    rep = el["authorised_rep"]
    assert rep["symbol"]["glyph_label"] == "EC REP" and rep["clauses"][0]["ref"] == "MDR Annex I 23.2(d)"
    assert rep["sources"][0]["system"] == "MDM" and rep["bbox_pct"]["y"] > 80
    assert el["language_coverage"]["printed"] is False and el["language_coverage"]["bbox_pct"] is None
    assert el["device_size"]["phrases"][0]["id"] == "PH-SPEC-LINE" and el["device_size"]["risk_controls"] == ["RC-003", "RC-007"]
    na = b["not_applicable"]
    assert len(na) == 18 and all(x["ref"] and x["justification"] for x in na)
    us = client.get("/api/knowledge-graph/bom", params={"variant": "MTC-PB-3015_US_SHIPPER"}).json()
    assert us["not_applicable"] == [] and us["facts"]["market"] == "US"
    assert client.get("/api/knowledge-graph/bom", params={"variant": "NOPE"}).status_code == 404


def test_node(client):
    c = client.get("/api/knowledge-graph/node", params={"id": "Clause:EU-MDR-23.2d"}).json()
    assert c["type"] == "Clause" and c["reach"]["labels"] == 15 and c["degree"]["out"] > 15
    rp = client.get("/api/knowledge-graph/node", params={"id": "RulePack:EU-MDR@1.2.1"}).json()
    assert rp["reach"]["clauses"] > 10 and rp["reach"]["by_market"]["US"] == 0
    el = client.get("/api/knowledge-graph/node", params={"id": f"Element:{EU_BOX}/v1/lot"}).json()
    assert el["meta"]["bbox_pct"]["x"] > 60 and el["reach"] is None
    lv = client.get("/api/knowledge-graph/node", params={"id": f"LabelVariant:{EU_BOX}"}).json()
    assert lv["reach"]["elements"] == 33 and lv["meta"]["market_name"] == "European Union"
    assert client.get("/api/knowledge-graph/node", params={"id": "Nope:x"}).status_code == 404


def test_after_change_c1_job_end_to_end(client, wait):
    """Every state must read correctly: implement change C1 (EU REP symbol) as the Studio does (child-process
    job), then the EU box label is v2, renders EU REP, shows EC REP as the other version and flags that the
    latest e-signatures are for v1. Always restores the baseline for the other test files."""
    from api import jobs
    from labeltwin import state
    try:
        state.approve_change_order("CO-0001", "RA reviewer (simulated)", origin="RW-001")
        job = jobs.start_cli("implement-change", "C1", label="Implement C1 (test)", timeout=420)
        assert job["status"] == "running"
        done = wait(client, job)
        assert done["status"] == "done", done
        assert any(p["event"] == "compile" for p in done["progress"])
        g = _graph(client, variant=EU_BOX, element="authorised_rep")
        assert g["version"] == "v2"
        ids = {n["id"]: n for n in g["nodes"]}
        new = ids["Symbol:ISO15223-1:2021+A1:2025/5.1.2"]
        assert new["group"] == "render" and not new["dashed"] and new["reach"]["labels"] == 15
        old = ids["Symbol:ISO15223-1:2021/5.1.2"]
        assert old["dashed"] and old["group"] == "version" and old["reach"]["labels"] == 0
        appr = [n for n in g["nodes"] if n["type"] == "Approval"]
        assert appr and all(a["meta"]["signed_version"] == "v1" and a["meta"]["matches_version"] is False for a in appr)
        assert g["approvals"]["current_signed"] is False
        b = client.get("/api/knowledge-graph/bom", params={"variant": EU_BOX}).json()
        assert b["version"] == "v2" and b["facts"]["versions"] == ["v1", "v2"]
        assert b["facts"]["symbol_pack"].endswith("A1:2025")
        assert _graph(client, variant="MTC-PB-3015_US_BOX")["version"] == "v1"      # US labels untouched
    finally:
        r = client.post("/api/system/reset")
        assert r.status_code == 200, r.text
        assert wait(client, r.json())["status"] == "done"
    assert _graph(client)["version"] == "v1"
