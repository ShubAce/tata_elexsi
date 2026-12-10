"""Page 5 - Label Inspector: upload any label artwork (PDF with text layer or PNG) or pick a portfolio label;
the BLIND Verify agent checks it against master data and the active rule packs and shows every finding with
its clause reference, the annotated proof and the risk score. Uploaded inspections are logged in the ledger.
A PNG without text layer (no OCR engine installed) is verified on pixels and barcodes only: text-dependent
checks are reported NOT CHECKED, the regulatory status is INCONCLUSIVE, and the verdict is INCONCLUSIVE unless a
pixel/barcode check already fails (the page never says "no regulatory non-compliance" while checks did not run).
Findings are grouped into problem areas: one artwork error often breaks several clauses."""
from __future__ import annotations

import hashlib

import streamlit as st

from cockpit import data, ui, views
from labeltwin import config as C
from labeltwin import ledger, masterdata, verify

DEMO = C.DATA / "demo_uploads" / "EU_BOX_MTC-PB-3015_defective_DEMO.pdf"


def cfg_sig() -> str:
    """Signature of the active configuration only (rule packs, symbol packs, master-data overlays)."""
    return "|".join(data.file_sig(p) for p in sorted(C.STATE_DIR.glob("*"))) if C.STATE_DIR.exists() else "-"


@st.cache_data(show_spinner=False, max_entries=24)
def inspect(sha: str, pdf: bytes | None, png: bytes | None, hint: str | None, lot: str | None, sig: str) -> dict:
    out = C.OUT / "inspector" / f"{sha[:16]}_{hint or 'auto'}_annotated.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    rep = verify.verify_bytes(pdf, png, variant_hint=hint, batch_hint=lot, annotate_to=out)
    return {"report": rep, "annotated": str(out)}


def _clear_demo() -> None:
    """Choosing a portfolio label or changing the upload ends the demo-file selection."""
    st.session_state.pop("insp_demo", None)


ui.banner("Label Inspector", "Upload any label artwork: the blind Verify agent checks the file itself against master "
          "data and the active rule packs and points to the clause behind every finding.")
sig = data.state_sig()
rows = data.portfolio(sig)
vids = [r["variant_id"] for r in rows if r["latest"]]

left, right = st.columns([3, 9], gap="medium")
with left:
    ui.section("Artwork", "PDF or PNG")
    up = st.file_uploader("Upload label artwork (PDF or PNG)", type=["pdf", "png"], key="insp_upload",
                          on_change=_clear_demo)
    if st.button("Use the demo file", use_container_width=True, key="insp_demo_btn",
                 help=f"data/demo_uploads/{DEMO.name} - a deliberately defective EU box label (synthetic)"):
        st.session_state["insp_demo"] = True
    with st.expander("Print job ticket (optional)", expanded=False):
        hint = st.selectbox("Variant", ["auto-identify from the label"] + vids, key="insp_hint")
        lot = st.text_input("ERP lot", value="", key="insp_lot", placeholder="auto: lot printed on the label")
    hint = None if hint.startswith("auto") else hint
    lot = lot.strip() or None
    ui.section("Or a released portfolio label")
    pv = st.selectbox("Portfolio label", vids, index=vids.index("MTC-PB-3015_EU_BOX") if "MTC-PB-3015_EU_BOX" in vids else 0,
                      key="insp_portfolio", label_visibility="collapsed", on_change=_clear_demo)

if st.session_state.get("insp_demo"):
    name, raw = DEMO.name, DEMO.read_bytes()
    pdf, png, source = raw, None, f"demo file data/demo_uploads/{DEMO.name}"
elif up is not None:
    name, raw = up.name, up.getvalue()
    pdf, png = (raw, None) if name.lower().endswith(".pdf") else (None, raw)
    source = f"uploaded file {name}"
else:
    r = next(x for x in rows if x["variant_id"] == pv)
    with open(r["pdf"], "rb") as fh:
        pdf = fh.read()
    with open(r["png"], "rb") as fh:
        png = fh.read()
    name, raw = f"{pv} {r['latest']}", pdf + png
    hint = hint or pv
    lot = lot or masterdata.load().skus[pv.split("_")[0]].lot
    source = f"portfolio label {pv} {r['latest']} (job ticket: variant + current ERP lot)"

sha = hashlib.sha256(raw).hexdigest()
with st.spinner("Verify agent is reading the artwork ..."):
    try:
        out = inspect(sha, pdf, png, hint, lot, cfg_sig())
    except ValueError as exc:
        out = None
        ui.note(f"Cannot verify this file: {exc}", "fail")
if out is None:
    ui.footer()
    st.stop()
