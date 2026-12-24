# Design review — 2026-12-24

**Status:** completed review.  Audit range `6fde998..12b45af`
(11 commits, 2026-12-17 → 2026-12-23).  Baseline:
`uv run pytest backend/ -x -q` — **833 passed**, no failures, no
environment noise.  Method: per-principle mechanical audits against
the committed `.trig` files and a scratch load+save round-trip;
every finding root-caused against code before inclusion.

The range is dominated by the battery-data migration: the foreign-
echo write-path closure (`cd98944`, `d2ecd27`), the foundation
constant dissolution (`f8a81a2`), the methane EOS migration
(`2485953`), the subject-class ruling (`d5da558`), `universe!two`
(`2f66e1b`), the Zhang piecewise OCP closure (`12aab16`), the
species scheme + Kriegsmann zincate equilibrium (`d07c62e`), and
the first system-subject artefact (`12b45af`).

Resolution tracking: each finding carries a checkbox — ticked when
the fix lands, with the commit noted.  Items marked *(ruling)* need
a user decision; the rest are mechanical.

---

## 0. What is well-aligned

The data-layer migration front — the most active surface in the
range — shows no architectural drift: purely symbolic equations
(zero numeric literals in every `promo:rhs` across all graphs, the
Zhang closure's `2RT/F` correctly spelled with `universe!two`),
neutrality clean, the pin DAG acyclic across all 28 artefact graphs
including the 11 new data/closure/species artefacts, no OWL, no
model-executing endpoints, no hardcoded semantics in backend logic,
and every `.trig` data commit carries API/script provenance.  The
three-way subject-class ruling landed in both normative docs in the
same commit (R-PROC-2 conformant for `d5da558`).

The prior review's open ruling proposal (write-path ownership
partitioning, §3.3 of the 2026-12-17 review) **was ruled and
landed** — `d2ecd27` partitions foreign equations before domain
resolution, `cd98944` closes the unchanged-echo detection gap with
merged-scope comparison and regression coverage.  The corruption
vector that split `E_51` is closed.

---

## 1. Per-principle verdict table

| § | verdict | evidence |
|---|---------|----------|
| §1 semantics-in-ontology | **conforms** | grep for hardcoded mechanism/token/domain names in backend logic: hits are docstrings/comments only |
| §2 symbolic-only | **conforms** | parser scan of every `promo:rhs` literal in `data/*.trig`: 0 numeric tokens |
| §3 token model | **conforms** | no token predicates on arcs |
| §4 neutrality | **conforms** | no `carriesToken` on `F_*`/coefficients/geometry/`const_*` |
| §6 named graphs | **conforms** | pin DAG acyclic over all 28 graphs (DFS); zero `#`-bearing graph IRIs |
| §7 .trig hygiene | **drift** | round-trip non-isomorphic in 3 graphs — see findings 3.1/3.2 |
| §8 algebraic indices | **conforms** | tests green; `E_29` sibling sub-index gap status unchanged |
| §9 species fixpoint | **conforms** | no hand-declared species membership in model artefacts |
| §10 RDFS only | **conforms** | `grep 'owl:' data/*.trig` empty |
| §11 suite emits, user runs | **conforms** | the only `subprocess` in backend logic remains pdflatex (`document.py`) |
| §12 two-tier submodels | **conforms** | no `refersTo` usage in store; machinery not exercised this range |

---

## 2. Rules audit (docs/rules.md)

- **R-PROC-2 violation — fixed this review (mechanical).**  The
  2026-12-23 rulings (ions are species; the unified keying pattern —
  species-specific fitted coefficients carry the species/mixture key
  while only species-agnostic sets are keyless; cgs→SI conversion at
  transcription for system-artefact parameters with the baked-scaling
  exception for correlation coefficients) landed in
  `docs/data-status.md` and commit messages but never in
  `design-principles.md`.  Mechanical realignment applied this
  review — the rulings are settled, this pulls them into the
  curated surface.
- **Enforcement paths**: all rules cite machinery or are honestly
  pending-marked.  The range's rules amendments (R-DATA-24 ×2,
  R-ONT-4) all carry regression citations.
- **Format discipline**: no narrative accretion.  R-DATA-20 now runs
  ~40 lines after three amendments — same watch note as last review
  for R-DATA-24: further amendment should split rather than accrete.
- **Coverage gap — see proposal 4.1**: equation `internalID` has a
  load-migration-enforced format invariant (`E_<digits>`) but no
  rule states it and the write path doesn't enforce it.

---

## 3. Drift and findings

### 3.1 OPEN *(ruling)* — equation `internalID` renumbering stomps authored ids

The load migration `_migrate_equation_internal_ids`
(`backend/core/persistence.py:240`) renumbers every equation
internalID that doesn't match `^E_(\d+)$` — the printed document
hyperlinks by number, so numeric ids are the canonical form.  But
the write path (`backend/equation/service.py:1301`) persists
client-supplied `internal_id` **verbatim, unvalidated**.  The
authoring scripts of this range minted semantic ids
(`E_k1sel_zo`, `E_ceqzn_kz`) — accepted silently, serialized, then
**renumbered to `E_85`… on the next load**.  Consequences:

