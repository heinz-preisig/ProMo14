# Data layer — status

Implementation status of the §23 data layer (design-principles.md):
where numbers live before they reach a model.  Living document —
realigned to rulings through 2026-12-29 (unit-baked closure
conversion spelling, R-DATA-26).

## Concept

Subject-scoped **data artefacts** — ordinary named graphs, frozen,
versioned, pinned like everything else (R-DATA-2) — curate measured,
fitted, estimated and computed values.  Instantiation never reads
them implicitly: the explicit resolve gesture copies values into
instantiation-side cells as reference + snapshot (R-DATA-11, see
`docs/value-cells.md` for that channel's contract).

## The artefact schema (R-DATA-20, ruled 2026-12-10)

- **Strictly single-subject** — when species-subject at all.
  `promo:subjectKey` on the artefact's graph IRI carries the exact
  species or mixture key literal (R-DATA-9 derivation — pipe-joined
  state-iri + identity keys for mixtures, CAS/InChI/ProMo-IRI for
  species).  One artefact, one subject; compendium sources split
  per subject at import.  Joins are exact-match, never
  subsumption.  Amended 2026-12-11: species-independent artefacts
  — empirical-model coefficient sets, environment constants —
  carry no `subjectKey` at all; absence IS the species-independence
  declaration, never a missing-curation default.
  Amended 2026-12-22 with subject classes — the class types the
  *subject*, never the quantities, and the fork is exhaustive:
  (a) **species/mixture subjects**, registry-keyed per R-DATA-9 —
  intrinsic material data that transfers to any system built
  with the same chemistry (molar volumes, equilibrium
  polynomials, conductivity correlations); (b) **system/device
  subjects**, keyed by a designator literal exact-match
  (e.g. `duracell-aa-podlaha1994`, no derivation machinery) —
  the artefact IS a system characterisation and legitimately
  carries geometry, as-built state and the as-characterised
  effective kinetic parameters together, because the published
  set is one coherent measurement act on one manufactured
  artefact; (c) **subject-free** as ruled 2026-12-11.  Placement
  test: a number that transfers intrinsically goes species-keyed;
  one that transfers only by re-characterisation belongs to the
  system artefact.  See the figure in design-principles.md §23.
- **`promo:DataQuantity` records** — local quantity nodes in the
  artefact's own IRI space (`{data}#molarMass`), carrying
  `rdfs:label` browsing metadata and `promo:unitVector`
  verification metadata (the 8-exponent SI dimension vector, same
  convention as variables — the import transformation's
  machine-checkable target).  Never references to var/expr
  variables: imported data precedes modelling; the match to model
  variables is the curator's selection act at resolve time.  The
  resolve gesture refuses positive dimension mismatches when both
  sides declare vectors.
- **`promo:feedsVariable` matching hints** (R-DATA-21) — optional,
  multi-valued references to the library/ontology variables the
  record can feed.  Pin-required: each reference must resolve to a
  `promo:Variable` in the artefact's resolution scope, enforced at
  write time with the pin named as remediation.
- **Scalars and coordinate tables** hang off the record through the
  ordinary value-cell machinery (`docs/value-cells.md` — same
  coordinate-key convention, scalar = the single empty key `""`).
- **Tabulated measurements** reuse the ruled TableSurface shape
  (R-DATA-15/16): axes name in-artefact quantity nodes, values are
  flat row-major JSON, the interpolation method is an ontology-seeded
  instance — enforced at authoring time.
- **`promo:coefficientsFor` backlinks** (R-DATA-23, ruled
  2026-12-11) — a coefficient-set artefact stamps the closure
  artefact its records are the fitted coefficient set of, as a
  single-valued resource reference on the graph IRI.  Fitted
  coefficients belong to exactly one empirical model form — never
  to the physical property, never shared across closure families.
  Distinct from the `usesClosure` pin: the pin is scope plumbing
  (feedsVariable validation can see closure variables), the
  declaration is meaning.  The target must be an existing artefact
  line, enforced at write time.
- **Provenance** attaches per record through the existing
  `/api/provenance/links` channel — `usesDataSource` pin enforcement
  (R-DATA-5) unchanged; the data service adds nothing
  provenance-shaped.

## Endpoints — `/api/data`

| endpoint | gesture |
|----------|---------|
| `GET/PUT /subject` | read/stamp the artefact's `promo:subjectKey` |
| `GET/PUT /coefficients-for` | read/stamp the artefact's `promo:coefficientsFor` backlink (R-DATA-23) |
| `GET/PUT /unit-conventions` | read/replace the artefact's `promo:inputUnitConvention` declarations (R-DATA-26); entries must be unit-composition instances in ontology artefacts visible through the artefact's resolution scope, including ontology forks |
| `GET /quantities` | list quantity records with values/tables — the selection surface |
| `PUT /quantity` | upsert a record (type + label); IRI must be in-artefact |
| `DELETE /quantity` | remove a record — cells, table, provenance links cascade |
| `PUT /quantity/values` | replace a record's value-cell table |
| `PUT /quantity/table` | replace a record's table surface — method must be ontology-seeded in scope |

Companion surfaces: `POST /api/instantiate/values/resolve` (adoption
into instantiation cells, pin-disciplined and atomic — 2026-12-10),
`GET /api/instantiate/values/stale` (advisory staleness scan — rows
carry the coordinate `key`, re-resolution's only input),
`GET/PUT /api/instantiate/values` (reference-aware: per-key cell
IRI, source reference and resolved version ride along in `cells`;
`GET /api/data/quantities` exposes the source cell IRIs per key the
resolve gesture names),
`GET /api/instantiate/candidates` (evidence-carried fill candidates
per editable variable and cell — read-only, matching never writes),
`POST /api/instantiate/values/autofill` (the fill-obvious gesture —
explicit, empty cells only, audit-trail response).

**Provenance under direct curation** (ruled 2026-12-10): a
value-table PUT that restates a cell's value unchanged preserves
its resolution stamps — cell IRIs are deterministic, so the rewrite
lands on the same cell and an innocent save never erodes the
resolution record.  A changed value drops the stamps: hand-curation
is the deliberate end of provenance.

## The resolve UI (instantiation app, 2026-12-10)

The instantiation app's values card carries the resolution surface:

- **Provenance display** — resolved cells show a version badge
  (`⇄ v1`, or `draft` for draft-adopted); unreferenced cells are
  direct local curation and show nothing.
- **Staleness** — the scan flips the badge red
  (`stale v1→v2`); the per-variable **re-resolve** button is the
  explicit update gesture, re-resolving all of the variable's stale
  cells against the CURRENT frozen version of each source line, one
  atomic batch per source.
- **The resolve picker** — version-aware: frozen versions of each
  pinned data line latest-first, the live draft last (frozen is the
  reproducible default, the draft the early-curation loop).
  Quantity records rank `feedsVariable` matches first (R-DATA-21's
  evidential reading).  Rows adopt selectively and **keys adopt
  verbatim** — a coordinate key is meaningful identity when axes
  agree (species rows keyed by component IRI), and the record
  schema stores no axis semantics that could verify a mapping.
  Multi-position keys therefore carry a visible caution: positions
  must agree by curation, not by check.

## Fill assistance (ruled R-DATA-22, 2026-12-10)

Matching semantics — the question left open below — is now ruled:
evidence vectors, never weighted scores.  The pure algebra lives in
`backend/instantiate/match.py` (unit-tested without a store); the
service layer only extracts plain structures.

- **Evidence channels** — species exact/unverified/na through the
  R-DATA-9 `subjectKey` join (species keys and exact mixture keys,
  derived via `backend/species/keys.py`, never reimplemented);
  dimension compatible/unverified (positive mismatch excluded, same
  refusal as resolve); the `feedsVariable` hint; frozen-version
  preference.  Ranking is lexicographic; labels never rank.
- **Hard filters** — dimension mismatch; species-mismatched or
  mixture-scoped records on single-component cells (the multi-species
  noise filter); non-scalar source records (v1 — coordinate-keyed
  rows stay manual-picker content); multi-position target keys (a
  scalar cannot honestly fix several positions).
- **The obvious tier** — exact-species filter, then hint filter,
  then exactly one survivor with declared dimension compatibility.
  Unverifiable is not agreement: undeclared dimensions never
  auto-fill.  Scalar cells on species-carrying entities join mixture
  artefacts exactly when the entity type's nodes share one mixture
  key; species records survive there as transparently unverified —
  never excluded, since the variable may be species-free content.
- **The gesture** — `POST /values/autofill` adopts every empty
  cell's obvious candidate through the same `_resolve_batch` path
  as manual resolution (one atomic batch per variable per source).
  Filled cells are curation: skipped, counted, never overwritten.
  The response is the audit trail — adopted rows, skip count,
  per-batch failures.
- **Version surface** — each pinned line read at its latest frozen
  version when one exists, else the live draft.

The instantiation app's **fill-assistance card** (above the values
card) carries the coverage strip — per-variable covered/total plus
the obvious/review/no-candidate hole tiers — the fill-obvious
button with its audit display, and the review panel: every cell's
surviving proposals with evidence badges (species/dimension/hint/
frozen), each adoptable row-by-row through the ordinary resolve
channel.

## Implementation state

- Backend service `backend/data/service.py` with regression coverage
  in `backend/data/test_service.py` — including the end-to-end loop
  author → freeze → resolve and the coefficientsFor write gates
  (non-empty, existing-artefact target, single-valued replace).
- Vocabulary `promo:subjectKey` / `promo:DataQuantity` /
  `promo:coefficientsFor` self-declaring through
  `declare_vocabulary`.
- **Unit-convention verification machinery landed** (R-DATA-26,
  2026-12-29): the ontology floor seeds the `mol/cm3`, `g/cm3`
  and `S/cm` unit compositions as QUDT factor-unit references and
  joins the exact conversion constants to them through
  `promo:scaledUnit`; `GET/PUT /api/data/unit-conventions`
  replaces artefact declarations after validating that entries are
  unit-composition instances in ontology artefacts visible through
  the artefact's resolution scope (fork-aware, not core-ontology-
  only); and `GET /api/equation/consistency` passively reports
  undeclared conversion use, malformed conversion shape, and
  declared-but-unused compositions.  The check is structural and
  passive: a well-formed conversion equation is exactly one
  conversion constant — optionally inside `inv(...)` — multiplied
  by one other variable with `*`; forward and reverse spellings
  both pass because direction is curation intent.  It deliberately
  does not prove conversion direction or arithmetic correctness,
  and no binding-time or codegen-time conversion exists.
  Regression: `test_seed_unit_compositions`,
  `test_unit_conventions_roundtrip_replace_and_clear`,
  `test_unit_conventions_reject_non_composition`,
  `test_unit_conventions_require_visible_ontology`,
  `test_unit_conventions_undeclared_conversion_is_error`,
  `test_unit_conventions_conversion_shape_is_error`,
  `test_unit_conventions_declared_unused_is_advisory`,
  `test_unit_conventions_clean_silence`.
