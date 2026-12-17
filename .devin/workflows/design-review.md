---
description: periodic audit of the repo against docs/rules.md + docs/design-principles.md, plus refinement of both
---

# Design review — repo vs rules.md + design-principles.md

**Cadence:** run when the newest `docs/design-review-*.md` is older
than ~7 days, or after ~10 commits touching `backend/`, `data/`,
`packages/semantic/`, or the ontology — whichever first.  The dated
report is the cadence record; no external state needed.

**Output:** `docs/design-review-YYYY-MM-DD.md` + mechanical
refinements applied to `docs/rules.md` and
`docs/design-principles.md` (ruling-level changes are *proposed* to
the user, never applied — see step 6).

## 1. Re-ground

// turbo
1. Establish the audit range:

   ```
   git log --oneline -30 && git status --short
   ls docs/design-review-*.md 2>/dev/null | tail -1
   ```

2. Read `AGENTS.md`, `docs/rules.md`, `docs/design-principles.md`,
   the latest `docs/session-handoff-*.md`, and the latest
   `docs/design-review-*.md` if one exists — its header records the
   previous HEAD; the audit range is that..HEAD (first run: last
   ~50 commits).

## 2. Green baseline

// turbo
3. `uv run pytest backend/ -x -q`

   Record pass/fail counts.  Known-environment noise, not drift:
   the two snap-Octave `tmp_path` execution failures and any
   julia-binary-absent skips.  Confirm failures are exactly those
   before dismissing; anything else is a finding.

## 3. Per-principle audit

Check each principle of `docs/design-principles.md`; verdict per
item: **conforms / drift / gap-status-changed**, with evidence.

- **§1 semantics-in-ontology** — grep backend for hardcoded
  mechanism/token/domain names (e.g. `convection`, `token_mass`)
  in `*.py`: hits may only live in `core/seed.py`,
  `core/capabilities.py`, tests, or strings read from the store.
- **§2 symbolic-only** — in `data/*.trig`: `promo:rhs` literals and
  `rhsExpression` argument lists contain no numeric literals.
  Digits are legal only in `promo:value`, value-cell literals, and
  `const_*` records.
- **§3 token model** — token tests green; `promo:token` only on
  grouping entity types; no token predicates on arcs.  `tokenVector`
  is inert legacy metadata (R-TOK-3) — presence/absence is noise,
  never drift; do not audit membership.
- **§4 neutrality** — `F_*` incidence matrices, coefficients
  (`kConv*`/`kDiff*`/`kQ*`), geometry (`Axy`/`Axz`/`Ayz`),
  `const_*`, and direction flags carry no `carriesToken`/
  `tokenVector`.
- **§6 named graphs** — all artefact graph IRIs slash-free; the pin
  predicates (`usesOntology`, `usesLibrary`, `usesSpecies`,
  `usesAssignment`, `usesModel`) form a DAG — no cycles.
- **§7 .trig hygiene** — copy `data/` to a scratch dir, point an
  `RdfStore(data_dir=scratch)` at it, `load()` + `save()`, compare
  per named graph.  Method (proven 2026-12-17): parse both files as
  plain `rdflib.Dataset`, match graphs by identifier, and compare
  each pair with `compare.isomorphic` — do NOT canonicalize a
  `default_union` dataset (quad unpacking crashes) and do NOT diff
  raw triple sets (bnode ids differ across parses).  The store
  applies floor migrations at load, so "isomorphic" means the files
  already carry them (good) — drift means a write path produces
  records the migration re-heals (the `inDomain` incident) or
  un-serialized edits.  Never hand-edit `*.trig`.
- **§8 algebraic indices** — checker/plan tests green; confirm the
  `E_29` sibling sub-index gap status (still avoided in data, or
  now implemented — then move it out of the gap list).
- **§9 species fixpoint** — distribute tests green; no hand-declared
  `S`/`Q` membership anywhere in model artefacts.
