# Lumped (0-D) AA alkaline cell — parameter inventory (tier-C guidance)

Written 2026-12-04.  Scope: a spatially lumped surrogate of the
Podlaha/Cheh AA reference cell, instantiable in ProMo once the
piecewise ruling exists.  Every parameter is tagged by transfer
status:

- **DIRECT** — intrinsic physical property, transfers as extracted.
- **DERIVED** — computed from extracted data by arithmetic/geometry;
  the derivations below are first-pass and cross-validated where
  possible.
- **CALIBRATE** — effective/empirical parameter whose value encodes
  distributed-model corrections; must be re-fitted against the
  published distributed-model discharge curves (Part VIII Figs 4,
  7–13), NOT transferred.

Sources: all values trace to the verified extractions in
`docs/aa-cell-data.md` (Podlaha Part V Tables I–V, Zhang Parts
VIII–IX, Kriegsmann JPS 77/84, Mao & White).

## State variables of the lumped model (target)

- extent of cathode utilization `f` (drives OCP)
- zinc inventory / anode extent
- lumped zincate and hydroxyl inventory concentrations
- lumped porosities (anode, cathode) if porosity evolution kept
- cell voltage (algebraic output)

## DIRECT — intrinsic properties

### Thermodynamics / equilibrium

| parameter | value | source |
|---|---|---|
| E₀ reference potential | 1.34 V | Podlaha T.II |
| piecewise OCP correlation | Eq 8 Part VIII (k1..k4 both branches) | Zhang VIII, verified |
| zincate equilibrium (revised) | c1,eq = −9.25×10⁻⁵ + 0.0974·c2 − 3.11·c2² + 951·c2³ − 2.86×10⁴·c2⁴ | Kriegsmann Eq 4 — **curate this, not the Isaacson form** |
| partial molar volumes | Zn 9.15, ZnO 14.51, MnO2 17.29, MnOOH 20.45, H2O 18.07, KOH 17.8, K2Zn(OH)4 67.0 cm³/mol | Podlaha T.II |
| Q₀ rated capacity | 2.59 Ah | Podlaha T.II |

### Kinetics

| parameter | value | source |
|---|---|---|
| i0,ref,c cathode | 2.0×10⁻⁷ A/cm² | Podlaha T.II |
| i0,ref,a anode | 0.06 A/cm² | Podlaha T.II |
| αa/αc cathode reaction | 0.5 / 0.5 | Podlaha T.II |
| αa/αc anode reaction | 0.75 / 0.25 | Podlaha T.II |
| anode BV concentration exponents | fwd (c1)^0.06·(c2)^2.59; back (c1)^0.94·(c2)^(−0.92) | Kriegsmann Eq 12 (Bockris) |
| kx precipitation rate constant | 0.005 cm/s | Podlaha T.II, corr. |
| γ superficial cathode reaction order | 1 | Zhang VIII Eq 11 |
| proton diffusion D_H+ | 6×10⁻¹⁰ cm²/s — only needed if particle-scale cathode diffusion kept in lumped form | Podlaha T.II |

### Electrolyte correlations (composition-dependent, continuous)

- binary conductivity/density/activity/molality fits — Podlaha
  Table III (no piecewise needed if the ternary range is avoided).
- ternary zincate-solubility/conductivity branches — Table IV,
  **blocked on piecewise ruling**; the revised Kriegsmann
  equilibrium polynomial is continuous and preferable.

### Thermal (if in scope)

Table V complete: T_A 298.2 K, ΔH_prec −2.023×10⁴ J/mol, Cp/area
13 J·K⁻¹cm⁻², β 0.00293 K⁻¹.

## DERIVED — computed here, cross-validated

Geometry (Podlaha T.I, verified): L 4.15 cm; radii r_ac 0.09,
r_a 0.43, r_s 0.45, r_c 0.66 cm.

### Region volumes (annular, π(r_out²−r_in²)L)

