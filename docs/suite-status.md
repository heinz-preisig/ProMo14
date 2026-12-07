# ProMo Suite — Implementation Status

**Last updated:** 2026-10-28 — **realigned to rulings through
2026-11-10** (edit rules: `docs/README.md` tier map).

## Summary

| Module | Backend | Frontend | Tests | Status |
|--------|---------|----------|-------|--------|
| Hub + Catalogue | `GET /api/catalogue`, `POST /new`, `POST /fork`, `PUT /pins`, `DELETE /artefact` | `backend/static/hub.html` at `/` (served no-cache) | covered by service tests | **Working** — artefact lines, pin kinds with editor (four editable + `usesModel` derived from `refersTo`, amended 2026-11-10), fork, open-in-app, delete with reference check |
| Ontology Editor | `RdfStore` + `RdfContext` + full CRUD + seed data + rule resolution + versioning (`freeze_version`, publish/export) | React UI with all v1 tabs + Publish button | TypeScript + Vite build pass | **v1 verified end-to-end**; `?graph=` session param wired |
| Equation Editor | Parser + checker + canonical RDF persistence + codegen + LaTeX document; `?graph=` pin-scoped context + artefact-graph writes; §18 mutability guard | React + TypeScript + Vite app | 198 equation tests; 524 backend tests total (amended 2026-11-10, was 428) | Backend and frontend functional; indexed powers retain exponent indices; Python/Julia dense axis alignment |
| Behaviour Linker | Assignment CRUD, `POST /evaluate`, `POST /move` (§21 move-based closure engine) | Working SPA (:3003), serialized move requests + output roles | closure and service tests | Canonical move-based selections, provider-cone pruning, explicit outputs and unconsumed-tip validation |
| Modeller | `GET`/`PUT /api/modeller/model` (ADR-007), `GET /behaviour-entity-types` | Phases 1–4 partial | 35 unit tests | Core editing + persistence working; ontology-backed catalogue + rule resolver live; §20 species gestures, capability-gated server-side; palette filtered to entity types with closed assignments |
| Species | `GET`/`PUT /api/species/species` | `/species` SPA (:3005) | covered by service tests | Named reaction schemes: components, allocations, reactions |
| Shared (`packages/semantic`) | — | Contracts + placeholder | builds + tests | Placeholder implementations in place |
| Shared (`packages/ui`) | — | `GRAPH_IRI`/`sessionParam`, `withParams`/`apiFetch`, `useStoreDirty`, store status/save fetchers | `tsc` clean | Single source for session plumbing — apps re-export from `./api` (2026-09-25) |
| Shared (`backend/core`) | `RdfStore` (versioning, frozen guard, resolution_scope, value cells), catalogue, full ontology CRUD, `deps.py` graph-selection helpers | — | — | `graph_store` split into `vocab`/`persistence`/`seed` mixins (2026-09-25); legacy loader archived to `archive/loader.py` |
| Model Reuse | `refersTo` persistence + occurrence-path instantiation in `service.py` | Referenced composites (read-only ref view, strict §33 boundary), copy/reference insert, extract/dissolve, phantom ports | service + automaton tests | **Landed 2026-11-08/10** (amended 2026-11-10) |
| Instantiation | resolver + builder + scheduler + `/model`, `/code`, `/species-distribution`, `/values`, `/initial` | value-cell editor, fill editing, coverage/problem badges and t=0 solve UI (:3006; hub backend path) | `test_builder.py` + distribute/fbuilder tests | §15–16, §19, §20 working end-to-end; deps resolved from `usesLibrary`/`usesAssignment` pins |
| Code Generation | `plan()` + python/julia/matlab emitters via `GET /api/instantiate/code`; `POST /code/export` + `GET /code/bundle` + run scripts | — | emitter + execution tests | Derivative function + `initialise` for all three targets; `emit_common` dialect walker; `test_01` emitted code **verified executing** on all three (2026-11-04/05; `_Matlab.permute` still unimplemented — amended 2026-11-10) |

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
    7 arc sub-indices).  `add_domain`/`add_connection_rule` use replace
    semantics for `hasToken`/`sharedTokens`.
  - Seeded structure (2026-09-20): transport entity tree grouped by
    token (`mass_transport` {diffusion, convection}, `energy_transport`
    {heat, radiation, work}); arc sub-indices via
    `promo:subIndexOf`/`promo:selector`; `particulate`|`continuum`
    regime grouping atop both scale trees; two-tier seed contract
    (initial-state vs floor migrations, core graph only).  Design:
    BL doc §16–17.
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

