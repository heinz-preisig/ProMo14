# Session handoff — 2026-11-30 (equation write-path hardening + data cleanup)

Seven commits, `5a4db10` → `1a769f4`, all pushed; plus this docs commit.
Suite **603 green**; store saved; tree clean except this handoff + the
status/overview realignments committed alongside it.

## Landed

**Write-path checkability — scoped lower-triangular** (`5a4db10`):
an equation may only be *recorded* when every operand resolves.  A new
or edited `rhs` that fails check 422s the whole save — nothing stored,
nothing dropped silently.  An unchanged `rhs` is carried verbatim and
can never fail a save it did not touch, so metadata edits are never
held hostage by stale equations.  Cyclic sets stay legal: declare the
state shell first, attach the root operation (`theta := Integral(dtheta)`)
last.

**Scope-aware operand diagnosis** (`1bc6a51`): error rows now carry
`out_of_scope` findings when an unresolvable operand's label is
declared in another graph — names the graph + variable IRI.
Motivated by the `Axy` incident: the equation sat in ontology while
its extents lived in library, and "no such variable" alone read as
dead legacy.

**(domain,label) uniqueness on write** (`c46d152`): variable create,
rename and domain move all 409 on a collision anywhere in the
artefact's resolution scope.  Duplicate names in the same domain are
not allowed; the same label in different domains is fine — user-ruled.
Unguarded, a duplicate silently binds `network!label` to whichever
subject iterates first and leaves unqualified references ambiguous.
The update is excluded from its own check, so self-resaves pass.

**Report-level collision detection** (`a5db8ca`): the consistency
report gains a top-level `collisions` section — every scoped
`(network, label)` held by multiple distinct variable IRIs, with
owning graphs per subject.  Passive detection, not a gate: collisions
can still arrive via pin changes or pre-guard data, and a frozen
colliding side cannot be renamed, so a hard gate could deadlock a pin.
User chose report level over write-side rejection for this case.

**pdfLaTeX doc-prose glyphs** (`86f46fa`): `√` (U+221A) landed raw in
generated `.tex` and broke the conductance doc compile.  Data scan
found the complete uncovered set — `√`, `∝` (×3), `½` — all now in
`_DOC_UNICODE_MATH` (`\surd`, `\propto`, `\frac{1}{2}`).  Verified
against the failing prose shape; output ASCII-clean.

**Rulings landed twice** (`a89c01c` + this commit): §15 of
`design-principles.md` carries the write-path enforcement and
name-uniqueness/scope-diagnosis rulings; `equation-editor-overview.md`
and `equation-editor-status.md` realigned through 2026-11-30.

**Data cleanup** (`1a769f4`, committed + pushed):
- `Axy`: orphaned ontology record `V_17` deleted; library `V_Axy` got
  the `x*y` equation matching its `Axz`/`Ayz` siblings — the extents
  live in library, the equation was misplaced.
- `dtheta` system: units aligned to equation-derived values
  (`theta`/`theta_max` mol, `dtheta` mol/s, `k_ads`/`k_des` /s,
  `k_et` 8-exponent vector fixed); `E_106` reattachment consistent.
- `model-2.trig` removed.
- Live consistency: ontology/library/species all `error:0`,
  `collisions:0`; the 11 `bound-scope` rows are sanctioned §41 cases.

**Earlier session work committed today**: test fixture repairs
(symbolic rhs in `test_mutability` — equations are purely symbolic,
no numeric literals), `ontology/test_service` instantiate fixture
fixes, `design-review-2026-11-30.md` (the dated review record).

## Traps hit (don't repeat)

- **Silent canonical drop:** `except (ParseError, VarError): continue`
  in canonicalisation left equations stored with empty
  `incidenceList` under a clean 200 — the charge_04 `E_103`–`E_106`
  incident.  The write path now fails loudly (422); read-path leniency
  stays because it protects existing records, not new writes.
- **Carried rhs vs held-hostage save:** rejecting *all* uncheckable
  equations on save would deadlock metadata edits on legacy records
  the save didn't touch.  Split: changed rhs must check; unchanged
  rhs is carried as-is.
- **pdfLaTeX glyph drift:** doc strings carry authored Unicode prose;
  pdfLaTeX can't typeset raw glyphs.  Patch the *map* from a full data
  scan — fixing one char at a time is whack-a-mole.  `rhs` strings
  carry no non-ASCII so the `\verb` fallback cannot trip the same way.
- **Backend edit → store rebuild:** editing anything under `backend/`
  triggers uvicorn reload, which rebuilds the in-memory store from
  `.trig` — unsaved mutations vanish.  Order is always: store
  mutations → save → backend edits (already in AGENTS.md; the PDF-fix
  session re-confirmed the cost).
- **Draft-vs-frozen look like collisions:** the dataset has
  `universe!{half,one,zero}` duplicated in `ontology` and
  `ontology/1.0` — same artefact line, not a scope collision.  The
  report only flags duplicates *within a resolution scope*; an
  artefact pinning both versions of one line would trip it correctly.

## Design questions parked for review

- **Overdetermination check** — still the most substantive open
  structural gap (`design-principles.md`, open deviations).
- **Cross-artefact consistency review** — deferred until all apps are
  operational; the `collisions` report is scope-relative and is not a
  substitute for artefact-line integrity auditing.
- **`collisions` and summary counts** — collisions are exposed as a
  top-level section, not folded into the `error` count; deliberate
  (they are scope properties, not equation rows) but worth revisiting
  if the UI needs a single "problems" number.
- **`E_29` sibling sub-index contraction, `V_34@ct` double-bound
  port** — smaller known cases still open.

## Pointers

- Rulings: `design-principles.md` §15 (write-path enforcement, name
  uniqueness + scope diagnostics).
- Living docs: `equation-editor-overview.md` (report fields, write
  guards), `equation-editor-status.md` (realigned 2026-11-30).
- Review record: `design-review-2026-11-30.md`.
