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
| a⁰_a — initial specific interfacial area, anode | 50.0 cm⁻¹ |
| C⁰_OH− — initial hydroxyl concentration | 0.007 mol/cm³ |
| C⁰_Zn(OH)4²− — initial zincate concentration | 0.00053 mol/cm³ |
| D_H+ — proton diffusion coefficient | 6×10⁻¹⁰ cm²/s |
| D_b,b — printed symbol; potassium zincate diffusion coefficient (cf. Fig. 22) | 6.9×10⁻⁶ cm²/s |
| E₀ — reference potential | 1.34 V |
| f⁰ — initial extent of discharge | 0.0063 |
| i₀,ref,a — reference exchange current density, anode | 0.06 A/cm² |
| i₀,ref,c — reference exchange current density, cathode | 2.0×10⁻⁷ A/cm² |
| K⁰_KOH — mass-transfer coefficient | 0.003 cm/s |
| K⁰_K2Zn(OH)4 — mass-transfer coefficient | 0.001 cm/s |
| k⁰_x — precipitation rate constant | 0.005 cm/s |
| K_eq — precipitation equilibrium constant | 0.0232; see unit caveat below |
| n — number of points compared in sensitivity analysis | 236 |
| Q₀ — capacity | 2.59 A·h |
| r₀ — particle radius | 20 µm |
| t^v_OH− — KOH electrolyte | 0.78 |
| t^v_OH− — KOH + K2Zn(OH)4 electrolyte | 0.74 |
| t^v_Zn(OH)4²− | 0.04 |
| V̄_KOH — partial molar volume | 17.8 cm³/mol |
| V̄_K2Zn(OH)4 — partial molar volume | 67.0 cm³/mol |
| V̄_MnO2 — partial molar volume | 17.29 cm³/mol |
| V̄_MnOOH — partial molar volume | 20.45 cm³/mol |
| V̄_H2O — partial molar volume | 18.07 cm³/mol |
| V̄_Zn — partial molar volume | 9.15 cm³/mol |
| V̄_ZnO — partial molar volume | 14.51 cm³/mol |
| W — active mass | cathode 8.39 g, anode 3.71 g |
| α_a — anodic transfer coefficient | cathode reaction 0.5, anode reaction 0.75 |
| α_c — cathodic transfer coefficient | cathode reaction 0.5, anode reaction 0.25 |
| ε⁰_a — initial anode porosity | 0.74 |
| ε⁰_Zn — initial zinc volume fraction | 0.251 |
| ε⁰_ZnO — initial zinc-oxide volume fraction | 0 |
| ε⁰_Hg — initial mercury volume fraction | 0.009 |
| ε⁰_s — initial separator porosity | 0.8 |
| ε⁰_c — initial cathode porosity | 0.24 |
| ρ_MnO2 | 3.4 g/cm³ |
| σ_cathode — cathode matrix conductivity | 19.8 (Ω·cm)⁻¹ |
| σ_Zn — zinc conductivity | 1.83×10⁵ (Ω·cm)⁻¹ |
| σ_ZnO — zinc-oxide conductivity | 0.01 (Ω·cm)⁻¹ |
| σ_Hg — mercury conductivity | 1.06×10⁴ (Ω·cm)⁻¹ |

Table II was visually checked on 2026-12-03 against a 400-dpi render
of printed page 19 (PDF page 6).  Important corrections from the
original OCR extraction: `k⁰_x = 0.005` (not 0.9), `Q₀ = 2.59` (not
3.6), `W_cathode = 8.39` (not 8.9), anode-reaction `α_a = 0.75` (not
0.9), `n = 236` is the sensitivity-analysis comparison count (not an
electron count), and the final conductivity/volume-fraction rows are
mercury (`Hg`), not separator-matrix values.  Table II prints the
zincate diffusion coefficient as `D_b,b`; Fig. 22 writes it as
`D_K2Zn(OH)4` and uses the same `6.9×10⁻⁶` cm²/s reference value.

Unit caveat: Table II prints `K_eq (mol/cm³)`, while the List of
Symbols prints `(mol/cm³)²`.  Do not resolve this silently during
curation; use the precipitation-rate equation to determine the
intended dimensional convention.

### Table III — binary system correlations (KOH–H2O)

Concentrations `C` are in mol/cm³; `m` is molality as fitted below.

Solution conductivity `κ`:
```
κ = 0.31057 + 13.388·C_OH− + 2.8905×10⁴·C²_OH−
    − 4.8581×10⁶·C³_OH− + 2.1437×10⁸·C⁴_OH−
```

Diffusion coefficient:
```
D_KOH = exp[
    −10.464
    − 0.411·(C^0.5_OH−/(1 + C^0.5_OH−))
    + 2.9182×10⁻¹·C_OH−
    − 0.091543·C^1.5_OH−
    + 5.9489×10⁻³·C²_OH−
]
```