- **π joins the seeded universal constants** (2026-12-11):
  `const_pi` foundation-seeded beside zero/one/half — exact mathematics,
  not measurement, so it stays in the ontology under the ADR-008
  constant pattern rather than entering the data layer.  Empirical
  blending windows and geometric factors need it as a referenceable
  symbol (equations are symbolic-only).  Regression:
  `test_seed_pi_constant`.
- Authoring is **API/script-driven only** — no curation UI exists.
  Import adapters (`author_*.py` precedent) are the expected volume
  channel; quantity IRIs are adapter-chosen names inside the
  artefact's IRI space.
- Interpolation-method taxonomy holds only `interp_multilinear`
  (C0) — new methods enter through ontology edits as consumers
  arrive (R-DATA-16).
- **First species-keyed data artefact landed** (2026-12-18):
  `data-coolprop-methane` — subjectKey `aggstate_fluid|74-82-8`
  (methane CAS; `aggstate_fluid` seeded as root state the same day
  with this consumer, gas/liquid re-parented under it), 81 quantity
  records carrying the CoolProp methane EOS coefficients verbatim
  with `feedsVariable` pins and provenance, `coefficientsFor` →
  `closure-coolprop-methane` — the new closure line housing the EOS
  chain (89 variables, 8 form equations) moved out of the library,
  symbolic-only (`scripts/migrate_methane_eos.py`).  `R_me` migrates
  as fluid data — the gas constant the correlation was fitted with,
  deliberately not the universal R.  The same day the library's
  shadow constant layer (Boltz/Avo/R/const_F/const_e duplicates of
  the foundation SI-2019 seed) was dissolved
  (`scripts/dissolve_library_constants.py`): library pre-bound values
  reduce to `g` alone, the taxonomy's measured authored content.
