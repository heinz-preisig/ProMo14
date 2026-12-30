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
