"""Label Inspector: any label artwork (PDF with text layer or PNG), the demo file or a released portfolio label is
checked by the BLIND Verify agent against master data and the active rule packs.

The engine call is exactly the one of ``screens/5_label_inspector.py``: ``artifact.load_bytes`` +
``verify.verify_artifact`` (which is what ``verify.verify_bytes`` runs) with the optional print job ticket (variant
hint, ERP lot) and an annotated proof PNG. The API adds what the browser needs to draw its own review layout:
evidence boxes as fractions of the page, the findings grouped into problem areas (``cockpit.views.problem_areas``),
every check sorted FAIL > NOT CHECKED > WARN > PASS > N/A, decoded barcodes with their GS1 element strings, recognised
symbols and the raster the verifier read.

Inspections of uploaded files and of the demo file are recorded in the audit ledger (one ``verify`` record per file,
job ticket and configuration - as in the Streamlit cockpit); a released portfolio label is checked read-only. A PNG
without a text layer (no OCR engine installed) is verified on pixels and barcodes only: the engine reports the text
checks NOT CHECKED and the regulatory status INCONCLUSIVE, and this API passes that on unchanged.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import io
import json
import math
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from labeltwin import config as C
from labeltwin import ledger, masterdata

from .. import core, jobs
from .audit import tidy

router = APIRouter(prefix="/api/inspector", tags=["inspector"])

DEMO = C.DATA / "demo_uploads" / "EU_BOX_MTC-PB-3015_defective_DEMO.pdf"
MAX_MB = 20
MAX_PAGE_PT = 1200.0                 # about 423 mm per side - larger pages are not labels (and render slowly)
MAX_PIXELS = 40_000_000
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LOT_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,23}$")
UID_RE = re.compile(r"^[0-9a-f]{16}$")
TEXT_FROM = {"pdf": "PDF text layer", "ocr": "OCR (lower confidence)",
             "none": "No text layer (raster only, no OCR engine)"}
SEV_RANK = {"critical": 0, "major": 1, "minor": 2}
STATUS_ORDER = {"fail": 0, "nc": 1, "warn": 2, "pass": 3, "na": 4}
BARCODE_KIND = {"GS1_DATAMATRIX": "GS1 DataMatrix", "GS1_128": "GS1-128", "DATAMATRIX": "DataMatrix (not GS1)",
                "CODE128": "Code 128 (not GS1)", "OTHER": "Other symbology"}
GS1_AI = {"01": "GTIN", "11": "Production date", "17": "Expiration date", "10": "Batch / lot", "21": "Serial number",
          "30": "Count of items", "240": "Additional product id"}

# Problem-area names: the element (requirement evidence) or check behind a finding -> a short name for the review.
# Areas are ordered by this priority when an area mixes topics (the language block explains the clauses with it).
TOPICS: dict[str, str] = {
    "identity": "Artwork identity", "label_control": "Label control number",
    "language_coverage": "Language coverage", "ce_marking": "CE marking", "ce_marking_height": "CE marking",
    "hri_matches": "Barcode text (HRI)", "symbol_date_format": "Date format", "date_format": "Date format",
    "date_consistency": "Dates vs. ERP batch", "authorised_rep": "Authorised representative",
    "symbol_versions": "Symbol version", "udi_carrier": "UDI carrier", "gs1_syntax": "UDI carrier",
    "gtin_check_digit": "UDI carrier", "symbology": "UDI carrier", "x_dimension": "UDI carrier",
    "quiet_zone": "UDI carrier", "udi_pi_completeness": "UDI carrier", "udi_matches_master": "UDI carrier",
    "udi_database_record": "UDI carrier", "udi_symbol": "UDI symbol", "use_by_date": "Use-by date",
    "manufacture_date": "Manufacture date", "lot": "Lot", "manufacturer": "Manufacturer",
    "device_description": "Device description", "warning_rbp": "RBP warning", "device_name": "Device name",
    "device_size": "Device size", "catalogue_number": "Catalogue number", "quantity": "Quantity",
    "approved_text": "Approved copy", "termbase": "Terminology", "text_printed": "Hidden text",
    "min_font": "Type size", "overlap": "Overlapping print", "safe_area": "Safe area",
    "sterile_state": "Sterility", "sterile_barrier": "Sterile barrier", "single_use": "Single use",
    "do_not_resterilize": "Do not resterilize", "package_damaged": "Damaged-package symbol",
    "keep_dry": "Storage symbols", "keep_away_from_sunlight": "Storage symbols", "md_symbol": "MD symbol",
    "ifu_reference": "IFU reference", "caution": "Caution", "rx_only": "Rx only",
}
TOPIC_PRIORITY = list(dict.fromkeys(TOPICS))

_LOCK = threading.Lock()
_CACHE: "OrderedDict[str, dict]" = OrderedDict()      # (input sha, ticket, configuration) -> result view
_LOGGED: dict[tuple[str, str], dict] = {}             # (cache key, ledger source text) -> ledger record info


class InspectBody(BaseModel):
    source: Literal["demo", "upload", "portfolio"]
    upload_id: str | None = None          # source "upload": id returned by POST /uploads
    variant: str | None = None            # source "portfolio": the released label variant
    variant_hint: str | None = None       # print job ticket: variant (None = identify from the label)
    lot: str | None = None                # print job ticket: ERP lot (None = the lot printed on the label)


# ----------------------------------------------------------------------------- helpers
def _dir() -> Path:
    return C.OUT / "inspector"


def _uploads() -> Path:
    return _dir() / "uploads"


def cfg_sig() -> str:
    """Signature of the active configuration only (rule packs, symbol packs, master-data overlays) - as screens/5."""
    return "|".join(core.file_sig(p) for p in sorted(C.STATE_DIR.glob("*"))) if C.STATE_DIR.exists() else "-"


def _clean(o: Any) -> Any:
    """Plain JSON: numpy scalars -> Python, tuples/sets -> lists, NaN/inf -> None, anything else -> str."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [_clean(v) for v in o]
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):          # numpy scalar
        try:
            o = o.item()
        except (TypeError, ValueError):
            pass
    if hasattr(o, "tolist"):                                            # numpy array
        return _clean(o.tolist())
    if isinstance(o, float):
        return round(o, 6) if math.isfinite(o) else None
    if o is None or isinstance(o, (str, int, bool)):
        return o
    return str(o)


