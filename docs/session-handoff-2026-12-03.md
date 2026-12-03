# Session handoff — 2026-12-03

**The §19 differentiation machinery exists and is proven on a real
EOS; the same-index design question is ruled.**  The day ran:
Løvfall thesis read-out → symbolic differentiation built → SRK
Helmholtz surface verified against finite differences → the indexed
quadratic-form question analyzed to exhaustion and ruled (one
mechanism, both consumers: mixture EOS and the tensor layer).

Commits: `de97af6`/`64dd590`/`6877ea0` (differentiation machinery),
`0686dda` (R-EQ-12/13/14), `652bf46` (legendre-machinery.md),
`a4e920f` (SRK test), `947edfe` (eos-worked-example.md),
`031f945` (R-EQ-15/16/17 ruling).

## What was ruled

- **R-EQ-15/16/17 — same-element-space copies** (this session):
  repeated element spaces in one object (`k_ij`, Hessian `f_rr`,
  stress `σ_ij`) are indexed by *copies* — distinct index IRIs
  (`S`, `S'`, …) over the same element set, linked by an ontology
  same-element-space predicate.  `view(x, I, I')` is the only
  axis-moving construct; **there is no outer-product operator**.
  Kronecker deltas carry axis-copy identity; collapse binds the
  side matching the reduction's axis.  Positional tags rejected.
  This promotes the behaviour-linker §42 leaning (user-agreed
  2026-11-20, never ruled) — with one piece §42 missed: matrix-vector
  contraction needs `view`, because exact-IRI pairing never binds a
  base-axis vector to a copy axis, and implicit compatibility is
  intrinsically ambiguous.  Implementation deferred to the first
  consumer; regression tests land with it.

## The analysis that shaped the ruling

- **No naked outer product is ever needed in EOS construction.**
  The mixing quadratic form `ΣΣ n_i n_j √(a_i a_j)(1−k_ij)`
  factorizes exactly (`√(a_i a_j) = √a_i·√a_j`), so with
  `y = n·√a` it is a quadratic form in the matrix `(1−k)`:
  `y·((1−k)·y)` — two nested single-axis matrix-vector
  contractions.  Even non-factorizable combining rules (van der
  Waals one-fluid, Wong–Sandler) build pair constructions only
  inside contraction bodies.
- **The matrix type is unavoidable regardless** — `k_ij` is
  irreducibly pair-interaction *data* valued at instantiation.
  Copies answer storage/typing; `view` answers the algebra.
- **The forcing case is the Hessian, not the mixing rule** —
  the Legendre layer needs `f_rr` at second order
  (`g_σσ = −f_rr⁻¹`), intrinsically same-set.  ∂²A/∂n∂n is
  `[S,S']` by construction under the ruling.

## Built earlier in the day

- `backend/equation/differentiate.py` + `evaluate.py` — scalar-symbol
  chain rule with Kronecker collapse; substitution with cycle guard;
  honest refusals (max/min, integrals, roots, index products).
  Rules R-EQ-12/13/14.
- `backend/equation/test_srk.py` — the two-part Helmholtz surface
  for CH₄–H₂S (Løvfall Appendix B), authored as parsed source with
  real SI units.  `mu = ParDiff(A, n)` through the full pipeline
  matches finite differences for both species.  658 tests green.
- `docs/legendre-machinery.md` — the thesis read-out: Appendix A
  inverse-Hessian scheme, what to copy (CSE/memoize, δ as algebraic
  object), what we already do better (SolveRoot first-class —
  `A·x′ = b′ − A′·x` keeps the matrix unchanged; no literal inverse
  needed).

## Open / next

- Implement R-EQ-15/16/17 when the first consumer arrives (mixture
  EOS beyond binaries, or the Legendre Hessian layer): parser/checker
  for `view`, axis-keyed `KroneckerDelta`, ontology same-element-space
  predicate + copies.  Value cells already key coordinates
  positionally — storage needs nothing.
- Legendre-layer gaps (docs/legendre-machinery.md): r/t partition
  metadata (ontology content), implicit differentiation of
  SolveRoot, CSE/memoization in differentiate/evaluate, deeper
  simplification, re-transformation hard guard.
- EOS authoring warnings: never bake symmetry into the surface
  (Løvfall §7.6); residual must vanish at infinite volume.
- Carried from before: reaction-domain equations, SHACL at publish
  boundary, behaviour-linker UI, multi-pin usesSpecies, cross-artefact
  consistency review when all apps are operational.