- **Closure consumption machinery landed** (R-DATA-24, ruled
  2026-12-11): symbolic closures contribute form equations as
  *foreign alternatives on canonical variables* — sparse anchors
  (type + `hasEquation` only) in the closure graph, equation
  triples on closure turf, home graphs untouched.  Read side:
  `_load_variables` merges cross-graph alternatives with
  home-preference metadata (the home copy owns label/units/
  classifications regardless of scope load order; regression
  `backend/ontology/test_closure_alternatives.py`).  Write side:
  `POST /api/equation/alternatives` validates pin visibility and
  rhs checkability in the closure's own scope, refuses home-graph
  targets, replaces per internal id (regression
  `backend/equation/test_alternatives.py`).  First content:
  `closure-cp-constant` hosts `Cp := c0` on `library#V_48`, its
  coefficient `c0` valueless and specimen-fed — coefficient
  feeding through fill assistance is machinery-complete but
  awaits a real consuming model for its end-to-end test.
- **First piecewise closure landed** (2026-12-22):
  `closure-ocp-zhang` — the Zhang & Cheh Part VIII modified OCP
  correlation (Eq 8), the suite's first real consumer of the
  piecewise construct (R-EQ-18/19).  Ruled in dialogue: both
  branches share one functional form, so the regime indexing is
  spelled *per coefficient* — `kX := piecewise(fp - f, kXhi,
  kXlo)` chain equations feeding a single uniform form equation,
  never piecewise around duplicated forms.  The sign-keyed zero
  convention round-trips Zhang's "f ≤ 0.5 first set" boundary
  exactly (cond = fp − f is zero at the branch point, selecting
  the lo set in the above slot).  The electron-count 2 in 2RT/F
  is `universe!two` — stoichiometric small integers are exact
  mathematics, seeded as floor numerals the same day (regression
  `test_seed_numeral_constants`).  17 variables + 5 equations,
  symbolic-only; the 10 fitted coefficients live in
  `data-ocp-zhang` (subject-free, `coefficientsFor` the closure)
  with provenance to `source-zhang-1999-part8#eq8`.  Numeric
  verification against the paper's sanity points at 298 K passes
  at all four documented DODs (1.548/1.349/0.942/0.809 V).
  Authored by `scripts/author_zhang_ocp.py`.
