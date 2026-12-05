# Entity foundation — DRAFT for review (2026-12-04)

**Status: in-discussion draft.** Captures the entity-level rulings
from the 2026-12-04 design session (aa-fv3 post-mortem).
**§1 promoted 2026-12-05** (user-confirmed): states = conserved
quantities is now R-MOD-10/11 in `rules.md` + §19 of
`design-principles.md`.  §2 onward remains in discussion — the
charge-token question (bulk Z coordinate vs interface-only) is the
open thread.

## 1. State = conserved quantities

The state of every physical entity is drawn from the conserved-quantity
inventory:

- **species mass** — per-species amounts (conserved except reaction
  conversion; total mass = sum, derived, not state)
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

1. **Kirchhoff must be explicit** (user 2026-12-04): per-leg fluxes
   driven by that leg's endpoint intensity differences; per-node,
   per-token balance equations with visible incidence; conservation
   telescopes to boundary flows as a structural identity.  Nothing
   network-wide implicit in emission (the aa-fv3 failure mode).
2. **Charge token needs its own ruling** (user 2026-12-04): the
   generic token rules assume uniformity that charge violates —
   carrier-coupled licensing (species flux × z·F, never naked),
   effort discontinuity at conversion boundaries (affinity is the
   correct driving quantity, generic effort-pairing insufficient),
   state-vs-constraint duality.
3. **R-MOD-8 revision in light of the above**: coordinate set of the
   fundamental relation is entity-dependent.  Bulk volumes: physics
   enforces electroneutrality (charge relaxation femtoseconds in
   metals — accumulation doesn't happen, shielding is exactly this);
   dropping Z there neglects nothing real because charge *transfer*
   is flux (species-carried), independent of whether Z is a state.
   Interface plates: Z primitive — accumulation physically persists
   there because the reaction plane blocks redistribution.  Flux
   vs accumulation distinction is the key: the coordinate lives
   where accumulation is physically possible.  Electrolyte-side
   plates are separate entities, so bulk electrolyte can be
   electroneutral while plates hold the separation.

   PIVOTAL OPEN QUESTION for next session: do bulk volumes carry a
   degenerate Z coordinate for machinery uniformity, or genuinely
   drop it — Z primitive only at interface entities?  (Symbol
   update qel → Z needed in R-MOD-8 text either way at promotion.)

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
- open: species state primitive — moles vs mass (stoichiometry natural
  in moles, mass strictly conserved; choice propagates into units)
- open: how the interface capacitance enters the energy surface
  (electrostatic energy of the charge separation — belongs in U of
  the two outer capacities or the interface as a whole?)

## Provenance

Session 2026-12-04, following the aa-fv3 machinery-boundary finding
(committed `0c70c89`).  User rulings in dialogue; analysis and draft
by cascade.  Related: `docs/legendre-machinery.md` (§19 groundwork),
`docs/lumped-aa-model.md` (the failed first finite-volume attempt).
