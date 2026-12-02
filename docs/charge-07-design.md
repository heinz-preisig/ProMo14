# charge_07 design — the affinity-driven battery

Design working document, opened 2026-12-02.  User rulings marked
**RULED**; open points marked **OPEN**.  When implementation lands this
document becomes the design record.

## Goal

Replace charge_06's authored half-cell datum (`eta_eq`) with the
derivation: the interfacial equilibrium emerges from formation
thermochemistry.  EMF becomes output, not input; state of charge
becomes solid-species depletion — behaviour charge_06 cannot show.

## User rulings (2026-12-02)

- **RULED — electrode species live on the metal node.**  Immobile
  (never diffuse, never cross the interface); the species index
  extends there.  No topology split.
- **RULED — no electron species.**  The metal's charge carrier *is*
  the electron; its electrochemical potential is `−F·phi` by the
  phase's definition.  The electron enters the affinity as a term in
  `phi`, not as a species.
- **RULED — stoichiometry must be in place.**  `nu` coefficients,
  extent-coupled production (`r_s = nu_s·xi`-class coupling), exact
  species conservation at the interface.  No signs folded into
  kinetic coefficients.
- **RULED (implicit in "simpler model"):** constant-reference `mu0`
  formation data; temperature-dependent EMF deferred.

## What the library already carries

The classical reaction frame is complete (foundation-era):

- `Ko` (V_85) `[Q,S]` — stoichiometric coefficients, parameter-class
  (value-cell data per reaction×species coordinate)
- `fprob`/`xi` (V_89/V_90) — mass-action probability chain
  (`E_46`, `E_47`)
- `K` (V_92) — Arrhenius rate constant (`E_48`)
- `E_49` — `r := V · Σ_Q(nu·K·xi)` — **the stoichiometric coupling
  already exists**: species production rates derive from per-reaction
  extents, exactly the structure the ruling requires.

So charge_07 does not invent the stoichiometry machinery — it writes
the *electrochemical* rate law into the existing frame and solves the
multi-phase access problem.

## The chemistry (model values, zinc-ish)

- Shuttle: cation `A` (`z=+1`, mobile, transfers charge) + spectator
  anion `B` (`z=−1`) — the existing pair, unchanged
- Anode solids: `M` (electrode metal)
- Cathode solids: `X` (host), `MX` (inserted product)
- Reactions (species-artefact, multi-phase participants — a first):
  - `R_an: M → A + e−` (anode dissolution; the `e−` is not a species,
    see ruling)
  - `R_ca: X + A + e− → MX` (cathode insertion)

## The new physics — affinity

Per interface, per reaction `q`:

    A_q = −Σ_s nu_qs·mu_tilde_s  −  z_e·(−F·phi)

where `mu_tilde_s = mu_s + z_s·F·Ue` on the species' own node (solid
species are neutral, `z=0`, so their `mu_tilde = mu` — formation data
plus mixing term), and the electron term carries the metal potential.
Equilibrium `A_q = 0` rearranges to the Nernst potential of the
interface; the cell EMF is the cathode-minus-anode difference and
*emerges* from the formation data alone.

**Rate law:** `xi_q := L·A_q` (linear NET form, consistent with the
corpus's linear transport laws; Butler–Volmer recordable later as the
classical alternative).  Species production stays `E_49`-class:
`r_s = nu_qs·xi_q` modulo the volume/leg geometry factors the frame
already carries.

## Structural problems to solve

### 1. The extent is interfacial, not nodal — OPEN

`xi` is `[N,Q]` — per node.  But the reaction's participants live on
*both* nodes of the DL pair: solids on `dl_metal`, ions on `dl_elyte`.
The extent must be **one** variable driving production on both sides —
otherwise the interface does not conserve species.

Precedent exists: `phi`/`i` are single library variables computed on
one node of the pair and bound by identity over access arcs
(§57 fold).  Proposal: the affinity/extent computation lives on
`dl_elyte` (ions, `Ue`, and the existing access to `phi` are there);
the metal-side production rates read the shared extent over a new
access arc.  The `i` Faradaic-current coupling already crosses this
way — the extent follows the same pattern.

### 2. Species sets per node differ — the `Ko` indexing question — RESOLVED 2026-12-02

`Ko` is `[Q,S]` flat.  The solid species are in the metal node's
species set, not the elyte node's.  A uniform union index **fails
fatally**: absent species have zero inventory, `chi = 0/0` is NaN,
and `mu = mu0 + R·T·ln(chi)` poisons the affinity sum.  Reading every
participant by individual access arc is arc-heavy and sacrifices
indexed generality.

