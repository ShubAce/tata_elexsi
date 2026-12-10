"""Screenshots of the LabelTwin Cockpit for the Round-2 deck and video (Playwright + the installed Chrome).

Prerequisite: the cockpit runs on port 8501:
    python -m streamlit run app.py --server.headless true --server.port 8501
Then:
    python tools/screenshots.py                 # full story from a fresh baseline (about 4-5 min with gemma4)
    python tools/screenshots.py --no-sidebar    # same, the navy sidebar hidden in every shot (slide crops)
    python tools/screenshots.py --provider rules --only 01,02,12,13
The script clicks through the cockpit like a presenter: it resets the demo from the sidebar, runs Reg-Watch on
RW-001, approves CO-0001, recompiles + verifies the 15 EU labels, releases them, runs the Prompt-to-Label and
GenAI phrase flows, verifies the defective demo PDF ("Use the demo file", as in docs/DEMO.md), visits Translation
QA, Validation and Audit Trail, and
implements change C3 from the linguist-corrected translation job. Each
step is saved as docs/screenshots/NN_<page>.png (viewport 1600x900, device scale factor 2). It fails loudly if
a Streamlit exception appears on the page. All data shown is synthetic.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
IDLE = "() => { const a = document.querySelector('[data-testid=stApp]'); return a && a.getAttribute('data-teststate') === 'notRunning'; }"


HIDE_SIDEBAR = ("() => { let s = document.getElementById('lt-shot-css'); if (!s) { s = document.createElement('style'); "
                "s.id = 'lt-shot-css'; document.head.appendChild(s); } "
                "s.textContent = \"section[data-testid='stSidebar']{display:none !important}\"; "
                "window.dispatchEvent(new Event('resize')); }")
SHOW_SIDEBAR = ("() => { const s = document.getElementById('lt-shot-css'); if (s) s.remove(); "
                "window.dispatchEvent(new Event('resize')); }")


class Shooter:
    def __init__(self, page: Page, only: set[str] | None, no_sidebar: bool = False):
        self.pg, self.only, self.saved, self.no_sidebar = page, only, [], no_sidebar
        self.last_scroll: tuple[str, int] | None = None

    # ------------------------------------------------------------------ waiting / navigation
    def settle(self, timeout_s: float = 300, extra_ms: int = 900) -> None:
        """Wait until the Streamlit script run has finished and the page is quiet."""
        self.pg.wait_for_timeout(500)
        self.pg.wait_for_function(IDLE, timeout=timeout_s * 1000)
        self.pg.wait_for_timeout(extra_ms)
        self.pg.wait_for_function(IDLE, timeout=timeout_s * 1000)
        exc = self.pg.query_selector_all('[data-testid="stException"]')
        if exc:
            raise RuntimeError("Streamlit exception on page: " + exc[0].inner_text()[:600])
        body = self.pg.inner_text("section.main")
        for bad in ("Minified React error", "Traceback (most recent call last)", "streamlit.errors"):
            if bad in body:
                raise RuntimeError(f"front-end error on page: {bad}")

    BANNERS = {"Cockpit": "Portfolio cockpit", "Knowledge Graph": "Label Knowledge Graph"}

    def nav(self, title: str) -> None:
        """Click a sidebar page link and wait for that page's banner and the end of the script run."""
        self.last_scroll = None                  # a new page starts at the top
        self.pg.locator('[data-testid="stSidebarNavLink"]', has_text=title).first.click()
        banner = self.BANNERS.get(title, title)
        self.pg.wait_for_function("t => [...document.querySelectorAll('.lt-banner h1')].some(h => h.textContent.trim() === t)",
                                  arg=banner, timeout=120000)
        self.settle()

    def click(self, name: str | re.Pattern, timeout_s: float = 300, exact: bool = False) -> None:
        btn = self.pg.get_by_role("button", name=name, exact=exact).first
        btn.scroll_into_view_if_needed()
        btn.click()
        self.settle(timeout_s)

    def tab(self, name: str) -> None:
        self.pg.get_by_role("tab", name=name).first.click()
        self.pg.wait_for_timeout(700)

    def scroll_to(self, text: str, offset: int = 14) -> None:
        """Scroll the main area so the section header ``text`` sits at the top of the viewport."""
        loc = self.pg.locator(".lt-sec h3", has_text=text).first
        loc.evaluate("e => e.scrollIntoView({block: 'start'})")
        self.pg.evaluate(f"document.querySelector('section.main').scrollBy(0, -{offset})")
        self.pg.wait_for_timeout(500)
        self.last_scroll = (text, offset)

    def top(self) -> None:
        self.pg.evaluate("document.querySelector('section.main').scrollTo(0, 0)")
        self.pg.wait_for_timeout(300)
        self.last_scroll = None

    # ------------------------------------------------------------------ capture
    def shot(self, name: str) -> None:
        nn = name.split("_", 1)[0]
        if self.only and nn not in self.only:
            return
        path = OUT / f"{name}.png"
        if self.no_sidebar:                      # slide crops: the main area at full width, sidebar hidden
            self.pg.evaluate(HIDE_SIDEBAR)
            self.pg.wait_for_timeout(1200)
            if self.last_scroll:
                self.scroll_to(*self.last_scroll)
        self.pg.mouse.move(2, 2)                 # no hover state (e.g. a half-visible image toolbar) in the shot
        self.pg.wait_for_timeout(300)
        self.pg.screenshot(path=str(path))
        if self.no_sidebar:
            self.pg.evaluate(SHOW_SIDEBAR)
            self.pg.wait_for_timeout(600)
        im = Image.open(path)
        im.save(path, optimize=True)            # lossless re-compression keeps OneDrive sync light
        self.saved.append(path)
        print(f"  saved {path.relative_to(ROOT)} ({path.stat().st_size / 1e6:.2f} MB)", flush=True)