- **Species scheme seeded + first mixture-keyed artefact**
  (2026-12-23): `species` artefact registers the AA-cell
  electrolyte species — water, KOH, hydroxide ion, zincate ion
  (ruled in dialogue: ions are species) and dipotassium zincate
  in the salt convention the literature writes concentrations
  in.  Registry keys verified against PubChem/EPA.  The aqueous
  electrolyte allocation derives the mixture key through
  `backend/species/keys.py`.  `closure-ceqzn-kriegsmann` carries
  the revised zincate-equilibrium polynomial (Eq 4, Horner form)
  — symbolic, input c2/output ceqzn; `data-ceqzn-kriegsmann` is
  the first mixture-keyed coefficient artefact, and
  `data-podlaha-tableIV` was re-keyed to the same mixture
  subject in the same pass — unifying the pattern that
  species-specific fitted coefficients carry the key and only
  species-agnostic sets are keyless.  Numeric verification
  passes (6.94e-4 mol/cm3 at c2 = 0.007, monotone across the
  operating range).  Authored by
  `scripts/author_electrolyte_species.py` +
  `scripts/author_kriegsmann_ceqzn.py`.
- **First system/device-subject artefact** (2026-12-23):
  `data-aa-podlaha1994` (subject key `duracell-aa-podlaha1994`)
  curates the Podlaha 1994 Table I+II characterisation — geometry,
  as-built state, and as-characterised effective kinetic/transport
  parameters in one artefact, 37 records, cgs converted to coherent
  SI at transcription (R-DATA-4, ruled 2026-12-23).  The placement
  test split the intrinsics off: pure-species molar volumes and
  rho_MnO2 went species-keyed (Zn, ZnO, MnO2, MnOOH, water — species
  registered CAS-primary in the same pass) and the partial molar
  volumes of KOH/K2Zn(OH)4 mixture-keyed into
  `data-koh-zincate-electrolyte`.  Excluded: K_eq (retired with the
  old zincate Eq (3) — the Kriegsmann revision supersedes it),
  n = 236 (sensitivity bookkeeping, not data), E0 (already the
  Zhang OCP closure coefficient).  tableI/tableII SourceLocations
  minted for provenance granularity.  Authored by
  `scripts/author_podlaha_system.py`; conversion arithmetic is
  tabulated in the script next to the printed values, spot-checked
  against the live store.

