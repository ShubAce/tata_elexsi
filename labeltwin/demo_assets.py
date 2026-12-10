"""Demo assets for the cockpit: a deliberately DEFECTIVE EU label for the "upload a label" check.

The artwork is compiled for MTC-PB-3015 EU box (current lot) and then edited the way a human
artwork error would look. The list of seeded defects is written to ``data/demo_uploads/README.md``
for the presenter only - the verifier never reads it (it sees only the uploaded PDF/PNG).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import config as C
from . import masterdata, udi
from .compiler import build_spec, render_spec
from .rules import RuleEngine, load_active

UPLOADS = C.DATA / "demo_uploads"
VID = "MTC-PB-3015_EU_BOX"


def make_defective_eu_label() -> dict:
    md = masterdata.load({})
    eng = RuleEngine(md, load_active(state_dir=Path("__no_state__")))
    spec = build_spec(VID, "v1", md=md, engine=eng)
    b = spec["blocks"]
    seeded = []
    b["lang_block"]["rows"] = [r for r in b["lang_block"]["rows"] if r["lang"] != "it"]
    seeded.append("Italian language block missing (MDR Art. 10(11) language coverage, LS-001 4.1; the RBP warning of "
                  "risk control RC-003 is missing in Italian)")
    lot = b["udi_carrier"]["gs1"][-1][1]
    wrong = lot[:-2] + lot[-1] + lot[-2]
    b["udi_carrier"]["hri_lines"][-1] = f"(10){wrong}"
    seeded.append(f"HRI shows lot {wrong} but the DataMatrix encodes {lot} (GS1 HRI rule)")
    d = dt.date.fromisoformat(b["use_by_date"]["value"])
    b["use_by_date"]["value"] = d.strftime("%d.%m.%Y")
    seeded.append(f"use-by date printed {b['use_by_date']['value']} instead of {d.isoformat()} - the value is right and "
                  "year and month are unambiguous (MDR 23.2(i) passes), the FORMAT is wrong: EN ISO 15223-1:2021 5.1.4 "
                  "(ISO 8601 next to the symbol) and LS-001 5.1")
    b["ce_marking"]["nb"] = ""
    seeded.append("CE marking without the notified-body number (MDR Art. 20(5))")
    pdf, png, _ = render_spec(spec)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    base = UPLOADS / "EU_BOX_MTC-PB-3015_defective_DEMO"
    base.with_suffix(".pdf").write_bytes(pdf)
    base.with_suffix(".png").write_bytes(png)
    note = (f"# Demo upload - deliberately defective EU label (SYNTHETIC)\n\n"
            f"`{base.name}.pdf` / `.png`: artwork for {VID} (lot {lot}, symbol pack ISO 15223-1:2021, i.e. EC REP),\n"
            "edited to contain these seeded artwork errors (presenter notes - the verifier never reads this file):\n\n"
            + "".join(f"{i}. {s_}\n" for i, s_ in enumerate(seeded, 1)) +
            "\nThe four errors show up as about ten clause findings, grouped by the Label Inspector into four problem "
            "areas\n(language block, date field, HRI, CE marking): one artwork error can break several clauses.\n\n"
            "State-dependent extra findings (correct behaviour): after change C1 (EU REP adopted) the inspector also\n"
            "reports EC REP as a company-policy deviation (EC REP keeps the presumption of conformity until 2031-06-16;\n"
            "the reference of EN ISO 15223-1:2021 is withdrawn from 2031-06-17) - not as a regulatory non-compliance;\n"
            "after change C3 (RBP warning v2 approved) it reports the v1 warning text as no longer matching the approved\n"
            "phrase library (LS-001 6.3, risk control RC-003).\n\n"
            "The `.png` is the same artwork as a raster WITHOUT a text layer. With no OCR engine installed the\n"
            "inspector runs only the pixel, symbol and barcode checks (incl. 'nothing printed right of the CE marking')\n"
            "and reports every text check as NOT CHECKED: the regulatory status is INCONCLUSIVE for the text content,\n"
            "the verdict FAIL comes from the pixel finding (CE marking without notified-body number). It never says\n"
            "'no regulatory non-compliance found' while checks were not run. Use the PDF for the full demo.\n\n"
            f"Encoded UDI: {udi.to_hri([tuple(e) for e in b['udi_carrier']['gs1']])}\n")
    (UPLOADS / "README.md").write_text(note, encoding="utf-8")
    return {"pdf": str(base.with_suffix(".pdf")), "png": str(base.with_suffix(".png")), "seeded": seeded}
