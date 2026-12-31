# Session handoff — 2026-12-31

## Conversion-distribution migration (2026-12-31 morning)

BL §61 migration implemented, with three user rulings in dialogue
that amend the interface picture:

- **The surface is an artifact** — a material interface abstracts
  to a surface plus small volumes left/right where things happen.
  Conversions occur in volumes, never in surfaces; the middle
  "conversion locus" evaporates as a reaction host.  Surface excess /
  coverage is inventory of the thin interfacial volume region.
- **Chemistry is volume-local** — each volume hosts its own reaction
  set; reactions need not coincide across the interface but MAY when
  species cross.  Continuity conditions couple state, never process.
- **Some species pass through the surface** — the coupling is an arc
  whose black/white classification does double duty: white species
  propagate through it ordinarily; black species never cross yet
  remain visible read-only for activation; the classification feeds
  the side-aware write compatibility.
- **The anchoring rule** — a reaction activates in a volume only
  when a member of the complete firing side is present in the
  volume's OWN inventory.  Without it, electrolyte-only reactions
  would fire in metal volumes through mere visibility.
- **Implementation observation** — with bidirectional white
  propagation, the side-aware write target is presence-neutral for
  white species; its bite is the problem reports and downstream
  conversion-term placement.

Implementation: `distribute.py` rewritten — presence-derived hosting
(`hostsReaction` no longer consumed; the capability now means
conversion-capable), direction-free activation with anchoring,
coupling visibility read-only, side-aware writes with
`ambiguous-side`/`undeclared-side` problems.  Service feeds
`conversion_capable` from the `reaction_host` capability.  19
regressions in `test_distribute.py`; suite 903 passed.

**Open seams:** the `coupling` arc flag is engine-ready but no
service wiring populates it yet — interface content vocabulary
(plates, surface artifact representation in the modeller) is pending
content/ontology work; `hostsReaction` placements persist in schema
but are inert — stripping them is a content migration once the
modeller UI stops writing them.

## The ProMo-agent objective and the primer (2026-12-31 afternoon)

User revealed the strategic objective: train the agent on the user's
thinking pattern and jointly build the knowledge base for a future
**ProMo agent** — a help extension attached to ProMo assisting
modelling users.  The means: startup-knowledge documents in the repo.

- **`docs/agent-primer.md` seeded** (`1dab4cd`) — Tier-B living,
  wired into the `AGENTS.md` bootstrap chain between `rules.md` and
  `design-principles.md`: what is enforceable → how to think → why.
  Contents: epistemics (rules distilled in dialogue, never imported;
  external knowledge as discussion input only); the worldview in
  five moves; reasoning patterns with birth records (artifact test,
  anchoring move, volume-local process/coupled state, black/white as
  declaration-not-wall, emission follows semantics); negative
  knowledge (reflexes to suppress — inverse equations, rates as
  states, imposed electroneutrality, authored dissipation,
  epsilon-inventory hacks, imported aggregation rules, silent
  guessing); the working-with-the-user contract.
- **Distillation practice established:** when a dialogue ruling
  lands, extract the reasoning MOVE into the primer, not just the
  rule into the principles — same commit.
- **Machine independence ruled** (`15e2e38`): the user works on
  multiple computers; the repo is the only cross-machine channel,
  agent memory systems are per-machine caches.  Session state,
  rulings and queue position land in the repo docs at every
  milestone, never only in memory.
- **User directives on method:** external knowledge is legitimate
  discussion input but never auto-implemented; new rules enter only
  through careful dialogue distillation.  Fluid-in-solid diffusion
  is common — never claim negligible.  Aggregation-declaration
  derivation is open, unruled design territory.
- The primer is a first draft awaiting user refinement; growing the
  corpus (modeller-facing help scenarios feeding off
  problem-catalogue/what-am-i-authoring) is a named next direction.

Queue unchanged: curation surfaces → flashlight; content task:
extend `test_01` species distribution to cover lumped/environment
nodes.
