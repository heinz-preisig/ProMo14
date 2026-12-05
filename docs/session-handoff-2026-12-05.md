# Session handoff — 2026-12-05

**The day the design phase closed.** Morning: the purge. Afternoon:
parameter-data design converged. Evening: the entity foundation
finished ruling and both design tracks were promoted into the
normative layer. All commits pushed through `de22f63`.

## Morning — the purge (fe1b5e3)

The naked-charge battery frame retired in full: 9 models, 3 assignment
lines, the species artefact, 22 equations/14 variables, 11 entity
types, `idx_arc_charge`/`F_el` — deleted. `seed.py` floor-migration
fix plus regression test prevent resurrection (the seed-vs-ruled drift
class, again). 663 tests pass; audit 0 errors/100 consistent; store
clean. Archive tag `archive/pre-foundation-purge` at origin for the
pre-purge state.

Kept: the affinity chain, mass-action kinetics, adsorption, the
mechanical/thermal library, CoolProp, the DataSource artefacts.

Loose ends recorded: the `phi`/`i` token_signal hack (retired with the
frame — demands a principled replacement in the new one), ~20 dead
battery-era `author_*.py` scripts (removal candidates), the orphaned
`dUdt` variable (legitimate symbol in the new frame, removal
candidate as battery-era diagnostic).

## Afternoon — parameter-data design converged (746d0b6)

`docs/parameter-data-design-draft.md` captured the converged
positions. Ruled and promoted the same evening — see below.

## Evening — entity foundation completed and promoted

The remaining ruling threads closed in dialogue, each captured into
`docs/entity-foundation-draft.md` as it landed:

- **§5d** (639bedf) — charge token: bulks genuinely drop `Z`, plates
  are the only charge states, Kirchhoff emerges as the algebraic bulk
  balance.
- **§5e** (9d45bf7) — thermal energy fluxes: storage is per-token,
  dissipation and thermoelectric effects emerge from exact flux
  bookkeeping, no heat terms ever authored, wires distributed-in-energy
  chains with the lumped model degenerate.
- **§5f** (bb2e99f) — conversion is the third mechanism class,
  heterogeneous at interfaces and homogeneous within volumes; species
  states molar throughout.
- **§6 capacitance** (2636263) — constant-C electrostatic term split
  symmetrically into the plate surfaces, `Δφ` derives as the conjugate
  difference. **Foundation conceptually complete.**

Then the promotion passes, one commit each per R-PROC-2:

- **b3cc798** — entity foundation into the normative layer.
  `rules.md`: R-MOD-1 revised (exactly one mechanism per token —
  transport *or* conversion), R-MOD-5 revised (interface = two plate
  capacities flanking a conversion locus), R-MOD-8 revised (coordinate
  set entity-dependent), R-MOD-10 amended (molar species inventories),
  **R-MOD-12/13/14/15 new**. `design-principles.md`: §14 amendment,
  **§21** (electrical interface foundation), **§22** (thermal flux
  bookkeeping); charge-frame purge marked in the gaps list.
- **de22f63** — parameter & property data into the normative layer.
  `rules.md`: R-EQ-1 amended (**pre-bound `promo:value` channel
  evicted** — values enter only through the data layer at
  instantiation), **R-DATA-9..14 new** (registry keys, constants vs
  data, reference+snapshot with mandatory staleness diagnostic,
  closure artefact lines, specimen meta-models, fitting separate).
  `design-principles.md` **§23**; concepts-and-architecture value rows
  realigned with the migration-pending note.

Both drafts are now narrative records pointing at their normative
homes. Structural results worth remembering:

- **Homogeneous reactions are potential-blind automatically** — `Σνz = 0`
  kills the electrical part of the affinity inside a uniform-φ volume;
  all potential-sensitivity of electrochemistry is an interface
  phenomenon, reproduced not assumed.
- **The second law is structural** — positive transport coefficients
  make the work-flux difference positive in both directions;
  dissipation cannot come out negative.
- **Electrostatic energy is configurational** — which is why the
  capacitance ownership question was slippery; the symmetric split
  into plate surfaces reproduces exact conjugates while keeping energy
  surfaces local in their own natural variables.

Regression tests for the ruled semantics defer with the machinery
(states-inversion work item), per the established R-MOD-10/11 pattern.

## Tomorrow's start — the piecewise-expression construct

**Critical path**: blocks the Podlaha Table IV electrolyte curation
and the `Rp < 0` forward-only precipitation clip. Begin with a short
ruling discussion before any implementation:

1. **What the construct is** in the expression language — a
   first-class `piecewise(cond, a, b)` node vs a clamp/clip primitive
   family. Consider: how conditions are typed (boolean expressions
   don't exist in the language yet — comparison operators either),
   whether multi-branch nesting is needed or binary composition
   suffices.
2. **Differentiation at the kinks** — the honest-refusal precedent
   exists (`max`/`min` refuse in `differentiate`); decide whether
   piecewise refuses, differentiates branch-wise with the kink
   undocumented, or carries a kink annotation. The EOS use case
   differentiates *within* branches in practice.
3. **Codegen shape** per target dialect (Matlab/Python/Julia
   piecewise idioms) and index behaviour — elementwise over branches.
4. **Editor UI** — piecewise authoring is one of the two sanctioned
   extensions to the single equation editor (R-DATA-12 era).

## Implementation order after piecewise

Constants migration (`const_F` ontology-side per R-DATA-10, eviction
implementation, auto-instantiation rework) → data-layer machinery
(data artefacts, registry keys, reference+snapshot binding, staleness
diagnostic) → mixture-key derivability verification → entity-foundation
machinery (states inversion: integrator slots keyed on inventories
`n`/`Z`/`U` rather than rates) → closure artefact lines → curation
surfaces → the flashlight build per `docs/cell-01-design-draft.md`.

## State pointers

- Repo clean, all pushed through `de22f63`; 663+ tests passing as of
  the purge (no code changes since — docs only).
- Normative layer current: `rules.md` R-MOD through 15, R-DATA through
  14; `design-principles.md` through §23.
- Living memory database entry updated through de22f63 with the full
  ruling content.
