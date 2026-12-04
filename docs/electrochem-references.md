# Electrochemistry data references (tier-C guidance)

Collected 2026-12-03 — sources for the §20 curation workflow on the
alkaline Zn–MnO2 (AA) battery core.  CoolProp covers none of this
(pure fluids + simple mixtures only); everything here is
kinetic/transport data: equilibrium concentrations, diffusivities,
reaction parameters, electrolyte property correlations.

## The system being modelled (all sources agree)

Cylindrical AA cell, radial regions: anode current collector (brass
nail), porous Zn anode, separator (PVA), EMD cathode (MnO2 + graphite),
steel can.  Concentrated KOH electrolyte with potassium zincate
K2Zn(OH)4.  Reactions:

- anode: Zn + 4OH− → Zn(OH)4²− + 2e−  (Butler–Volmer, Mao & White 1992)
- precipitation: Zn(OH)4²− ⇌ ZnO + H2O + 2OH−  (pore plugging!)
- cathode: MnO2 + H2O + e− → MnOOH + OH−  (one-electron only;
  core–shell particle model, MnOOH = groutite shell on MnO2 core)

Transport: Newman concentrated-solution theory, ternary electrolyte
K+ / OH− / Zn(OH)4²− — NOT Nernst–Planck.  Porosity evolves during
discharge (Zn dissolution, ZnO precipitation, MnO2→MnOOH conversion).

## The Podlaha & Cheh series — the canonical AA parameter source

"Modeling of Cylindrical Alkaline Cells", *J. Electrochem. Soc.*,
numbered installments I–IX (1994–1999).  Verified entries:

