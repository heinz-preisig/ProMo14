# Session handoff — 2026-12-14 (evening)

**The morning's state-role axis was reversed the same day:
primary/secondary are now children of `function:state`,
`fundamental-state` is retired — fundamental/derived is structural,
never authored.  The thermal consumer content (reference pair +
caloric constraint) is authored in the library but not yet wired into
any behaviour assignment.**  Everything committed and pushed — `main`
at `27747cd` plus this handoff commit.  **790 backend tests pass.**
Safe to pull on the office machine (`git pull`; no wipe-restart — the
seed-floor migration replays idempotently on any load, and legacy
picks rewrite at load).

## ⚠ The same-day reversal — read before the morning handoff

The morning handoff (this directory, same date) describes the
dedicated `state-role` axis as the ruled design.  **That design did
not survive the day.**  Seeing the duplicated vocabulary in the
editor, the user asked the right question and the orthogonality
premise evaporated: the axis was justified by "a state can be
fundamental *and* primary at once" — but fundamental/derived is
*structural* (graph leaves / equation presence — computed, never
authored), so there is no authored second distinction to be
orthogonal *to*.  States never combine with the sibling function
terms either, and the merged tree gives is-a-state inheritance for
free: a variable classified `primary-state` is discoverable as a
state transitively, where the split axis needed a redundant second
pick.  User ruled the merge; implementation landed in `27747cd`:

- **Ontology**: `function:state` now has children `primary-state` /
  `secondary-state` (the legacy `secondary-state` term IS the merged
  term — existing picks never had to move).  `term_function_fundamental_state`
  and the entire state-role axis are retired — removed by the seed
  migration, and re-removal is idempotent so hand-resurrection is
  undone on every load.
- **Data**: `_migrate_state_classification_picks` rewrites legacy
  picks at load — `fundamental-state` → `primary-state` (the legacy
  pick *was* the integrator-carried class; `n` the witness), the
  one-day-old state-role terms onto their function-axis counterparts.
  In the live store: `n` → primary-state; `V`, `H_ref` keep
  secondary-state untouched.
- **Nomenclature ruling** (the user asked what to call the special
  leaves): *fundamental variable* survives as **prose** for the
  variable leaves of the var/expr bipartite graph — leaf-ness is the
  structural fact, the **determination axis sorts the leaves**
  (`constant` = numeric-input kind, `variable` = fundamental).  No new
  vocabulary; the concept never re-enters the classification axes.
- **Regressions**: `test_seed_state_classification_merge`,
  `test_migrate_state_classification_picks`; `test_seed_axes` updated.
  Docs landed in the same commit (rules R-ONT-7, §24/§27, the three
  living docs) — including the honest reversal narrative in §24.

SEED_FLOOR is `2026-12-14.2`.  Consumer contract unchanged: match
term IRIs, never labels.

## Thermal consumer: authored, test-driven, not yet wired

Authored in the library (all verified correct):

- **`T_ref`** (`V_349`) — instantiate-of-`T`: constant / intensive /
  secondary-state.
- **`H_ref`** (`V_348`) — instantiate-of-`H`: constant / extensive /
  secondary-state.
- **`H`** carries three alternatives: `E_18` (Legendre), **`E_107`**
  (running-bound accumulator `Integral( dHdt :: t in [to, t] )`),
  **`E_86`** (caloric constraint `( H_ref + Integral( Cp :: T in
  [ T_ref, T ] ) )` — the thermodynamic-space integral).

**Test-drive verdict: nothing broke — and nothing is exercised.**
Model report, `/code`, `/initial` all answer cleanly, but `E_86` has
zero mentions in the instantiation report: the behaviour assignments
are purely mechanical (`etype_lumped` states `dmdt`/`dPdt`,
mechanical-energy equation sequence).  No enthalpy state, no thermal
equations wired anywhere.  The four plan problems in the report
(`V_57` unfilled cells, `E_29` overdetermined) are pre-existing
legacy mechanical-content issues, unrelated.

**Next step (user's words: "I need to expand the entities next")** —
wire the thermal content in the **behaviour-linker** app:

1. `dHdt` joins `hasStateVariable` of the lumped entity (states are
   the derivative variables, mirroring `dmdt`/`dPdt`).
2. The enthalpy balance and the caloric constraint enter the
   equation sequence — **but see the open design question below**.
3. Value cells for `H_ref` / `T_ref` / `Cp` fill through the data
   layer at instantiation.

Only then do the machinery gaps become exercisable — fix nothing
blind:

- **`ic_targets` defect candidate**: binds an IC target for *any*
  definite integral without checking the integration variable is
  time.  First fix candidate once wiring exists.
- Inverse-box hosting, t₀ pin channel, sufficiency analysis —
  deferred machinery, unchanged from the morning handoff.

## Open items for the next session

- **Wiring design question**: does the caloric constraint go manually
  into the assignment's equation sequence, or should the state-box
  machinery pull it automatically — §27 says the determination chain
  is supplied by the var/expr graph, which reads as auto-inclusion
  once `H` is a declared state.  Recommend: wire manually first, let
  the consumer teach us what auto-inclusion must do.
- **Curation**: `H` itself is classified plain `function:state` —
  the merged tree offers `primary-state`, which is what `H` is.
  One dropdown edit when convenient.
- **Frame-dialogue refinement — converged but UNRULED**.  The
  evening dialogue on enthalpy reference frames converged on:
  zero-at-initial is legitimate for the inert corner (no conversion);
  with conversion, reaction-invariance of the shift demands
  element-consistency — the shift vector lies in `im(Eᵀ)`, i.e.
  per-atom contributions, which is exactly what the atomic balance
  enforces; formation tables are the canonical element-consistent
  frame; the caloric constraint itself is frame-agnostic as an
  equation — the frame lives in data values + provenance.  Candidate
  §27 refinement awaits the user's confirmation as ruling before it
  lands in the living docs.
- **`E_29` sibling sub-index contraction** — checker machinery gap,
  carried from before, still open.

## Housekeeping notes for the office machine

- `git pull` — everything is on `main`.  No wipe-restart: the seed
  floor replays idempotently, legacy picks rewrite at load.
- The save-before-backend-edits discipline applies as always —
  anything written under `backend/` triggers the uvicorn reload and
  discards un-saved store mutations.
- Frontend edits need a dist rebuild (`source ~/.nvm/nvm.sh` first).
