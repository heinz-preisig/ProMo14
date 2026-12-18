# Session handoff — 2026-12-18

**The foundation was ruled, named, and populated.  Three working
commits landed in sequence: the 2026-12-18 dialogue rulings in the
docs, the methane EOS migration into the first species-keyed data
artefact, and the dissolution of the library's shadow constant layer
into the foundation.  Everything is committed; **828 backend tests
pass**; the store is saved.  Data migrations happened — wipe-restart
is NOT needed (the migrations went through the API and the saved
`.trig` state is the committed truth), but `git pull` plus an ordinary
backend restart is required on the office machine.**

## Rulings landed (commit 07b091c — docs only)

Reasoning record `design-principles.md` §17 + open design questions;
normative extract `rules.md` R-ONT-4.  Prose rename swept across all
12 living docs.

- **Terminology.**  The seed *floor* is the **foundation** —
  *fundamental* was rejected (collides with the fundamental/derived
  quantity distinction), *kernel* is the configuration-space kernel,
  which is one part of the foundation.  Mechanical debt: code
  identifiers `SEED_FLOOR` / `promo:seedFloor` / `apply_seed_floor`
  unchanged — prose authoritative, code rename + predicate migration
  is follow-up work.
- **The foundation never mutates — it grows by extension only.**
  Corrections arrive as additions, never edits; this is what makes
  the everything-pins-it direction of R-ONT-6 safe.
- **Two-leg admittance test.**  (a) *architecture-pinned* — machinery
  cannot operate without it; or (b) *modeller-choice-free* — no
  modeller of the domain could coherently choose otherwise.  Failing
  both legs means application content.
- **Constants taxonomy.**  Mathematical-universal + defining-exact
  (SI-2019: e, h, k, N_A, c, K_cd, Δν_Cs) are foundation seed;
  derived-exact (`F = e·N_A`, `R = k·N_A`) are **equations, never
  numbers**; measured/fitted constants (`g`, material properties)
  are authored content, never seeded.
- **Templates deferred to identification**, with the
  production/housing split ruled same day: identification *produces*
  coefficient sets, the data layer *houses* them — one artefact
  shape regardless of who ran the fit; provenance carries the
  production story.
- **GUI per artefact class** opened: ruled direction is two surfaces,
  not one stretched one — the equation editor grows class-awareness;
  the data surface is new grid-shaped machinery linked to
  instantiation + identification.
- **Cross-domain linking** (optics, molecular modelling) opened —
  the link-and-separate problem is unruled.

## Methane EOS migration (commit 2485953)

`scripts/migrate_methane_eos.py`, values-first, idempotent:

- **`aggstate_fluid` seeded** as root aggregation state; gas/liquid
  re-parented under it (additive — first consumer is the fluid-region
  EOS).  Regression test updated (`test_seed_aggregation_states`).
- **`closure-coolprop-methane`** — the EOS island moved out of the
  library: 78 `cpme_*` coefficients + 3 reducing-state constants +
  8 chain variables with their form equations, all symbolic-only.
- **`data-coolprop-methane`** — the **first species-keyed data
  artefact**: subjectKey `<aggstate_fluid-iri>|74-82-8` (methane CAS),
  `coefficientsFor` → the closure, 81 quantity records with values
  verbatim + `feedsVariable` pins + CoolProp provenance.
- **`R_me` (8.31451) migrated as fluid data** — the gas constant the
  correlation was fitted with, deliberately NOT the universal R.
  Reproducing the published thermodynamics requires the fitted value;
  this is the same consistency argument as the enthalpy reference.

## Shadow constant dissolution (commit f8a81a2)

The library had grown its own constant layer before the foundation
seed existed — V_82 Boltz, V_83 Avo, V_84 R, V_138 const_F, V_141
const_e — exact duplicates of the SI-2019 foundation layer.
`scripts/dissolve_library_constants.py` captured the 6 victim
equations (chemPot E_115, i E_99/E_119, Afi E_116, K E_48,
chemPot_el E_90), deleted them, deleted the 5 shadows, re-authored
the victims verbatim.  Label resolution lands incidence on the
foundation `const_R`/`const_F` automatically.  **The library's only
remaining pre-bound value is `g`** — measured authored content per
the taxonomy.  The library fully conforms.

## Migration engineering learns (reusable)

- `universe!` prefix covers the numeral network (zero/one/pi) only,
  NOT physical constants — label resolution suffices, never rewire
  to `universe!R`.
- Variable PUT is replace-semantics: carry `tokens`/`aliases`/
  `token_vector`/`port_variable` verbatim or 409 locked-fields.
- Foreign-owned equations go through `POST /api/equation/alternatives`
  in the equation's owning graph, never the variable write path.
- Fixpoint deletion loops beat hand-encoded dependency order.
- Backend restart discards un-saved mutations — the clean reset
  button for half-applied scripts (used twice today).

## Open queue (unchanged priority order)

1. **Battery data migration** (Zhang/Kriegsmann/Mao) — use
   `migrate_methane_eos.py` as template; natural next step.
2. Foreign-equation badging UI.
3. `E_cp_const` indices curation.
4. R-INS-14 machinery follow-ups.
5. `seedFloor` code-identifier rename (+ predicate load migration).
6. V_126 `g` has no provenance (minor).

## State

`git log` head: `f8a81a2`.  Store saved (`data/*.trig` committed).
All services stopped at end of day except backend (:8000).
