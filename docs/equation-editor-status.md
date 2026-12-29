# Equation Editor — Implementation Status

**Last updated:** 2026-12-29 — **realigned to rulings through
2026-11-30, with selective amendments through 2026-12-29** (edit
rules: `docs/README.md` tier map).

## Current state

Backend and frontend are functional.  The parser, checker, compile
space, units, context protocol, and FastAPI service are implemented and
tested; the React + TypeScript + Vite frontend in
`apps/equation-editor/` is also implemented.

## Global structural consistency report (amended 2026-11-30)

`GET /consistency` is read-only over the selected artefact and pins. It
checks expression validity, units and index conformity, with
error/bound-scope/consistent categories, operand declarations and
authoring navigation.  Error rows carry `out_of_scope` findings when an
unresolvable operand's label is declared in another graph (misplaced
variable or missing pin), and a top-level `collisions` section flags
every scoped `(domain, label)` held by multiple distinct variable IRIs
with owning graphs — passive detection for collisions a pin change or
pre-guard data can introduce despite the write-path guard.  Since
2026-12-02 the report also carries `label_overlaps` — same label in
*different* domains: legal by design but treacherous for unqualified
references and label-keyed tooling — and variable writes return an
`X-Label-Overlap` header when the label exists in another network
(both advisory, non-blocking).  Context
edits invalidate the displayed snapshot. The signature-fix endpoint is
removed.

Since 2026-12-29 the backend report also carries a top-level
`unit_conventions` section (R-DATA-26).  It is passive curation
verification over the artefact's declared
`promo:inputUnitConvention` metadata and the conversion constants
harvested from ontology artefacts visible in the artefact's
resolution scope, including ontology forks.  Rows are
`undeclared-conversion` errors when conversion algebra uses a
scaled unit the artefact does not declare, `conversion-shape`
errors when a conversion constant appears outside the ruled
binary product shape, and `declared-unused` advisories when no
well-formed conversion equation uses a declared composition.
The valid shape is exactly one conversion constant — optionally
inside `inv(...)` — multiplied by one other variable with `*`;
forward and reverse spellings both pass because direction is
curation intent.  The check deliberately does not prove direction
or arithmetic correctness, and it never performs conversion.

Token exponent controls, propagation, forced membership, defaults and
advisories have been removed (§38). Connection membership remains explicit;
units, index checks and licensing remain in force. Existing vectors are
inactive stored metadata; no live declarations have been bulk-migrated.
Archive: Git tag `archive/token-signature-algebra`, checkpoint `bcbf22f`.

## Backend

| Component | File | Status |
|-----------|------|--------|
| Parser (recursive-descent) | `parser.py` | ✅ Complete — replaces ProMo13 TPG |
| AST nodes | `syntax.py` | ✅ Complete |
| Symbol table | `symbols.py` | ✅ Complete |
| Semantic checker | `checker.py` | ✅ Complete — units, indices, incidence |
| Compile space | `compile_space.py` | ✅ Complete — variable resolution, temp naming, hierarchy-aware |
| Context protocol | `context.py` | ✅ Complete — `EquationContext` + `DictContext` |
| Units | `units.py` | ✅ Complete — 8-exponent SI vector |
| Errors | `errors.py` | ✅ Complete |
| FastAPI service | `service.py` | ✅ Complete — `/parse`, `/check`, `/context`, `/variables` |

## API endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/equation/parse` | POST | Syntax-only parse; returns AST as JSON |
| `/api/equation/check` | POST | Parse + semantic check; returns units, indices, incidence |
| `/api/equation/context` | GET | Variables, indices, network tree for the selected graph's pin set |
| `/api/equation/consistency` | GET | Read-only global report over the selected artefact and pinned scope |
| `/api/equation/variables` | POST/PUT/DELETE | Variable CRUD in the selected artefact graph |

All endpoints accept `?graph=<iri>` (2026-09-17).  The context resolves
against the artefact plus its transitive `usesOntology` closure
(`RdfStore.resolution_scope`, R4); variable writes land in the selected
artefact graph and mint IRIs under `{graphIRI}#`; frozen version graphs
are rejected with 403.  Without `?graph=` the legacy dataset-wide scope
applies to reads; writes require an explicit editable `?graph=` (amended
2026-11-11).