**Resolution — per-node partial affinities.**  Each node computes its
own indexed partial sum over *its* species set:

    A_part = reduceSum(nu * mu_tilde, S)      (per node, [Q]-indexed)

`nu` is nonzero only for the species that node actually carries
(solids on the metal side, ions on the elyte side), so each partial
picks exactly its phase's terms — fully indexed, no per-species
arcs, no NaN.  The metal-side partial crosses to the elyte node over
**one** access arc (the `phi`/`i` pattern); the total affinity
assembles on `dl_elyte`:

    A_q = A_part_metal + A_part_elyte + z_e·F·phi

(the electron term — sign by stoichiometric convention).  Equilibrium
`A_q = 0` is the Nernst condition of the interface.

Indexing notes: `Ko` value cells fill per occurrence — the metal
occurrence's table carries solid-species rows, the elyte's the ion
rows.  The `Q` binding is the union of active reactions over the
type's nodes, so both sides see the same reaction index.

### 3. Species injection on metal nodes — machinery gap

Species enter the distribution only through `species_source`
reservoirs (capability-gated to `environment`).  Electrode species are
initial inventory of a metal node — no injection pathway exists.
Minimal extension: grant the electrode entity types an allocation
placement (or a dedicated `species_resident` capability semantics —
species declared present, never transported).  Immobile species also
must not propagate across the pair's access arcs — they don't
propagate today because access arcs carry no species transport, but
the distribution's transport rule should be checked once the metal
node carries species.

### 4. `mu` of solid species — the honest-mu chain extends

`mu := mu0 + R·T·ln(chi)` currently wired for the electrolyte
assignments.  Solids: same law shape (the insertion host's `MX` mole
fraction *is* the state of charge — the physics the model exists to
show), so the metal node's species assignments need the same
`E_chi_mix`/`E_mu_ideal` wiring — plus the mixing denominator is
solid-species-only.  `mu0` [N,S] value cells become the formation
data — the model's entire EMF source.

## Implementation sequence

1. Species line: components `M`, `X`, `MX`; reactions `R_an`, `R_ca`;
   confirm the artefact model carries multi-phase participants (it is
   phase-agnostic — participants are just components)
2. Species-distribution extension: resident/injection pathway for
   electrode nodes (point 3) — small backend change + tests
3. Library: affinity variable + equations (additive alternatives),
   extent-rate law alternative; `E_49`-class coupling reused
4. Fork `assignments-affinity`; rewire DL-pair assignments; extend
   species onto `dl_metal`; access arcs for the shared extent
5. `model-charge-7` clone of charge_06 topology; values: formation
   `mu0` calibrated to ~1.5 V EMF, initial solid inventories as the
   state of charge
6. Verify: open-circuit EMF emerges from formation data; discharge
   shows voltage sag with depletion; species conservation exact
   across the interface

---

## DESIGN RECORD — as built and verified (2026-12-02)

Implementation complete; verification passed.  This section is the
record; the sections above are the working notes that led here.

### Additional user rulings landed during implementation

- **RULED — surface entities.**  The electrode reaction lives on a
  dedicated entity, not on either phase node.  Per interface the
  double layer is a **triple**: `dl_metal — dl_surface — dl_elyte`.
  The surface is thin: no inventory, no transport — the reaction
  home only.
- **RULED — notation.**  `chemPot` names the chemical potential
  (the `mu`/`mu_el`/`mu0` family renamed: `chemPot`, `chemPot_el`,
  `chemPot0`); `nu` names the stoichiometric coefficients.  The
  `nu := ∂U/∂n` reading is retired in this corpus.

### Architecture as built

- `etype_dl_surface` — child of `etype_distributed`, capabilities
  `reaction_host` + `species_source`; temporal dynamic, spatial
  distributed/finite like its siblings.  **Stateless**: the
  assignment takes `base_equation = null`, `state_variables = []`
  (a non-null base makes the base lhs a state — that attracted a
  spurious IC pin on the extent).
- Access arcs are `reference`-carrier arcs, two per interface:
  metal—surface and elyte—surface.  The direct metal—elyte
  reference arcs of the pair design are removed.
- Signal flow: `phi` and `Apart_m` exported by the metal, `Apart_e`
  by the elyte, `xi_aff`/`i` exported by the surface; all bound by
  identity across the access channel.

### Equations and sign conventions

- `Apart_m / Apart_e := reduceSum(nu * chemPot_el, S)` — per-phase
  partial sums, `[N]`-indexed.  `chemPot_el` is the electrochemical
  potential `chemPot + z·F·Ue` from the honest-mu chain
  (`chemPot := chemPot0 + R·T·ln(chi)`).
