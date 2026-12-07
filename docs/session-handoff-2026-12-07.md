# Session handoff — 2026-12-07

**The day the piecewise construct went from ruling to machine in one
session.**  Morning/midday: the design dialogue ruled the
piecewise-expression construct (BL §62, `29993aa`).  Evening: the
ruled semantics was implemented end-to-end — parser, checker,
canonical persistence, differentiation, codegen in all dialects,
editor surface, regression tests — committed as `d734d1d` and
pushed.  Working tree clean; store clean throughout (no store
mutations either session).  Backend 687 tests pass (663 + 24 new),
frontend 12 pass.

## The ruling (morning, `29993aa`)

Recorded in full in BL §62, principles §25, rules R-EQ-18/19.  The
heart of it — the user's dividing rule:

> What changes with regime is **data**; what changes mechanism is
> **physics**.

Regime-indexed empirical closures (piecewise makes them evaluable)
are data; mechanism switching is never spelled as a piecewise patch
— it is now its own open design question (complementarity/event
territory, first consumer the zincate end-of-life knee).  The rule
applies to the *representation*, not the phenomenon — the same
effect may be interpolated (data) or modelled explicitly (physics),
a conscious curation choice.  The `Rp<0` precipitation clip left the
construct's scope by this rule.

The decisions: binary sign-keyed `piecewise(cond, below, above)`
(n-ary by nesting; clamp/clip spellings forbidden as hiding kinks);
no comparison operators, no boolean domain — thresholds are ordinary
fitted coefficients (R-EQ-1 intact); branch-wise differentiation,
breakpoint jump contributes no term; conserved-quantity content
**must** be continuous at branch boundaries (jump = invisible
inventory creation; transport coefficients exempt); eager sign-mask
evaluation — both branches evaluate fully, so branches must be
mathematically evaluable over the whole domain (validity is
empirical, not mathematical).  Spatial piecewise-ness (finite-volume
meshing) is topology, a different matter entirely.

## The implementation (evening, `d734d1d`)

Everything the ruling spelled, end-to-end:

- **Language core** — `piecewise` keyword; `Piecewise` syntax node;
  parser production; unparse; canonical `promolg:Piecewise` with a
  3-expression signature.  RDF persistence needed zero work —
  `canonical_rdf` is signature-table generic; `evaluate.py` is
  structure-generic; `service.node_to_dict` serialises dataclass
  fields generically.  The architecture absorbed the construct the
  way it was designed to.
- **Checker** — branches conform in units and index structure;
  non-scalar operands share one index *set* with scalar broadcast
  (the `Add` pattern); result order follows the first non-scalar
  operand.  **Condition units are unconstrained** — the sign of a
  quantity is invariant under positive unit scaling.  Incidence
  unions all three operands.
- **Differentiation** — branch-wise; the condition passes through
  verbatim even when it contains the differentiation variable.
  One honest-refusal semantic worth knowing: a Kronecker delta
  inside a piecewise *within an index reduction* refuses
  (nonlinear-position error) — the mixed branch-sum
  `Σᵢ piecewise(cᵢ, δᵢₖhᵢ, rᵢ)` is inexpressible in the collapse
  algebra, so piecewise is deliberately not in `_delta_covering`'s
  transparent list.  Bare piecewise correlations outside reductions
  — the actual use case — resolve fine.  The max/min refusal now
  points at the piecewise spelling.
- **Codegen** — eager sign-mask per dialect: python
  `np.where((cond) >= 0, above, below)` (zero selects the *above*
  branch — verified numerically), julia broadcast `ifelse`, latex
  `cases`.  Matlab needed a runtime helper: `promo_piecewise` is
  emitted at file end when the scan hits (the `_mdv_value`
  precedent) — masked arithmetic `bv + (av−bv)·(c≥0)` exact under
  the totality discipline, rewrapped with the first non-scalar
  operand's labels.  MultiDimVar overloads no comparisons, so a
  helper was the honest route; note bare `max(a,b)` matlab emission
  was already unexercised/broken there (pre-existing, not today's).
- **Editor** — palette button, operator-reference entry, KaTeX
  `cases` preview, syntax-diagram production, AST types/serialise
  cases; migration walkers made total over the new node; dist
  rebuilt.
- **Syntax PDF regenerated** — and the regeneration is now
  *scripted*: `scripts/regen_syntax_pdf.mjs` (previously a manual
  pipeline; rules duplicated from `SyntaxDiagram.tsx`, edit both on
  grammar changes).

## Validation

- `backend/equation/test_piecewise.py` — 24 regression tests:
  parse/nesting/unparse roundtrip, unit and index conformance
  errors, scalar broadcast, condition-unit freedom, incidence,
  canonical signature + source-stable roundtrip, branch-wise
  differentiation incl. verbatim-condition and zero-collapse, the
  delta-in-reduction refusal, per-dialect emission strings, and
  *numeric execution* of the emitted numpy form (elementwise
  selection, zero → above, scalar broadcast).
- Full backend suite: **687 passed**.  Frontend: 12 passed, dist
  rebuilt.

## Tripwires learned

- **Snap chromium confinement**: can't read `/tmp` *and* can't read
  dotfiles in `$HOME` — the PDF scratch html must be a non-hidden
  file under HOME.  (Same snap family as the julia/octave `/tmp`
  tripwire.)
- Test-fixture design: when probing checker conformance errors,
  build the operand mismatch so the *target* error fires first —
  `piecewise` branch operands that differ in both units and indices
  raise `UnitError` inside the branches before the piecewise index
  check ever runs.

## Remaining piecewise work (lives in other machinery)

- The conserved-quantity **zero-jump curation diagnostic** — belongs
  to the data-curation machinery, not the expression language.
- Masked evaluation (avoiding the dead-branch evaluation cost) —
  deferred implementation refinement.

## Pickup queue (unchanged, piecewise done)

1. **Podlaha Table IV electrolyte curation** — the first piecewise
   consumer, now unblocked.
2. Constants migration (`promo:value` eviction per amended R-EQ-1)
   → data-layer machinery → mixture-key derivability verification.
3. Entity-foundation machinery (states inversion: integrator slots
   keyed on inventories n/Z/U, not rates).
4. Conversion-distribution migration (`distribute.py` per BL §61).
5. Closure artefact lines → curation surfaces → flashlight per
   `docs/cell-01-design-draft.md`.