def _frac(bb, w: float, h: float) -> list[float] | None:
    """A box (x0, y0, x1, y1) as fractions of the page / raster, clamped to [0, 1]."""
    if not bb or not w or not h:
        return None
    x0, y0, x1, y1 = (float(v) for v in bb)
    return [round(min(1.0, max(0.0, v)), 5) for v in (x0 / w, y0 / h, x1 / w, y1 / h)]


def _display_name(name: str | None) -> str:
    n = re.sub(r"[\x00-\x1f\x7f]", "", Path(str(name or "")).name).strip()
    return (n[:56] + "…" + n[-40:]) if len(n) > 100 else (n or "artwork")


def _gs1(hri: str | None) -> list[dict]:
    """GS1 element string '(01)…(17)…(10)…' -> element list (dates YYMMDD shown as ISO 8601 too)."""
    out = []
    for ai, val in re.findall(r"\((\d{2,4})\)([^()]+)", hri or ""):
        el: dict[str, Any] = {"ai": ai, "name": GS1_AI.get(ai, f"AI {ai}"), "value": val}
        if ai in ("11", "13", "15", "17") and re.fullmatch(r"\d{6}", val):
            el["iso"] = f"20{val[:2]}-{val[2:4]}" + (f"-{val[4:]}" if val[4:] != "00" else "")
        out.append(el)
    return out


@functools.lru_cache(maxsize=1)
def _symbol_meta() -> dict[str, dict]:
    """Glyph id -> engine title + ISO 15223-1 reference (from the symbol library and the versioned symbol packs)."""
    from labeltwin import symbols
    from labeltwin.rules import load_symbol_packs
    refs: dict[str, str] = {}
    for pack in load_symbol_packs()["packs"].values():
        for sid, s in {**(pack.get("symbols") or {}), **(pack.get("overrides") or {})}.items():
            refs.setdefault(s["glyph"], f"ISO 15223-1 {sid}")
    return {gid: {"title": g.title, "ref": refs.get(gid)} for gid, g in symbols.GLYPHS.items()}


