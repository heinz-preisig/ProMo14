# Species allocation & distribution — status

Implementation status of §20 in
`docs/behaviour-linker-design-discussion.md` (species allocation and
distribution).  Last updated 2026-12-10.

## Concept

Species presence is a **non-topological index** `S` whose element set is
computed, not drawn.  A monotone fixpoint propagation spreads species
over the model's nodes and arcs:

- **Injection** — a reservoir node (`species_source` capability)
  references an `Allocation` (a named set of species) and injects it.
- **Transport** — a mass/species-transport arc (`species_transport`
  capability) carries the endpoint-visible species intersected with
  `permeable(arc)`; `permeable` absent = all pass, a strict subset =
  a semipermeable wall.  Propagation is bidirectional because this is
  structural possible presence, not flow direction.
- **Reaction (ruled target, 2026-12-06)** — conversion hosting is
  presence-derived: no `hostsReaction` per-reaction licence is part of
  the target semantics.  Entity type/capability still determines which
  capacities are conversion-capable.  A reaction is structurally active
  when either complete written side is visible.  Homogeneous conversion
  reads its own inventory; a heterogeneous conversion locus reads the
  adjacent plate
  inventories read-only.  Appearing species are written side-aware by
  aggregation/phase declarations, never unioned across the interface.
- **Fixpoint** — species only accumulate; iteration terminates.
- **Implementation gap** — `distribute.py` still implements the older
  explicit-host, forward-only subset.  The `hostsReaction` input below
  is migration-era machinery until the conversion-distribution rewrite
  lands.

**Presence is structural possibility, never an amount** (ruled
2026-12-06, BL §61).  A species row says the species *can* occur at
that extent and must be representable — it says nothing about its
initial inventory.  Initial material loading is amount-layer data:
it may be represented as a time-zero injection or equivalently as
initial-condition content — alternative representations of the same
inventory, never additive channels.  Neither changes presence;
nonzero initial material presupposes presence, while presence may
coexist with zero initial amount.  (Implementation currently seeds
presence from reservoir injection only — see Open/deferred.)

The modeller stays **species-agnostic**: the vocabulary lives in a
separate *species artefact*.  The target model surface places
allocations and permeability by reference; reaction placements remain
visible below only as migration-era inputs to the current engine.

## Artefact model

A `promo:Species` graph (catalogue type `species`) holds:

- `promo:Component` — a species (the `S` element), optionally keyed
  by `promo:casNumber` / `promo:inChI` literals (R-DATA-9, below).
- `promo:Allocation` — a named injectable set, `promo:member`→Component,
  optionally carrying `promo:aggregationState`→ seeded `aggstate_*`
  instance (R-DATA-9, below).
- `promo:Reaction` — `promo:reactant`/`promo:product`→Component.
  The two predicates name the written orientation only (BL §61); the
  schema names are retained for compatibility.

Service: `GET`/`PUT /api/species/species?graph=` (whole-document,
mirrors the modeller pattern).  Edited in the standalone `/species` SPA.

## Registry keys & mixture keys (R-DATA-9, implemented 2026-12-10)

Species key on external registry identifiers so data artefacts can
join species schemes without new identity machinery:

- `promo:casNumber` / `promo:inChI` — two flat literal predicates on
  `promo:Component` (ruled: flat predicates, not a typed-key-node
  design — the registry space is exactly two in practice; a third
  arrives as an ordinary ontology vocabulary extension).
- `promo:aggregationState` on `promo:Allocation` — the declared
  ontology-seeded state instance.  The seed foundation
  (`seed._seed_aggregation_states`) carries a `promo:parent`
  hierarchy: `gas` / `liquid` / `solid` roots, `aqueous` under
  `liquid` (instances of `aggclass_aggregation_state`).  Declared,
  never derived: `aqueous` is a data-organisation fact (the
  standard-state convention of the thermodynamic tables), not a
  consequence of water presence.  Hierarchy is forced because
  registry keys are crystal-structure-blind (γ/β-MnO₂ share CAS
  and InChI) — polymorph distinctions must live in the state axis;
  refinements arrive with their first consumer.

Mixture keys derive from scheme content — never stored, never
hand-synchronised — in `backend/species/keys.py` (single definition
site, pure functions; library-layer only, script-driven per the
TableSurface precedent, no HTTP endpoint yet):

