# What the AA-cell literature actually contains — an analysis

**Status:** analysis record, written 2026-12-05 during the
entity-foundation purge.  Seeds a possible publication.  All
citations trace to visually verified extractions in
`docs/aa-cell-data.md`; provenance lives in the persisted
`DataSource` artefacts (`source-podlaha-1994`, `source-mao-1992`,
`source-kriegsmann-1999-*` ×3, `source-zhang-1999[-part8]`).

**Scope.** Eight primary sources on the AA alkaline Zn/MnO2
cell, cited in numbered order of first use and listed in full
in the References section: the Podlaha & Cheh series (Part V
base model [1]; Parts VIII–IX with Zhang [2,3]), three
Kriegsmann & Cheh 1999 papers (zincate equilibrium [4],
cathode porosity [5], interfacial area [6]), Mao & White 1992
[7] (Zn/air, the anode machinery the series inherits), and the
2024 fitted update [8].  These are representative,
heavily-cited members of the continuum modelling literature
for primary batteries — the Newman-school tradition.  The
analysis was triggered by a simple observation while curating
their content into ProMo: **the publications supply not only
data but equations, and the equations do not survive contact
with a first-principles modelling method.**

This document records what we found, organized by failure
class, and what the constructive alternative looks like.
Equations are transcribed verbatim from print (verified
glyph-by-glyph at 400 dpi where the OCR layer was ambiguous —
see `docs/aa-cell-data.md`); equation numbers are the
respective papers' own.  Units are as published (cgs).

## The analysis lens

ProMo's method separates four kinds of content that the
literature mixes indiscriminately into single equation lists:

1. **Physical structure** — conservation laws, stoichiometry,
   thermodynamic identities.  Universal, not negotiable,
   not fittable.
2. **Empirical closures** — property correlations, rate-law
   fits, effective-medium corrections.  Legitimate as
   *labelled, swappable* content with provenance — but they are
   not physics, and their coefficients are data, not equation
   structure.
3. **Engineering** — resolution and geometry choices:
   lumping, meshes, effective lengths, boundary-condition
   conventions.  Belongs to the model instance, never to the
   science layer.
4. **Validation oracles** — measured discharge curves,
   measured OCP data.  These test a model; they must never be
   *inside* it.

A second lens, independent and equally sharp: **thermodynamic
structure**.  States of a physical system are its conserved
inventories (species amounts, charge, energy); intensities
(potentials, temperatures, chemical potentials, and therefore
cell voltages) are *derived* — in the fundamental relation
they are partial derivatives of the energy surface.  A model
that integrates intensities as primitive state variables has
inverted the structure of thermodynamics, whatever its
numerical convenience.

## Finding 1 — Intensive quantities are the state variables everywhere

Every model in the series state-integrates concentrations,
potentials, and (where thermal) temperature.  Part VIII's DAE
system [2] carries 9 independent variables × 3 cell regions —
concentrations `c1, c2`, potentials `Φ1, Φ2`, superficial
velocity `v`, porosity `ε`, particle radius `r`, current and
potential distributions — as the primitive fields, discretized
in space and integrated by E-DASSL with 24 boundary
conditions.  Consequences cascade:

- **Flux laws are written in intensity driving forces as
  primitive physics.**  The molar fluxes (porosity paper
  Eqs 7–8 [5]):

  ```
  N1 = −DA·ε^1.5·∇c1 + (t1/(z1F))·i2 + c1·v
  ```

  Fickian diffusion in concentration (with the Bruggeman
  ε^1.5 correction), a migration term built on
  volume-average-velocity transference numbers, a convection
  term.  The chemical potential — the actual driving force —
  appears nowhere as a primitive object.  Where it appears at
  all it is an auxiliary correlation appended to the model,
  not the thermodynamic primitive (Kriegsmann Eqs 10–11 [4]):

  ```
  μA = 3RT·ln(fA·c1·a_A^0)     A = K2Zn(OH)4  (3 ions)
  μB = 2RT·ln(fB·c2·a_B^0)     B = KOH        (2 ions)
  ```

- Because concentrations are primitive, equilibrium is
  imposed as algebraic constraint equations rather than
  emerging from affinity minimization.
- The state inventory is not conserved quantities, so
  conservation is not a structural identity the model can be
  checked against — it is one more equation in the list,
  numerically enforced to solver tolerance.

