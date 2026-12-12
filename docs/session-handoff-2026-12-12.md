# Session handoff — 2026-12-12 afternoon

**A design-dialogue afternoon following the closure-consumption
morning: no store mutations, no backend changes — one docs edit
(deferred-template record in `data-status.md`) plus this handoff.**
The morning's commits `c7496b4` (foreign-alternative machinery,
R-DATA-24) and `2870a29` (closure-cp-constant reshape) are pushed.
Safe to pull on the other machine (`git pull`; no wipe-restart —
nothing store-shaped changed this session).

## Where the threads stand

### Empirical-model "easy handling" — DEFERRED (ruled deferral)

The four-question discussion (where empirical relations live,
alternative models per application, algebraic templates à la lambda,
coefficient units) ended with the user's decision: **defer to the
identification thread** — "it is the identification problem, which we
will have to handle potentially anyhow."  The full design space is
preserved in `docs/data-status.md` → Open → "Empirical-form templates
and fit ingestion" (quantity-agnostic templates, mechanically
derivable coefficient units, database-mirroring form library,
fit-record ingestion channel, template-declared unit conventions as
the Podlaha-frame, uncertainty capture).  Nothing in the two-case
focus is blocked by the deferral.

### Two-case direction — RULED sequence

**Thermo first, AA battery second** — user-agreed.  Thermo validates
the consumption chain end-to-end on the unit-coherent path; the
battery inherits everything and adds species content, electrochemistry,
and the unit-baked binding problem.  Battery recon facts: the Cheh
zinc-electrode series sits as datasource stamps (zero frozen content);
`backend/species` machinery exists but **no species artefact line has
ever been instantiated**; closure content is exactly the unit-baked
Podlaha line.

## The thermo case — machinery recon complete, design decision PENDING

The recon read the full chain (BL closure → builder → plan → emit).
What is established as fact:

- **The assignment machinery is strictly causal** — one equation
  defines exactly its lhs; duplicate definitions conflict;
  self-reference is a cycle; the sequence is a lower-triangular
  computation plan.
- **The state reading is integrator wiring, not algebra** — §48: the
  time-integral base equation emits as `lhs = <state name>` binding
  the ODE accumulator slot.  The algebraic system contains *no*
  equation for the state — so a second equation on a state lhs
  duplicates nothing in the algebraic channel.  The BL
  duplicate-definition conflict is a false positive for state-lhs
  equations.
- **The constraint channel exists embryonically** — builder flags
  `constraint` for the prescribed-state case; plan carries
  `cp.constraints` as a separate non-causal list; emit solves them
  numerically (`_solve_balance`, warm-started Newton); tearing for
  algebraic loops is fully built.

### THE UNRULED DESIGN DECISION (presented, awaiting the user)

The caloric constraint `H := H_ref + c0·(T − T_ref)` cannot be hosted
in the current causality: on `H` it duplicate-conflicts with the
state reading; on `T` it requires isolating `T` — the authored
inverse, ruled out; implicit self-reference is a cycle.  **Proposal
put to the user**: an equation whose lhs is a declared state variable
is not a second definition of the state — it is a *constraint of the
algebraic system*, resolving the otherwise-unresolved algebraic
variable in its incidence (here `T`).  Residuals are matching-neutral;
the emit machinery largely exists.  The user has NOT ruled — the IC
thread below opened first and the session ended with "I think there
is more to do on this question."

## The initial-condition thread — MID-FLIGHT, cleanup-first directed

Terminology corrected by the user: **E_61 is the differential enthalpy
balance** (`dHdt := reduceSum(ah,S) + ahq + aw + al`, balance class);
**E_107 is its time-integral** (`E_H`, `H := Integral(dHdt :: t in
[to,t])`).  Facts and user positions:

- The user confirms: **E_107 needs an initial condition added — it is
  missing, "a mistake"**; the computing equation was never authored.
- The user's frame: ICs are quite often **calculated from the inverse
  box** — secondary states `y` are functions of the fundamental state
  `x`; what is measured at t₀ is typically `y₀` (temperature), so
  `x₀` (enthalpy) must be computed by inversion.
- **User directive: "we need to clean these things out first"** — the
  IC architecture precedes the thermal consumer.
- The user's closing line: *"I think there is more to do on this
  question."* — the design space is consciously unfinished.

### What the recon answered to "did we do any work on this?"

- **The initialise layer exists end-to-end**: `initialise`-class
  equations gathered by class on bound variables (never via the
  assignment sequence — explicitly the t=0 layer), emitted into a
  separate t₀ solve already run numerically (`fsolve`/`_solve_balance`
  with warm-start, `_seed` IC-pinning).  But it has only ever served
  exact constants (`const_F` pattern) — never a state IC from
  secondary-state data.
- **`ic_targets` derives t=0 requirements structurally** from canonical
  expression trees: `TotalDerivative` → IC on the differentiated
  quantity; `DefiniteIntegral` → IC on the lhs state; **`SolveRoot`
  → initial-guess requirement** — a root-solving construct with seed
  semantics exists in the expression language.  **Liveness unverified**
  — parsed-and-represented is proven, codegen consumption is not.
- **ICs today enter as pinned data** (`_ictab`) — no derivation path,
  no consistency enforcement between independent pins.
- **No inverse-box vocabulary anywhere** — "this secondary datum at t₀
  determines that state's IC through a constraint, inverted" is
  undesigned.

### The working hypothesis put to the user (NOT ruled)

**The direction of an equation is never authored, only consumed** —
one constraint residual, three readings: runtime consumption inverts
numerically (H → T), t₀ consumption evaluates as the data dictate
(T₀ → H₀), and the empirical cp(T) tradition already ships the inverse
representation of the thermodynamic `y = g(x)` frame.  The
constraint-hosting decision and the IC-architecture decision fuse into
this single ruling.  The user did not confirm — more work needed,
their words.

## Next session — ordered entry points

1. **Recon the t₀/SolveRoot machinery in detail** — what is alive in
   plan/emit, what is vestigial; how `_solve_balance` matches
   constraints to unknowns at runtime vs t₀.
2. **Shape the fused ruling with the user** — direction-as-consumption:
   state-lhs constraint semantics (runtime) + inverse-box
   initialisation semantics (t₀) as one architectural decision.
3. **E_107 content cleanup** in whatever shape the ruling takes.
4. **Then the thermal consumer proper**: minimal heated lump, the
   integrated constraint authored in `closure-cp-constant` as a
   foreign alternative (H-form), assignment + pin, instantiate with
   `c0` fed through the data layer, codegen, run, verify numerical
   inversion.

Do not start step 4 before the ruling — the consumer exercises
exactly the semantics that are still open.
