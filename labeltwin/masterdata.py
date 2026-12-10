"""Master data access: ERP, PLM, RIM, MDM organisations, QMS risk controls, phrases, termbase.

All values are synthetic. Each value handed to the compiler carries a *source record id*
(``SYSTEM:file#record/field``) so that every label element can be traced back to it.
Runtime master-data changes (e.g. an approved shelf-life change with an effectivity date) are
applied as overlays from ``out/state/masterdata_overrides.yaml`` and never modify the source files.
Batch records (``erp_batches.csv``) hold several lots per SKU; a label print is always compiled and
verified for one batch (the print job / work order names the lot).
"""
from __future__ import annotations

import calendar
import csv
import datetime as dt
import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import config as C


def add_months(d: dt.date, months: int) -> dt.date:
    """Add calendar months; clamps to the last day of the target month."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return dt.date(year, month, day)


def src_id(system: str, file: str, record: str, fld: str) -> str:
    """Canonical SourceRecord id, e.g. ``ERP:erp_master.csv#MTC-PB-3015/lot``."""
    return f"{system}:{file}#{record}/{fld}"


@dataclass
class SkuRecord:
    """One ERP material/batch record (per SKU, current production lot)."""
    sku: str
    ref: str
    description: str
    diameter_mm: str
    length_mm: str
    gtin: dict[str, str]
    units_per_box: int
    boxes_per_shipper: int
    lot: str
    mfg_date: dt.date
    shelf_life_months: int
    expiry_csv: dt.date
    status: str
    data_quality: list[str] = field(default_factory=list)
    batch_file: str = "erp_master.csv"       # where the lot / dates of this record come from
    shelf_life_basis: str = "material master"

    @property
    def expiry_date(self) -> dt.date:
        """Expiry = manufacture date + shelf life valid on the manufacture date (the ERP rule)."""
        return add_months(self.mfg_date, self.shelf_life_months)

    def src(self, fld: str) -> str:
        if self.batch_file != "erp_master.csv" and fld in BATCH_FIELDS:
            return src_id("ERP", self.batch_file, self.lot, fld)
        return src_id("ERP", "erp_master.csv", self.sku, fld)


BATCH_FIELDS = {"lot", "mfg_date", "expiry_date"}
ALTERED = "altered after approval - re-approval required"     # text differs from the e-signed text