@functools.lru_cache(maxsize=4)
def _config(sig: str) -> dict:  # noqa: ARG001 - cache key
    """Active rule packs and symbol pack per market (what the verifier checks against right now)."""
    from labeltwin.rules import RuleEngine, load_active
    eng = RuleEngine(masterdata.load(), load_active())
    return {"rule_packs": {m: {p.pack_id: p.version for p in eng.packs_for_market(m)} for m in C.MARKETS},
            "symbol_packs": {m: eng.symbol_pack(m) for m in C.MARKETS}}


def _topic(r: dict) -> str | None:
    if r.get("kind") == "identity":
        return "identity"
    for e in r.get("evidence") or []:
        if e.get("element") and e.get("status", "fail") != "pass":
            return e["element"]
    return r.get("check")


def _area_name(fs: list[dict]) -> str:
    topics = [f["topic"] for f in fs if f.get("topic")]
    known = sorted((t for t in topics if t in TOPICS), key=TOPIC_PRIORITY.index)
    if known:
        return TOPICS[known[0]]
    first = fs[0]
    return first["ref"] if len(first["ref"]) <= 36 else first["title"][:36].rsplit(" ", 1)[0] + " …"


@functools.lru_cache(maxsize=2)
def _seeded(sig: str) -> list[str]:  # noqa: ARG001 - cache key
    """The artwork errors planted in the demo file - the numbered list of data/demo_uploads/README.md (presenter
    notes: the verifier never reads them). Short form: the clause references in brackets are left out."""
    readme = DEMO.parent / "README.md"
    if not readme.exists():
        return []
    out = []
    for line in readme.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*\d+\.\s+(.+)$", line)
        if m:
            short = re.split(r" \(| - ", m.group(1))[0].strip()
            out.append(short[:1].upper() + short[1:])
    return out


# ----------------------------------------------------------------------------- staging (uploads + demo file)
def _meta_path(uid: str) -> Path:
    return _uploads() / f"{uid}.json"


def _artwork(meta: dict, source: str) -> dict:
    d = _uploads()
    uid, kind = meta["upload_id"], meta["kind"]
    raster = d / (f"{uid}_raster.png" if kind == "pdf" else f"{uid}.png")
    return {"source": source, "upload_id": uid, "name": meta["name"], "kind": kind, "size_bytes": meta["size_bytes"],
            "sha256": meta["sha256"], "pages": meta.get("pages", 1), "raster_url": core.file_url(raster),
            "raster_w": meta["raster_w"], "raster_h": meta["raster_h"], "file_url": core.file_url(d / f"{uid}.{kind}"),
            "page_mm": meta.get("page_mm"), "variant_id": None, "version": None}


def _stage(raw: bytes, name: str) -> dict:
    """Validate an artwork file and store it by content hash with the 300-dpi raster the verifier will read."""
    if not raw:
        raise HTTPException(422, "The file is empty.")
    if len(raw) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MAX_MB} MB — label artwork is usually well under 1 MB.")
    kind = "pdf" if raw[:5] == b"%PDF-" else "png" if raw[:8] == PNG_MAGIC else None
    if kind is None:
        raise HTTPException(415, "Only PDF or PNG label artwork can be inspected.")
    sha = hashlib.sha256(raw).hexdigest()
    uid = sha[:16]
    d = _uploads()
    src, mp = d / f"{uid}.{kind}", _meta_path(uid)
    raster = d / (f"{uid}_raster.png" if kind == "pdf" else f"{uid}.png")
    if src.exists() and mp.exists() and raster.exists():
        return C.read_json(mp)
    meta: dict[str, Any] = {"upload_id": uid, "name": _display_name(name), "kind": kind, "size_bytes": len(raw),
                            "sha256": sha, "uploaded": C.utc_now()}
    d.mkdir(parents=True, exist_ok=True)
    if kind == "pdf":
        import fitz
        try:
            doc = fitz.open(stream=raw, filetype="pdf")
        except Exception as exc:  # noqa: BLE001 - any parser error means: not a readable PDF
            raise HTTPException(422, f"This PDF cannot be read ({type(exc).__name__}).") from None
        try:
            if doc.needs_pass:
                raise HTTPException(422, "This PDF is password-protected.")
            if len(doc) == 0:
                raise HTTPException(422, "This PDF has no pages.")
            page = doc[0]
            w, h = page.rect.width, page.rect.height
            if w > MAX_PAGE_PT or h > MAX_PAGE_PT:
                raise HTTPException(422, f"Page 1 is {w / C.MM:.0f} x {h / C.MM:.0f} mm — too large for a label "
                                         f"(at most {MAX_PAGE_PT / C.MM:.0f} mm per side).")
            pix = page.get_pixmap(dpi=C.RASTER_DPI, colorspace=fitz.csGRAY, alpha=False)   # = the verifier's raster
            pix.save(str(raster))
            meta.update(pages=len(doc), raster_w=pix.width, raster_h=pix.height,
                        page_mm=[round(w / C.MM, 1), round(h / C.MM, 1)])
        finally:
            doc.close()
    else:
        from PIL import Image
        try:
            with Image.open(io.BytesIO(raw)) as im:
                im.verify()
            with Image.open(io.BytesIO(raw)) as im:
                pw, ph = im.size
                dpi = (im.info.get("dpi") or (C.RASTER_DPI,))[0] or C.RASTER_DPI
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"This PNG cannot be read ({type(exc).__name__}).") from None
        if pw * ph > MAX_PIXELS:
            raise HTTPException(422, f"The image is {pw} x {ph} px — too large for a label raster.")
        meta.update(pages=1, raster_w=pw, raster_h=ph,
                    page_mm=[round(pw / float(dpi) * 25.4, 1), round(ph / float(dpi) * 25.4, 1)])
    src.write_bytes(raw)
    C.write_json(mp, meta)
    return meta


