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

## Zhang & Cheh 1999, JES 146(3) 850 — Part VIII, DAE solution + model refinements

Extraction verified visually against print (2026-12-04).  This is
the paper carrying the operational form of the cell model that Part
IX analyses — but **the nominal parameter values are NOT here
either**: print states "all equations and parameters can be found in
paper V".  The full nominal set therefore traces back to **Podlaha
Part V Tables I–II**, already extracted.  What Part VIII adds is
three model refinements plus the DAE machinery.

### Eq (8) — modified OCP correlation (PIECEWISE, verified glyph-by-glyph)

```
E_OCP(t) = 1.34 + (2RT/F)·ln[ (1 − k1·f) / (k2 + k3·f^k4) ]

f ≤ 0.5:  k1 = 1.2735, k2 = 0.0173, k3 = 0.7119,  k4 = 1.3221
f > 0.5:  k1 = 1.0340, k2 = 0.6540, k3 = 1.7463×10³, k4 = 2.2679×10¹
```

k4 is an EXPONENT on f inside the denominator — resolved visually
after the text layer was ambiguous.  Replaces the purely theoretical
Tye equation which overpredicts at high DOD; correlated from
experimental data (ref 27).  Numeric sanity (298 K): f=0 → 1.548 V,
f=0.5 → 1.349 V, f=0.9 → 0.942 V, f=0.95 → 0.809 V — correct
sigmoidal decay with the steep end-of-life drop.  Small branch
discontinuity at f = 0.5 (1.349 vs 1.311).  **Second piecewise
instance for the design ruling** — and unlike Table IV this one is
a single-variable two-branch split, the simplest possible case.

### Eq (9) — supersaturation precipitation threshold

```
R_i,B = −s_i,B·a·ks·(C_zincate − ξ·C^eq_zincate)    ξ = 3.0
```

The 300% critical concentration requirement (ref 28) — this is the
ORIGIN of the supersaturation factor that Kriegsmann later set back
to 1.0.  Zincate precipitation is inactive until concentration
reaches 3× equilibrium — another piecewise/clip semantic.

### Eqs (11–13) — cathode kinetics and the effective discharge factor

```
j = ∇·i2 = ac·i0,ref,c·[ exp((1−αc)Fη/RT) − (C_H+,s/C_H+,b)^γ·exp(−αc·Fη/RT) ]  (11)
j_eff = Ds·j                                                                       (12)
Ds = 1.24×10² / (R/R0)^0.74 − 2.31                    R0 = 1 Ω                     (13)
```

- Eq 11: Butler–Volmer with proton-diffusion ratio ONLY in the
  backward direction, superficial reaction order γ = 1.
- Ds lumps pore-structure and discharge-rate effects on cathode
  charge transfer — the de facto `ac` adjustment the
  interfacial-area paper later replaces with a physical argument.
- Fitted anchors: Ds ≈ 75.0 at 3.9 and 6.4 Ω constant-resistance
  discharge, 15.0 at 24 Ω, 6.5 at 62 Ω (within 5–10% prediction
  error).  Eq 13 correlation transcribed as printed; it
  underpredicts the anchors somewhat (43 vs 75 at 3.9 Ω) — treat
  as a rough empirical fit, verify against Fig. 6 if ever curated.
- Without Ds the model significantly underpredicts cell voltage,
  even with the modified OCP.

### Eq (10) — surface area estimate

`a0 = 3(1−ε)/r` — spherical-particle estimate modified to include
porosity, used when no specific area data is available.

### DAE machinery (for reference, not curation)

9 independent variables × 3 cell regions; semi-explicit index-one
DAE after spatial discretization; E-DASSL (BDF multistep);
HYBRD1 Powell-hybrid for consistent initial profiles of i2, η, v;
24 boundary conditions.  Assumption (v): precipitation inactive
below 300% of equilibrium — see Eq 9.  Separator pores modelled as
cylindrical cavities treated as part of the cathode.

## Zhang & Cheh 1999, JES 146(10) 3566 — Part IX sensitivity results

Extraction verified visually against print (2026-12-04).