## Tests

| Test file | Coverage | Status |
|-----------|----------|--------|
| `test_parser.py` | Parser syntax, precedence, error cases | ✅ Passing |
| `test_checker.py` | Semantic checks: units, indices, operators | ✅ Passing |
| `test_compile_space.py` | Variable resolution, network hierarchy, temps | ✅ Passing |
| `test_units.py` | SI unit vector arithmetic | ✅ Passing |
| `test_codegen.py` | Codegen: python/matlab/latex targets | ✅ Passing |
| `test_document.py` | LaTeX document rendering | ✅ Passing |
| `test_consistency.py` | Structural diagnostics, scoped/read-only checks, out_of_scope findings, collisions, shadows, id audit, unit-convention validation | ✅ Passing |
| `test_service.py` | Write-path guards: checkability 422, carried rhs, (domain,label) uniqueness 409 | ✅ Passing |
| `test_mutability.py` | Structural locks, domain moves, references, deletion | ✅ Passing |

The full backend suite passes **856 tests** (2026-12-29).  Equation
editor frontend tests (**12**) and the TypeScript/Vite production build also pass.

The ProMo13 corpus replay (73 expressions, 70/73 passing) has been
archived to `archive/test_corpus.py`.  The new regression baseline will
be expressions re-entered through the equation editor.

## Frontend

Implemented as a React + TypeScript + Vite app in
`apps/equation-editor/`.  It calls the FastAPI backend via
`POST /api/equation/parse` and `POST /api/equation/check`.

### Components

| Component | File | Purpose |
|-----------|------|---------|
| `VariableEditor` | `components/VariableEditor.tsx` | Direct port-variable editor — currently unreferenced (kept for the debug context popup). |
| `DependentVariableEditor` | `components/DependentVariableEditor.tsx` | Unified foundation/dependent creation; manual or derived signature, Check, LaTeX preview, and result panel. |
| `VariablePalette` | `components/VariablePalette.tsx` | Variable list grouped by network — filter box, collapsible groups, alphabetical sort (2026-09-20); click to view details, `×` to delete with cascade impact. |
| `VariableTable` | `components/VariableTable.tsx` | Sortable/filterable repository browser in the main pane; expandable rows show a variable's equations (2026-09-20). |
| `ExpressionInput` | `components/ExpressionInput.tsx` | Operator/function buttons and keyboard input. |
| `LaTeXPreview` | `components/LaTeXPreview.tsx` | Rendered expression with index subscripts. |
| `ResultPanel` | `components/ResultPanel.tsx` | Check result with units, index structure, incidence, and candidate suggestions on error. |
| `EquationList` | `components/EquationList.tsx` | Saved dependent equations. |
| `ContextEditor` | `components/ContextEditor.tsx` | JSON editor for variables, indices, and the network tree (debug popup). |

### Features

- Unified **New variable…** dialog: foundation (manual signature, no RHS)
  or dependent (signature derived from Check); either may be connectable.
- Membership-only **Connection networks** controls, independent of units
  and expressions; no exponent picker or forced token suggestions.
- Foreign references continue to lock units and indices. An existing
  variable's own defining equations alone do not lock them.
- Domain / network tree selection.
- SI unit vector entry.
- Index structure selection with `short_name` display.
- Single **Check** action that parses then semantically checks the RHS.
- Inline parser / checker error display with candidate suggestions.
- LaTeX preview with index subscripts.
- Save and reload checked equations.
- Debug equation context (JSON) popup.
- Index records carry optional `sub_index_of` / `selector` fields
  (2026-09-20, BL doc §16) — plumbed through `IndexIn`, context
  serialization, check-time `Index` construction, and the frontend
  `Index` interface.  Seven arc sub-indices are seeded (`A_mass`,
  `A_energy`, `A_diff`, `A_conv`, `A_heat`, `A_rad`, `A_work`); the
  checker treats them as plain distinct indices.
