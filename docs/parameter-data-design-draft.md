# Parameter & property data — design draft

Status: **narrative record — ruled and promoted 2026-12-05.**
Positions below record the discussion outcome; normative force now
lives in `rules.md` (R-EQ-1 amendment, R-DATA-9..14) and
`design-principles.md` §23.  This document remains the reasoning
record.  Style follows the provenance proposal: positions recorded,
open questions marked, no machinery invented beyond what is stated.

Motivation: values like `chemPot0` of ZnO or kinetic coefficients are
today typed per instantiation artefact — copy-paste curation, no
reuse, no single point of truth, no way to ask "which models use
Podlaha's fitted conductivity?".  The provenance vocabulary (R-DATA,
ruled 2026-12-03) records *where a number came from*; this design
adds the missing layer: **where numbers live before they reach a
model**, and how empirical model content is organised.

## 1. Subjects — what data is *about*

- **Species** are keyed by external registry identifiers (CAS number,
  InChI).  The species in a species scheme links to its external key;
  data artefacts key off the same identifier — the join point needs
  no new identity machinery.  Public sources exist for curation
  (NIST WebBook / JANAF, Materials Project, CoolProp); import is an
  authoring-time act (R-DATA-1), never a runtime query.
- **Mixtures** are keyed by **(component set, state of aggregation)**.
  Component sets need canonical ordering or set-equality semantics —
  {H₂O, K⁺, OH⁻} must key identically regardless of authoring order.
  - *To verify when implementing:* if the species scheme carries
    state of aggregation explicitly on allocations, mixture identity
    is **derivable** from scheme content — never hand-synchronised.
    If it does not, this design is what forces it to become so.
- Mixture data is the hard case: public information is sparse, and
  when one really needs to know, one experiments — or estimates
  (§6).  The architecture must treat estimated and measured values
  uniformly, distinguished only by provenance type.

## 2. Constants are not data

Sharp dividing rule (user-ruled in discussion):

- **Exact-by-definition constants** — the SI-2019 exact set (`e`,
  `k`, `N_A`, `h`, `c`) and exact-derived quantities (`F = e·N_A`,
  `R = k·N_A`) — live **in the ontology**, citing the defining
  authority (the SI brochure).  They are not empirical.
- **Anything measured — however precisely — is data.**  Molar masses
  are data.  Fitted coefficients are data (§5).

Consequence: no numeric values anywhere in the variable/expression
layer — the user's direction: *the data should not show in the
variable/expression database; references become visible on
instantiation.*  This evicts the pre-bound `promo:value` channel on
library variables; auto-instantiation machinery must draw from the
data layer instead (implementation-order item, not yet designed).

## 3. Value mechanics — reference + snapshot

Both, not either/or:

- Instantiation binds a **reference** to a value in a curated data
  artefact.  Choice happens in the instantiation app, model-specific,
  with the previously-used value pre-populated as default
  (user-ruled).
- Resolution **copies** the value into the value cell — the copy is
  the reproducibility mechanism; the model artefact itself never
  carries values and stays immutable.
- The value cell therefore carries three things: **value, source
  reference, resolved-version**.  The third makes staleness
  checkable rather than heuristic.
- **Stale-reference diagnostic is mandatory** (user-ruled): compare
  resolved-version against the data artefact's current version;
  flag, never silently update.  Corrections propagate only through
  an explicit re-resolve gesture.
- Accepted consequence: snapshots hide drift by design — without the
  diagnostic, curation fixes would never reach running models.

## 4. The data layer itself

Subject-scoped **data artefacts** — ordinary named graphs, frozen,
versioned, pinned like everything else (R-DATA-2).  Values carry
provenance links to `promo:DataSource` artefacts per the ruled
vocabulary (R-DATA-3/5/7/8), with `fitQuality`/`extractionFidelity`/
`sourceType` axes (R-DATA-6).  Provenance types include at least:
measured, fitted, estimated, computed — see §6 for how the last two
arise.

## 5. Empirical closures — partitioned var/expr artefact lines

The 1500-EOS argument: empirical closures *contradict* each other by
design; physical facts cannot.  Contradicting content cannot share
one flat namespace, so:

- **Separate var/expr artefact lines per closure family** — each
  internally consistent, each swappable.  The model **pins** the
  closure artefacts it uses, same DAG shape as
  `usesOntology`/`usesSpecies`/`usesDataSource`; the behaviour linker
  only sees pinned closures as candidates.  This is the ruled EOS
  pattern: empirical model selection is an artefact-external input.
- **Closure equations are symbolic like everything else** — the
  constants ruling already entails it: fitted coefficients are data
  even when species-independent (their subject is arguably the
  closure family itself).  R-EQ-1 survives intact; no numeric-literal
  relaxation.
- **Applicability domains** are the one thing closures have that
  physical facts never do — validity ranges in temperature/
  composition.  Metadata vocabulary on equations/artefacts; enables
  an advisory diagnostic when instantiation binds values outside the
  validity domain (same advisory class as the stale-reference
  diagnostic — never hard enforcement).
