# Design review — 2026-12-07

**Status:** working document for the 2026-12-07 alignment session.
Audit range `aa550da..310acbe` (82 commits, 2026-11-30 → 2026-12-06).
Baseline: `uv run pytest backend/ -x -q` — **663 passed** (warnings:
rdflib deprecations only).  Method: full read of `rules.md` +
`design-principles.md` + all Tier B/C living docs; every finding
verified against backend code and commit-range diffs before inclusion.

Resolution tracking: each finding carries a checkbox — ticked when the
fix lands, with the commit noted.  Items marked *(ruling)* need a user
decision; the rest are mechanical.

---

## 0. What is well-aligned

The normative core is healthy: `rules.md` and `design-principles.md`
are current through 2026-12-06; the BL §61 presence/activation rulings
landed consistently across `concepts-and-architecture.md`,
`what-am-i-authoring.md`, `species-status.md` and
`cell-01-design-draft.md`; the provenance docs match the implementation
exactly; §19 differentiation (R-EQ-12..17) is documented where built;
the purge is honestly recorded in the principles gaps.  Enforcement
paths exist wherever machinery exists.  The findings below are drift,
not rot.

---

## 1. False statements in living docs

### F1 — `_class_from_classifications` / legacy `variableClass` — stale in two living docs  [high]