- **Multi-axis classifications (2026-09-24):** `/context` serves
  `axes` + `domains`; `AxisClassifications` (`axisClassifications.tsx`)
  renders one dropdown per applicable axis (resolved via domain
  ancestry) in all three variable editors.  Variables round-trip a
  `classifications` map (axis IRI → term IRI → `promo:axisValue`) —
  the only stored classification; no flat `promo:variableClass`
  literal exists (amended 2026-12-07 — an earlier note here claimed a
  derived-on-save legacy literal; that function never survived the
  axis migration).  `hiddenAxes` prop hides axes that are structural —
  `determination` is hidden on port variables (port-ness is the
  `port_variable` flag, not a pick).
- **Axis merge (2026-09-24):** physical axes are `determination`
  {constant, variable} + `function` {…, parameter} — `variability`
  dissolved, `port`/`derived` dropped as terms (structural: flag +
  equation presence).  Parameter is a *function* term — a
  characteristic value in a function, often embodying an assumption.
- **Domain tree fix (2026-09-24):** `NetworkTreeSelect` rendered
  root's children twice (nested + top-level); now computes true roots.
  `maxHeight` prop added (editors pass 220).
- **SPA caching (2026-09-24):** `_spa_index` serves `index.html` with
  `Cache-Control: no-cache` — a stale cached index 404'd the hashed
  bundle after rebuilds (blank page).
- **Editor header layout (2026-09-24):** two-row header in both
  variable editors — title + actions on top; domain tree left,
  Name/LaTeX/axis dropdowns stacked right with aligned fixed-width
  label cells (`FIELD_LABEL_STYLE`).
- **Variable selection and validation UX (2026-09-25):** palette chips
  show bare labels under their network headings; groups sort by relevance
  to the expression domain, filtering also matches network names, and
  insertion qualifies foreign variables as `network!label`.  Disabled
  Accept/Add actions now show the blocking reason inline.  Check requests
  omit an invalid unnamed draft LHS, and non-2xx/FastAPI validation bodies
  are converted to readable result-panel errors instead of a blank “Error”.
- **KaTeX/LaTeX normalization (2026-09-25):** preview and backend emit
  standard commands (`\arcsin`, `\arccos`, `\arctan`, `\sqrt`, and
  `\left|…\right|` for `abs`) rather than undefined macros.  Raw LaTeX
  aliases normalize unbraced subscript runs (`F_conv` → `F_{conv}`;
  `\hat{m}_conv` → `\hat{m}_{conv}`) consistently in preview, codegen,
  and the printable variable table; already braced `_{…}` and escaped
  `\_` remain unchanged.
- **Focused domain/role correction (updated 2026-09-26):** role
  classifications remain editable while referenced.  Domain membership now
  uses the safe refactor plan below rather than locking whenever a foreign
  equation exists.  Units and index structures remain usage-locked.  Legacy
  variables with an empty `classifications` map show an explicit warning and
  editable blank role selectors; roles are not guessed from the lossy legacy
  class.
- **Derived LaTeX aliases (2026-09-26):** all live variable editors offer a
  non-destructive `Use …` suggestion derived from the variable label
  (`rho` → `\rho`, `rho_gas` → `\rho_{gas}`, `T_wall` → `T_{wall}`).
  Explicit aliases remain user-owned; when no alias is stored, frontend
  preview, backend codegen and printable documentation derive the same
  unstored default.
- **IRI-backed domain membership (2026-09-26):** variables, equations and
  indices carry authoritative `domain_iri` / `promo:inDomain` links.  The
  legacy `network` string remains as the readable domain name and equation
  qualifier.  Reads prefer the IRI link; writes validate the IRI/name pair.
  The root domain is now `universe` (`domain_universe`).  An idempotent load
  migration converts `domain_root`, `promo:name "root"`, legacy root network
  values, and network-only records; tracked ontology/library data are
  migrated.
- **Safe domain refactoring (2026-09-26):** a referenced variable's domain
  can be changed when the backend can preserve bindings atomically.  Its
  colocated defining equations move with it; editable foreign references are
  rewritten to `destination!label`, parsed and checked in a simulated
  destination context, and their incidence/LaTeX caches are regenerated.
  Moves are rejected with `409` before mutation when a reference is in
  another/read-only graph, cannot be qualified, changes another binding, or
  makes a defining equation invalid.  Units and index structures remain
  usage-locked.  The detail dialog reports the number of references that may
  be qualified.
