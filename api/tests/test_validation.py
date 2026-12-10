"""Validation routes (read-only): evaluation summary, one class with its example proof, showcase timings.

The sandbox copies out/eval read-only, so these tests check invariants of the evaluation (every bound is the exact
Clopper-Pearson bound of its counts, the gate flags follow from the bounds, the pooled groups add up) rather than
one particular run. Nothing here writes engine state; the page has no jobs.
"""
from __future__ import annotations

import pytest

from labeltwin.eval import stats


@pytest.fixture(scope="module")
def summary(client):
    r = client.get("/api/validation/summary")
    assert r.status_code == 200
    s = r.json()
    assert s["available"] is True, s
    return s


# ----------------------------------------------------------------------------- summary
def test_summary_classes_are_numbers(summary):
    rows = summary["classes"]
    assert len(rows) >= 20
    assert {r["set"] for r in rows} == {"critical", "major", "holdout"}
    for r in rows:
        assert isinstance(r["n"], int) and isinstance(r["caught"], int) and isinstance(r["misses"], int)
        assert isinstance(r["recall"], float) and isinstance(r["lb"], float)
        assert 0.0 <= r["lb"] <= r["recall"] <= 1.0
        assert r["lb"] == pytest.approx(stats.cp_lower(r["caught"], r["n"]), abs=2e-5)   # exact one-sided 95 %
        assert r["misses"] == r["n"] - r["caught"]
        assert set(r["markets"]) <= {"US", "EU", "JP"} and r["markets"]
        assert not r["title"].startswith("HOLD-OUT")
        assert r["example"] is True
    assert all(r["group"] == "holdout" for r in rows if r["set"] == "holdout")


def test_summary_pooled_groups_add_up(summary):
    rows = summary["classes"]
    pooled = {p["key"]: p for p in summary["pooled"]}
    assert set(pooled) >= {"critical", "major", "holdout"}
    for key in ("critical", "major", "holdout"):
        mine = [r for r in rows if r["set"] == key]
        p = pooled[key]
        assert p["classes"] == len(mine)
        assert p["n"] == sum(r["n"] for r in mine) and p["caught"] == sum(r["caught"] for r in mine)
        assert p["lb"] == pytest.approx(stats.cp_lower(p["caught"], p["n"]), abs=2e-5)
        a = p["artwork"]
        assert a["n_units"] <= p["n"] and a["lb"] <= p["lb"]       # cluster level is the more cautious bound
        assert a["lb"] == pytest.approx(stats.cp_lower(a["caught_units"], a["n_units"]), abs=2e-5)
    assert pooled["critical"]["gated"] is True
    assert not pooled["major"]["gated"] and not pooled["holdout"]["gated"]


def test_summary_gate_follows_from_the_bounds(summary):
    g = summary["gate"]
    assert g["recall_target"] == 0.995 and g["fa_target"] == 0.05 and g["confidence"] == 0.95
    for level in ("label", "artwork"):
        lv = g[level]
        assert lv["recall_ok"] == (lv["recall_lb"] >= g["recall_target"])
        assert lv["fa_ok"] == (lv["fa_ub"] <= g["fa_target"])
    assert g["passed_label"] == (g["label"]["recall_ok"] and g["label"]["fa_ok"])
    assert g["passed_artwork"] == (g["artwork"]["recall_ok"] and g["artwork"]["fa_ok"])
    crit = next(p for p in summary["pooled"] if p["key"] == "critical")
    assert g["label"]["recall_lb"] == pytest.approx(crit["lb"], abs=1e-6)
    # minimum zero-miss sample sizes behind the gate (598 cases, 59 clean artworks for 99.5 % / 5 %)
    assert g["min_n_zero_miss"] == stats.min_n_zero_miss(g["recall_target"])
    assert g["min_clean_artworks"] == stats.min_n_zero_miss(1 - g["fa_target"])
    assert g["per_class_lb_zero_miss"] == pytest.approx(stats.cp_lower(g["per_class_n"], g["per_class_n"]), abs=1e-5)
    c = summary["clean"]
    assert c["ub"] == pytest.approx(stats.cp_upper(c["false_alarms"], c["n"]), abs=2e-5)
    assert c["artwork"]["ub"] == pytest.approx(stats.cp_upper(c["artwork"]["false_alarms"], c["artwork"]["n"]), abs=2e-4)
    assert g["label"]["fa_ub"] == pytest.approx(c["ub"], abs=1e-6)


def test_summary_this_evaluation(summary):
    """The shipped final run: gate met at label level only (45 clean artworks bound false alarms above 5 %)."""
    g = summary["gate"]
    assert g["passed_label"] is True and g["passed_artwork"] is False
    assert g["artwork"]["recall_ok"] is True and g["artwork"]["fa_ok"] is False
    assert summary["clean"]["artwork"]["n"] < g["min_clean_artworks"]
    holdout = next(p for p in summary["pooled"] if p["key"] == "holdout")
    assert holdout["lb"] < g["recall_target"] and g["per_class_lb_zero_miss"] < g["recall_target"]


