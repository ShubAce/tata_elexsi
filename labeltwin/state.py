"""Runtime demo state under ``out/state/`` (wiped by ``demo-reset``; source data is never modified).

* ``active.yaml``                 active rule-pack / symbol-pack configuration (baseline: rules/active.yaml)
* ``masterdata_overrides.yaml``   approved master-data overlays (ERP fields, effectivity-dated shelf life,
                                   phrase-library updates)
* ``change_orders.json``          runtime status of QMS change orders (approvals given in the demo)
* ``changes.json``                implemented LabelTwin changes (C1, C2, C3 ...) with their results
* ``phrase_drafts.yaml``          GenAI-drafted phrases and their per-language approval status
"""
from __future__ import annotations

import copy
from typing import Any, Callable

import yaml

from . import config as C
from .rules import load_active


def _yaml_path(name: str):
    return C.STATE_DIR / name


def read_yaml(name: str, default: Any) -> Any:
    p = _yaml_path(name)
    return (C.load_yaml(p) or copy.deepcopy(default)) if p.exists() else copy.deepcopy(default)


def write_yaml(name: str, data: Any) -> None:
    p = _yaml_path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        yaml.safe_dump(data, fh, allow_unicode=True, sort_keys=False, width=110)


def overrides() -> dict:
    return read_yaml("masterdata_overrides.yaml", {})


def update_overrides(fn: Callable[[dict], None]) -> dict:
    """Read-modify-write the master-data overlay file."""
    ov = overrides()
    fn(ov)
    write_yaml("masterdata_overrides.yaml", ov)
    return ov


def active() -> dict:
    return copy.deepcopy(load_active())


def write_active(cfg: dict) -> None:
    write_yaml("active.yaml", cfg)


def read_json(name: str, default: Any) -> Any:
    p = C.STATE_DIR / name
    return C.read_json(p) if p.exists() else copy.deepcopy(default)


def write_json(name: str, data: Any) -> None:
    C.write_json(C.STATE_DIR / name, data)


# ----------------------------------------------------------------------------- change orders (QMS)
def approval_binding(co_id: str, co: dict) -> str:
    """sha256 binding an approval to WHAT was approved: change order, scope, status, signer and time."""
    return C.sha256_obj({"change_order": co_id, "scope": co.get("scope"), "status": co.get("status"),
                         "approved_by": co.get("approved_by"), "approved_at_utc": co.get("approved_at_utc")})


def change_orders() -> dict[str, dict]:
    """QMS change-order register (data/qms_change_orders.yaml) + runtime status overlay. A runtime approval
    counts only while it matches its binding hash (scope, signer, time); an edited overlay is INVALID."""
    reg = C.load_yaml(C.DATA / "qms_change_orders.yaml")["change_orders"]
    for co_id, upd in read_json("change_orders.json", {}).items():
        merged = {**reg.get(co_id, {}), **upd}
        if upd.get("status") == "APPROVED" and upd.get("approval_sha256") != approval_binding(co_id, merged):
            merged["status"] = "APPROVAL INVALID"
            merged["approval_problem"] = ("the runtime approval no longer matches its e-signed binding (scope, signer, "
                                          "time) - the overlay was edited; re-approve the change order")
        reg[co_id] = merged
    return reg


def set_change_order(co_id: str, **fields) -> dict:
    cur = read_json("change_orders.json", {})
    cur[co_id] = {**cur.get(co_id, {}), **fields}
    write_json("change_orders.json", cur)
    return change_orders()[co_id]


def approve_change_order(co_id: str, user: str, origin: str | None = None) -> dict:
    """Record a (simulated) approval of a change order, bound to its scope by a hash (also in the ledger)."""
    reg = C.load_yaml(C.DATA / "qms_change_orders.yaml")["change_orders"]
    rec = {"status": "APPROVED", "approved_on": C.utc_today().isoformat(), "approved_at_utc": C.utc_now(),
           "approved_by": user, **({"origin_delta": origin} if origin else {})}
    rec["approval_sha256"] = approval_binding(co_id, {**reg.get(co_id, {}), **rec})
    return set_change_order(co_id, **rec)


def changes() -> dict[str, dict]:
    return read_json("changes.json", {})


def save_change(change_id: str, record: dict) -> None:
    cur = changes()
    cur[change_id] = record
    write_json("changes.json", cur)


# ----------------------------------------------------------------------------- label versions
def latest_version(vid: str) -> str | None:
    p = C.label_dir(vid) / "label_bom.json"
    return C.read_json(p)["latest"] if p.exists() else None


def next_version(vid: str) -> str:
    cur = latest_version(vid)
    return "v1" if cur is None else f"v{int(cur[1:]) + 1}"