class PhraseNotApproved(KeyError):
    """A phrase (or one of its translations) is still pending RA / linguist approval."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else "phrase not approved"


class PhraseLibraryConflict(ValueError):
    """A GenAI draft uses the id of a phrase of the approved library - drafts never replace library phrases
    (a library phrase changes only through an approved change order, e.g. C3)."""


class MasterData:
    """Read-only view over all master-data sources (+ optional overlays)."""

    def __init__(self, overrides: dict | None = None):
        self.overrides = overrides or {}
        self.orgs = C.load_yaml(C.DATA / "organisations.yaml")
        self.plm = json.loads((C.DATA / "plm_spec.json").read_text(encoding="utf-8"))
        self.rim = C.load_yaml(C.DATA / "rim_registrations.yaml")
        mk = C.load_yaml(C.DATA / "markets.yaml")
        self.markets: dict[str, dict] = mk["markets"]
        self.pack_levels: dict[str, dict] = mk["pack_levels"]
        self.language_names: dict[str, str] = mk["language_names"]
        self.risk_controls: dict[str, dict] = C.load_yaml(C.DATA / "qms_risk_controls.yaml")["risk_controls"]
        ph = C.load_yaml(C.PHRASES / "phrases.yaml")
        self.phrase_meta = ph["meta"]
        self.phrases: dict[str, dict] = ph["phrases"]
        tb = C.load_yaml(C.PHRASES / "termbase.yaml")
        self.termbase_meta = tb["meta"]
        self.termbase: dict[str, dict] = tb["terms"]
        self.shelf_life_changes: list[dict] = list(self.overrides.get("shelf_life_changes", []))
        self.master_shelf_life: dict[str, int] = {}
        self.skus: dict[str, SkuRecord] = self._load_erp()
        self.batches: dict[str, dict] = self._load_batches()
        self.label_stock = self._load_stock()
        self.udi_db = self._load_udi_db()
        self._apply_phrase_overrides()

    # ------------------------------------------------------------------ loading
    def _load_erp(self) -> dict[str, SkuRecord]:
        out: dict[str, SkuRecord] = {}
        erp_over = self.overrides.get("erp", {})
        with open(C.DATA / "erp_master.csv", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                row = {**row, **{k: str(v) for k, v in erp_over.get(row["sku"], {}).items()}}
                rec = SkuRecord(
                    sku=row["sku"], ref=row["ref"], description=row["description"],
                    diameter_mm=row["balloon_diameter_mm"], length_mm=row["balloon_length_mm"],
                    gtin={"UNIT": row["gtin_unit"], "BOX": row["gtin_box"], "SHIPPER": row["gtin_shipper"]},
                    units_per_box=int(row["units_per_box"]), boxes_per_shipper=int(row["boxes_per_shipper"]),
                    lot=row["lot"], mfg_date=dt.date.fromisoformat(row["mfg_date"]),
                    shelf_life_months=int(row["shelf_life_months"]),
                    expiry_csv=dt.date.fromisoformat(row["expiry_date"]), status=row["erp_status"],
                )
                self.master_shelf_life[rec.sku] = rec.shelf_life_months
                rec.shelf_life_months, rec.shelf_life_basis = self.shelf_life(rec.sku, rec.mfg_date,
                                                                              rec.shelf_life_months)
                if rec.expiry_csv != rec.expiry_date:
                    rec.data_quality.append(
                        f"ERP expiry_date {rec.expiry_csv} differs from mfg_date + shelf life = {rec.expiry_date};"
                        " the computed value is used")
                out[rec.sku] = rec
        return out

    def _load_batches(self) -> dict[str, dict]:
        path = C.DATA / "erp_batches.csv"
        if not path.exists():
            return {}
        with open(path, newline="", encoding="utf-8") as fh:
            return {r["lot"]: r for r in csv.DictReader(fh)}

    def shelf_life(self, sku: str, mfg_date: dt.date, master_months: int) -> tuple[int, str]:
        """Shelf life valid on ``mfg_date``: the latest approved change whose effectivity has started."""
        months, basis = master_months, "material master"
        for ch in sorted(self.shelf_life_changes, key=lambda c: str(c["from_mfg_date"])):
            skus = ch.get("skus", "ALL")
            if (skus == "ALL" or sku in skus) and mfg_date >= dt.date.fromisoformat(str(ch["from_mfg_date"])):
                months = int(ch["months"])
                basis = f"{ch['change_order']} (lots made on/after {ch['from_mfg_date']})"
        return months, basis

    def _load_stock(self) -> dict[str, dict]:
        with open(C.DATA / "erp_label_stock.csv", newline="", encoding="utf-8") as fh:
            return {r["variant_id"]: r for r in csv.DictReader(fh)}

    def _load_udi_db(self) -> dict[tuple[str, str], dict]:
        with open(C.DATA / "udi_db_extract.csv", newline="", encoding="utf-8") as fh:
            return {(r["database"], r["udi_di"]): r for r in csv.DictReader(fh)}

    def _apply_phrase_overrides(self) -> None:
        """Approved phrase updates (e.g. C3) and GenAI drafts. An approval is bound to the approved TEXT: the
        sha256 of each approved language is stored with it, and a text that no longer matches its approved hash
        is NOT approved (compile refused, excluded from the verifier's copy deck) until it is re-approved."""
        for pid, ov in self.overrides.get("phrases", {}).items():
            base = self.phrases.setdefault(pid, {"title": pid, "version": 0, "text": {}})
            text, hashes = ov.get("text", {}), ov.get("text_sha256") or {}
            status = dict(base.get("status", {}))
            for lg, t in text.items():
                if hashes.get(lg) != C.sha256_text(t):
                    status[lg] = ALTERED
            base["text"] = {**base.get("text", {}), **text}
            if status:
                base["status"] = status
            base["version"] = ov.get("version", base.get("version", 1))
            if ov.get("change_order"):
                base["change_order"] = ov["change_order"]
        # GenAI-drafted phrases: present in the library with a per-language approval status - never under
        # the id of an existing (approved) library phrase
        clash = sorted(set(self.overrides.get("phrase_drafts", {})) & set(self.phrases))
        if clash:
            one = len(clash) == 1
            raise PhraseLibraryConflict(f"GenAI draft{'' if one else 's'} {', '.join(clash)} use{'s' if one else ''} "
                                        "the id of an approved library phrase — a draft never replaces a library "
                                        "phrase (that needs an approved change order)")
        for pid, dr in self.overrides.get("phrase_drafts", {}).items():
            status, text, ah = dict(dr.get("status", {})), dict(dr.get("text", {})), dr.get("approved_sha256") or {}
            for lg, st in status.items():
                if st == "approved" and ah.get(lg) != C.sha256_text(text.get(lg, "")):
                    status[lg] = ALTERED
            self.phrases[pid] = {"title": dr.get("title", pid), "version": dr.get("version", 1), "text": text,
                                 "status": status, "origin": dr.get("origin", "GenAI draft"),
                                 "category": dr.get("category", "warning")}

    # ------------------------------------------------------------------ queries
    def variants(self) -> list[str]:
        """All 45 label variants: SKU x market x pack level (deterministic order)."""
        return [C.variant_id(s, m, p) for s in sorted(self.skus) for m in C.MARKETS for p in C.PACK_LEVELS]

    def variant_info(self, vid: str) -> dict[str, Any]:
        sku, market, pack = C.split_variant(vid)
        stock = self.label_stock.get(vid, {})
        return {"variant_id": vid, "sku": sku, "market": market, "pack_level": pack,
                "label_part_no": stock.get("label_part_no", f"LBL-{sku}-{market}-{pack}"),
                "languages": list(self.markets[market]["languages"])}

    def phrase(self, pid: str, lang: str) -> str:
        """Approved text of a phrase. Only APPROVED phrases can be compiled onto a label."""
        st = self.phrases.get(pid, {}).get("status", {}).get(lang)
        if st is not None and st != "approved":
            raise PhraseNotApproved(f"phrase {pid} [{lang}] is {st.upper()} — only approved phrases can be compiled")
        try:
            return self.phrases[pid]["text"][lang]
        except KeyError as exc:  # missing translation is a compile error, never silent
            raise KeyError(f"phrase {pid} has no approved text for language '{lang}'") from exc

    def phrase_status(self, pid: str, lang: str) -> str:
        st = self.phrases.get(pid, {}).get("status", {}).get(lang)
        if st is not None:
            return st
        if lang in ("en", "xx"):
            return "approved"
        return "approved (demo translation - linguist approval required in production)"

    def lots(self, sku: str, status: str | None = None) -> list[str]:
        """Batch lot codes of a SKU (ERP batch records), oldest first."""
        rows = [r for r in self.batches.values() if r["sku"] == sku and (status is None or r["status"] == status)]
        return [r["lot"] for r in sorted(rows, key=lambda r: r["mfg_date"])]

    def has_batch(self, sku: str, lot: str) -> bool:
        return lot == self.skus[sku].lot or (lot in self.batches and self.batches[lot]["sku"] == sku)

    def batch_record(self, sku: str, lot: str | None) -> SkuRecord:
        """SKU master + one ERP batch (lot, manufacture date, shelf life valid on that date)."""
        base = self.skus[sku]
        if lot is None or lot == base.lot:
            return base
        row = self.batches.get(lot)
        if row is None or row["sku"] != sku:
            raise KeyError(f"lot {lot} is not an ERP batch of {sku}")
        mfg = dt.date.fromisoformat(row["mfg_date"])
        months, basis = self.shelf_life(sku, mfg, self.master_shelf_life[sku])
        rec = SkuRecord(sku=base.sku, ref=base.ref, description=base.description, diameter_mm=base.diameter_mm,
                        length_mm=base.length_mm, gtin=dict(base.gtin), units_per_box=base.units_per_box,
                        boxes_per_shipper=base.boxes_per_shipper, lot=lot, mfg_date=mfg, shelf_life_months=months,
                        expiry_csv=(dt.date.fromisoformat(row["expiry_date"]) if row["expiry_date"]
                                    else add_months(mfg, months)),
                        status=row["status"], batch_file="erp_batches.csv", shelf_life_basis=basis)
        if rec.expiry_csv != rec.expiry_date:
            rec.data_quality.append(f"batch {lot}: stored expiry {rec.expiry_csv} differs from manufacture date"
                                    " + shelf life; the computed value is used")
        return rec

    def gtin(self, sku: str, pack: str) -> str:
        return self.skus[sku].gtin[pack]

    def quantity(self, sku: str, pack: str) -> dict[str, int]:
        rec = self.skus[sku]
        if pack == "UNIT":
            return {"qty": 1}
        if pack == "BOX":
            return {"qty": rec.units_per_box}
        return {"qty": rec.units_per_box * rec.boxes_per_shipper, "boxes": rec.boxes_per_shipper,
                "per_box": rec.units_per_box}

    def find_by_gtin(self, gtin: str) -> tuple[str, str] | None:
        """Reverse lookup GTIN -> (sku, pack level)."""
        for rec in self.skus.values():
            for pack, g in rec.gtin.items():
                if g == gtin:
                    return rec.sku, pack
        return None

    def find_by_label_part(self, part_no: str) -> str | None:
        for vid, row in self.label_stock.items():
            if row["label_part_no"] == part_no:
                return vid
        return None


def load_overrides(state_dir: Path | None = None) -> dict:
    """Runtime overlays: approved master-data changes + GenAI phrase drafts (with approval status)."""
    sd = state_dir or C.STATE_DIR
    path = sd / "masterdata_overrides.yaml"
    ov = (C.load_yaml(path) or {}) if path.exists() else {}
    drafts = sd / "phrase_drafts.yaml"
    if drafts.exists():
        ov = {**ov, "phrase_drafts": (C.load_yaml(drafts) or {}).get("phrases", {})}
    return ov


@lru_cache(maxsize=4)
def _cached(key: str) -> MasterData:
    return MasterData(json.loads(key))


def load(overrides: dict | None = None) -> MasterData:
    """Load master data with overlays (state file overlays unless ``overrides`` given)."""
    ov = load_overrides() if overrides is None else overrides
    return _cached(C.canonical_json(ov))