Method: rigorous sensitivity equations derived from the DAE form of
the cell model — the algebraic sensitivity matrix S2 is eliminated
into the ODE system for S1 (Eqs 5–8), solved sequentially per
parameter inside the E-DASSL solver with exact Jacobians — NOT
finite-difference perturbation.  AA reference: radius 0.66 cm,
height 4.15 cm, 1 A discharge.  17 system variables × 21 parameters
+ 6 initial conditions → **459 time-varying sensitivity
coefficients** computed as functions of time and position.

**The nominal parameter values are NOT in this paper.**  Print
states they "have been presented previously" in ref 17 (Part VIII) —
and Part VIII in turn defers to paper V.  The full nominal set
therefore traces back to **Podlaha Part V Tables I–II**, already
extracted above; no further download is needed for it.

**Ranking of average relative sensitivity of CCP (Fig. 3, verified
visually):** 27 numbered abscissa entries: 1–2 i0,ref a/c; 3 ξ
supersaturation; 4 D_K2Zn(OH)4; 5 D_H+; 6–7 K_KOH, K_K2Zn(OH)4
mass-transfer; 8 k_x; 9–10 a_a, a_s; 11–12 transference numbers;
13–14 α_a, α_c; 15 σ; 16 L_eff; 17–20 r_acc, r_a, r_s, r_c; 21–22
initial concentrations; 23–25 initial porosities; 26 r_o⁰; 27 I.
Two bars dominate: **#16 L_eff ≈ +65%** and **#27 I ≈ +35%**; a
handful of small negative bars (≈ −10…−20%) among the physical
parameters; most physical parameters near zero on the average
measure.

Key quantitative findings:

- Relative average sensitivity of CCP to L_eff ≈ 60%; nail length
  ≈ 70% of cell physical length; the 1-D model carries ~9% average
  uncertainty from this alone.  L_eff = geometric mean of cell
  length and nail length (model fix, trial-and-error fitted).
