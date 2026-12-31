# ProMo Suite — Implementation Status

**Last updated:** 2026-12-30 — **realigned to rulings through
2026-12-30** (edit rules: `docs/README.md` tier map).

## Summary

| Module | Backend | Frontend | Tests | Status |
|--------|---------|----------|-------|--------|
| Hub + Catalogue | `GET /api/catalogue`, `POST /new`, `POST /fork`, `PUT /pins`, `DELETE /artefact` | `backend/static/hub.html` at `/` (served no-cache) | covered by service tests | **Working** — artefact lines, pin kinds with editor (four editable + `usesModel` derived from `refersTo`, amended 2026-11-10), fork, open-in-app, delete with reference check |
| Ontology Editor | `RdfStore` + `RdfContext` + full CRUD + seed data + rule resolution + versioning (`freeze_version`, publish/export) | React UI with all v1 tabs + Publish button | TypeScript + Vite build pass | **v1 verified end-to-end**; `?graph=` session param wired |
| Equation Editor | Parser + checker + canonical RDF persistence + codegen + LaTeX document; `?graph=` pin-scoped context + artefact-graph writes; §18 mutability guard; product notation (BL §40); scoped write-path enforcement; symbolic differentiation (§19) | React + TypeScript + Vite app | 883 backend tests total (2026-12-30) | Backend and frontend functional; writes enforce scoped checkability + `(domain,label)` uniqueness; `ParDiff` evaluates against in-scope definitions at assembly |
| Behaviour Linker | Assignment CRUD, `POST /evaluate`, `POST /move` (BL §21 move-based closure engine) | Working SPA (:3003), serialized move requests + output roles | closure and service tests | Canonical move-based selections, provider-cone pruning, explicit outputs and unconsumed-tip validation; multi-state integrator slots plus §63 degenerate inversion resolution (2026-12-15) |
| Modeller | `GET`/`PUT /api/modeller/model` (ADR-007), `GET /behaviour-entity-types` | Phases 1–4 partial | 35 unit tests | Core editing + persistence working; ontology-backed catalogue + rule resolver live; BL §20 species gestures, capability-gated server-side; palette filtered to entity types with closed assignments, tree-organised with search filter (2026-12-03) |
| Species | `GET`/`PUT /api/species/species` | `/species` SPA (:3005) | covered by service tests | Named reaction schemes: components, allocations, reactions.  **Species artefact live again since 2026-12-23** — AA-cell electrolyte species (water, KOH, hydroxide, zincate, K2Zn(OH)4) plus Zn/ZnO/MnO2/MnOOH solid species registered CAS-primary; mixture keys derive through `backend/species/keys.py` and key the first mixture-scoped data artefacts.  The distribution engine still implements the explicit-host forward-only subset; BL §61 presence-derived conversion-distribution migration remains queued |
| Provenance & data import | `backend/core/provenance.py` authoring API; `usesDataSource` pin machinery; `scripts/import_coolprop.py` adapter | — | regression + verification scripts | DataSource/SourceLocation/`provenance` links live (R-DATA-5..8, 2026-12-03); data layer implemented; species-keyed, mixture-keyed, subject-free and system-subject artefacts all instantiated by 2026-12-23 (`data-coolprop-methane` 12-18 — the methane EOS fully migrated out of the library, library shadow constants dissolved same day; `data-ocp-zhang` + first piecewise closure 12-22; electrolyte mixture-keyed coefficients + `data-aa-podlaha1994` system characterisation 12-23) |
| Shared (`packages/semantic`) | — | Contracts + placeholder | builds + tests | Placeholder implementations in place |
| Shared (`packages/ui`) | — | `GRAPH_IRI`/`sessionParam`, `withParams`/`apiFetch`, `useStoreDirty`, store status/save fetchers | `tsc` clean | Single source for session plumbing — apps re-export from `./api` (2026-09-25) |
| Shared (`backend/core`) | `RdfStore` (versioning, frozen guard, resolution_scope, value cells), catalogue, full ontology CRUD, `deps.py` graph-selection helpers | — | — | `graph_store` split into `vocab`/`persistence`/`seed` mixins (2026-09-25); legacy loader archived to `archive/loader.py` |
| Model Reuse | `refersTo` persistence + occurrence-path instantiation in `service.py` | Referenced composites (read-only ref view, strict §33 boundary), copy/reference insert, extract/dissolve, phantom ports | service + automaton tests | **Landed 2026-11-08/10** (amended 2026-11-10) |
| Instantiation | resolver + builder + scheduler + `/model`, `/code`, `/species-distribution`, `/values`, `/initial` | value-cell editor, fill editing, coverage/problem badges and t=0 solve UI (:3006; hub backend path) | `test_builder.py` + distribute/fbuilder tests | BL §15–16/§19/§20 working end-to-end; reference-coordinate machinery (BL §41) complete; structural diagnostics surfaced in `/model`; deps resolved from `usesLibrary`/`usesAssignment` pins |
| Code Generation | `plan()` + python/julia/matlab emitters via `GET /api/instantiate/code`; `POST /code/export` + `GET /code/bundle` + run scripts | — | emitter + execution tests | Derivative function + `initialise` for all three targets; `emit_common` dialect walker; runnable bundles **verified executing** on all three (run scripts + target harnesses, 2026-11-04+); `_Matlab.permute` closed 2026-11-24 — no dialect gaps remain; affine fast-path + solve-once in emitted balance solvers |

