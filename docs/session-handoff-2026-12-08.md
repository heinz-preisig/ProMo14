# Session handoff — 2026-12-08 morning

**A design-dialogue morning: no code, no store mutations — the closure
architecture was ruled end-to-end.**  Two commits, both pushed:
`d49920f` (epistemic separation, §26, R-DATA-15..17) and `236591b`
(smooth-curation obligation, R-DATA-18/19).  Working tree clean; safe
to pull on the other machine (`git pull`, no wipe-restart — no store
state involved at all).

## What was ruled

The thread started from "Podlaha Table IV is data" and ended as a
general architecture law.  Everything is in `design-principles.md`
**§26** and `rules.md` R-DATA-15..19 — read those for the content.
The short version:

- **Algebraic modelling and identification/data-approximation are
  separate activities** — the algebraic layer states relations, the
  approximation layer supplies numbers and fitted forms, and the two
  never share a representation.  The parser boundary is the
  enforcement.
- **Two closure classes**: symbolic-regime (piecewise-spelled, e.g.
  the Podlaha fits) vs numeric tables (opaque surfaces; interpolation
  is binding/codegen machinery; the parser is *never* extended for
  data interpolation).
- **Interpolation methods** are ontology-seeded instances carrying
  differentiability order + derivative semantics; per-table curation,
  case-dependent by design.
- **`promo:usesClosure`** is its own pin kind.
- **Deployed closures are curated smooth** — sigmoid-blend transitions
  in ordinary algebra, sharp piecewise transcription as provenance
  parent.  Derivatives of closure content are unavoidable (implicit-
  solver Jacobians; the electrolyte thermodynamic factor), which is
  what forced this.
- **No empirical closure may impose event detection on the runtime** —
  event machinery is reserved for genuine mechanism switching (the
  open zincate-knee/complementarity thread).
- Table IV's conductivity endpoint gaps are resolved *by* the
  smoothing curation; gap size informs blend width.

Løvfall re-read for the occasion: the thesis never treats tabulated
data at all; the Kedem/Griewank branch trap supports the continuity
discipline.

## Open, deferred with intent

- **Derivative estimation from noisy data** — modulation functions
  (dimension-agnostic in principle, unanalysed for property data),
  Savitzky–Golay, regularised splines, GP.  Case-dependent; first
  consumer drives.  Recorded in the principles gaps list.

## Tomorrow's start — implementation, in order

**UPDATE 2026-12-09: items 1–3 are DONE** (commits `713a7e9`,
`7cec309`; 688 backend tests green):

1. ~~Closure-line machinery~~ — `usesClosure` pin + `Closure` artefact
   type through vocab/store/catalogue/resolution/fork/delete-guard;
   it IS a resolution pin (unlike `usesDataSource`) because closure
   lines carry var/expr content.  Regression test in
   `test_graph_store.py`.
2. ~~Table IV transcription~~ — `scripts/transcribe_podlaha_tableIV.py`
   authored `closure-podlaha-tableIV` (38 variables, 5 equations, all
   with record-level provenance to `source-podlaha-1994#tableIV`):
   zincate solubility + conductivity as sharp piecewise parents and
   piecewise-free sigmoid-blend deployed forms, density polynomial.
   Idempotent; re-run is a no-op.
3. ~~Diagnostics~~ — `--check` gates zero-jump scan (literature facts:
   ceqZn jumps 73.75%/0.81% of scale, kappa 0–1.22%), deviation scan
   (max 0.4–0.62% rel), scale-relative tail-convergence invariant,
   monotonicity-turn comparison.  Symbolic rendering verified against
   the numeric mirror to 1e-15 through the real parser.

   Notable: the write-path units check caught a real transcription
   error on first authoring — the density intercept is 1 g/cm³ with
   density units, not dimensionless `one`.

   **Deferred, documented in-script**: activity-coefficient block
   (needs the species/index layer — exercises no new machinery);
   π minted closure-local pending a seed-floor decision; no
   curation-lineage predicate yet (smooth→sharp parentage is in doc
   strings only — candidate for a ruling).

4. Interpolated-closure binding class — DONE 2026-12-09 (numeric-table
   side of §26, R-DATA-15/16 first implementation). Ontology-seeded
   interpolation methods: `interpclass_method` +
   `interpclass_derivative_semantics` classes; `interp_multilinear`
   seeded C⁰ with `interpderiv_interpolant_exact`; floor revision
   2026-12-09. Storage channel: `promo:TableSurface` resource per
   variable — `tableAxes` (ordered axis signature: argument variable,
   units, sorted grid, JSON), `tableValues` (flat row-major),
   `interpolationMethod`; `set_table_surface`/`table_surface` on the
   store, replace semantics, length-validated. Binding: a tabled
   surface referenced in equations classifies role/binding `surface`
   in `builder` — never input, never data. Plan: surfaces render
   INLINE at each reference site as `promo_interp_multilinear`
   calls (no Renderer change — the names map carries the call);
   the grid ships in `model_data.json` under `tables` (language-
   neutral per §26). Python emitter: `_surftab` loader +
   `promo_interp_multilinear` runtime helper (corner weights, boundary
   slab extrapolation — bounds checking stays advisory); julia/matlab
   refuse honestly (`VarError`). New problem kinds catalogued:
   `surface-method-unsupported`, `surface-indexed-unsupported`,
   `surface-argument-unbound`. Regression:
   `test_interpolated_surface_end_to_end` (store → plan binding →
   emit → exec — bilinear z = x + 2y reproduced to 1e-12 at interior
   probes), seed + roundtrip tests in `test_graph_store.py`.
   691 backend tests green.

   **Spine limits, deferred**: scalar surfaces and scalar arguments
   only (indexed → vectorized interpolation, first consumer drives);
   julia/matlab targets; no table-authoring API endpoint yet — tables
   are written through the store layer (script-driven, like the
   transcription scripts); the transcription-to-table import path
   (CoolProp grids etc.) is open. NEXT: the standing queue —
   constants migration → data-layer machinery → mixture-key
   derivability → entity-foundation states inversion →
   conversion-distribution migration → flashlight per
   `cell-01-design-draft.md`.

## State pointers

- Repo clean, pushed through `236591b`; 687 backend / 12 frontend
  tests as of the piecewise landing (no code changes since).
- Normative layer current: `rules.md` R-DATA through 19;
  `design-principles.md` through §26; both realigned through
  2026-12-08.
- Memory database entry current through `236591b`.
