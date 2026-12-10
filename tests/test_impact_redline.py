"""Impact agent (graph traversal + actions) and the automatic redline."""
import copy
import json

from labeltwin import changes, compiler, impact, redline, rules


def _cr(cid):
    return changes.change_request_for(cid)


def test_c1_symbol_change_hits_exactly_the_15_eu_variants(bom_graph, md):
    imp = impact.assess(_cr("C1"), G=bom_graph, md=md)
    assert imp["variant_count"] == 15 and imp["by_market"] == {"EU": 15}
    assert imp["element_types"] == {"authorised_rep": 15}
    acts = {a["id"]: a for a in imp["actions"]}
    assert acts["recompile"]["required"] and acts["reverify"]["required"] and acts["approval"]["required"]
    assert not acts["udi_db"]["required"]
    # use-up disposition: nothing is obsolete, nothing must be reprinted now, no scrap value
    assert not acts["reprint"]["required"] and "no scrap" in acts["reprint"]["detail"]
    assert "obsolete" not in acts["reprint"]["detail"]
    st = imp["stock"]
    assert st["labels_on_hand"] > 0 and st["status"] == "use-up" and st["use_up_until"] == "2031-06-16"      # corrigendum: withdrawn from 2031-06-17
    assert st["scrap_value_usd"] == 0.0


def test_c2_shelf_life_is_variable_data_only(bom_graph, md):
    imp = impact.assess(_cr("C2"), G=bom_graph, md=md)
    assert imp["variant_count"] == 45
    assert imp["variable_data_only"] and not imp["artwork_change"] and not imp["udi_di_change"]
    assert set(imp["element_types"]) == {"use_by_date", "udi_carrier"}
    acts = {a["id"]: a for a in imp["actions"]}
    assert "recompile" not in acts and acts["regenerate_variable_data"]["required"]
    assert not acts["reprint"]["required"] and imp["stock"]["labels_on_hand"] == 0


def test_c3_phrase_change_hits_box_labels_in_six_languages(bom_graph, md):
    imp = impact.assess(_cr("C3"), G=bom_graph, md=md)
    assert imp["variant_count"] == 15 and imp["by_pack_level"] == {"BOX": 15}
    assert imp["languages"] == ["de", "en", "es", "fr", "it", "ja"]
    acts = {a["id"]: a for a in imp["actions"]}
    assert acts["translation"]["required"]
    assert acts["reprint"]["required"] and "to scrap" in acts["reprint"]["detail"]          # CO-0003: scrap
    assert imp["stock"]["status"] == "scrap" and imp["stock"]["scrap_value_usd"] == imp["stock"]["value_usd"] > 0


def test_quantity_change_needs_new_udi_di(bom_graph, md):
    cr = {"change_id": "X", "type": "master_data_change", "detail": {"system": "ERP", "field": "boxes_per_shipper",
                                                                      "skus": "ALL", "from": 10, "to": 12}}
    imp = impact.assess(cr, G=bom_graph, md=md)
    assert imp["udi_di_change"] and imp["artwork_change"]


def test_change_orders_gate_implementation():
    cr = _cr("C2")
    cr["detail"]["to"] = 72
    for bad, why in ((dict(_cr("C2"), change_order=None), "no change order"),
                     (dict(_cr("C2"), change_order="CO-0004"), "IN REVIEW"),
                     (cr, "does not match")):
        try:
            changes.check_change_order(bad)
            raise AssertionError("should be refused")
        except changes.ChangeRefused as exc:
            assert why in str(exc)


def test_redline_finds_symbol_and_revision_only(tmp_path, md, baseline_active):
    vid = "MTC-PB-2515_EU_UNIT"
    a = compiler.build_spec(vid, "v1", md=md, engine=rules.RuleEngine(md, baseline_active))
    act = json.loads(json.dumps(baseline_active))
    act["symbol_pack"]["EU"] = "ISO15223-1:2021+A1:2025"
    b = compiler.build_spec(vid, "v2", md=md, engine=rules.RuleEngine(md, act))
    for tag, s in (("a", a), ("b", b), ("c", copy.deepcopy(a))):
        pdf, png, _ = compiler.render_spec(s)
        (tmp_path / f"{tag}.pdf").write_bytes(pdf)
        (tmp_path / f"{tag}.png").write_bytes(png)
    res = redline.compare(tmp_path / "a.pdf", tmp_path / "a.png", tmp_path / "b.pdf", tmp_path / "b.png",
                          out_png=tmp_path / "r.png")
    kinds = sorted(k for ch in res["changes"] for k in ch["kinds"])
    assert kinds == ["revision", "symbol"]
    sym = next(i for ch in res["changes"] for i in ch["items"] if i["kind"] == "symbol")
    assert (sym["before"], sym["after"]) == ("EC REP", "EU REP")
    assert (tmp_path / "r.png").stat().st_size > 10_000
    same = redline.compare(tmp_path / "a.pdf", tmp_path / "a.png", tmp_path / "c.pdf", tmp_path / "c.png")
    assert same["changes"] == [] and same["changed_pixels_pct"] == 0.0


def test_awaiting_release_names_versions_gate_3_has_not_signed(monkeypatch):
    """A redline labels the previous version by its real state: 'awaiting release' when an earlier change made it and
    RA + QA have not released it yet; a released change's versions and the baseline v1 read 'released'."""
    from labeltwin import state
    recs = {"C1": {"status": "implemented — awaiting release (RA + QA e-signatures)",
                   "result": {"versions": {"MTC-PB-3015_EU_BOX": ["v1", "v2"], "MTC-PB-3015_EU_UNIT": ["v1", "v2"]}}},
            "C2": {"status": "implemented — awaiting release (RA + QA e-signatures)", "result": {"rows": []}},
            "C3": {"status": "approved and released (simulated e-signatures)",
                   "result": {"versions": {"MTC-PB-3015_US_BOX": ["v1", "v2"]}}}}
    monkeypatch.setattr(state, "changes", lambda: recs)
    assert changes.awaiting_release() == {"MTC-PB-3015_EU_BOX": {"v2"}, "MTC-PB-3015_EU_UNIT": {"v2"}}
    monkeypatch.setattr(state, "changes", lambda: {})
    assert changes.awaiting_release() == {}
