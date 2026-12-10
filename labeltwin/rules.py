"""Rule packs - regulations and standards as versioned, machine-readable code.

A rule pack (``rules/*.yaml``) is a list of clauses. A clause either *requires* label
elements (``requires: [lot]``) or names a *check* the verifier must run (``check: date_format``).
Applicability is an expression (``applies_if``) evaluated against master data with a tiny
safe evaluator (no ``eval``). Clauses that do not apply carry a written justification.
Risk controls from the QMS file can add label requirements (e.g. RC-003 -> warning_rbp on BOX).

Versioning: every released pack version has a content hash (sha256 over the canonical JSON of the parsed
YAML) in the release register ``rules/released_packs.yaml``. The engine refuses to load a pack whose
content differs from the registered hash of its version - any content change needs a version bump and a
registered release (``python -m labeltwin release-packs``). LabelSpecs, Label-BOMs, verification reports
and compile events record version AND hash, so two labels built under different contents are told apart.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config as C
from .masterdata import MasterData

PACK_FILES = {"EU-MDR": "eu_mdr.yaml", "US-FDA": "us_fda.yaml", "JP-PMD": "jp_pmd.yaml",
              "GS1-UDI": "gs1_udi.yaml", "LS-001": "ls_001.yaml"}
REGISTER = "released_packs.yaml"


class RulePackIntegrityError(ValueError):
    """A rule pack's content does not match the registered release of its version."""
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}


@dataclass
class Clause:
    id: str
    pack: str
    pack_version: str
    ref: str
    title: str
    requires: list[str] = field(default_factory=list)
    check: str | None = None
    params: dict = field(default_factory=dict)
    severity: str = "major"
    applies_if: str | None = None
    na_justification: str | None = None
    basis: str = "regulation"          # regulation | standard | company policy | risk control

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, [], {})}


@dataclass
class RulePack:
    pack_id: str
    version: str
    title: str
    market: str
    status: str
    effective_from: str
    source: str
    clauses: list[Clause]
    raw: dict
    sha256: str = ""


class _Obj:
    """Attribute access over dicts for the expression evaluator."""

    def __init__(self, d: dict):
        self._d = d

    def get(self, name: str) -> Any:
        v = self._d.get(name)
        return _Obj(v) if isinstance(v, dict) else v


def safe_eval(expr: str, ctx: dict[str, Any]) -> Any:
    """Evaluate a restricted boolean expression (names, attributes, and/or/not, comparisons)."""
    tree = ast.parse(expr, mode="eval")

    def ev(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.BoolOp):
            vals = [ev(v) for v in node.values]
            return all(vals) if isinstance(node.op, ast.And) else any(vals)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not ev(node.operand)
        if isinstance(node, ast.Compare):
            left = ev(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = ev(comp)
                ok = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b,
                      ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
                      ast.Lt: lambda a, b: a < b, ast.Gt: lambda a, b: a > b,
                      ast.LtE: lambda a, b: a <= b, ast.GtE: lambda a, b: a >= b}[type(op)](left, right)
                if not ok:
                    return False
                left = right
            return True
        if isinstance(node, ast.Name):
            v = ctx[node.id]
            return _Obj(v) if isinstance(v, dict) else v
        if isinstance(node, ast.Attribute):
            base = ev(node.value)
            if not isinstance(base, _Obj):
                raise ValueError(f"attribute access on non-object in '{expr}'")
            return base.get(node.attr)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, (ast.List, ast.Tuple)):
            return [ev(e) for e in node.elts]
        raise ValueError(f"unsupported syntax in rule expression '{expr}': {type(node).__name__}")

    return ev(tree)


def load_active(state_dir: Path | None = None) -> dict:
    """Active configuration: runtime state overrides the baseline ``rules/active.yaml``."""
    path = (state_dir or C.STATE_DIR) / "active.yaml"
    return C.load_yaml(path) if path.exists() else C.load_yaml(C.RULES / "active.yaml")


DEFAULT_BASIS = {"LS-001": "company policy", "GS1-UDI": "standard (GS1)"}


def pack_hash(raw: dict) -> str:
    """Content hash of a rule pack (formatting and comments do not count, content does)."""
    return C.sha256_obj(raw)


def release_register() -> dict:
    path = C.RULES / REGISTER
    return (C.load_yaml(path) or {}).get("released", {}) if path.exists() else {}


def check_release(pack: "RulePack", register: dict | None = None) -> None:
    """Refuse a pack whose content changed without a version bump (or that was never released)."""
    reg = (register if register is not None else release_register()).get(pack.pack_id, {})
    want = reg.get(pack.version)
    if want is None:
        raise RulePackIntegrityError(f"{pack.pack_id} {pack.version} is not in the release register "
                                     f"rules/{REGISTER} - release it (python -m labeltwin release-packs)")
    if want != pack.sha256:
        raise RulePackIntegrityError(f"{pack.pack_id} {pack.version}: content differs from the released content of "
                                     "this version - bump the version and register the new release")


