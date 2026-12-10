"""Approved copy deck of a label variant - the blind check that ALL printed text is approved (LS-001 6.3).

A labeling reviewer proofreads artwork against the approved copy: every word on the label must come
from the approved phrase library or from master data. This module builds that copy deck for one
variant from master data only (never from a LabelSpec or Label-BOM):

* approved phrases of the variant's languages (status *approved* per language and, for GenAI drafts and
  approved phrase updates, text equal to the e-signed text); placeholders such as ``{rbp}`` or ``{np}`` are
  filled with THIS variant's master-data values (exact literals - "NP 8 atm" is not approved copy when PLM
  says 6 atm); a placeholder without a master-data value stays a number wildcard (none in the current library);
* PLM / RIM names and registration numbers, organisation names and address lines (MDM);
* variable data is masked only where it is attributed: values next to the REF / LOT / date symbols and the
  CE notified-body number (located by position, verified by 4.1, 4.2, 5.x, Art. 20), GS1 HRI tokens on the
  HRI lines of a decoded barcode (verified by GS1-HRI), dates preceded by an approved use-by / manufacture
  caption (verified by LS-001 5.2) and the label-control / revision token (4.6). A date or an HRI token
  anywhere else is NOT masked: it is unattributed text and fails this clause.

:func:`residue` removes every approved string from a line (longest first) and returns the pieces that are
neither punctuation nor a fragment of an approved string (a wrapped line holds a fragment of a phrase).
Whatever remains is text that nobody approved - e.g. an added claim "MR Safe - no MRI restrictions".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .evidence import squash

PUNCT = set(" ,.;:·・-–—/\\|()[]{}<>'\"!?*×+=　、。：（）／「」『』〔〕【】・～~")
PH_RX = re.compile(r"\{(\w+)\}")
SENT = ""                                  # placeholder sentinel (private-use character)
NUMBER = r"[0-9]+(?:[.,][0-9]+)?"
HRI_TOKEN = re.compile(r"\(\d{2,4}\)[^\s()]*")
CONTROL_TOKEN = re.compile(r"\bLBL-PB-\d{4}-(?:US|EU|JP)-[UBS]\b|(?<![\w-])v\d+(?:-[a-z]+)?\b")
SHORT = 4                                        # approved strings shorter than this are matched only whole


@dataclass
class Deck:
    """Approved strings of one variant (squashed: NFKC, no whitespace, case-folded)."""
    literals: list[str] = field(default_factory=list)          # removed wherever they occur (longest first)
    patterns: list[re.Pattern] = field(default_factory=list)   # phrases with placeholders (numbers wildcarded)
    short: set[str] = field(default_factory=set)               # accepted only as a whole remaining piece
    fragments: list[str] = field(default_factory=list)         # full strings a wrapped line may be part of

    def add_text(self, text: str | None) -> None:
        if not text:
            return
        key = squash(str(text))
        if not key:
            return
        if len(key) >= SHORT:
            self.literals.append(key)
        else:
            self.short.add(key)
        self.fragments.append(key)

    def add_template(self, text: str, values: dict) -> None:
        """A phrase with {placeholders}: filled with this variant's master-data values (exact literal); only a
        placeholder without a value becomes a number wildcard."""
        keys = PH_RX.findall(text)
        if all(k in values and values[k] not in (None, "") for k in keys):
            self.add_text(text.format(**values))
            return
        filled = PH_RX.sub(lambda m: str(values[m.group(1)]) if values.get(m.group(1)) not in (None, "") else SENT, text)
        self.fragments.append(squash(filled.replace(SENT, "")))
        parts = squash(filled).split(SENT)
        self.patterns.append(re.compile(NUMBER.join(re.escape(p) for p in parts)))

    def finish(self) -> "Deck":
        self.literals = sorted(set(self.literals), key=len, reverse=True)
        self.fragments = sorted(set(self.fragments), key=len, reverse=True)
        uniq = {p.pattern: p for p in self.patterns}
        self.patterns = [uniq[k] for k in sorted(uniq, key=len, reverse=True)]      # longest template first
        return self


def _values(md, rec, variant: dict) -> dict:
    t = md.plm["technical"]
    q = md.quantity(variant["sku"], variant["pack_level"])
    return {"diameter": rec.diameter_mm, "length": rec.length_mm, "usable_length": t["usable_length_cm"],
            "gw_in": t["guidewire_max_in"], "gw_mm": t["guidewire_max_mm"], "np": t["nominal_pressure_atm"],
            "rbp": t["rated_burst_pressure_atm"], "qty": q["qty"], "boxes": q.get("boxes", ""),
            "per_box": q.get("per_box", "")}


def build(md, rec, variant: dict, langs: list[str] | None = None) -> Deck:
    """Copy deck for ``variant`` (market, languages) from master data and the approved phrase library.
    ``langs`` restricts the phrases to these languages (EU language rows); organisation and product
    names are then left out."""
    deck = Deck()
    values = _values(md, rec, variant)
    row_mode = langs is not None
    if langs is None:
        langs = list(variant["languages"]) + (["xx"] if variant["market"] == "EU" else [])
    for pid, ph in md.phrases.items():
        for lg, text in (ph.get("text") or {}).items():
            if lg not in langs and not (pid == "PH-SPECIMEN" and not row_mode):
                continue
            if ph.get("status", {}).get(lg, "approved") != "approved" or not text:
                continue
            (deck.add_template(text, values) if PH_RX.search(text) else deck.add_text(text))
    if not row_mode:
        o = md.orgs
        mfr, ar, mah = o["manufacturer"], o["eu_authorised_representative"], o["jp_marketing_authorisation_holder"]
        for s in [mfr["name"], *mfr["address_lines"], ar["name"], *ar["address_lines"], mah["name_ja"],
                  mah["address_ja"], mah.get("name_en"), mah.get("address_en"), md.plm["trade_name"],
                  md.rim["JP"].get("sales_name_ja"), md.rim["JP"].get("sales_name_en"),
                  md.rim["JP"].get("approval_number"), md.rim["JP"].get("classification_ja")]:
            deck.add_text(s)
    return deck.finish()


def strip_variable(text: str, mask_hri: bool = False, dates: tuple | list = ()) -> str:
    """Remove ATTRIBUTED variable-data tokens that other clauses verify: GS1 HRI tokens (only on the HRI lines
    of a decoded barcode), the given captioned dates (verified against ERP) and the label control / revision."""
    if mask_hri:
        text = HRI_TOKEN.sub(" ", text)
    for raw in dates:
        text = text.replace(raw, " ")
    if "LBL-" in text:
        text = CONTROL_TOKEN.sub(" ", text)
    return text


def residue(text: str, deck: Deck, mask_hri: bool = False, dates: tuple | list = ()) -> list[str]:
    """Pieces of ``text`` that are not approved copy (empty list = every word is attributed)."""
    s = squash(strip_variable(text, mask_hri, dates))
    if not s:
        return []
    for rx in deck.patterns:
        s = rx.sub("\x00", s)
    for lit in deck.literals:
        if lit in s:
            s = s.replace(lit, "\x00")
    bad = []
    sep = "".join(PUNCT - {".", "。"})
    for piece in s.split("\x00"):
        p = piece.strip("".join(PUNCT))
        if not p or all(ch in PUNCT for ch in p) or p in deck.short:
            continue
        # a wrapped line carries a fragment of an approved string - but a line never wraps inside a sentence
        # right after a full stop, so a sentence-final stop is kept: a truncated sentence is not a fragment
        frag = piece.lstrip("".join(PUNCT)).rstrip(sep)
        if any(frag in f for f in deck.fragments):
            continue
        bad.append(p)
    return bad