- **Assembly carries the de Donder minus**:
  `Afi := z_e·F·phi − (Apart_m + Apart_e)`.  Derivation check:
  with `A = −Σν·mu_tilde` and the electron participant
  `mu_tilde_e = const − F·phi`, the assembly reproduces
  `A = μ_M − μ_A − F·φ_e + F·φ_m` at the anode (constant electron
  reference absorbed into formation data).  `z_e` is the **signed
  electron stoichiometry** of the reaction written in the discharge
  direction: `+1` anode oxidation, `−1` cathode reduction.
- `xi_aff := L_aff * Afi` — linear NET rate law.  **Stiffness
  matters**: at `L_aff = 5e-12` the interface is kinetic-limited
  and the terminal voltage collapses under load (~0.1 V);
  `5e-10` pins the interfaces near equilibrium (Vterm 1.31–1.36 V
  against the 1.5 V formation OCV).
- `r := nu * xi_aff` — production alternative on `r` (V_93), exact
  interface conservation by stoichiometry.
- `i := z_e·F·xi_aff` — Faradaic current alternative.
- `nu` is `[N,S]`-indexed (**not** `[S]`): per-node stoichiometric
  tables are the whole point — anode metal `ν_M=−1`, anode elyte
  `ν_A=+1`, cathode metal `ν_X=−1, ν_MX=+1`, cathode elyte `ν_A=−1`.
  Value cells key `node|species`.

### Values

- Formation `chemPot0`: `μ_M = μ_X = 0`, `μ_MX = −145 kJ/mol`,
  `μ_A = −10 kJ/mol` — terminal EMF `= (μ_X + μ_M − μ_MX)/F ≈ 1.5 V`
  (ion/electron terms cancel in the full-cell derivation).
- Charged-state inventories: `M = 1e-2`, `X = 1e-2`, `MX = 1e-4`.
- **Species-union zero rows are lethal**: the species index binds
  the entity type's union, so both metal nodes carry `{M,X,MX}`
  rows — exact-zero inventories give `chi = 0 → ln chi = −∞` and
  `nu=0 × (−∞) = NaN` in the affinity assembly.  Non-present rows
  carry epsilon trace inventory (`1e-12`) instead of zero — the
  trace never reacts (`nu=0` kills the finite product exactly) and
  conservation is unaffected.

### Verification (600 s discharge through the 3 Ω lamp)

- **EMF emerges**: Vterm 1.363 → 1.314 V under load; the Nernst
  slide with depleting SOC is visible — formation data is the only
  energy source in the model.
- **SOC depletion correct**: `M` and `X` mirror-deplete
  `1e-2 → 7.26e-3` (−27 %), `MX` grows `1e-4 → 2.84e-3` — the cell
  reaction `M + X → MX`.
- **Conservation exact**: `X+MX` drift 8.7e-18 (machine precision),
  ion-total drift 1.3e-8.
- Species distribution: solids immobile on the metal nodes, no
  leakage into conductors.

### Machinery fixes landed along the way (backend, regression-tested)

1. **Access-carrier binding** (`builder.py`): ports riding
   reference arcs bind once across all access contacts with
   identity hoisted globally — per-contact emission is transport
   semantics and spuriously demanded every port at every contact of
   the surface's two access arcs.  Regression test:
   `test_access_arc_surface_triple_binds_once_per_identity`.
2. **Entity-type capabilities POST** (`ontology/service.py`): the
   POST accepted `capabilities` in the record but never wrote the
   `promo:capability` triples — silently dropped.  Now forwarded.
3. Equation ownership is graph-scoped: moving an equation between
   variables across graphs (the `E_r_nu_xi` `V_115`/`V_93` incident)
   needs the owning graph as editable target or the stale copy
   persists and wins same-IRI keying.
4. `nu` index-structural edits on equation-referenced variables
   follow the unlock dance: strip the reference from the equation
   rhs (exact normalized strings — a mismatched replace is a silent
   no-op), edit, restore verbatim.

### Open / deferred

- Butler–Volmer as the alternative rate law; temperature-dependent
  formation data.
- The species-artefact reactions `R_an`/`R_ca` are documentary in
  this variant — the extent is affinity-driven, the activation
  cascade is bypassed; the `Q`-indexed general frame (`Ko`/`xi`/
  `E_49`) remains for multi-reaction futures.
- charge_03/05/06 re-verification against the renamed `chemPot`
  family (the rename rewrote shared equations in place).
