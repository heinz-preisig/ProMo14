# Entity foundation — DRAFT for review (2026-12-04)

**Status: narrative record — fully promoted 2026-12-05.**  Captures
the entity-level rulings from the 2026-12-04/05 design sessions
(aa-fv3 post-mortem).  Normative force now lives in `rules.md`
(R-MOD-1/5/8/10/12–15) and `design-principles.md` §14-amendment,
§21, §22; this document remains the reasoning record.
**§1 promoted 2026-12-05** (user-confirmed): states = conserved
quantities is now R-MOD-10/11 in `rules.md` + §19 of
`design-principles.md`.  **Charge token resolved 2026-12-05**
(user-confirmed, §5d): bulks genuinely drop Z, plates are the only
charge states, Kirchhoff emerges as the algebraic bulk balance.
**Thermal energy fluxes resolved 2026-12-05** (user-confirmed, §5e):
storage is per-token, dissipation and thermoelectric effects emerge
from exact flux bookkeeping, no heat terms are ever authored, wires
are distributed-in-energy chains with the lumped model degenerate.
**Conversion mechanism + species-in-moles resolved 2026-12-05**
(user-confirmed, §5f, §6): conversion is the third mechanism class,
heterogeneous at interfaces and homogeneous within volumes; species
states are molar amounts throughout.
**Capacitance energy resolved 2026-12-05** (user-confirmed, §6):
constant-C electrostatic term split symmetrically into the plate
surfaces, `Δφ` derived as conjugate difference.  **The entity
foundation is now conceptually complete.**

## 1. State = conserved quantities

The state of every physical entity is drawn from the conserved-quantity
inventory:

- **species mass** — per-species amounts (conserved except reaction
  conversion; total mass = sum, derived, not state).  *Refined
  2026-12-05: the state primitive is the molar amount `nᵢ` — see §6.*
- **charge** — Z
- **energy** — the *total* energy; in the battery regime (mechanical
  equilibrium instantaneous, kinetic/potential negligible) it reduces
  to the internal energy of the material inventory, pressure an
  imposed boundary condition, volume geometry not state
- **linear / rotational momentum** — in the inventory, unused so far;
  architecture must not structurally exclude them

Time derivatives of states are *never themselves states* — they are
the left-hand sides of balance equations.  (The current library's
`dndt`/`dqeldt` state variables are the inversion this draft corrects.)

Energy forms U / H / A / G are one energy seen through Legendre
transforms.  The fundamental surface is U(S, V, n, Z) in natural
variables (§19); the transforms are derived objects, never
independently authored.  For constant-pressure reactive pieces the
bookkeeping reads naturally in enthalpy terms.

## 2. Three disjoint mechanisms

- **volumes** (lumped or finite-volume slices) — all storage; carry
  the full conserved inventory {nᵢ, Z, U}.  Intensities (T, μᵢ, φ)
  derived from the energy surface, never primitive.
- **transport legs** — no storage; carry fluxes driven by differences
  in the derived intensities; transport coefficients live here;
  dissipation (entropy production) lives here.
- **interfaces** — conversion between carriers; no transport.

Every mole, coulomb, joule has exactly one mechanism for moving
between any two capacities — the conservation structure is auditable
by construction.

## 3. Interface = three point capacities

An electrochemical interface is three point capacities:

- **left (metal side)** — electronic inventory, charge Z_m, energy
- **right (electrolyte side)** — ionic inventory, charge Z_e, energy
- **middle** — the conversion locus / reaction plane

Charge signs are state-dependent, not fixed.  q_m and q_e are
independent states: local electroneutrality does *not* hold at the
interface — the charge separation *is* the double layer, acting as a
capacitor whose potential jump Δφ is state-determined through the
interface capacitance (a physical parameter, ~10–40 µF/cm², not a
numerical artifact).

**Middle capacity stores a small inventory** — ruled 2026-12-04:
no physical system is ever in absolute zero state; this is a physical
statement, not a numerical convenience.  It also opens the door to
surface excess / adsorbed intermediates / coverage when needed.

**AMENDED 2026-12-31 — the surface is an artifact, conversions occur
in volumes (user-ruled in dialogue).**  A material interface is
abstracted as a surface plus small volumes left and right where
things take place; the surface itself is a pure coupling structure —
continuity conditions attach to it, but it carries no inventory and
hosts no process.  What was the middle "conversion locus / reaction
plane" evaporates as a reaction host: conversion is a volumetric
phenomenon occurring in the adjacent small volumes.  "Surface
excess" / coverage is physically inventory of the thin interfacial
volume region — exactly what the small volumes represent.  Chemistry
is volume-local: each volume hosts its own reactions independently —
they need not be the same on both sides (they may coincide when
species cross), and the continuity conditions couple state, never
process.  Some species pass through the surface (white); others
never cross (black) yet remain visible read-only across it for
conversion activation.  Activation is anchored: a reaction fires in
a volume only when a member of the complete firing side is present
in the volume's OWN inventory — visibility is the firing input,
never presence.