rep = out["report"]
logged = st.session_state.setdefault("insp_logged", set())
if not source.startswith("portfolio") and sha not in logged:
    ledger.append("verify", {"variant_id": rep["variant_id"], "version": "uploaded artwork", "artifact": source,
                             "verdict": rep["verdict"], "risk_score": rep["risk_score"],
                             "report_sha256": C.sha256_obj(rep), "failed_checks": [f["id"] for f in views.failed(rep)]},
                  actor={"type": "agent", "id": "Verify agent (blind)"})
    logged.add(sha)

TEXT_FROM = {"pdf": "PDF text layer", "ocr": "OCR (lower confidence)",
             "none": "none - raster without text layer, no OCR engine"}
with left:
    a = rep["artifact"]
    if source.startswith(("uploaded file", "demo file")):
        nm = name if len(name) <= 30 else name[:16] + "…" + name[-12:]
        src_short = ("upload: " if source.startswith("uploaded") else "demo file: ") + nm
    else:
        src_short = source if len(source) <= 70 else source[:44] + "…" + source[-22:]
    ui.show(ui.card(ui.kv([("Source", src_short), ("Text from", TEXT_FROM.get(a["text_source"], a["text_source"])),
                           ("Raster", f'{a["dpi"]:.0f} dpi' + (" (from the PDF)" if "raster rendered from PDF" in a["notes"] else "")),
                           ("sha256", sha[:16] + "…"), ("Verification time", f'{rep["timing_ms"]["total"]:.0f} ms')]),
                    title="Artifact"))
with right:
    if rep.get("inconclusive_reason") or a["text_source"] == "none":
        ui.note("Raster upload without a text layer and no OCR engine: only pixel, symbol and barcode checks ran - "
                "text-dependent checks are NOT CHECKED (not failed). Upload the PDF for the complete verification.", "warn")
    views.verdict_strip(rep)
    ic, fc = st.columns([7, 5], gap="medium")
    with ic:
        img = data.image_bytes(out["annotated"])
        if img:
            st.image(img, use_column_width=True, caption="Annotated proof: green = evidence found, red = failed check "
                                                         "(numbers match the findings list)")
    with fc:
        n_fail = len(views.failed(rep))
        areas = views.problem_areas(rep)
        ui.section(f"Findings: {n_fail}" + (f" in {len(areas)} problem area{'s' if len(areas) != 1 else ''}"
                                            if n_fail else ""),
                   ("one artwork error can break several clauses - areas: "
                    + " | ".join(" · ".join(str(n) for n in a) for a in areas)) if n_fail > len(areas) else
                   "clause, severity, basis, evidence")
        ui.show(views.findings_html(rep))

ui.section("All checks with clause references", f"{len(rep['checks'])} results: every applicable clause of the active "
           "rule packs, N/A clauses with their written justification")
STATUS_TONE = {"PASS": "pass", "FAIL": "fail", "WARN": "warn", "NA": "neutral", "NC": "neutral"}
STATUS_TEXT = {"NA": "N/A", "NC": "NOT CHECKED"}
checks = []
for c in views.checks_df(rep).to_dict("records"):
    checks.append({"Status": ui.pill(STATUS_TEXT.get(c["Status"], c["Status"]), STATUS_TONE.get(c["Status"], "neutral")),
                   "Clause": f'{ui.esc(c["Clause"])}<span class="sub">{ui.esc(c["Pack"])}</span>',
                   "Requirement": f'<span title="{ui.esc(c["Requirement"])}">{ui.esc(ui.trunc(c["Requirement"], 90))}</span>',
                   "Severity / basis": f'{ui.esc(c["Severity"])}<span class="sub">{ui.esc(c["Basis"])}</span>',
                   "Result / evidence": ui.esc(c["Result / evidence"])})
ui.show(ui.table(checks, raw=("Status", "Clause", "Requirement", "Severity / basis", "Result / evidence"), max_height=420,
                 widths={"Status": "9%", "Clause": "15%", "Requirement": "25%", "Severity / basis": "12%",
                         "Result / evidence": "39%"}))
e1, e2 = st.columns(2, gap="medium")
with e1:
    ui.section("Decoded barcodes", "zxing-cpp on the 300 dpi raster")
    ui.show(ui.table([{"Symbology": b["kind"].replace("_", " "), "Decoded (GS1 element string)": b["hri"],
                       "Modules": " x ".join(map(str, b["modules"])) if b.get("modules") else ""}
                      for b in rep["barcodes"]]))
with e2:
    ui.section("Symbols recognised on the pixels", "template matching, text masked")
    ui.show(ui.table([{"Symbol": s["glyph"].upper().replace("_", " "), "Match score": f'{s["score"]:.3f}',
                       "Runner-up": (s.get("runner_up") or "").replace("_", " ")} for s in rep["symbols_detected"]],
                     num=("Match score",), max_height=260))
ui.footer("Inspections of uploaded files are recorded in the audit ledger.")
