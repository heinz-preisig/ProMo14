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

~~Zero-jump curation diagnostic~~ → interpolated-closure binding
class → value-layer eviction migration → states inversion →
conversion-distribution migration (BL §61) → curation
surfaces → flashlight (`docs/cell-01-design-draft.md`).

Open curation decision: which equations get
`contreq_zero_jump` (candidate: `E_ceqzn_sharp_p4` only, or the
smooth children as the deployed forms).