- CCP sensitivity to I: at 0.75 h the coefficient is **−0.5 V/A**
  (print verified — the earlier note's −20.5 V/A was a misread);
  nominal CCP 0.98 V; a 10% current increase drops CCP 0.98 →
  0.93 V.  Consistent arithmetic: −0.05 V per +0.1 A.  Sensitivity
  grows toward end of discharge — at the 0.8 V cutoff the variation
  is more than twice that at 0.75 h (Fig. 6 axis reaches −1.5 V/A).
- i0,ref,c: low *average* sensitivity but significant *transient*
  effect early in discharge — positive coefficient that decays as
  control shifts from kinetics to transport/ohmic.  100% parameter
  uncertainty maps to |Δη|/η ≈ 0.11–0.34 over the spatial
  overpotential distribution −0.45…−0.15 V (Fig. 9).
- Spatial sensitivity structure (Fig. 10): OH⁻ response to i0,ref,c
  is positive near the separator/cathode interface, negative near
  the cathode collector, positive in the anode — higher exchange
  current → less uniform current distribution.

Parameter categories analysed: physical (i0 a/c, precipitation
threshold ξ, D_K2Zn(OH)4, D_H+, mass-transfer coeffs, k_x, a_a,
a_s, transference numbers, transfer coefficients, cathode matrix
conductivity), geometrical (L_eff, r_acc, r_a, r_s, r_c),
operational (I); initial conditions (C⁰_OH, C⁰_zincate, ε⁰_a/s/c,
r_o⁰).

## Mao & White 1992, JES 139(4) 1105 — Zn/air primary cell, anode machinery

Extraction verified visually against print (2026-12-04).  This is a
**Zn/air** cell, not Zn/MnO2 — curate only the zinc-anode and
electrolyte machinery; the air-electrode equations (23–26, 28–31)
are irrelevant to the AA cell.  Equation/table numbers are the
paper's own; species key as before: C1 = zincate, C2 = hydroxyl.

### Butler–Volmer zinc anode (Eq 15) — the ELEMENTARY form

```
ja = as·i0,ref·{ (C1/C1,ref)^p · exp[ 2αa·F/(RT)·(Φa − Φ − Φa,ref) ]
               − (C1/C1,ref)     · exp[ −2(1−αa)·F/(RT)·(Φa − Φ − Φa,ref) ] }
```

Note the contrast with the Podlaha/Bockris non-elementary form
(Kriegsmann Eq 12): here the forward concentration exponent is a
fitted parameter `p` and the charge-transfer exponents carry n = 2
electrons explicitly.  Active area evolves with porosity (Eq 16):
`as = a0·[(1−ε1)/(1−ε1°)]^γ`, γ a surface-effect factor; zinc
dissolution shrinks porosity per Eq 17: `∂ε1/∂t = −V̄Zn/(2F)·ja`.

### Precipitation (Eqs 18–22) — the ORIGINAL of the Podlaha mechanism

```
ΔG* = ξRT·(ln C1 − ln C1,e)                                  (18)
R_ZnO = kf·{ C1·(C1/C1,e)^ξ − (1/K)·[ap + k0·(ε1° − ε1)]·C2² }  (19)
R_K   = kn·C1·(C1/C1,e*)^ζ        potassium zincate, forward only (20)
R1 = −(R_ZnO + R_K)    R2 = 2·R_ZnO                             (21–22)
```

ξ is a correction coefficient for the oversaturation driving force
(the ancestor of Zhang & Cheh's supersaturation factor).  Note Eq
19 has BOTH forward and reverse (dissolution) terms — the reverse
term is what Podlaha/Kriegsmann later drop for primary discharge.
C1,e is the zincate equilibrium with solid ZnO, C1,e* with solid
K2Zn(OH)4.

### Table I — input parameters (verified glyph-by-glyph)

Structure:
- `a0 = 1.0×10³ cm²/cm³` († arbitrarily chosen — NOT 10⁴; the 10⁴
  row is `ac`, the cathode area)
- `δ = 1.0×10⁻² cm` separator-region related thickness (†)
- `ε° = 0.731` initial anode porosity; `ε°s = 0.6` separator;
  `εc = 0.5` cathode
- `xs = 0.4 cm`, `xl = 0.42 cm` (positions; Zn electrode spans
  x=0..xs, separator xs..xl)
- `σ = 10⁵ S/cm` matrix conductivity (†)

Reaction kinetic:
- `i_a,ref = 30.0×10⁻³ A/cm²` († fitted to MATSI 20 mA/cm² data)
- `αa = 0.5` (ref 15), `φa,ref = −1.353 V` (ref 27)
- `p = 1.0`, `q = 1.0` († — concentration exponents)
- `kf = 1.95×10⁻⁵ s⁻¹` (‡ chosen so initial ZnO precipitation rate
  is zero); `ξ = 1` (†)
- `ap = K·C1⁰·(C1⁰/C1,e⁰)^ξ/(C2⁰)²` — initial ZnO content, formula
  from the zero-initial-rate condition (‡)
- `k0 = 0.2` (†); `K = 3.0×10⁻³ mol/cm³` († — equilibrium constant
  of reaction [1], the ZnO precipitation)
- `ke = 0.175×10³ cm³/mol` (ref 22 — oxygen solubility coefficient,
  cathode only)
- `kn = 1.8×10⁻⁹ s⁻¹` († — print subscript ambiguous, reads `k_fl`;
  potassium-zincate precipitation rate constant)
- `ζ = 3.0` († — potassium zincate supersaturation exponent)
- stoichiometry: `s1 = −1, s2 = 4, s0 = 0`; cathode `sc,1 = 0,
  sc,2 = 4`; charges `z1 = −2, z2 = −1`; `n = 2`, `nc = 4`;
  `ν1A = 1, ν2B = 1`

Transport:
- `DA = 6.0×10⁻⁶ cm²/s` zincate diffusion (ref 5 — Sunu & Bennion
  lineage; compare Podlaha Table II `Db,b = 6.9×10⁻⁶`)
- `DB = 2.19×10⁻⁵ cm²/s` KOH diffusion (ref 5)
- `κ = 0.45 S/cm` electrolyte conductivity (ref 5)
- `τ = 0.5` tortuosity exponent-ish (ref 3)
- `t1 = 0.01` zincate transference number (ref 28);
  `t2 = 0.78` hydroxyl transference number (ref 3 — matches the
  Northeastern thesis value)
- `V̄ZnO = 14.5`, `V̄1 = 20.0`(†), `V̄Zn = 9.16 cm³/mol` (ref 3)
- `C1,ref = C1⁰ = 2.3811×10⁻⁴ mol/cm³`;
  `C2,ref = C2⁰ = 8.0×10⁻³ mol/cm³` (≈8 M KOH)
- **`C1,e = 1.0×10⁻¹·C2` (ref 8) — THE linear zincate-solubility
  expression.**  This is the one Kriegsmann criticizes as not
  matching Kordesch's data over a wide KOH range.  `C1,e*` printed
  identically as `1.0×10⁻¹·C2` († assumed linear, no data) — the
  two coefficients being equal as printed is suspicious; flagged
  for re-verification if the potassium-zincate path is ever
  curated.
- `T = 298.15 K`

### Curation-relevant observations

- Initial zincate `C1⁰ = 2.38×10⁻⁴` is BELOW the linear equilibrium
  at 8 M KOH (`0.1 × 8×10⁻³ = 8×10⁻⁴`) — the cell starts
  undersaturated, consistent with ap being chosen for zero initial
  precipitation rate.
- The fitted (`†`/`‡`) provenance flag matters: i_a,ref, kf, kn,
  p, q, ξ, ζ are all "arbitrarily chosen"/fitted — they are NOT
  measurements.  Provenance fidelity on these should be `Fitted`,
  not `Verified`-as-experiment.
- Footnote: kf, kn, i_a,ref fitted against MATSI Inc. experimental
  discharge data at 20 mA/cm² — ref 24 is a private communication /
  company data source.

## Kriegsmann & Cheh 1999, JPS 84, 52–62 — zincate equilibrium revision

Extraction verified visually against print (2026-12-04).  Equation
numbers are the paper's own.  Species key: c1 = zincate
Zn(OH)4²⁻, c2 = hydroxyl OH⁻.

### Eq (3) — the OLD (base-case) equilibrium expression

```
c1,eq = c2² / K_eq        K_eq = 0.0232 mol/cm³     (Isaacson et al.)
```

The paper states Eq (3) actually models **Zn(OH)2 solubility**, not
ZnO — hence the revision.  **This resolves the Table II unit caveat
of Podlaha Part V**: dimensional analysis of `c1,eq = c2²/K_eq`
requires K_eq in mol/cm³, so the Table II print `mol/cm³` is
dimensionally consistent and the List of Symbols `(mol/cm³)²` is
the error (or vice versa the relation is not dimensionally
homogeneous at all — either way curation must not treat K_eq as a
dimensionless-free constant without deciding which equation it
belongs to).

### Eq (4) — the REVISED equilibrium expression (curate this one)

Curve fit of Kordesch's ZnO solubility data, single polynomial in
c2 [mol/cm³], result in mol/cm³:

```
c1,eq = −9.25×10⁻⁵ + 0.0974·c2 − 3.11·c2² + 951·c2³ − 2.86×10⁴·c2⁴
```

Numeric sanity at c2 = 0.007 mol/cm³ (~7 M KOH): c1,eq = 6.94×10⁻⁴
mol/cm³, vs 2.11×10⁻³ from the old Eq (3) — the revision is
3–4× lower in the operating range, monotonically increasing.
Coefficients verified glyph-by-glyph against print (signs, the
−9.25×10⁻⁵ intercept, the 2.86×10⁴ magnitude).

### Precipitation kinetics (Eqs 5–8)

```
R_p,a = aa·ks·(c1 − c1,eq)          anode     (5)
R_p,s = as·kx·(c1 − c1,eq)          separator (7)
```

- Forward precipitation only; ZnO dissolution forbidden (Rp < 0
  disallowed) — a piecewise/clip semantic.
- `kx = 0.005 cm/s` constant — consistent with the corrected
  Table II value kx0 = 0.005.
- `ks` combines mass transfer and chemical rate, Eq (6):
  `ks = [ ln(aa/(aa−am)) / ((am/aa)·K_A⁰) + aa/((aa−am)·kx) ]⁻¹`
  where K_A⁰ is the initial mass-transfer coefficient of aqueous
  potassium zincate.
- Source-term proportionalities (Table 1 of the paper): in both
  anode and separator — c1: −Rp, c2: +2Rp, v: +Rp, ε: −Rp
  (stoichiometry of Zn(OH)4²⁻ → ZnO + H2O + 2OH⁻).
- Generalized driving force Eq (8): `Δc1 = c1 − ξ·c1,eq` with
  supersaturation factor ξ = 3.0 (Briggs et al. data, used by
  Zhang & Cheh).  **This study uses ξ = 1.0** to isolate the
  equilibrium-expression effect.

### Anode Butler–Volmer kinetics (Eq 12, verified glyph-by-glyph)

```
ja = am·i0·[ (c1,s/c1,ref)^0.06 · (c2,s/c2,ref)^2.59 · exp( αa·F/(RT)·η )
           − (c1,s/c1,ref)^0.94 · (c2,s/c2,ref)^(−0.92) · exp( −αc·F/(RT)·η ) ]
```

Bockris et al. data.  Note the positive 0.06 forward exponent on
zincate and the asymmetric back-reaction exponents 0.94 / −0.92 —
non-elementary, nonlinear concentration dependence.  i0 is at a
reference concentration state.

### Electrochemical potentials of the salts (Eqs 10–11)

```
μA = 3RT·ln(fA·c1·a_A^0)     A = K2Zn(OH)4  (3 ions)
μB = 2RT·ln(fB·c2·a_B^0)     B = KOH        (2 ions)
```

### Simulation facts

- AA reference, 1.0 A discharge, 0.8 V cutoff, initial KOH
  0.007 mol/cm³; revised cathode specific area a_c⁰ = 6.03×10⁴ cm⁻¹
  (from the interfacial-area paper).
- Discharge time: base 1.150 h → revised 1.211 h (+5.31%); ~30 mV
  higher operating voltage throughout.
- Voltage fluctuations near end of discharge are numerical
  artefacts of the ternary→binary Ohm's-law switch when c1 → 0
  locally (logarithmic singularity in the concentration
  overpotential).  Pseudo-binary remedies remove them but weaken
  ternary theory — the paper itself deems them not physically
  acceptable.  **Modelling lesson for ProMo: the singularity is a
  property of the expression, not the physics — how we represent
  the c1→0 limit is a design question.**

## Kriegsmann & Cheh 1999, JPS 77, 127–135 — cathode porosity optimization

Extraction verified visually against print (2026-12-04).  This
paper's Table 1 is **the most complete single-source AA base-case
parameter list** — the primary curation target for cell geometry
and inventory.

### Table 1 — base case system quantities (verified glyph-by-glyph)

Geometry/inventory:
- `L = 4.15 cm` cell height; radii: `r_ac = 0.09` (anode current
  collector), `r_a = 0.43`, `r_s = 0.45`, `r_c = 0.66 cm`
- `c2⁰ = 0.007 mol/cm³` KOH, `c1⁰ = 5.3×10⁻⁴ mol/cm³` zincate
- `w_act = 8.39 g` cathode active material — matches the corrected
  Podlaha Table II value; anode active material `3.71 g`
- volume fractions: anode `ε_a⁰ = 0.74`, `ε_Zn⁰ = 0.251`,
  `ε_ZnO⁰ = 0`, `ε_Hg⁰ = 0.009`; separator `ε_s⁰ = 0.8`; cathode
  `ε_c⁰ = 0.24`
- `σc = 19.8 Ω⁻¹cm⁻¹` cathode matrix conductivity (units confirmed
  in print); `T⁰ = 298.15 K`
- `i0 cathode = 2.0×10⁻⁷ A/cm²`, `αa = αc = 0.5`,
  `a_c⁰ = 1200 cm⁻¹` (the pre-revision value — this paper predates
  the kc=50 correction)
- `Q = 0.308 Ah/g-MnO2` theoretical cathode capacity;
  `f⁰ = 0.00631` numerical factor fixing initial OCP at 1.6 V

### Table 2 — additional quantities

`ρG = 2.26 g/cm³` graphite density [ref 18], `V_EMD·ρG = 2.33 cm³`(sic),
`VG = 0.41 cm³` graphite volume, `vG = 0.10` graphite weight
fraction of solids, `wG = 0.93 g`, `Vsep = 0.23 cm³`,
`VZn/Hg = 0.61 cm³`.

### Cell voltage / Tye equation (Eq 9, verified)

```
E = E0 + (2RT/F)·ln((1−f)/f) + η(r_a⁺) − (η(r_a) + η(r_ac))
```

`E0 = 1.34 V` at reference f = 0.5; first two terms = the Tye
equation open-circuit form.  `fd = I·td/(Q·wact) + f⁰` (Eq 20).

### Optimization results (Tables 3–5)

Base-case geometry, graphite removal alone: εc⁰ 0.24→0.307→0.374
gives td 0.700→0.861→0.939 h — void volume from graphite is
directly beneficial.

Variable electrode length (radii adjust, separator volume constant,
capacity ratio constant) — best cases:

| graphite | εc⁰ | εa⁰ | ra | rs | td [h] | fd |
|----------|-----|-----|----|----|--------|----|
| none     | 0.290 | 0.714 | 0.414 | 0.435 | 0.755 | 0.298 |
| half     | 0.310 | 0.739 | 0.432 | 0.452 | 0.861 | 0.339 |
| all      | 0.320 | 0.765 | 0.455 | 0.474 | 0.972 | 0.382 |

Well-defined discharge-time maxima exist per graphite level
(competing transport effects); +39% best-case improvement.  **The
all-graphite-removed case is an idealization** — σc must drop when
graphite is removed, but EMD conductivity literature spans orders
of magnitude, so the dependence was left out.

Matrix-conductivity scan (Table 5): counterintuitively LOWER σc
increases discharge time in the model (forces more uniform reaction
distribution); δ_base ≈ 4.0.  Dimensionless parameters δ, n2, γ
(Eqs 21–23) verified — same current-distribution framework as the
interfacial-area paper.

### Modelling machinery notes

- Effective electrolyte conductivity `κε^1.5` vs effective matrix
  conductivity σ with porosity internalized — different notation
  conventions; anode `σa = Σ σi·εi^1.5` over solid species incl.
  Zn, ZnO, Hg.
- Molar fluxes (Eqs 7–8): `N1 = −DA·ε^1.5·∇c1 + (t1/(z1F))·i2 +
  c1·v` — Bruggeman ε^1.5 correction on diffusivity, migration with
  volume-average-velocity transference numbers.

## Kriegsmann & Cheh 1999, JPS 84, 114–125 — cathode interfacial area revision

Extraction verified visually against print (2026-12-04).  This is
the paper that produces the revised `a_c⁰ = 6.03×10⁴ cm⁻¹` used in
the zincate-equilibrium study.

### The problem and the revision

- Base-case model value `a_c⁰ = 1200 cm⁻¹` (from `ac = 4πN(r0)²`,
  Eq 5) is three orders of magnitude below the literature high-end
  estimate for EMD: `a_EMD⁰ ≈ 100 m²/g-MnO2`, converted per Eq (6):
  `a_c⁰×10⁻⁴ = a_EMD⁰·ρ_EMD·ε_EMD⁰` → order `10⁶ cm⁻¹`.  (The
  conversion factor sits on the LEFT side of the print — verified
  visually; units: m²/g × g/cm³ → m²/cm³, ×10⁴ → cm⁻¹.)
- Revision: introduce dimensionless factor `kc` — `ac = kc·4πN(r0)²`
  (Eq 8).  **Accepted revision: kc = 50 → a_c⁰ = 6.03×10⁴ cm⁻¹.**
- Result: discharge time 0.700 h → 1.150 h at kc=50 (+64%), initial
  cell voltage 1.163 → 1.363 V.  Note `a_c⁰ = 6.03×10⁴` is still
  ~40× below the literature high end — the accepted value is a
  model-consistent compromise, NOT a match to the EMD literature.
  Curation fidelity: this is a fitted/revised modelling parameter.

### Table 1 — system quantities (verified)

- `i0 cathode = 2.0×10⁻⁷ A/cm²` [ref 1], `αa = αc = 0.5` cathode
- `T⁰ = 298.15 K`, `I = 1.0 A`, `Vcath = 3.07 cm³`,
  `jc,sm = −0.326 A/cm³` (= −I/Vcath)
- `N = 2.400×10⁷ cm⁻³` MnO2 particle number density [ref 11];
  `r0⁰ = 20.0×10⁻⁴ cm` initial particle radius [ref 1]
- `ρEMD = 4.370 g/cm³`; `εEMD⁰ = 0.626`; `εc⁰ = 0.24` initial
  cathode porosity; `εG⁰ = 0.134` graphite volume fraction
  (10 wt% of solid material)
- `Eocp(0) = 1.6 V` [ref 12]; `rs = 0.45 cm` anode/separator
  interface; `rc = 0.66 cm` cathode current collector
- `κ0 = 0.6`, `σc = 19.8`, both in Ω⁻¹cm⁻¹ (print renders units as
  V⁻¹cm⁻¹ with the ampere implicit — consistent with the ~0.67 S/cm
  Table III conductivity sanity value)
- initial concentrations: KOH `0.007 mol/cm³`,
  K2Zn(OH)4 `5.3×10⁻⁴ mol/cm³`

### Simplified cathode model (Eqs 2–4, 9–11)

```
Tafel:   jc,sm = −ac·i0·exp( −αc·F/(RT)·ηc,sm )                    (2)
linear:  jc,sm =  ac·i0·(αa+αc)·F/(RT)·ηc,sm                       (3)
         jc,sm = −I/Vcath    (galvanostatic, spatially uniform)     (4)
Esm(0) = Eocp(0) + ηc,sm(0)                                        (11)
```

Simplified model matches full-model initial cathode voltage loss to
~50 mV across the whole kc range — a usable estimating tool.

### Secondary current distribution (section 5)

Dimensionless parameters: δ = 3.997 (cell current), γ = 2.807×10²
(matrix/electrolyte conductivity ratio), and n2 ∝ a_c⁰·i0 (Eq 13).
Raising kc raises n2 by two orders of magnitude → more nonuniform
reaction distribution, reaction front penetrating deeper but still
not reaching the cathode collector.  `ac` increases only ~5–7%
during discharge — paper suggests a CONSTANT ac may be a
satisfactory simplification.  Also flagged model flaw: `r0` is the
outer (MnOOH shell) radius, not the shrinking MnO2 core radius.

### Table 2 — kc scan (discharge time / depth of discharge)

| kc | a_c⁰ [cm⁻¹] | ηc,fm(0) [V] | Efm(0) [V] | td [h] | fd |
|----|-------------|--------------|------------|--------|----|
| 1  | 1200        | −0.425       | 1.163      | 0.700  | 0.277 |
| 10 | 1.20×10⁴    | −0.307       | 1.281      | 1.006  | 0.395 |
| 50 | 6.03×10⁴    | −0.224       | 1.363      | 1.150  | 0.451 |
| 100| 1.20×10⁵    | −0.189       | 1.399      | —      | — |

(100/1000 columns partially transcribed; the accepted case is 50.)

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
- The piecewise correlations of Table IV are authored into a
  closure artefact line (R-DATA-15/17, §26) — never into the
  library proper.  Two forms per R-DATA-18: the sharp `piecewise`
  transcription as the literature-faithful provenance parent, and
  the deployed smooth form — sigmoid-blended continuous transitions
  in ordinary algebra, blend location/width as data.  The
  conductivity endpoint equality gaps noted above are thus
  resolved by the smoothing curation, not by a verdict on whether
  the printed discontinuity is empirical or transcription error —
  though the gap size informs the blend width.  Diagnostics:
  zero-jump (conserved content) plus monotonicity/overshoot in the
  transition regions.
- Zhang99's ranking tells the curation priorities: geometry and
  operating parameters dominate; kinetic parameters matter mostly
  transiently — capture provenance accordingly.