## 4. Continuity conditions across the interface

- **T continuous** — thermally transparent.
- **φ discontinuous** — the Galvani jump; state-determined, never
  imposed.
- **species mass** — conserved element-wise across, converted
  species-wise.
- **charge** — strictly conserved in total; crosses only through
  conversion.
- The left–right link for charge-and-chemistry is the
  **electrochemical affinity** — the correctly formed intensive
  difference combining μ and φ.  Its vanishing is equilibrium, which
  is the Nernst relation.  Nernst is the equilibrium special case,
  not an always-on constraint; finite current implies nonzero
  affinity = surface overvoltage, and that driving force powers the
  conversion flux.

## 5. Conversion, not transport, across the interface

Charge crosses the interface *only* through reaction — the Faradaic
"current across" is reaction extent × z·F, pure stoichiometric
bookkeeping.  There is no charge flux across separable from the
reaction rate.

Double-layer charging current **does not cross**: electrons arrive at
the metal-side capacity from the metal bulk, ions at the
electrolyte-side capacity from the electrolyte bulk — charge flows
*toward* the interface from both sides and piles up.  Capacitive
accumulation is storage, never flow-through.

The interface token flow is therefore typed a **conversion arc**:
carries atoms element-wise, energy, and stoichiometric charge; no
transport coefficient; driven by affinity, not by a transport-sense
potential difference.

## 5b. Thermal effects — in scope (ruled 2026-12-04)

Temperature is an effect of energy — the energy balance is the
equation that evolves it.  Thermal effects and energy balances are
one decision, not two: energy state per volume is already mandated
by §1/§2, and the balance runs dynamically (isothermal only as a
degenerate case for debugging).

Heat generation *emerges* from the structure rather than being
patched: ohmic dissipation in legs (flux × driving force),
overvoltage heat at interfaces (affinity × conversion rate), and
the reversible T·ΔS reaction heat from formation entropies in the
energy surface.  The reversible term is comparable to irreversible
losses at moderate currents and can change sign during discharge —
only the derived form gets this right.

Thermal boundary: environment node (room) at fixed temperature,
heat leg connecting the cell to it — same architectural role as
the electrical ground.

## 5c. Open ruling threads (end of 2026-12-04 session)

Three rulings in progress, discussion continues next session:

1. **Kirchhoff must be explicit** (user 2026-12-04) — **resolved
   2026-12-05, see §5d**: per-leg fluxes primitive, per-node
   per-token algebraic balances in storage-free bulks, visible
   incidence with structural telescoping.
2. **Charge token needs its own ruling** (user 2026-12-04) —
   **resolved 2026-12-05, see §5d**: the state-vs-constraint duality
   is the resolution's core (state at plates, algebraic constraint
   in bulks); carrier-coupled licensing and affinity driving were
   already ruled in §4/§5.
3. **R-MOD-8 revision in light of the above**: coordinate set of the
   fundamental relation is entity-dependent.  The pivotal question
   is **answered 2026-12-05**: bulks genuinely drop Z — not a
   machinery-uniformity convenience but the physics, since the
   degenerate coordinate is precisely what makes Kirchhoff
   structural (§5d).  What remains open is the formal revision
   pass: R-MOD-8's coordinate-set statement becoming
   entity-dependent at promotion.  (The qel → Z symbol update
   already landed in the R-MOD-8 text with the §1 promotion.)

## 5d. Charge token — resolution (user-confirmed 2026-12-05)

The pivotal question is answered: **bulk volumes genuinely drop
Z**.  Not as a machinery-uniformity convenience — as the physics,
because the degenerate coordinate is exactly what structures the
network:

1. **Charge states live only at the plates.**  The interface
   double-layers are the sole accumulation loci; Z there is a true
   dynamic state: `dZ/dt` = net arrival − conversion consumption.
2. **Bulk metal and electrolyte nodes carry no Z coordinate.**
   Their charge balance is not dynamic but the algebraic constraint
   `Σi = 0` — which *is* textbook Kirchhoff.  The node potential φ
   is the algebraic unknown the constraint determines.  Kirchhoff
   is never added to a model; dropping storage-free Z coordinates
   is what makes it appear.
3. **The voltage law is structurally free** — φ is per-node and
   single-valued by construction, so loop sums vanish
   automatically.  All of Kirchhoff's content is in the current
   law, and that is the charge balance.
