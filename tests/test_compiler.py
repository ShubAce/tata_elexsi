"""Compiler: determinism, layout limits, text-layer fidelity and Label-BOM traceability."""
import copy

import fitz
import pytest

from labeltwin import artifact, compiler, config as C, rules
from labeltwin.layout import LayoutError

from conftest import SAMPLE


def test_compiler_is_deterministic(md, baseline_active):
    eng = rules.RuleEngine(md, baseline_active)
    for vid in ("MTC-PB-3015_EU_BOX", "MTC-PB-2015_JP_UNIT"):
        s1 = compiler.build_spec(vid, "v1", md=md, engine=eng)
        s2 = compiler.build_spec(vid, "v1", md=md, engine=eng)
        assert C.sha256_obj(s1) == C.sha256_obj(s2)
        pdf1, png1, _ = compiler.render_spec(s1)
        pdf2, png2, _ = compiler.render_spec(s2)
        assert pdf1 == pdf2, "PDF bytes must be identical for identical input"
        assert png1 == png2, "PNG bytes must be identical for identical input"


def test_sample_layouts_respect_limits(compiled):
    for vid, (spec, pdf, png, lay) in compiled.items():
        assert lay.min_font_pt >= 4.5, vid
        W, H = lay.size_pt
        m = 2.5 * C.MM
        for it in lay.items:                         # everything inside the safe area
            x0, y0, x1, y1 = it.rect
            assert x0 >= m - 0.01 and y0 >= m - 0.01 and x1 <= W - m + 0.01 and y1 <= H - m + 0.01, (vid, it.slot)


def test_overflow_raises_layout_error(md, baseline_active):
    spec = compiler.build_spec("MTC-PB-3015_EU_UNIT", "v1", md=md, engine=rules.RuleEngine(md, baseline_active))
    bad = copy.deepcopy(spec)
    bad["blocks"]["lang_block"]["rows"][0]["lines"] = ["very long untranslatable text " * 12]
    with pytest.raises(LayoutError):
        compiler.layout_spec(bad)


def test_text_layer_matches_layout(compiled):
    for vid, (spec, pdf, png, lay) in compiled.items():
        doc = fitz.open(pdf)
        raw = doc[0].get_text()
        doc.close()
        assert "­" not in raw and "ꞏ" not in raw             # ToUnicode fix applied
        text = artifact.norm(raw)
        for it in lay.items:
            if it.kind == "text":
                assert artifact.norm(it.data["text"]) in text, (vid, it.data["text"])


def test_symbol_letters_are_not_text(compiled):
    spec, pdf, png, lay = compiled["MTC-PB-2515_EU_UNIT"]
    words = {w[4] for w in fitz.open(pdf)[0].get_text("words")}
    assert not ({"LOT", "REF", "EC", "REP", "STERILE", "MD", "UDI"} & words)


def test_label_bom_traceability(compiled, md, baseline_active):
    eng = rules.RuleEngine(md, baseline_active)
    for vid, (spec, pdf, png, lay) in compiled.items():
        bom = compiler.build_bom(spec, lay, {"pdf_sha256": C.sha256_file(pdf)})
        req = eng.requirements(vid)
        printed_types = {e["type"] for e in bom["elements"]}
        for etype in req.elements:
            assert etype in printed_types, (vid, etype)
        assert bom["trace_coverage"]["printed_elements"] == bom["trace_coverage"]["traced_to_source_and_requirement"]
        for e in bom["elements"]:
            assert e["sources"], (vid, e["element_id"])
            assert len(e["content_hash"]) == 64


def test_eu_labels_use_active_symbol_pack(md, baseline_active):
    eng = rules.RuleEngine(md, baseline_active)
    v1 = compiler.build_spec("MTC-PB-3015_EU_UNIT", "v1", md=md, engine=eng)
    v2 = compiler.build_spec("MTC-PB-3015_EU_UNIT", "v2", symbol_pack="ISO15223-1:2021+A1:2025", md=md, engine=eng)
    assert v1["blocks"]["authorised_rep"]["glyph"] == "ec_rep"
    assert v2["blocks"]["authorised_rep"]["glyph"] == "eu_rep"
    assert v2["elements"]["authorised_rep"]["symbol"]["defined_in"] == "ISO15223-1:2021+A1:2025"
    assert v2["elements"]["lot"]["symbol"]["defined_in"] == "ISO15223-1:2021"       # inherited from the base pack


def test_all_variants_enumerated(md):
    vs = md.variants()
    assert len(vs) == 45 and len(set(vs)) == 45
    assert set(SAMPLE) <= set(vs)