def _load_upload(uid: str) -> tuple[dict, bytes]:
    uid = (uid or "").strip().lower()
    if not UID_RE.match(uid):
        raise HTTPException(422, "upload_id must be the 16-character id returned by POST /api/inspector/uploads.")
    mp = _meta_path(uid)
    if not mp.exists():
        raise HTTPException(404, "This upload is no longer available (the demo was reset) — upload the file again.")
    meta = C.read_json(mp)
    src = _uploads() / f"{uid}.{meta['kind']}"
    if not src.exists():
        raise HTTPException(404, "This upload is no longer available (the demo was reset) — upload the file again.")
    return meta, src.read_bytes()


# ----------------------------------------------------------------------------- the report, shaped for the review UI
def _txt(text: Any) -> Any:
    """Engine text as the Inspector shows it: 'Union language(s)' -> 'Union languages', a spaced ' - ' -> ' — ', the
    pack id 'ISO15223-1:2021+A1:2025' -> 'ISO 15223-1:2021+A1:2025' (audit.tidy). Display only: the engine report,
    its sha256 and the ledger record keep the verifier's own words; ids, verdicts and counts are never touched."""
    return tidy(text) if isinstance(text, str) else text


def _basis_short(basis: str) -> str:
    """Short basis tag for the review: 'company standard (legibility ...)' -> 'company standard'; a bare standard
    names its body ('standard (GS1)' -> 'GS1 standard', the GS1-UDI pack default in ``rules.DEFAULT_BASIS``)."""
    m = re.fullmatch(r"standard \(([A-Za-z0-9 ]+)\)", basis.strip())
    return f"{m.group(1)} standard" if m else basis.split(" (")[0]


