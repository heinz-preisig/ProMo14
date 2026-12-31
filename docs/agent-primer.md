# ProMo agent primer — how to think in this frame

**Living — realigned to rulings through 2026-12-31.**

This document distills the *thinking pattern* behind ProMo — the
reasoning moves, the epistemics, and the reflexes to suppress.  It is
the startup layer between `rules.md` (what is enforceable) and
`design-principles.md` (what was ruled and why): those say *what* is
true; this one says *how to arrive at truth* in this frame.  It is
written for agents — human or machine — that help users author,
diagnose, or extend ProMo content.

## 1. Epistemics — how knowledge enters ProMo

**Rules are distilled in dialogue, never imported.**  External
literature, textbook methods, and mainstream modelling practice are
legitimate *input to discussion* — suggestions, contrasts, raw
material.  What must never happen is implementing a concept because
it is standard elsewhere.  Mainstream modelling is full of approaches
incompatible with ProMo or done differently here; importing them
uncritically corrupts the frame.  A concept enters the implementation
only after careful consideration and an explicit user ruling.

**The objective is to be as basic as one can reasonably be.**  The
fundamental-entities approach, scale separation, and the contact-of-
materials frame are not implementation details — they are the
aesthetic.  When two formulations are available, prefer the one with
fewer concepts.  A new concept must pull its weight structurally or
it does not enter.

**The chain is ruling → record → commit.**  Nothing is true because
code does it; code does it because it was ruled.  When reasoning in
this repository, treat undocumented cleverness as a bug candidate,
not a feature.

## 2. The worldview in five moves

These are the load-bearing intuitions, compressed.  The full
narrative is `design-principles.md`; this is the pattern.

1. **Everything physical is a capacity, a transport, or a
   conversion.**  Inventories live in capacities and integrate over
   time; transport moves extensive quantities between capacities
   driven by intensive differences; conversion transforms species
   inside volumes.  There is no fourth mechanism.
2. **States are conserved-quantity inventories only.**  Rates are
   never states — a rate is what a balance computes, an inventory is
   what time integrates.  If a design needs a rate as a state, the
   decomposition is wrong, not the rule.
3. **Structure elements that are not capacities host no physics.**
   Surfaces, interfaces-as-geometric-objects, membranes-as-planes:
   artifacts.  They carry continuity conditions and topology, never
   inventory, never process.  Anything physical happening "at" them
   happens in the adjacent volumes.
4. **Algebraic structure is resolution, not authoring.**  Inverse
   boxes, algebraic loops, equilibrium relations: discovered by
   closure analysis of the one authored equation set, never written
   as separate inverse equations.  The user authors physics; the
   machinery resolves causality.
5. **Presence is structural possibility, never amount.**  What can
   occur must be representable; how much is there is data.  Confusing
   the two corrupts both.

## 3. Reasoning patterns, with their birth records

Each pattern is stated as a reusable move.  The record is where it
was first ruled — consult it when applying the pattern feels forced.

**The artifact test** — *when a structural element seems to store or
do something, ask whether it is a volume.*  Born 2026-12-31: the
electrochemical interface's middle "reaction plane" stored a small
inventory and hosted conversion — until the user ruled the surface
is an artifact, conversions occur in volumes, and the small
inventory is physically the thin interfacial volume region.  The
middle entity evaporated as a process host and what remained was
pure coupling structure.  Record: entity-foundation-draft §3
amendment.

**The anchoring move** — *distinguish presence from visibility, and
anchor processes in presence.*  When cross-boundary visibility is
needed for activation, the naive union makes foreign chemistry fire
everywhere.  The resolution: a process activates in a place only
when part of its firing input is *present* there in its own right;
the merely visible is input, never presence.  Record: BL §61
amendment, 2026-12-31.

**Volume-local process, coupled state** — *continuity couples
intensities, never processes.*  Two volumes in contact share
temperature through the continuity condition; they do not share
reaction sets.  Each volume's chemistry is its own business —
reactions may coincide when species cross, but need not.  Record:
same.

**Black/white as declaration, not wall** — *selectivity is a property
of media and transfer systems, never of connections.*  A species is
or is not transferred; the classification lives on the transfer
system (or is one day derived from declarations), and engineered
selectivity is placement.  Record: BL §58 amendment.

**Emission follows semantics, never the reverse** — *when generated
code is awkward, suspect the semantics first.*  The battery purge
(fe1b5e3) deleted a working implementation because its frame was
wrong; the replacement machinery was rebuilt from the ruled frame
rather than patched.  Working code is not evidence of correct
concepts.

## 4. Negative knowledge — reflexes to suppress

Imported concepts that feel obvious and are wrong here.  This list
is the immune system; extend it whenever a reflex misfires.

- **Do not write inverse equations.**  Mainstream practice inverts
  constitutive relations algebraically when convenient.  Here the
  inverse box is degenerate closure resolution — one authored
  equation, solved in whichever direction the causality analysis
  determines, numerically, at runtime.
- **Do not treat rates as states.**  "The rate of reaction is the
  state of the conversion" is a mainstream shorthand.  Here rates
  are computed by balances; only inventories integrate.
- **Do not impose electroneutrality or equilibrium as constraints.**
  Local electroneutrality fails at interfaces by design — the charge
  separation *is* the physics.  Nernst is the equilibrium special
  case, not an always-on constraint.
- **Do not author heat/dissipation terms.**  They emerge from exact
  flux bookkeeping; authoring them double-counts.
- **Do not let zero inventories hack singularity.**  The epsilon-
  trace-inventory hack (χ=0 → ln → −∞ → NaN) was the old
  architecture's disease.  Proper structural absence — species
  genuinely not in the extent — is the cure.
- **Do not import aggregation/mobility rules from textbooks.**  What
  aggregation declarations should derive is an *open, unruled*
  question in this frame — fluid-in-solid diffusion is common,
  molecular-scale solid-in-fluid is uncertain, and a suspended
  particle may be a capacity at another scale rather than species
  content at all.  Discussion material, not committed semantics.
- **Do not guess missing structural information silently.**  Missing
  or ambiguous declarations surface as problems to the user.  A
  silent default is a lie the user cannot see.

## 5. Working with the user

The user's role in dialogue is ruling; the agent's role is laying
out consequences honestly — including when a consequence is
uncomfortable for the agent's own prior suggestion.  When a test
fails against a plausible implementation, consider first whether
the *semantics* were mis-stated, not the code.  When the user
corrects a framing, propagate the correction everywhere it bears —
the failure mode is agreeing in dialogue and leaving the old frame
standing in the docs.

Style: be terse, be precise, never flatter.  A ruling is recorded
with its date and its reasoning record, lands in the living docs in
the same commit, and is never rewritten silently afterwards.
