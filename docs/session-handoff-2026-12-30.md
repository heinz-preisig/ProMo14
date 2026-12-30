# Session handoff — 2026-12-30 (midday)

## What landed

**R-EQ-18 zero-jump curation diagnostic — implemented** (queue
head from the 12-29 handoff; ruled in dialogue 2026-12-30).

- **Mark**: equation-level `promo:continuityRequirement →
  contreq_zero_jump`.  The obligation attaches to the form, not
  the quantity — alternatives on one variable differ by design
  (sharp provenance parent vs curated smooth child).  Seeded
  instance class `contclass_continuity_requirement` in
  `seed.py`/`vocab.py` (`SEED_CONTINUITY_REQUIREMENTS`,
  `SEED_FLOOR 2026-12-30`).
- **Why not derived**: variable classification axes demonstrably
  cannot carry the distinction — `ceqZn_cm3`, `kappa_Scm`,
  `Eocp_zo` are all `determination:variable + role:output`.
  Marking is explicit curation.
- **Diagnostic**: `backend/equation/zero_jump.py`.  Scans
  canonical `rhsExpression` trees for `Piecewise` nodes; the
  axis is the single unvalued operand inside the condition;
  affine conditions are rooted analytically (`f(0)`, `f(1)`,
  `f(0.5)` linearity probe — non-affine is an honest refusal,
  solver machinery); both branches evaluated at the root.
  Operand values resolve through `promo:value`, scalar value
  cells, then `feedsVariable` quantities across scope plus the
  artefact's `usesData`/`usesDataSource` pins (data pins are not
  resolution pins — traversed explicitly).
- **Surface**: `/api/equation/consistency` report gained a
  `zero_jump` rows section (`service.py _consistency_report`).
  marked+jump=error, unmarked+jump=advisory,
  marked+consistent=consistent, unresolvable=unresolved —
  never a write-path gate.

## Real-data first run (committed content)

- Podlaha sharp parents: `kappa_sharp_p4` 3 boundary jumps
  (worst ≈ 7.3e-3 at mid threshold), `ceqZn_sharp_p4` 2 jumps
  (~1e-6 scale) — all advisory, unmarked.
- OCP k-selections: all 4 jump (k1 +0.2395, k2 −0.6367,
  k3 −1745.6, k4 −21.4) — the documented literature-faithful
  ~38 mV `Eocp` discontinuity, advisory.
- **Mark placed**: `E_ceqzn_sharp_p4` carries
  `promo:continuityRequirement → contreq_zero_jump` — its 2
  boundary rows report **error**; kappa/OCP stay advisory.
  Write path: `EquationRecord.continuity_requirement` +
  `graph_store.add_equation` persist; the schema is
  `ontology/models.py`, **not** `EquationIn` (a first attempt
  fielded the wrong model — silent pydantic drop).

## Tests / docs

- `backend/equation/test_zero_jump.py`: 10 tests — unit-level
  (advisory/error/consistent/unresolved, non-affine refusal,
  constant condition, nested piecewise) + real-data guards on
  committed `data/*.trig` (Podlaha + OCP jumps surface).
- Suite: **869 passed**.
- Docs double-landing: `rules.md` R-EQ-18 amended,
  `design-principles.md` §25 ruling paragraph, `suite-status.md`
  queue updated.

## Mechanics notes

- Two import edits (`POWER` in test, `SEED_CONTINUITY_REQUIREMENTS`
  in `seed.py`) silently reverted on first apply — re-applied.
  Watch for it: `NameError` at runtime despite a successful edit.
- `NumericConstant` in canonical trees wraps str; unary ops are
  `promolg#<name>` fragments (`ln`, `exp`, `inv`, `neg`, …);
  namespace is `https://w3id.org/promo/language#`.
- Piecewise eager semantics: `cond >= 0` selects `above`
  (arg 3) — evaluator mirrors codegen.

## Queue

~~Zero-jump curation diagnostic~~ → ~~interpolated-closure
binding class~~ → value-layer eviction migration → states
inversion → conversion-distribution migration (BL §61) →
curation surfaces → flashlight (`docs/cell-01-design-draft.md`).

Decision taken: `E_ceqzn_sharp_p4` marked — the standing error
pair documents that the sharp form fails the inventory
requirement its smooth child discharges.  kappa (transport,
exempt-class) and OCP selections stay unmarked advisories.

