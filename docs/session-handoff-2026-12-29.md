# Session handoff — 2026-12-29 (evening)

## What landed

**R-DATA-26 Podlaha Table IV content migration — complete.**
The last "remaining content work" item from the morning's
`b3c55bd` machinery commit is done:

- 4 canonical input/output quantities in `library` —
  `V_new_cOH`, `V_new_cZn`, `V_new_ceqZn`, `V_new_kappa` —
  all `[N]` (per-node, no species axis; Option B retained).
- 7 closure-scaled quantities (`*_cm3` / `*_gcm3` / `*_Scm`)
  likewise `[N]`, defined by `* universe!conv_mol_cm3`-shape
  conversion equations.
- Output conversions spelled explicitly: `E_142`
  (`ceqZn_cm3 * inv(universe!conv_mol_cm3)`), `E_143`
  (`kappa_Scm * inv(universe!conv_S_cm)`), `E_144`
  (`rho_gcm3 * inv(universe!conv_g_cm3)`).
- Provenance links restored on local scaled variables and all
  closure equations → `source-podlaha-1994#tableIV`.
- Consistency (closure scope incl. ontology+library pins):
  0 errors / 104 consistent / 9 bound-scope (preexisting);
  `unit_conventions` clean.
- 288 API-level expression comparisons passed against
  `scripts/transcribe_podlaha_tableIV.py` mirror.

Regression guard: `backend/data/test_podlaha_rdata26.py`
(3 tests — canonical `[N]`, scaled `[N]`, `inv(conv_*)`
spelling in `promo:rhs`).  Suite: 856+3 passed.

## Mechanics notes

- Migration ran API-only (ordered detach → index update →
  replay); equation replay reminted numeric IDs, durable
  variable/equation IRIs preserved.  Client-supplied
  `V_new_*` variable IRI fragments are supported under
  R-EQ-22 derivation — the earlier suspected write-path
  defect was a misdiagnosis.
- `.trig` diff audit before commit: `assignments`,
  `closure-ceqzn-kriegsmann`, `closure-coolprop-methane`,
  `closure-ocp-zhang`, `ontology` are all **isomorphic**
  modulo `idHighWater`/`seedFloor` literals (pure bnode
  churn, finding 3.2).  Semantic deltas only in `library`
  (+58, new canonicals) and `closure-podlaha-tableIV`.
- Migration script retained at
  `scripts/migrate_podlaha_rdata26.py` (API-driven,
  label-skip idempotent).

## Queue (unchanged order, Podlaha item closed)

Zero-jump curation diagnostic → interpolated-closure binding
class → value-layer eviction migration → states inversion →
conversion-distribution migration (BL §61) → curation
surfaces → flashlight (`docs/cell-01-design-draft.md`).

Still open: Kriegsmann precipitation kinetics Eqs 5-8,
Butler-Volmer Eq 12, salt electrochemical potentials Eqs
10-11, Mao-1992, area/porosity papers; equation-editor
`unit_conventions` UI surface.