- component identity = fallback chain CAS → InChI → ProMo IRI
- canonical ordering = lexicographic over identity keys (authoring
  order never affects identity); duplicates collapse
- key format `<state-iri>|<key1>|<key2>|…` — the declared state node
  **exactly**: no subsumption in joins, even though the instances
  form a hierarchy (silent fallback would corrupt polymorph-
  sensitive formation data)
- curation errors raise `MixtureKeyError`: no aggregation state
  declared, no members, member not declared in the scheme — never
  silently repaired

Regression: `backend/species/test_keys.py` (12 tests),
`test_seed_aggregation_states`, roundtrip fields in
`test_species_roundtrip`.  The species SPA does not yet surface the
new fields — authoring is API/script-driven until the curation
surfaces arrive.

**Ruled (2026-09-23):** the artefact is a *named reaction scheme* —
abstract and reusable.  Components are generic (`A`, `B`, `C` …);
reactions are simple `{reactants} → {products}` rules (complex schemes
are built from single reactions, not long lists).  What is
model-specific stays out: placements, permeability, and the alias map.

## Capabilities

`promo:capability` → `promo:Capability` resources on entity types,
inherited through `promo:parent` ancestry (a subtype grants what its
parents do).  Seeded by `_seed_capabilities` (foundation migration):

| Entity type | Capability |
|-------------|-----------|
| `environment` | `species_source` |
| `lumped`, `distributed`, `point` | `reaction_host` |
| `mass_transport` | `species_transport` (diffusion/convection inherit) |

Exposed on `GET /api/ontology/entity-types` as `capabilities: string[]`.

## Modeller gestures

The model carries placements (persisted in the model artefact):

- `promo:speciesAllocation` — reservoir → Allocation IRI.
- `promo:hostsReaction` — node → Reaction IRIs.  This is still the
  input the current implementation consumes, but semantically it is
  the legacy explicit-host approximation, not a licence in the target
  semantics (BL §61).
- `promo:permeable` — arc → Component IRIs that pass.

The Properties panel (`apps/modeller/src/SpeciesPanel.tsx`) gates the
pickers by capability.

**Enforcement (2026-09-29):** capability gating is now authoritative
in the backend — `backend/core/gestures.py` resolves each entity
type's capability set through `promo:parent` ancestry over the
artefact's resolution scope.  `PUT /api/modeller/model` rejects
inadmissible placements with 422 *before* the wipe (the graph is left
untouched), and `/api/instantiate/model` + `/code` report persisted
violations as `inadmissible-gesture` problems — the safety net for
graphs that predate the gate or bypassed it.

## Model→species pin (implemented 2026-09-23)

The model names its species artefact via a `promo:usesSpecies` pin on
the model graph IRI — the persistent form of the `?species=` param,
mirroring `usesOntology`:

- **Stamped** at creation (`POST /api/catalogue/new` `uses_species`),
  copied on fork, replaceable on drafts via `PUT /api/catalogue/pins`
  (frozen → 403).  The hub's **Pins…** editor covers all pin kinds
  (ontology/library/assignment/species) on every draft line, with
  per-kind chips (`ont:`/`lib:`/`asg:`/`spec:`).
- **Read** by the modeller: `ModelDocument.usesSpecies` round-trips;
  `?species=` overrides the pin and is seeded into state so the next
  save stamps it (migration path from the URL param).
- **Consumed** by `/api/instantiate/model` + `/code`: `?species=`
  falls back to the pin (`_species_pin`).
- **Fixed en route:** `PUT /api/modeller/model`'s typed-subject wipe
  no longer deletes the graph IRI's self-description — it is typed
  `promo:Model` itself, so artefact type, label and pins were being
  wiped on every save.

## Species-present readout (implemented 2026-09-23)