4. **Per-leg fluxes are primitive.**  Each leg is driven by its own
   electrochemical driving-force difference; network-reduced
   quantities are derived diagnostics, never drivers — the aa-fv3
   broadcast failure was exactly this violation.  Advisory
   diagnostic candidate: a per-leg (arc-indexed) flux equation
   whose definition contracts over its own mechanism's arc index
   is the broadcast smell.
5. **The driving force is electrochemical throughout** — metal:
   essentially pure φ-drift; electrolyte: charge rides ions
   responding to composition *and* potential, the μ+φ combination
   — the same affinity that drives interface conversion.  Uniform
   physics end to end.
6. **Conversion is the engine.**  Transport alone redistributes
   charge until potentials equalize and everything stops; the
   interface chemistry injects and consumes charge and sustains
   the potentials.  The complete loop: **conversion** (interfaces)
   ↔ **accumulation** (plates only) ↔ **transport** (network,
   storage-free, Kirchhoff-structured) — §2's three disjoint
   mechanisms specialized to charge.
7. **Emission shape: DAE** — dynamic Z at the plates, algebraic φ
   in the network.  Machinery precedent exists: R-MOD-3's sibling
   entity-type regime pattern already varies emitted state count
   per assignment.
8. **Visible incidence** — conservation telescoping becomes
   structurally queryable (incidence-signed sums over closed
   regions collapse to boundary fluxes by construction), not
   merely numerically confirmed.

## 5e. Thermal energy fluxes — resolution (user-confirmed 2026-12-05)

The wire/lamp discussion closed the thermal piece of the foundation:

1. **Mechanism scope is per token.**  §2's "legs — no storage"
   refines to: no storage *in the transported tokens*.  A leg
   transporting charge is storage-free in charge — algebraic,
   uniform current — but carries the thermal inventory of its own
   material: energy state dynamic.  One entity may thus be
   algebraic in one token and dynamic in another; §5d introduced
   the same split inside volumes (species/energy dynamic, charge
   algebraic).  Emission stays DAE throughout.
2. **No heat terms are ever authored.**  Every contact carries a
   *total* energy flux: the work flux riding the carriers
   (electrochemical potential × carrier flux) plus conducted heat.
   Across a resistive leg the work-flux difference
   `(φ_A − φ_B)·i` evaluates to `i²R` — the Joule heating — without
   any such term appearing in an equation.  The resistance appears
   only in the charge transport law, shaping the potential field;
   the potential field does the heating.  An explicit `i²R` or
   heat-generation term in any equation is the tell of the patched
   frame and a double-counting defect, the energy having already
   been counted in the fluxes.
3. **The second law is structural.**  Positive transport
   coefficients make flux and driving force share sign, so the
   work-flux difference is positive in both current directions.
   Dissipation cannot come out negative — no constraint needed.
4. **Reversible thermoelectric effects emerge the same way.**
   Peltier heat at bimetallic junctions and Thomson heat along
   legs under temperature gradient live in the material-dependence
   of the carrier energy content (closure data): at a junction the
   charge flux is continuous but the energy-per-charge is not, and
   the exact bookkeeping deposits the difference.  With carrier
   energy approximated as bare `φ·i` the effects vanish — the
   correct limiting behaviour.  Decomposing emitted output into
   irreversible/reversible parts is a post-hoc diagnostic over
   results, never model content.
5. **Temperature is derived, never state.**  The entity's energy
   state is `U`; temperature is read off through the material's
   energy surface — the caloric closure, constant heat capacity
   being the linear degenerate case.  `Cp(T)` and friends are
   data-layer content.  For solids `H ≈ U`; formally the state is
   total internal energy per R-MOD-10.
6. **Loss legs are mandatory structure.**  Radiation/convection to
   the environment is a flux on its own arc with its own transfer
   law (a closure).  Without it energy cannot leave the balance
   and temperature runs away structurally — a non-radiating lamp
   is a modelling error, not a numerical problem.  The loss law
   depends on `T`, which depends on `U`, which integrates the
   loss: the loop is simultaneous and the DAE solves it; no causal
   ordering is authored.  The steady-state check is strong and
   free: radiated power equals the end-flux difference exactly,
   both being incidence arithmetic over the same fluxes, so
   conservation failure cannot hide behind the discretisation.
7. **Wires are distributed in energy, lumped-degenerate.**  A wire
   is a chain of `N` leg-segments in series: charge algebraic
   everywhere (one current threads the chain, joint potentials are
   Kirchhoff algebraic unknowns), energy dynamic per segment
   (`U_k`, `T_k`), joints coupling by conduction, each segment
   radiating from its own surface at its own temperature.  The two
   electrical contacts are the only lumped surfaces.  `N = 1` is
   the lumped model — not a different model, a degenerate chain;
   refinement is topology, not re-authoring.  Chain-level effects
   invisible to one lump: end cooling into the clamps, and spatial
   peaking of the temperature profile through per-segment `R(T)`
   feedback.  The wire chain is the simplest demonstrator of the
   §6 distributed-archetype pattern, ahead of the DL chains.