- **Math-language semantic audit (2026-09-27):** the `.` AST/checker/UI name is
  now `IndexPreservingProduct`; the historical `diffSpace(expr)` function and
  gradient renderings are removed because differential space is an ontology
  index concept; and `sqrt` accepts dimensioned arguments only when every
  SI exponent is even. Parser, checker, codegen and frontend terminology
  are aligned, with regression tests.
- **Elementwise `inv` (2026-09-28):** `inv` is the index-preserving
  elementwise reciprocal — `inv(x[N]) -> [N]`, units invert. This matches
  the MultiDimVar runtime where reciprocal is realised as `1 ./ x`
  (`rdivide.m`); there is no `inv.m`. Checker rule renamed
  `scalar_inverse` → `inverse` with the scalar-only rejection dropped.
  Codegen emits `1 ./ x` for matlab/julia (`/` is mrdivide / matrix
  inverse in both runtimes), `1 / x` for python, `{x}^{-1}` for LaTeX;
  frontend help updated. Regression tests cover the indexed case.
- **Canonical expression persistence (2026-09-27):** checked trees convert to
  immutable operation-IRI expressions with ordered arguments and IRI-bound
  variable/index references. Checked equations are stored with
  `promo:rhsExpression` → `promo:Expression` / `promo:hasOperation` /
  `promo:hasArguments` (an RDF list) beside the `promo:rhs` source cache.
  Reads treat the canonical tree as authoritative and regenerate source with
  current labels; malformed or absent trees fall back to legacy `promo:rhs`.
  Domain moves and replacement/removal update or clear canonical subgraphs.
  `RdfStore.load()` migrates each checkable literal-only RHS in its graph's
  resolution scope and refreshes source/incidence/LaTeX caches. Grouping is
  source-only and is omitted from the semantic tree. The tracked data save
  migrated all 9 ontology equations and (as of 2026-09-28) **all 9 library
  equations — nothing literal-only remains**. The stale `root!` qualifier
  in `E_12` was rewritten to `universe!`; `E_13` (`Instantiate(n)`, LHS
  `no` class `state`) was removed under the initial-condition decision
  below — ICs are not model algebra.
- **Initial conditions (2026-09-28):** ICs never appear as equation-level
  bound slots — the `Instantiate`-as-IC pattern (LHS `parameter`, proto a
  state) was rejected: it confuses the type relation with the seed role
  and can't express computed ICs. Three regimes, following Modelica's
  `initial equation` model: (1) *bound IC* → a `promo:ValueCell` on the
  state, requested by the instantiator; (2) *computed IC* → an
  `eqclass_initialise` equation (holds only at t=0; may pin a state
  directly or secondary vars); (3) *implicit IC* (specifying secondaries
  that must be back-solved for the primary state) → the instantiator
  assembles the t=0 system — model equations at t0 + bound cells +
  initialise equations — and solves it numerically as a root problem;
  guesses are auto-requested (seeds derived, not declared). Steady-state
  start = zero all `TotalDiff` terms, no equations needed. IC *need* is
  derivable structurally from canonical ops — `TotalDerivative` and
  the bare running `DefiniteIntegral` `Integral(dx :: t in [to, t])`
  induce state needs; horizon forms are quadrature, and integrals over
  any other coordinate are direction-neutral content.
  `SolveRoot` is retired authored-direction content (R-EQ-20), so its
  residual guess hooks are vestigial machinery rather than a content
  contract (amended 2026-12-15, R-EQ-21).  Coverage = need vs supplied
  (cells + initialise equations). **Landed 2026-09-28:**
  `canonical.ic_targets` walks each bound equation's canonical RHS and
  `/api/instantiate/model` emits `ic_needs` — per `(var, kind,
  entity_type)` with `instance`, the inducing `equation`, and `status`
  `needed|supplied` (`supplied_by`: `initialise` equation on the var or
  bound value `cells`). An `initialise` equation may share a variable's
  LHS with `generic` ones — `hasEquation` is plural, the assignment
  sequence picks which run (`test_initialise_equation_may_share_lhs`).
  Runtime initial guesses likewise remain derived solver data, never
  authored content. A *computed* IC is an
  `initialise` equation (value cells carry values only) —
  expression-valued cells were **rejected 2026-10-28**
  (`docs/value-expression.md`: equations carry all relations,
  instantiation carries literal numbers only; amended 2026-11-10).
  The instantiation side landed since: `ic_targets` on the model
  report, `POST /api/instantiate/initial` (t0 assembly + solve),
  `initialise` emitters on all three targets, and the `steady_state`
  fix (amended 2026-11-10).  Checker/parser unchanged.  The class
  picker is done (2026-09-28, below).
