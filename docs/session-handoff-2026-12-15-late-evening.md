# Session handoff — 2026-12-15 (late evening)

**The inverse-box representation question parked in the earlier
evening handoff was discussed, ruled, implemented, regression-tested,
and probe-validated before close of day.  The state semantics were
corrected at the same time: states are time-integral results; rates
are accumulation terms, never states.  The corrected `etype_lumped`
wiring closes cleanly in a non-destructive probe — but no wiring was
persisted.  Everything in the working tree is committed and pushed;
**812 backend tests pass**.  Safe to pull on the office machine
(`git pull`; no wipe-restart — there were no data migrations).**

## Rulings landed — BL §63, R-EQ-21, R-INS-12/13

The reasoning record is `behaviour-linker-design-discussion.md` §63;
the normative extract is in `rules.md`; the architectural statement is
`design-principles.md` §27.  In short:

- **State semantics.**  `m`, `P`, `H` are states because they are the
  results of time integrals.  `dmdt`, `dPdt`, `dHdt` are accumulation
  terms computed by balances.  Per token and mechanism,
  `accumulation(token, mechanism)` is the sum of the mechanism's
  boundary flows; the per-token balance is total accumulation equals
  the sum of mechanism-resolved accumulations plus conversion.  The
  mechanism decomposition remains authored content.
- **Slot semantics.**  A slot is structurally the bare running time
  integral `x := Integral(dx :: t in [to, t])`.  Only that shape
  induces an IC need.  Horizon forms (`[to, te]`) are quadrature; the
  caloric integral over `T` is ordinary direction-neutral content.
- **Closure inverse boxes.**  There is no box node and no nested
  assignment structure.  In the flat sequence, a slot claims its state
  forward-only; algebraic equations never claim an integrator-owned
  state causally; any other equation whose lhs is already determined
  inversion-resolves exactly one otherwise-open incidence.  Resolution
  is a fixpoint.  Zero open incidences is an overconstraint; two or
  more open incidences is an implicit block beyond the degenerate
  machinery.
- **Reachability.**  An inversion reads its pinned lhs, and a declared
  state roots its slot chain even when no algebra reads the state back
  (the momentum `P` case).

## Implementation landed

- `backend/behaviour/closure.py` — shared `Resolution` analysis:
  pass 1 time-integral slots forward-only; pass 2 positional causal
  claims skipping integrator-owned states; pass 3 inversion fixpoint.
  Re-close, ordering, reachability and evaluation consume the same
  analysis.  `ClosureReport.inverted` reports `variable -> equation`.
- `backend/equation/canonical.py` — `TIME_COORDINATE`, `INITIAL_TIME`
  and `is_time_integral`; `ic_targets` binds an IC only for the
  running `[to, t]` slot, not horizon quadrature or thermodynamic
  integrals.
- `backend/ontology/rdf_context.py` and
  `backend/behaviour/service.py` — extraction and service plumbing of
  the structural `time_integral` flag.
- Regression coverage: `backend/behaviour/test_closure.py` now has 55
  tests, including inversion order independence, strict state
  ownership, forward-only duplicate slots, output demands not
  auto-pinning inversion incidences,
  overconstraint vs implicit-block reporting, re-close
  survival/pruning, inversion-lhs reachability, and declared-state
  rooting.  `backend/instantiate/test_builder.py` covers the
  time-slot IC need plus the caloric-integral and horizon-quadrature
  exclusions.

## Probe-validated `etype_lumped` wiring — NOT persisted

The corrected wiring was rerun non-destructively through
`/tmp/probe_wiring.py` after recovery.  Both base variants close with
zero warnings, conflicts, unresolved variables, unconsumed variables,
cycles, or order violations.  The inversion is exactly:

```text
T (https://w3id.org/promo/ontology#V_9)  <-  library#E_86
```

Canonical candidate, base `library#E_m_def` (primary state `m`):

```text
E_29, E_F_g, E_dPdt, E_P_int, E_fKin, E_z, E_fPot, E_fPflow,
E_aw, E_al, E_amech, E_dEmdt, E_56, E_57, E_58, E_59,
E_dHdt, E_H, E_86, E_m_def
```