def run(base: str, provider: str | None, reset: bool, only: set[str] | None, no_sidebar: bool = False) -> list[Path]:
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=2)
        s = Shooter(page, only, no_sidebar)
        page.goto(base)
        s.settle()
        if provider:                                                    # LLM provider in the sidebar
            page.locator('[data-testid="stSidebar"] [data-baseweb="select"]').first.click()
            page.get_by_role("option", name=re.compile({"ollama": "gemma4", "rules": "Rules", "gemini": "Gemini"}[provider])).click()
            s.settle()
        if reset:
            print("reset demo baseline ...", flush=True)
            page.get_by_role("button", name="Reset demo to baseline").click()
            page.get_by_role("button", name="Reset now").click()
            s.settle(300, extra_ms=2500)
            page.wait_for_timeout(4500)                                 # let the reset toast fade out
            for warm in ("Translation QA", "Validation"):               # warm-up: first loads are slow, later instant
                s.nav(warm)

        print("01 cockpit", flush=True)
        s.nav("Cockpit")
        s.shot("01_cockpit_baseline")

        print("02 knowledge graph", flush=True)
        s.nav("Knowledge Graph")
        s.shot("02_knowledge_graph")

        print("03-06 reg-watch", flush=True)
        s.nav("Reg-Watch & Impact")
        s.click(re.compile(r"^(Re-analyse|Analyse notice)"), timeout_s=400)
        s.top()
        s.shot("03_regwatch_delta")
        s.scroll_to("Impact - Knowledge Graph traversal")
        s.shot("04_regwatch_impact")
        s.click(re.compile(r"Approve CO-0001"))
        s.click(re.compile(r"Recompile & verify"), timeout_s=600)
        s.scroll_to("Result of change C1")
        s.shot("05_regwatch_recompiled")
        s.scroll_to("Redline gallery")
        s.shot("06_regwatch_redline")
        s.click(re.compile(r"Approve & release"))
        s.scroll_to("Human gates")
        s.shot("07_regwatch_released")

        print("08-11 prompt-to-label", flush=True)
        s.nav("Prompt-to-Label")
        s.click("No change order", exact=True)
        s.click(re.compile(r"^Interpret request"), timeout_s=400)
        s.click("Approved CO-0002", exact=True)
        s.click(re.compile(r"^Interpret request"), timeout_s=400)
        s.top()
        s.shot("08_prompt_decisions")
        s.click(re.compile(r"^Implement C2"), timeout_s=900)
        s.scroll_to("Result of change C2")
        s.shot("09_prompt_c2_result")
        s.click(re.compile(r"^Approve & release C2"))
        s.top()
        s.tab("GenAI phrase drafting (Author agent)")
        s.click(re.compile(r"^Draft warning"), timeout_s=400)
        s.click("US box", exact=True)
        s.scroll_to("PH-WARN")
        s.shot("10_genai_pending")
        s.click(re.compile(r"^RA: approve English"))
        for lg in ("DE", "FR", "IT", "ES", "JA"):
            s.click(lg, exact=True)
        for lab in ("US box", "JP box", "EU box"):
            s.click(lab, exact=True)
        s.scroll_to("PH-WARN")
        s.shot("11_genai_approved_previews")

        print("12 label inspector", flush=True)
        s.nav("Label Inspector")
        s.click("Use the demo file", exact=True)            # the same verification as dragging the PDF onto the page
        s.top()
        s.shot("12_inspector_defective_upload")

        print("13 translation qa", flush=True)
        s.nav("Translation QA")
        s.shot("13_translation_qa")

        print("14-15 validation", flush=True)
        s.nav("Validation")
        s.shot("14_validation_statistics")
        s.scroll_to("Per-class results")
        s.shot("15_validation_per_class")
        s.scroll_to("Throughput and scale projection")
        s.shot("16_validation_throughput")

        print("17-18 audit trail", flush=True)
        s.nav("Audit Trail")
        s.shot("17_audit_trail")
        s.tab("Tamper test (on a copy)")
        s.click("Run tamper test on a copy", exact=True)
        s.top()
        s.shot("18_audit_tamper_test")

        print("19 translation qa -> change C3", flush=True)
        s.nav("Translation QA")
        page.get_by_text("Linguist-corrected TJ-2026-031").click()
        s.settle()
        s.click(re.compile(r"^Implement C3"), timeout_s=900)
        s.click(re.compile(r"^Approve & release C3"))
        s.scroll_to("Change C3")
        s.shot("19_translation_c3_released")

        print("20 cockpit after the changes", flush=True)
        s.nav("Cockpit")
        s.shot("20_cockpit_after_changes")
        browser.close()
    print(f"{len(s.saved)} screenshot(s) in {time.perf_counter() - t0:.0f} s -> {OUT.relative_to(ROOT)}")
    return s.saved


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base-url", default="http://localhost:8501/")
    ap.add_argument("--provider", choices=["ollama", "rules", "gemini"], default=None,
                    help="LLM provider to select in the sidebar (default: the cockpit default)")
    ap.add_argument("--no-reset", action="store_true", help="do not reset the demo baseline first")
    ap.add_argument("--only", default="", help="comma-separated screenshot numbers to save, e.g. 01,13")
    ap.add_argument("--no-sidebar", action="store_true", help="hide the sidebar in every shot (slide crops)")
    a = ap.parse_args(argv)
    only = {x.strip().zfill(2) for x in a.only.split(",") if x.strip()} or None
    run(a.base_url, a.provider, not a.no_reset, only, a.no_sidebar)
    return 0


if __name__ == "__main__":
    sys.exit(main())
