# Demo upload - deliberately defective EU label (SYNTHETIC)

`EU_BOX_MTC-PB-3015_defective_DEMO.pdf` / `.png`: artwork for MTC-PB-3015_EU_BOX (lot 26J0418, symbol pack ISO 15223-1:2021, i.e. EC REP),
edited to contain these seeded artwork errors (presenter notes - the verifier never reads this file):

1. Italian language block missing (MDR Art. 10(11) language coverage, LS-001 4.1; the RBP warning of risk control RC-003 is missing in Italian)
2. HRI shows lot 26J0481 but the DataMatrix encodes 26J0418 (GS1 HRI rule)
3. use-by date printed 18.10.2029 instead of 2029-10-18 - the value is right and year and month are unambiguous (MDR 23.2(i) passes), the FORMAT is wrong: EN ISO 15223-1:2021 5.1.4 (ISO 8601 next to the symbol) and LS-001 5.1
4. CE marking without the notified-body number (MDR Art. 20(5))

The four errors show up as about ten clause findings, grouped by the Label Inspector into four problem areas
(language block, date field, HRI, CE marking): one artwork error can break several clauses.

State-dependent extra findings (correct behaviour): after change C1 (EU REP adopted) the inspector also
reports EC REP as a company-policy deviation (EC REP keeps the presumption of conformity until 2031-06-16;
the reference of EN ISO 15223-1:2021 is withdrawn from 2031-06-17) - not as a regulatory non-compliance;
after change C3 (RBP warning v2 approved) it reports the v1 warning text as no longer matching the approved
phrase library (LS-001 6.3, risk control RC-003).

The `.png` is the same artwork as a raster WITHOUT a text layer. With no OCR engine installed the
inspector runs only the pixel, symbol and barcode checks (incl. 'nothing printed right of the CE marking')
and reports every text check as NOT CHECKED: the regulatory status is INCONCLUSIVE for the text content,
the verdict FAIL comes from the pixel finding (CE marking without notified-body number). It never says
'no regulatory non-compliance found' while checks were not run. Use the PDF for the full demo.

Encoded UDI: (01)10614141030153(11)261018(17)291018(10)26J0418