- **Index uniqueness and binary reduction (2026-09-27):** every persisted or
  ad-hoc variable input must have an ordered index structure with no repeated
  IRI, and the checker retains the same invariant for all expression results.
  `ReduceProduct` is strictly binary again: its operands must share exactly one
  index, which is removed. Explicit reduction-index syntax is not part of the
  language.

## Pending items

- **Control interfaces:** normalised, dimensionless signals are ruled.
  Transport-only actuation licensing is implemented via the ontology rule
  target constraint. Existing controller membership corrections and role
  display remain separate; broader information processing remains open.
- ~~**Scoped data ownership**~~ **Resolved (2026-11-20, `6b0afe3`):**
  the `p_term`/`V` cross-graph shadow copies were caused by POST/PUT
  writing the full record into the request *scope* graph rather than
  the subject's owning graph — fixed by `_write_graph` owner
  resolution (IRI-home preferred among editable owners) with
  regression tests; stale copies removed, zero dead refs.  Remaining
  cosmetic only: `ontology#V_6`/`ontology#E_2` IRIs name ontology
  while their records live in library — harmless namespace mismatch.
  The global report is scope-relative,
  not a cross-artefact integrity audit — its `collisions` section (2026-11-30)
  flags same-scope duplicates, but coexisting copies in *unpinned* graphs
  (e.g. draft vs frozen versions of one artefact line) are legitimately
  invisible to it.
- ~~**Indexed `inv` decision (next)**~~ **Done (2026-09-28):** `inv` is
  index-preserving elementwise reciprocal; stale `root!` qualifier in
  `E_12` rewritten to `universe!`.
- ~~**`E_13` / initial conditions**~~ **Done (2026-09-28):** decided —
  initial conditions (and root-solver guesses) are *not* model algebra:
  see "Initial conditions" below. `no` + `E_13` deleted; `Instantiate`
  remains a pure typed bound slot; `eqclass_initialise` added to the
  seed foundation (foundation-migrated on reload, deterministic IRI;
  `SEED_FLOOR` → `2026-09-2`).
- ~~**Equation-class picker**~~ **Done (2026-09-28):**
  `/api/equation/context` now returns `equation_classes` (the seeded
  `promo:EquationClass` nodes — iri, label, parent); the dependent-
  variable editor shows a class select (default `generic`, `instantiate`
  excluded — it is pinned automatically on an `Instantiate` RHS).
  **Storage is now IRI links:** `promo:equationClass` was written as a
  bare literal (`"generic"`); `add_equation` resolves IRIs/`promo:`
  prefixes/known labels to the class node at the write funnel
  (`_equation_class_ref`), so existing records upgrade on re-save and
  `Instantiate` auto-classification lands `eqclass_instantiate`.
  Display sites map IRI→label via `equationClassLabel`
  (`variableUtils.ts`); legacy literals pass through unchanged.
  Tests: `test_equation_class_writes_iri`,
  `test_context_exposes_equation_classes`.
- ~~**ν→codegen wiring**~~ **Already wired (verified 2026-09-28):** the
  ν channel was landed earlier — `/api/instantiate/code` passes
  `store.value_cells` into `plan()` (`ParamSlot.values`), which expands
  cells over each binding's element sets; all three dialects render
  `p.values` as array literals (missing cells → NaN), falling back to
  `par[...]` lookups only when no table exists.  Indexed-table tests in
  `test_builder.py`; no gap remained.