## Versioning & graph selection (2026-09-17)

Implemented per `docs/versioning-and-session-design.md` (commits
`3bdb63d`, `0197117`, `0489b5d`):

- **Artefact types** — `promo:Ontology | Library | Assignment | Model |
  Glass` stamped on every graph; `promo:Version` on frozen graphs.
- **Catalogue** — `GET /api/catalogue` groups drafts + frozen versions
  into artefact lines with `usesOntology` pins; `POST /api/catalogue/new`
  and `/fork` create lines (fork re-homes instance IRIs).
- **Pin kinds (2026-09-29):** `usesOntology`, `usesLibrary`,
  `usesAssignment`, `usesSpecies` are all first-class — declared
  vocabulary, stamped at creation, copied on fork, editable on drafts
  via `PUT /api/catalogue/pins` and the hub **Pins…** editor
  (per-kind chips).  `usesModel` joined as the fifth kind — derived
  from `refersTo` occurrences, not user-edited (amended 2026-11-10).  `resolution_scope` traverses `usesOntology` +
  `usesLibrary`.  `DELETE /api/catalogue/artefact` removes a draft
  (403 on the core ontology / frozen versions, 409 while still
  referenced by pins or `versionOf`).
- **Hub** — `backend/static/hub.html` at `/` lists artefact lines with
  Open/Fork/Publish/Export; apps launched as `app?graph=<iri>`.
- **Versioning** — `RdfStore.freeze_version(v)` copies the working graph
  to `{graphIRI}/{v}` (immutable); `GET /api/ontology/versions`,
  `POST /api/ontology/publish`, `GET /api/ontology/export?version=`;
  `scripts/export_ontology.py --repo` writes the ProMo-ontologies layout.
- **Graph selection** — `?graph=` on all ontology + equation endpoints;
  `editable_param` rejects frozen graphs with 403.  Resolution context
  = artefact + transitive `usesOntology` closure
  (`RdfStore.resolution_scope`, R4).  Shared helpers live in
  `backend/core/deps.py` (`graph_param`/`editable_param`/
  `resolve_graph`) and `backend/ontology/rdf_context.py`
  (`scoped_context`) — moved out of `ontology/service.py` 2026-09-25.