- **Part V — High Discharge Rates** (1994),
  DOI [10.1149/1.2054677](https://doi.org/10.1149/1.2054677),
  58 citations.  First model to include zincate; pore plugging in the
  separator identified as performance-limiting.  Three model variants
  (zincate confined/unconfined/precipitating) — variant (iii) matches
  experiment best.
- **Part IX — A Rigorous Mathematical Model for Sensitivity
  Analysis**, [iopscience.iop.org/article/10.1149/1.1392515/pdf](https://iopscience.iop.org/article/10.1149/1.1392515/pdf).
  AA reference geometry: **radius 0.66 cm, height 4.15 cm**, 1 A
  constant-current discharge.  Extracted 2026-12-04 — the paper
  does NOT carry the nominal parameter list itself; print states
  nominal values "have been presented previously" in ref 17:
- **Zhang & Cheh, JES 146, 850 (1999)** — the preceding series
  paper (DAE formulation, E-DASSL solver).  **Required download —
  not yet in the collection**; it holds the full nominal parameter
  set the sensitivity analysis refers to: i0 anodic/cathodic,
  zincate & H+ diffusivities, mass-transfer coefficients,
  precipitation rate constant & threshold, specific surface areas
  (anode/separator), transference numbers, transfer coefficients,
  cathode matrix conductivity, region radii rac/ra/rs/rc, discharge
  length.

### Kriegsmann & Cheh follow-ups (J. Power Sources, 1999)

All three now downloaded; file mapping verified against print first
pages (in the Dropbox folder):

- **"The importance of the equilibrium zincate ion concentration in
  modeling a cylindrical alkaline cell"**, JPS **84** (1999) 52–62 —
  file `Kriegsmann_Che_1999.pdf` — PI
  [S0378775399002992](https://www.sciencedirect.com/science/article/pii/S0378775399002992).
  ZnO-vs-Zn(OH)2 equilibrium distinction: new expression models solid
  ZnO equilibrium, gives lower/more uniform zincate profiles; voltage
  fluctuations at end of discharge are numerical artefacts of
  zero-zincate regions.
- **"The effect of cathode porosity on the performance of a
  cylindrical alkaline cell"**, JPS **77** (1999) 127–135 — file
  `Kriegsmann_Che_1999_2.pdf` — DOI
  [10.1016/S0378-7753(98)00185-2](https://doi.org/10.1016/S0378-7753(98)00185-2).
- **"The importance of the cathode specific interfacial area in
  modeling a cylindrical alkaline cell"**, JPS **84** (1999) 114–125 —
  file `Kriegsmann_Che_1999_3.pdf` — DOI
  [10.1016/S0378-7753(99)00311-0](https://doi.org/10.1016/s0378-7753(99)00311-0).
  Corrects low initial-voltage predictions via cathode interfacial
  area reformulation.

### Anode kinetics source — now downloaded

- **Z. Mao & R. E. White, "Mathematical Modeling of a Primary
  Zinc/Air Battery"**, *J. Electrochem. Soc.* **139(4)** 1105–1113
  (1992), DOI [10.1149/1.2069348](https://doi.org/10.1149/1.2069348) —
  file `Mao_1992_J._Electrochem._Soc._139_1105.pdf`.  Ternary
  electrolyte KOH/K2Zn(OH)4/H2O, zincate solubility vs hydroxide,
  precipitation of both ZnO and solid K2Zn(OH)4 — the anode-side
  chemistry the AA-cell series inherits.

### Butler–Volmer fundamentals — new addition (2026-12-04)

- **D. N. Buckley & J. Leddy, "The Butler–Volmer Equation Revisited:
  Effect of Metal Work Function on Electron Transfer Kinetics"**,
  *J. Electrochem. Soc.* **171** 116503 (2024) — OPEN ACCESS,
  file `Buckley_2024_J._Electrochem._Soc._171_116503.pdf`.
  Not yet read; potentially relevant to how transfer coefficients and
  exchange current densities are curated as kinetic datums.

## Free mirrors of the parameter tables

- **Northeastern University thesis**: "Mathematical modeling of the
  initial discharge of alkaline zinc–manganese dioxide batteries" —
  CORRECTED URL (verified resolvable in search):
  `https://repository.library.northeastern.edu/files/neu:m044pd995/fulltext.pdf`
  (pd995, not p0995).  Open access.  Contains KOH electrolyte
  property correlations as polynomial fits — density, bulk
  conductivity, diffusion coefficient, molality, molal activity
  coefficient (Tables 3–7, eqs 3-36..3-41) — plus the AA parameter
  table (Table 8): transference number OH− 0.78, exchange current
  density 2.0×10⁻⁷ A/cm², M(MnO2) 84.94 g/mol, molar volumes water
  18.07/17.8 cm³/mol, discharge rates C/20, C/30.  Low-rate model
  with binary-electrolyte simplification.

- **Castro, Del Rosario, Ocon**, "Energy Density Optimization in a
  Primary Alkaline Battery using Multiphysics Modeling", *Chemical
  Engineering Transactions* 94, 301–306 (2022), DOI
  [10.3303/CET2294050](https://www.cetjournal.it/cet/22/94/050.pdf) —
  OPEN ACCESS.  Restates the Podlaha–Cheh model in COMSOL form;
  Table 1: region thicknesses **anode 0.361 / separator 0.025 /
  cathode 0.230 cm**, cathode solid-phase diffusivity
  **8×10⁻¹¹ cm²/s** (adjusted to fit; wide literature scatter, cf.
  Farrell & Please 2005).  Caveat: the PDF is text-garbled on
  extraction — read in a browser/viewer.

## The 2024 fitted updates (open DOI)

- **"In Situ X-Ray Microtomographic and Multiphysics Modeling
  Investigation of the Discharge Process and Impedance Evolution of
  Zn–MnO2 Primary Alkaline Batteries"**, *ChemElectroChem* (2024) —
  DOI [10.1002/celc.202400714](https://doi.org/10.1002/celc.202400714).
  Cathode i0 raised to 1×10⁻⁴ A/cm², H+ diffusivity lowered to
  1×10⁻⁷ cm²/s, both flagged as high-uncertainty fits.  Supporting
  Info Table S4 has further boundary/parameter detail, usually free.

## Transport diffusivities (open access)

- **"Modeling and Simulation of Single Flow Zinc–Nickel Redox Battery
  Coupled with Multi-Physics Fields"**, *Batteries* 10(5):166 (2024),
  MDPI — open access.  Zn electrolyte transport properties.

## Curation notes for §20

- KOH electrolyte properties are polynomial-in-molality correlations
  (Northeastern Tables 3–7) — constant-class variables + symbolic
  equations, same authoring pattern as the CoolProp adapter.
- Zincate equilibrium concentration is a state-dependent relation
  (ZnO equilibrium), not a constant — and Part IX's sensitivity
  analysis flags it as dominant.
- Parameters with wide literature scatter (cathode solid diffusion,
  i0) are exactly the ones the 2024 paper re-fits — curate both
  generations with provenance.
- Also of interest: COMSOL poster at
  `comsol.jp/paper/download/678321/chadderdon_poster.pdf` — internal
  cell properties vs depth-of-discharge profiles.
