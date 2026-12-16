# Session handoff — 2026-12-15 (evening)

> **Superseded in part:** the inverse-box representation question was
> ruled later the same day and implemented in the closure engine; see
> `session-handoff-2026-12-15-late-evening.md`, BL §63, and
> `design-principles.md` §27.  The probe record below remains the
> evidence trail.

**The thermal wiring was test-driven through the behaviour-linker
machinery exactly as planned — and did its job: it surfaced one data
defect (now fixed), one API ordering defect (now fixed), one content
misclassification (now stripped), and precisely one structural gap —
the closure machinery cannot yet host non-causal residual carriers.
That last one is a *design question the user has explicitly parked
for a dedicated discussion*.  No thermal wiring was persisted; the
probe-verified wiring shape is recorded below, ready to PUT the
moment the representation question is ruled.**  Everything committed
and pushed.  Safe to pull on the office machine (`git pull`; no
wipe-restart — migrations and the heal pass replay idempotently on
load).

## What the probe series established

Non-destructive `/api/behaviour/evaluate` probes against the live
`etype_lumped` assignment converged on a complete wiring shape for
the full mechanism-/token-decomposed enthalpy balance:

- **states** += `dHdt` (`library#V_103`)
- **sequence** += `E_56`, `E_57` (species leg flows), `E_58`
  (`ah := ahc + ahd`), `E_59` (`ahq := reduceSum(F_heat·fQx, A_heat)`),
  `E_dHdt` (the full balance), `E_H` (accumulator), `E_86` (caloric
  constraint)
- **ports** += `fhc` (`V_97`), `fhd` (`V_98`), `fQx` (`V_55`) — the
  enthalpy/heat boundary flows demand-wire exactly like the existing
  `fmc`/`fWs`
- **outputs** += `H` — probe scaffolding; the honest boundary
  variable is `T` (see the parked export question below)

With all of that in the probe: **unresolved = `[T]` only, unconsumed
empty, every leg resolves**.  Exactly one conflict remains:
`duplicate_definition` — `E_86` vs `E_H` both carry lhs `H`.

## THE structural gap: inverse-box blindness at closure

`E_86` is direction-neutral content: it determines `T` **by
inversion** given the integrator-state `H` plus the data trio
`H_ref`/`Cp`/`T_ref`.  This is the §27/§28 degenerate inverse box —
one residual, one open incidence — exercising machinery for the first
time with a real consumer.  The closure reads causally only, so the
same blindness reported from three sides:

- `duplicate_definition` — the integrator accumulator `E_H` and the
  constraint `E_86` are not competitors, but the causal frame cannot
  see that;
- `E_86 not reachable from a root` — nothing causal consumes its lhs;
- `T unresolved` — inversion is invisible.

**Consequence:** PUTting the wiring now would re-close and *prune*
`E_86` as unreachable — silently dropping the caloric constraint.
Nothing was persisted for this reason.

**The user is unsure and wants the design question discussed in a
dedicated thread, not rushed.**  When that thread happens, the
concrete specimen is in hand: the probe reports above plus the
question — how should closure represent direction-neutral members?
Candidate framings aired: lite matching at closure (integrator pins +
instantiate endpoints leave one open incidence → inversion-resolved),
a relaxed duplicate-check until the full structural-sufficiency
analysis (R-INS-10) lands, or the user's own reading.  §27/§28
already rule the runtime architecture (nested warm-started Newton
inside the integration loop, exact in one step when affine); what is
missing is the closure-level representation and the discovery/hosting
path.  The user confirmed understanding: discovery is a *once at plan
time* structural matching, never per integration step.

## Defects found and fixed along the way (all regression-tested)

1. **Anchor-typing defect** (`backend/core/persistence.py`).
   Yesterday's config-space migration wrote library stay-behind
   anchors as bare `hasEquation` triples *without* the
   `rdf:type promo:Variable` marker R-DATA-24 mandates — untyped
   subjects never surface in variable loading, so `E_86`/`E_H`
   silently dropped out of `H`'s merged record (the closure reported
   them "not in scope").  Fixed at write time in the migration (the
   office machine replays it — it must produce correct data) plus an
   idempotent `_heal_anchor_typing()` pass in the load sequence that
   types any subject carrying `hasEquation` links.  Regressions:
   typed-anchor assertions in `test_migrate_config_space_kernel`,
   new `test_heal_anchor_typing`.  R-DATA-24's margin now cites the
   enforcement.