- **w3id live** — `https://w3id.org/promo` redirects to the ProMo
  Ontologies landing page (perma-id/w3id.org#6700 merged).

## Module details

### Ontology Editor

- **Design:** Complete — see `docs/ontology-design-discussion-2026-09-11.md`
  (all 9 questions resolved), `docs/ontology-editor-v1-ticket.md`
  (implementation plan), `docs/ontology-editor-design.md`,
  `docs/ontology-data-model.md`, ADR-004, ADR-006.
  Key decisions: two-branch domain tree (physical/information),
  multi-axis variable classification (physical: determination
  {constant, variable} + function {…, parameter}; information: role;
  port/derived are structural, not axis terms — 2026-09-24),
  entity types from CWA 17960, 5 connection rules, transport system
  as node (not arc), event dynamics fits existing taxonomy.
- **Backend:** All v1 steps implemented and verified:
  - `backend/core/vocab.py` — PROMO vocabulary + constants (was
    `graph_store.py` until the 2026-09-25 split). `RdfStore` CRUD
    methods for all. `seed_default_ontology()` (now
    `core/seed.py::SeedMixin`) bootstraps two-branch tree, 9 tokens —
    6 conserved (energy, mass, momentum, charge, entropy,
    component_mass) + reference-kind signal with observation/
    manipulation subtokens (corrected 2026-12-07, was "7") — classification axes
    (determination/function on physical, role on information),
    entity types, 5
    connection rules, 5 equation classes, indices (species/node/arc +
    mechanism arc sub-indices — enumeration in the seed-floor bullet
    below).  `add_domain`/`add_connection_rule` use replace
    semantics for `hasToken`/`sharedTokens`.
  - Seeded structure (2026-09-20): transport entity tree grouped by
    token (`mass_transport` {diffusion, convection}, `energy_transport`
    {heat, radiation, work}); arc sub-indices via
    `promo:subIndexOf`/`promo:selector`; `particulate`|`continuum`
    regime grouping atop both scale trees; two-tier seed contract
    (initial-state vs foundation migrations, core graph only).  Design:
    BL doc §16–17.
  - Seed-foundation growth (2026-11-15 → 12-03): `idx_x`/`sigma` reference
    coordinate + direction literal (BL §41); `idx_component` `C={x,y,z}`
    with seeded basis vectors `e_x`/`e_y`/`e_z` — the first seeded
    value-cell tables — and the `promo:alignedComponent`/`e_align[X,C]`
    transport-alignment seam; provenance query axes (15 instances of
    `sourceType`/`extractionFidelity`/`fitQuality`).  Arc sub-indices
    are now exactly the 5 mechanism leaves — the token-union
    `A_mass`/`A_energy` were removed (2026-11-25, species-grain
    amendment §5) and `A_el`/`idx_arc_charge` retired in the 2026-12-05
    purge.  The actuation rule carries `promo:targetEntityType` = the
    transport-system type (§16); physical constant `g` moved seed →
    library (§17 machinery-only ruling); entity-type `capability`
    triples persist on POST (fixed 2026-12-02).
  - `backend/ontology/models.py` — VariableRecord, EquationRecord,
    DomainRecord (with `inherited_tokens`), ClassificationAxisRecord,
    AxisTermRecord, EntityTypeRecord, ConnectionRuleRecord.
  - `backend/ontology/service.py` — REST endpoints for all entity
    types; `_cascade_delete` (containment + incoming references);
    `GET /resolve-connection` ancestor-aware rule matching.
  - `backend/ontology/rdf_context.py` — domains(), axes(),
    entity_types(), connection_rules() accessors; multi-axis
    classification loading; index `internal_id` round-trip.
- **Frontend:** `apps/ontology-editor/` — all v1 tabs implemented and
  manually verified: Tokens, Domains (token inheritance UI), Axes
  (hierarchical terms), Scales, Entity Types, Indices, Rules.
- **Semantics:** token inheritance down the domain tree (additive only);
  cascade delete; ancestor-aware connection rule resolution.
- **Connection rules (5 seeded):** `physical-same` (bidirectional,
  token-flow, same-branch, physical↔physical, licenses all conserved
  tokens), `signal` (reference, same-branch, information-internal),
  `access` (reference, same-branch, physical↔physical service coupling),
  `sensor` (reference, cross-branch, physical→information, observation
  subtoken), `actuation` (reference, cross-branch, information→physical,
  manipulation subtoken).  Rule attributes: `direction`, `carrier`
  (token-flow | reference), `scope` (same | cross | any, branch-relative),
  `sharedTokens` (the license).  `GET /resolve-connection` walks domain
  ancestor chains, filters by scope, then requires a licensed token to be
  comparable to a comparable effective-token pair on the endpoints —
  returns matching rules + `matched_tokens`, most-specific first.
  `carrier` → `arcTypeIri = promo:ArcType/<carrier>` (arcs are typed
  token-flow or reference; the rule name is the kind, not the arc type).
- **Namespace:** `https://w3id.org/promo#` throughout
  (`backend/core/vocab.py`: `PROMO`, `PROMOLG`; re-exported from
  `graph_store`, which holds `ONTOLOGY_GRAPH_IRI`).  Publishing pipeline live end-to-end: exported
  `ontology.ttl` → `heinz-preisig/ProMo-ontologies` (GitHub Pages) →
  w3id redirect **verified live** (PR #6700 merged).  See
  `publish/README.md`.
- **Next:** Auto-stamp `usesOntology` at artefact creation; SHACL shape
  checks at the publish boundary (ADR-006).  (Modeller consumes
  `resolve-connection` since 2026-09-18 — see Modeller section.)

### Equation Editor

- **Backend:** Fully functional parser, checker, compile space, units,
  context protocol, and FastAPI service.  Replaces ProMo13 TPG with a
  hand-written recursive-descent parser.
- **API:** `POST /api/equation/parse`, `POST /api/equation/check`,
  `GET /api/equation/context`, `POST/PUT/DELETE /api/equation/variables`
  — all accept `?graph=<iri>`; writes land in the selected artefact
  graph (default: working ontology), frozen graphs rejected with 403.
- **Tests:** Parser, checker, compile space, units — all passing.
  The ProMo13 corpus replay (73 expressions, 70/73) has been archived
  to `archive/test_corpus.py`; the new regression baseline will be
  expressions re-entered through the equation editor.
- **Frontend:** React + TypeScript + Vite app in `apps/equation-editor/`.
  Features port/dependent variable creation, expression input with a
  single **Check** action, LaTeX preview, error display, variable
  palette with cascade delete, equation list, and a debug equation
  context JSON editor.  `api.ts` reads `?graph=` from the URL once and
  appends it to every call.  Per-axis classification dropdowns
  (`AxisClassifications`, 2026-09-24) replace the flat class select —
  `/context` serves `axes` + `domains`; `variableClass` is bridged
  from the `classifications` map on save.
- **Codegen (2026-09-18):** `POST /api/equation/generate` renders the
  checked tree to python (NumPy, provisional), matlab (`MultiDimVar`
  Einstein library, vendored at `runtime/matlab/@MultiDimVar`), and
  LaTeX; `GET /api/equation/document` renders a printable landscape
  article (Jinja2, variables + equations tables by network).
- **LaTeX symbols (updated 2026-09-26):** optional per-variable
  `promo:latex` aliases remain editable in every variable GUI.  Editors now
  suggest deterministic aliases from names, while preview, codegen and the
  printable document derive the same unstored default when no explicit alias
  exists.
- **`Instantiate` redesigned (2026-09-19, ADR-008):**
  `Instantiate(proto)` — single `Var` argument, whole-RHS declaration
  only; the LHS variable becomes a new *instance* of the prototype
  (inherits units + index structure, empty incidence, LHS class
  enforced to `constant`/`parameter`).  Universal constants
  `zero`/`one`/`half` seeded with pre-bound `promo:value`;
  `promo:instanceOf` provenance + `equation_class="instantiate"`
  written at save.
- **Domain identity/refactoring (2026-09-26):** variables, equations and
  indices persist authoritative `promo:inDomain` IRI links; `network` remains
  the readable compatibility name/qualifier.  The real root is `universe`
  (`domain_universe`), with an idempotent migration for legacy root and
  network-only data.  Referenced variables can move domains through an atomic
  backend plan: own equations move, editable references become
  `destination!label`, bindings are rechecked, and incidence/LaTeX caches are
  refreshed.  Cross-graph or binding-changing moves return `409` unchanged.
- **Mutability guard (updated 2026-09-26):** structural edits on referenced
  variables remain guarded.  Domain membership is the deliberate exception
  when `_plan_domain_move` proves an atomic binding-preserving refactor;
  units, indices, tokens and reference-key names remain locked.
  Additive token declarations (superset additions) are exempt since
  2026-11-26 — pure adds remove no connection candidacy (R-TOK-4).
- **Product notation (2026-11-14, BL §40, tag `product-notation`):**
  `*` is the index-preserving product — elementwise over shared
  indices, ordered union otherwise; `.` is retired and contractions
  are always explicit (`reduceSum(body, K)` / `Product(body, K)` name
  the eliminated index).  Canonical persistence + migration of stored
  equations; expression-syntax PDF regenerated.
- **Contraction guard (2026-11-22, BL §45):** a `reduceSum`/`Product`
  over a node-source index whose argument carries an `[node, arc]`
  variable as a linear factor (`effort * F`) is rejected — it
  type-checks in declared space but evaluates the wrong contraction in
  binding scope.  The through-drop spelling is
  `reduceSum((sigma * effort), X)`; nonlinear nests (the upwind
  selector) are exempt.  Structural detection keyed on the
  ontology-seeded `index_source` alias, never on `F_*` names.
- **Write-path enforcement (2026-11-30):** a new or edited `rhs` that
  fails check 422s the whole save — the scoped lower-triangular
  condition binds the write; an unchanged `rhs` is carried verbatim
  and can never fail a save it did not touch.  `(domain, label)`
  uniqueness: create/rename/domain-move 409 on a collision anywhere
  in resolution scope; the consistency report gains passive
  `collisions` detection plus `out_of_scope` findings naming the graph
  an unresolvable operand lives in.  Cross-network label overlaps are
  advisory-only (report section + `X-Label-Overlap` write header,
  2026-12-02).
- **Editor UI rework (2026-09-21):** `VariableDetailDialog` (view/edit
  + equation list) replaces `VariableEditor`, `VariableChoiceDialog`,
  `DependentVariableDialog`; `?` operator-help modal
  (`OperatorHelp.tsx`/`operatorHelp.ts`) and `syntax` railway-diagram
  modal (`SyntaxDiagram.tsx`, railroad-diagrams lib) with a printable
  cheat-sheet view.
- **LaTeX document fixes (2026-09-21):** downloads as `document.tex`
  (`Content-Disposition: inline; filename=`); symbol base braced
  before index subscripts — `{r_z}_{N}` compiles where `r_z_{N}` was a
  LaTeX double-subscript error (document.py, codegen.py, latex.ts).
  Equation ids now sequential `E_n` (smallest-free mint in
  `variableUtils.ts::nextEquationId`); `RdfStore._migrate_equation_ids`
  renumbers legacy `E_<epoch-ms>` literals at load, dataset-wide.
- **Next:** RDF vocabulary finalization for equations/operators;
  LaTeX→image cache deferred.  (Persistence UX done 2026-09-18:
  store-global dirty tracking + Save button + unsaved badge.
  Equation/network/domain IRIs mint under `{graphIRI}#` since
  2026-09-23 — `_migrate_equation_iris` rehomes legacy `promo#E_*`
  subjects and rewrites `hasEquation`/assignment references at load.)

### Behaviour Linker

- **Design:** Resolved through the move-based §21 mechanics and the
  2026-12-15 §63 state/inversion ruling — see
  `docs/behaviour-linker-design-discussion.md` and
  `docs/behaviour-linker-status.md`.  BL reads ontology + var/expr
  bipartite graph; the user selects a flat equation subgraph and role
  marks.  States are time-integral results, rates are accumulation
  terms, transport systems declare no state, and degenerate inverse
  boxes are discovered by closure resolution rather than authored.
  Conversion distribution migrated 2026-12-31: presence-derived
  hosting, anchored activation, surface-as-artifact couplings with
  black/white species passage — `test_distribute.py` (19).
- **Backend:** `backend/behaviour/` — `PUT`/`GET
  `/api/behaviour/assignment` writes/reads `promo:BehaviourAssignment`
  resources in the artefact's `<iri>/assignments` graph; the closure
  evaluator stamps `closed`/`state_variable` and reports inversion
  resolutions in `inverted`.  `test_closure.py`.
- **Frontend:** `apps/behaviour-linker/` — working guided-resolution
  SPA (:3003): state/stateless base-equation picker, computation
  sequence with reorder, frontier suggestions, unresolved-inputs
  panel with per-variable candidates/markings, roles + problems
  panels, printable LaTeX, unsaved indicator.  Modularised into
  components + `useBehaviourLinker` hook; role-only (equation-less)
  assignments may close (2026-09-29).  See
  `docs/behaviour-linker-status.md`.
- **Next:** persist the reviewed heated-lump wiring; consume
  `ClosureReport.inverted` in scheduler/codegen; graphical assignment
  interaction; equation-eligibility hints from regime/scale.

### Instantiation & code generation

- **Backend:** `backend/instantiate/` — the §15–16/§19/§20 pipeline:
  `resolver.py` (sub-index membership), `fbuilder.py` (signed
  incidence `F[N,A]`), `distribute.py` (§20 species fixpoint → `S`
  and `K` element sets — reaction index renamed `q`→`K` 2026-11-12,
  corrected here 2026-12-07), `builder.py` (per-entity-type variable
  bindings: local/parameter/constant/port/incidence), `scheduler.py`
  (levels + algebraic loops; closure inversion consumption pending),
  `plan.py` + `emit_common.py` (the
  shared `Dialect` walker) + `emit_python|julia|matlab` (thin
  per-language dialects, 2026-09-25).
- **Endpoints:** `GET /api/instantiate/model` (the §19 report),
  `/code?target=python|julia|matlab`, `/species-distribution`,
  `/arc-indices`, `/incidence`; `PUT`/`GET /api/instantiate/values`
  (the §20 ν value channel — `promo:ValueCell` tables on the model
  artefact, surfaced as `values` on each report binding).
- **Frontend:** `apps/instantiation/` — value-cell editor, fill editing,
  coverage/problem badges and t=0 solve UI (:3006; hub backend path).
- **Dependency resolution (2026-09-29):** `/model`, `/code` and
  `/initial` read the model graph's `usesLibrary`/`usesAssignment`
  pins (`_model_dependencies`); `?vars=` still overrides as the
  library IRI and implies `<iri>/assignments`.  Persisted §20 gesture
  violations surface as `inadmissible-gesture` problems.
- **Reference-coordinate machinery (BL §41, 2026-11-15 → 11-24):**
  the coordinate index `X` binds an entity's contact arcs at
  instantiation, so transport laws read
  `reduceSum((sigma * effort), X)` — one literal spelling correct in
  both declared and bound scope.  `promo:elements` carries literal
  element sets on index records; the component fold is complete —
  `v[C]`/`r[C]` replaced the scalar component variables, selection
  via seeded basis vectors (`reduceSum((e_i * v), C)`), and
  `promo:alignedComponent`/`e_align[X,C]` is the transport-alignment
  seam.  Scope-resolving value cells: pin tables < occurrence source
  < host artefact.
- **Port binding refinements (2026-11-15 → 12-02):** flow export is
  classification-driven and absent flow ports specialise away
  (BL §43/§44); flat-position + arc-indexed port gathers; diagonal
  gathers scatter by bound slot in `{N,A}` product spaces (11-29);
  multi-contact ports schedule edges from every bound peer (12-01);
  a surviving sequence lhs beats the class-parameter fallback
  (12-01); access-carrier ports bind once across all contacts —
  per-contact emission is transport semantics, wrong for reads
  (12-02).
- **Solver-facing (2026-11-24 → 12-03):** `_Matlab.permute` landed —
  the last dialect gap; emission re-parses each stored `rhs` under
  its own authoring network; multi-state assignments and vector port
  gathers; the t=0 solve seeds from IC pins (nonlinear residuals can
  be unevaluable at a zero start); structural diagnostics surface in
  `/model` — one assembly path.
- **Next:** reaction-domain equations.  (ν→codegen and the
  value-cell editor landed 2026-09-24/28 — `ParamSlot.values` →
  shaped array literals in all three dialects; `ValuesCard` +
  `SolveCard` in the instantiation app.)

### Symbolic differentiation (§19 — 2026-12-03)

- **Machinery:** `backend/equation/differentiate.py` + `evaluate.py`
  — scalar-symbol chain rule with Kronecker collapse (δ collapses
  shared-index reductions; indirect normaliser paths stay summed);
  substitution of defining equations, cycle-guarded; honest refusals
  (`max`/`min` kinks, integrals, root solves, index products).
  Rules R-EQ-12/13/14.  `NumericConstant`/`Number` exist only in
  machinery-derived trees — the parser never produces them, so
  authored content stays purely symbolic (R-EQ-1 intact).  Scalar
  broadcast in addition: an index-free operand spreads over the
  other's axes, units must still match.
- **Codegen wiring (`6877ea0`):** at assembly a `ParDiff` whose
  target has defining equations in scope is inlined, differentiated
  and re-checked through the canonical path — never a runtime stub.
  An opaque `ParDiff` (no definition in scope) passes through
  unevaluated: the sanctioned instantiation-data channel.
- **Verified:** `test_srk.py` — the two-part SRK Helmholtz surface
  for CH₄–H₂S authored as parsed source with real SI units;
  `mu = ParDiff(A, n)` matches finite differences for both species.
  The CoolProp methane EOS agrees machine-exactly on `alpha` and to
  3e-9 on `mu` (see Provenance section).
- **Ruled, not implemented:** same-element-space copies
  (R-EQ-15/16/17 — distinct copy IRIs `S`/`S′` over one element set,
  `view(x, I, I')` the only axis-moving construct, no outer-product
  operator, axis-copy Kronecker identity).  Lands with the first
  consumer — mixture EOS beyond binaries or the Legendre Hessian
  layer; gaps catalogued in `docs/legendre-machinery.md`.

### Provenance & external data (R-DATA — 2026-12-03+)

- **Vocabulary live (R-DATA-5..8):** `promo:DataSource` artefact type
  — one per publication, database snapshot *or experimental record*;
  `promo:SourceLocation` instances point inside a source by a
  `promo:locator` string and carry `extractionFidelity` (no
  Table/Figure subclasses); uniform `promo:provenance` links on
  variables, equations, networks and value cells — network-level
  default, per-record override.  Query axes
  (`sourceType`/`extractionFidelity`/`fitQuality`) are ontology-seeded
  instances, extensible only through ontology edits (seed foundation
  2026-12-03) — cross-artefact query identity is shared by
  construction.
- **Pin discipline:** `promo:usesDataSource` joins the pin kinds
  (creation kwarg, fork, `/pins` endpoint, delete-guard) — a resource
  pin, correctly outside `resolution_scope`.
- **Authoring API:** `backend/core/provenance.py` — narrow write
  path: complete replacement of the small records it owns, no generic
  triple editor.
- **First adapter:** `scripts/import_coolprop.py` materialised the
  methane Helmholtz EOS as ordinary library content (`V_171..V_346` —
  78 coefficient constants + reducing state + the
  ntot/tau/rho/delta/alpha chain), verified by
  `scripts/verify_coolprop_import.py`: alpha machine-exact (7e-16),
  `mu = ParDiff(A, n)` vs finite differences 3e-9, vs EOS-native
  Gibbs 2e-6.  Unsupported term types (NonAnalytic, some ideal forms)
  refuse honestly.  Import is an authoring-time act — nothing fetches
  at codegen or execution time (§20 ruling); a database update means
  importing a new version of the artefact line.
- **Content:** AA-cell literature DataSources (Podlaha, Kriegsmann,
  Zhang, Mao & White — `docs/aa-cell-data.md`,
  `docs/electrochem-references.md`); OCR-garbled extractions carry
  `OcrUnverified` fidelity until print-verified.
- **Ruled, not implemented — the data layer proper (R-DATA-9..14,
  promoted 2026-12-05, principles §23):** registry-keyed subjects
  (CAS/InChI; mixture keys derived from scheme content), exact
  constants ontology-side vs measured data, reference+snapshot values
  with a mandatory staleness diagnostic, closure artefact lines per
  family, specimen meta-models.  The pre-bound `promo:value` channel
  is **evicted** (R-EQ-1 amended) — migration of existing constants
  is implementation-order work; `promo:ValueCell`-on-model is
  migration-era machinery (principles gaps list).

### Entity foundation — design complete, machinery pending (2026-12-05/06)

- **The purge (`fe1b5e3`, 2026-12-05):** the naked-charge battery
  frame retired — 9 models, 3 assignment lines, the species artefact,
  22 equations/14 variables, 11 entity types, `idx_arc_charge`/`F_el`
  deleted; seed regression test prevents resurrection.  Pre-purge
  state at tag `archive/pre-foundation-purge`.  Kept: the affinity
  chain, mass-action kinetics, adsorption, the mechanical/thermal
  library, CoolProp, the DataSource artefacts.
- **Ruled and promoted** (`b3cc798` — rules R-MOD-1/5/8 revised,
  R-MOD-10 amended, R-MOD-12..15 new; principles §21/§22): conversion
  is the third mechanism class — heterogeneous at interfaces (three
  point capacities: two plates flanking a conversion locus),
  homogeneous — structurally potential-blind — within volumes.
  States are conserved-quantity inventories only: molar species `n`,
  charge `Z` at interface plates only, total energy `U`; rates are
  never states.  Mechanism scope is per token — a charge leg is
  algebraic in charge, dynamic in energy (DAE throughout); Kirchhoff
  emerges as the storage-free bulk balance, never authored.  The bulk
  potential field is the constraint's algebraic unknown.  Capacitance
  energy is configurational, split symmetrically into the plate
  surfaces.  No heat terms are ever authored — dissipation and
  thermoelectric effects emerge from exact flux bookkeeping.
- **Species semantics caught up (BL §58–61, docs-only 2026-12-06):**
  chemistry places per composite occurrence (default placements +
  per-occurrence override); electrons are not species; conversion
  hosting is presence-derived — either complete side activates,
  interface visibility read-only, writes side-aware; presence is
  structural possibility, never an amount.
- **Implementation status: the electrochemistry machinery does not
  exist yet.**  Progress since the 12-05/12-06 handoffs: the
  piecewise construct is ruled *and implemented* (2026-12-07, §25)
  with its first real consumer landed (`closure-ocp-zhang`,
  2026-12-22); the data-layer machinery is live (artefact schema,
  resolve/staleness/fill channels, `usesClosure` pins); mixture keys
  derive and key real artefacts (2026-12-23); closure artefact lines
  carry symbolic form equations as foreign alternatives (R-DATA-24).
  The queue as of 2026-12-29: **unit-baked closure conversion
  migration** (ruled, machinery-implemented and content-migrated
  2026-12-29, R-DATA-26 — exact conversion constants and unit
  compositions seeded, input-unit convention metadata + passive
  validation live, and the Podlaha mol/cm³ line migrated to the
  explicit spelling the same evening; see `docs/data-status.md`) →
  ~~conserved-quantity zero-jump curation diagnostic~~ **landed
  2026-12-30** (equation-level `promo:continuityRequirement →
  contreq_zero_jump`; `/api/equation/consistency` reports a
  `zero_jump` section — marked+jump=error, unmarked+jump=
  advisory, unresolvable=unresolved; `E_ceqzn_sharp_p4` marked,
  2 standing error rows) →
  ~~interpolated-closure binding class~~ **materialization ruled
  + gesture landed 2026-12-30** (`POST /api/instantiate/values/
  resolve-surface`: data-artefact `promo:TableSurface` → closure
  variable surface with `valueReference`/`resolvedVersion`
  stamps; `stale-surface-reference` advisory in the
  instantiation report; `graph_store.resolve_surface` +
  `test_resolve_surface.py`) → ~~value-layer eviction migration~~
  **resolved 2026-12-30 as realignment, not migration** — model-
  local `promo:ValueCell` content (operating conditions, boundary
  pins, initial loadings) has no species subject, so it is
  instantiation content, not data: un-referenced cells are the
  legal fill-in channel (R-DATA-11 amended) → **states-inversion
  slot emission and surviving-content repair landed 2026-12-30**:
  `PlanBlock.integrated_rate` derives the named accumulation from
  canonical running time integrals; shared emission supplies it to
  derivative and t=0/steady-state residuals in all three targets.
  The surviving species slot `library#E_51` was migrated through
  `/api/equation/alternatives` from `[to, te]` to `[to, t]`, preserving
  its IRI/id and library ownership; `scripts/migrate_inventory_slots.py`
  audits the catalogue and applies the repair idempotently.
  **No battery model or electrode/electrolyte assignment exists to
  migrate**: the live catalogue contains only `test_01` and five
  generic assignments; none explicitly declares a slot rate as state.
  Charge/energy battery content (`Z`/`U`) remains new authoring under
  the replacement foundation, not restoration of the purged series.
  Ten inventory regressions cover emission, IC/steady-state behaviour,
  boundary recognition and committed content; the synthetic Python
  legacy/inventory decay trajectories agree exactly (max analytical
  error 3.03e-11, balance residual zero).  This is not a battery
  validation; Julia/MATLAB emission is tested, not executed for this
  comparison.  **Non-causal closure-map consumption landed
  2026-12-30** (`test_inverse_boxes`, 7 regressions incl. numeric
  end-to-end caloric inversion); state-selection
  enforcement remain separate gaps → conversion-distribution migration
  (`distribute.py` rewrite per BL §61) → curation surfaces (GUI per
  artefact class, opened 2026-12-18) → the flashlight build
  (`docs/cell-01-design-draft.md`).
- **Live-model state (2026-12-30, evening):** the `structure._size`
  crash is fixed — unresolved indices (`None` element sets) degrade
  to size-1 slots so the bipartite report completes, and the builder
  now fulfils its documented contract by reporting them as
  `unresolved-index` problems (catalogued).  `test_01` `/model`
  returns 200 with 13 problems — six `unresolved-index` (species
  distribution covers neither the lumped nor the environment node),
  plus overdetermined-equation, unfilled-cells and unmarked-input
  rows.  `/code` returns `ok: false` with a precise refusal rather
  than emitting wrong indexing.  The species-coverage gap is content
  authoring, not a code bug; no live-model execution claim is made.

### Modeller

- **Frontend:** React + Konva.  Phases 1–3 complete (scene layer,
  semantic contracts, rules and graphical resolution).  Phase 4
  partially done (interactive knots, but no persistence yet).
- **Tests:** 35 unit tests passing (TreeOps, ModelState, buildScene,
  connectionService).
- **Backend:** `backend/modeller/service.py` — `GET`/`PUT
  `/api/modeller/model` (ADR-007, 2026-09-18) + `GET
  `/api/modeller/behaviour-entity-types` (closed assignments in the
  pinned assignment graphs, 2026-09-29).  PUT is capability-gated by
  `backend/core/gestures.py` — inadmissible §20 placements are
  rejected 422 before the wipe; instantiation reports persisted
  violations as `inadmissible-gesture` problems.  Known gap: `main.py`
  has no `/modeller` SPA route — hub→model links hit the hub
  catch-all (2026-09-20).
- **Features:** Node/arc creation, drag, selection, deletion,
  three-panel hierarchy navigation, composite grouping, open-arc
  reconnection, pan/zoom, catalogue-resolved graphics,
  connection-rule enforcement.  The node palette lists only entity
  types with a closed behaviour assignment in the pinned assignment
  graph (`fetchBehaviourEntityTypes`, 2026-09-29).
- **Resolver:** `RemoteRuleResolver` (`packages/semantic`) consumes
  `GET /api/ontology/resolve-connection` — sync cache for hover
  feedback, `resolveAsync` for connect actions, `carrier` →
  `promo:ArcType/<carrier>` mapping, placeholder fallback when the
  backend is down (2026-09-18).
- **Catalogue:** `RemoteCatalogue` (`packages/semantic`) loads
  entity-types/domains/tokens/connection-rules over injected fetchers
  and exposes them via the sync `SemanticCatalogue` interface —
  entity `branch` → top-level domain IRI → `domainTypeIris` (new field
  on `BaseEntityDefinition`), arc types synthesised from rule carriers,
  graphicals delegated to the placeholder catalogue, whole-catalogue
  fallback when the backend is down (2026-09-18).  `buildConnectionQuery`
  now populates domain IRIs, so `resolve-connection` gets real domain
  pairs.  8 tests in `remoteCatalogue.test.ts`.
- **Persistence:** ADR-007 — artefact graph = one model document;
  `GET`/`PUT /api/modeller/model` (2026-09-18).
- **Next:** composition and scale (reusable composite insertion,
  provenance, port mapping; on-demand graph access for large models).
  Note: entity types carry only their top-level branch — rules scoped
  to subdomains won't match until entities get finer domain assignment.
- **Details:** See `docs/modeller-status.md`.

### Shared infrastructure

- **`packages/semantic`:** `SemanticCatalogue`, `ConnectionRuleResolver`
  interfaces with in-memory placeholder implementations.
  `connectionService.ts` shared by arc creation and reconnection.
- **`backend/core`:** `RdfStore` and legacy v8 loader implemented; full
  ontology CRUD (domains, axes, entity types, connection rules, tokens);
  shared IRI minting; seed data bootstrap; `set_value_cells`/
  `value_cells` (§20 ν tables).  Module layout (2026-09-25):
  `vocab.py` constants, `persistence.py` TriG load/save + migrations,
  `seed.py` ontology seeding — the last two composed as
  `RdfStore` mixins; `deps.py` the `?graph=` FastAPI helpers.
- **`packages/ui`:** session plumbing shared by all SPAs (2026-09-25)
  — `GRAPH_IRI`/`sessionParam`, `withParams`/`apiFetch`,
  `getStoreStatus`/`saveStore`, `useStoreDirty`.
- **`backend/main.py`:** FastAPI app mounting per-tool routers; SPA
  mounts table-driven (`_SPAS`, 2026-09-25); server starts and
  `/api/health` returns `{"status":"ok"}`.

## How to run

### Dev orchestrator (preferred)
```bash
cd /home/heinz/1_Gits/CAM14/ProMo14
./dev.sh start all        # backend :8000 + all app dev servers
./dev.sh start ontology   # one app — ensures backend, fresh-starts the app
./dev.sh status           # ports, PIDs, hub URL
./dev.sh sync             # other-machine pickup: pull + deps + build + start all
./dev.sh build equation   # rebuild an app's backend-served dist bundle (gitignored)
./dev.sh stop backend     # warns if the ontology store is dirty
```
`start` always kills whatever holds the port first (fresh code);
app starts *ensure* the backend but never bounce it (unsaved-store
safety).  Hub: `http://localhost:8000/`.

### Modeller (frontend)
```bash
cd /home/heinz/1_Gits/CAM14/ProMo14
npm install
npm run dev      # modeller on :3004
npm test         # all workspace tests
```

### Equation editor (backend)
```bash
cd /home/heinz/1_Gits/CAM14/ProMo14
uv sync

# run compile-space tests
uv run python -m backend.equation.test_compile_space

# start API server
uv run uvicorn backend.main:app --port 8000
```

### Equation editor (frontend)
```bash
cd /home/heinz/1_Gits/CAM14/ProMo14
npm install
npm run dev:equation  # Vite dev server on http://localhost:3002
```

## Status checkpoint — 2026-12-29

- **Validation:** `uv run pytest backend/ -x -q` — **856 passed**
  (including the 2026-12-29 R-DATA-26 conversion-validation
  regressions).
- **Data-layer migration front (2026-12-18 → 12-23):** methane EOS
  fully migrated to closure + species-keyed data artefact; library
  shadow constants dissolved into the foundation; first piecewise
  consumer (`closure-ocp-zhang`); species scheme seeded with mixture
  keys live; first system-subject artefact (`data-aa-podlaha1994`,
  cgs→SI conversion at transcription ruled 2026-12-23).  The
  subject-class ruling (species/mixture vs system/device vs
  subject-free) is settled; see `docs/data-status.md`.
- **Internal-ID correctness pass (2026-12-24):** single mint
  authority (R-EQ-22, amending R-EQ-11) — write paths never honour
  client-supplied ids; monotonic numbering via persisted
  `promo:idHighWater`; `declare_vocabulary` self-maintaining both
  ways.  Design review 2026-12-24 closed with 833 passed baseline
  and its two rulings implemented same day.
- **Critical path:** the **unit-baked closure conversion
  migration** — complete 2026-12-29 (R-DATA-26: explicit
  conversion algebra, exact seeded conversion constants,
  declared input-unit convention verified never performed).
  Machinery landed earlier the same day; the Podlaha mol/cm³
  line migrated in the evening (4 canonical `[N]` library
  quantities + 7 closure-scaled `[N]` quantities, Option B —
  no species axis; `inv(conv_*)` spelled in the output
  equations; regression guard
  `backend/data/test_podlaha_rdata26.py`).  Next:
  interpolated-closure binding, value-layer eviction migration.
  (Zero-jump curation diagnostic landed 2026-12-30 — see queue
  entry above; the mark is a per-equation curation act, currently
  unplaced anywhere in the data.)
- **Open design questions (unruled, first-consumer-driven):**
  runtime mechanism switching; initial-loading presence seeding;
  surface coverage `theta` classification; cross-domain foundation
  linking; derivative estimation from noisy data.  GUI per artefact
  class is a ruled direction (two surfaces) with the data surface
  unbuilt.
- **Deferred:** cross-artefact consistency review once all apps are
  operational; reaction-domain equations; multi-pin `usesSpecies`;
  R-EQ-15/16/17 copies until the first consumer; Legendre-layer gaps
  (`docs/legendre-machinery.md`); SHACL shapes at the publish boundary
  (ADR-006); behaviour-linker graphical assignment UI.
- **Records:** `docs/design-review-2026-12-24.md` is the latest
  audit; the 2026-12-18 end-of-day realignment handoff
  (`docs/session-handoff-2026-12-18.md` era) predates the data-layer
  migration front — `docs/data-status.md` carries that truth.