def _view(rep: dict, art, artwork: dict, ann: Path, source: str) -> dict:
    from cockpit import views
    pw, ph = art.page_w, art.page_h
    gh, gw = art.gray.shape[:2]

    def fpt(bb):
        return _frac(bb, pw, ph)

    def fpx(bb):
        return _frac(bb, gw, gh)

    def ev(e: dict) -> dict:
        return {"element": e.get("element"), "status": e.get("status"), "message": _txt(e.get("message")),
                "box": fpt(e.get("bbox_pt")), "data": e.get("data") or {}}

    fails = views.failed(rep)
    findings = []
    for n, r in enumerate(fails, 1):
        basis = r.get("basis") or "regulation"
        boxes = [fpt(e["bbox_pt"]) for e in r["evidence"] if e.get("bbox_pt") and e.get("status", "fail") != "pass"]
        # "ref" is tidied like checks[].ref ('GS1 General Specifications — human readable …', with an em dash): the
        # review's clause chips show it in full, or shortened by its wording with either dash (shortRef in
        # web/components/inspector/format.ts); a clause letter such as 'MDR Annex I 23.2(s)' is kept
        findings.append({"n": n, "id": r["id"], "ref": _txt(r["ref"]), "pack": r.get("pack"),
                         "title": _txt(r.get("title")),
                         "kind": r.get("kind"), "check": r.get("check"), "basis": _txt(basis),
                         "basis_short": _basis_short(basis), "policy": basis.startswith("company policy"),
                         "severity": r.get("severity"), "message": _txt(r.get("message")), "topic": _topic(r),
                         "boxes": [b for b in boxes if b][:6], "evidence": [ev(e) for e in r["evidence"]]})
    areas = []
    for grp in views.problem_areas(rep):
        fs = [findings[n - 1] for n in grp]
        bxs = [b for f in fs for b in f["boxes"]]
        union = [min(b[0] for b in bxs), min(b[1] for b in bxs), max(b[2] for b in bxs), max(b[3] for b in bxs)] \
            if bxs else None
        areas.append({"findings": grp, "name": _txt(_area_name(fs)), "box": union,
                      "severity": min((f["severity"] for f in fs), key=lambda s: SEV_RANK.get(s, 9)),
                      "policy_only": all(f["policy"] for f in fs)})
    areas.sort(key=lambda a: (a["policy_only"], SEV_RANK.get(a["severity"], 9), a["findings"][0]))
    for i, a in enumerate(areas):
        a["id"], a["letter"] = i, chr(65 + i) if i < 26 else str(i + 1)
        for n in a["findings"]:
            findings[n - 1]["area"] = i

    seen: set[tuple] = set()
    evidence_ok = []
    for r in rep["checks"]:
        for e in r["evidence"]:
            bb = e.get("bbox_pt")
            if bb and e.get("status", r["status"]) == "pass":
                t = tuple(round(float(v), 1) for v in bb)
                if t not in seen:
                    seen.add(t)
                    evidence_ok.append({"box": fpt(bb), "label": e.get("element") or r.get("check") or r["id"],
                                        "check": r["id"]})

    n_of = {f["id"]: f["n"] for f in findings}
    checks = [{"id": r["id"], "ref": _txt(r["ref"]), "pack": r.get("pack"), "title": _txt(r.get("title")),
               "kind": r.get("kind"), "basis": _txt(r.get("basis") or ""), "basis_short": _basis_short(r.get("basis") or ""),
               "severity": r.get("severity"), "status": r["status"], "message": _txt(r.get("message")),
               "n": n_of.get(r["id"]) if r["status"] == "fail" else None,
               "evidence": [ev(e) for e in r["evidence"]]} for r in rep["checks"]]
    checks.sort(key=lambda c: STATUS_ORDER.get(c["status"], 9))          # stable: report order within a status

    sym = _symbol_meta()
    a = rep["artifact"]
    keys = ("variant_id", "identified_by", "market", "pack_level", "sku", "lot", "batch_identified_by",
            "evaluated_on", "verdict", "verdict_note", "inconclusive_reason", "blocking_basis", "regulatory_status",
            "policy_only", "risk_score", "risk_partial", "counts", "mdr_23_2", "mdr_23_3", "active_rule_packs",
            "active_rule_pack_sha256", "active_symbol_pack", "timing_ms", "blind")
    return _clean({
        "source": source,
        "artwork": artwork,
        "report": {k: rep.get(k) for k in keys},
        "report_sha256": C.sha256_obj(rep),
        "artifact": {"text_source": a["text_source"], "text_from": TEXT_FROM.get(a["text_source"], a["text_source"]),
                     "dpi": a["dpi"], "notes": a["notes"], "raster_from_pdf": "raster rendered from PDF" in a["notes"],
                     "pdf_sha256": a.get("pdf_sha256"), "png_sha256": a.get("png_sha256"),
                     "page_mm": [round(pw / C.MM, 1), round(ph / C.MM, 1)], "raster_px": [gw, gh]},
        "images": {"raster_url": artwork.get("raster_url"), "annotated_url": core.file_url(ann)},
        "findings": findings,
        "areas": areas,
        "evidence_ok": evidence_ok,
        "checks": checks,
        "barcodes": [{"kind": b["kind"], "label": BARCODE_KIND.get(b["kind"], b["kind"]), "hri": b.get("hri"),
                      "modules": b.get("modules"), "box": fpx(b.get("bbox_px")), "elements": _gs1(b.get("hri"))}
                     for b in rep["barcodes"]],
        "symbols": [{"glyph": s["glyph"], "title": sym.get(s["glyph"], {}).get("title") or s["glyph"].replace("_", " "),
                     "ref": sym.get(s["glyph"], {}).get("ref"), "score": s["score"], "runner_up": s.get("runner_up"),
                     "runner_up_title": sym.get(s.get("runner_up") or "", {}).get("title"),
                     "family_margin": s.get("family_margin"), "box": fpx(s.get("bbox_px"))}
                    for s in rep["symbols_detected"]],
        "hidden_text": [{"text": h["text"], "reason": _txt(h["reason"]), "box": fpt(h.get("bbox_pt"))}
                        for h in rep.get("hidden_text") or []],
    })