2. **API ordering footgun** (`backend/equation/service.py`,
   user-directed fix).  `PUT /api/equation/variables/{iri}` ran the
   label-collision guard *before* the existence check, so a request
   against a nonexistent subject 409'd instead of 404ing — surfaced
   when a fragment-truncated path IRI 409'd against the very variable
   it never named (client-side lesson: IRIs in paths need
   percent-encoding, `#` truncates).  Reordered: existence first.
   Regression: `test_put_nonexistent_variable_404s_before_label_guard`.
   `delete_variable` was already ordered correctly.

3. **Content misclassification stripped** (user-approved, via API).
   `ah`/`ahq`/`aw`/`al` (`V_101`/`V_102`/`V_105`/`V_110`) carried
   `info_role = parameter`, so auto-instantiation terminated their
   chains silently — the leg physics (`E_58`/`E_59`, the reduceSum
   structure) never pulled.  They survive in the pre-existing
   assignment only because explicit sequence membership overrides the
   hint.  Stripped via the variable PUT round-trip; all four now read
   `type = variable` with equations intact.  **Not yet swept:** other
   leg-family variables (`ax`, the species-level legs, …) may carry
   the same stale pick — worth a sweep next session.

## Rulings and docs landed today

- **§27 reference-frame refinement** (`design-principles.md`):
  zero-at-initial is fully legitimate in the inert corner (no
  conversion anywhere — the heated lump's case); with conversion the
  freedom collapses — species-zero shifts must leave every reaction
  invariant, constraining the shift vector to the element-consistent
  subspace `im(Eᵀ)`, so formation tables are the canonical frame and
  ad-hoc zeros cease to be honest data.  The caloric constraint is
  frame-agnostic as an equation; the frame lives in the data values
  and their provenance.  ⚠ **User should review the exact wording** —
  the `im(Eᵀ)` element-consistency clause is the principled extension
  beyond the literal ruling ("zero initial is fine"); the user ruled
  the inert corner, the conversion constraint is the derived
  consequence.  **Rules candidate:** a frame-honesty curation rule
  for `rules.md` — not added unilaterally (rules enter by user ruling
  or accepted design-review proposal); the next design review or the
  inverse-box thread can pick it up.

- **User dialogue outcomes** (no doc action needed): the inversion
  *is* the old `Root()` — same mathematics, but direction is never
  authored (R-EQ-20); the machinery discovers it from structure.
  The per-mechanism/per-token accumulation decomposition (`ah`/`ahq`/
  `aw`/`al`) is necessary design, not a workaround — the sums run
  over different index structures and cannot stuff into one balance.

## Parked threads (with state)

- **Inverse-box at closure** — the design question above.  Dedicated
  discussion, then the wiring PUT, then values + instantiate/run.
- **T-effort export across thermal contacts** — the demand side wired
  fine as ports, but what the lump *supplies* is the effort `T`,
  which is exactly the legs-as-flow/export-licensing question now
  made concrete.  `H`-as-output in the probe was scaffolding, not a
  modelling decision.
- **Leg-family classification sweep** — see defect 3.
- **Commit hygiene** — nothing unusual; conventional batches.

## Resume instructions

1. Read the inverse-box design question above; have the dedicated
   discussion with the user.
2. Once ruled: implement the closure representation (with
   regressions), then PUT the probe-verified wiring shape exactly as
   recorded — the probe scripts are reproducible from this handoff's
   IRIs.
3. Then: value cells `H_ref`/`T_ref`/`Cp` at instantiation in the
   zero-at-initial frame (`(T_ref, H_ref) = (T₀, 0)`), instantiate,
   codegen, run — the first end-to-end exercise of the
   thermodynamic-space integral and the inverse box.
4. Sweep the leg-family classifications when convenient.
