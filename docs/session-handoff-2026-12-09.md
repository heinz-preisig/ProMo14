# Session handoff — 2026-12-09 evening

**A full implementation day: closure machinery in the morning, then
constants migration, then the first data-layer increments.**  Seven
commits, all pushed; 699 backend tests green; working tree clean.
Safe to pull on the other machine (`git pull`, no wipe-restart —
`data/*.trig` is tracked sync state and was saved through the API).

## Commits (oldest first)

- `713a7e9` usesClosure pin + Closure artefact type (R-DATA-17)
- `7cec309` Podlaha Table IV transcription — first closure-line content
- `2723c8c` handoff update (morning)
- `ca18427` interpolated-closure binding class — numeric-table surfaces
  (R-DATA-15/16; morning work, recorded in the 2026-12-08 handoff
  update)
- `ef1970e` SI-2019 exact constants seed floor + constants migration
  (R-DATA-10)
- `ae882ea` Data artefact type + usesData pin (R-DATA-2/11)
- `69b5544` reference+snapshot value channel (R-DATA-11)
- `b0f4af2` staleness diagnostic in /model report (R-DATA-11)

## Constants migration — done (`ef1970e`)

`_seed_exact_constants` in `backend/core/seed.py`: foundation
`const_e`/`const_Avo`/`const_Boltz` exact SI-2019 literals citing
BIPM; derived `const_F`/`R` **value-free** — an initialise-class
derivation equation is the content, the write-path units check the
exactness proof (both verified: F in C/mol, R in J/(mol·K), compile-
checked units match declarations exactly).  Labels carry the legacy
curation names (`Avo`/`Boltz`/`R`/`const_F`) so expression spelling
is continuous across the library eviction.

Two findings worth remembering:

- **Citation fix.**  The crashed-session implementation cited
  "R-DATA-20", which does not exist — the ruling is **R-DATA-10**
  (exact constants in the ontology citing the defining authority).
  User confirmed 2026-12-09 no new rule was ruled; citations
  corrected, no rules.md change needed.
- **Seed floors must be written in canonical steady-state form** —
  label-spelled rhs (exactly as `_migrate_canonical_rhs` re-renders),
  sorted incidence lists, no semantic equation internalIDs (numeric
  `E_N` ids are dataset-wide documentation numbers minted once by
  `_migrate_equation_ids`).  Otherwise re-seed fights the load
  migrations and `apply_seed_floor` is never idempotent.  This was a
  real bug, found by `test_actuation_floor_idempotent` and fixed
  upstream.

Also in the commit: `migrate_products` scalar-operand ruling —
a scalar operand makes a legacy product a vacuous contraction ≡
index-preserving (no `MigrationAnomaly`); disjoint non-empty index
sets still raise.  Regression tests per R-PROC-1 throughout.

## Data-layer machinery — first increments (`ae882ea`, `69b5544`, `b0f4af2`)

The §23/R-DATA-11 design, first implementation:

1. **`Data` artefact type + `usesData` pin.**  Subject-scoped data
   artefacts — ordinary named graphs, frozen, versioned, pinned.
   `usesData` is NOT a resolution pin (data artefacts carry values,
   never var/expr content — the `usesDataSource` pattern, unlike
   `usesClosure`).  Wired through create/fork/catalogue/delete-guard/
   declare_vocabulary.
2. **Reference+snapshot value channel.**  `store.resolve_value_cell`
   copies a curated data-layer value into the instantiation-side
   cell (the snapshot = reproducibility); `promo:valueReference`
   back to the source cell (selection/provenance/upgrade paths);
   `promo:resolvedVersion` stamps the source version.  Valueless
   holes raise — a reference to a hole is a curation error, never a
   snapshot.  Store-layer only, script-driven (TableSurface
   precedent) — **no API endpoints yet**.
3. **Staleness diagnostic in /model.**  `stale-value-reference`
   problems surface in the shared assembly — advisory only, never
   silently updated; corrections propagate through explicit
   re-resolve.  Problem kind catalogued per R-PROC-3.

**Key machinery fact:** `freeze_version` copies triples verbatim —
value-cell IRIs are SHARED between draft and frozen versions of a
line, so graph-level lookup cannot distinguish them.  The staleness
comparison is therefore line-level: resolved-version against the
latest frozen version of the source artefact line.  Draft-resolved
cells never go stale (draft drift is authoring, not versioning).

## Mixture-key derivability — verification done, answer negative

Open question 2 of `parameter-data-design-draft.md`: species schemes
carry only `Component(iri,label)`, `Allocation(iri,label,members)`,
`Reaction(reactants,products)` — **no external registry keys
(CAS/InChI), no state-of-aggregation on allocations**.  Per the
draft: "this design is what forces it to become so".  Next session's
first task is the vocabulary extension; two design decisions have
ruling flavour and were deliberately NOT rushed:

- the **aggregation-state seed set** (ontology-seeded instances per
  the R-DATA-6 pattern — but which states?)
- the **key-predicate choice** for external registry identifiers
  (CAS vs InChI — one predicate or typed keys? cf. the deferred
  "external-IRI links" question)

Canonical ordering semantics for component-set keys (open question
3) is still unexamined.

## Tomorrow's start — in order

1. Mixture-key derivability: propose the aggregation-state seed set
   + registry-key predicate design to the user for ruling, then
   implement vocabulary + canonical component-set keys.
2. Data-layer gaps, as time allows: value-authoring + resolve-gesture
   API endpoints; instantiation-app reference UI; auto-instantiation
   rework drawing from the data layer; `promo:value` eviction beyond
   constants; applicability-domain metadata vocabulary for closures.
3. Then the standing queue: entity-foundation states inversion →
   conversion-distribution migration → flashlight per
   `cell-01-design-draft.md`.

## State pointers

- 699 backend tests green; working tree clean; all pushed through
  `b0f4af2`.
- Normative layer current: `rules.md` through R-DATA-19 (no new
  rules today — everything implemented existing rulings);
  `design-principles.md` through §26.
- Memory database entry current through `b0f4af2`.
