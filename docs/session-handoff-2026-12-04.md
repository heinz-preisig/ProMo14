# Session handoff — 2026-12-04 evening

**Topic: entity foundation for the battery rebuild — rulings captured,
three ruling threads open.**  No store mutations, no backend/frontend
changes today — pure design documentation.  Nothing to save; safe to
pull on the other machine (`git pull`, no wipe-restart as always).

## Where we are

The aa-fv3 post-mortem turned into a full redesign of the entity
foundation.  Two new documents carry the state:

- **`docs/entity-foundation-draft.md`** — the rulings.  READ THIS
  FIRST tomorrow.  Status: rulings complete except §5c (three open
  threads, below).  Not yet promoted to `rules.md` /
  `design-principles.md` — promotion waits for the open threads.
- **`docs/cell-01-design-draft.md`** — minimal demonstration cell on
  the new foundation: electrolyte + two electrodes, explicit
  three-point interfaces, thermal in scope, verification ladder.
  Gated on the open rulings; not yet implemented.

## Rulings made today (all in the foundation draft)

1. States = conserved quantities: species amount in **moles**
   (`U(S,V,n)` — ruled moles), **charge symbol Z** (not q/qel —
   collision with heat), total energy; momentum unused but not
   excluded.  Derivatives never states.
2. Three disjoint mechanisms: volumes store, legs transport,
   interfaces convert.  Every mole/coulomb/joule has exactly one way
   to move between any two capacities.
3. Interface = **three point capacities**: metal-side plate Z_m,
   electrolyte-side plate Z_e, middle conversion locus — middle
   stores a *small inventory* ("no system is ever in absolute zero
   state — physical statement").  This is the dl_metal/dl_surface/
   dl_elyte triple surviving topologically with corrected semantics.
4. **Plates separate from bulk volumes** (user: "we do a
   demonstration of ProMo's ability to model such systems").
5. Across interfaces: conversion only, never transport.  Charge
   crosses only embedded in reaction stoichiometry; double-layer
   charging current approaches from the bulks and never traverses.
   Affinity (electrochemical) is the driving force; **Nernst = its
   equilibrium special case**, not an always-on constraint.
6. Charge is species-carried everywhere (ions, electrons) — never a
   naked flux.  Derived-in-principle, primitive-in-practice.
7. **Capacitance energy owned jointly by the two plates** (user:
   "keep two"), symmetric, never one plate alone.
8. **Thermal effects in scope** — temperature is an effect of energy;
   energy balances run dynamically; dissipation and reversible T·ΔS
   heat *emerge* from structure, never patched.  Environment room +
   heat leg as boundary.

## OPEN — tomorrow's discussion, in order

1. **Charge-token ruling** (physics first): how the charge token is
   licensed/paired given it violates generic token uniformity.
   PIVOTAL QUESTION: do bulk volumes carry a degenerate Z coordinate
   for machinery uniformity, or genuinely drop it — Z primitive only
   at interface entities?  Session ended with the flux-vs-accumulation
   argument on the table: metal bulks physically cannot accumulate
   (femtosecond relaxation — shielding is exactly this), so dropping
   Z there neglects nothing real; accumulation persists only at
   plates where the reaction plane blocks redistribution.
2. **R-MOD-8 revision** — follows from 1: coordinate set becomes
   entity-dependent; `qel` → `Z` in the rule text at promotion.
3. **Explicit Kirchhoff ruling** — per-leg fluxes, per-node per-token
   balances with visible incidence, conservation telescoping to
   boundary flows as structural identity.  Machinery question (how
   much is authored vs generated from topology) is downstream of the
   semantic ruling.
4. **R-MOD-1 tension** (found in the rules audit): "every token flow
   between two capacities requires a transport system" vs the
   interface's internal conversion links, which must NOT be typed
   transport.  Needs ontology-level resolution (conversion as a
   declared mechanism class?) before cell-01 authoring.

## Rules-audit findings (already reported, user-aware)

- R-MOD-8 symbol collision (`qel` in rule text) — update at promotion.
- Load entity should be typed transport (R-MOD-4), design table hedged.
- R-MOD-5 compatible with three-point interface but silent about the
  middle capacity — amend at promotion.

## After the rulings land

Promotion pass: rulings twice (`design-principles.md` + `rules.md`),
regression tests per R-PROC-1, THEN cell-01 implementation following
the ladder in `cell-01-design-draft.md` §6.  Open choices there for
the user: AA species reuse (recommended) vs pedagogical couple;
external circuit minimal; plate capacity scales ~µF/cm².

## Environment notes for the other machine

- `git pull` — everything pushed; no store state involved today.
- Backend tests if touching backend: `uv run pytest backend/ -x -q`.
- Node via `source ~/.nvm/nvm.sh` if frontend work arises.
- Same hard rules: API-only store mutations, save before backend edits.