- ~~`RdfContext` reads only the seeded `ontology_graph`.~~ **Done
  (2026-09-15):** `RdfContext` reads all named graphs in the dataset
  (ontology graph + var/expr graphs) using the ProMo14 vocabulary
  (`promo:Variable`/`promo:Index`, `promo:hasEquation`,
  `promo:unitVector`).  The network tree is built from
  `promo:Domain`/`promo:parent` with `universe` as the real root and cycle
  breaking.  Ontology `indexClass` source kinds (node/arc/...) map to
  the checker's `index`/`block_index`.  The legacy v8 loader
  (`backend/core/loader.py`) and all legacy vocabulary handling were
  removed — archived to `archive/loader.py`.
- ~~Wire the frontend to the real ontology graph store~~ **Done:** the
  frontend already calls `GET /api/equation/context`; verified
  end-to-end (variable create → context → `/check` infers units).
- ~~`?graph=` session param~~ **Done (2026-09-17):** `api.ts` reads the
  hub's `?graph=<iri>` once and appends it to every call; the backend
  scopes context to the artefact's pin set and writes to the artefact
  graph.
- ~~Persistence UX: variables created via POST live in memory until the
  ontology's Save / `POST /save` — dirty-state handling still pending.~~
  **Done (2026-09-18):** store-global dirty tracking (middleware flags
  `RdfStore.dirty` on successful mutations; `GET /api/ontology/status`);
  header shows "● unsaved" badge + a Save button calling
  `POST /api/ontology/save`; `beforeunload` warns on tab close.
- ~~Code generation targets (Python, Matlab, LaTeX).~~ **Done
  (2026-09-18):** `backend/equation/codegen.py` renders the `Checked`
  tree (per-node index IRIs drive `tensordot` axes / `einsum` labels);
  `POST /api/equation/generate` (same context contract as `/check` +
  `target`); code targets name variables by `internal_id`, LaTeX by
  label + index subscripts; `total_diff`/`par_diff`/`fsolve` emit named
  helpers the runtime must supply.  UI: target select + code view in
  `DependentVariableEditor` after a successful check.  37 tests in
  `test_codegen.py`.
  - **Matlab** targets the `MultiDimVar` library (Einstein notation):
    `einsum(a,b)` for index-preserving/expand products,
    `einsum(a,b,{'N'})` for contraction,
    `reducesum`/`reducemult` for index reductions — all
    keyed by index `internal_code` labels.  The library is vendored at
    `runtime/matlab/@MultiDimVar` (from CAM13 `static_assets`; see
    `runtime/matlab/README.md`).
  - **Python** is provisional NumPy/SciPy — no operator runtime exists
    yet (old-ProMo's `python_simulation` helpers: `IndexSet`,
    `khatriRao`, `blockReduce`).  Whole-simulation codegen is
    post-instantiation work, not per-expression.
- ~~Printable LaTeX documentation (variables + equations).~~ **Done
  (2026-09-18):** `GET /api/equation/document` renders a landscape
  article via Jinja2 (`backend/equation/templates/document.latex`,
  ported from old-ProMo `EquationEditor_v01` templates — single-file
  variant).  Variables table (symbol, label, doc, type, units, eq
  cross-refs) + equations table (`lhs := rhs`, doc, layer), sectioned
  by network, hyperlinked `v:N`/`e:N`.  Each RHS is re-rendered through
  parse→check→latex; cached `rhs_latex`/verbatim fallback.  UI:
  "LaTeX doc" header link.  5 tests in `test_document.py`.  `jinja2`
  added to backend deps.
  - **PDF output (2026-09-22):** `?format=pdf` compiles the `.tex`
    server-side via `document.py compile_pdf` — pdflatex ×2 in a temp
    dir (hyperref/TOC settle on pass 2), `-no-shell-escape`, 90 s
    timeout; `PdfCompileError` returns the `!`-error log tail as a 500
    plain-text body.  Requires TeX Live on the host (dev machines have
    it); `?format=tex` remains for source.  UI: "PDF doc" + ".tex"
    header links — the PDF opens in the browser's built-in viewer.
    2 compile tests (skipped without pdflatex).
    **Capability gating:** `GET /context` reports
    `capabilities: {pdf: bool}` (`document.py pdf_available` =
    `shutil.which("pdflatex")`); the "PDF doc" link renders only when
    true, so TeX-less hosts degrade silently.  Docker: the default
    image has no TeX — build with `--build-arg WITH_TEX=true` to
    install `texlive-latex-base` + `-recommended` (~400 MB).
  - **Vendored assets:** `templates/resources/` holds old-ProMo's
    `defs.tex`/`defvars.tex`/`header.tex`/`automata_tables.tex`
    (RepositoryInfrastructure) — `\input` lines are inlined by
    `document.py` so the served `.tex` compiles standalone.
    `templates/legacy/` keeps the unported sources (equation-list
    variants, `template_main.python`, compile scripts) for reference.