The inversion is numerically *workable* — the papers publish
successful discharge predictions — but it is structurally
wrong, and the wrongness surfaces wherever the approximations
embedded in the intensity-frame closures break (Finding 5).

## Finding 2 — Derived quantities are imported as inputs

The sharpest single case: the **open-circuit potential**.
The base-series cell voltage is assembled from a correlated
OCP plus overpotential corrections (porosity paper Eq 9 [5]):

```
E = E0 + (2RT/F)·ln((1−f)/f) + η(r_a⁺) − (η(r_a) + η(r_ac))
```

with `E0 = 1.34 V` at reference f = 0.5 — the Tye-equation
open-circuit form.  Part VIII Eq (8) [2] then replaces even
that with a purely empirical piecewise fit:

```
E_OCP(t) = 1.34 + (2RT/F)·ln[ (1 − k1·f) / (k2 + k3·f^k4) ]

f ≤ 0.5:  k1 = 1.2735, k2 = 0.0173, k3 = 0.7119,  k4 = 1.3221
f > 0.5:  k1 = 1.0340, k2 = 0.6540, k3 = 1.7463×10³, k4 = 2.2679×10¹
```

("correlated from experimental data", their ref 27 — it
replaces the "purely theoretical Tye equation" because the
latter overpredicts at high depth of discharge).  In both
versions the OCP correlation is *input* to the model.

But the OCP is not independent physics.  It is the
equilibrium special case of the interfacial conversion
affinity, fully determined by the formation free energies of
the participating species.  Demonstrated in ProMo's own
verification work (`docs/lumped-aa-model.md`): a cell model
given *only* formation data and ideal-mixing chemical
potentials produces the EMF with no OCP input anywhere —
light-load voltage ≈ 1.62 V against the papers' 1.6 V
reference, emerging rather than imposed.

Consequences of importing it instead:

- **Double counting.** The formation thermodynamics and the
  OCP correlation are two representations of the same
  physics.  A model containing both is overconstrained; any
  inconsistency between them is silently absorbed by the
  overpotential terms — invisible error, structurally
  undetectable.
- **The fitted object is not even a function one can
  differentiate.** The piecewise OCP is discontinuous at its
  own branch point: evaluated at f = 0.5 the two branches give
  1.349 V vs 1.311 V (numeric sanity check from the verified
  extraction, 298 K: f=0 → 1.548 V, f=0.9 → 0.942 V).  A
  thermodynamic state function cannot be discontinuous in
  extent-of-discharge; the discontinuity is the fitting
  method's artifact, imported into the model as if it were
  physics.
- The same pattern recurs: the initial extent of discharge
  `f⁰ = 0.00631` enters the discharge-extent bookkeeping
  `fd = I·td/(Q·wact) + f⁰` ([5] Eq 20) and is openly a
  "numerical factor fixing initial OCP at 1.6 V" — an input
  tuned to reproduce an output.

## Finding 3 — Dimensional and structural inconsistency inside single papers

Verified examples, all cross-checked against print at 400 dpi:

- **The precipitation equilibrium constant.** The base-case
  zincate equilibrium (Kriegsmann Eq 3 [4], after Isaacson et
  al.):

  ```
  c1,eq = c2² / K_eq        K_eq = 0.0232 mol/cm³
  ```

  Podlaha Part V Table II prints `K_eq` in mol/cm³; the same
  paper's List of Symbols prints (mol/cm³)² — an internal
  contradiction within one publication.  Kriegsmann's
  dimensional analysis of the equation requires mol/cm³ —
  but the deeper point is that the relation is not
  dimensionally homogeneous chemistry in the first place:
  the solubility of a solid oxide is set by its formation
  free energy, a thermodynamic datum, not by an empirical
  constant with whatever units make one fitted equation
  balance.  (Kriegsmann's own revision, Eq 4 [4], is a bare
  polynomial in c2 — negative intercept included:
  `c1,eq = −9.25×10⁻⁵ + 0.0974·c2 − 3.11·c2² + 951·c2³
  − 2.86×10⁴·c2⁴` — a curve fit of Kordesch's data, better
  empirically but the same epistemic category.)