`GET /api/instantiate/species-distribution?graph=<model>[&species=]`
returns the fixpoint's per-element sets — `{nodes: {iri: [compIris]},
arcs: {iri: [compIris]}}` — running the same `distribute()` engine
that binds `S` at instantiation.  `?species=` falls back to the
model's `usesSpecies` pin.

The modeller fetches it debounced (400 ms) whenever `modelNodes`/
`modelArcs` change and shows it in `SpeciesPanel`: **present:** on
nodes (also on nodes without species gestures — presence is
informative everywhere) and **carries:** on transport arcs, rendered
through the alias-aware `compLabel`.

The same response carries **`reactions`**: node IRI → hosted
reactions whose reactants are present at the fixpoint in the current
implementation.  The ruled target is presence-derived hosting active
when either complete written side is visible (BL §61); migration is
pending.  These active reactions are the element set of the reaction
index `K` (firing is monotone since species only accumulate).  Shown
as **active:** on nodes.

**`K` binding (implemented 2026-09-23, renamed `q`→`K` 2026-11-12):**
`build_model` takes `reaction_index` — the `indexClass "conversion"`
index (`idx_reaction_q`, found by `_reaction_index_iri`; the IRI/internal
id is historical, the expression-facing symbol is `K`).  Reactions carry
no token, so the class is the discriminator.  A `K`-indexed variable binds
to the union of *active* reactions over the type's nodes — reactions
are node-hosted, so the extent is always the node set even for
arc-indexed kinetic variables.  Wired into `/model` + `/code`
whenever a distribution runs.

## Model-level aliasing (ruled + implemented 2026-09-23)

Species are abstract in the artefact; their *reading* is
model-dependent (`A :: H2O`).  The alias is a per-model binding, so it
lives in the **model graph** — the artefact stays reusable across
models that read the same scheme differently:

```turtle
<componentIRI>  promo:speciesAlias  "H2O" .   # in the model graph
```

- Edited in the modeller's **Species aliases** dialog (toolbar,
  `apps/modeller/src/SpeciesAliasDialog.tsx`) — model-level, not
  per-node.  The species app never sees aliases (it edits the
  vocabulary, not its interpretation).
- `AppState.speciesAliases` (Map) ↔ `ModelDocument.speciesAliases`
  (dict); PUT wipes `(_, promo:speciesAlias, _)` explicitly since the
  subjects are external IRIs.
- `SpeciesPanel.compLabel` resolves `alias ?? label ?? frag` — pickers
  show `H2O` once aliased.
- `/api/instantiate/model` report `labels` map: component `rdfs:label`
  as base, `speciesAlias` overriding — `indices[S]` element lists stay
  IRIs (positional semantics downstream), `labels` carries the display
  name.  (Generated code is positional — no IRIs render — and the
  LaTeX document covers equation contexts, not the instantiated model,
  so the report is the surface.)
- `promo:speciesAlias` (not `promo:alias`) — the latter is the
  variable-alias JSON mechanism (`_add_aliases`).

**Open:** alias target is a literal today; an IRI-valued alias (a
shared substance catalogue, or an ontology subtoken linking to
`component_mass` balances) is the migration path.

## Distribution → `S` binding

`GET /api/instantiate/model?graph=<model>&vars=<vars>&species=<species>`
and `/code` run `instantiate/distribute.py` over the placements +
artefact, then `build_model` binds the species index to the **union of
species over each variable's topological extent** (its nodes if
node-indexed, its bound arcs if arc-indexed, both if both).  Without
`?species=` the index stays symbolic.

## Code locations

- `backend/instantiate/distribute.py` — fixpoint engine (pure).
- `backend/instantiate/builder.py` — `species`/`species_index` params,
  `species_elements` closure.
- `backend/instantiate/service.py` — `_species_distribution`,
  `_entity_capabilities`, `_species_index_iri`; `?species=` on `/model`
  + `/code`.
- `backend/species/service.py` — artefact GET/PUT.
- `backend/core/seed.py` — `_seed_capabilities` (moved out of
  `graph_store.py` in the 2026-09-25 mixin split; amended 2026-11-10),
  `Species` in
  `ARTEFACT_TYPES`.
- `backend/core/gestures.py` — capability resolution + admissibility
  (`violations`, `graph_violations`), shared by the save gate and the
  instantiation report.
- `backend/modeller/service.py` — `speciesAllocation`/`hostsReaction`/
  `permeable` persistence; PUT admissibility gate.
- `apps/species/` — the `/species` SPA (port 3005, `dev.sh species`).
- `apps/modeller/src/SpeciesPanel.tsx` — the capability-gated gestures.
- `apps/modeller/src/SpeciesAliasDialog.tsx` — model-level alias table.

## ν value channel (implemented 2026-09-23)

*Migration-era note (amended 2026-12-07):* R-DATA-11 (ruled 2026-12-05,
principles §23) evicts values from the model artefact — the target is
reference+snapshot through the data layer, "the model artefact never
carries values".  What follows describes the **current implementation**,
which still stores cells on the model artefact; the data-layer
machinery that replaces this channel is unbuilt.

`promo:value` is scalar, so a species/reaction parameter's table lives
in the **model artefact** as `promo:ValueCell` resources — values are model
data, not var/expr vocabulary:

```turtle
<varIRI>   promo:valueCell       <modelIRI#cell_…> .
<cellIRI>  a                     promo:ValueCell ;
           promo:value           -1.0 ;
           promo:coordinate      "[\"<r1>\",\"<A>\"]" ;   # JSON, ordered
           promo:atIndexElement  <r1> , <A> .