- ~~Underscore in surface names breaks LaTeX.~~ **Fixed (2026-09-20):**
  sub-index `internal_code`s like `A_heat` landed raw inside `_{...}`
  → double-subscript error (KaTeX preview + `.tex` compile).  Surface
  names are atomic, not math, so `_` is escaped to `\_` at emission:
  `codegen.tex_escape` (var subscripts, `\sum`/`\prod`/reduce indices),
  `document.py` `_var_symbol` + `{{ net|tex }}` on `\subsection` titles
  (network names hit text mode there), frontend `latex.ts` `texEscape`
  (subscripts + unresolved Var fallback).  Matlab/python keep raw
  aliases.  Regression tests in `test_codegen.py`/`test_document.py`.
- ~~Equations persistence into `VariableRecord.equations`.~~ **Done
  (2026-09-18):** the chain already existed — `saveVariable` sends the
  equation dict, `add_variable_dict`→`add_equation` writes
  `promo:Equation` + `hasEquation`, `_variable_equations` reads them
  back.  The one blocker: `EquationRecord.rhs_latex` was `str` and
  rejected the frontend's `null` → 422 on every equation save; now
  `Optional[str]`.  Verified end-to-end: equation round-trips and
  renders in `/document`.  ~~Polish item: frontend uses
  `E_${Date.now()}` internal IDs — sequential `E_N` minting would be
  cleaner.~~ **Done:** the frontend mints sequential `E_N` (amended
  2026-11-10).
- ~~Index short-name capitalisation (arc→A, node→N, …).~~ **Done
  (2026-09-18):** seed indices in `graph_store.py` now use `S`/`N`/`A`
  (species/node/arc); persisted `data/ontology.trig` migrated —
  `shortName` + `internal_code` alias: arc→A, node→N, reaction→Q,
  species→S.  `internal_code` is the expression-language surface token
  *and* the LaTeX subscript / Matlab label — matches the
  `demoContext.ts` convention which already used capitals.
- ~~Per-variable LaTeX symbol (`latex` alias).~~ **Done (2026-09-18):**
  `promo:latex` stores a raw-LaTeX symbol per variable (the
  `internal_code`/`latex`/`matlab` alias predicates were already
  schema-supported — `_aliases()` reads them, `_add_aliases` writes
  them).  UI: "LaTeX symbol" field in `VariableWizard` (port step),
  `VariableEditor`, `DependentVariableDialog`, and `DependentVariableEditor`
  (draft variable carries `aliases.latex` through check/generate/accept;
  the preview resolves the draft LHS); editable field in the `App.tsx`
  variable detail modal (re-POSTs the variable).  Renderers: frontend
  `latex.ts` `Var` case uses `aliases.latex` verbatim; backend codegen
  `_var_name` + `document.py` `_var_symbol` prefer the alias over
  `\mathit{label}`.  `add_variable_dict` clears the direct-alias
  predicates before writing → replace semantics (clearing the field
  removes `promo:latex`).