## 5f. Conversion as mechanism class — resolution (user-confirmed 2026-12-05)

The R-MOD-1 tension resolves in favour of conversion:

1. **Conversion is the third mechanism class**, ontology-declared
   beside storage and transport.  At promotion R-MOD-1 revises to:
   every token movement between two capacities is mediated by
   exactly one mechanism per token — transport or conversion —
   never zero, never two.  (Current text names transport alone,
   which is the tension this resolves.)
2. **The double layer is a special physical phenomenon** — the
   interface is not a generic mechanism instance but a specific
   physical structure (§3's three point capacities), and the
   conversion arcs live inside it.  Conversion is not licenced
   as a casual anywhere-mechanism the way transport is.
3. **Two occurrence forms.**  *Heterogeneous* conversion at
   interfaces — the §5 content, charge crossing only embedded in
   reaction stoichiometry, driven by the electrochemical affinity
   including the Galvani jump.  *Homogeneous* conversion within a
   volume's inventory where the species scheme declares bulk
   reactions — ruled in scope 2026-12-05: homogeneous
   electrochemical reactions are included where they occur.
   Zincate-type bulk chemistry in the flashlight is the first
   consumer (its absence was the missing end-of-life knee in
   aa_01).
4. **Homogeneous conversion is intra-capacity** — no token
   movement between capacities at all.  Species rearrange within
   one inventory; rates driven by the reaction affinity;
   stoichiometry from the species scheme.  Element, mass and
   charge cancellation is guaranteed exactly by the scheme's
   tables, so the conservation audit extends over conversion
   structurally.
5. **Homogeneous reactions are potential-blind — structurally.**
   Within one volume φ is uniform, and every reaction conserves
   charge (`Σνz = 0` identically), so the electrical part of the
   electrochemical affinity `−Fφ·Σνz` cancels exactly.  All
   potential-sensitivity of electrochemistry is therefore an
   *interface* phenomenon — the architecture reproduces this fact
   of physics rather than assuming it.

## 6. Consequences for the rebuild

- **plates separate from bulk volumes — ruled 2026-12-04.**  The
  interface's outer plates are dedicated small capacities coupled
  to their bulk volumes by short legs, not merged into the bulks.
  Rationale: demonstration of the architecture's ability to model
  the interfacial structure explicitly.
- the dl_metal / dl_surface / dl_elyte triple from the charge lineage
  survives *topologically* — it always was the three point capacities;
  what changes is the semantics (states, energy, capacitor reading)
- DL entities are distributed-archetype by shape agreement — finite-
  volume chains are the design intent, and transport-leg equations
  must carry per-leg Kirchhoff semantics (the aa-fv3 freeze exposed
  the series-scalar emission, see `lumped-aa-model.md` §aa-fv3)
- **species states are molar amounts — ruled 2026-12-05.**  Everything
  in moles, conform with the basic species-quantities definition.
  Mass is derived (`m = Σ nᵢMᵢ`, molar masses data-layer content);
  the conservation audit runs on mass/elements computed from the mole
  states — no duplicate state.  Moles are not conserved in reaction
  (`Σν ≠ 0` in general); mass and elements are, exactly, through the
  same stoichiometric tables.
- **capacitance energy in the plate surfaces — ruled 2026-12-05.**
  Physical view: compact Helmholtz layer dominating in concentrated
  electrolyte (sub-nm Debye length in the flashlight's ~7 M KOH),
  diffuse-layer (Gouy-Chapman) contribution a documented refinement
  path.  The electrostatic energy is configurational — a property of
  the charge arrangement, not of any material inventory — and enters
  as a constant-C term split symmetrically into the two plate
  surfaces (`U_m` ⊃ `Z_m²/4C`, `U_e` ⊃ `Z_e²/4C`; total `q²/2C` in
  the symmetric case `Z_m = −Z_e = q`).  `Δφ` is derived as the
  difference of conjugate intensities (`φ_m − φ_e = q/C`), never
  imposed — the energy-surface formalism stays local in each
  entity's own natural variables.  Caveats recorded: independent-
  squares is exact only for the symmetric separation coordinate —
  net-charged interfaces are real physics (the cell's electrodes
  charge each other: the cell itself is a series capacitor) and the
  refinement belongs with the DL-chain work; potential-dependent C
  likewise.

## Provenance

Session 2026-12-04, following the aa-fv3 machinery-boundary finding
(committed `0c70c89`).  User rulings in dialogue; analysis and draft
by cascade.  Related: `docs/legendre-machinery.md` (§19 groundwork),
`docs/lumped-aa-model.md` (the failed first finite-volume attempt).