def _files_ok(res: dict) -> bool:
    """A cached result is only reused while its images still exist (a demo reset wipes out/inspector)."""
    return bool(res["images"].get("annotated_url")) and all(
        core.file_url(_url_path(u)) for u in (res["images"]["annotated_url"], res["images"]["raster_url"]) if u)


def _url_path(url: str) -> Path | None:
    m = re.match(r"^/files/(out|proj)/([^?]+)", url or "")
    if not m:
        return None
    return (C.OUT if m.group(1) == "out" else C.ROOT) / m.group(2)


def _recorded(h: str) -> bool:
    return any(r.get("hash") == h for r in core.ledger_records(core.state_sig()))


def _log(key: str, res: dict, source_text: str) -> dict:
    """One ``verify`` ledger record per file + job ticket + configuration (as screens/5 logs an upload once)."""
    with _LOCK:
        prev = _LOGGED.get((key, source_text))
    if prev and _recorded(prev["hash"]):
        return {**prev, "new": False}
    rep = res["report"]
    rec = ledger.append("verify", {"variant_id": rep["variant_id"], "version": "uploaded artwork",
                                   "artifact": source_text, "verdict": rep["verdict"],
                                   "risk_score": rep["risk_score"], "report_sha256": res["report_sha256"],
                                   "failed_checks": [f["id"] for f in res["findings"]]},
                        actor={"type": "agent", "id": "Verify agent (blind)"})
    info = {"seq": rec["seq"], "hash": rec["hash"], "ts": rec["ts"], "event": "verify", "artifact": source_text}
    with _LOCK:
        _LOGGED[(key, source_text)] = info
    return {**info, "new": True}


def _run(key: str, pdf: bytes | None, png: bytes | None, hint: str | None, lot: str | None, artwork: dict,
         source: str, source_text: str, log: bool, cfg: str) -> dict:
    """The job body: blind verification (cached per input + ticket + configuration), then the ledger record."""
    with _LOCK:
        hit = copy.deepcopy(_CACHE.get(key)) if key in _CACHE else None
    if hit is not None and _files_ok(hit):
        res = hit
        res["cached"] = True
    else:
        from labeltwin import artifact as A
        from labeltwin import verify
        from labeltwin.changes import ChangeRefused
        t0 = time.perf_counter()
        art = A.load_bytes(pdf, png)
        sha = artwork["sha256"]
        ann = _dir() / (f"{sha[:16]}_{hint or 'auto'}_{lot or 'auto'}_"
                        f"{hashlib.sha256(cfg.encode()).hexdigest()[:8]}_annotated.png")
        ann.parent.mkdir(parents=True, exist_ok=True)
        try:
            rep = verify.verify_artifact(art, hint, lot, None, None, ann, t0)
        except ValueError as exc:            # the verifier cannot tell which label this is
            raise ChangeRefused(f"Cannot verify this file: {exc}") from None
        res = _view(rep, art, artwork, ann, source)
        res["cached"] = False
        with _LOCK:
            _CACHE[key] = copy.deepcopy(res)
            while len(_CACHE) > 24:
                _CACHE.popitem(last=False)
    res["key"] = key
    res["ticket"] = {"variant_hint": hint, "lot": lot}
    res["ledger"] = _log(key, res, source_text) if log else None
    return res


