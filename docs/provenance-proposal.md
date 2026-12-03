# Provenance vocabulary — RULED 2026-12-03 (tier-C guidance)

Status: **ruled**.  Implements the deferred half of R-DATA-3 ("via
the ontology's provenance vocabulary") and closes the deferred
"external-IRI links on variables" item.  Rulings:

- **R-DATA-5**: models pin (`promo:usesDataSource`) every data source
  their provenance links reference — dependency-closure validation
  treats data sources like ontology/species pins.
- **R-DATA-6**: value sets (`promo:fitQuality`,
  `promo:extractionFidelity`, `promo:sourceType`) are ontology-seeded
  instances, extensible only through ontology edits — these are
  cross-artefact query axes, so their identity must be shared.
- **R-DATA-7**: `promo:SourceLocation` carries a `promo:locator`
  string, no Table/Figure subclasses — structure only where queries
  demand it.
- **R-DATA-8**: `promo:provenance` applies uniformly to variables,
  equations, networks AND value cells; `promo:DataSource` covers
  experimental records (`promo:ExperimentalRecord`) as well as
  literature — instantiation-time provenance included.
Motivation: published-data extraction is a recurring workflow
(CoolProp methane EOS today, Podlaha–Cheh AA cell parameters next,
electrolyte correlations after that).  Provenance currently rides in
doc strings — unqueryable, uncheckable, per-record verbose.

## Design shape

Three layers, all ordinary ontology/graph content — **no new
machinery** beyond vocabulary:

### 1. The data-source artefact — `promo:DataSource`

A named graph representing one external publication or database
snapshot.  Instance data, authored once per source:

```
<srcIRI>  a                        promo:DataSource
          promo:sourceCitation     "E. J. Podlaha, H. Y. Cheh,
                                    J. Electrochem. Soc. 141(1) 15 (1994)"
          promo:sourceDOI          "10.1149/1.2054677"        # or PI / URL
          promo:sourceType         promo:JournalArticle        # | DatabaseSnapshot | Thesis
          promo:sourceLicense      "publisher copyright — values extracted, text not reproduced"
          promo:retrievalDate      "2026-12-03"
```

Why an artefact (named graph) rather than instances in the ontology:
sources are *content*, not vocabulary — they evolve, accumulate, and
can be frozen/versioned/pinned like everything else (R-DATA-2).
One artefact line per source keeps the store flat and lets models
pin exactly the sources they draw from (`promo:usesDataSource` pin,
same shape as `promo:usesOntology`/`promo:usesSpecies` — though see
open question 2).

### 2. Location within a source — `promo:SourceLocation`

Tables, figures, pages, equations inside one source:

```
<srcIRI#tableII>  a                  promo:SourceLocation
                  promo:inSource     <srcIRI>
                  promo:locator      "Table II, p. 19"
                  promo:extractionFidelity  promo:OcrUnverified   # | Verified | ManualTranscription
```

`extractionFidelity` is the honest-refusal channel: today's Podlaha
Table II digits are OCR-garbled and must carry that flag until
verified against print.  This is *data*, not prose — a curator can
query "everything sourced from unverified extractions".

### 3. The link — `promo:provenance` + granularity

```
<variableIRI>   promo:provenance  <srcIRI#tableII>
<equationIRI>   promo:provenance  <srcIRI#tableIV>
```

- Attachable to **variables, equations, networks** — any authored
  record.
- **Granularity rule**: per-variable links for constants lifted from
  tables; a network-level link acts as the default for everything in
  the network, per-variable overrides.  (Resolves the verbosity
  concern — the methane EOS gets one network-level link, not 78.)
- Multiple links per record allowed (the 2024 re-fit vs the 1994
  original — both attach, and the *choice* between them is the
  artefact version's content, see R-DATA-2).

### 4. Fit/uncertainty qualification — `promo:fitQuality`

Optional, on the provenance *link* is impossible in plain RDFS
(no edge annotation) — so qualification goes on the source location
or the variable:

```
promo:fitQuality   promo:FittedHighUncertainty | promo:Fitted | promo:Measured | promo:Reviewed
```

Captures the ChemElectroChem-2024 "high-uncertainty fit" caveat and
Zhang-99's sensitivity verdicts as queryable data.  Values are
ontology instances, extensible without code change (R-ONT-x spirit).

## Consequences for existing content

- **CoolProp methane** (V_171..V_346): one `DataSource` record for
  the CoolProp fluid JSON (type `DatabaseSnapshot`, upstream version
  = CoolProp 8.1.0).  The first implementation uses record-level
  `provenance` links on the methane variables and equations: the
  shared library's `physical` network also contains unrelated records,
  so a network-level default would over-attribute them.  Network-level
  links remain the default only when every record in that network scope
  genuinely shares the source.  The doc strings stay — they carry human
  detail; the links carry the queryable structure.
- **AA cell curation**: three `DataSource` records (Podlaha-94,
  Zhang-99, ChemElectroChem-2024), `SourceLocation` per table,
  `OcrUnverified` fidelity until print-checked.
- **import adapters** (`import_coolprop.py` et al.): gain a
  `--source <srcIRI>` argument; authoring a record without
  provenance stays *allowed* (hand-authored science has no upstream
  source) but adapters always pass one.  This is a convention, not
  write-path enforcement — enforcement would violate the
  extend-the-ontology-not-the-code rule at this stage.

## What this deliberately does NOT do

- **No edge annotation / reification machinery** — plain triples
  only, RDFS-compatible (user rule: no OWL).
- **No runtime resolution** — DOIs are strings, never fetched
  (R-DATA-1: nothing fetches at runtime).
- **No copyright problem** — we store citations, locators, and
  extracted *values* (facts, not copyrightable), never reproduced
  text.
- **Markdown docs stay as scratch** — `aa-cell-data.md` is the
  extraction working surface; once curated into the store with
  provenance links, the store is truth and the doc shrinks to a
  pointer.

## Ruled resolutions (2026-12-03)

1. **Pin — RULED YES (R-DATA-5)**.  Data sources join the pin
   discipline: `promo:usesDataSource` on artefact graph IRIs,
   validated as part of the dependency closure.
2. **Value sets — ontology-seeded, closed-world-ish (R-DATA-6)**.
   Query axes must share identity across artefacts, so new shades
   (`FittedBayesian` etc.) enter through deliberate ontology edits,
   never ad hoc in data graphs.  Friction is a feature.
3. **No SourceLocation subclasses (R-DATA-7)**.  Granularity lives in
   minting more locations ("Table II, row ε_a"), not in type
   structure.  Cheap to revisit — subclassing never invalidates
   existing instances.
4. **Value-cell provenance — RULED YES, with broadened DataSource
   (R-DATA-8)**.  Same predicate on value cells; instantiation-time
   provenance is where experimental calibration data lands, so
   `promo:ExperimentalRecord` is a `promo:sourceType` value alongside
   `promo:JournalArticle`/`promo:DatabaseSnapshot`/`promo:Thesis`.
   Value-cell provenance means "justify this instantiation choice" —
   semantically distinct from library-content provenance but the same
   mechanism.