- **Non-elementary kinetic exponents.** The anode
  Butler–Volmer form used in the series (Kriegsmann Eq 12
  [4], Bockris-lineage data):

  ```
  ja = am·i0·[ (c1,s/c1,ref)^0.06 · (c2,s/c2,ref)^2.59 · exp( αa·F/(RT)·η )
             − (c1,s/c1,ref)^0.94 · (c2,s/c2,ref)^(−0.92) · exp( −αc·F/(RT)·η ) ]
  ```

  Forward zincate exponent 0.06, hydroxyl 2.59; backward
  exponents 0.94 and −0.92 — fit coefficients with no
  mechanistic referent; stoichiometry is integer.  They sit
  inside a Butler–Volmer equation, inheriting its physical
  appearance without its derivation.  Contrast Mao & White
  Eq 15 [7], the elementary form with explicit two-electron
  exponents:

  ```
  ja = as·i0,ref·{ (C1/C1,ref)^p · exp[ 2αa·F/(RT)·(Φa − Φ − Φa,ref) ]
                 − (C1/C1,ref)     · exp[ −2(1−αa)·F/(RT)·(Φa − Φ − Φa,ref) ] }
  ```

  — where the concentration exponents `p = q = 1.0` are at
  least honestly daggered as arbitrarily chosen.
- **Undefined operating points.** The ternary conductivity
  correlation (Part V Table IV [1]), transcribed with its
  branch inequalities exactly as printed:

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

  The interior inequalities are *strict*: at exactly
  `C_OH = 3.7×10⁻³` or `9.0×10⁻³` mol/cm³, no branch assigns
  a value — the conductivity of the electrolyte is literally
  undefined at two concentrations inside the operating range.
  And one branch is a cosine of concentration: a fitting
  artifact with no physical interpretation.
- **Discontinuous property surfaces.** The piecewise zincate
  solubility (same table [1]):

  ```
  C_OH− ≤ 2.1×10⁻³:        Ceq = 1.0×10⁻⁶
  2.1×10⁻³ < C_OH− < 9.0×10⁻³:
      Ceq = −2.1×10⁻⁴ + 9.75×10⁻²·C_OH− + 1.25·C²_OH−
  C_OH− ≥ 9.0×10⁻³:
      Ceq = 1.0×10⁻⁴ + 3.0×10⁻²·C_OH− + 5.0·C²_OH−
  ```

  Evaluated at the boundaries the branches disagree — at
  C_OH = 2.1×10⁻³: 1.0×10⁻⁶ vs ≈2.5×10⁻⁶ mol/cm³; at
  9.0×10⁻³: ≈7.68×10⁻⁴ vs ≈7.75×10⁻⁴.  Small jumps — but a
  thermodynamic equilibrium surface does not jump at all.
- **Unphysical extrapolation.** Part VIII's effective
  discharge factor (Eqs 12–13 [2]):

  ```
  j_eff = Ds·j
  Ds = 1.24×10² / (R/R0)^0.74 − 2.31        R0 = 1 Ω
  ```

  `Ds` multiplies the cathode charge-transfer rate — and the
  correlation goes *negative* for load resistances above
  ≈250 Ω.  A negative rate multiplier: outside the
  calibration range, but inside the model's mathematical
  domain, and nothing in the model structure prevents it.
  The paper's own anchors (Ds ≈ 75 at 3.9–6.4 Ω, 15 at 24 Ω,
  6.5 at 62 Ω) already deviate from the printed correlation
  (43 vs 75 at 3.9 Ω) — it is a rough fit, and the fit
  *is* the physics of the model's most important rate.

## Finding 4 — Fitted presented as measured

The sensitivity study (Part IX [3]) is the literature's own
confession.  The method itself is rigorous — exact
sensitivity equations integrated alongside the DAE system
with exact Jacobians, 459 time-varying sensitivity
coefficients, not finite-difference perturbation.  Ranking
the 27 parameters by average relative sensitivity of the
closed-circuit potential, the two dominant bars are:

- **`L_eff` ≈ +65%** — the effective cell length, defined as
  the geometric mean of cell length and nail length (nail
  ≈ 70% of cell physical length), openly a trial-and-error
  model fix.  It is a geometric fudge absorbing the 1-D
  model's inability to represent the current-collector
  geometry — and it carries more predictive weight than any
  physical parameter in the model.  The paper itself assigns
  the 1-D model ~9% average uncertainty from this alone.
- **`I` ≈ +35%** — the operating current, i.e. the input.

