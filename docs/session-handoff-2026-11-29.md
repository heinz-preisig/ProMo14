# Session handoff — 2026-11-29 (charge_04 ct variant + multi-state integrator loops)

Four commits, `f538d73` → `3eea871`, all pushed.  Suite **595
green**; store saved clean (`dirty=false`, last save 14:14Z); tree
clean except this handoff + the data churn described below.

## Landed

**Multi-state integrator loops** (`2eea30e` — behaviour):
the §8 cycle exemption previously recognised only the base
equation's LHS as state, so a declared *extra* state's own feedback
loop was flagged as a cycle.  `SelectionIn` persisted
`state_variables` but `_to_engine` dropped it; ordering, auto-pull,
cycle detection, order violations and `unconsumed` now exempt reads
of the full declared set, and `apply_move` preserves the field on
rebuild (its `Selection()` re-copy had silently un-closed the
assignment).  Regression:
`test_declared_extra_state_owns_integrator_loop`.  Ruling landed
twice: `design-principles.md` "set-valued `state_variables`"
amendment + BL discussion-doc "each declared state owns an
integrator loop" amendment.

**MODEL-CHARGE-4 — charge-transfer variant** (`3eea871` — data +
`scripts/author_charge_04_ct.py`):
same 17-node/16-arc topology as charge_03; pins a new fork
`library/assignments-ct` where every assignment is verbatim
except `dl_elyte`, which replaces `r = k_ct*eta` (`E_r_ct`) with
the textbook adsorption–desorption–ET mechanism:

- `dtheta = r_ads − r_des − r`
- `theta = Integral(dtheta)` — declared extra state; its integrator
  loop is exactly what the `state_variables` fix above legalises
- `r_ads = k_ads * reduceSum((theta_max − theta), S)` — Langmuir
  **shared-site-pool** form (see language finding below)
- `r_des = k_des * theta`
- `r = k_et * theta * eta` — authored as `E_r_ct_ads`, an
  *alternative* on `r` (`V_93`), so the kinetics choice is an
  equation-variant decision, not a fork of the var

New library vars `V_150`–`V_157` (theta, dtheta, r_ads, r_des,
k_ads, k_des, k_et, theta_max `[N,S]` site-capacity param = 1).
Instantiates **0 problems** in all three dialects; the diff vs
charge_03 isolates to the r-definer + coverage chain.  **NOT
numerically validated** — no bundle has been run.

**Earlier session work committed today** (`f538d73`, `bd60b59`):
diagonal port gathers scatter by bound slot (11-27's fix), and the
canonical-rhs migration tolerating `VarError` on unresolvable refs.

## Traps hit (don't repeat)

- **No scalar broadcasting for `+`/`−`.**  `one − reduceSum(theta,S)`
  is `[]−[N]` → `IndexStructureError`; `±` requires identical index
  structure.  `*` *does* broadcast scalars (`universe!half` works).
  The legal equivalent *and* the better physics is the shared-pool
  spelling `reduceSum((theta_max − theta), S)` — `theta_max` is the
  site-saturation capacity.  (ADR-008 already flags scalar
  broadcasting in `Add` as an open question.)
- **Cyclic equation refs can't resolve in one PUT pass.**  `theta`
  and `dtheta` reference each other through the integrator loop;
  the author script needs a second pass so incidence lands.
  Idempotent — safe to re-run.
- **Equation save swallows `ParseError`/`VarError` on embedded
  equations** (`service.py` ~649, `except: continue`) →
  `incidence_list` stays empty *silently*.  If a stored equation
  lacks incidence, check its live `/context` before assuming the
  rhs is fine.

## Working-tree state being committed with this handoff

Post-commit API save captured: `library.trig` gained the second-PUT
effects — server-minted numeric `internalID`s `E_102`–`E_106` on
the five new named equations + regenerated `rhs` whitespace on
`E_r_ads`; `model-charge-4.trig` `nextTreeId` 18→19.  Verified
against HEAD by rdflib union isomorphism: assignments-ct,
assignments, ontology are identical modulo serialization (graph
order, bnode renumbering, accumulated `VOCAB_DOCS` decls).

## Design questions parked for review

- Carried over, still unreviewed: the `e594af2` guard amendment
  (pure token *additions* exempt from the structural lock) and the
  demand-surface scoping question (both in handoff 2026-11-26).
- `E_r_ct_ads` is an alternative on `r` — first real exercise of
  the alternative-equation mechanism as a *user-facing kinetics
  switch*.  Worth checking the BL variant-picking surface covers
  this cleanly once someone flips it in the editor.

## Next (in order)

1. **Numeric validation of charge_03 + charge_04** — emit a bundle
   and run; charge_04 has never executed.  The shared-site-pool rhs
   and the theta integrator loop are the things to watch.
2. `Pel` transport-side bound-scope (`X ↔ A_el` join gap,
   §32/§45 family) — authored, unwired.
3. `G = κ·(Ae/L)` geometry leg for ionic conductivity.
4. `unfilled-cells` ×2 on test_01 (pre-existing, unrelated).

## Machine notes

`data/*.trig` is tracked — `git pull` on the other machine, restart
backend, **no wipe-restart**.  `./dev.sh sync` builds apps.
Authoring scripts live in `scripts/` (`author_charge_03.py`,
`author_charge_04_ct.py` — the active doc for today's session).