The `E_H`-base variant also closes; the choice is cosmetic until the
runtime consumer teaches us otherwise.  Roles used by the clean probe:

- **states:** `m` `library#V_58`, `P` `library#V_119`,
  `H` `ontology#V_45`
- **instantiated:** `t` `ontology#V_11`, `p_mech` `ontology#V_34`,
  `position` `ontology#V_115`; `H_ref` `library#V_348`,
  `T_ref` `library#V_349`, `Cp` `library#V_48` auto-instantiate as
  parameter-class data
- **ports:** `fP` `library#V_117`, `fWs` `library#V_104`,
  `fl` `library#V_109`, `fmc` `library#V_56`,
  `fmom` `library#V_118`, `v_str` `library#V_122`,
  `fhc` `library#V_97`, `fhd` `library#V_98`, `fQx` `library#V_55`
- **outputs:** `dEmdt` `library#V_113`, `dPdt` `library#V_121`,
  `T` `ontology#V_9`

Baseline evidence remains important: under the new engine the old
rates-as-states wiring is not merely unfashionable but structurally
inconsistent — rates cannot claim state ownership and slot completeness
warnings appear.  Correcting the wiring in the same pass is therefore
unavoidable once persistence begins.

## Documentation landed

- `design-principles.md` §27 — dated state/accumulation refinement,
  closure-level inverse-box representation, implementation-gap update.
- `rules.md` — R-EQ-21, R-INS-12, R-INS-13 with regression citations.
- `behaviour-linker-design-discussion.md` §63 — the reasoning record.
- Living-doc realignments: `behaviour-linker-status.md`,
  `concepts-and-architecture.md`, `equation-editor-status.md`,
  `suite-status.md`.
- The earlier same-day handoff carries a partial-supersession banner;
  this file is the continuation record.

## Verification state

- Full backend suite: **812 passed**.
- `git diff --check`: clean.
- Probe: both corrected wiring variants fully closed, as above.
- No `data/*.trig` files were modified; no assignment `PUT` was made.
- Backend services were stopped at closeout.

## Tomorrow's entry points, in order

1. **User decision, then persistence.**  Choose the base (`E_m_def` or
   `E_H`; both close) and confirm the output set (`dEmdt`, `dPdt`,
   `T`).  Then PUT the corrected wiring and save the store.  Do not
   resurrect the old rates-as-states shape beside it.
2. **Emission-side inverse boxes.**  Scheduler/codegen do not yet
   consume `ClosureReport.inverted`.  This is now the critical
   machinery seam before an end-to-end thermal run.  Instantiate
   already knows slot-alias machinery (BL §48 precedent), but inversion
   resolution at codegen is untested.
3. **Thermal values and first run.**  Fill `H_ref`/`T_ref`/`Cp` value
   cells in the zero-at-initial frame, then instantiate, generate, and
   run.  Expect the thermodynamic-space integral and inverse-box
   emission to need focused fixes; do not pre-fix blindly.
4. **UI surfacing.**  The behaviour report carries `inverted`, but the
   behaviour-linker SPA has no dedicated rendering for it yet.
5. **Curation sweep.**  Other leg-family variables may still carry the
   stale `parameter` classification stripped from `ah`/`ahq`/`aw`/`al`;
   `H` itself should be classified `primary-state` when convenient.
6. **Carried open threads.**  Review the exact §27 reference-frame
   wording when convenient; `E_29` sibling sub-index contraction
   remains a checker machinery gap.

## Office-machine resume

```bash
git pull
./dev.sh status
uv run pytest backend/ -q
```

No wipe-restart is needed for this commit set: it changes code and
docs only, not stored data or seed migrations.  As always, save the
store before editing anything under `backend/` when services are
running.

## Commit-timing note

This handoff was written late on 2026-12-15 in anticipation of the
commit, but the session crashed twice before it landed.  Recovery on
the morning of 2026-12-16 verified the working tree unchanged (no
writes after 23:52; the post-midnight session was analysis-only and
lost nothing), reran the suite (812 passed), and only then committed
and pushed.  The state described above is accurate as committed on
2026-12-16.