# ----------------------------------------------------------------------------- routes
@router.get("/sources")
def sources() -> dict:
    """What can be inspected: the demo file, the released portfolio labels, variants for the job ticket, and the
    active configuration the verifier checks against."""
    sig = core.state_sig()
    rows = core.portfolio(sig)
    portfolio = []
    for r in rows:
        if not r.get("latest"):
            continue
        png = C.label_dir(r["variant_id"]) / f"{r['latest']}.png"
        portfolio.append({"variant_id": r["variant_id"], "sku": r["sku"], "market": r["market"], "pack": r["pack"],
                          "latest": r["latest"], "verdict": r.get("verdict"), "risk": r.get("risk"),
                          "thumb_url": core.file_url(png, 240)})
    return {
        "demo": {"name": DEMO.name, "size_bytes": DEMO.stat().st_size if DEMO.exists() else None,
                 "pdf_url": core.file_url(DEMO), "preview_url": core.file_url(DEMO.with_suffix(".png"), 1400),
                 "thumb_url": core.file_url(DEMO.with_suffix(".png"), 640),
                 "description": "Deliberately defective EU box label (synthetic) — artwork returned by an agency",
                 "seeded": _seeded(core.file_sig(DEMO.parent / "README.md"))},
        "portfolio": portfolio,
        "variants": masterdata.load().variants(),
        "config": _config(cfg_sig()),
        "limits": {"max_mb": MAX_MB, "types": ["pdf", "png"]},
    }


@router.post("/uploads")
def upload(file: UploadFile = File(...)) -> dict:
    """Stage one artwork file (PDF with text layer or PNG): validated, stored by content hash, rasterised at
    300 dpi exactly like the verifier reads it. Nothing is verified or logged yet."""
    raw = file.file.read(MAX_MB * 1024 * 1024 + 1)
    return _artwork(_stage(raw, file.filename or "artwork"), "upload")


@router.post("/inspect")
def inspect(body: InspectBody) -> dict:
    """Start the blind verification as a job (usually well under a second; first run in a process ~1-2 s).
    Returns the artwork (raster to show while it runs) and the job; poll /api/jobs/{id} for the result."""
    sig = core.state_sig()
    md = masterdata.load()
    hint = (body.variant_hint or "").strip() or None
    if hint and hint not in set(md.variants()):
        raise HTTPException(422, f"Unknown variant '{hint}' in the job ticket.")
    lot = (body.lot or "").strip().upper() or None
    if lot and not LOT_RE.match(lot):
        raise HTTPException(422, "ERP lot: letters, digits and '-' only (2-24 characters).")

    if body.source == "portfolio":
        vid = (body.variant or "").strip()
        row = next((r for r in core.portfolio(sig) if r["variant_id"] == vid), None)
        if not row or not row.get("latest"):
            raise HTTPException(404, f"No released label '{vid}' in the portfolio.")
        ver = row["latest"]
        d = C.label_dir(vid)
        pdf, png = (d / f"{ver}.pdf").read_bytes(), (d / f"{ver}.png").read_bytes()
        hint = hint or vid
        lot = lot or md.skus[C.split_variant(vid)[0]].lot
        raw = pdf + png
        artwork = {"source": "portfolio", "upload_id": None, "name": f"{vid} {ver}", "kind": "pdf+png",
                   "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "pages": 1,
                   "raster_url": core.file_url(d / f"{ver}.png"), "raster_w": None, "raster_h": None,
                   "file_url": core.file_url(d / f"{ver}.pdf"), "page_mm": None, "variant_id": vid, "version": ver}
        source_text, log = f"portfolio label {vid} {ver} (job ticket: variant + current ERP lot)", False
    else:
        if body.source == "demo":
            if not DEMO.exists():
                raise HTTPException(404, f"Demo file missing: data/demo_uploads/{DEMO.name}")
            raw = DEMO.read_bytes()
            meta = _stage(raw, DEMO.name)
            source_text = f"demo file data/demo_uploads/{DEMO.name}"
        else:
            meta, raw = _load_upload(body.upload_id or "")
            source_text = f"uploaded file {meta['name']}"
        artwork = _artwork(meta, body.source)
        pdf, png = (raw, None) if meta["kind"] == "pdf" else (None, raw)
        log = True

    cfg = cfg_sig()
    key = hashlib.sha256(f"{artwork['sha256']}|{hint}|{lot}|{cfg}".encode()).hexdigest()[:20]
    job = jobs.start_call("inspect", f"Inspect {artwork['name']}",
                          lambda: _run(key, pdf, png, hint, lot, artwork, body.source, source_text, log, cfg),
                          mutating=log)
    return {"artwork": artwork, "job": job}