def test_summary_caveats_qa_throughput_runs(summary):
    cav = summary["caveats"]
    assert len(cav) >= 5
    for c in cav:
        assert c["title"] and c["text"] and len(c["title"]) < len(c["text"])
    assert cav[0]["title"] == "In-distribution test only"

    qa = {q["key"]: q for q in summary["qa"]}
    assert set(qa) == {"qa1", "qa2"}
    for q in qa.values():
        types = [c for c in q["cases"] if c["kind"] == "type"]
        assert len(types) == q["n_types"] == q["before"]["n"]
        assert sum(1 for c in types if c["blocked_before"]) == q["before"]["blocked"]
        assert {c["id"] for c in types if not c["blocked_before"]} == set(q["before"]["not_blocked"])
        assert q["blocked"] == sum(1 for c in types if c["blocked"])
        assert all(c["blocked_before"] is None for c in q["cases"] if c["kind"] != "type")
    assert qa["qa2"]["before"]["blocked"] < qa["qa2"]["n_types"]    # the honest generalisation evidence

    tp = summary["throughput"]
    pj = tp["projection"]
    assert pj["rate_reverify_s"] * pj["variants"] / 60 == pytest.approx(pj["reverify_minutes"], abs=0.05)
    assert pj["rate_recompile_s"] * pj["variants"] / 60 == pytest.approx(pj["recompile_and_reverify_minutes"], abs=0.05)
    assert {m["market"] for m in tp["compile_by_market"]} == {"US", "EU", "JP"}

    runs = summary["runs"]
    reported = [r for r in runs if r["reported"]]
    assert len(reported) == 1 and reported[0]["seed"] == summary["run"]["seed"]
    assert summary["run"]["labels"] == summary["run"]["clean"] + summary["run"]["defective"]
    assert len(summary["run"]["verifier_sha256"]) == 64


# ----------------------------------------------------------------------------- one class
def test_class_detail_with_example_proof(client, summary):
    d = client.get("/api/validation/classes/D08").json()
    row = d["row"]
    assert row["id"] == "D08" and d["cases"] == row["n"]
    assert sum(m["n"] for m in d["by_market"]) == d["cases"] == sum(p["n"] for p in d["by_pack"])
    assert {m["key"] for m in d["by_market"]} == set(row["markets"])
    assert d["verdicts"].get("FAIL") == row["caught"]
    ex = d["example"]
    assert ex["verdict"] == "FAIL" and ex["matched"]                      # caught = FAIL + an expected check failed
    assert set(ex["matched"]) <= set(ex["expected"])
    assert all(f["message"] for f in ex["failed"])
    assert ex["url"].startswith("/files/out/eval/examples/D08_")
    img = client.get(ex["url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert d["checks_fired"] and all(c["n"] <= d["cases"] for c in d["checks_fired"])
    assert d["per_class_lb_zero_miss"] == summary["gate"]["per_class_lb_zero_miss"]


def test_class_detail_holdout_and_clean(client, summary):
    h = client.get("/api/validation/classes/h01").json()             # ids are case-insensitive
    assert h["row"]["group"] == "holdout" and h["example"]["mutation"]
    c = client.get("/api/validation/classes/CLEAN").json()
    assert c["row"] is None and c["cases"] == summary["clean"]["n"]
    assert c["verdicts"] == {"PASS": summary["clean"]["n"]} and c["checks_fired"] == []
    assert c["example"]["verdict"] == "PASS" and c["clean"]["artwork"]["n"] == c["artworks"]
    assert client.get("/api/validation/classes/D99").status_code == 404


# ----------------------------------------------------------------------------- showcase timings
def test_showcase_timings(client):
    s = client.get("/api/validation/showcase").json()
    assert s["available"] is True and s["runs"] >= 1
    assert [c["id"] for c in s["changes"]] == ["C1", "C2", "C3"]
    for c in s["changes"]:
        assert c["min_s"] <= c["median_s"] <= c["max_s"]
        assert sum(x["s"] for x in c["steps"]) == pytest.approx(c["steps_total_s"], abs=0.1)
        assert c["per_variant_s"] == pytest.approx(c["median_s"] / c["affected"], abs=0.01)
        assert sum(c["by_market"].values()) == c["affected"]
        assert c["this_session"] is None or c["this_session"]["total_s"] > 0
    assert {x["key"] for x in s["language_steps"]} >= {"regwatch_llm_s", "prompt_llm_s"}
    assert "median" in s["variance_note"]


def test_showcase_this_session(client, monkeypatch):
    """A change implemented in this demo session shows its own machine time next to the showcase median."""
    from api.routes import validation as V
    from labeltwin import state

    fake = {"C1": {"status": "approved and released (simulated e-signatures)",
                   "timing_s": {"compile": 2.1, "verify": 2.7, "total": 13.4}}}
    monkeypatch.setattr(state, "changes", lambda: fake)
    V._showcase.cache_clear()
    try:
        s = client.get("/api/validation/showcase").json()
    finally:
        V._showcase.cache_clear()
    c1, c2 = s["changes"][0], s["changes"][1]
    assert c1["this_session"]["total_s"] == 13.4 and c1["this_session"]["status"].startswith("approved")
    assert {x["key"] for x in c1["this_session"]["steps"]} == {"compile", "verify"}
    assert c2["this_session"] is None


def test_no_evaluation_results(client, monkeypatch, tmp_path):
    """Without out/eval the page gets a clear 'run the evaluation' state, not an error."""
    from api import core

    monkeypatch.setattr(core, "eval_paths", lambda: (tmp_path / "summary.json", tmp_path / "per_class.csv"))
    s = client.get("/api/validation/summary").json()
    assert s["available"] is False and "python -m labeltwin eval" in s["message"]
    assert client.get("/api/validation/classes/D01").status_code == 404
    assert client.get("/api/validation/showcase").json()["available"] is False
