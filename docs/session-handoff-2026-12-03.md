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

## Late addition — CoolProp import adapter BUILT (commits 6173a4c, 4b72be2)

The §20 database interface exists.  `scripts/import_coolprop.py`
materialised the methane Helmholtz EOS as library content (V_171..V_346):
78 coefficient constants + reducing-state constants + the
ntot/tau/rho/delta/alpha0/alphar/alpha/A chain, all through the API.
`scripts/verify_coolprop_import.py` VERIFIED: alpha machine-exact
(7e-16), mu = ParDiff(A,n) vs finite differences 3e-9, mu vs EOS-native
Gibbs 2e-6.  Design lessons recorded in the adapter docstring: EOS-fitted
R is fluid data not the universal constant; totalise first
(reduceSum n over S) for uniform [N] indexing; unsupported term types
(NonAnalytic — water/CO2, ideal Power/PlanckEinsteinGeneralized — air)
refuse honestly; provenance rides in doc strings until the R-DATA-3
ontology vocabulary lands.  Flashlight answer: CoolProp covers pure
fluids (air/water thermal side yes) but nothing electrochemical —
the battery core stays a curation workflow as §20 ruled.

## Late addition 2 — provenance vocabulary RULED + BUILT (commits 39a481e, a979ce1)

The afternoon session closed the R-DATA-3 follow-up.  Trigger: AA-cell
electrochemistry literature extraction (below) made the recurring
need obvious — provenance was riding in doc strings.

**Ruled (docs/provenance-proposal.md, rules R-DATA-5..8, rationale
design-principles §20):**  three layers of ordinary graph content —
`promo:DataSource` artefacts (one per publication/database snapshot/
*experimental record*), `promo:SourceLocation` (locator string, no
subclasses, extractionFidelity as queryable honesty), and uniform
`promo:provenance` links on variables/equations/networks/value cells
(network-level default, per-record override).  Data sources join the
pin discipline (`promo:usesDataSource`, R-DATA-5).  Query axes
(sourceType/extractionFidelity/fitQuality) are ontology-seeded
instances, extensible only via ontology edits (R-DATA-6) — friction
is a feature for shared query axes.

**Built:** DataSource artefact type; pin machinery mirroring
usesSpecies (creation kwarg, fork, /pins endpoint, delete-guard;
resource pin — correctly out of resolution_scope); vocabulary
self-declares with VOCAB_DOCS; seed floor 2026-12-03 carries the
15 axis instances; upstream bug fixed (type marker
lower().capitalize() mangled camelCase).  660 tests green incl. 2
regression tests; live store saved.

## Late addition 3 — AA-cell literature extraction (docs/aa-cell-data.md, docs/electrochem-references.md)

User downloaded three PDFs to `~/R-new/`; extracted with pdftotext:

- **Podlaha & Cheh 1994 (Part I)** — full parameter set captured:
  geometry (L 4.15, racc 0.09, ra 0.43, rs 0.45, rc 0.66 cm),
  Tables II–V (physical params, binary/ternary electrolyte
  correlations, heat transfer).  **Table II digits are OCR-garbled —
  every value flagged `[?]`, must verify against print before
  curation.**
- **Zhang & Cheh 1999 (Part IX)** — sensitivity rankings: L_eff and
  discharge current dominate CCP (60% relative sensitivity to L_eff);
  kinetics matter mostly transiently.  Curation priorities follow.
- **ChemElectroChem 2024** — image-only PDF, no OCR tools on this
  machine; only abstract-level values (i0 → 1e-4 A/cm², H+ → 1e-7
  cm²/s, high-uncertainty fits).
- Reference corrections: zincate-equilibrium PI is
  S0378775399002992; porosity DOI 10.1016/S0378-7753(98)00185-2;
  Northeastern thesis URL is neu:m044pd995 (open, has KOH polynomial
  property correlations); CET 2022 (10.3303/CET2294050) is an
  open-access restatement with region thicknesses.
- **Design gap surfaced:** Table IV correlations are piecewise in
  OH− concentration — the expression language has no piecewise/clip
  construct.  Needs a ruling before electrolyte-property curation.

## Open / next (updated)

- **Author first DataSource artefacts**: Podlaha-94 (+Table II/IV
  locations, OcrUnverified fidelity) — the first real use of the
  provenance machinery; then CoolProp DatabaseSnapshot backfill with
  network-level link on the methane chain.
- **`import_coolprop.py --source`** argument so adapters always
  attach provenance.
- **Verify Table II digits** against the printed PDF (pages 19–20)
  before any become library constants; then flip fidelity to
  Verified.
- **Piecewise/clip construct ruling** — blocks electrolyte-property
  curation (Table IV).
- ChemElectroChem 2024 Table S4 — read in browser, or install
  ocrmypdf/tesseract.
- Carried: R-EQ-15/16/17 implementation on first consumer, Legendre
  gaps, reaction-domain equations, SHACL, behaviour-linker UI,
  cross-artefact consistency review.