- perpetual §7 round-trip dirt in `closure-ocp-zhang.trig` and
  `closure-ceqzn-kriegsmann.trig` (the only non-benign content
  mutation at load in the store);
- the authored ids are destroyed information — the semantic naming
  was deliberate curation;
- every future scripted authoring hits the same trap.

The invariant is real (document hyperlinks need numeric ids) — the
defect is that enforcement lives only at load, one directional
rewrite with no write-path guard.  **Proposal for ruling:** the
equation write path validates `internal_id` — either 422-reject
non-conforming ids with a pointer to the format, or ignore
client-supplied values and mint canonical ones (consistent with how
variable ids behave at `service.py:755`).  Recommend rejection over
silent replacement: the client learns the contract.  Either way
needs a regression test + a rule-line (amend R-EQ-11).

### 3.2 Benign noise — `declare_vocabulary` write-time vs save-time divergence

`species.trig` round-trips with ±vocabulary-declaration triples:
the on-disk file carries artefact-type class declarations
(`Assignment`/`Closure`/`Data`) while a load+save cycle regenerates
the usage-derived set (`Component`/`Allocation`/`member`/`doc`/
`internalID` property declarations).  Vocabulary declarations are
regenerative metadata, not content — but they dirty the round-trip
audit signal.  Root cause: vocabulary is stamped at authoring-write
time from partial state and regenerated at save from final state, by
different computations.  **Mechanical proposal (not ruling-level):**
make save-time regeneration the single canonical computation —
either strip vocabulary declarations at write time entirely or have
both paths call one function over final state.  Low priority; the
audit method tolerates it once documented.

*Note on diff interpretation:* raw `graph_diff` counts over
isomorphic-canonicalized graphs are inflated by bnode-collapse of
shared list substructure (the `rhsExpression` trees).  The true
content diff in the closure graphs is exactly the internalID
renames (5 equations in zhang, 1 in kriegsmann — matching the
ADDED counts); the species diff is exactly the vocabulary set.
Method note recorded for future reviews: canonicalized bnode diffs
need semantic filtering, not triple counting.

### 3.3 R-PROC-2 violation — fixed this review

The 2026-12-23 rulings never entered `design-principles.md` —
see §2.  Realignment applied mechanically this review (rulings
settled in dialogue, recorded verbatim in commit messages and
`data-status.md`).

### 3.4 Observations, no action needed

- **`species-status.md` staleness** — last updated 2026-12-10,
  predates the species artefact's first real content (electrolyte +
  solid species registration, mixture-key derivation first use).
  The doc is a tier-2 status doc for the §20 *distribution* engine,
  not the artefact — content scope is fine, but the header could
  note the artefact's activation.  Left as-is: no claim in it is
  contradicted.
- **`suite-status.md`** realigned through 2026-12-18 — predates the
  subject-class migration but contradicts nothing.  The data-status
  doc carries the migration truth.
- **`data-status.md` header** still reads "realigned through
  2026-12-18" while the body carries 2026-12-23 entries —
  mechanical fix applied this review.

---

## 4. Ruling-level proposals (user decision required)

- [ ] **4.1 Equation `internalID` write-path validation** — reject
  non-`E_<digits>` client-supplied ids with 422 + regression test +
  R-EQ-11 amendment.  (Finding 3.1.)  Alternative: accept-and-mint
  (silently replace with canonical ids).  Recommend rejection.
- [ ] **4.2 Re-authoring question riding on 4.1**: the two affected
  closures' equations currently carry semantic ids *in the committed
  files* but numeric ids *in any loaded store*.  Whichever ruling
  lands, the files should be re-saved once so committed state and
  load state agree — a one-line `./dev.sh save` after the fix.

---

## 5. Drift hunt over the range

`git diff 6fde998..HEAD` scanned: no hardcoded semantics in new
backend logic, no numeric literals in equation strings, no new
`subprocess`/execution paths, no `.trig` edits bypassing the API
rule (all six data commits are script/API-authored with save
provenance).  Backend delta is small and focused (307 insertions,
dominated by the foreign-echo write-path fix + tests).

## 6. Living-docs realignment

- **Applied**: `design-principles.md` §23 amendments — the
  2026-12-23 rulings (ions-as-species, unified keying pattern,
  transcription-conversion refinement) pulled into the curated
  surface (§3.3 fix).
- **Applied**: `docs/data-status.md` header date corrected to
  cover its own content.
- No Tier A records touched.

## 7. Gap-status changes

- **Closed**: write-path ownership partitioning (2026-12-17 review
  §3.3) — ruled and landed in range (`d2ecd27`, `cd98944`).
- **Unchanged**: `E_29` sibling sub-index contraction; occurrence-
  path namespacing; presence-derived conversion distribution
  (implementation pending since 2026-12-06); owning-graph scope
  validation (§22 write-path hole — still undesigned).
- **New**: finding 3.1 (internalID conformance) enters the open
  list pending ruling.