- **Taxonomy shallow, ontology-extensible** — the R-DATA-6 pattern:
  cross-artefact query axes are ontology-seeded instances extensible
  only through ontology edits.  Families self-organise as real
  content arrives; designing the taxonomy up front would be wrong
  because the field is too big and too sparse in public data.
- **Piecewise expressions** remain independently on the critical
  path (pre-existing blocker): closures decompose into authored
  symbolic form + coefficient data, but piecewise forms need the
  construct in the expression language first.

## 6. Meta-models — computed data is ordinary modelling

- **A meta-model is a model of a specimen** (the specimen reframe):
  a minimal physical system whose purpose is property evaluation —
  a blob of the mixture in equilibrium at given composition and
  temperature.  One lumped volume, mixing rules as constitutive
  closures, composition/T as boundary pins, computed properties as
  outputs.  Ordinary editors fit; no special architecture; the
  specimen is even physically real — one could run the experiment
  the computation idealises.
  - *Deliberately rejected:* topology-free composition mode.
    "Computation with no physical referent" is what the architecture
    exists to discipline.  Revisit only if meta-models appear that
    genuinely have no specimen interpretation.
- **Outputs curate back into the data layer** as values whose
  provenance points at the meta-model.  Provenance chains become
  fully queryable: mixture property ← mixing-rule model ←
  pure-species data ← NIST import.
- **Estimation methods absorb without new structure:**
  group-contribution methods and molecular modelling are meta-models;
  they contribute provenance *types* (estimated, computed) on
  ordinary data values.

## 7. Tooling surfaces

- **One artefact-class-aware equation editor** — no specialised fork.
  Authoring operations (parse/check/render symbolic equations) are
  identical across epistemic classes; the differences are metadata-
  shaped.  Extensions needed: piecewise-authoring UI (with the
  expression construct), applicability-domain and provenance panels
  surfaced when editing closure artefacts.
- **Selection, not authoring, is the volume problem.**  1500 EOS
  stress browsing/comparing/choosing — that is the pinning gesture
  plus taxonomy query axes, a library-browser concern.
- **Curation loop**: input selection lives in the instantiation app
  (per the alternatives ruling); output curation is a small commit
  gesture with provenance fields — a capability, not a seventh app;
  bulk derivation is adapter/script work (R-DATA-1 precedent, cf.
  today's `author_*.py` imports).  A derivation-console-shaped
  surface may emerge later over the instantiation app.

## 8. Fitting — the inverse problem, kept separate

- **Fitting is modelling the experiment, backwards.**  Same equations,
  inverted fix structure: measurements pin the observables,
  coefficients become unknowns.  The three-layer binding already
  separates marking from values, so estimation needs no new model
  content — it is a re-marking of the same model.
- **Experimental records are first-class** (`promo:ExperimentalRecord`
  per R-DATA-8); fitted coefficients land in the data layer with
  `fitQuality` provenance (R-DATA-6).  Both homes already exist.
- The **fitting specification** — which record maps to which
  observables, which coefficients are free, weighting — is binding
  metadata in the instantiation surface, not equation editing.
- **Suite emits, user runs** applies unchanged: the inverse problem
  (residual system + symbolic Jacobians) is emitted and run
  externally; results curate back.
- **User ruling: the inverse problem is hard and stays SEPARATE** —
  numerically (identifiability, local minima, correlated
  coefficients) and architecturally.  Revisit later as its own
  thread; the forward architecture must not bend to accommodate it.
- The loop this closes, when it happens: experimental records →
  fitting → coefficients in the data layer → forward models →
  validation against held-out records — same machinery throughout,
  differing only in what is pinned.  This makes the literature
  analysis's fitted-vs-validation classification operational.

## Open questions / implementation-order items

1. Piecewise-expression construct ruling — blocks closure curation
   (pre-existing critical-path item).
2. Mixture-key derivability: does the species scheme carry state of
   aggregation explicitly?  Verify; extend vocabulary if not.
3. Canonical ordering semantics for component-set keys.
4. Constants migration: `const_F` and kin move ontology-side;
   `promo:value` channel eviction + auto-instantiation rework.
5. Stale-reference + validity-domain diagnostics — advisory class,
   machinery not yet designed.
6. Inverse-problem thread — deliberately deferred and separate (§8).
7. EOS energy-surface pipeline: Helmholtz surface as physical fact +
   symbolic differentiation generating derived material parameters —
   the differentiation machinery built 2026-12-03 is the natural
   home; first consumer will drive the design.

## First consumer

The flashlight (AA cell + lamp) exercises this design end-to-end:
Zn/MnO₂/zincate formation data curated from the five verified
sources, electrolyte correlations as closure artefacts, kinetic
coefficients with fitted provenance — the same way CoolProp exercised
the import path.