Most *physical* parameters sit near zero on the average
measure.  Read carefully, the paper demonstrates that the
model's predictive content is carried by its engineering
corrections, not its physics.

The interfacial-area paper [6] supplies the second showcase.
The cathode specific area — the scale of every kinetic rate
in the cathode — starts as a spherical-particle geometric
estimate `ac = 4πN(r0)²` giving 1200 cm⁻¹, three orders of
magnitude below the literature high-end estimate for EMD
(`a_EMD⁰ ≈ 100 m²/g`, converted per their Eq 6
`a_c⁰×10⁻⁴ = a_EMD⁰·ρ_EMD·ε_EMD⁰` to order 10⁶ cm⁻¹).
The revision is an introduced dimensionless factor:

```
ac = kc·4πN(r0)²        accepted: kc = 50  →  a_c⁰ = 6.03×10⁴ cm⁻¹
```

scanning kc = 1/10/50/100 with discharge times 0.700 →
1.006 → 1.150 h (initial voltage 1.163 → 1.281 → 1.363 V).
The accepted kc = 50 is explicitly a "model-consistent
compromise" — still ~40× below the EMD literature value —
i.e. the value that makes the model match discharge curves.
A calibration knob, published as a parameter revision.
Meanwhile the cathode exchange current density spans
`2×10⁻⁷` [1,5,6] to `1×10⁻⁴` A/cm² [8] — three orders of
magnitude across the literature for the same nominal
quantity, both ends flagged as fits.

Mao & White [7] at least mark their provenance honestly:
`i_a,ref = 30×10⁻³ A/cm²` "fitted to MATSI 20 mA/cm² data"
(a private communication), exponents `p = q = 1.0`
"arbitrarily chosen", precipitation constant `kf`
"chosen so initial ZnO precipitation rate is zero" — the
initial ZnO content itself computed from that zero-rate
condition.  Much of the series does not distinguish
measurement from calibration at all.

## Finding 5 — Structural impossibilities and their numerical symptoms

- **Global electroneutrality as a constraint.** The Newman
  frame imposes electroneutrality algebraically everywhere.
  But the double layer *is* charge separation — the seat of
  the interfacial potential difference that makes the cell a
  cell.  In a globally electroneutral frame the interface
  cannot be state; it degenerates to boundary conditions
  patched onto the bulk equations.  The physics of the most
  important few nanometres in the system is structurally
  inexpressible.
- **Singularities of expression, not physics.** The zincate
  paper reports voltage fluctuations near end of discharge
  caused by the ternary→binary Ohm's-law switch when zincate
  concentration approaches zero locally — a logarithmic
  singularity in the concentration overpotential.  The paper
  itself deems the available remedies "not physically
  acceptable".  The deeper diagnosis, invisible from inside
  the paradigm: `ln c → −∞` is a symptom of writing
  chemistry in concentrations as primitives.  In the
  inventory/affinity frame the same limit is regular —
  affinity diverges as a *driving force* exactly when a
  species is exhausted, which is the correct physics, and
  the state itself (moles) simply reaches zero.
- **Clips and thresholds everywhere.** The precipitation
  rate is forward-only — dissolution forbidden by fiat
  (Kriegsmann Eqs 5/7 [4]):

  ```
  R_p,a = aa·ks·(c1 − c1,eq)          anode
  R_p,s = as·kx·(c1 − c1,eq)          separator
  ```

  with `Rp < 0` disallowed — a piecewise/clip semantic
  injected into continuous physics.  Part VIII Eq (9) [2]
  adds a supersaturation threshold on top:

  ```
  R_i,B = −s_i,B·a·ks·(C_zincate − ξ·C^eq_zincate)    ξ = 3.0
  ```

  precipitation inactive until concentration reaches 300%
  of equilibrium — another clip, with ξ itself later reset
  to 1.0 in [4] to isolate the equilibrium-expression
  effect.  The original Mao & White formulation (Eq 19 [7])
  at least carried both forward and reverse terms:

  ```
  ΔG* = ξRT·(ln C1 − ln C1,e)
  R_ZnO = kf·{ C1·(C1/C1,e)^ξ − (1/K)·[ap + k0·(ε1° − ε1)]·C2² }
  ```

  — the reverse (dissolution) term is exactly what the
  later series drops for primary discharge.  Each of these
  is a discontinuity injected into continuous physics —
  sometimes honest empiricism, but never labelled with the
  machine-checkable provenance that would let a consumer
  know.