| region | volume | check |
|---|---|---|
| anode | 2.305 cm³ | — |
| separator | 0.229 cm³ | ✓ matches printed Vsep 0.23 |
| cathode | 3.039 cm³ | ✓ vs printed Vcath 3.07 (−1%) |

### Initial inventories (void volumes × porosity)

| quantity | value | derivation |
|---|---|---|
| electrolyte volume | 2.619 cm³ | 2.305×0.74 + 0.229×0.80 + 3.039×0.24 |
| initial KOH | 18.33 mmol | × 0.007 mol/cm³ |
| initial zincate | 1.388 mmol | × 5.3×10⁻⁴ mol/cm³ |
| zinc inventory | 56.7 mmol → 3.04 Ah | 3.71 g / 65.38 g/mol, 2 e⁻ |
| MnO2 inventory | 96.5 mmol → **2.59 Ah** | 8.39 g / 86.94 g/mol, 1 e⁻ — ✓ exactly matches printed Q₀ = 2.59 Ah; cathode is capacity-limiting (anode excess ~17%) |

### Total interfacial areas (a⁰ × V_region)

| electrode | value | note |
|---|---|---|
| cathode | 1.83×10⁵ cm² | a_c⁰ = 6.03×10⁴ cm⁻¹ (**revised kc=50 value** — the pre-revision 1200 cm⁻¹ is obsolete) × 3.039 cm³ |
| anode | 115 cm² | a_a⁰ = 50 cm⁻¹ × 2.305 cm³ |

### Ohmic resistances — FIRST-PASS, crude upper bounds

Radial annular path `R = ln(r_out/r_in)/(2π·κ_eff·L_eff)` with
Bruggeman κ_eff = κ0·ε^1.5, κ0 = 0.6 S/cm, L_eff ≈ 3.47 cm
(geometric-mean construction, itself a CALIBRATE-class item):

| path | R |
|---|---|
| anode electrolyte | 188 mΩ |
| separator electrolyte | 5 mΩ |
| cathode electrolyte | 249 mΩ |
| cathode matrix (electronic, parallel) | 0.9 mΩ — negligible |

**Caveat: these radial-path values overestimate.**  They assume the
full current crosses each annulus uniformly; real current
distribution shortens effective paths.  Cross-check: the distributed
model at 1 A initial drops 1.6 → 1.363 V, i.e. ≤ 237 mΩ total
including kinetic overpotentials — so true lumped ohmic resistance
must be well under the 442 mΩ raw sum.  Treat R_ohm as
**CALIBRATE with these derivations as priors/scaling laws** (the
composition dependence via κ(c) is the valuable part, not the
absolute number).

## CALIBRATE — effective parameters, fit to Part VIII curves

| parameter | role | anchor data |
|---|---|---|
| Ds-analogue cathode rate factor | lumps pore-structure/rate effects | Part VIII anchors: 75 @ 3.9–6.4 Ω, 15 @ 24 Ω, 6.5 @ 62 Ω; the Eq 13 correlation underpredicts anchors — refit |
| L_eff / path-length scaling | absorbs axial nonuniformity (60% sensitivity!) | L_eff = √(L·L_nail), nail ≈ 0.7 L; treat as single global scaling knob |
| effective R_ohm prefactor | per the derivation caveat above | initial voltage drops in Figs 7–13 |
| supersaturation ξ | 3.0 (Zhang) vs 1.0 (Kriegsmann) — physically contested, not a fit; pick 1.0 with revised equilibrium, document choice | Kriegsmann zincate paper |

## Drops out entirely in the lumped reduction

Transference numbers, diffusion coefficients, mass-transfer
coefficients (no spatial transport), σ matrix conductivities except
as confirmation that electronic paths are negligible, the 24
boundary conditions, mesh machinery.  Their physics survives only
lumped into R_ohm and the rate factors above — this is the
irreducible information loss of the reduction, concentrated at high
drain and end-of-life per the Part IX sensitivity structure.

## Fidelity/provenance notes