Activity-coefficient conversion and density:
```
f_KOH = (ρ₀/(ρ − MW_KOH·C_OH−))·γ_KOH

ρ₀ = 0.997
ρ = 0.99668742 + 5.0065284×10¹·C_OH− − 2.006849·C²_OH−
    + 2.2577517×10⁻¹·C³_OH−
    − 2.276481×10⁻²·C⁴_OH− + 1.3081735×10⁻³·C⁵_OH−
    − 3.012443×10⁻⁵·C⁶_OH−
```

Activity coefficient and molality fit:
```
γ_KOH = exp[
    −1.1762·m^0.5/(1 + 1.15·m^0.5)
    + 0.2302·m + 6.0489×10⁻³·m²
    − 2.9934×10⁻⁴·m³ + 3.9144×10⁻⁷·m⁴
]

m = 4.0074878×10⁻⁶ + 1.002374947×10³·C_OH− + 7.4141713·C²_OH−
    + 1.3054688·C³_OH−
    − 1.478333×10⁻²·C⁴_OH− + 2.3063735×10⁻⁴·C⁵_OH−
    + 3.562232×10⁻⁵·C⁶_OH−
```

Table III was visually checked on 2026-12-03 against a 400-dpi render
of printed page 20 (PDF page 7).  Important corrections from the
original OCR extraction: the conductivity cubic/quartic coefficients
are `4.8581×10⁶` and `2.1437×10⁸`, and the diffusion exponent uses
`C^1.5_OH−` and `C²_OH−` in its final two concentration terms.

### Table IV — ternary system correlations (KOH–K2Zn(OH)4–H2O)

Concentrations `C` are in mol/cm³; molalities `m` follow the printed
conversion below.  Endpoint strictness is transcribed exactly as
printed.

Zincate solubility:
```
C_OH− ≤ 2.1×10⁻³:
    Ceq_Zn(OH)4²− = 1.0×10⁻⁶

2.1×10⁻³ < C_OH− < 9.0×10⁻³:
    Ceq_Zn(OH)4²− = −2.1×10⁻⁴ + 9.75×10⁻²·C_OH− + 1.25·C²_OH−

C_OH− ≥ 9.0×10⁻³:
    Ceq_Zn(OH)4²− = 1.0×10⁻⁴ + 3.0×10⁻²·C_OH− + 5.0·C²_OH−
```

Solution conductivity `κ`:
```
C_OH− ≤ 1.5×10⁻³:
    κ = 0.03655 + 195.34·(C_OH− − 1.513×10⁻⁴)

1.5×10⁻³ < C_OH− < 3.7×10⁻³:
    κ = 0.3 + 134.10·(C_OH− − 1.5×10⁻³)

3.7×10⁻³ < C_OH− < 9.0×10⁻³:
    κ = 0.6572·cos[(π/2)·((C_OH− − 0.00645)/0.0105)]

C_OH− > 9.0×10⁻³:
    κ = 0.61 − 57.805·(C_OH− − 0.009)
```

Activity coefficients:
```
f_i = (ρ₀/(ρ − MW_i·C_i))·γ_i,    i = KOH, K2Zn(OH)4

ln γ_KOH =
    1.1762·I^0.5/(1 + I^0.5)
    + 0.26·(m_OH− + m_Zn(OH)4²−)
    − 0.01425·m_Zn(OH)4²−

ln γ_K2Zn(OH)4 =
    −2.3524·I^0.5/(1 + 1.158·I^0.5)
    + 0.13·(4·m_OH−/3)
    − 0.0095·(m_OH− + 4·m_Zn(OH)4²−)

I = (1/2)·Σ_i z_i²·m_i
m_i = C_i/(ρ − C_i·MW_i)
```

Density:
```
ρ = 1 + 46.70·C_OH− − 625.90·C²_OH−
      + 128.475·C_Zn(OH)4²− − 401.68·C²_Zn(OH)4²−
```

Table IV was visually checked on 2026-12-03 against a 400-dpi render
of printed page 20 (PDF page 7).  The earlier OCR extraction of the
activity-coefficient equations was materially wrong; the transcription
above follows the printed table.  Note the strict interior endpoint
inequalities in the conductivity correlation: equality at exactly
`3.7×10⁻³` or `9.0×10⁻³` is not assigned by the printed branches.

### Table V — heat-transfer parameters

| parameter | value |
|---|---|
| T_A ambient | 298.2 K |
| ΔH_rxn precipitation | −2.023×10⁴ J/mol |
| C_p heat capacity per area | 13 J·K⁻¹·cm⁻² |
| β thermal expansion | 0.00293 K⁻¹ |
| k air thermal conductivity | 2.95×10⁻⁴ W·cm⁻¹·K⁻¹ |
| ν kinematic viscosity air | 0.189 cm²/s |
| Pr | 0.7 |

Table V was visually checked on 2026-12-03 against a 400-dpi render
of printed page 20 (PDF page 7); all values above match the print.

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