## Finding 6 — What survives the analysis

The failure is not total — it is structural.  Buried in the
same papers is exactly the content a first-principles model
needs, and it is largely *not* the equations:

- **Geometry and inventory** — radii, heights, active masses,
  initial volume fractions (Kriegsmann Table 1 is a complete,
  verified base-case inventory).
- **Transport data with genuine provenance** — diffusion
  coefficients (zincate 6–7×10⁻⁶ cm²/s across independent
  sources, a real consensus), transference numbers, partial
  molar volumes.
- **Stoichiometry** — the reaction schemes and species
  charges, which are physical structure and survive
  translation intact.
- **Measured discharge curves** — as *validation oracles*:
  Part VIII's figures are the correct test targets for any
  first-principles model, precisely because they were never
  the model's inputs in a well-separated architecture.
- **The sensitivity analysis itself** — as a curation
  priority map: it says geometry and operating point
  dominate, kinetic fits matter transiently.  Provenance
  effort should be allocated accordingly.

## The constructive counterpart

ProMo's rebuilding of the same cell demonstrates the
separation in practice (`docs/entity-foundation-draft.md`,
`docs/charge-07-design.md`, `docs/lumped-aa-model.md`):

1. States are the conserved inventory — species in moles,
   charge, total energy; intensities are derived, never
   primitive.
2. The interface is explicit structure: charge separation is
   state, the potential jump across the double layer is
   state-determined, and conversion is driven by the
   electrochemical affinity — with the Nernst equation
   demoted to what it is, the equilibrium special case.
3. The EMF *emerges* from formation data; the Tye/Zhang OCP
   correlations become testable predictions of the model
   rather than inputs to it — their deviations from the
   first-principles curve are themselves data about the
   empirical closures (non-ideal mixing, precipitation
   onset) still missing.

4. Every imported number carries machine-checkable
   provenance: source, location, extraction fidelity
   (`Verified`/`Fitted`), fit quality — making the
   measurement/calibration distinction the literature blurs
   into a queryable property of the dataset.

For contrast, the corresponding physics in equation form —
the entire electrochemical driving-force chain as authored
in the ProMo verification model:

```
μ_i  := μ0_i + R·T·ln(χ_i)             chemical potential, honest mixing
μ̄_i := μ_i + z_i·F·φ                   electrochemical potential
A    := z_e·F·φ_metal − Σ_reac ν·μ̄ − Σ_prod ν·μ̄     de Donder affinity
ξ̇    := L·A                             linear near-equilibrium rate
i    := z_e·F·ξ̇                         conversion current, stoichiometry
```

Species transport is driven by `μ̄` gradients, not
concentration gradients; conservation is a structural
identity (verified to machine precision in the reference
discharge), not a solver-tolerance approximation; and the
`ln χ → −∞` limit is the correct physics — diverging
affinity exactly at species exhaustion, with the state
(moles) simply reaching zero.

Honest mirror: this analysis indicted ourselves first.  The
first ProMo reproduction of the AA cell, built by closely
following the literature's architecture, inherited versions
of the same faults — and one of our own implicit network
assumptions (a series-only scalar broadcast in transport
emission) broke exactly where the papers' implicit series
assumptions break.  The difference the method makes is not
cleverness; it is that violations become *visible and
structurally located* instead of diffusing through the
equation list.

## Toward a paper