- ~~`Instantiate(expr, shape)` unit-borrowing form.~~ **Redesigned
  (2026-09-19, ADR-008):** `Instantiate(proto)` — single `Var`
  argument, valid only as the entire RHS.  Declares the LHS variable
  as a new *instance* of the prototype: inherits the prototype's units
  and index structure, incidence is empty (type-level reference, not a
  value dependency), LHS class enforced to `constant`/`parameter`
  (checker + restricted class dropdown in `DependentVariableEditor`,
  defaulting to `parameter`).  Codegen renders a parameter placeholder
  (`V_x = None  # parameter: instance of V_t`); LaTeX renders
  `lhs := \mathrm{inst}(proto)` — the instance's symbol is the user's
  latex alias.  Saving writes `promo:instanceOf` → prototype IRI and
  auto-classifies `equation_class = "instantiate"`.
- **Universal constants (ADR-008):** `zero`, `one`, `half` seeded in
  the ontology (domain `universe`, class `constant`) with pre-bound
  `promo:value` (`0`/`1`/`0.5`) and latex aliases — permanent,
  non-deletable in the palette (shown with a `=value` badge).
  `RdfStore._seed_constants` is idempotent and also runs from `load()`
  as a migration for pre-existing `ontology.trig`.  Codegen inlines
  `promo:value` when present (`half . M` → `0.5 * V_3`); unbound
  parameters keep their `V_N` slot until the instantiation stage.
- **Checkability and name uniqueness (2026-11-30):** a save may only
  *record* an equation when every operand resolves (lower-triangular on
  the write, not the dependency graph): a new or edited uncheckable rhs
  422s the whole save; an unchanged rhs is carried and can never fail a
  save it did not touch.  Variable writes (create, rename, domain move)
  409 on a `(domain, label)` collision anywhere in the artefact's
  resolution scope.  Report-side, `out_of_scope` findings name the graph
  + IRI where an unresolvable operand's label lives, and the `collisions`
  section passively flags scoped duplicates introduced by pin changes or
  pre-guard data.  Doc-prose Unicode coverage completed for pdfLaTeX
  (`∝`/`√`/`½` were the last unmapped glyphs).
- **Variable-definition UX (amended 2026-11-11):** **New variable…**
  opens `DependentVariableEditor` with remembered foundation/dependent
  mode, domain and classifications. Foundation exposes units, indices
  and token declarations without an expression panel; dependent derives
  its signature from Check. Both expose **Port (connectable)**. Names
  remain case-sensitive, lexer-validated, and collision-checked; variable
  identity is the server-minted internal-ID IRI, not the label.
- LaTeX→image cache (deferred, noted 2026-09-18): old-ProMo rendered
  per-variable/equation PNGs (`V_N.png`/`E_N.png`, standalone .tex →
  latex → pnglatex.bash) into the ontology's LaTeX dir, invalidated by
  PNG-mtime vs. record `modified`.  ProMo14 renders previews client-side
  via KaTeX, so a server cache is only needed for Konva canvas images,
  external embedding, or full-LaTeX macros KaTeX can't do.  When
  opportune: `GET /api/equation/png/{internal_id}` → codegen latex →
  standalone tex → latex/dvipng (or vendored pnglatex.bash) → cache
  keyed by internal_id + `modified`; consider SVG over PNG.
- RDF vocabulary finalization for equations, operators, variables.
- External-IRI links on variables (noted 2026-09-22): old-ProMo could
  link a variable to external IRIs (e.g. QUDT quantity kinds, external
  ontology terms).  Needs a predicate choice (`promo:seeAlso` /
  `owl:sameAs`-style), a field in the variable schema
  (`VariableIn`/`add_variable_dict`), and a UI affordance in the
  variable detail modal.

## How to run

### Backend

```bash
cd /home/heinz/1_Gits/CAM14/ProMo14
uv sync

# Run equation tests
uv run python -m backend.equation.test_compile_space

# Start API server
uv run uvicorn backend.main:app --port 8000
```

### Frontend

```bash
cd /home/heinz/1_Gits/CAM14/ProMo14
npm install
npm run dev:equation  # Vite dev server on http://localhost:3002
                      # (amended 2026-11-10; :3001 is the ontology editor)
```

The dev server proxies `/api` to `http://localhost:8000`.