Store-mutation mechanics (this session's actual sequence):
uvicorn reloads rebuild the store from `.trig` — a PUT that
lands between backend edits gets wiped by the next reload.
Order was: code first, reload confirmed live, then PUT, then
`./dev.sh save`, then commit.

## Interpolated-closure binding — materialization (afternoon)

Ruled in dialogue: **bind by materialization**, not reference —
the R-DATA-11 reference+snapshot discipline lifted from cells to
surfaces.

- `graph_store.resolve_surface(graph, variable, axis_variables,
  source_graph, source_surface)` — copies grid+values+method via
  `set_table_surface`, stamps `promo:valueReference` → source
  surface + `promo:resolvedVersion`.  Axis signature is
  closure-side: source axes name in-artefact quantities (Q3
  still open), so the bind request supplies the ordered argument
  variables explicitly; count must match.
- `POST /api/instantiate/values/resolve-surface` — `usesData`
  pin discipline + scope checks mirroring `/values/resolve`.
- `graph_store.stale_table_surfaces` — same line-level version
  comparison as cells; wired into the instantiation report as
  `stale-surface-reference` problems.  Draft-resolved surfaces
  never go stale.
- Tests: `backend/instantiate/test_resolve_surface.py` (4 —
  materialize/stamps, axis-count mismatch, non-table rejection,
  draft-never-stale; synthetic in-memory table — no committed
  table content exists yet).
- Docs: `rules.md` R-DATA-15 amended, `design-principles.md`
  §26, `suite-status.md` queue.

Remaining gaps of the binding thread: only `interp_multilinear`
implemented in codegen (`plan.py` rejects other methods);
indexed/vectorized surfaces unimplemented; the bounds-check
advisory from §26 not yet built; no committed table content —
first real consumer still to be curated (Zhang OCP table is the
candidate).
## Value-layer eviction — realigned, not migrated (afternoon)

Queue item resolved by ruling: the 10 model-local `promo:ValueCell`s
(`to`, `te`, `kConvX`, `Ayz`, `p_mech`, `dmdt`×3, `m`) carry
operating conditions, boundary pins and initial loadings — **no
species subject, so R-DATA-20 gives them no data-artefact home**.
They are instantiation content, not data: un-referenced cells are
the legal fill-in channel and the staleness machinery correctly
ignores them.  R-DATA-11 amended ("never carries values" scopes to
data-resolved values); the design-principles open-problem bullet
rewritten; scenario artefact classes deferred until a second
consumer needs curated, versioned operating sets.  Docs-only
change — no store mutation, no code.

## States inversion — slot emission + species-slot repair (evening)

Queue item partially resolved: the **forward** state-slot emission
landed; non-causal inverse-box consumption stays queued.

- **Bug**: for `inventory := Integral(rate :: t in [to, t])` with the
  lhs a declared state, emitted residual assembly targeted the
  derivative of the *integral expression* — codegen did not recognise
  the integrator-slot relation.  Legacy alias direction
  (`_integral_alias`) handled only the opposite, non-state-lhs form.
- **Fix**: `PlanBlock.integrated_rate` — planning derives the named
  `VariableReference` integrand when the lhs is a declared state and
  the canonical RHS passes `is_time_integral`; unnamed/non-variable
  integrands are refused (`VarError`).  `emit_common.Dialect.render_rhs`
  renders the rate variable through the normal unit/index-checked path
  — shared across Python, Julia, MATLAB.  IC/steady-state layouts were
  already correct once the RHS is the rate.
- **Verification**: synthetic decay (`k=0.1`, t 0–10, 101 samples,
  Radau 1e-10/1e-12) — legacy vs inventory trajectories identical
  (max diff 0.0), analytical error ≤ 3.03e-11, balance residual zero.
  Python executed; Julia/MATLAB emission syntax-tested only.
- **Content migration**: live catalogue audit — only `test_01`, five
  generic assignments; **no battery model or electrode/electrolyte
  assignment exists to migrate** (charge-series purge 2026-12-05 was
  complete).  Surviving applicable content: `library#E_51` (species
  inventory `n` slot) was horizon form `[to, te]` — migrated to
  running `[to, t]` through `POST /api/equation/alternatives` in the
  owning library graph, preserving IRI `E_51` and ownership;
  `scripts/migrate_inventory_slots.py` is audit-first, idempotent,
  and re-run confirms already-running.  Battery `Z`/`U` content is
  new authoring under the replacement foundation, not restoration.
- **Regressions**: `backend/instantiate/test_inventory_states.py`
  (10) — all-dialect emission, plan roundtrip, boundary recognition
  (horizon/non-time/wrong-lower), unnamed-rate rejection, trajectory
  equivalence, committed E_51 guard, no-assignment-declares-rate-as-
  state guard.  Two stale `test_builder` endpoint expectations updated
  to follow canonical `Integral(J)` over inconsistent RHS text.
- **Suite**: 883 passed.  Docs: R-EQ-21 amended (emission + citations),
  §27 machinery paragraph realigned, suite-status/behaviour-linker
  status realigned.
- **Live-model limit**: `test_01` `/model` and `/code` return 500 in
  `structure._size` (`len(None)` on an unresolved index) — a separate
  pre-existing blocker; no live-model execution claim is made.

## Queue (evening)

~~Zero-jump curation diagnostic~~ → ~~interpolated-closure binding~~
→ ~~value-layer eviction migration~~ → ~~states inversion (forward
slot emission)~~ → inverse-box consumption in scheduler/codegen →
conversion-distribution migration (BL §61) → curation surfaces →
flashlight (`docs/cell-01-design-draft.md`).  Side queue: fix
`structure._size` unresolved-index crash blocking live `test_01`
verification.

## structure._size crash — fixed (evening, second commit)

Queue side-item resolved: live `test_01` `/model` and `/code` 500ed
in `structure._size` (`len(None)`).

- **Root cause, two defects.**  (1) The builder's documented contract
  — "unresolved indices … are reported as problems, never silently
  dropped" — was unimplemented: no `unresolved-index` problem kind
  existed; `None` element sets flowed silently into the plan.
  (2) `structure._size`/`_slots` didn't tolerate the designed `None`
  representation (`test_unresolved_index_stays_symbolic` — symbolic
  is intentional), so the diagnostic crashed before the report —
  the very surface for such problems — could be delivered.
- **Fix**: builder emits `unresolved-index` problems (var, index,
  entity type, remedy hint); structure degrades `None` to size-1
  slots, matching plan.py's `max(1, len(els or []))` convention.
  Catalogue entry in `docs/problem-catalogue.md` (the coverage test
  enforces it).
- **Live result**: `/model` 200 with 13 problems — six
  `unresolved-index` (idx_species on etype_lumped V_99/100/101 and
  etype_environment chemPot_el: the species distribution covers
  neither node), overdetermined-equation ×4, unfilled-cells ×2,
  unmarked-input ×1.  `/code` 200 with `ok: false` — a precise
  refusal ("index idx_species not in node indices"), correct for
  unresolvable content; emitting wrong indexing silently would be
  worse.
- **Content gap now visible**: test_01's species distribution does
  not cover the lumped/environment nodes — authoring work, not a
  code bug.  This is the first concrete content task the repaired
  report surfaces.
- **Tests**: `test_unresolved_index_reported_as_problem` (fires on
  uncovered species index, silent once covered),
  `test_structural_diagnostics_tolerate_unresolved_indices`.
  Suite: 885 passed.

## Inverse-box runtime consumption (2026-12-30 late evening)

BL §63's remaining half implemented: the instantiate pipeline now
consumes the closure engine's non-causal inverse-box resolution end
to end.

- **One analysis, two consumers** — `closure.resolve_definitions` is
  now public; the builder re-runs it per instantiated entity type
  rather than re-implementing.  Endpoints are enriched by
  instantiation knowledge: binding-derived data pins (incidence,
  constant, parameter, fixed, surface, direction, alignment) and
  class natures (constant/fixed/state can never be inversion
  unknowns — a state-class variable is integrator-owned whether or
  not the assignment lists it) enter through the resolution's
  auto-instantiated channel.  `EqBinding.inversion_target` carries
  the result.
- **Scheduler** — the inversion target is what the equation defines;
  the block reads its pinned lhs as an additional dependency; the
  self-edge surfaces as a singleton algebraic loop.
- **Plan** — `PlanBlock` carries `inversion_target` plus target
  instance/name/indices; serialization round-trips.
- **Emission** — inverse-box blocks are loop tears whose iterated
  unknown is the TARGET; the residual subtracts the pinned lhs VALUE
  (state unpack or computed local), never the unknown slice.  Shared
  helpers `unknown_name/unknown_indices/unknown_size/
  residual_subtrahend` in `emit_common`; all three dialects adapted.
  The t0 initial solve registers the target as its algebraic unknown
  and reads the pinned state value rather than `d<state>`.
- **Reclassification** — inversion targets bind as `local`; without
  the inversion-aware pass they looked like unbound inputs and would
  have emitted as runtime parameter reads.
- **Regressions** — `backend/instantiate/test_inverse_boxes.py` (7):
  builder/scheduler/plan metadata, numeric end-to-end caloric
  inversion (`H = Cp·(invTref·T² + T)`, `dH/dt = Qin − k·T` — nested
  fsolve inside Radau matches the analytically inverted reference to
  1e-7), initial-solve layout, emission shape.
- **Gotchas recorded:** the equation DSL has no `/` division infix;
  scipy fsolve zero-seeded quadratic boxes need a non-vanishing
  Jacobian at the origin (the linear term provides it).
- **Store churn reverted:** the `dev.sh save` serialization noise in
  `data/*.trig` was verified RDF-isomorphic to HEAD for all seven
  files and checked out before committing — semantic-only commit.

Suite: **892 passed** (885 baseline + 7 new).