- a_c⁰, Ds, L_eff, f⁰ (0.00631, fixes initial OCP at 1.6 V) are
  **fitted** modelling parameters — provenance `Fitted`, not
  `Verified`-as-measurement.
- i0,ref,c = 2×10⁻⁷ is also effectively fitted (ChemElectroChem
  2024 revises to 1×10⁻⁴ with high uncertainty — unresolved
  conflict, keep both recorded).
- Initial state: f⁰ = 0.00631, cell starts with zincate BELOW the
  revised equilibrium (1.388 mmol vs equilibrium ~6.9×10⁻⁴×2.619
  ≈ 1.8 mmol — marginally undersaturated, consistent).

---

## Instantiation record — aa_01 built and verified (2026-12-04)

The lumped cell is instantiated as `model-aa-01`, a species-swap
clone of the proven charge_07 affinity architecture (triple
`dl_metal — dl_surface — dl_elyte` per interface, de Donder
affinity driving a linear NET extent).  No new library equations —
the machinery is species-agnostic.  Scripts (idempotent):
`scripts/author_aa_01_species.py`, `_model.py`, `_values.py`;
verification harness `scripts/run_discharge.py`.

Chemistry as built: electrolyte {OH⁻ shuttle z=−1, K⁺ spectator};
anode solids {Zn}; cathode solids {MnO2, MnOOH}.  Net reactions
(zincate bypassed): `Zn + 2OH⁻ → (ZnO) + 2e⁻` z_e=+2;
`MnO2 + e⁻ → MnOOH + OH⁻` z_e=−1 — full cell
`Zn + 2MnO2 + H2O → ZnO + 2MnOOH` correct.

**Formation-data bookkeeping lesson** (the one real trap): absorbed
pure phases (ZnO, H2O) must fold their formation energies into the
effective values per interface — zeroing them makes the net
reaction endothermic and the cell literally runs backwards.
Correct effective values derived in
`author_aa_01_values.py`: μ′_Zn = +555430, μ′_MnO2 = −465000,
μ′_MnOOH = −336836 J/mol (interface-equilibrium EMF arithmetic
verified on paper: +1.55 V).

**Verification (4200 s through the ~1.4 Ω lamp, L_aff = 5e-9):**
Vterm 1.33 → 1.31 V class sag; Zn depletes 56.7 → 36.2 mmol;
MnO2 95.9 → 55.0, MnOOH 0.6 → 41.5 — consumption ratio
exactly 2:1 per stoichiometry; cathode host total MnO2+MnOOH
conserved exactly (96.5 mmol both ends).  Control: the same
harness reproduces the verified charge_07 trajectory.
`/model` report: 0 instantiation problems.

Machinery lessons landed: species propagate from the feed-node
allocation — swapping chemistry requires re-pointing Node_17
(`elyte-aa` allocation), not just the electrode allocations;
`nu` tables need explicit zero rows for every union combination
(charge_07 pattern).

Open follow-ups: L_aff/ohmic calibration against the Part VIII
reference curves; Butler–Volmer as the alternative rate law;
zincate + precipitation as a bulk reaction (machinery exists in
the Q-frame); the ZnO pure-phase absorption means no ZnO inventory
bookkeeping (v0 accepted).

## Calibration round 1 — stiffness probe and resistance sweep (2026-12-04)

L_aff probe (initial loaded Vterm at ~1 A, lamp 1.43 Ω):

| L_aff | V @ 5 s | V @ 120 s |
|---|---|---|
| 5e-9 | 1.421 | 1.398 |
| 5e-8 | 1.442 | 1.419 |
| 5e-7 | 1.445 | 1.421 |

Interfacial kinetic sag converges away above 5e-8 — remaining sag
is transport/ohmic.  Paper anchor: 1.363 V initial at 1 A.  The
model sits ~60 mV high at 5e-9; lower stiffness adds sag but moves
into the kinetic-limited regime charge_07 warned against.  **The
residual gap is the effective ohmic transport coefficients**
(kDiffX/Ayz inherited un-calibrated from charge_07) — the proper
knobs per the derivation-first position, since the extraction
carries real conductivities.

