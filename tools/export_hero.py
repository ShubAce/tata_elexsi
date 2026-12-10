"""Export the hero images for the Round-2 deck to docs/labels/ (synthetic demo data).

Run after change C1 has been implemented (cockpit Reg-Watch page, ``tools/screenshots.py`` or
``python -m labeltwin regwatch --notice RW-001 --approve --implement``):

    python tools/export_hero.py

Copies, straight from the engine output (no re-drawing):
  * EU box label MTC-PB-3015 v1 (ISO 15223-1:2021, EC REP) and v2 (Amd 1:2025, EU REP) - PNG 300 dpi + vector PDF
  * the automatic v1 -> v2 redline of that label (change C1), with the magnified before/after inset
  * the US unit label and the JP box label (released baseline v1) - PNG + PDF
and writes:
  * the annotated blind verification of the deliberately defective demo upload (data/demo_uploads/), PDF and
    raster (PNG without text layer: regulatory content INCONCLUSIVE, CE without NB number found on the pixels).
    The verification uses a FIXED configuration - the released rule packs, master data without demo overlays and
    the EU symbol pack after C1 (Amd 1:2025) - the state the narration describes ("baseline + C1"), whatever
    changes the demo session has implemented since;
  * a symbol legend of the ISO 15223-1 symbols printed on the labels (illustrative renderings), for the label slide.
It also copies the four C1-C3 redlines quoted in the deck to docs/redlines/.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from labeltwin import config as C  # noqa: E402
from labeltwin import masterdata, rules, symbols, verify  # noqa: E402

OUT = ROOT / "docs" / "labels"
EU_BOX, US_UNIT, JP_BOX = "MTC-PB-3015_EU_BOX", "MTC-PB-3015_US_UNIT", "MTC-PB-3015_JP_BOX"
DEMO = C.DATA / "demo_uploads" / "EU_BOX_MTC-PB-3015_defective_DEMO"
LEGEND = [("5.2.3", "sterile_eo"), ("5.2.11", "sterile_barrier_single"), ("5.2.6", "do_not_resterilize"),
          ("5.4.2", "do_not_reuse"), ("5.2.8", "package_damaged"), ("5.3.4", "keep_dry"),
          ("5.3.2", "keep_away_from_sunlight"), ("5.4.3", "consult_ifu"), ("5.4.4", "caution"), ("5.7.7", "md"),
          ("5.1.1", "manufacturer"), ("5.1.2", "ec_rep"), ("5.1.2", "eu_rep"), ("5.1.3", "date_of_manufacture"),
          ("5.1.4", "use_by"), ("5.1.5", "lot"), ("5.1.6", "ref"), ("5.7.10", "udi")]


def _copy(src: Path, name: str, done: list[Path]) -> None:
    dst = OUT / name
    shutil.copyfile(src, dst)
    done.append(dst)


def narration_config() -> tuple:
    """Released rule packs, master data without demo overlays, EU symbol pack after change C1."""
    md = masterdata.load({})
    act = json.loads(json.dumps(rules.load_active(state_dir=Path("__no_state__"))))
    act["symbol_pack"]["EU"] = "ISO15223-1:2021+A1:2025"
    return md, act


def _font(name: str, size: int):
    try:
        return ImageFont.truetype(str(C.FONT_DIR / name), size)
    except OSError:
        return ImageFont.load_default()


def symbol_legend(path: Path) -> Path:
    """Legend of the ISO 15223-1 symbols on the labels: glyph, reference, title (2 columns, 300 dpi-ish)."""
    sp = rules.load_symbol_packs()
    titles = {}
    for gid_ref, gid in LEGEND:
        pack = "ISO15223-1:2021+A1:2025" if gid == "eu_rep" else "ISO15223-1:2021"
        titles[gid] = rules.resolve_symbol(sp, pack, gid_ref)["title"] + (" (Amd 1:2025, EU)" if gid == "eu_rep" else
                                                                         " (2021 edition)" if gid == "ec_rep" else "")
    rows = (len(LEGEND) + 1) // 2
    W, rh, gh, pad, top = 2700, 122, 70, 50, 120
    img = Image.new("RGB", (W, top + rows * rh + 90), "white")
    d = ImageDraw.Draw(img)
    d.text((pad, 34), "Symbols on the LabelTwin labels - ISO 15223-1 (illustrative renderings; production uses licensed "
                      "ISO artwork)", fill=(15, 44, 76), font=_font("segoeuib.ttf", 40))
    col_w = (W - 2 * pad) // 2
    ft = _font("segoeuib.ttf", 27)
    for i, (ref, gid) in enumerate(LEGEND):
        c, r = divmod(i, rows)
        x, y = pad + c * col_w, top + r * rh
        g = Image.fromarray(symbols.render(gid, gh)).convert("RGB")
        img.paste(g, (x + (190 - g.width) // 2 if g.width < 190 else x, y + (rh - gh) // 2 - 6))
        d.text((x + 215, y + 10), f"ISO 15223-1 {ref}", fill=(92, 106, 122), font=_font("segoeui.ttf", 25))
        words, lines = titles[gid].split(" "), [""]
        for w_ in words:                                   # wrap the title inside its column (max 2 lines)
            t = (lines[-1] + " " + w_).strip()
            if d.textlength(t, font=ft) <= col_w - 250 or not lines[-1]:
                lines[-1] = t
            else:
                lines.append(w_)
        for k, ln in enumerate(lines[:2]):
            d.text((x + 215, y + 40 + 32 * k), ln, fill=(25, 25, 25), font=ft)
    d.text((pad, top + rows * rh + 30), "Synthetic demo data. 5.2.11 single sterile barrier system: printed on the EU "
                                        "unit pouch (MDR Annex I 23.3, sterile packaging).", fill=(92, 106, 122),
           font=_font("segoeui.ttf", 26))
    img.save(path, optimize=True)
    return path


def main() -> int:
    eu = C.label_dir(EU_BOX)
    red = C.OUT / "changes" / "C1" / "redline" / f"{EU_BOX}.png"
    if not (eu / "v2.png").exists() or not red.exists():
        print("change C1 has not been implemented yet - run the Reg-Watch flow first (see module docstring)")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    done: list[Path] = []
    for ver, tag in (("v1", "EC-REP_ISO15223-1-2021"), ("v2", "EU-REP_ISO15223-1-2021-A1-2025")):
        for ext in ("png", "pdf"):
            _copy(eu / f"{ver}.{ext}", f"01_EU_BOX_MTC-PB-3015_{ver}_{tag}.{ext}", done)
    _copy(red, "02_REDLINE_C1_EU_BOX_MTC-PB-3015_v1_to_v2.png", done)
    for i, vid in ((3, US_UNIT), (4, JP_BOX)):
        ver = "v1"                     # released baseline: present in every demo state -> same file set on re-export
        mk, pk = vid.split("_")[1:]
        for ext in ("png", "pdf"):
            _copy(C.label_dir(vid) / f"{ver}.{ext}", f"0{i}_{mk}_{pk}_MTC-PB-3015_{ver}.{ext}", done)
    reds = ROOT / "docs" / "redlines"                  # the four redlines quoted in the deck, straight from out/changes
    reds.mkdir(parents=True, exist_ok=True)
    for cid, vid, name in (("C1", "MTC-PB-3015_EU_UNIT", "C1_symbol_EC-REP_to_EU-REP_MTC-PB-3015_EU_UNIT.png"),
                           ("C2", "MTC-PB-3015_US_UNIT", "C2_shelf-life_60m_MTC-PB-3015_US_UNIT.png"),
                           ("C3", "MTC-PB-2015_JP_BOX", "C3_RBP-warning-v2_MTC-PB-2015_JP_BOX.png"),
                           ("C3", "MTC-PB-3015_EU_BOX", "C3_RBP-warning-v2_MTC-PB-3015_EU_BOX.png")):
        src = C.OUT / "changes" / cid / "redline" / f"{vid}.png"
        if src.exists():
            shutil.copyfile(src, reds / name)
            done.append(reds / name)
    md, act = narration_config()
    ann = OUT / "05_VERIFY_annotated_defective_EU_BOX_upload.png"
    rep = verify.verify(DEMO.with_suffix(".pdf"), None, annotate_to=ann, active=act, md=md)
    C.write_json(OUT / "05_VERIFY_annotated_defective_EU_BOX_upload_report.json", rep)
    ann_r = OUT / "05b_VERIFY_defective_EU_BOX_raster_without_text.png"
    rep_r = verify.verify(None, DEMO.with_suffix(".png"), annotate_to=ann_r, active=act, md=md)
    done += [ann, OUT / "05_VERIFY_annotated_defective_EU_BOX_upload_report.json", ann_r]
    done.append(symbol_legend(OUT / "06_symbol_legend_ISO15223-1.png"))
    for p in done:
        print(f"  {p.relative_to(ROOT)}  ({p.stat().st_size / 1024:.0f} KB)")
    fails = [r["ref"] for r in rep["checks"] if r["status"] == "fail"]
    print(f"annotated verification (baseline + C1 configuration): {rep['variant_id']} {rep['verdict']} risk "
          f"{rep['risk_score']}, {len(fails)} failed checks; raster: {rep_r['verdict']} - {rep_r['regulatory_status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