- **§10 RDFS only** — `grep -n 'owl:' data/*.trig` returns nothing.
- **§11 suite emits, user runs** — no code path executes emitted
  code beyond the `POST /initial` t=0 verification;
  `code/export` + `code/bundle` still emit the full self-contained
  set per target.
- **§12 two-tier submodels** — `refersTo` still renders read-only
  in-place; nothing merges referenced graphs; record occurrence-path
  namespacing gap status (open / landed).

## 3b. Rules audit (docs/rules.md)

`rules.md` is the normative extract — the startup-injected contract.
Audit it separately from the principles doc:

- **Per-rule enforcement check.** Every rule either names its
  enforcement machinery (test, guard, audit grep) or is flagged
  *aspirational* in the report.  Aspirational rules are candidates
  for new regression tests or for demotion back to the principles
  doc — propose, don't apply.
- **Rule-by-rule verification.** Where a rule cites a mechanical
  check (test file, audit command), run or verify it and record
  conform/drift per rule ID in the verdict table.
- **Consistency with the principles doc.** Every rule traces to a
  `design-principles.md` § reference that still says what the rule
  claims.  A principle amendment that landed without its rule moving
  is drift (violates R-PROC-2's spirit); a rule with no living
  principle behind it is an orphan — flag both.
- **Format discipline.** One line per rule, no narrative accretion,
  no duplicated wording between rules.md and design-principles.md
  (the rule is imperative; the principle carries rationale).  Bloat
  is a finding: rules.md is injected every session, so every line
  must earn its context cost.
- **Coverage gap scan.** New rulings in `design-principles.md` since
  the last review that state an enforceable *what must hold* but
  have no rule ID — propose additions (user decides; rules enter
  only by ruling or accepted proposal).

## 4. Drift hunt over the audit range

// turbo
4. `git log --oneline <range> -- backend/ apps/ packages/ data/ docs/`

   Read the diffs for: new hardcoded semantics in code, numeric
   literals inside equations, token declarations on neutral vars,
   model-executing endpoints, `data/*.trig` edits that bypass the
   API rule.

## 5. Living-docs realignment (docs/README.md tiers)

Check the **living tier** against rulings landed since each doc's
header date: `concepts-and-architecture.md`, `*-overview.md`,
`*-status.md`, normative contracts, `problem-catalogue.md`,
`what-am-i-authoring.md`, `worked-example.md`, `modeller-gestures.md`.

- Any claim contradicted by a newer ruling → rewrite to current truth
  with an `(amended YYYY-MM-DD)` marker.
- Newly emitted `kind="…"` literals → `problem-catalogue.md` section
  (the `test_problem_catalogue_coverage` test should already flag it).
- Tier A records (handoffs, discussion docs, ADRs, tickets) are never
  rewritten — at most a one-line `> **Superseded:**` banner on top.

## 6. Write the report

6. Create `docs/design-review-YYYY-MM-DD.md` containing:
   - header: date, HEAD commit, audit range;
   - per-principle verdict table + evidence (command, key output);
   - drift list — file, what, which principle, severity;
   - living-docs realignment applied (or proposed if ruling-level);
   - gap-status changes;
   - proposed `design-principles.md` edits, split into
     **mechanical** (applied) vs **ruling-level** (proposed only).

## 7. Refine the principles doc and the rules doc

- **Apply:** stale file/symbol references, statements contradicted
  by landed code (cite evidence), resolved gaps moved out of the
  open list, and rulings settled since last review — pulled in from
  `behaviour-linker-design-discussion.md` §N or session handoffs
  (this doc is the curated surface; the discussion file accretes).
  In `rules.md`: stale citations, format-drift cleanup, enforcement
  references that moved.
- **Propose only:** anything that alters a recorded ruling, adds a
  new principle, or adds/removes/rephrases a rule — those are user
  decisions by design.
- Sync the `AGENTS.md` hard-rules digest if principles moved
  materially.

## 7. Report back

Present: the verdict table, drift items needing user decisions,
applied doc edits, proposed rulings.  Commit docs only:
`docs: design review YYYY-MM-DD`.
