# AA alkaline cell — extracted parameter data (tier-C guidance)

Extracted 2026-12-03 from user-supplied PDFs in `~/R-new/`.
pdftotext OCR noise is cleaned where legible; dubious digits are
flagged `[?]`.  Units as published (cgs).  Sources: see
`docs/electrochem-references.md`.

## Podlaha & Cheh 1994, JES 141(1) 15 — Part V base parameter set

Reference cell: Duracell AA, discharges at 1 / 0.75 / 0.5 A.

### Table I — geometric parameters [cm]

| parameter | value | meaning |
|---|---|---|
| L    | 4.15 | cell height |
| r_ac | 0.09 | anode current collector (nail) radius |
| r_a  | 0.43 | anode–separator interface |
| r_s  | 0.45 | separator–cathode interface |
| r_c  | 0.66 | cathode current collector (can) radius |

(Region thicknesses implied: anode 0.34, separator 0.02, cathode
0.21 cm — cf. CET 2022's 0.361/0.025/0.230 for a different cell.)

### Table II — physical parameters

| parameter | value |
|---|---|
| a_a (specific surface area anode) | 50.0 1/cm |
| C_OH− initial | 0.007 mol/cm³ (7 M KOH) |
| C_Zn(OH)4²− initial | 0.00053 mol/cm³ |
| D_H+ [?label] | 6×10⁻¹⁰ cm²/s [?] |
| D_solid,cathode | 6.9×10⁻⁶ [?units/digits] |
| E⁰ reference | 1.34 V |
| (separator-related) | 0.0063 [?] |
| i0_ref,anode | 0.06 A/cm² |
| i0_ref,cathode | 2.0×10⁻⁷ A/cm² |
| K_KOH (mass transfer) | 0.003 cm/s |
| K_K2Zn(OH)4 (mass transfer) | 0.001 cm/s |
| k_x precipitation rate const | 0.9 cm/s [?] |
| K_eq precipitation constant | 0.0232 mol/cm³ [?units] |
| n (electrons) | 2 |
| Q0 capacity | 3.6 A·h [?digits] |
| r0 particle outer radius | 20 µm [?] |
| t_OH− (KOH electrolyte) | 0.78 |
| t_OH− (KOH + K2Zn(OH)4 electrolyte) | 0.74 |
| t_Zn(OH)4²− | 0.04 |
| V_KOH molar volume | 17.8 cm³/mol |
| V_K2Zn(OH)4 | 67.0 cm³/mol |
| V_MnO2 | 17.29 cm³/mol |
| V_MnOOH | 20.45 cm³/mol |
| V_H2O | 18.07 cm³/mol |
| V_Zn | 9.15 cm³/mol |
| V_ZnO | 14.51 cm³/mol |
| W active mass | cathode 8.9 g [?], anode 3.71 g |
| alpha transfer coeff | cathode 0.9, anode 0.9 [?] |
| alpha second | cathode 0.5, anode 0.25 |
| ε_a anode porosity | 0.74 [?] |
| ε separator | 0.251 [?] |
| ε_ZnO initial | 0.009 |
| ε_Zn initial | 0.8 [?] |
| ε_s separator porosity | 0.8 [?] |
| ε cathode | 0.24 [?] |
| ρ_MnO2 | 3.4 g/cm³ [?] |
| σ_cathode matrix conductivity | 19.8 (Ω·cm)⁻¹ |
| σ_Zn | 1.83×10⁵ (Ω·cm)⁻¹ |
| σ_ZnO | 0.01 (Ω·cm)⁻¹ |
| σ_separator matrix | 1.06×10⁴ [?units/digits] |

OCR quality of Table II is poor — treat every value as needing
verification against the printed PDF before curation.  Rows marked
`[?]` are guesses from garbled digits.

### Table III — binary system correlations (KOH–H2O)

Solution conductivity (S/cm, c in mol/cm³):
```
K = 0.31057 + 13.388·c + 2.8905×10⁴·c² − 4.8581×10⁵·c³ + 2.1437×10⁷·c⁴   [?exponents]
```
Diffusion coefficient:
```
D_KOH = exp[−10.464 − 0.411·(c/…) + 2.9182×10⁻¹·c − 0.091543·c² + 5.9489×10⁻³·c^(5/2)?]   [garbled — verify]
```
Activity coefficient: polynomial-in-ionic-strength form, constants
per Debye–Hückel fit (see printed Table III; also Northeastern
thesis Tables 3–7 for the cleaner retypeset versions).

### Table IV — ternary system correlations (KOH–K2Zn(OH)4–H2O)

Zincate solubility (piecewise in OH− concentration, mol/cm³):
```
c_OH− ≤ 2.1×10⁻³:                c*_Zn(OH)4²− = 1.0×10⁻⁶ [?]
2.1×10⁻³ < c_OH− < 9.0×10⁻³:    c* = −2.1×10⁻⁴ + 9.75×10⁻²·c_OH− + 1.25·c_OH−²
c_OH− ≥ 9.0×10⁻³:               c* = 1.0×10⁻⁴ + 3.0×10⁻²·c_OH− + 5.0·c_OH−²
```
Conductivity (piecewise):
```
c ≤ 1.5×10⁻³:          K = 0.03655 + 195.34·(c − 1.513×10⁻⁴)
1.5×10⁻³ < c < 3.7×10⁻³: K = 0.3 + 134.10·(c − 1.5×10⁻³)
3.7×10⁻³ < c < 9.0×10⁻³: K = 0.6572·cos[π/2·(c − 0.00645)/0.0105]  [garbled — verify]
c > 9.0×10⁻³:          K = 0.61 − 57.805·(c − 0.009)
```
Activity coefficients:
```
ln γ_KOH = 1.1762·√I/(1 + √I) + 0.26·(m_OH + m_zincate) − 0.01425·m_zincate  [garbled]
ln γ_K2Zn(OH)4 = −1.158·√I/(1 + √I) + 0.13 − 0.0095·(m_OH + 4·m_zincate)² [garbled]
I = ½ Σ z_i² m_i
```
Density: ρ = 1 + 46.70·c_OH − 625.90·c²_OH + 128.475·c_zincate − 401.68·c²_zincate [?]

### Table V — heat-transfer parameters

| parameter | value |
|---|---|
| T_A ambient | 298.2 K |
| ΔH_rxn precipitation | −2.023×10⁴ J/mol |
| C_p heat capacity per area | 13 J·K⁻¹·cm⁻² [?] |
| β thermal expansion | 0.00293 K⁻¹ |
| k air thermal conductivity | 2.95×10⁻⁴ W·cm⁻¹·K⁻¹ |
| ν kinematic viscosity air | 0.189 cm²/s |
| Pr | 0.7 |

## Zhang & Cheh 1999, JES 146(10) 3566 — Part IX sensitivity results

Method: rigorous sensitivity equations (DAE system differentiated
w.r.t. parameters) solved simultaneously with the cell model — NOT
finite-difference perturbation.  AA reference: radius 0.66 cm,
height 4.15 cm, 1 A discharge.

**Ranking of average relative sensitivity of closed-circuit
potential (Fig. 3):**

1. **L_eff effective discharge length** and **I discharge current**
   dominate by far.
2. Particle size and active-material amounts (geometrical), then
   charge-transfer parameters — smaller but noticeable.
3. All remaining parameters — little average influence.

Key quantitative findings:

- Relative average sensitivity of CCP to L_eff ≈ 60%; nail length
  ≈ 70% of cell physical length; the 1-D model carries ~9% average
  uncertainty from this alone.  L_eff = geometric mean of cell
  length and nail length (model fix, trial-and-error fitted).
- CCP sensitivity to I: at 0.75 h, −20.5 V/A [?sign] with nominal
  CCP 0.98 V — a 10% current fluctuation at 1 A drops CCP from
  0.98 to 0.93 V; sensitivity grows toward end of discharge.
- i0_ref,cathode: low *average* sensitivity but significant
  *transient* effect early in discharge — the paper's caution:
  average rankings hide transient/spatial importance.

Parameter categories analysed: physical (i0 a/c, precipitation
threshold j, D_K2Zn(OH)4, D_H+, mass-transfer coeffs, k_x, a_a,
a_s, transference numbers, transfer coefficients, cathode matrix
conductivity), geometrical (L_eff, r_acc, r_a, r_s, r_c),
operational (I).

## ChemElectroChem 2024 — image-only PDF

`pdftotext` yields only watermarks — the PDF is scanned/image-only.
Options: OCR with `ocrmypdf`/`tesseract` if needed, or rely on the
supporting-information Table S4.  Values already noted in
`electrochem-references.md`: cathode i0 → 1×10⁻⁴ A/cm², H+
diffusivity → 1×10⁻⁷ cm²/s (high-uncertainty fits).

## Curation notes

- Table II values must be verified against the printed PDF (pages
  19–20 of the Podlaha paper) before becoming library constants —
  the scan quality makes digits unreliable.
- The piecewise correlations of Table IV are exactly the kind of
  relation that needs equation-level authoring (no piecewise
  construct in the expression language yet — max/min already
  refused in differentiation; a piecewise/clip construct is a
  design gap to raise).
- Zhang99's ranking tells the curation priorities: geometry and
  operating parameters dominate; kinetic parameters matter mostly
  transiently — capture provenance accordingly.