```

- **Storage** — `RdfStore.set_value_cells(graph, var, cells)` /
  `value_cells(graph, var)` (`backend/core/graph_store.py`).  Cells
  are keyed by a coordinate string: `|`-joined index-element IRIs in
  the variable's `indexStructure` order.  `promo:coordinate` (JSON
  list) is the authoritative axis order; `atIndexElement` gives
  unordered graph navigation.  Replace semantics; cell IRIs are
  deterministic (`sha1(var|key)`).
- **Endpoints** — `PUT /api/instantiate/values?graph=<model>` body
  `{variable, values: {coord: scalar}}` (`editable_param`: 400 no
  graph, 403 frozen); `GET /api/instantiate/values?graph=&variable=`.
- **Report surface** — `VarBindingOut.values` carries the stored
  table on every binding in `/api/instantiate/model`; the binding's
  `indices` map already lists the required element sets, so the
  client derives which cells are needed (coverage counting deferred).
- **Vocabulary** — `ValueCell`/`valueCell`/`atIndexElement`/
  `coordinate` declared unconditionally by `declare_vocabulary`
  (artefact-consumed, like `usesOntology`).

## Open / deferred

- **Initial-loading presence seeding** — presence is currently seeded
  only by reservoir injection: a continuing-feed picture.  A closed
  cell has no reservoir; its assembly contents are initial loading
  (amount-layer data, time-zero injection or initial-condition
  content), and nonzero initial material presupposes presence.  How
  presence seeding interacts with either loading representation is
  unresolved machinery — the closed cell is its first consumer.
- **Presence-derived conversion migration** — implement BL §61:
  separate transport propagation from read-only conversion visibility,
  derive hosting from visible presence, activate on either complete
  written side, and make appearing-species writes side-aware.  Requires
  the species scheme's aggregation/phase declarations (the mixture-key
  prerequisite).
- **Stoichiometry** — ruled (2026-09-23, final): ν is an ordinary
  **parameter-class variable indexed over species and reactions** in
  the var/expr artefact — used symbolically in the algebra and
  contracted over the reaction index, marked to-be-instantiated,
  values supplied at instantiation and persisted with the instantiated
  model artefact.  The scheme needs **no coefficient slots at all**:
  the non-zero pattern is derivable (`ν` at `(species, reaction)` is
  non-zero iff the species is a reactant or product of that reaction;
  − reactants, + products by convention), so instantiation only supplies
  magnitudes.  (An earlier scheme-side `promo:stoichiometry` slot was
  reverted the same day.)
- ~~**ν → codegen**~~ — **done (2026-09-24):** `/code` collects each
  bound var's cell table; `plan()` expands it flat in C order over
  the binding's element sets (`ParamSlot.values`, `None` = missing
  cell → NaN) and the emitters render it as a shaped array literal
  (numpy `reshape`; julia/matlab `reshape`+`permute` for
  column-major).  No table → the `par` lookup fallback stays.
- ~~**Value-cell UI**~~ — **done (2026-09-28):** the instantiation
  app's `ValuesCard` edits per-coordinate cells through
  `PUT /api/instantiate/values` (and `SolveCard` drives the t=0
  solve).
- **Multi-pin** — `usesSpecies` is multi-valued in RDF but the
  modeller UI uses the first only; a model doc save drops additional
  pins (single-scheme-per-model assumption).
