# Data layer — status

Implementation status of the §23 data layer (design-principles.md):
where numbers live before they reach a model.  Living document —
realigned to rulings through 2026-12-10 (reference UI landed the
same day).

## Concept

Subject-scoped **data artefacts** — ordinary named graphs, frozen,
versioned, pinned like everything else (R-DATA-2) — curate measured,
fitted, estimated and computed values.  Instantiation never reads
them implicitly: the explicit resolve gesture copies values into
instantiation-side cells as reference + snapshot (R-DATA-11, see
`docs/value-cells.md` for that channel's contract).

## The artefact schema (R-DATA-20, ruled 2026-12-10)

- **Strictly single-subject.**  `promo:subjectKey` on the artefact's
  graph IRI carries the exact species or mixture key literal
  (R-DATA-9 derivation — pipe-joined state-iri + identity keys for
  mixtures, CAS/InChI/ProMo-IRI for species).  One artefact, one
  subject; compendium sources split per subject at import.  Joins
  are exact-match, never subsumption.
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
- **Provenance** attaches per record through the existing
  `/api/provenance/links` channel — `usesDataSource` pin enforcement
  (R-DATA-5) unchanged; the data service adds nothing
  provenance-shaped.

## Endpoints — `/api/data`

| endpoint | gesture |
|----------|---------|
| `GET/PUT /subject` | read/stamp the artefact's `promo:subjectKey` |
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
resolve gesture names).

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

## Implementation state

- Backend service `backend/data/service.py` with regression coverage
  in `backend/data/test_service.py` — including the end-to-end loop
  author → freeze → resolve.
- Vocabulary `promo:subjectKey` / `promo:DataQuantity` self-declaring
  through `declare_vocabulary`.
- Authoring is **API/script-driven only** — no curation UI exists.
  Import adapters (`author_*.py` precedent) are the expected volume
  channel; quantity IRIs are adapter-chosen names inside the
  artefact's IRI space.
- Interpolation-method taxonomy holds only `interp_multilinear`
  (C0) — new methods enter through ontology edits as consumers
  arrive (R-DATA-16).

## Open

- **Auto-instantiation matching semantics**: whether
  `feedsVariable` is necessary evidence or merely strong evidence
  (alongside dimension/species/label signals) is item-3 design
  space — the vocabulary is settled (R-DATA-21), the matching
  algorithm is not.
- **Table-axis identity** — axis IRIs pass through mechanically
  for now; whether axes should carry the same feedsVariable-style
  identity hints is part of the same future discussion.
