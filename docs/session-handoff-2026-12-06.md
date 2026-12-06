# Session handoff — 2026-12-06

**The day species semantics caught up with the entity foundation.**
A design dialogue ran §58→§61 in the behaviour-linker discussion —
chemistry per composite occurrence, electrons out of the scheme, the
transport/conversion base frame, and finally presence-derived
conversion hosting with the presence-vs-amount ruling.  Evening:
the living docs were realigned and the doc tier map gained the
design-draft class.  All commits pushed through `5174bed` (+ handoff
commit).  Docs only — no code, no store changes; 663+ tests as of
the purge stand.

## The design dialogue (BL §58–61)

One continuous thread, four ruled sections:

- **§58 — chemistry per composite occurrence, RULED** (`634db20`,
  `a68f4d0`, `53bbe67`).  Anode and cathode are structurally the
  same parts differing only in chemical content; placing chemistry
  per occurrence *must* be possible — the recurring reuse pattern of
  process modelling, not battery-specific.  Mechanism: default
  placements + per-occurrence placement override — the pin/override
  pattern one level down.  Composites are authored complete (§33),
  use sites override allocations/hosted reactions/permeabilities
  keyed by occurrence path.  The permeability amendment: `permeable`
  is load-bearing, not optional — unrestricted propagation floods
  every compartment (the zero-row/epsilon hack of the purged frame);
  semipermeability belongs to the medium-owning composite, host seam
  arcs are simple connectors; derivation from aggregation state is
  the default physics, explicit placement reserved for engineered
  selectivity.  Declared-contract surface deliberately deferred —
  cell-01 teaches the contract before it freezes into vocabulary.
- **§59 — electrons are not species, RULED** (`c690748`).  The
  scheme never contains an electron component; presence logic is
  purely material (ions, solids, neutrals).  Electrode reactions
  enter over material species only (`Zn → Zn²⁺`); the charge
  imbalance is stoichiometric content of the var/expr layer (`z_e`
  in the `nu` tables, the electrical affinity part, plate
  bookkeeping).  Charge is never a firing precondition.  `distribute.py`
  survived the purge intact but no live species artefact exists
  today — the engine has never run against the entity foundation.
- **§60 — the base frame settled** (`4664ac7`).  Transport within
  phases, conversion at interfaces — disjoint, not competing.
  Storagelessness is per-token: the same wire is algebraic in charge
  and dynamic in energy.  In distributed electrolytes volumes are
  dynamic in species, algebraic in charge, dynamic in energy — the
  algebraic charge balance IS the electroneutrality constraint,
  structural never authored.  **Bulk potential φ is the algebraic
  unknown (multiplier) of that constraint** — user-confirmed; plates
  anchor the field from the boundaries, migration fluxes respond to
  `μ + z·F·φ`.  No electroneutrality equation, no Poisson stiffness.
  User's meta-observation recorded: *making things more fundamental
  requires unusual formulations of the engineering-convenient
  approaches, allowing a more generic abstraction.*
- **§61 — presence-derived conversion hosting, RULED** (`4d37f91`).
  The full content is in BL §61 and `rules.md` R-MOD-6; the load-bearing
  points:
  - conversion-capable capacities structurally activate every scheme
    reaction whose *complete reactant or product side* is visible —
    no `hostsReaction` licence in the target semantics (migration-era
    input only);
  - activation is direction-free at complete-side granularity;
    partial sides do not activate;
  - visibility is read-only — the heterogeneous locus reads adjacent
    plate inventories, never writes back; transport arcs are the only
    presence-propagation channel;
  - writes of appearing species are side-aware through
    aggregation/phase declarations (scheme doesn't carry them yet —
    the mixture-key prerequisite);
  - **presence is structural possibility, never an amount**; initial
    loading is amount-layer data — time-zero injection *or*
    initial-condition content, alternative representations of one
    inventory, never additive;
  - metal-side supply: the short transport leg is interim; the honest
    refinement is a moving reaction front (downstream machinery).

`cell-01-design-draft.md` §8 records the composition consequences:
five parts, chemistry per occurrence, initial loading as occurrence
content.

## Documentation pass (evening)

- **`4d37f91`** — BL §61 realigned across the living docs:
  `rules.md` R-MOD-6 (normative extract incl. the presence/amount
  clause), `design-principles.md` §9 + two gap entries,
  `species-status.md` (concept + implementation gaps),
  `concepts-and-architecture.md` §3.3/§4, `what-am-i-authoring.md`
  (guidance), `cell-01-design-draft.md` §8.  *Note: the doc pass was
  interrupted by a session crash mid-way and completed by
  reconstruction — worth knowing only because the crash explains why
  one commit covers what would otherwise have been two.*
- **`5174bed`** — design drafts classified as **Tier D** in
  `docs/README.md`: two-phase lifecycle — living while the design is
  open, converting to an append-only narrative record when promoted
  or built (status-header flip).  Classification follows the status
  header, not the filename.  `cell-01-design-draft.md` references it.

## Tomorrow's start

**Unchanged critical path from 2026-12-05: the piecewise-expression
construct ruling discussion** — still blocks the Podlaha Table IV
electrolyte curation and the `Rp < 0` forward-only precipitation
clip.  The three design questions posed in the 2026-12-05 handoff
stand (what the construct is; differentiation at kinks; codegen shape
per dialect + editor UI).

New since yesterday, insert into the implementation order:

- **conversion-distribution migration** — `distribute.py` rewrite
  per BL §61 (propagation vs read-only visibility split,
  presence-derived hosting, either-side activation, side-aware
  writes).  Requires the aggregation/phase declarations
  (mixture-key prerequisite).  Regression tests land with it.
- **initial-loading presence seeding** — unresolved machinery; the
  closed cell is its first consumer.  Both are prerequisites of the
  flashlight build, which remains the end of the implementation
  order.

Order otherwise as 2026-12-05: piecewise → constants migration →
data-layer machinery → mixture-key derivability → entity-foundation
machinery (states inversion) → closure artefact lines → curation
surfaces → the flashlight per `docs/cell-01-design-draft.md`.

## State pointers

- Repo clean, pushed through `5174bed` + the handoff commit.
- Normative layer current: `rules.md` R-MOD through 15, R-DATA
  through 14; `design-principles.md` through §23 (+ §9/§21
  amendments, gaps list current through 2026-12-06).
- Doc governance: four classes A–D in `docs/README.md`;
  `entity-foundation-draft.md` and `parameter-data-design-draft.md`
  are narrative records; `cell-01-design-draft.md` is the live
  Tier D draft.
- No live species artefact exists since the purge — the first one
  will be authored for cell-01 against the *new* semantics; the
  engine migration precedes it.
- Memory database entry current through `5174bed` (BL §61 content +
  Tier D).