## Open

- **Table-axis identity** — axis IRIs pass through mechanically
  for now; whether axes should carry the same feedsVariable-style
  identity hints is future design space.  Non-scalar source records
  and multi-position target keys are v1 exclusions from candidate
  matching (R-DATA-22) for the same reason — the record schema
  stores no axis semantics that could verify a mapping.
- **The pure-substance overlap** — a mixture of exactly one species
  is physically identical to the species, but the keys differ by
  construction (mixture keys carry the aggregation-state IRI).
  Matching currently treats them as distinct subjects; any
  conversion is modelling, not key manipulation.
- **Unit-baked closure inputs** — **ruled 2026-12-29
  (R-DATA-26)**: the conversion is spelled in ordinary algebra —
  one scaled-input variable per converted argument, defined by an
  exact conversion equation referencing the canonical variable,
  feeding the literature-verbatim form; conversion factors are
  exact mathematics seeded once as foundation constants; no
  binding-time or codegen-time conversion anywhere.  The closure
  artefact declares its input-unit convention as metadata and
  curation machinery *validates* the spelled conversions against
  it — verification, never performance.  The seed, metadata
  endpoint and validation machinery are implemented; the Podlaha
  line itself migrated the same evening — the four canonical
  input/output quantities (`cOH`, `cZn`, `ceqZn`, `kappa`) live in
  the library as per-node `[N]` variables (Option B: separate
  species quantities, no species axis) and the seven closure-local
  scaled quantities (`*_cm3`/`*_gcm3`/`*_Scm`) are likewise `[N]`,
  defined by `* conv_mol_cm3`-shape conversion equations; the
  verbatim outputs reach canonical SI through `inv(conv_*)`
  (E_142/E_143/E_144).  Regression guard:
  `backend/data/test_podlaha_rdata26.py`.
- **Empirical-form templates and fit ingestion** — *ruled deferred
  to the identification domain 2026-12-18 (user): identification
  produces coefficient sets, the data layer houses them — one
  artefact shape regardless of who ran the fit; provenance carries
  the production story.*  The preserved design space
  from the 2026-12-12 discussion: algebraic form templates are
  quantity-agnostic (`polynomial-in-T` instantiates for cp,
  viscosity, density alike — the closure line is the
  instantiation, the template the algebraic object); coefficient
  units are mechanically derivable from template + lhs units
  (`units(cn) = units(lhs)·units(arg)⁻ⁿ`), so a template library
  would emit coefficient banks with correct units and catch
  fitters' unit errors at ingestion; the library should mirror
  what databases ship (Shomate, NASA-7/9, DIPPR numbered forms);
  degree is part of form identity under R-DATA-23 form-exactness;
  the ingestion keystone is a fit-record channel meeting the
  experimentalist in their habitat (a JSON/YAML record — form id,
  coefficients, units, validity range, provenance — consumed in
  one gesture); templates are the natural home for declared
  input-unit conventions, which would frame the unit-baked
  binding problem above; uncertainty/covariance capture has no
  schema anywhere yet.  None of this blocks the consumption
  machinery — closure authoring by script continues meanwhile.
