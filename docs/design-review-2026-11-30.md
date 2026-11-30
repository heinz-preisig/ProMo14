# Design review — 2026-11-30

Fifth run of `.devin/workflows/design-review.md`.
HEAD: `aa550da`.  Range: `c133862..aa550da` (previous review
2026-11-25 at `c133862`; 34 commits).

Requested by the user as a *serious* review ("things happened") — the
trigger context was the empty `model-2` artefact discovered during
session work (deleted via `DELETE /api/catalogue/artefact` earlier
today and saved) plus a stale-dist serving trap.

## Baseline

`uv run pytest backend/ -x -q` → **595 passed** (588 at last
review; +7 — multi-state integrator loops, port-gather axis-takes,
canonical-rhs migration guard).  No environment noise this run —
even the snap-Octave execution tests passed.

## Verdicts

| § | Principle | Verdict |
|---|-----------|---------|
| 1 | Semantics in ontology | **conforms** — hardcoded-token/etype greps outside `seed.py`/`capabilities.py`/tests hit only fragment munging (`etype_` prefix strip), doc strings, and the `_etype_domain` ancestry walk.  *Observation:* `packages/semantic/src/remoteCatalogue.ts` `ETYPES`/`ARCHETYPE_GRAPHICALS` hardcode etype-fragment→archetype→glyph mapping in frontend code — presentation layer, framed by its own comment as interim until ontology-declared graphicals land (see findings). |
| 2 | Symbolic-only equations | **conforms** — zero numeric literals in `promo:rhs` values across all `data/*.trig` (rdflib `default_union` extraction).  New charge equations use seeded numerals/`const_*` operands. |
| 3 | Three-layer token model | **conforms** — `promo:token` only in `ontology.trig` on grouping etypes (incl. new `charge_transport`/`conduction_transport`); `carriesToken` on vars (48 library + 6 ontology); zero token predicates on arcs; stored vectors inactive metadata. |
| 4 | Token neutrality | **conforms** — zero token decls on `F_*`/`k[A-Z]*`/`k_*`/`A*`/`const_*`/`e_*`/`theta*`/`z_el`/`lam`/`Lp`/`dp`.  Charge vars correctly split: extensives/flows/efforts tokened (`qel`/`dqeldt`/`fe`/`Ue`/`eta` → charge; `mu_el` → charge+component_mass; `Pel`/`dUdt` → energy; `phi`/`i` → signal), coefficients/params/geometry neutral. |
| 5 | Mass granularity | **conforms** — untouched in range. |
| 6 | Named graphs + pins | **conforms** — 12 graphs, pin DAG acyclic, all edges toward `ontology`; new `assignments-ct` line pins library+ontology, `model-charge-4` pins it.  `library/assignments*` and `ontology/1.0` IRIs carry slashes — the established line/version convention, unchanged from prior reviews. |
| 7 | `.trig` via APIs | **conforms** — all 10 files isomorphic live↔file after save→re-save; `model-2` deleted via the catalogue API (not file edit).  **One finding** — silent canonical-drop on save (see drift list). |
| 8 | Algebraic indices | **conforms** — suite green; `E_29` still avoided (same-index `F_conv*fmc`/`fnc`/`fhc`); new port-gather machinery (axis-takes, flat-position, scatter-diagonal) tested; scalar broadcasting for `+`/`-` remains the recorded open question. |
| 9 | Computed species | **conforms** — `promo:member` only in `species.trig` (3); model artefacts carry authored `speciesAllocation` pins only (legal — feed declarations, not computed S/Q). |
| 10 | RDFS only | **conforms** — zero `owl:` in `data/*.trig`. |
| 11 | Suite emits, user runs | **conforms** — `exec` only at `instantiate/service.py:1791` (`POST /initial`); `subprocess` only pdflatex (`document.py`). |
| 12 | Two-tier submodels | **conforms** — unchanged in range. |
| 13 | Leaf-bound arcs | **conforms** — untouched in range. |
| 14 | Transport-mediated flows | **conforms** — `requiresMechanism` unchanged (2 decls); charge models use conduction transports between capacities per ruling. |
| 15 | Construction rules | **conforms** — audit endpoint unchanged; author scripts consume `/consistency`.  Caveat: the §7 finding lets an uncheckable equation persist silently — the report can flag it only because incidence is empty. |
| 16 | Signals | **conforms** — untouched machinery; `phi`/`i` in charge_02 correctly signal-tokened. |
| 17 | Seed floor = machinery | **conforms** — `5df8a62` seeds vocabulary only (charge etypes, `idx_arc_charge`, auto-derived `F_el`); all physics (`V_130`–`V_157`, equations, `const_F := Avo·const_e`) authored via API scripts per commit message. |
| 18 | Named extractions | **conforms** — untouched; new charge vars are quantities, not extractions. |
| 19 | Derivation program | **conforms** — landed in range: `const_F := Avo·const_e`, `kEl` Nernst-Einstein (`F²·inv(R·T)·Σ z²·D_s·c`), `mu_el := mu + z·F·Ue`, `Pel` — derived coefficients per ruling. |

## Drift / findings

