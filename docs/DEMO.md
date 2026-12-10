# LabelTwin Studio — recording the 75-second demo

The live-demo part of the Round-2 video (0:52–2:07 of 3:00), recorded in **LabelTwin Studio** with the
**Gemini API (cloud)** as the language model. Every screen shows **synthetic demo data**; say so once, in beat 1.
The spoken words are in `Round2/LabelTwin_Video_Script.md` (generated from `_deck_source/build/script.py`; both are team files, not in this package); this
page is the click path, the waits and the on-screen text the narration relies on.

## Before you record (not part of the 75 s)

1. **Free the laptop.** Close other heavy programs and pause OneDrive syncing for this folder. Nothing else may
   write to `out/`. *Recompile & verify* takes 8–14 s of machine time on an idle laptop (7.7–13.6 s in our runs) and
   more than twice that on a busy one (34 s measured while other jobs ran).
2. **Gemini key.** `web/.env` holds `GEMINI_API_KEY`. Never open that file on screen, never zip or upload it.
3. **Start the Studio** from `LabelTwin_PoC`: `.\start_studio.ps1 -Prod -Theme light` (production build: faster
   page switches, no dev overlay; the build takes 1–2 minutes on every start). The script reuses whatever already
   runs on ports 3000 and 8765, so close any API or Studio left running from an earlier session first: a fresh start
   loads the latest code.
4. **Window.** Chrome, maximised, on the 1920 × 1200 laptop at 125 % Windows scaling: the page is about
   1536 × 820, the size the layout was checked at. Light theme, as in the deck's screenshots: `-Theme light` in
   step 3 opens it (without it the script opens the dark theme); the sun / moon button in the top bar switches.
5. **Reset.** Top bar → **Reset demo** → confirm. The Cockpit then shows *EU labels in force · ISO 15223-1:2021 ·
   EC REP*, *Ledger intact · 94 records* and changes C1–C3 open.
6. **Model.** The top-bar chip must read **Model · Gemini 3.5 Flash-Lite · cloud** with a green dot. If it is amber
   (key rejected, quota used up, not answering), open the chip and pick another Gemini model that shows a speed,
   or record with **Gemma 4 12B (local)** and change the narration (see *What not to say*). Do not click
   **Re-check** just before recording: it sends about 11 requests and takes about 20 s.
