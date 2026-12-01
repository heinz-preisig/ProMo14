# Session handoff — 2026-12-01 (charge_05 unstuck: first numeric run of the electrochemistry)

Commits `f30d765` (backend) + `0f66d9d` (data) + this docs commit.
Suite **607 green**; store saved and clean.

## The stuck session — what actually happened

The crashed session probed the `E_Pel_tot` emit failure repeatedly and
got identical errors every time.  Root cause of the *stall*, not the
model: both the probe harness and `scripts/author_charge_05_load.py`
matched the equation by `internal_id == 'E_Pel_tot'`, but the server
mints numeric internal ids — the record is `E_108` keyed on the durable
IRI `library#E_Pel_tot`.  **The rewrite never fired**, so every probe
re-exported the same stale `reduceSum((sigma*(Ue*fe)), X)` form.
Meanwhile the semantics were innocent: checking in the exact bound
scope shows `reduceSum(fe, A_el)` contracts correctly to `[N]`.

**Scripting trap, now documented in `design-principles.md` §58:**
match equation records by durable IRI tail, never by `internal_id`.

## Three root causes fixed (all with regression tests)

1. **Role precedence** (`builder.py`) — `H`/`ahq` are var_class
   `parameter` yet equation-defined on the thermal lumps.  The
   class-level `BOUND_KINDS` check ran *before* the sequence-lhs
   check, so both collapsed to data bindings: dead `par[...]` reads
   in `derivative()` (crashed with `KeyError: 'V_102_room'`) and
   stale closure captures in the t0 solve.  Ruling: **the sequence is
   the entity's computation plan** — a surviving sequence lhs is
   computed, the class fallback only classifies what the sequence
   does not define.  Test `test_sequence_lhs_beats_class_parameter_fallback`.

2. **Multi-contact port scheduling** (`scheduler.py`) —
   `port_peer[(node, var)]` collapsed a port's contacts to one dict
   entry.  The load's two contacts bind *different* peers (conductor
   effort `E_Ue_cap`, environment pin); the surviving entry was the
   data pin, the producer edge vanished, and the load equations
   scheduled at level 0 before their `V_133_load` gather existed
   (`NameError` at runtime).  The conductors ordered correctly only by
   overwrite-order luck.  Now every bound peer contributes its edge.
   Test `test_schedule_multi_contact_port_edges_all_peers`.

3. **Rescued crash-session work** — `structure.py` (structural
   residual×unknown matching; `overdetermined-equation` /
   `underdetermined-variable` problem kinds, catalogued), per-block
   equation re-parse in the authoring network, loop-solve warm starts.

## Verification — first numeric run of the electrochemistry, ever

`model-charge-5` (charge_03 electrochemistry → resistive heating wire
→ room): 0 problems in python/matlab/julia; python bundle runs end to
end — t0 fsolve converges (residual 4.5e-9), Radau integrates 600 s,
deterministic.  **Physics sanity confirmed:** after a microsecond DL
transient the series current is uniform through conductors and load
alike (−1 mA at t=1e-4) — continuity establishes exactly as it should.

**For the user's domain judgment:** the battery *quenches* after the
transient — current collapses to nA within ~10 ms and the wire never
meaningfully heats.  Continuity is correct, so this is the
electrochemistry's parameter regime (`mu` antisymmetric-EMF datum,
`k_ct`, `Cel` — none numerically validated before), not an emission
defect.  Also: `run.py` integrates only `(0, 1)` s while thermal time
constants are minutes.

## X↔A_el join — status unchanged, confirmed open

The per-contact `Ue*fe` form still cannot emit (`Ue` binds `[X]`
against `fe`'s `[A_el,N]`; the product unions instead of joining on
shared contact elements) — the §32/§45 bound-scope contract gap,
unmodified.  Sub-index *reduction* is verified correct, narrowing the
gap to the join itself.  The join-free resistive spelling
`Pel := Gel·(reduceSum(σ·Ue, X))²` is the right physics for resistive
elements and needs no join machinery.

## Open threads carried forward

- Battery sustained-discharge regime — parameter authoring question
  (see above); charge_03/04 have never been numerically run either.
- X↔A_el join machinery (§32/§45) — design-level, untouched.
- `G = κ·(Ae/L)` geometry leg — still open from 11-26.
- Port demand-surface scoping for multi-membered vars — design
  question from 11-26, untouched.
- Emitted python `initial()` uses bare `fsolve` without convergence
  diagnostics (matlab/julia have the affine fast-path + verify +
  rank warnings); the solve converged here, but a failure would be
  silent.
- `structure.py` diagnostics are advisory-only by design; the deeper
  declared-constraint layer (constancy pins etc.) remains unbuilt.

## Environment notes

- `structure.py` matching is imported in `service.py` and appends
  diagnostics to the plan — non-blocking by construction.
- Generated products in `data/generated/` are untracked derivatives;
  re-export after any backend instantiate edit.