Known shape limitation: the ideal-mixing Nernst slope is RT/F per
electron; the paper's Tye fit is 2RT/F — the discharge curve
composition-slope can at best half match in v0.  Documented, not
fudged.

### Resistance sweep — the Part VIII test design replicated (2 h windows)

| R | I initial | Vterm initial → 2 h | delivered | MnO2 used |
|---|---|---|---|---|
| 3.9 Ω | 390 mA | 1.519 → 1.444 V | 2656 C (0.74 Ah) | 29% |
| 24 Ω | 67 mA | 1.607 → 1.557 V | 463 C | 5% |
| 62 Ω | 26 mA | 1.620 → 1.586 V | 182 C | 2% |

Physics validation:

- **Drain ordering correct** — heavier load, lower voltage,
  monotonic in both level and slope.
- **Light-load voltage approaches a ~1.62 V OCV** — against the
  paper's f⁰-fixed initial OCP of 1.6 V.  The formation-data
  calibration plus the honest-mu mixing boost at chi = f⁰ lands
  the OCP in the right place *without being fitted to it*.
- **Effective internal resistance ~0.28 Ω** (0.11 V sag at
  390 mA) vs real AA alkaline ~0.1–0.24 Ω — inside calibration
  reach of the transport coefficients, no structural fudge.
- **No end-of-life knee** — expected: v0 lacks zincate
  precipitation/passivation, so the curve tapers linearly instead
  of collapsing.  The knee is the precipitation machinery's job,
  not a calibration target.

Script: `scripts/sweep_aa_01_resistance.py` (idempotent, restores
the 0.7 S lamp at the end).

## aa-fv3 — finite-volume radial cathode chain: machinery boundary found (2026-12-04)

Built `model-aa-fv3` (33 nodes / 35 arcs): cathode subdivided into
three radial shells (r thirds of the annulus, volumes
0.885/1.013/1.141 cm3), each a full metal/surface/elyte triple,
chained electronically (matrix legs) and ionically (pore diffusion
legs).  Anode untouched.  /model reports **0 problems**; species
distribution, port binding, value tables all correct; export
succeeds; 31-state system integrates.

**The circuit freezes.**  Within ~0.1 s the double layers charge,
xi collapses to ~1e-16, potentials lock, and no current flows —
the spurious dead equilibrium.  Diagnosis trail:

- aa_01 regression clean — fault inside fv3 structure.
- All 12 leg currents uniform ~2e-11 despite metal potential
  differences of ~1 V across the matrix legs with kEl = 1e5.
- **Root cause: `V_132_conduction_transport` emits as
  `V_135 * sum(sigma * V_133_gathered, axis=0)` — a single scalar
  summed over ALL arcs of the network, broadcast to every leg.**
  sigma_conduction_transport is one-dimensional (per arc, no
  per-leg scoping).  aa_01 emits the identical form — invisible
  there because the circuit is a pure series loop, where
  network-wide sum = loop voltage and uniform current is correct.
  fv3 is the first *branching* network ever instantiated: current
  entering M3 must split between conversion at S3 and continuation
  to M2/M1.  The series-scalar semantics cannot represent that.

This is a **library/index-binding boundary**, not a model bug:
finite-volume networks need per-leg Kirchhoff semantics — each leg
carrying its own current from its own endpoint potential
difference, coupled by nodal charge balances.  The same question
applies to the diffusion legs (their flux emission has the same
network-wide structure).  Options: (a) occurrence-scoped arc
indices so transport equations bind only the leg's own arcs;
(b) re-authored library equations with explicit per-leg port
structure; (c) user ruling on the intended semantics.  Work
suspended here pending that decision — the model, values, and
builder scripts are committed as-is with this analysis.

Reproduction: `python3 scripts/run_fv3.py 4200` (frozen; compare
`run_discharge.py` on aa_01 which discharges normally).
