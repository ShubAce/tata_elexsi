"""Renderers shared by several cockpit pages: verification reports and ledger records."""
from __future__ import annotations

import pandas as pd

from labeltwin.textfmt import fmt_counts, fmt_value, trunc_words

from . import ui

SEV_ORDER = {"critical": 0, "major": 1, "minor": 2}


# ----------------------------------------------------------------------------- verification reports
def failed(rep: dict) -> list[dict]:
    """Failed checks in report order - the same numbering as the annotated proof's callouts."""
    return [r for r in rep["checks"] if r["status"] == "fail"]


def problem_areas(rep: dict) -> list[list[int]]:
    """Failed checks grouped by where they point on the artwork (overlapping evidence boxes): one artwork error
    often breaks several clauses. Returns lists of 1-based finding numbers."""
    fails = failed(rep)
    boxes = [[e["bbox_pt"] for e in r["evidence"] if e.get("bbox_pt") and e.get("status", "fail") != "pass"]
             for r in fails]
    parent = list(range(len(fails)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def touch(a, b, tol=2.0):
        return a[0] < b[2] + tol and b[0] < a[2] + tol and a[1] < b[3] + tol and b[1] < a[3] + tol

    for i in range(len(fails)):
        for j in range(i + 1, len(fails)):
            if any(touch(a, b) for a in boxes[i] for b in boxes[j]):
                parent[root(i)] = root(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(fails)):
        groups.setdefault(root(i), []).append(i + 1)
    return sorted(groups.values())


def verdict_strip(rep: dict) -> None:
    """One-line verdict header: verdict, risk score, counts, identification, artifact source. A verification with
    checks NOT run (raster without text) never reads as complete: the regulatory status says INCONCLUSIVE."""
    c = rep["counts"]
    note = rep.get("verdict_note") or rep.get("inconclusive_reason")
    policy = rep.get("policy_only", bool(rep.get("verdict_note")))
    tone = "warn" if policy or rep["verdict"] == "INCONCLUSIVE" else ui.verdict_tone(rep["verdict"])
    v = rep["verdict"] + (" - company policy" if policy else "") + \
        (" · regulatory INCONCLUSIVE" if c.get("nc") and rep["verdict"] == "FAIL" else "")
    mdr, m3 = rep.get("mdr_23_2"), rep.get("mdr_23_3")
    mdr_txt = (f'MDR Annex I 23.2: {mdr["applicable_passed"]}/{mdr["applicable"]} applicable items pass'
               + (f' ({mdr["not_checked"]} not checked - no text)' if mdr.get("not_checked") else "")
               + f', {mdr["not_applicable_justified"]} N/A justified') if mdr else ""
    if m3 and m3["applicable"]:
        mdr_txt += f' · 23.3 sterile packaging: {m3["applicable_passed"]}/{m3["applicable"]} pass'
    ui.tiles([
        {"label": "Verdict (blind Verify agent)", "value": ui.pill(v, tone), "sub": note or "release decision of the checks"},
        {"label": "Risk score" + (" (partial)" if rep.get("risk_partial") else ""),
         "value": f'{rep["risk_score"]}<small> / 100</small>',
         "sub": ("only the checks that ran - " if rep.get("risk_partial") else "")
                + "critical 40 · major 20 · minor 5 per failed check"},
        {"label": "Checks", "value": f'{c["pass"]}<small> pass</small> · {c["fail"]}<small> fail</small>',
         "sub": f'{c["warn"]} warnings · {c["na"]} N/A with written justification'
                + (f' · {c["nc"]} not checked (no text)' if c.get("nc") else "")},
        {"label": "Identified as", "value": f'<span style="font-size:1.05rem">{ui.esc(rep["variant_id"])}</span>',
         "sub": f'by {rep["identified_by"]}; lot {rep.get("lot") or "-"} ({rep.get("batch_identified_by") or "-"})'},
    ])
    if rep.get("regulatory_status"):
        mdr_txt = f'Regulatory content: {rep["regulatory_status"]}' + (f" · {mdr_txt}" if mdr_txt else "")
    if mdr_txt:
        ui.show(f'<div class="lt-muted" style="margin:-.1rem 0 .3rem .1rem">{ui.esc(mdr_txt)} · active rule packs '
                f'{ui.esc(", ".join(f"{k} {v}" for k, v in rep["active_rule_packs"].items()))} · symbol pack '
                f'{ui.esc(rep["active_symbol_pack"])}</div>')


def findings_html(rep: dict, limit: int = 12) -> str:
    """Failed checks as cards (clause reference, basis, message), numbered like the annotated proof."""
    out = []
    for n, r in enumerate(failed(rep), 1):
        if n > limit:
            out.append(f'<div class="lt-muted">+ {len(failed(rep)) - limit} more in the checks table</div>')
            break
        basis = r.get("basis", "regulation").split(" (")[0]          # the long form is in the checks table
        cls = "policy" if basis.startswith("company policy") else "major" if r["severity"] != "critical" else ""
        out.append(f'<div class="lt-find {cls}"><div class="h"><span class="n">{n}</span>'
                   f'<span class="ref">{ui.esc(r["ref"])}</span><span class="sev {r["severity"]}">{ui.esc(r["severity"])}</span>'
                   f'<span class="bas">{ui.esc(basis)}</span></div><div class="m">{ui.esc(ui.trunc(r["message"], 230))}</div></div>')
    if not out:
        out.append(ui.card('<p>No failed checks - every applicable clause of the active rule packs passed.</p>'))
    return "".join(out)


def checks_df(rep: dict) -> pd.DataFrame:
    """All checks; the requirement title and rule pack go under the clause so the evidence column keeps its width."""
    rows = [{"Status": r["status"].upper(), "Clause": r["ref"], "Pack": r["pack"], "Requirement": r["title"],
             "Severity": r["severity"], "Basis": r.get("basis", "").split(" (")[0],
             "Result / evidence": r["message"]} for r in rep["checks"]]
    df = pd.DataFrame(rows)
    order = {"FAIL": 0, "NC": 1, "WARN": 2, "PASS": 3, "NA": 4}
    return df.sort_values("Status", key=lambda s: s.map(order), kind="stable").reset_index(drop=True)


# ----------------------------------------------------------------------------- ledger
def actor_text(rec: dict) -> str:
    a = rec.get("actor", {})
    if a.get("type") == "human":
        sig = a.get("signature", {})
        who, role = str(sig.get("signed_by", a.get("id"))), str(sig.get("role", a.get("role", "")))
        return who if role.lower() in who.lower() else f"{who} · {role}"
    return str(a.get("id", a.get("type", "")))


def event_summary(rec: dict) -> str:
    """Readable one-line summary of a ledger record's payload."""
    p, e = rec.get("payload", {}), rec.get("event")
    try:
        if e == "compile":
            return f"{p.get('variant_id')} {p.get('version')} compiled - {p.get('reason', '')}"
        if e == "verify":
            fc = p.get("failed_checks") or []
            ver, art = p.get("version"), p.get("artifact")
            head = (f"{p.get('variant_id')} {ver}" if not art else f"{p.get('variant_id')} - {art}" if "upload" in str(ver)
                    else f"{p.get('variant_id')} {ver} - {art}")
            return f"{head} → {p.get('verdict')}" + (f" (failed: {', '.join(fc[:3])})" if fc else "")
        if e == "approved":
            sig = rec.get("actor", {}).get("signature", {})
            obj = p.get("object") or (f"{len(p.get('variants', []))} label(s) {p.get('version', '')}"
                                      + (f" for {p['change_id']}" if p.get("change_id") else ""))
            return f"{obj} - {sig.get('meaning', p.get('decision', ''))}"
        if e == "released":
            return f"{len(p.get('variants', []))} label(s) released" + (f" ({p['change_id']})" if p.get("change_id") else "")
        if e == "regwatch":
            llm = p.get("llm") or {}
            return f"{p.get('notice_id')}: {p.get('change_type')} - LLM {llm.get('provider')} {llm.get('model') or ''}"
        if e == "impact_assessed":
            return f"{p.get('change_id')}: {p.get('variant_count')} variant(s) - {fmt_counts(p.get('by_market'))}"
        if e == "change_proposed":
            return f"{p.get('change_id')} / {p.get('change_order')}: {p.get('title')}"
        if e == "change_implemented":
            return f"{p.get('change_id')}: {p.get('variants')} variant(s) in {(p.get('timing_s') or {}).get('total')} s"
        if e == "redline":
            return f"{p.get('change_id')}: {p.get('variants')} redline(s) - changes: {fmt_counts(p.get('change_kinds'))}"
        if e == "rejected":
            return f"REFUSED {p.get('object', '')}: {trunc_words(p.get('reason', ''), 140)}"
        if e == "phrase_drafted":
            return f"{p.get('phrase_id')} drafted (PENDING): {(p.get('text') or {}).get('en', '')}"
        if e == "translation_qa":
            return f"{p.get('job')}: {p.get('verdict')} - {p.get('errors')} error(s)"
        if e == "note":
            return str(p.get("object", "")) + (f" {p.get('record_id')}" if p.get("record_id") else "")
        if e == "demo_reset":
            return "demo state reset - baseline v1 rebuilt from master data and rule packs"
        if e == "llm_probe":
            return trunc_words(f"LLM probe {p.get('model')}: {p.get('decision', '')}", 160)
    except (TypeError, AttributeError):
        pass
    return trunc_words("; ".join(f"{k}: {fmt_value(v)}" for k, v in p.items()), 160)


class Progress:
    """Live progress inside an ``st.status`` box: one updating line per kind of ledger event."""

    TEXT = {"change_proposed": lambda n, p: f"Change proposed: {p.get('change_id')} / {p.get('change_order')} "
                                            f"(source: {p.get('source')})",
            "translation_qa": lambda n, p: f"Translate agent: Translation QA {p.get('verdict')}",
            "impact_assessed": lambda n, p: f"Impact agent: {p.get('variant_count')} affected variants "
                                            f"({fmt_counts(p.get('by_market'))})",
            "approved": lambda n, p: f"Linguist e-signatures recorded: {n}",
            "compile": lambda n, p: f"Design agent: {n} label version(s) compiled",
            "verify": lambda n, p: f"Verify agent (blind): {n} artifact(s) verified",
            "redline": lambda n, p: f"Redline: {p.get('variants')} side-by-side redlines "
                                    f"(changes: {fmt_counts(p.get('change_kinds'))})",
            "change_implemented": lambda n, p: f"Done: {p.get('variants')} variants, machine time "
                                               f"{(p.get('timing_s') or {}).get('total')} s"}

    def __init__(self, container):
        self.box = container
        self.counts: dict[str, int] = {}
        self.slots: dict = {}

    def __call__(self, rec: dict) -> None:
        e = rec.get("event")
        if e not in self.TEXT:
            return
        self.counts[e] = self.counts.get(e, 0) + 1
        if e not in self.slots:
            self.slots[e] = self.box.empty()
        self.slots[e].markdown(self.TEXT[e](self.counts[e], rec.get("payload", {})))


def _runs(records: list[dict]) -> list[list[dict]]:
    """Group consecutive compile / verify records of the same actor (one row per batch)."""
    out: list[list[dict]] = []
    for r in records:
        same = bool(out) and out[-1][0]["event"] == r["event"] and actor_text(out[-1][0]) == actor_text(r)
        if same and r["event"] in ("compile", "verify"):
            out[-1].append(r)
        else:
            out.append([r])
    return out


def ledger_df(records: list[dict], group_batches: bool = False) -> pd.DataFrame:
    """Ledger records as a table; ``group_batches`` folds runs of compile / verify records into one row."""
    rows = []
    for g in (_runs(records) if group_batches else [[r] for r in records]):
        r, last = g[0], g[-1]
        summ = event_summary(r) if len(g) == 1 else f"{len(g)} records - first: {event_summary(r)}"
        rows.append({"#": str(r["seq"]) if len(g) == 1 else f'{r["seq"]}-{last["seq"]}',
                     "Time (UTC)": r["ts"].replace("T", " ").replace("Z", ""), "Event": r["event"],
                     "Actor": actor_text(r), "Summary": summ, "Hash": last["hash"][:10] + "…",
                     "Prev": r["prev_hash"][:10] + "…"})
    return pd.DataFrame(rows)
