"""Released-record integrity: the label files on disk must be the files that were e-signed.

Every ``approved`` ledger record of label versions carries the sha256 of each signed PDF
(``artifact_sha256``) and the version per variant (``version`` or ``versions``). :func:`verify_artifacts`
recomputes the sha256 of ``out/labels/<variant>/<version>.pdf`` and of the version's Label-BOM entry and
reports every difference - e.g. a released version overwritten by a later compile. Approvals of print
proofs (C2: the signed hash is the verify report of the proof, not a label file) are not label versions
and are skipped with a count.
"""
from __future__ import annotations

from pathlib import Path

from . import config as C
from . import ledger


def signed_versions(records: list[dict]) -> list[dict]:
    """(variant, version, signed sha256, record seq) of every e-signed label version."""
    out = []
    for r in records:
        p = r.get("payload", {})
        if r.get("event") != "approved" or not p.get("artifact_sha256"):
            continue
        if p.get("artifact_kind", "label PDF") != "label PDF":
            continue
        per = p.get("versions") or {}
        for vid, sha in p["artifact_sha256"].items():
            ver = per.get(vid) or (p.get("version") if str(p.get("version", "")).startswith("v") else None)
            if ver:
                out.append({"variant_id": vid, "version": ver, "sha256": sha, "seq": r.get("seq"),
                            "signed_by": (r.get("actor", {}).get("signature") or {}).get("signed_by")})
    return out


def verify_artifacts(records: list[dict] | None = None, labels_root: Path | None = None) -> dict:
    """Compare every e-signed label version with the PDF on disk and its Label-BOM entry."""
    records = ledger.read() if records is None else records
    root = labels_root or C.LABELS_OUT
    problems, checked, seen = [], 0, set()
    for s in signed_versions(records):
        key = (s["variant_id"], s["version"], s["sha256"])
        if key in seen:
            continue
        seen.add(key)
        checked += 1
        pdf = root / s["variant_id"] / f"{s['version']}.pdf"
        if not pdf.exists():
            problems.append({**s, "issue": f"{s['variant_id']} {s['version']}: signed PDF missing on disk"})
            continue
        disk = C.sha256_file(pdf)
        if disk != s["sha256"]:
            problems.append({**s, "issue": f"{s['variant_id']} {s['version']}: PDF on disk differs from the version "
                                           f"e-signed in ledger record #{s['seq']} (overwritten after release)"})
            continue
        bom_p = root / s["variant_id"] / "label_bom.json"
        bom = C.read_json(bom_p).get("versions", {}).get(s["version"]) if bom_p.exists() else None
        if not bom or bom.get("artifacts", {}).get("pdf_sha256") != s["sha256"]:
            problems.append({**s, "issue": f"{s['variant_id']} {s['version']}: Label-BOM entry does not match the "
                                           f"signed PDF (record #{s['seq']})"})
    skipped = sum(1 for r in records if r.get("event") == "approved"
                  and r.get("payload", {}).get("artifact_kind", "label PDF") != "label PDF")
    return {"ok": not problems, "checked": checked, "problems": problems, "skipped_print_proof_approvals": skipped}