- **Design:** In progress.  Design discussion started 2026-09-13 — see
  `docs/behaviour-linker-design-discussion.md`.  Core mechanic defined:
  BL reads ontology + var/expr bipartite graph, user selects
  state-defining equation, RHS variables resolved recursively.  Key
  principles: ontology tags are hints, BL selections are bindings; state
  is emergent (structural property of equation subgraph); transport
  system has no state.  Open questions remain on unit of selection,
  assignment artefact, interface definitions, and graphics.
- **Backend:** `backend/behaviour/` — `PUT`/`GET
  `/api/behaviour/assignment` writes/reads `promo:BehaviourAssignment`
  resources in the artefact's `<iri>/assignments` graph; the closure
  evaluator stamps `closed`/`state_variable`.  `test_closure.py`.
- **Frontend:** `apps/behaviour-linker/` — working guided-resolution
  SPA (:3003): state/stateless base-equation picker, computation
  sequence with reorder, frontier suggestions, unresolved-inputs
  panel with per-variable candidates/markings, roles + problems
  panels, printable LaTeX, unsaved indicator.  Modularised into
  components + `useBehaviourLinker` hook; role-only (equation-less)
  assignments may close (2026-09-29).  See
  `docs/behaviour-linker-status.md`.
- **Next:** graphical assignment interaction; equation-eligibility
  hints from regime/scale.

### Instantiation & code generation

- **Backend:** `backend/instantiate/` — the §15–16/§19/§20 pipeline:
  `resolver.py` (sub-index membership), `fbuilder.py` (signed
  incidence `F[N,A]`), `distribute.py` (§20 species fixpoint → `S`
  and `K` element sets — reaction index renamed `q`→`K` 2026-11-12,
  corrected here 2026-12-07), `builder.py` (per-entity-type variable
  bindings: local/parameter/constant/port/incidence), `scheduler.py`
  (levels + algebraic loops), `plan.py` + `emit_common.py` (the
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
- **Next:** reaction-domain equations.  (ν→codegen and the
  value-cell editor landed 2026-09-24/28 — `ParamSlot.values` →
  shaped array literals in all three dialects; `ValuesCard` +
  `SolveCard` in the instantiation app.)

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

## End-of-day checkpoint — 2026-10-28

- **Behaviour Linker:** §21 move engine and explicit output roles are
  implemented; stored assignments audited and re-saved via the API.
  Outputs reach the Python, Julia and Matlab code-generation channels.
- **Indexed powers:** checker indices are the ordered union of base and
  exponent indices. `Product(a[S] ^ alpha[Q,S], S)` retains `[Q]`.
  Python/NumPy and Julia align dense operand axes for powers and
  index-preserving products; Matlab uses label-aware `MultiDimVar`.
- **Instantiation:** literal value cells, wildcard/sub-index fills,
  coverage badges, fill editing, per-binding problem badges and t=0 solve
  UI are implemented. `/model` runs `plan()` to surface fill problems.
- **Design boundary:** expression-valued cells were rejected and reverted.
  Equations carry relations; instantiation carries literal numbers only.
  Computed ICs belong in initialise-class equations.
- **Validation:** `uv run pytest backend/ -x -q` — **524 passed**
  (amended 2026-11-10, was 428);
  equation subset — **198 passed**. Dependency deprecation warnings remain.
- **Deferred:** cross-artefact consistency review once all apps are
  operational; reaction-domain equations and multi-pin `usesSpecies`
  remain follow-up candidates (composites/reuse landed 2026-11-08/10;
  direction-aware donor selection done 2026-10-29 — amended
  2026-11-10).
- **Handoff:** `docs/session-handoff-2026-10-28.md` records implementation
  details, decisions and the pickup queue.