- **[medium] Silent canonical-drop on equation save** —
  `backend/equation/service.py:650`: `except (ParseError, VarError):
  continue` swallows check failures during PUT.  The equation
  persists with stale/empty `incidenceList`, no `rhsExpression`, no
  `rhs_latex`, and no recorded warning — the write path reports
  success.  charge_04 `E_103`–`E_106` hit exactly this (forward
  references to not-yet-saved `r_ads`/`r_des`/`r` → first save
  silently failed → `incidenceList []` persisted → a misleading
  bound-vars diagnostic; a second PUT repaired them).  Minimal fix
  direction: record the failure on the equation record (the
  `warnings` field exists but is only written on success) or surface
  it in the PUT response — the artefact should never store a
  silently-dropped canonical form.
- **[low] §7 doc text narrower than implementation** — `e594af2`
  widened the additive-token exemption from untracked-only to any
  pure superset (new ⊇ old); the principles bullet still says
  "declaring tokens on an untracked var".  Mechanical realignment
  applied (see below).  Reviewed: consistent with the ruled
  exemption — pure additions remove no candidacy.
- **[observation] Archetype classification lives in frontend code** —
  `remoteCatalogue.ts` `ETYPES` maps six etype fragments to
  archetypes by name matching.  Semantically defensible as
  presentation convention, but the *classification* (which etype is
  an environment/lumped archetype) is ontology-shaped knowledge
  duplicated in TS.  Ruling-level question: declare archetypes in
  the ontology (`promo:archetype` annotation) or accept the
  presentation-layer convention.
- **[observation] Unclassified neutral vars** — `r_ads`/`r_des`/`r`/
  `dtheta` carry no token decl (absorbs-class); `theta`'s state
  family is unclassified.  Consistent with the recorded
  "unclassified authored neutral vars" open item — charge_04 adds
  instances rather than violating anything.
- **[observation] Scalar broadcasting for `+`/`-`** —
  `(theta_max − theta)` required declaring `theta_max` `[N,S]`-
  indexed rather than broadcasting a scalar; still the ADR-008 open
  question.
- **[observation] `model-2` empty artefact** — deleted via API
  today.  Root trap: hub displays labels, the artefact's label was
  `model1` while its IRI was `model-2` — name↔IRI collision hid it
  behind `model-charge-2`.  UX gap, not principle drift.
- **[observation] charge_04 never executed numerically** — model
  verification pending (handoff Next already lists it).
- **[observation] stale-dist trap** — hub serves the last-built
  `apps/*/dist`; a `git pull` on this machine delivered committed
  src without rebuild, so the user saw pre-glyph UI.  Covered by
  the AGENTS.md rule; could add a `./dev.sh status` src-vs-dist
  staleness warning (process suggestion).
- **Uncommitted `.trig` state** — `assignments*.trig`,
  `library.trig`, `ontology.trig` modified, `model-2.trig` deleted;
  all API-produced (charge_04 authoring + artefact delete + saves).
  Left uncommitted — data commits are the user's call; this review
  commits docs only.

## Living-docs realignment

Checked `behaviour-linker-status.md`, `concepts-and-architecture.md`,
`equation-editor-overview.md`, `equation-editor-status.md`,
`ontology-data-model.md`, `suite-status.md`,
`what-am-i-authoring.md`, `worked-example.md`,
`modeller-gestures.md`, `problem-catalogue.md` (coverage via
`test_problem_catalogue_coverage` in the green suite).  Every
`tokenVector`/token-signature mention is correctly framed as
inactive/historical.  **No stale claims requiring realignment.**
Minor: `behaviour-linker-status.md` item 8 still describes the
`tokenVector`-without-`carriesToken` 400 as live guard behaviour —
borderline, plausibly still true as metadata hygiene; left alone.

## Gap-status changes

- **Multi-state integrator loops — landed in range** (`2eea30e`):
  every declared state owns a loop; ordering/auto-pull/cycle
  exemptions are per-declared-state.  Already recorded in
  `design-principles.md` (Amended 2026-11-29).
- **Port gathers — completed in range**: axis-takes (`Gather.map`),
  flat-position binding (`9a90840`), scatter-diagonal bound-slot
  gathers (`f538d73`), DL-pair identity binding (`2dea1ef`).
- **§56/§57 charge program — landed**: conduction transport,
  electrolyte lump + diffusion legs, DL electrode pair (continuity
  by identity), `mu_el`/`Pel`/`z_el`/`D_s`/Nernst-Einstein layer,
  `assignments-ct` fork, ct-adsorption variant (`theta` state).
- **Open items unchanged**: `E_29` sibling sub-index contraction;
  overdetermination DOF check; cross-artefact consistency review;
  occurrence-path residue (per-occurrence constant duplication,
  conservative aggregated port edges); scalar broadcasting;
  `Pel` X↔A_el join wiring.
- **New finding (not a ruling gap)**: silent-save swallow above.

## Proposed `design-principles.md` edits

- **Applied (mechanical):** §7 exemption bullet widened to match
  `e594af2` (any pure addition); §19-adjacent landed-notes addendum
  recording §57 + the multi-state-integrator/post-gather landings.
- **Proposed only (ruling-level):** (a) archetype→etype mapping —
  ontology-declared annotation vs presentation convention;
  (b) save-path failure visibility — record-vs-surface policy for
  uncheckable equations (the finding above names the mechanism;
  the policy choice is yours).
