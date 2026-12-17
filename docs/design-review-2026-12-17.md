# Design review — 2026-12-17

**Status:** completed review.  Audit range `310acbe..8833981`
(~60 commits, 2026-12-07 → 2026-12-17).  Baseline:
`uv run pytest backend/ -x -q` — **825 passed** (rdflib/deprecation
warnings only; no snap-Octave or julia noise in this environment).
Method: per-principle mechanical audits run against the live store
and committed files; every finding verified against code before
inclusion.  This review ran intertwined with a data-cleanup task —
the cleanup *became* the central case study, because it demonstrated
both a write-path defect and the ruled architecture working as
designed.

Resolution tracking: each finding carries a checkbox — ticked when
the fix lands, with the commit noted.  Items marked *(ruling)* need
a user decision; the rest are mechanical.

---

## 0. What is well-aligned

The normative core is healthy and — unusually — the review's mechanical
audits confirm it end-to-end this time: purely symbolic equations
(parser-level scan, zero numeric literals across all editable graphs),
no OWL anywhere, the pin DAG acyclic with no dangling targets,
neutrality clean, no hardcoded semantics in backend logic, no
model-executing endpoints, and — after one same-day fix — a fully
clean `.trig` round-trip.  The behaviour-linker rulings of the range
(R-INS-12..16) all carry regression tests.  The data-layer machinery
(R-DATA-9..25) is the most active front and shows no architectural
drift.

The headline: **R-DATA-24's sparse-anchor architecture survived its
first contact with reality.**  The consistency report's shadow
detection, the foreign-alternatives write path, and the scoped merge
all did their jobs once one write-path bug was fixed.

---

## 1. The E_51 incident — cleanup findings that became review findings

The review began with a data-cleanup request: four variables
(`V_6`, `V_35`, `V_45`, `V_48`) flagged as multi-owned by the new
shadow detection.  Triple-level inspection established:

- `V_35`, `V_45`, `V_48` multi-ownership is **ruled architecture,
  not corruption** — sparse anchors (type + hasEquation only) attaching
  application equations (`E_mu_ideal`, `E_H`, `E_86`, `E_cp_const`)
  to canonical variables, exactly as R-DATA-24 rules.
- `V_6`'s library copy was a dead type-only stub — kernel-migration
  residue, purged (`b709359`).
- `E_51` had been dragged into the ontology floor by the normal
  variable write path when the user edited `V_6`'s upper limit —
  an upward reference violating the floor-pins-nothing invariant
  behind R-ONT-6.  An earlier same-day repair had deleted the
  *library* copy — the wrong direction under R-DATA-24.  Corrected:
  ontology copy deleted, equation re-authored in the library through
  `POST /api/equation/alternatives` with the user's `[to, te]` fix
  intact, sparse anchor restored (`398b1d6`).  The floor is
  self-contained again (verified: zero floor equations with non-floor
  incidence).

Fixes landed as part of this review session:

- [x] Shadow detection exempts sparse anchors — type + hasEquation
  only, at least one link — while bare type-only copies remain
  reportable cruft (`a71080f`; regression
  `test_sparse_anchors_are_not_shadows`).
- [x] The alternatives write path wrote **`promo:domain`** — a wrong
  predicate with exactly one occurrence dataset-wide — instead of the
  canonical **`promo:inDomain`** (416 uses), and keyed the domain off
  the target variable rather than the equation's own network.  The
  load migration re-healed both every boot, dirtying the §7
  round-trip (library.trig +2 triples per load/save).  Fixed
  upstream: network-keyed resolution in the validation phase, before
  any mutation (`8833981`; regression
  `test_alternative_stamps_in_domain`).  E_51 re-authored through the
  fixed path; round-trip now isomorphic.

---

## 2. Per-principle verdict table

| § | verdict | evidence |
|---|---------|----------|
| §1 semantics-in-ontology | **conforms** | grep for hardcoded mechanism/token/domain names in backend logic: clean |
| §2 symbolic-only | **conforms** | parser-level scan of every `promo:rhs` in editable graphs: 0 standalone numeric tokens (identifier digits like `p4c_1` excluded) |
| §3 token model | **conforms** (audit step stale) | no token predicates on arcs; `carriesToken`/`tokenVector` name-keyed comparison shows 38 vars without vector entries — expected noise, see finding 3.2 |
| §4 neutrality | **conforms** | no `carriesToken` on `F_*`/coefficients/geometry/`const_*` |
| §6 named graphs | **conforms** | pin DAG acyclic (DFS over all 8 pin predicates); zero pinned-but-absent targets |
| §7 .trig hygiene | **drift → fixed** | round-trip was dirty (+2 triples/boot, the `inDomain` bug); now isomorphic per named graph |
| §8 algebraic indices | **conforms** | checker/plan tests green; `E_29` sibling sub-index contraction still an open gap — status unchanged |
| §9 species fixpoint | **conforms** | no hand-declared S/Q membership in model artefacts |
| §10 RDFS only | **conforms** | `grep 'owl:' data/*.trig` empty |
| §11 suite emits, user runs | **conforms** | the one `subprocess` in backend logic is pdflatex document compilation (`document.py`) — documentation generation, never model execution |
| §12 two-tier submodels | **conforms** | `refersTo` machinery intact in modeller service; occurrence-path namespacing gap not re-verified this round |