- [x] `docs/equation-context-contract.md` §4 claims the legacy
  `variableClass` literal "is derived on save
  (`_class_from_classifications")".  **Verified false:** no such
  function exists anywhere in `backend/`; the flat `promo:variableClass`
  predicate was removed — `ontology-data-model.md` §3.2 documents the
  removal and the derived `Variable.type` display tag;
  `backend/instantiate/test_builder.py:2523` comments "no flat
  variableClass literal exists anymore".  **FIXED 2026-12-07.**
- [x] Same doc, §3/§4: the RDF-backed production `EquationContext`
  provider is described as *future work* — `RdfContext` has been the
  production provider since 2026-09-15 (`?graph=` scoping, resolution
  scope, canonical trees).  The contract doc is unmaintained since
  mid-September yet is cited as the seam reference from
  `equation-editor-overview.md` and `ontology-editor-overview.md`.
  **FIXED 2026-12-07 — §2/§4/§5/§6 rewritten as-implemented
  (DictContext posted-snapshot vs RdfContext production), realignment
  header added.**
- [x] `docs/equation-editor-status.md` (~line 133, "Multi-axis
  classifications (2026-09-24)" bullet) repeats the same false
  `_class_from_classifications` claim — in a doc realigned through
  2026-11-30.  **FIXED 2026-12-07.**

**Fix shape:** rewrite `equation-context-contract.md` §3–§4 to describe
the production provider as-implemented (RdfContext, resolution scope,
canonical-expression reads) and delete the derivation claim in both
docs; classification is purely axis-based, `Variable.type` a derived
display tag.

### F2 — port-variable "foundation" model superseded but still taught  [high]

- [x] `docs/suite-overview.md` §3: "Port variables are the foundation…
  have **no defining RHS expression**", and a variable-class list
  including *transport* — not even a function-axis term (the term is
  `flow`; verified against `seed.py` `seed_axis("function_physical")`).
  Superseded by the §34 determination/port-ness orthogonality and the
  port-defining-equation amendment, both carried correctly in
  `ontology-data-model.md` §3.2.
- [x] `docs/equation-editor-overview.md` "Core modelling concepts"
  repeats the same two claims — contradicting its own workflow section
  ("Port-ness is independent… amended 2026-11-11, §34").  Internal
  contradiction within one document.  *(ruling: the rewrite of the
  conceptual framing is a presentation decision, not just staleness)*

  **RULED 2026-12-07 (user): the conflation was terminological — two
  concepts shared one name.  "Fundamental variables" now names the
  bipartite-graph leaves (no defining RHS; `U, n, V, S` for
  thermo-dependent physics — `T`/`p`/`μ` derive from `U(S,V,n)` — plus
  constants/parameters as input leaves); "port variable" is reserved
  for the model-topology exchange sense.  User amendment folded in: a
  state is *never ported* between physical entities (it is the
  capacity's accumulation) — at most *read* across a contact through
  the reference-carrier channel.  FIXED: new `design-principles.md`
  §24 carries the ruling; both teaching texts rewritten (multi-axis
  classification corrected alongside; `equation-editor-overview`'s
  "no re-checking" line aligned with the §4.5 correction); no
  backend/vocabulary change — the predicates already meant only the
  exchange sense.**

### F3 — `label_overlaps` never landed in living docs — R-PROC-2 violation  [medium-high]

- [x] Commit `d0223f4` (2026-12-02) added the consistency-report
  `label_overlaps` advisory section and the `X-Label-Overlap` write-path
  warning, with regression tests.  Documented **only** in
  `session-handoff-2026-12-02-charge-07.md` (Tier A).  Verified absent
  (grep) from `design-principles.md` §15 — which enumerates the report's
  other sections (`out_of_scope`, `collisions`) in detail — and from
  both equation-editor docs.  A user-visible report section and
  write-path warning no living doc mentions.  **FIXED 2026-12-07 —
  added to principles §15 + equation-editor overview §report +
  equation-editor status.**

**Fix shape:** add the `label_overlaps` section + write-path warning to
principles §15 (beside `collisions`) and to the equation-editor
status/overview report descriptions.  Retroactive R-PROC-2 repair.

### F4 — `usesDataSource` missing from pin-kind enumerations  [medium]

- [x] `rules.md` **R-ART-1** pin list omits `usesDataSource` — ruled
  into the pin discipline by R-DATA-5 (2026-12-03) and implemented:
  `resolution_scope` traverses it (`backend/core/graph_store.py:175`),
  the catalogue reads/writes it (`catalogue.py:107,207`).
  **FIXED 2026-12-07.**
- [x] `design-principles.md` §6 — same enumeration, same omission.
  **FIXED 2026-12-07 (incl. a note on when it joined).**
- [x] `versioning-and-session-design.md` artefact-type list (amended
  2026-11-10 for Species/Instantiation) lacks `promo:DataSource`.
  **FIXED 2026-12-07.**

Implementation is ahead of the normative docs — the enumerations are
the canonical statement of what a pin *is*.

### F5 — `species-status.md` value-cell storage uncorrected against R-DATA-11  [medium]

- [x] The doc presents "a species/reaction parameter's table lives in
  the **model artefact** as `promo:ValueCell` resources — values are
  model data" as design.  R-DATA-11 (ruled 2026-12-05, *before* this
  doc's 12-06 realignment) ruled reference+snapshot: "the model
  artefact never carries values".  The text accurately describes
  current implementation — but the migration-era framing is missing;
  the §61 realignment pass missed the R-DATA-11 implication for the
  value-cell section.  **FIXED 2026-12-07 — migration-era note
  prepended to the ν value channel section.**

**Fix shape:** amendment note marking current storage as migration-era
implementation against the R-DATA-11 target (not a rewrite — the data
layer is unbuilt).

### F6 — `ontology-data-model.md` self-contradictory scope note  [medium]

- [x] The preamble scope note says entity types, scales, connection
  rules, transport mechanisms and seed-floor content are *not covered*
  and points to `ontology-design-discussion-2026-09-11.md` as the
  current source — while §§3.1/3.2/3.7/5 of the same document cover
  exactly those topics.  Stale framing at the entry point of the
  data-model reference.  **FIXED 2026-12-07 — note rewritten (also
  repaired its literal `\n` formatting defect); §§1–2 marked as the
  historical record, §3+ as the live contract.**

### F7 — stale pending items / enforcement descriptions in status docs  [medium-low]

- [x] `equation-editor-status.md` pending item "Scoped data ownership"
  (V_10/V_23 shadow copies) — resolved 2026-11-20 in `6b0afe3`
  ("writes resolve owning graph — no cross-graph shadow copies",
  +regression tests).  Still listed as open inspection work.
  **FIXED 2026-12-07 — closed with the resolution record.**
- [x] `behaviour-linker-status.md` item 8 parenthetical: verified
  `_guard_token_consistency` (`backend/equation/service.py:1455`)
  enforces **only** `portVariable ⇒ carriesToken` (400).  The claimed
  "`tokenVector` without `carriesToken` → 400" and "`{member: 1}`
  defaulting" have no implementation.  (11-30 review left it as
  borderline; now verified false.)  The docstring at `service.py:1436`
  describes the same non-existent enforcement — code-comment drift.
  **FIXED 2026-12-07 — doc corrected.  Residual closed same day:
  the `service.py` docstring rewritten to describe the single
  enforced rule (`portVariable ⇒ carriesToken`) and cite R-TOK-3 /
  BL §38 for the removed algebra.**
- [x] `ontology-editor-status.md` "four idempotent migrations
  (`_seed_constants`, `_seed_scale_regimes`, `_seed_transport_mechanisms`,
  `_seed_arc_sub_indices`)" — `apply_seed_floor` now orchestrates ~9
  seed steps incl. `_seed_provenance_axes` (12-03), `_seed_coordinate`,
  `_seed_component`, `_seed_basis` (11-20+), `_seed_incidence_factors`,
  `_seed_equation_classes`; the named four do not match reality.
  **FIXED 2026-12-07.**

### F8 — `suite-status.md` a month behind realignment  [medium-low]

- [x] Realigned through 2026-11-10.  Drifted specifics: "7 tokens"
  (seed now mints 9 — 6 conserved + signal + observation/manipulation,
  `seed.py:62-88`); "`S` and `Q` element sets" (q→K renamed
  2026-11-12); no trace of the differentiation, provenance,
  conversion/entity-foundation chapters.  Test counts are dated
  point-in-time (acceptable).  **PARTIAL 2026-12-07 — token count and
  S/K corrected as selective amendments.  Residual closed same day:
  full realignment pass landed — summary table, seed-floor growth,
  BL §40/§41/§45 machinery, write-path enforcement, port-binding and
  solver-facing refinements, three new chapters (symbolic
  differentiation, provenance & external data, entity foundation),
  checkpoint refreshed to 2026-12-07 with 663 tests.**

---

## 2. Rules audit

### R1 — citation ambiguity: bare `§nn` collides across documents  [structural]

- [x] `rules.md`'s header says rationale lives in `design-principles.md`
  "(§ references below)", but several rules cite
  *behaviour-linker-design-discussion* sections bare: R-EQ-11 "(§58
  lesson)", R-INS-2/R-INS-3 "(§58 — …)", R-INS-1 "(§22 — Option A)",
  R-INS-8 "(§22 lumped-balance rulings)".  "**§22**" genuinely collides
  — principles' own §22 is thermal bookkeeping, not the intended
  occurrence/composition section.  The principles gaps narrative has
  the same pattern (`§41/§42`, `§45`, `§47`–`§57` bare) while §9
  correctly writes "**BL** §61".  **FIXED 2026-12-07 — full sweep
  both files; convention now stated in the rules.md header (bare §n =
  principles, BL §nn = discussion).  Two deeper defects surfaced and
  fixed: R-INS-8's target is BL §41 not §22, and the "§58" citations
  pointed at a principles gaps entry *mislabelled* as BL §58 — BL
  §58 is actually chemistry-per-occurrence (2026-12-06).  The gaps
  entry is relabelled "charge-5 implementation rulings" and the three
  rules now cite it there.**

**Fix shape:** reserve bare `§n` for `design-principles.md`, prefix
`BL §nn` for the discussion doc; sweep rules.md + principles.
Mechanical, no semantic change.

### R2 — enforcement, traceability, format  [clean]

- Every enforceable rule names its guard or test; R-MOD-10/11's missing
  enforcement is explicitly documented in §19 as landing with the
  states-inversion machinery; R-DATA-9..14 have no machinery yet
  (consistent with the file's own qualifier).
- Format discipline holds.  Exception: **R-MOD-6** packs ~6 separable
  rules (fixpoint; transport-only propagation; presence-derived
  direction-free activation; read-only visibility + side-aware writes;
  presence≠amount + initial loading; ν `[S,K]` parameter-class) into 10
  lines.  *(ruling: split or leave — recommendation: leave; splitting
  renumbers citations for no semantic gain.)*
  **RULED 2026-12-07 (user): split — "splitting is usually the better
  choice, keeps things more modular".  IMPLEMENTED: R-MOD-6a
  (distribution fixpoint + propagation channel + ν), R-MOD-6b
  (presence-derived direction-free hosting, read-only visibility,
  side-aware writes), R-MOD-6c (presence≠amount, initial loading never
  additive).  No citations needed renumbering — nothing referenced
  R-MOD-6 outside this report.**

---

## 3. Principles audit

### P1 — gaps-list omissions

- [x] `promo:value` eviction / constants migration — recorded only
  inside §23's body ("Migration of existing constants is
  implementation-order work") while comparable items (conversion
  migration, presence seeding) carry gap entries.  *(ruling-ish:
  mechanical to add, but the gaps list is curated — propose.)*
  **RULED yes 2026-12-07 — added as "Value-layer eviction migration
  (R-DATA-11)" under Implementation gaps.**
- [x] Piecewise-expression construct — the critical-path design
  question per the 12-06 handoff — absent from principles entirely.
  **RULED yes 2026-12-07 — added under Open design questions, citing
  the 2026-12-03 Table IV origin.**

### P2 — gaps section is becoming a change log

- [x] Flagged 11-30, intensified since: component-fold, lumped-balance,
  occurrence-namespacing and overdetermination entries are long
  *landed-work* narratives with residual gaps buried inside (E_29
  sibling contraction, tensor objects, pairing resolver, constant
  dedup, spurious shared loop).  *(ruling: restructure residual-first
  and migrate landed narrative to status docs — or accept as deliberate
  rationale-recording.)*
  **RULED 2026-12-07: restructure — IMPLEMENTED as three subsections
  (Implementation gaps / Open design questions / Deviation records and
  standing lessons).  Landed narratives stay in place — they are the
  rationale-recording this document exists for; the grouping makes
  residual-vs-landed visible without amputating history.**

### P3 — purged-frame vocabulary in rationale  [no action]

`qel`/`dqeldt`/`E_51`/`charge_06` appear in §2/§19 corollaries as
historical evidence for rulings that still stand.  Acceptable — that is
what the principles doc is for — but readers can no longer inspect
those artefacts.  Noted, no change proposed.

---

## 4. Minor staleness  [low]

- [x] `problem-catalogue.md` — the `overdetermined-equation` worked
  example cites the purged `charge_03`/`E_dqeldt`/`qel` artefacts
  (lines ~320).  The kind is live; the example's referents are gone.
  **FIXED 2026-12-07 — annotated as historical with the archive tag.**
- [x] `ontology-editor-overview.md` — "`promo:Network` resources" →
  implemented vocabulary is `promo:Domain` (verified
  `rdf_context.py:461`); no realignment header.  `modeller-overview.md`
  likewise lacks a header (content otherwise abstract/stable).
  **FIXED 2026-12-07 — corrected + headers on both.**
- [x] `worked-example.md` — `promo:value` pin framing is migration-era
  post-eviction (implementation still uses the channel, so operationally
  accurate today — note only).  **No action — accurate for current
  implementation.**
- [x] `suite-overview.md` §9 documentation map predates
  `rules.md`/`design-principles.md`/the README tier map itself.
  **FIXED 2026-12-07 — normative-core section added, README pointed
  to as canonical.**
- [x] `suite-overview.md` unverified claims: "downstream consumers
  carry no checking logic"; "all stages except meshing built".
  **VERIFIED 2026-12-07: the first is literally false —
  `emit_common.render_rhs` re-parses and re-checks every equation in
  binding scope at emission (the ruled declared/bound split of §8,
  not redundant validation).  §4.5 corrected.  The meshing claim is
  accurate as amended.**

---

## 5. Resolution plan

**Mechanical (apply today):**

1. F1 — rewrite `equation-context-contract.md` §3–§4; delete the
   `variableClass` derivation claim in `equation-editor-status.md`.
2. F4 — `usesDataSource` into R-ART-1 + principles §6 + the versioning
   contract's type list.
3. R1 — `BL §nn` citation sweep in rules.md + principles.
4. F5 — `species-status.md` R-DATA-11 migration-era amendment.
5. F6 — `ontology-data-model.md` scope note.
6. F7 — close/amend the three stale status items.
7. F3 — `label_overlaps` + `X-Label-Overlap` into principles §15 and
   the equation-editor docs.
8. §4 minors — catalogue example, `promo:Domain`, headers, doc map.
9. F8 — `suite-status.md` refresh.

**Ruling-level (user decision): — ALL RULED + IMPLEMENTED 2026-12-07**

- F2 — ~~conceptual rewrite~~ **RULED: terminological split —
  fundamental vs port variables; principles §24, both teaching texts
  rewritten.  User amendment: states never ported, only read.**
- R2/R-MOD-6 — ~~split or leave~~ **RULED: split — 6a/6b/6c
  implemented in rules.md.**
- P1 — ~~gap entries~~ **RULED: yes — both added.**
- P2 — ~~gaps-section restructure~~ **RULED: yes — three subsections
  (Implementation gaps / Open design questions / Deviation records and
  standing lessons), all 16 entries classified.**

**Technical verification — DONE 2026-12-07:**

- ~~`suite-overview.md`'s "no downstream checking" / "all stages built"
  claims~~ — first verified false (binding-scope recheck by design),
  §4.5 corrected; second accurate.