The publishable claim is sharper than "literature is
unphysical": it is that the continuum-modelling paradigm
conflates four epistemically distinct content layers, that
the conflation produces *specific, demonstrable*
non-physical artifacts (dimensionally inconsistent constants,
discontinuous state functions, undefined operating points,
derived quantities as inputs, calibration dominating physics
in the field's own sensitivity analyses), and that a
modelling method enforcing the separation converts the same
literature into a sound asset — data yes, equations as
oracles.  Evidence already in hand:

- this document's verified examples (all citable to print);
- the emergence demonstration (EMF from formation data);
- the literature's own Part IX sensitivity ranking.

Evidence that would complete it: the cell-01 verification
ladder (`docs/cell-01-design-draft.md`) reproducing measured
discharge curves from a pure-inventory model, with the
residual deviations traced honestly to labelled empirical
closures.

## References

1. E. J. Podlaha & H. Y. Cheh, "Modeling of Cylindrical
   Alkaline Cells: V. High Discharge Rates", *J.
   Electrochem. Soc.* **141**(1) 15–27 (1994). DOI
   [10.1149/1.2054677](https://doi.org/10.1149/1.2054677).
   — the base parameter set (Tables I–V) used by the whole
   series; piecewise ternary electrolyte correlations.
2. X. Zhang & H. Y. Cheh, "Modeling of Cylindrical Alkaline
   Cells: VIII. A Rigorous Mathematical Model for Sensitivity
   Analysis" — *J. Electrochem. Soc.* **146**(3) 850–858
   (1999). DOI [10.1149/1.1391691](https://doi.org/10.1149/1.1391691).
   — DAE formulation, piecewise modified OCP (Eq 8),
   supersaturation precipitation threshold (Eq 9), effective
   discharge factor Ds (Eqs 11–13).
3. X. Zhang & H. Y. Cheh, "Modeling of Cylindrical Alkaline
   Cells: IX. …Sensitivity Analysis" (results), *J.
   Electrochem. Soc.* **146**(10) 3566–3573 (1999). DOI
   [10.1149/1.1392515](https://doi.org/10.1149/1.1392515).
   — exact sensitivity-equation machinery; the parameter
   ranking dominated by L_eff and I.
4. J. J. Kriegsmann & H. Y. Cheh, "The importance of the
   equilibrium zincate ion concentration in modeling a
   cylindrical alkaline cell", *J. Power Sources* **84**
   52–62 (1999). PI
   [S0378775399002992](https://www.sciencedirect.com/science/article/pii/S0378775399002992).
   — zincate equilibrium revision (Eqs 3–4), precipitation
   kinetics (Eqs 5–8), Bockris-lineage Butler–Volmer (Eq 12),
   electrochemical potentials of the salts (Eqs 10–11).
5. J. J. Kriegsmann & H. Y. Cheh, "The effect of cathode
   porosity on the performance of a cylindrical alkaline
   cell", *J. Power Sources* **77** 127–135 (1999). DOI
   [10.1016/S0378-7753(98)00185-2](https://doi.org/10.1016/S0378-7753(98)00185-2).
   — the most complete single-source base-case parameter
   list (Table 1); Tye cell-voltage assembly (Eq 9); molar
   fluxes (Eqs 7–8).
6. J. J. Kriegsmann & H. Y. Cheh, "The importance of the
   cathode specific interfacial area in modeling a
   cylindrical alkaline cell", *J. Power Sources* **84**
   114–125 (1999). DOI
   [10.1016/S0378-7753(99)00311-0](https://doi.org/10.1016/S0378-7753(99)00311-0).
   — the kc = 50 interfacial-area revision.
7. Z. Mao & R. E. White, "Mathematical Modeling of a Primary
   Zinc/Air Battery", *J. Electrochem. Soc.* **139**(4)
   1105–1113 (1992). DOI
   [10.1149/1.2069348](https://doi.org/10.1149/1.2069348).
   — the elementary Butler–Volmer zinc anode (Eq 15) and the
   original precipitation formulation with forward and
   reverse terms (Eqs 18–22).
8. "In Situ X-Ray Microtomographic and Multiphysics Modeling
   Investigation of the Discharge Process and Impedance
   Evolution of Zn–MnO2 Primary Alkaline Batteries",
   *ChemElectroChem* (2024). DOI
   [10.1002/celc.202400714](https://doi.org/10.1002/celc.202400714).
   — the 2024 re-fits: cathode i0 raised to 1×10⁻⁴ A/cm²,
   H+ diffusivity lowered to 1×10⁻⁷ cm²/s, both flagged as
   high-uncertainty fits.

Auxiliary (not analysed here): the Northeastern University
thesis reproducing the KOH electrolyte correlations, and
Castro, Del Rosario & Ocon, *Chemical Engineering
Transactions* 94, 301–306 (2022), a COMSOL restatement of
the Podlaha–Cheh model with its own adjusted diffusivity —
further instances of the same paradigm.

**Verification note.** Every equation and numeric claim
above traces to a glyph-by-glyph visual check against print
(400-dpi renders) recorded in `docs/aa-cell-data.md`, and
each source persists as a machine-readable `DataSource`
artefact in the project store with extraction fidelity and
locator references — the provenance machinery whose absence
in the literature this document criticizes.
