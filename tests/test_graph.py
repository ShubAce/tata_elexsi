"""Label Knowledge Graph: provenance ('why does this element exist?') and impact scopes."""
import pytest

from labeltwin import compiler, config as C, graph, rules


@pytest.fixture(scope="module")
def kg(tmp_path_factory, md, baseline_active):
    root = tmp_path_factory.mktemp("boms")
    eng = rules.RuleEngine(md, baseline_active)
    for vid in md.variants():                       # layout only (no rendering) is enough for BOMs
        spec = compiler.build_spec(vid, "v1", md=md, engine=eng)
        bom = compiler.build_bom(spec, compiler.layout_spec(spec), {})
        C.write_json(root / vid / "label_bom.json", {"variant_id": vid, "latest": "v1", "versions": {"v1": bom}})
    return graph.build(md, eng, with_ledger=False, labels_root=root)


def test_typed_nodes_and_semantic_edges(kg):
    st = graph.stats(kg)
    for t in ("SKU", "Market", "PackLevel", "LabelVariant", "Element", "Clause", "Symbol", "Phrase",
              "SourceRecord", "RiskControl"):
        assert st["node_types"].get(t, 0) > 0, t
    for e in ("REQUIRES", "SOURCED_FROM", "RENDERS", "APPEARS_ON", "MITIGATES"):
        assert st["edge_types"].get(e, 0) > 0, e
    assert st["node_types"]["LabelVariant"] == 45


def test_authorised_rep_symbol_change_hits_exactly_the_15_eu_variants(kg):
    res = graph.impacted_by_symbol(kg, "5.1.2")
    assert res["variant_count"] == 15 and res["by_market"] == {"EU": 15}


def test_shelf_life_change_hits_all_45_variants(kg):
    res = graph.impacted_by_source(kg, "shelf_life_months")
    assert res["variant_count"] == 45


def test_warning_phrase_change_scope(kg):
    res = graph.impacted_by_phrase(kg, "PH-WARN-RBP")
    assert res["variant_count"] == 15 and all(v.endswith("_BOX") for v in res["variants"])
    assert res["languages"] == ["de", "en", "es", "fr", "it", "ja"]
    assert graph.impacted_by_phrase(kg, "PH-WARN-RBP", "de")["variant_count"] == 5


def test_why_does_this_element_exist(kg):
    w = graph.why(kg, "Element:MTC-PB-3015_EU_UNIT/v1/authorised_rep")
    assert {"EU-MDR-23.2d"} <= {c["id"] for c in w["clauses"]}
    assert any(s["system"] == "MDM" for s in w["sources"])
    assert any("ISO15223-1:2021/5.1.2" in r["id"] for r in w["renders"])
    lot = graph.why(kg, "Element:MTC-PB-3015_US_BOX/v1/lot")
    assert lot["sources"][0]["value"] == "26J0418" and {r["id"] for r in lot["risk_controls"]} == {"RC-008"}