7. **Warm up.** Wait about 5 s after the API is up (it warms the Cockpit's caches in the background), then open
   each page once from the sidebar: Cockpit, Reg-Watch, Knowledge graph, Label Inspector, Prompt-to-Label, Audit
   trail. The Cockpit then paints in about 1 s with all 45 thumbnails by 2 s, and every later page switch takes under
   a second. Do not click Analyse, Approve, Draft or Run during the warm-up (they change the state); if you did,
   reset again.
8. **Recorder.** OBS Studio or the Xbox Game Bar (Win + Alt + R), 1080p, 30 fps or more, notifications off. Record
   each beat as its own take if that is easier, but always in the order below from one reset.

## Waits

Measured on 7 Dec 2026 with Gemini 3.5 Flash-Lite, each walk from a fresh copy of the baseline state (the last runs
after the final fixes; runs on a busy laptop were up to twice as slow). Model times are the *model N s* pills on
screen. Gemini's own time varies with Google's load: one evening analysis took 5.1 s instead of 1.5 s, and once Google
answered *busy* (see *Fallbacks* below).

| Step | Click → result on screen | Of which model / machine | In the edit |
|---|---|---|---|
| Sidebar page switch (after the warm-up) | 0.4–1.0 s | — | keep |
| **Analyse notice** RW-001 | 1.7–2.5 s (toast 1.7 s, validated delta 1.9 s) | model about 1.5 s | keep |
| Impact map settles on *15 of 45* | about 2–3 s more | graph query 1.6 ms | keep |
| **Sign & approve CO-0001** | about 0.5–0.8 s | — | keep |
| **Recompile & verify 15 labels** (C1) | 9–16 s idle with live per-step progress, up to 45 s busy | machine 7.7–13.6 s idle | speed-ramp if over 10 s |
| **Use the demo file** (Label Inspector) | verdict 1.3–2.7 s, all cards 2.4–3.7 s | engine 0.26–0.66 s | keep |
| **Draft warning** (GenAI) | 2.2–3.7 s until the six tiles are in | model about 1.5 s | keep |
| **Run on a copy** (tamper test) | about 3 s (deliberate animation) | 4.9 ms | keep |

## Click path (8 beats, 75 s)

Times are final-video times and match the script. Text in *italics* is what the screen shows.

| Time | Beat and clicks | What the viewer must see |
|---|---|---|
| 0:52–1:00 | **1 · Cockpit** (start here, warmed up) | *45 medical-device labels compiled from master data and regulations as code — each one verified blind*; portfolio wall *US 15/15 PASS · EU 15/15 PASS · JP 15/15 PASS*; *Latest versions verified 45 / 45*; *Audit ledger INTACT · 94 records*; the *Synthetic demo data* badge |
| 1:00–1:09 | **2 · Reg-Watch**: sidebar **Reg-Watch** (notice RW-001 is preselected) → **Analyse notice** | before the click, *Analyse notice · Gemini 3.5 Flash-Lite · cloud* and *About 3 s*; after: toast *RW-001 analysed · Symbol version change* (3 s), *Validated rule delta*, EC REP → EU REP, *5.1.2 · EU Amd 1:2025*, *Effective 2026-06-17*, *EC REP until 2031-06-16 to be confirmed by RA*, *Basis* (Gemini words it differently from run to run: *ISO 15223-1:2021/Amd 1:2025*, sometimes with *Commission Implementing Decision (EU) 2026/1231*); pills *LLM: Gemini 3.5 Flash-Lite · Gemini API (cloud)*, *model 1.5 s* (the model call), *JSON schema valid*, *rule checks passed*, *confidence high*; *Rule packs agree — EU-MDR 1.2.1 encodes 2031-06-16*; footer *read by Gemini · cloud · total 1.5 s* |
| 1:09–1:18 | **3 · Impact** (same page; wait for the map to settle) | *IMPACT · KNOWLEDGE-GRAPH TRAVERSAL*, *15 of 45 labels affected · EU only*, *US 0/15 · EU 15/15 · JP 0/15*; the chain *Notice RW-001 → Symbol 5.1.2 → Element authorised_rep → Labels × 15* and *1.6 ms graph query* (no language model); in the required actions below: *13,750 labels on hand may be used up until 2031-06-16* — no scrap |
| 1:18–1:31 | **4 · Approve, rebuild, redline**: **Approve CO-0001** → tick *I have reviewed the evidence and approve* → **Sign & approve CO-0001** → **Recompile & verify 15 labels** → scroll to the **Redline gallery** | dialog footer *Simulated e-signature for the prototype — no identity verification or re-authentication*; toast *CO-0001 approved · RA e-signature recorded · ledger #95*; while it runs, the live lines *Design agent: 15 / 15 new label versions compiled* and *Verify agent (blind): 15 / 15 new versions verified*; toast *Change C1 implemented · 15 × v2 · 15 PASS* with its machine time; result *Released v1 labels 15 may stay in use until 2031-06-16 (to be confirmed by RA) · company policy: new prints use EU REP*; the header now shows *EU REP · v2 awaiting release*; redline of PB-3015 · Box at rest shows v2 (EU REP), with the magnified inset *v1 · EC REP* → *v2 · EU REP*; *Barcodes GS1 data unchanged* |
| 1:31–1:40 | **5 · Knowledge graph**: sidebar **Knowledge graph** (opens on *MTC-PB-3015 · EU · Box v2* › *authorised_rep*) | *Why authorised_rep is on MTC-PB-3015_EU_BOX v2*: *Required by MDR Annex I 23.2(d)*, *Renders 5.1.2 · EU REP · ISO 15223-1:2021+A1:2025*, *Not on this label 5.1.2 · EC REP · ISO 15223-1:2021*; *v2 is not e-signed yet — the latest signatures released an earlier version*; the graph from clause to element to symbol to label |
| 1:40–1:52 | **6 · Label Inspector**: sidebar **Label Inspector** → gold **Use the demo file** | *FAIL · Non-compliance found*, *8 clause findings in 5 problem areas*; the line *Demo file: its 4 planted errors explain 7 of the 8 clause findings; E is a company-policy flag*; review cards A *CE marking* (MDR Art. 20(5)), B *Language coverage* (MDR Art. 10(11) +2), C *Barcode text (HRI)* (GS1 GenSpecs · HRI rules), D *Date format* (EN ISO 15223-1:2021 5.1.3 / 5.1.4 +1), E *Symbol version* (LS-001 6.1 · company policy); the annotated proof with pins A–E beside the marks they flag; footer *Recorded in the ledger as #130 verify* |
| 1:52–2:01 | **7 · GenAI draft**: sidebar **Prompt-to-Label** → tab **GenAI phrase drafting** (request prefilled: *Add a warning not to use the catheter with power injectors.*) → **Draft warning**; optional: **US box** | toast *PH-WARN-POWER-INJECTORS drafted · Six languages PENDING — nothing prints until RA and linguists sign*; *Do not use the balloon catheter with power injectors.*, *Pending RA approval*, *0 of 6 signed*, the language tiles *PENDING*; pills *LLM: Gemini 3.5 Flash-Lite · Gemini API (cloud)*, *model 1.5 s*, *JSON schema valid*, *rule checks passed*; US box: *REFUSED · Only approved phrases can be compiled* |
| 2:01–2:07 | **8 · Tamper test**: sidebar **Audit trail** → tab **Tamper test on a copy** → **Run on a copy** | *Tampering detected*, *First bad record #92 · 1 problem · found by the content hash*, the forged field *− QA reviewer (simulated) + QA manager (forged)*; *Ledger file · Intact · re-verified after the test* |

### Take hygiene

- **One reset, this order.** The Inspector shows *8 clause findings in 5 problem areas* only after C1 and before C3.
  Implementing C3 on Translation QA adds a ninth finding; Inspector before C1 shows seven.
- **One draft per reset.** A second **Draft warning** of the same request is rejected as a duplicate and the rules
  engine drafts instead; the card then says *deterministic rules (fallback)*. Reset before a retake.
- **Fallbacks.** If any pill says *deterministic rules (fallback)* or *Gemini 3.5 Flash-Lite (cloud) not used: …*,
  Gemini did not answer and the rules engine did. The narration says Gemini, so do not keep that take. On Reg-Watch,
  click **Re-analyse** (allowed until CO-0001 is signed). In the final check Google first answered *busy* (HTTP 503):
  the top-bar chip said *Google busy* and the rules answered after 8.5 s. The second try took 1.6 s. Each extra
  analysis adds a ledger record, so later record numbers move up by one (approval #96, Inspector #131). On the other
  pages, reset and retake. A slow answer (the *model N s* pill well above 2 s) is Google's load, not an error: keep
  it, or reset and retake if the wait hurts the edit.
- **Draft wording varies.** Gemini words the drafts differently on every run, and a translation can be odd (one German
  draft said *Injektorpumpen*). That is why every translation stays *PENDING* until a linguist signs: say so if asked.
- **Stop before release.** The video ends before gate 3 (RA + QA release). The new EU REP labels are proposed and
  verified, not released or in force: never say they are.
- **Recompile wait.** The narration says "under fifteen seconds". If the result shows 15 s or more of machine time,
  the laptop was busy: close what is running and retake.

### Optional extras (only if the edit has room)

- **Translation QA**: vendor return *Blocked · 10 errors*, termbase card *Nenn-Berstdruck → Nennberstdruck*, and
  **Explain for the linguist** (Gemini; advisory, findings unchanged).
- **Prompt-to-Label refusal**: chip **No change order** → **Interpret** → *REFUSED · No change order referenced*.
- **Validation**: *1,620 / 1,620 critical caught*, *0 / 270 false alarms*, gate met at label level, not yet at
  artwork level.
- **Model menu** (top-bar chip): each Gemini model on the key with its measured speed, Gemma 4 12B on this machine,
  Rules only.

## Narration

Use the timed script in `Round2/LabelTwin_Video_Script.md`; Durgesh speaks 0:43–2:07.

## What not to say

- Not "100 % accurate" or "missed none" without the scope: the numbers come from synthetic, in-distribution labels
  rendered by LabelTwin itself; the go-live gate is met at label level only (at artwork level, 45 clean artworks give
  a 6.44 % false-alarm bound). Before its fixes, the second QA pass blocked only 3 of 9 new defect types.
- Not "local" or "private" for Gemini: it is a cloud API, used here because the data is synthetic. Gemma 4 12B on
  Ollama is the local model. If you record with Gemma or the rules engine, say that instead.
- Not "the date format violates MDR 23.2(i)": 23.2(i) asks for year and month; the ISO 8601 format comes from the
  harmonised standard EN ISO 15223-1, clause 4.2 c) (dates next to symbols 5.1.3 / 5.1.4), and our company standard.
- Not "legal basis": each finding carries its **basis** (regulation, harmonised standard, GS1, company standard,
  company policy, risk control). The EC REP finding is company policy, not a regulatory non-compliance.
- Not "Part 11 compliant": the e-signatures are simulated; the ledger is **tamper-evident** (hash-chained and
  anchored in a second local file), not externally time-stamped.
- Not "regulatory advice": the rule packs are simplified encodings; the JP pack must be validated by JP RA. The
  EC REP date (presumption of conformity until 16 June 2031) comes from Implementing Decision (EU) 2026/1231 as
  corrected on 22 June 2026 and must be confirmed by RA. After that date EC REP no longer conforms to a harmonised
  standard, which MDR Annex I 23.1(h) requires of symbols (RA to confirm).
- Six languages (EN, DE, FR, IT, ES, JA), never "24 languages".
- Not "released" or "in force" for the new EU REP labels in this take (see *Stop before release*).

## Screenshots for the deck

Studio screenshots for slide 8 (light theme, 1536 × 820 at 2× scale) are taken from the same click path after a
reset: the Label Inspector result of the demo file, the Reg-Watch impact (15 of 45) and the redline inset (the
last two cropped to 2.4 : 1; the redline crop ends above the compare handle, which sits on its own track below the
label). They are saved in `_deck_source/assets/poc/` as `shot_inspector.png`, `shot_impact.png` and
`shot_redline.png`. The older Streamlit cockpit (`python -m streamlit run app.py`) still works as a fallback; its
screenshot script is `python tools/screenshots.py --no-sidebar`.
