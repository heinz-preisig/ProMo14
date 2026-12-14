# Session handoff — 2026-12-14

**State-role classification axis seeded (R-ONT-7 machinery item
closed), nested inverse-box solver architecture ruled (§28), and a
session crash recovered without loss.**  Everything is committed and
pushed — `main` at `f0a17eb` + the docs-sync commit on top.  Store
clean, backend running, **789 backend tests pass**.  Safe to pull on
the other machine (`git pull`; no wipe-restart needed — the ontology
seed-floor migration replays idempotently on any load).

## Since the last handoff (2026-12-12)

No handoff was written for 2026-12-13 — the missing links, all pushed:

- `86dd025` — **§27 ruled: the IC/constraint fusion**.  State-variable
  box direction-neutral; primary state = conserved quantities; ICs are
  per-variable data in two pin modes; structural t₀ sufficiency
  analysis; reference-at-initial, no deltas; `initialise` narrowed;
  `SolveRoot` retired.  Rules: R-ONT-7, R-EQ-20, R-INS-9/10,
  R-DATA-25.
- `3cfca39` + `668bb58` — load-migration guard: foreign sparse anchors
  (R-DATA-24 alternative pattern) are never re-keyed/rehomed/stamped
  by the legacy migrations.  Regression tests in
  `test_graph_store.py`.  **Lesson carried forward**: any new storage
  pattern must be round-trip-tested through `load()` — the ~9
  migrations rewrite legacy content aggressively.
- `ee99ede` — **§28 ruled: nested inverse-box solver architecture**.
  Inverse boxes solved numerically inside the forward integration
  loop (warm-started Newton, machine precision), *not* monolithic
  DAE.  Integrator state vector carries primary states only.  Cell-local
  boxes elementwise-independent; network-coupled boxes one sparse
  elliptic solve per step.  Reduced Jacobians exact via the implicit
  function theorem.  Emission-backend decision invisible to content
  (R-EQ-20 payoff); monolithic remains a permanent backend option.
  Landed: principles §28, rules R-INS-11, concepts-and-architecture
  scheduling step 6.

## Today: the state-role axis (`f0a17eb`)

**What**: new physical-domain classification axis `state-role` with
terms `primary-state` / `secondary-state`, ontology-seeded by floor
migration (`_seed_state_role_axis` in `backend/core/seed.py`,
SEED_FLOOR `2026-12-14`, deterministic IRIs
`ontology#axis_staterole_physical`, `#term_staterole_primary_state`,
`#term_staterole_secondary_state`).  Regression test
`test_seed_state_role_axis` (axis/domain/name, terms+labels,
term-to-axis links, deleted-term resurrection, idempotent re-seed).

**Why a dedicated axis**: a variable picks one term per axis, and the
two questions overlap freely — fundamental/derived asks how the graph
defines the quantity, primary/secondary asks what role the state plays
in the dynamic integration.  `n` is fundamental *and* primary; `H` is
derived *and* primary.  The pair can therefore never be a third
sibling under `function:state` — the §24 prediction, realized.

**Load-bearing consumer contract**: match **term IRIs, never labels**
— the state-role `secondary-state` label deliberately collides with
the legacy `function:secondary-state` child term.  The legacy pairing
with `fundamental-state` predates the ruling and stays, **unconsumed**,
until consumers prove it dead — do not classify new content by it, do
not delete it.

**Double-landing satisfied**: rules.md R-ONT-7 revised in place;
design-principles §24 (realization note) + §27 (seeding note,
ontology seeding dropped from the pending-machinery list).  Same
evening, the three axis-enumerating living docs were synced:
`ontology-data-model.md` scope note, `equation-context-contract.md`
§4, `concepts-and-architecture.md` §7 variable-class-names bullet.

## The crash and the recovery

The afternoon session crashed mid-edit (documentation phase).  The
store had been saved at 16:33, the backend reload at 16:38 rebuilt it
dirty; recovery copied `data/*.trig` to `/tmp/promo-crash-2026-12-14/`
before saving.  Verification before committing was **triple-level**,
and is the recommended drill for any future crash recovery:

- `ontology.trig`: exactly +9 triples — axis + 2 terms + seed-floor
  bump, nothing else added or removed.
- `library.trig`: exactly +36 triples, all the user-authored `H_ref`
  record (below), zero removals.
- `assignments.trig` / `closure-podlaha-tableIV.trig`: isomorphic to
  HEAD per named graph — pure serializer churn.
- `rdflib` recipe: parse per named graph into plain `Graph` objects,
  compare with `compare.isomorphic` / `compare.graph_diff` — iterating
  a `Dataset` yields quads and breaks the canonicalizer (the
  `default_union` hint is insufficient on rdflib 7.x).

Reusable one-off script shape is in the recovery shell history; the
drill is: `git show HEAD:<file>` vs working copy, per-graph isomorphy,
then `graph_diff` on the non-isomorphic ones.

## User-authored content in flight — the thermal consumer build

The user has begun authoring the reference-at-initial content for the
heated-lump consumer:

- **`V_348` `H_ref`** — "Reference enthalpy", `instanceOf` `V_45`
  (`H`), determination constant / info-role parameter / extensive,
  energy token, indexed `[N]`, portVariable — defined by
- **`E_83`** — `H_ref := Instantiate( H )`, equation class
  `instantiate` (created 2026-12-14T13:50Z).

Note: `V_348` currently carries the legacy
`function:secondary-state` classification — harmless (nothing consumes
it), but new state-role classifications are the axis going forward.

**Still ahead per the user's plan** (memory of the design dialogue):
the one direction-neutral equation `H := Integral(cp :: T in [T_ref,
T])` — thermodynamic-space integral, dummy `T` — cp data-fed (`c0`
through the data layer), reference pair adopted at `(T0, H0)`.  No
second inverse/root equation ever (R-EQ-20).  Expect
**thermodynamic-space-integral instantiation/codegen work** — that
machinery is untested; this is its first consumer.

## Machinery queue (unchanged order, item 5 now done)

1. Thermodynamic-space `Integral` instantiation/codegen — **first
   consumer is the caloric constraint above**.
2. Inverse-box hosting in the scheduler/matching layer
   (degenerate-loop case, §28).
3. t₀ pin channel for secondary-state variables (value-cell fed,
   replacing caller-side `par["ic0_*"]`).
4. Structural t₀ sufficiency analysis (bipartite matching + DM).
5. ~~primary-state ontology seeding~~ — **DONE today**.
6. `Root` operator physical removal (fully wired in
   parser/checker/units/canonical/unparse/codegen though retired by
   R-EQ-20; parser still *accepts* the forbidden content — removal
   plus a parse-error regression test was offered, not yet confirmed
   by the user).

## Tripwires re-confirmed today

- Save before touching `backend/` — the uvicorn reload discards
  un-saved store mutations (the crash timeline showed the correct
  order held: mutations → save → backend edits).
- `.trig` save diffs are serializer churn plus real content — verify
  isomorphy, never eyeball the line count.
- Seeds must be idempotent by deterministic IRI and carry a regression
  test — `test_seed_state_role_axis` is the current template.