def register_releases() -> dict:
    """Add the current content hash of every pack version not yet registered; never overwrite a release."""
    path = C.RULES / REGISTER
    doc = (C.load_yaml(path) or {}) if path.exists() else {}
    reg = doc.setdefault("released", {})
    out = {}
    for pid in PACK_FILES:
        pk = load_pack(pid)
        cur = reg.setdefault(pid, {})
        if pk.version not in cur:
            cur[pk.version] = pk.sha256
            out[pid] = f"{pk.version} registered"
        elif cur[pk.version] != pk.sha256:
            out[pid] = f"{pk.version} REFUSED - content changed without a version bump"
        else:
            out[pid] = f"{pk.version} unchanged"
    import yaml
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Release register of the rule packs: content sha256 per released version (written by\n"
                 "# `python -m labeltwin release-packs`; a released version is never overwritten).\n")
        yaml.safe_dump(doc, fh, sort_keys=True, allow_unicode=True)
    return out


def load_pack(pack_id: str) -> RulePack:
    raw = C.load_yaml(C.RULES / PACK_FILES[pack_id])
    basis = raw.get("basis") or DEFAULT_BASIS.get(pack_id, "regulation")
    clauses = [Clause(id=c["id"], pack=raw["pack_id"], pack_version=str(raw["version"]), ref=c["ref"],
                      title=c["title"], requires=list(c.get("requires", [])), check=c.get("check"),
                      params=dict(c.get("params", {})), severity=c.get("severity", "major"),
                      applies_if=c.get("applies_if"), na_justification=c.get("na_justification"),
                      basis=c.get("basis", basis))
               for c in raw["clauses"]]
    return RulePack(pack_id=raw["pack_id"], version=str(raw["version"]), title=raw["title"],
                    market=raw["market"], status=raw["status"], effective_from=str(raw["effective_from"]),
                    source=raw["source"], clauses=clauses, raw=raw, sha256=pack_hash(raw))


def load_symbol_packs() -> dict:
    return C.load_yaml(C.RULES / "symbol_packs.yaml")


def resolve_symbol(symbol_packs: dict, pack_name: str, symbol_id: str) -> dict:
    """Symbol definition (title, glyph, version) for ``symbol_id`` in the given pack."""
    pack = symbol_packs["packs"][pack_name]
    if symbol_id in pack.get("overrides", {}):
        d = dict(pack["overrides"][symbol_id])
    elif "base" in pack:
        return {**resolve_symbol(symbol_packs, pack["base"], symbol_id), "pack": pack_name}
    else:
        d = dict(pack["symbols"][symbol_id])
    d.update({"symbol_id": symbol_id, "pack": pack_name, "defined_in": pack_name})
    return d


@dataclass
class Requirements:
    """Resolved requirements for one label variant."""
    variant_id: str
    applicable: list[Clause]
    not_applicable: list[tuple[Clause, str]]
    elements: dict[str, list[str]]           # element type -> clause ids requiring it
    checks: list[Clause]                     # clauses that name a verifier check
    risk_controls: dict[str, list[str]]      # element type -> risk control ids

    def clause(self, cid: str) -> Clause | None:
        return next((c for c in self.applicable if c.id == cid), None)


class RuleEngine:
    """Evaluates the active rule packs for a variant."""

    def __init__(self, md: MasterData, active: dict | None = None):
        self.md = md
        self.active = active or load_active()
        self.packs = {pid: load_pack(pid) for pid in self.active["rule_packs"]}
        register = release_register()
        for pid, ver in self.active["rule_packs"].items():
            if self.packs[pid].version != str(ver):
                raise ValueError(f"active config wants {pid}@{ver} but rules/ holds {self.packs[pid].version}")
            check_release(self.packs[pid], register)
        self.symbol_packs = load_symbol_packs()

    def packs_for_market(self, market: str) -> list[RulePack]:
        wanted = self.md.markets[market]["rule_packs"]
        return [self.packs[p] for p in wanted if p in self.packs]

    def symbol_pack(self, market: str) -> str:
        return self.active["symbol_pack"][market]

    def context(self, market: str, pack: str) -> dict[str, Any]:
        return {"plm": self.md.plm, "rim": self.md.rim, "manufacturer": self.md.orgs["manufacturer"],
                "eu_member_states": self.md.orgs["eu_member_states"], "market": market, "pack_level": pack}

    def requirements(self, vid: str) -> Requirements:
        _, market, pack = C.split_variant(vid)
        ctx = self.context(market, pack)
        applicable, na, checks = [], [], []
        elements: dict[str, list[str]] = {}
        for rp in self.packs_for_market(market):
            for cl in rp.clauses:
                if cl.applies_if and not safe_eval(cl.applies_if, ctx):
                    na.append((cl, cl.na_justification or f"condition not met: {cl.applies_if}"))
                    continue
                applicable.append(cl)
                for el in cl.requires:
                    elements.setdefault(el, []).append(cl.id)
                if cl.check:
                    checks.append(cl)
        risk: dict[str, list[str]] = {}
        for rc_id, rc in sorted(self.md.risk_controls.items()):
            for el in rc.get("elements", []):
                risk.setdefault(el, []).append(rc_id)
            for req in rc.get("label_requirements", []):
                if pack in req["pack_levels"] and market in req["markets"]:
                    pseudo = Clause(id=f"QMS-{rc_id}", pack="QMS-RMF", pack_version="RMF-PF-PTCA-RX-REV-D",
                                    ref=f"ISO 14971 risk control {rc_id}", title=rc["control"],
                                    requires=[req["element"]], severity="major", basis="risk control")
                    applicable.append(pseudo)
                    elements.setdefault(req["element"], []).append(pseudo.id)
        return Requirements(vid, applicable, na, elements, checks, risk)

    def clause_index(self) -> dict[str, Clause]:
        return {cl.id: cl for rp in self.packs.values() for cl in rp.clauses}