---

## 3. Drift and findings

### 3.1 FIXED in session

- [x] `promo:domain` write bug + variable-keyed domain derivation in
  the alternatives write path — §7 drift, fixed upstream (`8833981`).
- [x] Shadow detection false-positiveing ruled anchors — fixed
  (`a71080f`).
- [x] Dead `V_6` type-only stub — purged (`b709359`).
- [x] E_51 upward reference in the floor — re-homed (`398b1d6`).
- [x] **Orphan rules R-INS-15/R-INS-16**: ruled in dialogue
  2026-12-16/17, entered `rules.md` with regression citations, but
  never landed in `design-principles.md` — a rule with no living
  principle behind it.  Mechanical realignment applied this review:
  §30 amendment pulling the BL §64/§65 substance (flows input by
  default, symmetric coupling advisory).

### 3.2 Observations, no action needed

- **§3 audit step in the workflow is stale**: it asks that every
  `carriesToken` IRI appear in the variable's `tokenVector` — but
  R-TOK-3 declares `tokenVector` inert legacy metadata, so its
  absence from newer/migrated variables (38 of 54 carriers) is noise,
  not drift.  Workflow step updated this review.  Open question for
  a future ruling: purge `tokenVector` wholesale or keep it as inert
  ballast — not urgent.
- **E_cp_const `indices_mismatch`** — the single `error` row in the
  live consistency report (109 consistent, 9 bound-scope).  A
  curation finding in `closure-cp-constant`, pre-existing, user
  visible.  Not review drift.
- **`§40` migration log noise**: "canonical expression: unknown
  variable IRI `library#V_94`" at load — the migration skips rather
  than fails; worth understanding when the canonical migration next
  matters, noise today.

### 3.3 OPEN — ruling-level proposal (user decision required)

- [ ] **The normal variable write path re-homes foreign equations —
  the corruption vector that created the E_51 split.**  When a
  canonical/kernel variable is edited in the equation editor, the
  write re-attaches *all* merged equations — including foreign-owned
  alternatives anchored in closure lines or the library — into the
  variable's home graph, duplicating their triples and adding an
  upward `hasEquation` reference.  Every edit of `V_6`, `V_35`,
  `V_45` or any closure-attached canonical variable re-corrupts.
  Proposal for ruling: the write path must partition the equation
  set by ownership — equations whose IRI homes in another artefact
  graph are *not* written into the home graph; the home record drops
  their `hasEquation` links (the foreign anchor owns the link per
  R-DATA-24).  Open design question inside the proposal: what happens
  when the user *edits the rhs* of a foreign alternative through the
  home variable's record — silently drop (honest but lossy), reject
  422 with a pointer to the alternatives endpoint (strict), or route
  the edit to the owning graph (most helpful, cross-graph mutation
  semantics undesignated).  Recommend the 422 as the conservative
  first step.

---

## 4. Rules audit (docs/rules.md)

- **Enforcement paths**: every rule cites machinery or is explicitly
  pending-marked (`R-INS-9..11` machinery pending — honestly flagged).
  R-PROC-1 conformant across the range: R-INS-12..16 all carry named
  regression tests.
- **Format discipline**: no narrative accretion detected.  Watch
  item: the densest rules (R-DATA-20/22/24, R-INS-12) run 10+ lines;
  they carry settled multi-clause rulings rather than bloat, but
  further amendment should prefer splitting over accreting —
  `rules.md` is injected every session.
- **Consistency with principles**: after this review's §30 amendment,
  every rule traces to a living principle.  No orphans remain.
- **Coverage gaps**: none requiring new rules.  The shadow/anchor
  distinction is machinery behaviour under R-DATA-24, adequately
  covered; if the write-path proposal of §3.3 is ruled, it will need
  a rule amending or extending R-ART-3/R-DATA-24 — propose at ruling
  time.

## 5. Drift hunt over the range

`git diff 310acbe..HEAD` scanned for: hardcoded semantics in logic
(none — one hit is seed-index *data* labelling), numeric literals in
equation strings (none — hits are test fixtures), model-executing
endpoints (none in non-test code; `eval`/`exec` hits confined to test
and pre-existing evaluation machinery), `.trig` edits bypassing the
API rule (none — all data commits carry API/script/migration
provenance).  7170 insertions across 48 backend files, dominated by
the data-layer and instantiation fronts.

## 6. Living-docs realignment

- **Applied**: `design-principles.md` §30 amendment — R-INS-15/16
  ruling substance pulled from BL §64/§65 (orphan-rule fix, §3.1).
- **Applied**: workflow file `.devin/workflows/design-review.md` —
  §3 audit step updated (tokenVector is inert per R-TOK-3); §7 method
  note corrected to per-named-graph comparison (the union-dataset
  path hits rdflib quad-unpack errors).
- No Tier A records touched.  `suite-status.md` and the editor status
  docs remain current through 2026-12-15/16 rulings; the behaviour
  linker status already reflects the base-equation retirement.

## 7. Gap-status changes

None.  `E_29` sibling sub-index contraction: still open, still
avoided in data.  Inverse-box emission consumption
(`ClosureReport.inverted` → scheduler/codegen): still the critical
open seam per the 2026-12-15 handoff — untouched this range.
