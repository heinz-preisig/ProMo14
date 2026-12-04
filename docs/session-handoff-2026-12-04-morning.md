# Session handoff — morning 2026-12-04

**Mao & White 1992 and Kriegsmann & Cheh (zincate) 1999 are extracted
and visually verified; five new DataSource artefacts are authored and
persisted.**  This is an append-only record; it does not rewrite the
evening handoff of 2026-12-03.

## New literature in the Dropbox folder (all verified readable)

- `Mao_1992_J._Electrochem._Soc._139_1105.pdf` — Mao & White, Zn/air
  primary cell.  Citation corrected: it is a **Zn/air** paper, JES
  139(4) 1105–1113, DOI 10.1149/1.2069348.
- `Kriegsmann_Che_1999.pdf` — zincate equilibrium, JPS **84** 52–62.
- `Kriegsmann_Che_1999_2.pdf` — cathode porosity, JPS **77** 127–135.
- `Kriegsmann_Che_1999_3.pdf` — cathode interfacial area, JPS **84**
  114–125.
- `Buckley_2024_J._Electrochem._Soc._171_116503.pdf` — Butler–Volmer
  revisited, OPEN ACCESS, DOI **10.1149/1945-7111/ad8f01** (an initial
  wrong DOI guess was corrected in the store before persisting).

## Extractions completed (docs/aa-cell-data.md)

- **Mao & White 1992** — Table I verified glyph-by-glyph.  Corrections
  vs naive OCR: `a0 = 1.0×10³` cm²/cm³ (not 10⁴); `ke = 0.175×10³`
  cm³/mol; `C1⁰ = 2.3811×10⁻⁴`; z2 = −1.  Elementary Butler–Volmer
  (Eq 15) vs the Podlaha/Bockris non-elementary form — both recorded.
  The linear zincate equilibrium `C1,e = 0.1·C2` is the expression
  Kriegsmann criticizes.  Most kinetic parameters are †/‡ fitted, not
  measured — provenance fidelity must say so.
- **Kriegsmann & Cheh 1999 (zincate)** — the key curation target,
  Eq (4): `c1,eq = −9.25×10⁻⁵ + 0.0974·c2 − 3.11·c2² + 951·c2³
  − 2.86×10⁴·c2⁴`, polynomial fit of Kordesch's ZnO solubility.
  Numerically sanity-checked at 7 M KOH (6.94×10⁻⁴ mol/cm³).
  **The Table II K_eq unit caveat is now analysed**: Eq (3)
  `c1,eq = c2²/K_eq` requires K_eq in mol/cm³ — the Table II print is
  dimensionally consistent, the List of Symbols `(mol/cm³)²` is not.
  Butler–Volmer Eq (12) verified: forward exponents (+0.06, +2.59),
  backward (0.94, −0.92).

## New persisted provenance state

DataSource artefacts (API-only, saved to `data/*.trig`):

- `source-mao-1992` — locations `#tableI`, `#eqs15-22` (both Verified)
- `source-kriegsmann-1999-zincate` — locations `#eq4`, `#eq12`
  (Verified)
- `source-kriegsmann-1999-porosity`, `source-kriegsmann-1999-area` —
  metadata only, no locations yet
- `source-buckley-2024` — CC BY-NC-ND licence recorded

No library records curated yet, so no `promo:provenance` links —
extraction notes live in `docs/aa-cell-data.md` only.

## Open items unchanged / new

- **Piecewise-expression ruling still the semantic blocker** — and
  this morning's extraction adds a second instance: Rp < 0 forbidden
  (forward-only precipitation) is a clip semantic, and the c1→0
  ternary→binary transition singularity is a modelling-representation
  question, both noted in `aa-cell-data.md`.
- Porosity and interfacial-area Kriegsmann papers not yet extracted.
- ChemElectroChem 2024 still not OCR'd; Supporting Info Table S4
  should be downloaded (separate free file).
- Zhang & Cheh 1999 still notes-only; a Zhang DataSource artefact is
  not yet authored.
- Open-access downloads still unfetched: Northeastern thesis, Castro
  2022, MDPI Batteries 2024.

## Addendum — late morning: remaining Kriegsmann papers extracted

Commit `65b3166`.  Both follow-up papers extracted and verified:

- **Porosity paper (JPS 77)** — its Table 1 is the most complete
  single-source AA base-case list: `r_ac = 0.09/0.43/0.45/0.66 cm`,
  `w_act = 8.39 g` cathode / 3.71 g anode, porosities ε_a⁰ 0.74 /
  ε_s⁰ 0.8 / ε_c⁰ 0.24, `σc = 19.8 Ω⁻¹cm⁻¹`, `Q = 0.308 Ah/g-MnO2`,
  `f⁰ = 0.00631`; Tye equation E0 = 1.34 V at f = 0.5.  Optimization
  tables 3–5 transcribed.
- **Interfacial-area paper (JPS 84)** — kc=50 revision producing
  `a_c⁰ = 6.03×10⁴ cm⁻¹` documented with the full scan table; note it
  is a model-consistent compromise ~40× below the EMD literature
  high end — fidelity must be `Fitted`, not measured.  Eq (6)
  conversion-factor placement corrected against print.

Locations authored + persisted: porosity `#table1`, `#tables3-5`;
area `#table1`, `#table2` — all Verified.  All five Kriegsmann/Mao
extractions in `docs/aa-cell-data.md` are now visual-verification
grade.  Main is 3 ahead of origin, unpushed.
