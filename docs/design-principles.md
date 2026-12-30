# Design principles — ProMo14

Living — realigned to rulings through 2026-12-29.

Curated record of the global ideas and the deliberate deviations from
mainstream modelling of controlled physical systems.  Each entry states
the principle, its rationale, and where it is encoded so the rationale
survives across sessions and contributors.

Read this first when picking up work on the suite — the ontology and the
test suite carry the enforceable details; this document carries the
*reasoning*.

---

## 1. Semantics lives in the ontology, not in code

Code reads ontology-declared categories — `indexClass`, `tokenKind`,
`capability`, mechanism→token (`promo:token` on grouping entity types),
entity-type ancestry — rather than hardcoding meaning.  When a needed
semantic does not exist, **extend the ontology**; never special-case
code.

*Encoded:* `promo#` vocabulary = types only; instance IRIs under
`{graphIRI}#`.  Ancestry patterns: `core/capabilities.py`.

## 2. Equations are purely symbolic; instantiation is numeric-only

The expression language has **no numeric literals by design** — equations
carry *all* relations; instantiation carries only literal numbers.
Computed values must be `initialise`-class equations — relations
that hold *only* at time zero — never expression-valued cells.
Initial conditions are data, not equations: direct value-cell pins
or measured secondary-state values inverted through the
state-variable box (§27, ruled 2026-12-13).

*Decision:* user-ruled 2026-10-28 (`docs/value-expression.md` records the
rejection after an implemented-then-reverted attempt).  Do not re-propose.

- **Corollary (ruled 2026-11-24, BL §48): a recorded equation must be
  a true relation.**  `m := dmdt` was runtime-correct only because the
  emitted slot named `dmdt` carries `∫dmdt` — as a flat equation it
  was false and the consistency checker rightly errored.  The honest
  record is `m := Integral(dmdt :: t in [to, t])`; emit interprets a
  `DefInt` over a declared state to the running bound as the
  accumulator slot (`PlanBlock.alias_of`), so the pun lives in
  generated code, never in the artefact.

- **Corollary (ruled 2026-11-24, BL §51): a derivable property may
  still be instantiation data.**  `h := ParDiff(H, n)` is the true
  relation and stays in the library — but a scope that does not
  carry the EOS layer cannot sequence it, so `etype_lumped` takes
  `h` as `instantiated` property data (the `Mm`/`N` pattern).  The
  choice is per-assignment, never per-variable: both the equation
  and the instantiation channel coexist.

- **Corollary (amended 2026-12-02): content-of-state accumulators
  are bare running integrals; the slot carries the total.**  The
  form is `x := Integral(dx :: t in [to, t])` — nothing else: the
  ODE slot *is* the accumulated quantity (slot-is-total), and the
  initial content enters through the state IC pins, not through an
  additive datum inside the equation.  `E_51` carried a `+ no`
  wrapper — the lone anomaly among `qel`/`H`/`P`/`theta`/`m` — and
  a horizon-form `[to, te]` bound; both defeated the passthrough
  alias, so species inventories emitted as a re-quadrature of the
  slot, a factor-(te−to) amplification of all species dynamics.
  Now bared and running-form.  Companion numerics: the emitted
  `t=0` solve seeds from the IC pins — nonlinear residuals
  (inventory-derived quantities) can be unevaluable at a zero
  start.  Record: `docs/session-handoff-2026-12-02.md`.

## 3. Tokens describe semantic connectivity, not a second equation algebra

Amended 2026-11-12 (BL §38): token declarations answer which
networks may connect and which physical mechanisms move or are driven by
which quantities. They are not manually coordinated exponent vectors.

| Layer | Declaration | Answers |
|-------|-------------|---------|
| Connection rules | `promo:sharedToken` | What may flow between domains? |
| Mechanism groups | `promo:token` | Which token family does this mechanism move? |
| Mechanism leaves | `promo:drives` (set-valued) | Which effort token drives this mechanism? |
| Variables | `promo:carriesToken` | Which networks license this variable at a connection? |

**Arcs declare no token** — carrier category only. The connected entity
semantics and ontology rules determine what the connection means.
Membership matching uses token ancestry comparability and the declared
carrier kind. Units and indices remain the equation algebra's checked
signature; membership neither generates nor constrains token exponents.

Amended 2026-11-13 (BL §39): a token-flow arc asserts continuity
of effort and flow, so the effort pairing is **derived at connect time**,
never stored on the arc — a `function:effort` port couples iff the peer
exports a `function:effort` variable carrying a token comparable to the
mechanism's `promo:drives`. Missing effort reports
`effort-unavailable`; the rule does not apply to non-effort ports.

Amended 2026-11-15 (BL §43, §44): **export is
classification-driven** — a `function:flow` variable is peer-readable
across a contact without `portVariable`; the flag stays as the
explicit override for non-flow exports (BL §43).  **Demand stays
declared** — `hasPortVariable` is the entity type's contract, and a
declared flow port that binds nothing (no carrier-matching arcs, or
contacts whose peers export no comparable flow) is *absent*, not
unbound: balances specialize to the connected topology and emit no
term for an absent mechanism (BL §44).  `unbound-port` still reports
for non-flow demands — an unconnected effort makes the law ill-posed,
not absent; `ambiguous` and `effort-unavailable` are unchanged.

Manual `tokenVector` authoring, propagation, signature-driven membership,
membership-to-vector defaults and token-signature advisories have been
removed. Existing stored vectors are inactive metadata, retained without
bulk data migration; they do not affect checking or connection licensing.
The previous implementation and API-saved artefacts are preserved at Git
tag **`archive/token-signature-algebra`** (checkpoint `bcbf22f`).

## 4. What carries tokens and what does not — the neutrality ruling

User-ruled (2026-11-05): **extensives, rates/flows, and efforts carry
tokens; frames, coefficients, constants, and geometry stay neutral.**

- Neutral: position (`r_*`), time (`t`, `to`, `te`), direction flags,
  universal constants, transport coefficients (`kConv*`/`kDiff*`/`kQ*`),
  interface areas (`Axy`/`Axz`/`Ayz` — "associated with all transfers,
  so neutral").
- Rationale for coefficients: the transfer *law* computes the
  transferred token via the driving effort — the coefficient's own
  signature is redundant.

*Encoded:* `seed.py _seed_incidence_factors` materialises `F_*`
records token-free and strips legacy declarations at load (foundation
migration — file-level strips alone get resurrected);
`test_graph_store` asserts neutrality.

The neutrality ruling concerns meaningful network membership; it does not
require users to encode algebraic cancellation or coefficient exponents.
Equation checking uses units and indices (amended 2026-11-12, BL §38).

## 5. Mass granularity is a model-objective choice

`token_mass` and `token_component_mass` are **linearly dependent**:
`mass = Σ n_i·M_i` (molar-mass-weighted sum).  A model picks its grain —
crude total mass, or species-resolved component mass.

- The mechanism vocabulary declares only the **family** (`token_mass`
  on `mass_transport`); the grain resolves via token ancestry.
- Overdetermination rule: *all* species of an extent tracked **plus**
  the total ⇒ a redundant balance.  Partial species + total is a valid
  closure (implicit remainder).  The check is cardinality-dependent —
  needs the species-set `S` machinery; deferred until a consumer exists.

Amended 2026-11-25 (BL §32 follow-up): the species grain is the basic
one — the token-level union arc sub-indices `A_mass`/`A_energy` and
their derived `F_mass`/`F_energy` factors were removed.  Nothing
consumed them, every balance contracts per-mechanism legs, and a
union-typed flow var cannot be paired to a mechanism.  Bulk totals
live on the carrier mechanism (convection carries net mass — `E_29`
contracts `A_conv` only); arc-typed vars always declare their
mechanism sub-index.

## 6. Everything is a named graph — artefact lines, pins, resolution scope

One `rdflib.Dataset`; every artefact is a named graph (draft + frozen
versions).  Pins (`usesOntology`, `usesLibrary`, `usesSpecies`,
`usesAssignment`, `usesModel`, `usesDataSource`, `usesClosure`,
`usesData`) form a dependency
DAG — the resolution
scope is self-first, then pins breadth-first.  Reads resolve across the
scope; writes go to the editable graph only (`editable_param` vs
`graph_param`).  `usesDataSource` joined the discipline with R-DATA-5
(2026-12-03): artefacts pin every data source their provenance links
reference.  `usesData` (2026-12-09) pins the subject-scoped data
artefacts an artefact resolves values from — a resource pin like
`usesDataSource`, never a resolution pin: data artefacts carry
values, not var/expr content, so scope must never flow them
implicitly; the explicit copy gesture is the only channel.

*Deviates from:* file-per-model and global-namespace approaches — every
resource is graph-scoped and versioned by artefact line.

## 7. Writes go through APIs; the data files are serialized persistence

`data/*.trig` is serialized store output — apps/APIs only, never manual
edits.  Guards enforce **conscious** semantic change:

- **Additive token declarations exempt** from the structural lock —
  a pure addition (new declaration set ⊇ old) removes no connection
  candidacy and changes no equation semantics; widened from
  untracked-only to any superset addition 2026-11-26 (`e594af2`).
- **Altering/removing carriesToken** on an equation-referenced variable
  remains guarded: membership affects port licensing. The simplification
  does not silently reclassify existing variables or bypass this lock.
- **Fixed signature on used variables** (ruled 2026-11-11): an unused
  variable may be redefined; a used variable must keep its units and
  index structures — every equation attached or rewritten on it must
  derive exactly the declared signature.  **"Used" means foreign
  references only** (amended same day): `via="rhs"`/`"incidence"`
  uses in *other* equations lock; the variable's own defining
  equations (`via="lhs"`) are the definition itself — rewriting them
  is exactly how a signature gets redefined, so they do not lock.
  The write path 409s structural edits gated on foreign refs; the
  editor rejects a signature-mismatched Check result at Accept.
- Frozen (`promo:frozen`) resources are proven — unfreeze first.
- Detached/orphaned resources get swept via
  `DELETE /api/equation/equations/{iri}` (added 2026-11-05 for the
  E_2/E_3 shadow cleanup).
- **Write-path membership guard** (amended 2026-11-12): a connectable
  variable (`portVariable`) requires `carriesToken`. Membership creates no
  algebraic signature. Existing vector metadata is preserved but ignored
  by the checker; no automatic declaration migration is performed.

*Benign delta class:* a stale line may show live-only vocabulary
self-declarations (`a rdf:Property`/`rdfs:Class` stamps the serializer
emits per line) until its next save — seen on model-2/model-3 in the
2026-11-10 review; isomorphic otherwise, self-heals.

## 8. Indices are algebraic, not positional

Index conformity is checked by index **IRI sets** (ordered-union);
`dialect.permute` normalizes operand order to the declared lhs order.
Element-wise `+`/`-` likewise conform by set (ruled 2026-11-13):
the result order follows the left operand and the renderer permutes
the right one (`_align`) for position-bound targets — matlab binds by
label.  A differing index set still fails.
Different index sets bind positionally (flat) — required by loop
residuals.  `subIndexOf` partitions are the mechanism sub-indices
(`idx_arc_convection` ⊂ `idx_arc_mass` ⊂ `idx_arc`); the checker
contracts by exact IRI only — sibling contraction is a known open gap
(`E_29`).  Product notation (ruled 2026-11-14, BL §40): `a * b` is the
index-preserving product — elementwise over shared indices, ordered
union otherwise; `.` is retired and contractions are always explicit
(`reduceSum(body, K)` / `Product(body, K)` name the index to
eliminate — `E_42`: `reduceSum(F_diff * fnd, A_diff)` reduces
`A_diff` while `N,S` survive).  The global consistency report marks
equations over a coordinate-class index (`σ[X]` — `X` binds contact
arcs only at instantiation) **bound-scope** rather than error: their
declared index signature is unverifiable in declared space by
construction, so only units are compared there and binding-scope
typing is checked at instantiation.

Amended 2026-11-22 (BL §45, with same-day refinement): **a bare
incidence factor's node axis is never a contraction index.**  A
`reduceSum`/`Product` over a node-source index whose argument
contains an `[node, arc]`-carrying variable *as a linear factor*
(`effort * F`) is rejected — that form type-checks in declared
space but evaluates the wrong contraction once the effort binds the
contact coordinate `X` in bound scope (the BL §40 zero-flow
incident).  The through-drop spelling is `reduceSum(σ * effort,
X)`.  Incidence factors nested inside nonlinear forms are exempt:
the upwind selector `half * (F - d*abs(F))` contracts `N`
legitimately — there `F`'s node axis *must* contract to select
the upstream node per arc, and `σ[X]` cannot express it.
Detection is structural: the argument splits on top-level `Add`,
and only `Var` leaves reachable through `IndexPreservingProduct`/
`Group` count as linear factors.  Detection keys on the
ontology-seeded `index_source` alias (`node`/`arc`/`coordinate`),
never on `F_*` names; arc-like includes `subIndexOf` sub-indices.
Bound-scope recheck at instantiation remains the backstop.

Amended 2026-12-03 (**same-element-space copies ruled** — promoting
the BL §42 proposal, driven by the SRK EOS analysis in
`eos-worked-example.md`): an object carrying the same element space
on two axes (mixing matrix `k_ij`, Hessian `f_rr`, stress `σ_ij`) is
indexed by *copies* — distinct index IRIs (`S`, `S'`, …) over the
same element set, linked by an ontology same-element-space predicate.
Positional tags are rejected (symmetric tensors make positions
interchangeable; the unique-IRI invariant is what keeps contraction
unambiguous).  Three findings shaped the ruling:

- **No naked outer product is ever needed.**  Every EOS construction
  operation decomposes: the mixing quadratic form
  `ΣΣ n_i n_j √(a_i a_j)(1−k_ij)` is a quadratic form in the matrix
  `(1−k)` with the vector `n·√a` — two nested single-axis
  matrix-vector contractions.  Non-factorizable combining rules
  (van der Waals one-fluid `b_ij`, Wong–Sandler) produce pair
  constructions only *inside contraction bodies*, never as
  standalone materialized outer products.  There is no
  outer-product operator.
- **The matrix type is unavoidable regardless** — `k_ij` is
  irreducibly pair-interaction *data*, valued at instantiation;
  copies answer storage/typing.  But copies alone cannot do the
  algebra: exact-IRI pairing means a vector declared over `S` never
  binds a matrix's `S'` axis elementwise, and implicit compatibility
  is intrinsically ambiguous (both axes match).  Hence `view(x, I,
  I')` — a linear pass-through in the `left`/`right` selector
  family, the only axis-moving construct, expression-local.  Matrix
  axes get durable IRIs (copies, ontology data); vectors move
  between axes explicitly (view).
- **Differentiation interacts**: `∂view(n)/∂n` is a delta straddling
  two axes, so Kronecker deltas carry axis-copy identity and
  collapse binds the side matching the reduction's axis.  This is
  what makes the Hessian `∂²A/∂n∂n` — naturally `[S,S']` — sound,
  which is the Legendre layer's forcing case (§19, Appendix A of
  the Løvfall thesis: `g_σσ = −f_rr⁻¹` needs same-set Hessian
  blocks at second order).

One mechanism serves both known consumers — mixture EOS mixing rules
and the BL §42 tensor layer (stress/strain, stiffness rank-4 as copies
`C, C', C'', C'''`, seeded `δ`/`ε` scheme objects).  BL §42 Stage B
(frame/variance semantics) stays out of scope: additive ontology
metadata later, not a different algebra.  Implementation deferred to
the first consumer; regression tests land with it.

## 9. Species distribution is computed, not declared

The BL §20 fixpoint engine (`instantiate/distribute.py`) computes per-node/
arc species sets `S` and active-reaction sets `K` from topology and
capability declarations — species ride *on* mass-family arcs rather
than getting their own network.  Stoichiometry ν is a parameter-class
variable indexed `[S,K]`, valued at instantiation — scheme equations
need no coefficient slots.  (Reaction index renamed `q`→`K`,
2026-11-12 — ProMo12 convention `N_{S,K}`.)

Presence is **structural possibility, never an amount**: a species row
means that the species can occur at that extent and must be
representable, not that its initial inventory is nonzero.  Initial
material loading is amount-layer data: user-confirmed 2026-12-06, it
may be represented as a time-zero injection or equivalently as part of
the initial conditions — alternative representations of the same
inventory, never additive channels.  Neither changes presence; nonzero
initial material presupposes presence, while presence may coexist with
zero initial amount.

*Amended 2026-12-06 (BL §61):* conversion hosting is
**presence-derived**.  A conversion-capable capacity structurally
activates every scheme reaction whose complete reactant or product
side is visible there; no `hostsReaction` licence is part of the
target semantics.  Entity type and capability still determine which
capacities are conversion-capable; presence derivation replaces only
the per-reaction placement licence.
Over-firing is a kinetics/applicability-data question, while injection,
permeability, and aggregation/phase declarations are the structural
controls.  Reaction orientation is only the written orientation:
activation is direction-free at side granularity, with either complete
side sufficient.  Transport arcs are the only presence-propagation
channel.  A heterogeneous conversion locus reads the adjacent plate
inventories read-only; writes of appearing species are side-aware
according to aggregation/phase declarations, never unioned across the
interface.  The current engine still implements the older explicit-host,
forward-only subset; migration is conversion-machinery work.

## 10. No OWL — RDFS only

The vocabulary deliberately stays at RDFS level: `promo:parent`
ancestry chains supply the subclass/subproperty semantics the suite
needs.  Richer inference is resolved in code over declared predicates,
not in a reasoner.

## 11. The suite emits; the user runs

The suite's contract ends at the **model interface** — it emits
self-contained bundles, it does not execute simulations (ruled
2026-11-05).  Each target's export (`POST /api/instantiate/code/export`)
carries everything an external run needs: the model source
(`derivative`/`initial`/`outputs`), `model_data.json` (incidence
matrices + value-cell literals + IC pins), a `run.*` driver script and
target harness (python `.sh` wrapper, julia `Project.toml`, matlab
`@MultiDimVar` vendored class).  Simulation execution is external and
**user-owned** — the suite ships in a small docker without solver
runtimes.  In-service `POST /initial` remains for verification (t=0
consistency), not production runs.

## 12. Submodel composition — occurrence vs definition tiers

**Ruled 2026-11-05** (after the "should every group be a graph?"
discussion): the two tiers stay.

- *Occurrence* = tree node — label, layout, boundary wiring,
  `overrides`, optional `refersTo`.  Uniform already; occurrence-level
  identity is unavoidable (two uses of one submodel need distinct
  positions/wiring).
- *Definition* lives either in-doc (composite = `treeId`, no IRI —
  private, unversioned, zero blast radius on edits) or in its own
  graph (`refersTo` pin — shareable, versioned, edits propagate).
- **Extract** promotes in-doc → artefact; **Dissolve** demotes —
  one-way copy.
- **Two uses of an artefact-level definition** (amended 2026-11-08,
  BL §33): *referenced* — sealed, renders in-place read-only, only
  declared ports connectable (strict boundary; dissolve is the
  escape hatch) — or *copied* — insert+dissolve: pasted content
  becomes ordinary host content, every leaf a legal connection
  surface, provenance = `dissolvedFrom` and dies if the composite
  is ungrouped.  Copy = private editable reuse; reference =
  curated, versioned, contract-bound reuse.

*Not adopted:* every-group-an-artefact — it forces ad-hoc groupings
through pin/version lifecycle and reintroduces a private tier anyway
("internal artefacts").  *Adopted direction:* uniform **addressing**,
not uniform persistence — composites get `{graph}#c_N` identity when a
consumer needs it (`refersTo` into a sub-part, per-occurrence override
keying).  Occurrence-path namespacing at instantiation landed
2026-11-10 — BL §22 Option A below.

## 13. Arcs bind only leaf entities — open arcs preserve the invariant

**Ruled 2026-11-06** (the openArc mechanism is a basic principle that
"got forgotten over time"; it is construction, not bookkeeping):

- The model is a **flat graph of basic entities**: `ModelArc` endpoints
  are always *leaf* node IRIs — never a composite, never the view.
- The tree is an **overlaid hierarchy** for making large models
  manageable — a view organisation, not a parallel node layer.
- An **open arc** arises when a leaf-bound arc's far endpoint falls
  outside the current view's scope (zoom into a composite where an
  inside leaf is connected outward): the end "is not defined" *in that
  view*, so the arc renders open as a boundary stub/terminal.
- Completing a stub binds the open end to a **leaf inside** — the arc
  is re-rooted to a real leaf↔leaf connection, never to the composite.
  The mechanism is what lets the overlaid hierarchy exist without ever
  violating the flat-graph invariant.

- At **artefact scope** an open end is not an incomplete arc but a
  **declared port** — the artefact's interface (amended 2026-11-08,
  BL §33): a complete contract of what flows, direction, and expected
  peer.  Two origins: *severed* by extraction (contract inherited
  from the cut arc) or *authored* by declaring the imagined peer
  (phantom) — the connection rules derive the contract, the
  direction convention stays a flippable choice.  Open ends persist
  indefinitely; nothing is auto-deleted or forced to complete.

*Encoded:* `ModelArc.sourceIri/targetIri` = leaf IRIs;
`CompositeDoc.openArcs` carries the boundary terminals;
`reconnectOpenArc` resolves a stub to an inside leaf.

---

## 14. Token flows are transport-mediated — capacities never connect directly

User-ruled (2026-11-10): **every token flow between two capacities
requires a transport system between them — including flows to and
from the environment.**  A direct capacity↔capacity arc is
unphysical, whatever the capacities' sizes.

- **Capacities** store extensive quantities.  `temporalType`
  distinguishes finite `dynamic` (lumped, point) from infinite
  `constant` — the environment is the *infinite capacity*: it
  provides and consumes extensive quantities at constant effort.
  That effort is what drives the physical process — the boundary
  condition lives on the environment, not on the arc.
- **Transport systems** generate the flow from the efforts at their
  ends — the constitutive relation lives there, never on the arc.
  Two physics grades:
  - *true physical transport* — `spatialType: distributed`,
    `temporalType: dynamic`: has capacity of its own (material in
    transit stores);
  - *engineering simplification* — `temporalType: event-dynamic`:
    capacity-free, a time-scale assumption collapsing the
    transport's dynamics.
- **Regime is per-assignment, inside the capacity too (ruled
  2026-11-24, BL §47):** the time-scale assumption isn't only a
  transport property.  `etype_lumped_qss` — a `promo:parent` child of
  `etype_lumped`, same scale composition — binds an assignment that
  drops `dPdt` from `state_variables`; the balance stays in sequence
  as an algebraic net-force output (support reaction).  Sibling
  etype, not a runtime flag: emitted state count differs, so the
  binding is modelling-time and per-node mixing comes free.  Use the
  quasi-steady lump on large models; keep the dynamic one where the
  fast mechanical mode matters.
- **Licensing consequence (enforced 2026-11-10):** the domain+token
  rules (`physical↔physical` + `sharedToken`) alone were too
  permissive — they licensed capacity↔capacity arcs.  `physical-same`
  now carries `promo:requiresMechanism`: `resolve-connection` skips
  the rule unless at least one endpoint *entity type* reaches a
  token-bearing mechanism grouping (`mechanism_token` walk over
  `promo:parent` → `promo:token` on `mass_transport`/
  `energy_transport`).  Callers pass `source_etype`/`target_etype`
  alongside the domain pair; without them the check is skipped
  (read-compat).  Role is declared in the ontology — the grouping
  supertype — not derived from scale signatures.
- **Amended 2026-12-05 — conversion joins as the second
  inter-capacity mechanism** (entity-foundation §5f, user-ruled):
  the mediation requirement is real, but transport is not the only
  mechanism that can satisfy it.  Across a phase interface carriers
  do not *traverse* — they *transform*: an electron in the metal
  becomes ionic charge carriers in the electrolyte only inside
  reaction stoichiometry, and there is no transport coefficient for
  that because there is no transport.  Conversion is therefore the
  third ontology-declared mechanism class beside storage and
  transport, and the mediation rule reads: exactly one mechanism
  per token between any two capacities — transport or conversion.
  See §21.

---

## 15. Construction rules and global structural checks complement each other

Amended 2026-11-12 (BL §36, §38): definition/deletion rules and
lower-triangular ordering maintain consistency during construction. The
explicit equation-editor audit rechecks the selected artefact and pinned
scope for expression validity, units and index conformity.

**Write-path enforcement (ruled 2026-11-30):** an equation may only be
*recorded* when every operand resolves — the lower-triangular
condition is a must, and it binds the write, not the dependency
graph.  Cyclic sets (state feedback: `θ := ∫dθ`, `dθ := f(θ)`)
are authored legally anyway: the state shell is the root — declared
first, before anything references it — and the root operation is
attached last, once its operand exists.  Root operations are
equations: `theta := Integral(dtheta)` may only be recorded once
`dtheta` exists.  Enforcement is **scoped to what the write
touches**: a new or edited `rhs` that fails check rejects the whole
save (422, no mutation); an unchanged `rhs` is *carried* — it keeps
its stored state and can never be the reason a save fails, so a
metadata edit is never held hostage by a stale equation it did not
touch.  Uncheckable records then exist only as carried legacy; the
consistency report's `error` rows classify them.  Previously a
failed check silently dropped the canonical form
(`except …: continue`) — the charge_04 `E_103`–`E_106` incident:
empty `incidenceList` persisted under a clean 200.  Load-migration
and read-path leniency are unaffected — they protect existing
records, not new writes.

**Name uniqueness and scope diagnostics (ruled 2026-11-30):**
`(domain, label)` is the reference-resolution key — duplicate names
in the same domain are not allowed; the same label in different
domains is fine.  Every variable write (create, rename, domain move)
409s on a collision anywhere in the artefact's resolution scope —
unguarded, a duplicate silently binds `network!label` to whichever
subject iterates first and leaves unqualified references ambiguous.
Collisions that arrive *without* a write — a pin change importing a
duplicate into scope, or pre-guard data — are caught passively by the
report's `collisions` section: detection, not a gate, because a frozen
colliding side cannot be renamed and a hard gate could deadlock the
pin.  Error rows also carry `out_of_scope` findings when an
unresolvable operand's label is declared in another graph —
misplaced variable or missing pin, surfaced at report time (the
`Axy` incident: the equation sat in ontology while its extents
lived in library, and "no such variable" alone read as dead
legacy).

**Cross-network label overlaps (implemented 2026-12-02):** the same
label in *different* domains is legal by design — network
qualification disambiguates — but treacherous: unqualified references
resolve by network-tree distance, and label-keyed tooling outside the
resolver picks one arbitrarily (the `r`-as-position vs
`r`-as-reaction-rate incident).  Two advisory surfaces, neither a
gate: the report's `label_overlaps` section lists each shared label
with its networks, IRIs and owning graphs — distinct from
`collisions`, which are forbidden duplicates in the *same* domain —
and variable POST/PUT returns an `X-Label-Overlap` header naming the
conflicting variables when a written label already exists in another
network.  Non-blocking, visible to scripts at authoring time; the
user decides (R-PROC-6).

The report distinguishes structural errors from structurally consistent
equations, exposes operand declarations and links to owning authoring
surfaces. It is read-only; it does not certify physical meaning, connection
licensing, solver solvability or assignment closure. Local edits make a
report stale. Token-signature categories and correction writes are removed;
authored equations and declarations are never rewritten to silence errors.

## 16. Information processing uses unidirectional signals

User-ruled 2026-11-12 (BL §37): control, or information processing,
operates solely on **unidirectional signals**. Observation and manipulation
are **earmarked signals**, primarily marking interaction with the physical
system rather than ordinary internal information processing.

Control signals are **normalised and dimensionless**. Generic controllers
define signal inputs/outputs, not observation/manipulation variables; those
roles belong to model connections. This does not erase physical time units
from time constants or integration coordinates. General information
processing beyond control remains an open design question.

- **Observation** reads a physical quantity into a signal, through an
  instrument in real-world systems. It may read a state, secondary state
  or **flow**; it is not restricted to stored quantities. Reading a flow
  is distinct from transporting the extensive quantity itself.
- **Manipulation acts on transport systems**, through a transducer to the
  physical actuator (the “valve”) regulating the flow of extensive
  quantities between capacities. It does not act directly on capacities
  or bypass the transport system.
- These earmarks distinguish reading/acting interfaces to physics, not
  every controller input/output. Internal connections carry signals;
  unidirectional connections may compose into a feedback loop.

*Encoded (2026-11-12):* the actuation rule declares
`promo:targetEntityType` = the transport-system type. Resolution checks the
target's ancestry, including for swapped bidirectional rules; missing
endpoint type information does not license a constrained rule. This is a
generic ontology constraint, not a hardcoded actuation exception. The seed
foundation adds the constraint to the core rule when absent; explicit custom
targets are preserved. Frozen ontology versions are not migrated.

*Implementation boundary:* role display remains derived from connection
rules; no separate persisted sticker is introduced. Existing controller
memberships are not automatically migrated; user equations remain untouched.

## 17. Surfaces are volumes; environment is the generic reservoir; the seed foundation is machinery only

Ruled 2026-11-25, after a full audit of what `seed.py` mints silently
(BL §52):

- **Surfaces are not entities.**  A surface is an abstraction of a
  thin volume; surface reactions and phase boundaries are modelled as
  `point` (kinetic wall, no adsorbed inventory) or `lumped` (thin
  film *with* inventory/coverage) nodes — both already carry
  `reaction_host`, so no `surface` etype and no
  `surface_reaction_host` capability exist or are wanted.  A phase
  interface is **two point volumes**, one per phase, giving the
  interfacial state each side's diffusive flux needs; the jump
  relation (equilibrium or kinetic) is an equation over the pair —
  the standard sharp-interface structure, expressed with the
  existing topology.
- **`environment` is the generic source/sink** for tokens of any
  form — species, bulk mass, heat, charge, work.  `species_source`
  is only its species leg (gates `promo:speciesAllocation`); the
  other legs arrive with the boundary-condition machinery
  (effort-pinned ports, injected fluxes), not as N new capabilities.
  Environment never hosts reactions — a reacting wall is a volume
  *between* environment and bulk.
- **The seed foundation carries machinery, not physics.**  Seeded
  constants are the algebraic numerals (`zero`, `one`, `half`).
  Physical constants are authored content: `g` moved from the seed
  to the library (`V_126`, constant-class, value 9.81) on
  2026-11-25, matching the Boltzmann precedent.  Seeded vocabulary
  is the only channel that mints resources without an authoring
  gesture — keep it minimal and auditable; token vocabulary itself
  stays (`token_mass` is the family anchor + bulk grain,
  `token_charge` is parked for electrochemistry).
- **Terminology (ruled 2026-12-18): the foundation.**  What these
  documents and the seeds called the *floor* is the **foundation** —
  *fundamental* was rejected (collides with the fundamental/derived
  quantity distinction, §24) and *kernel* is already taken by the
  configuration-space kernel (§29), which is one *part* of the
  foundation.  Code identifiers (`SEED_FLOOR`, `promo:seedFloor`)
  follow the rename mechanically as debt; the prose vocabulary is
  authoritative now.
- **The foundation never mutates — it grows by extension only**
  (ruled 2026-12-18).  Once established, foundation content is
  permanent: corrections arrive as additions (a superseding fact,
  a refined relation), never as edits to what a published artefact
  may already pin.  This is what makes the everything-pins-it
  direction of R-ONT-6 safe: a dependency you cannot retract.
- **Admittance is a two-leg test** (ruled 2026-12-18):
  (a) *architecture-pinned* — the machinery cannot operate without
  it (vocabulary, indices, connection rules, the configuration-space
  kernel); or (b) *modeller-choice-free* — no modeller of the
  domain could coherently choose otherwise (settled physics,
  definitional structure).  Anything failing both legs is
  application content and lives in library/closure/data artefacts.
  The test is deliberately strict: the foundation is the
  highest-cost place to be wrong, since every artefact inherits it.
- **Constants taxonomy** (directionally ruled 2026-12-18):
  *mathematical-universal* (the algebraic numerals, `π` and kin) and
  *defining-exact* (the SI-2019 defining set — `e`, `h`, `k`,
  `N_A`, `c`, `K_cd`, `Δν_Cs`) are foundation seed content;
  *derived-exact* constants (`F = e·N_A`, `R = k·N_A`) are
  **equations, never numbers** — exactness is a relation, and a
  pre-bound copy can only drift from it; *measured or fitted*
  constants (`g`, material properties) are authored content in the
  library or the data layer, never seeded.  Consequences queued:
  the elementary charge `V_141` stranded in the library moves to
  the foundation seed; the Faraday constant ceases to exist as a
  number.

## 18. Name component extractions, not basis-vector projections

Ruled 2026-11-25 (BL §53): a `reduceSum`-style contraction that
extracts a **physical quantity** gets its own named variable; a
basis-vector projection or algebraic fragment does not.

- `x`, `y`, `z` — `e_i · r` contracted over `C` — are authored
  geometry variables `[N]`, physical network
  (`term_function_geometry`, token-neutral).  `E_fPot` now reads
  `fmc·g·z`; the projected areas read `Axy = x·y`, `Ayz = y·z`,
  `Axz = x·z`.
- Contrast: `e_z` in `E_F_g`'s `m·g·e_z` is a **basis vector** —
  it projects a scalar into a frame, it is not a named quantity;
  it stays inline.
- The test: does the subexpression denote a quantity another
  equation would reuse (elevation, velocity components, projected
  area)?  Name it.  Is it just how the algebra happens to group?
  Leave it inline — named fragments multiply the variable count
  without adding meaning.

## 19. Mathematical physics is the foundation; empirical models are application content

Ruled in principle 2026-11-25 (BL §57), consolidated and extended
2026-12-03: the framework's physics rests on **contact geometry** —
the fundamental relation `U(S, V, n, Z, …)` for thermodynamics,
the Hamiltonian/Lagrangian structure for mechanics — in **every**
discipline.  Empirical models enter only at application time; the
generic framework carries no material-specific content.

- **States are the conserved-quantity inventory** (entity-foundation
  discussion 2026-12-04, user-confirmed and promoted 2026-12-05 —
  R-MOD-10/11).  The state of every physical entity is drawn only
  from what physics conserves: **species amount** as per-species
  molar inventories `n` (molar ruling 2026-12-05 — conform with the
  basic species-quantities definition; mass is derived `Σ nᵢMᵢ`
  with molar masses data-layer content, total mass derived — never
  state), **charge
  `Z`** (the symbol; `q`/`qel` retired — the collision with heat
  was real), **total energy** `U` (in regimes where mechanical
  equilibration is instantaneous it reduces to the internal energy
  of the material inventory), and **linear / rotational momentum** —
  unused so far, but the architecture must not structurally exclude
  them.  Intensities (T, μ, φ), densities, fractions: derived from
  the inventory through the energy surface, never primitive.
  - **Time derivatives of states are never states.**  State is
    inventory — what the system *contains*.  A rate is a property
    of the process the system undergoes, determined by the current
    state plus the boundary; it is the left-hand side of a balance
    equation, not a degree of freedom.  Making a rate a state either
    has the integrator advancing a non-inventory or grants the rate
    an independence it physically does not have.  In the inversion
    this corrects (`dndt`/`dqeldt` as integrator states, purged
    2026-12-05) the inventory itself existed nowhere — only its
    rate — so conservation was structurally unenforceable: there
    was nothing to audit.  Enforcement machinery (integrator slots
    keyed on inventories rather than rates) is the states-inversion
    work item; the R-PROC-1 regression test lands with it, since no
    state-selection enforcement exists to test before then.

- **Natural variables stay** (user-ruled 2026-12-03): `U` and `S`
  are exchangeable representations, but `V` and `n` are never
  transformed away — they are the clean connection between mass and
  space, and the dynamic model's state *is* the inventory of the
  control volumes.  No ensemble switching to intensive coordinates;
  Legendre transformation belongs to property *derivation*, not to
  representation.
- **The pattern:** material properties are formulated from the
  energy surface through Legendre transformation and differentiation
  — conjugates (`∂U/∂x`), curvatures, content ratios — folded with
  geometry and carrier motion.  The library's goal is that **every
  quantity is a determination from the fundamental relation**.
  The transformations themselves need no machinery: they are
  ordinary equations in the var/expr graph — the library already
  carries `H := U + p_term·V` (E_18), `A := U − T·S` (E_19),
  `G := H − T·S` as authored content, and `ParDiff` is a
  first-class expression node used throughout.
- **The application layer injects empirical equations of state** to
  construct a material's surface.  The EOS is pluggable content —
  one generic framework serves all materials.
- **Codegen differentiates symbolically** (machinery built
  2026-12-03): at assembly time `ParDiff(U, n)` is evaluated against
  the defining equations in scope — the surface is inlined by
  substitution (`evaluate.substitute`, cycle-guarded), differentiated
  (`differentiate.differentiate`), and the derived tree replaces the
  differential node.  Blocks carrying evaluated trees render through
  the canonical path (`canonical.to_syntax` → check → render) —
  never a runtime stub.  The semantics:

  - **Scalar-symbol chain rule with Kronecker collapse.**  Variables
    are atomic symbols regardless of index structure; every quantity
    other than the differentiated component is held constant — which
    *is* the partial derivative.  For an indexed differentiation
    variable, bare occurrences yield a Kronecker delta that
    propagates linearly through the chain rule and collapses any
    enclosing `reduceSum` over a shared index (`Σᵢ δᵢₖ hᵢ = hₖ`),
    while indirect dependence through normaliser sums
    (`∂n_tot/∂n_k = 1`, no delta) stays summed.  This is what
    mixtures require: `d/dn Σ n·ln(n/Σn)` separates into the
    collapsed direct part and the rank-one indirect part —
    numerically verified against finite differences *and* the closed
    form `mu = ln(chi)` to 1e-9.  Products distribute over
    additions before the collapse split so mixed factors separate
    correctly; uncollapsed deltas resolve to the identity diagonal.
  - **`NumericConstant` is a derived-only canonical node.**
    Differentiation is irreducibly constant-producing (`dx/dx = 1`,
    the 2 in `d√x`, `ln 10` in `d log`).  The parser cannot express
    literals, so authored content stays purely symbolic (R-EQ-1
    untouched); derived trees re-enter the pipeline as syntax
    through the machinery-only `Number` node.
  - **Scalar broadcast in addition.**  The indirect part of a
    collapsed derivative is a scalar beside indexed direct terms;
    an index-free operand in `+`/`−` spreads over the other's axes
    (units must still match).  Every emit target broadcasts scalars
    natively.
  - **Opaque notation passes through.**  `ParDiff(H, n)` where `H`
    has no defining equation in scope stays unevaluated — the
    sanctioned instantiation-data workflow (`h` as a valued
    parameter).  Silently differentiating a terminal to zero would
    be wrong every time.
  - **Honest refusals:** `max`/`min` kinks, integrals, root solves,
    index products, and differentials introduced through definition
    chains raise rather than guess.

Transport coefficients are the showcase: they share the
skeleton

    k = (content-per-effort density — a ∂U-response, from U)
        × (carrier speed — the kinetic datum)

so `kQ := ParDiff(U,T)`, `kqx := (inv(V)·Cp)·Σ e·v`, and the
ionic `kEl := F²·inv(R·T)·Σ z²·D·c` are all the same form.

- **Why it pays:** indices and units then check *compositionally*
  (a mis-resolved operand surfaces as a `UnitError` —
  demonstrated by the `z`/`z_el` collision); derived coefficients
  inherit correct state-dependence (`T`, composition) instead of
  being flat constants; the parameter web separates into
  structure (derived) vs. genuine data.
- **The honest boundary:** `U` is an equilibrium object — the
  carrier-motion factor is unreachable from it.  The
  irreducible primitives are exactly the kinetic datums:
  bulk `v`, diffusivity `D`, relaxation `τ`, carrier density.
  Everything else should be a recorded derivation, including
  the constants themselves (`R := Boltz·Avo`,
  `F := Avo·const_e`).

- **Corollary (user-ruled 2026-12-02, elevated 2026-12-03):
  chemical potentials are concentration-dependent by construction.**
  `mu = ∂U/∂n` is a function of `n` — the intensive measure
  inherits composition dependence from the differentiation itself;
  constant-`mu` is not a simplification of the right equation but
  a refusal to differentiate.  The ideal-mixture fragment gives
  `mu := mu0 + R·T·ln(chi)` with `chi` the per-node mole fraction.
  *Rationale (the battery conviction):* with constant `mu`,
  species redistribution costs nothing, so an electrolyte's
  internal potential field is a free degree of freedom that
  absorbs interfacial EMFs wholesale — verified as a true
  attractor in the charge series (the pocket light blocked).
  In reality sustaining such a field costs `zF·ΔUe` of
  Boltzmann concentration gradient — physically impossible
  with finite inventory — so the EMF must appear at the
  terminals.  Diffusion also *emerges* from the same term:
  `mu_el = mu + zF·Ue` gains the chemical driving force.
  charge_06 verified sustaining discharge once landed.
  Record: `docs/session-handoff-2026-12-02.md`.

## 20. External data: import materialises artefact content; databases are never runtime dependencies

Direction ruled 2026-12-03: the suite needs interfaces to public
databases for the physical data used in instantiation.  The shape:

- **Import is an authoring-time act.**  An adapter fetches from the
  external source and *materialises* the result as ordinary artefact
  content — species data, equation records, coefficient constants.
  After import the data is just ProMo content: frozen, versioned,
  pinned, reproducible.  Nothing fetches at codegen or execution
  time; emitted bundles stay self-contained (§11).  A database
  update means importing a new version of the artefact line — the
  pinning model already provides the mechanics.
- **No new artefact kind for payload.**  Species artefacts take
  identity and pure-component scalar data; library artefacts take EOS
  equation records (expression trees) and coefficient constants;
  value cells carry the numbers at instantiation, as today.  (The
  `DataSource` artefact ruled below is a *citation record*, not a
  payload kind — payload shape is unchanged.)
- **Provenance is the one ontology extension** (§1 machinery):
  source, retrieval date, upstream version/citation, license — a
  light PROV-shaped vocabulary on imported records.  This is what
  makes imported data scientifically defensible.  **Ruled shape
  2026-12-03** (docs/provenance-proposal.md, rules R-DATA-5..8):
  three layers of ordinary graph content, no new machinery —
  - `promo:DataSource` artefacts are named graphs representing one
    publication, database snapshot, *or experimental record* — the
    last because instantiation-time provenance (value-cell
    justification) is where experimental calibration lands, and one
    mechanism serving both beats two parallel schemes.  Sources are
    content, not vocabulary: they freeze, version and pin like
    everything else (R-DATA-2).
  - `promo:SourceLocation` instances point inside a source by a
    `promo:locator` string ("Table II, p. 19") and carry
    `extractionFidelity` — OCR-garbled extractions stay honest as
    *queryable data* until print-verified.  No Table/Figure
    subclasses: granularity comes from minting more locations, and
    subclassing can be added later without invalidating instances.
  - `promo:provenance` links variables, equations, networks *and
    value cells* to locations; network-level is the default,
    per-variable overrides — the 78-constant methane EOS costs one
    link.  Multiple links per record let re-fits (2024 vs 1994
    generations) coexist; the artefact version chooses.
  - Query axes (`fitQuality`, `extractionFidelity`, `sourceType`) are
    ontology-seeded instances extensible only through ontology edits:
    cross-artefact queries ("what traces to unverified OCR?") only
    work when identity is shared, so the friction of an ontology edit
    for a new shade is deliberate — the same extend-the-ontology
    discipline as index classes and token kinds.  Proliferation lives
    in sources and locations, which are instance data.
  - Data sources join the pin discipline (`promo:usesDataSource`) so
    the eventual dependency-closure validation treats a missing
    source pin exactly like a missing ontology pin.
- **CoolProp first** (user-ruled 2026-12-03): its pure-fluid EOS are
  Helmholtz-energy-explicit — the fundamental relation in exactly
  the contact-geometry form §19 requires, so coefficient extraction
  yields complete energy surfaces ready for symbolic
  differentiation.  Electrolyte data comes later and is a curation
  workflow (no adequate public database exists), producing the same
  artefact content.  ThermoML is raw measurements, not fitted
  models — deferred; DIPPR is commercial — adapter-neutral.
- **Scripts first, UI later** (user-ruled 2026-12-03): import starts
  as offline scripts writing through the API; long-term the suite
  needs data UIs — including database choice and **unit
  transformation elements**, since ProMo works in standard units and
  sources do not always.  Unit transformation is an import-boundary
  duty, never a modelling concern.
- **Two kinds of payload:** parameter data (scalars/tables →
  constant records, value cells) and empirical equations of state
  (functional forms + fitted coefficients → symbolic equation
  records).  The EOS path is the strategic one: it is exactly the
  input the §19 differentiation machinery consumes.

## 21. The electrical interface foundation — conversion, charge, capacitance

Entity-foundation discussion 2026-12-04/05, user-ruled in dialogue;
full narrative in `docs/entity-foundation-draft.md` §5d–§6.  The
frame that replaces the purged naked-charge battery architecture.

- **Conversion is the third mechanism class** — ontology-declared
  beside storage and transport.  This resolves the R-MOD-1 tension:
  interfaces cannot be typed transport because carriers transform
  rather than traverse — there is no transport coefficient for a
  reaction.  The double layer is a special physical structure —
  three point capacities: the metal-side plate, the
  electrolyte-side plate, and the conversion locus between them —
  not a generic mechanism instance, and conversion is licensed
  inside that structure rather than as a casual anywhere-mechanism.
- **Two occurrence forms.**  *Heterogeneous* conversion at
  interfaces: charge crosses only embedded in reaction
  stoichiometry, driven by the electrochemical affinity including
  the Galvani jump; the charging current approaches from the bulks
  and never traverses.  *Homogeneous* conversion within a volume's
  inventory where the species scheme declares bulk reactions —
  intra-capacity rearrangement, no token movement between
  capacities at all, element/mass/charge cancellation exact by the
  scheme's stoichiometric tables.  Zincate-type bulk chemistry is
  the first consumer (its absence was the missing end-of-life knee
  in aa_01).
- **Homogeneous reactions are potential-blind — structurally.**
  Within one volume φ is uniform and every reaction conserves
  charge (`Σνz = 0` identically), so the electrical part of the
  electrochemical affinity cancels exactly.  All potential-
  sensitivity of electrochemistry is an interface phenomenon; the
  architecture reproduces this fact of physics rather than
  assuming it.
- **Mechanism scope is per token.**  "Legs have no storage"
  refines to: no storage *in the transported tokens*.  A charge-
  transporting leg is storage-free in charge — algebraic, uniform
  current — but carries the thermal inventory of its own material:
  energy state dynamic.  One entity may be algebraic in one token
  and dynamic in another; emission is DAE throughout.
- **Charge states live only at the interface plates.**  Bulk
  volumes genuinely drop the `Z` coordinate: metals cannot
  accumulate charge (femtosecond redistribution), electrolytes
  shield over the Debye length — nothing real is neglected.  The
  bulk charge balance is algebraic — Kirchhoff's law emerges as
  the storage-free conservation statement (incident currents sum
  to zero per node), never an authored equation.  Accumulation
  persists only where the reaction plane blocks redistribution:
  the plates.  Conservation telescoping becomes structurally
  visible — incidence-signed sums over closed regions collapse to
  boundary fluxes by construction.
- **The bulk potential field is the constraint's algebraic
  unknown** (user-confirmed 2026-12-06, BL §60).  With no `Z`
  state in a bulk volume there is nothing for `φ` to be conjugate
  to: `φ` is an algebraic field taking whatever value keeps the
  volume charge-neutral — the multiplier position in the DAE.
  Ionic migration therefore needs nothing authored: fluxes respond
  to the electrochemical potential (`μ + z·F·φ`) with `φ` supplied
  by the constraint network itself, anchored by the plates at the
  boundaries.  Electroneutrality and the migration coupling are
  reproduced structurally — no electroneutrality equation, no
  Poisson stiffness, no separate migration model.
- **Capacitance energy is configurational.**  The electrostatic
  energy of the double layer belongs to the charge arrangement,
  not to any material inventory; it enters the two plate surfaces
  as a constant-C term split symmetrically (`U_m ⊃ Z_m²/4C`,
  `U_e ⊃ Z_e²/4C`), exact in the symmetric case, and `Δφ`
  *derives* as the difference of conjugate intensities
  (`φ_m − φ_e = q/C`) — never imposed through a capacitor
  equation.  The energy-surface formalism stays local in each
  entity's own natural variables.  Recorded caveats: independent-
  squares is exact only for the symmetric separation coordinate —
  net-charged interfaces are real physics (the cell's electrodes
  charge each other; the cell itself is a series capacitor) and
  the refinement belongs with the DL-chain work, as does
  potential-dependent C (the Gouy-Chapman diffuse-layer
  contribution, negligible in concentrated electrolyte).
- **Species inventories are molar** — conform with the basic
  species-quantities definition.  Mass is derived (`Σ nᵢMᵢ`,
  molar masses data-layer content); conservation audits run on
  mass/elements computed from the mole states — never a duplicate
  state.

## 22. Thermal energy is exact flux bookkeeping — no heat terms are ever authored

Entity-foundation discussion 2026-12-05, user-ruled; full narrative
`docs/entity-foundation-draft.md` §5e.

- **The contact energy flux is total**: the work flux riding the
  carriers (electrochemical potential × carrier flux) plus
  conducted heat.  Across a resistive leg the work-flux difference
  `(φ_A − φ_B)·i` *is* the Joule heating — it evaluates to `i²R`
  without any such term appearing in an equation.  The resistance
  appears only in the charge transport law shaping the potential
  field; the potential field does the heating.  An explicit `i²R`
  or heat-generation term in any authored equation is the tell of
  the patched frame: the energy has already been counted in the
  fluxes and the term double-counts it.
- **The second law is structural.**  Positive transport
  coefficients make flux and driving force share sign, so the
  work-flux difference is positive in both current directions.
  Dissipation cannot come out negative — no constraint needed.
- **Reversible thermoelectric effects emerge the same way.**
  Peltier heat at junctions and Thomson heat along legs under
  temperature gradient live in the material-dependence of the
  carrier energy content (closure data): at a junction the charge
  flux is continuous but the energy-per-charge is not, and exact
  bookkeeping deposits the difference.  With carrier energy
  approximated as bare `φ·i` the effects vanish — the correct
  limiting behaviour.  Decomposing output into irreversible and
  reversible parts is a post-hoc diagnostic over results, never
  model content.
- **Temperature is derived, never state.**  The energy state is
  `U`; temperature is read off through the material's caloric
  surface — constant heat capacity is the linear degenerate case,
  `Cp(T)` is data-layer content.  The computational frame is the
  **root formulation** (ruled 2026-12-11, user in dialogue): the
  thermal state integrates `dH/dt`, and the caloric constraint
  `H = ∫ cp(T') dT'` is exact thermodynamics — canonical algebra
  in the library, not empirical content.  Solving for `T` is
  never authored: the constraint is one algebraic equation in
  the DAE system and the solver inverts it numerically — the
  same simultaneous-loop stance as the loss coupling below.
  What is empirical is exactly and only the cp(T) *form* — a
  family of form-named closure lines (`closure-cp-constant` the
  degenerate seed; Shomate, NASA polynomials future siblings),
  each contributing its form equation as a foreign alternative
  on the canonical `Cp` (R-DATA-24).  Constant cp is what
  *induces* linearity in the H–T relation — not an assumption
  about H, and no inverse equation is ever spelled.  Since
  enthalpy is defined up to an additive reference, any member
  is self-consistent only when the IC datum and the constraint
  share one reference — the reference lives inside the H datum.
  Amended 2026-12-13 (§27): the reference is honest curation
  data — the consistent `(T₀, H₀)` pair is established first
  and the reference then adopted at the initial state — and the
  state stays absolute always, difference quantities (`ΔH`)
  never being authored.
  The honest long-run form is the species fundamental relation
  H(T,p,n) — the §23 meta-model path.  History: the
  bootstrap-era `E_T_cap` (`T := H·inv(Cp)`) sat on the foundation
  variable `ontology#T` — empirical content polluting the
  definitional frame, structurally illegitimate since its
  operands lived in the library (R-ONT-6), and conceptually the
  wrong frame (an authored inverse).  Evicted 2026-12-11; the
  one-day interim `closure-caloric-linear` spelled the inverse
  on closure-local formals and was deleted the same week when
  the root formulation exposed the framing as scaffolding.
  Residual open item: write-path validation in the owning
  graph's scope is enforcement machinery yet to be ruled (the
  foreign-alternative endpoint validates in the requested scope
  by design — it is the requested graph's content).
- **Losses are fluxes on explicit arcs** with their own transfer
  closures (radiation/convection to the environment), never sink
  patches or boundary-condition terms inside balances.  Without a
  loss arc energy cannot leave and temperature runs away
  structurally — a non-radiating lamp is a modelling error, not a
  numerical problem.  The loss law depends on `T`, which depends
  on `U`, which integrates the loss: the loop is simultaneous and
  the DAE solves it; no causal ordering is authored.  The
  steady-state check is free and strong: radiated power equals
  the end-flux difference exactly, both being incidence arithmetic
  over the same fluxes.
- **Wires are distributed in energy, lumped-degenerate.**  A wire
  is a chain of N leg-segments in series: charge algebraic
  everywhere (one current, joint potentials as Kirchhoff
  unknowns), energy dynamic per segment, joints coupling by
  conduction, each segment radiating from its own surface at its
  own temperature.  N = 1 is the lumped model — not a different
  model but a degenerate chain; refinement is topology, never
  re-authoring.  Chain-level effects invisible to one lump: end
  cooling into the clamps and spatial peaking of the temperature
  profile through per-segment R(T) feedback.

## 23. Parameter and property data — subjects, references, closures

Design converged and ruled 2026-12-05; narrative record in
`docs/parameter-data-design-draft.md`.  The layer that tells values
where to live before they reach a model.

- **Why a data layer exists at all.**  A value typed per
  instantiation artefact is copy-paste curation: no reuse, no
  single point of truth, no way to ask which models depend on a
  given source's numbers.  The provenance vocabulary (R-DATA-1..8)
  records where a number came from; the data layer adds where
  numbers live — subject-scoped data artefacts, ordinary named
  graphs, frozen, versioned, pinned like everything else.
- **Subjects are keyed, not named.**  Species key on external
  registry identifiers (CAS, InChI): the species in a scheme links
  its key, data artefacts key off the same identifier, and the join
  needs no new identity machinery.  Mixtures key on (canonical
  component set, state of aggregation), derivable from species-
  scheme content — identity computed, never hand-synchronised.
  Refined 2026-12-10 with the key semantics:
  - *The hierarchy of aggregation states is forced, not optional.*
    γ- and β-MnO₂ carry different formation data but share one CAS
    number and one InChI — registry keys are crystal-structure-
    blind by construction.  The polymorph distinction cannot live
    in the species key; it must live in the state axis.  Hence
    states are ontology-seeded instances in a `promo:parent` tree
    (gas/liquid/solid, aqueous under liquid — refinements arrive
    with their consumers), not a flat value set.
  - *The join is exact-node identity, never subsumption.*  A
    mixture keyed at a refined node must not silently match data
    keyed at its parent: polymorph formation energies differ by
    kJ/mol — tens of millivolt per electron — and silent fallback
    corrupts electrochemistry invisibly.  The hierarchy serves
    refinement and selection; fallback, if ever wanted, is an
    explicit curation gesture with an advisory, same class as the
    staleness diagnostic.
  - *`aqueous` is declared, never derived.*  In the thermodynamic
    tables `aq` names a standard-state convention — how the data
    is organised — not merely the presence of water.  Deriving it
    from component inspection would misread the tables and take a
    curation decision out of the curator's hands.  Declared on the
    allocation; inconsistency (aqueous without water) is advisory
    surface material, not a derivation rule.
  - *Component identity degrades gracefully.*  The fallback chain
    CAS → InChI → ProMo IRI keeps keys derivable for unregistered
    species; the ProMo leg cannot join across artefacts, which is
    honest — unregistered species have no cross-artefact identity
    to join on.  Canonical ordering is lexicographic over identity
    keys, so authoring order never affects identity.
- **Inside the artefact: strict scoping, local quantity records.**
  (ruled 2026-12-10, R-DATA-20)  The artefact is *strictly*
  single-subject — the key stamped once as `promo:subjectKey` on
  the graph IRI — because a key is only meaningful when it is
  unambiguous which subject every record belongs to; compendium
  sources split per subject at import, which is cheap because
  imports are scripted adapters anyway.  Inside, values hang off
  local `promo:DataQuantity` records in the artefact's own IRI
  space — never references to var/expr variables.  Imported
  literature data *precedes* modelling: coupling quantity records
  to library variables would invert the dependency and confuse
  the quantity measured with the variable it later feeds.  The
  match is the curator's selection act at resolve time, not an
  identity claim — selection carries provenance precisely because
  it is a judgement.  Scalars and coordinate tables reuse the
  value-cell machinery verbatim; tabulated measurements reuse the
  ruled TableSurface shape (axes naming in-artefact quantity
  nodes).  Records carry `promo:unitVector` — the same 8-exponent
  convention as variables — as *verification* metadata (ruled
  2026-12-10): storage is coherent standard units (R-DATA-4), so
  the vector is never a conversion instruction; it is the import
  transformation's machine-checkable target, and the resolve
  gesture refuses a positive dimension mismatch when both sides
  declare — undeclared is unverifiable, never dimensionless.
  Quantity *identity* is a reference, not a taxonomy (ruled
  2026-12-10, R-DATA-21): the optional multi-valued
  `promo:feedsVariable` hint names the library/ontology variables
  the record can feed — the var/expr library already *is* the
  suite's quantity vocabulary, so a parallel quantity-kind
  taxonomy would duplicate it, and variable IRIs are rename-stable
  keys.  The reference is pin-required per the R-DATA-5 precedent
  — you may only reference what you can see; depending on the
  quantity vocabulary is honest dependency, while the *values*
  stay local and carry nothing.  Whether auto-instantiation
  matching treats the hint as necessary or merely as evidence
  remains item-3 design space.  Still open: table-axis identity —
  axis IRIs pass through mechanically for now.
- **Subject classes type the subject, never the quantities**
  (ruled 2026-12-22, R-DATA-20).  The fork is exhaustive — every
  data artefact is exactly one of:

```
                        data artefact subjects
                                |
        +-----------------------+-----------------------+
 species/mixture subject   system/device subject    subject-free
 (intrinsic material       (system                  (no subject at all)
  data)                     characterisation)            |
        |                       |                  coefficient sets for
 key: derived, exact       key: designator          closure lines,
 (R-DATA-9)                literal                  environment constants
 <state-iri>|74-82-8       "duracell-aa-               |
        |                  podlaha1994"          absence of subjectKey IS
 molar volumes,                 |               the species-independence
 equilibrium,              geometry + as-       declaration — not
 conductivity              built state           missing curation
 correlations,             (radii, eps0, W, Q0)
 species-intrinsic         + effective parameters
 kinetics                  as characterised
                           (i0ref, alpha, kx)
        |                       |
        +------ placement test -+
 does the number transfer to a different cell with the same chemistry?
     yes, intrinsically --> species-keyed artefact
     only by re-characterisation --> system artefact
```

  The system/device case is the ruling's core: a published system
  characterisation (the Podlaha Table II parameter set) is *one
  coherent measurement act on one manufactured artefact* — its
  geometry, as-built state and effective kinetic parameters only
  mean something together, because the numbers were fitted and
  verified as a set.  Splitting them into a geometry artefact
  plus property artefacts would fragment the entity the data
  describes.  The placement test decides the borderline cases:
  intrinsic material data (molar volumes, equilibrium
  polynomials, conductivity correlations) transfers to any
  system built with the same chemistry and belongs in
  species-keyed artefacts; effective parameters (exchange
  current densities, transfer coefficients as published) belong
  to the manufactured electrode in the characterised cell and
  transfer only by re-characterisation.  Geometry-vs-property
  survives as record-level browsing metadata if curation
  surfaces ever want the filter — it is never an artefact-
  scoping axis.  Diagrams in this documentation are plain text
  by convention (ruled 2026-12-22): they survive grep, git diff
  and every viewer; no diagram toolchain is installed.
- **Ions are species** (ruled 2026-12-23): the species scheme
  registers ions as first-class components — hydroxide and the
  zincate ion carry their own registry keys (CAS-primary,
  InChI fallback) beside the salts the literature writes
  concentrations in.  Both conventions are registered; curation
  picks the one the source data is written in, because the
  mixture key derives from the component set and a key derived
  from the wrong convention would never join.
- **Keying follows species-specificity, not artefact type**
  (ruled 2026-12-23): fitted coefficients that are specific to a
  species or mixture — a ZnO-in-KOH solubility polynomial, a
  methane EOS — carry the species/mixture key even though they
  are closure coefficient sets; only species-agnostic sets
  (regime coefficients of a piecewise form, environment
  constants) are keyless.  Absence of the key remains the exact
  species-independence declaration — an artefact whose numbers
  only make sense for one chemistry is anything but independent.
  First application: `data-ceqzn-kriegsmann` mixture-keyed,
  `data-podlaha-tableIV` re-keyed to match in the same pass.
- **Transcription converts to coherent SI; baked scalings stay
  as printed** (ruled 2026-12-23, refining R-DATA-4): standalone
  parameters — geometry, initial state, effective kinetic and
  transport coefficients — convert cgs to coherent SI at
  transcription, with the conversion arithmetic recorded next to
  the printed values for audit.  Correlation coefficients are
  the exception: a fitted polynomial's coefficients bake the
  printed unit scaling into the numbers themselves, so
  conversion would be a semantics-changing re-fit, not a unit
  transformation — they transcribe verbatim with the scaling
  declared in the closure's documentation.  First application:
  `data-aa-podlaha1994` (37 records converted) vs the
  mol/cm3-scaled closure coefficient sets.
- **Constants are not data** — the dividing rule is epistemic, not
  numerical.  Exact-by-definition constants (the SI-2019 exact
  set, exact-derived `F`/`R`) live in the ontology citing the
  defining authority; anything measured — however precisely, molar
  masses included — is data.  Precision is not the distinction;
  definitional status is.
- **Values leave the variable/expression layer entirely.**  The
  var/expr layer is semantic content — what quantities mean and
  how they relate; values are empirical content — what the world
  happens to measure.  Mixing them (the pre-bound `promo:value`
  channel) made curation invisible: a number baked into a library
  variable is unaccountable.  Evicted: values enter only at
  instantiation, through references into the data layer.
  Migration of existing constants is implementation-order work.
- **Reference + snapshot, both.**  Instantiation binds a reference
  to a curated value; resolution copies the value into the value
  cell.  The reference gives selection, provenance, and upgrade
  paths; the copy gives reproducibility — the model artefact
  stays immutable and value-free.  Because snapshots hide drift
  by design, the staleness diagnostic is mandatory: resolved-
  version against the data artefact's current version, flagged
  never silently updated, corrections only through explicit
  re-resolve.  Resolution is pin-disciplined like provenance
  linking (R-DATA-5 shape): the receiving artefact must already
  pin the data artefact in `usesData` — the gesture *uses* the
  declared dependency rather than declaring it, because silent
  pin mutation would hide a structural decision inside a data
  gesture.  Batches are atomic: partial adoption would leave the
  curation state ambiguous, so every source cell validates
  before any write lands.  Direct curation coexists with
  provenance by value, not by key: a hand-save rewriting a cell
  with its value unchanged keeps the resolution stamps (the
  snapshot still reflects the source — information destruction
  should be deliberate, never a side effect of an innocent
  save), while a changed value drops them, because the snapshot
  no longer reflects the source and the drop is the honest
  record of hand-curation.  (enforcement ruled 2026-12-10;
  curation coexistence 2026-12-10)
- **Fill assistance is transparent evidence, never a score, and
  fills holes only — never curation.**  Keeping an overview of
  value-cell coverage is the hard part of instantiation,
  especially in multi-species models where a species-indexed
  parameter multiplies into a dozen cells.  Matching data records
  to cells therefore shows its working: an evidence vector —
  species exact/unverified/na through the R-DATA-9 subjectKey
  join, dimension compatible/unverified under the same positive-
  mismatch refusal as the resolve gesture, the curator's
  `feedsVariable` hint, frozen-version preference — ranked
  lexicographically, never weighted into a number, because a
  weight hides the joining decision inside arithmetic the user
  cannot dispute, while the vector shows exactly which channels
  agree and which are unverifiable.  Hard structural filters
  exclude before evidence applies: species-mismatched or
  mixture-scoped records never land on a component cell (the
  multi-species noise filter — with ten species each curating
  the same quantity, exact-key exclusion is what keeps a cell's
  proposal list at one), dimension mismatches never propose,
  and multi-position keys carry no candidates because a scalar
  source cannot honestly fix several index positions at once.
  Auto-fill exists but is deliberately conservative and always
  an explicit user gesture: after exact-species and hint
  filtering, exactly one survivor with *declared* dimension
  compatibility is obvious — unverifiable is not agreement, so
  undeclared metadata never auto-fills.  Everything short of
  obviousness is the review tier: proposals shown with their
  evidence, adopted row by row through the same resolve
  channel.  And assistance never revises: a cell already
  carrying a value is curation, skipped and reported, because
  overwriting curation is the re-resolve gesture's exclusive
  domain — a wrong silent fill is a worse failure than an
  honest hole.  (ruled 2026-12-10)
- **Empirical closures partition because they contradict each
  other by design.**  Physical facts cannot contradict; fifteen
  hundred equations of state can and do.  Contradicting content
  cannot share one flat namespace — hence separate pinned var/expr
  artefact lines per closure family, each internally consistent,
  each swappable.  The model pins its closures like it pins its
  species scheme; the behaviour linker sees pinned closures only.
  Closure equations stay symbolic — fitted coefficients are data
  even when species-independent.  Where those coefficients live
  was settled 2026-12-11 (R-DATA-20 amended, R-DATA-23): the
  coefficient set of an empirical model form is *species-
  independent by construction* — its artefact carries no
  `subjectKey` at all, absence being the species-independence
  declaration rather than a curation hole.  What the artefact IS
  is declared by `promo:coefficientsFor` on its graph IRI: the
  semantic backlink naming the closure artefact whose form the
  coefficients fit.  Fitted coefficients belong to exactly one
  empirical model form — never to the physical property (the
  same measured physics fits every form; the coefficients do
  not), never shared across closure families — so the stamp is
  single-valued and a refit against a different form is a
  different artefact.  The backlink is meaning; the `usesClosure`
  pin the artefact also carries is scope plumbing — it makes the
  closure variables visible so `feedsVariable` hints can name
  them (R-DATA-21 pin discipline unchanged).  Applicability
  domains are the one thing closures have that physical facts
  never do: validity ranges as metadata with advisory
  diagnostics, never hard enforcement.  Taxonomy shallow and
  ontology-extensible — the field is too big and too sparse in
  public data to design up front.
- **Computed data is ordinary modelling.**  A meta-model is a
  model of a specimen — a blob of mixture in equilibrium at pinned
  composition and temperature — built in the ordinary editors.
  Topology-free composition mode is deliberately rejected:
  computation with no physical referent is what the architecture
  exists to discipline.  Outputs curate back into the data layer
  with provenance pointing at the meta-model; group-contribution
  methods and molecular modelling absorb as provenance types
  (estimated, computed), no new structure.
- **Fitting is the inverse problem and stays separate.**
  Numerically hard (identifiability, local minima, correlated
  coefficients) and architecturally distinct — revisited later as
  its own thread; the forward architecture must not bend to
  accommodate it.

## 24. Terminology — fundamental variables vs port variables

User-ruled 2026-12-07: the historical teaching texts used **port
variable** for two different concepts.  They are now separate terms.

- **Fundamental variables** — the leaves of the var/expr bipartite
  graph: variables with no defining RHS, the quantities from which the
  graph is built.  For thermo-dependent physics these are `U, n, V, S`
  — the fundamental relation `U(S,V,n)` is the basis, with `T`, `p`
  and the chemical potentials defined from it as partial derivatives;
  every other thermodynamic quantity derives downstream.  This is
  settled physics the suite does not redefine.  Constants and
  parameters are fellow leaves of the numeric-input kind: leaf-ness
  is the shared structural fact, and the determination axis sorts
  the leaves — numeric-input leaves are authored
  `determination:constant`, the fundamental variables are the
  `determination:variable` leaves.  Revised 2026-12-14 (evening):
  fundamental/derived is **computed, never classified** — an
  authored term can only contradict the graph; the legacy
  `function:fundamental-state` term is retired and *fundamental
  variable* survives as prose for the variable leaves.
- **Primary states** — added 2026-12-13 (§27): the conserved
  quantities, which *can* be derived from the fundamental state
  (enthalpy via Legendre transformation is the example) yet take
  a special role — they are what the dynamic balances integrate
  and the token flows transport.  Fundamental/derived asks how
  the graph defines a quantity; primary/secondary asks what role
  it plays in the dynamic state — a quantity can be derived and
  primary at once.  The class is open-ended and ontology-seeded.
  Realized 2026-12-14 — and revised the same evening: the pair
  lives as **children of `function:state`**.  The morning's
  dedicated state-role axis was built on the orthogonality premise
  — a state can be fundamental *and* primary (`n`) or derived *and*
  primary (`H`) at once, so the role could never sibling under
  `function:state`.  The premise evaporates with the structural
  reading of fundamental/derived: there is no authored second
  distinction to be orthogonal *to*.  States never combine with the
  sibling function terms, so the children break no exclusivity;
  and the merged tree gives is-a-state inheritance — a variable
  classified `primary-state` is discoverable as a state
  transitively, where the split axis needed a second redundant
  pick.  Legacy picks migrate at load: `fundamental-state` →
  `primary-state` (the legacy pick *was* the integrator-carried
  class, `n` the witness); the state-role axis itself, unconsumed
  in its one-day life, is retired wholesale.  Term IRIs are
  identity, labels are display: renaming a term is a one-label
  edit and every reference in every artefact follows untouched,
  so vocabulary choices are cheap to revisit.
- **Port variables** — exclusively the model-topology exchange sense:
  what is exchanged or read across a contact between two entities.
  Supply and demand are two roles of the one exchange concept
  (BL §14): export licensing is classification-driven —
  `function:flow` is peer-readable inherently, `promo:portVariable` is
  the override for other exports (R-TOK-6); consumption is the
  assignment's `promo:hasPortVariable` demand, bound per-contact at
  instantiation.

**A state is never ported between physical entities.**  It is the
capacity's accumulation and stays with its capacity; at most it is
*read* across a contact — the reference-carrier channel
(sensor/access arcs, signal-family tokens), which moves and depletes
nothing.  The machinery already encodes the split: conserved tokens
ride token-flow arcs (exchange), reference tokens ride reference arcs
(reads).

The two axes are orthogonal: fundamental/derived asks whether a
defining equation exists; port/internal asks whether the variable
crosses topology.  Hence a port **can** carry a defining equation (a
flow exported from a transport law) and a fundamental variable can be
read across a contact — the reason one name could not serve both.
No vocabulary or backend change: `promo:portVariable` /
`promo:hasPortVariable` already meant only the exchange sense; the
rename corrects prose.

## 25. Piecewise correlations — regime-indexed empirical content in one evaluable form

Ruled in dialogue 2026-12-07 (BL §62).  Empirical closures are local
truths: each fitted correlation holds in a validity regime and is
meaningless outside it, and the literature itself ships multi-regime
correlations as internally branched single objects.  The framework
needs exactly one construct to make such content evaluable.  The
design space was cut by the §19 separation applied as a dividing
rule: **what changes with regime is data; what changes mechanism is
physics.**  Regime stitching is curation content with applicability
metadata; a change of physical mechanism (precipitation onset, phase
appearance) must never be spelled as a piecewise patch — a patched
mechanism is invisible to the architecture.  The rule applies to the
representation, not the phenomenon: the same effect may honestly be
interpolated empirically or modelled as explicit mechanism — the
choice is conscious modelling.

- **Binary, sign-keyed, boolean-free** — `piecewise(cond, below,
  above)`; the sign of an ordinary scalar expression selects the
  branch.  Thresholds are fitted coefficients like any other:
  symbolic constants valued through the data layer (R-EQ-1 intact).
  No comparison operators, no boolean type domain — the condition is
  never logic, always physics-state.
- **Differentiated branch-wise** — `∂piecewise(cond,a,b) =
  piecewise(cond, ∂a, ∂b)`; the breakpoint jump contributes no term.
  Correlations are evaluated within regimes; continuity is a
  curation-quality property, not a language invariant.  One hard
  line: content entering conserved-quantity inventory relations
  (density, energy content, equilibrium composition) must be
  continuous at its branch boundaries — a jump there is inventory
  creation the conservation audit cannot see — enforced as a
  mandatory curation zero-jump diagnostic.  Transport coefficients
  are exempt: the bookkeeping accounts every flux either way.
  *Ruled 2026-12-30:* the obligation attaches to the equation, not
  the quantity — an equation carries
  `promo:continuityRequirement → contreq_zero_jump`, an
  ontology-seeded instance set (a C1 requirement arrives with its
  first consumer).  The variable's classification axes demonstrably
  cannot carry the distinction — composition and transport outputs
  are classified identically — so the mark is explicit curation,
  not derivation.  The diagnostic is numeric and read-only: the
  affine condition's root is located analytically, both branches
  evaluated there with operand values resolved through the data
  pins; marked+jump is an error, unmarked+jump an advisory,
  unresolvable values an unresolved finding.  Non-affine
  conditions are an honest refusal — root locating is solver
  machinery, not a curation scan.
- **Evaluated eagerly** — both branches evaluate, the sign mask
  selects elementwise (`np.where`-style in every dialect).  Branches
  must therefore be mathematically evaluable over the whole domain:
  validity is empirical, not mathematical.  Masked evaluation is a
  deferred implementation refinement that changes no semantics.
- **The kink stays explicit in the tree** — never hidden inside
  `max`/`min` spellings — so future event-aware codegen can still
  see it.

Spatial piecewise-ness is a different matter entirely: finite-volume
meshing is topology, not expression language (the committed
distributed-systems direction in its own right).  Runtime mechanism
switching is physics — the complementarity/event-dynamic thread,
deliberately out of this construct's scope.

## 26. Algebraic modelling and identification/data-approximation are separate activities

Ruled in dialogue 2026-12-08 — the lesson of the Podlaha Table IV
thread, which started as a question about one electrolyte correlation
and ended as a general architecture boundary.  **The algebraic model
layer states relations; the identification/approximation layer
supplies numbers and fitted forms — and the two never share a
representation.**  R-DATA-14 (fitting stays separate) was the
inverse-problem instance of this principle; the Podlaha thread
revealed it as the general law covering the whole approximation
epistemic class.  The parser boundary is not an implementation
convenience — it is the architectural enforcement of the separation:
what cannot be spelled symbolically is not algebra and does not
belong in the expression language at all.

- **Two closure classes, split by epistemic kind, both living in
  closure artefact lines.**  *Symbolic-regime closures* — fitted
  analytic forms valid per regime (the Podlaha conductivity/
  activity polynomials) — are algebraic content: their information
  is symbolic, merely regime-indexed, and `piecewise` (§25) is
  their honest spelling.  *Numeric tables* — CoolProp grids,
  thermodynamic tables, most of what material databases actually
  ship — are approximation content throughout: a table is numbers,
  and no symbolic spelling of it can exist.
- **Tables are opaque surfaces; interpolation is binding
  machinery.**  A tabled property is the extreme case of the
  R-EQ-12 opaque surface: no defining equation *can* exist because
  the information content is numeric rather than symbolic.  The
  closure line declares the variable with its units and signature;
  equations reference it like any other quantity.  The grid and
  values live in the data layer; the interpolation happens at
  binding/codegen time, the table shipping in the export bundle
  like value-cell literals do, with method-family runtime helpers
  per dialect (the `promo_piecewise` precedent).  **The parser is
  never extended for data interpolation — no `interp()` keyword,
  no table reference in expression text** — the variable reference
  suffices, which is the maximal form of the separation.  The
  applicability domain is intrinsic: the grid's convex hull is the
  validity range, and the advisory diagnostic is a bounds check.
  *Ruled 2026-12-30:* **the binding is materialization** — a
  resolve gesture copies grid+values+method from the data
  artefact's `promo:TableSurface` onto the closure variable's
  surface, stamping `promo:valueReference`/`promo:resolvedVersion`
  on the surface node — the R-DATA-11 reference+snapshot
  discipline lifted from cells to surfaces.  Re-resolution is the
  update gesture; version drift flags `stale-surface-reference`
  in the instantiation report, never silently updates.  The axis
  signature is closure-side content — source axes name
  in-artefact quantity nodes (the open quantity-identity
  question), so the bind request supplies the ordered argument
  variables explicitly.  Binding-by-reference was the rejected
  alternative: it would leak data-artefact internals into codegen
  scope and make staleness uncheckable.
- **Interpolation methods are ontology-seeded instances** — the
  R-DATA-6 pattern — carrying two annotations from birth: the
  *differentiability order* the interpolant guarantees, and the
  *derivative semantics* (interpolant-exact vs estimator-with-noise-
  model).  The choice is per-table curation metadata because it is
  genuinely case-dependent: curated smooth tables take the
  interpolant's own derivative (C² splines make that exact-within-
  the-fit — the mainstream thermodynamic-database answer); noisy
  measurement data needs derivative *estimation* — noise-model-
  dependent, identification-flavoured, provenance-bearing.
- **What Løvfall contributes** (re-read for this question): the
  thesis never treats tabulated data at all — the RGrad world
  presumes closed-form surfaces throughout, which is itself
  evidence that mainstream thermodynamics avoids the problem rather
  than solving it.  What it does establish: numerical divided-
  difference differentiation is dismissed as inaccurate at the high
  orders stability analysis needs (the field's reason for going
  symbolic/AD — exact to round-off), and the Kedem/Griewank branch
  trap — control-flow-dependent expressions silently differentiate
  wrong at branch points, "no obvious solution other than
  restricting all expressions to be continuous and differentiable"
  — is direct support for R-EQ-18's zero-jump continuity
  discipline: the kink problem is unsolvable in general, so
  requiring continuity is the only honest stance.
- **Closure pinning gets its own pin kind** — `promo:usesClosure`.
  Candidate-ness is the point of the R-DATA-12 partitioning: the
  behaviour linker must distinguish swappable empirical closures
  from physical-fact library content, and the pin kind is what makes
  "pinned closures only" implementable.  Curation is script-driven
  (transcription is bulk, mechanical, provenance-annotated work —
  the R-DATA-1 adapter precedent); the equation editor is the
  inspection surface, artefact-class-aware, no fork.
- **Closures are consumed as foreign alternatives on canonical
  variables** (R-DATA-24, ruled 2026-12-11 — the caloric root-
  formulation ruling).  A closure computes *quantities*, and a
  quantity is its canonical IRI — so the form equation is an
  alternative on the canonical variable itself, never a copy on a
  closure-local formal.  Since equation alternatives physically
  nest in the variable's home graph, foreign attachment inverts
  the storage: the equation triples live in the closure graph,
  the anchor on the canonical IRI is sparse (type + `hasEquation`
  only), and scope resolution merges them for pinned consumers
  while the home copy owns metadata regardless of load order.
  Nothing downstream knows or cares: the behaviour linker,
  instantiation and codegen read the merged alternatives exactly
  like home-authored ones, and selection is per entity type as
  always.  Inputs are the canonical variables directly —
  closure-local input copies are redundant for unit-coherent
  lines.  What stays closure-local is exactly the coefficient
  bank: fitted constants with no pre-bound values, fed at
  instantiation through the data layer (`coefficientsFor`
  backlinks, `feedsVariable` hints, R-DATA-22 fill assistance).
  Unit-baked fits — forms whose
  coefficients silently assume non-coherent input units (the
  Podlaha mol/cm³ family) — spell the conversion explicitly per
  the next bullet (ruled 2026-12-29, R-DATA-26); the ban on
  closure-local copies of canonical quantities stands throughout.
  The first full consumer — a thermal lump closing
  through `closure-cp-constant` — still needs the canonical
  integrated caloric constraint authored in the library; that
  is curation content, not machinery.  Amended 2026-12-17 with
  write-path ownership partitioning: the merge echoes foreign
  alternatives into the editor's equation list, so a round-trip
  through the normal write path would re-home them — the split
  that corrupted E_51.  The write path now partitions by
  ownership: an unchanged foreign echo is dropped silently (the
  anchor owns the link), edited foreign content rejects 422 with
  a pointer to the alternatives endpoint.  Routing edits to the
  owning graph automatically stays undesignated — cross-graph
  mutation semantics need their own ruling if ever wanted.
- **Unit-baked fits spell conversion in ordinary algebra —
  declared, verified, never performed** (ruled 2026-12-29,
  R-DATA-26).  The Podlaha mol/cm³ family's resolution: the
  scaling is part of the fitted form, so the form's input is a
  *scaled quantity* — a true relation, spelled explicitly.  One
  scaled-input variable per converted argument, defined by an
  exact conversion equation referencing the canonical variable
  (`c_cm3 := c * conv_cm3`-shape), feeding the literature-verbatim
  form.  The scaled input is derived closure content — it
  references the canonical quantity rather than duplicating it,
  so R-DATA-24's copy ban is untouched.  The conversion factors
  are exact mathematics — dimensionless ratios (1 mol/cm³
  = 10⁶ mol/m³ carries no unit-vector change), affine where the
  scale demands (°C) — seeded once as foundation constants under
  the two-leg admittance test (the `universe!two`/`const_pi`
  pattern), never re-authored per closure.  R-DATA-4 is intact:
  values transcribe to coherent SI exactly as before; the
  conversion equations are algebraic relations between
  quantities, not import-time unit transformation of data.  The
  enforcement blind spot is real and shaped the ruling:
  dimensionless conversion means a *missing* conversion
  type-checks — dimensional analysis cannot police the
  discipline.  So the closure artefact declares its input-unit
  convention as metadata — joining the fit-quadruple identity
  (form + subject + coefficients + provenance + declared input
  units) — and curation machinery *validates the spelled
  conversions against the declaration*: verification, never
  performance.  The hard line: **no binding-time or codegen-time
  unit conversion anywhere** — a conversion machinery performs is
  semantics outside the equations, contradicting the invariant
  that equations carry all relations; a conversion machinery
  verifies is quality control over visible algebra.  Long-run the
  surface shrinks: identification-era fits are SI-native by
  construction, and the declared convention demotes to
  transcription provenance.  Amended same day with the naming
  source (user-ruled): the convention metadata names units by
  **QUDT unit IRIs** — reference and annotation only, never an
  import (QUDT is OWL-heavy, R-ONT-3 intact) and never machinery:
  QUDT-style `conversionMultiplier`-driven transformation is
  exactly the machinery-performed conversion the ruling rejects,
  and a QUDT unit layer inside checking or binding would be a
  second shadow algebra beside the dimension vector, the
  token-signature mistake repeated.  The conversion factors stay
  exact seeded constants — SI-definitional arithmetic needing no
  external authority — carrying QUDT/SI provenance links for
  traceability.  QUDT quantity-kind links on variables remain the
  separate external-IRI backlog item, independent of this ruling.
  Rejected: silent binding-time
  conversion (invisible semantics); re-fitting in SI as the
  transcription default (destroys literature-faithfulness —
  legitimate per artefact as identification-layer re-curation
  under the R-DATA-18 sharp/deployed precedent, never the
  default); closure-local input copies (R-DATA-24).
  *Migrated 2026-12-29 evening:* the Podlaha Table IV line moved
  to the explicit spelling — four canonical `[N]` library
  quantities, seven `[N]` closure-scaled quantities, `inv(conv_*)`
  in the output equations — with Option B retained (separate
  species quantities; no species axis on concentration-style
  variables).
- **Deployed closures are curated smooth** (amended same day,
  R-DATA-18).  Derivatives of closure content are unavoidable —
  numerically (implicit integration needs `∂κ/∂c`-type Jacobian
  entries even where no equation spells them) and physically (the
  electrolyte thermodynamic factor `1 + ∂ln γ/∂ln c` *is* a
  derivative of fitted content).  So the deployed form is a
  continuous transition spelled in ordinary algebra — sigmoid-family
  blends `w·above + (1−w)·below` with the blend location and width
  as data — needing no construct at all, while the sharp `piecewise`
  transcription survives as the literature-faithful provenance
  parent.  The re-approximation is a curation act of the
  identification layer, which is exactly what the separation is
  for.  Curation diagnostics accordingly cover monotonicity/
  overshoot inside the transition region, alongside zero-jump.
- **No empirical closure may impose event detection on the
  runtime** (R-DATA-19).  The suite emits; the user runs — and a
  smooth emitted residual integrates with standard stiff solvers,
  no event machinery anywhere.  C⁰ kinks are stepped over in
  practice; jumps in value are the only genuinely event-demanding
  case, and they are either ruled out (conserved content, R-EQ-18)
  or curated away by the smooth blend.  Event/complementarity
  machinery is reserved for genuine mechanism switching — physics,
  the open zincate-knee thread — where it will be designed
  deliberately rather than inherited accidentally from data
  approximation.
- **Open within the principle** — derivative estimation from noisy
  data: modulation-function methods (convolution projection onto
  test functions — dimension-agnostic in principle though developed
  for time derivatives), Savitzky–Golay, regularised splines,
  Gaussian processes.  Case-dependent by nature; the method
  taxonomy admits them as provenance-bearing instances, but which
  noise models and scaling analyses apply is deferred analysis —
  the first consumer drives it.

## 27. Initial conditions — the state-variable box is direction-neutral; determination is structural

Ruled in dialogue 2026-12-13.  Two threads that had been open since
the caloric root-formulation ruling — how a non-causal constraint is
hosted in the machinery, and how initial conditions are determined —
turned out to be one design.  The trigger case: the thermal state
integrates `dH/dt`, the physics reads temperature off the state, and
what is known at time zero is the measured temperature, not the
enthalpy.

- **Fundamental / primary / secondary — three classes, not two.**
  The *fundamental* state is the foundation of the var/expr bipartite
  graph (`U, S, V, n` — the leaves, §24).  The **primary state** is
  the conserved quantities — the quantities the dynamic balances
  integrate and the token flows transport.  They may coincide with
  fundamental variables (`n`) or be derived from them (`H` by
  Legendre transformation); derivation does not cost them the role,
  and the class is open-ended — more conserved quantities with this
  flavour arrive as the physics widens.  The **secondary state** is
  everything determined from the primary state — the conjugate
  intensives (`T`, `p`, `μ`) and all downstream quantities.  The
  classification is ontology-seeded vocabulary consumed by machinery
  and editors, never hard-coded anywhere.  Seeded 2026-12-14 as
  children of `function:state` (§24 — the merged tree ruled the
  same evening; consumers match term IRIs never labels).
  Refined 2026-12-15: the class is not exhausted by strict
  conservation.  Species amount is primary because it is part of
  the configuration space — the special role comes with the
  geometry, and reaction-source terms do not cost it (§29).
  Entropy is primary as a quantity essential to the study of
  physical systems — transportable content with production, the
  second-law inventory — a special role similar to the conserved
  quantities.  The criterion is thus the inventory character —
  what the system *contains* (§19) — with the physics of each
  member on record, never a conservation gate; production or
  consumption of a content is visible in its balance structure,
  not in a classification.  Surface coverage `theta` is an open
  case (open design questions).

- **The state-variable box is one object, direction-neutral.**
  All relations determining secondary from primary states — the
  determination chain the var/expr graph supplies — form one
  collection of residuals over primary and secondary variables.
  It is not a causal chain even at runtime: the caloric constraint
  `H = ∫cp(T')dT'` is authored explicit-in-H, so reading `T` off
  the state is already a numerical inversion *inside* the forward
  pass (the classical root-in-the-integration-loop).  There is
  therefore one object with two consumption contexts: at runtime
  the integrator hands over the primary states and the box yields
  the secondaries; at time zero measured secondaries are pinned
  and the same residuals yield the primary states.  **Direction
  is never authored** — no inverse equation is ever written, for
  any consumer: inversion is a numerical act over the one authored
  form, warm-started and monotone-guaranteed (`cp > 0` is
  thermodynamic stability), exact in one step whenever the
  residual is affine.  The empirical tradition shipping `cp(T)`
  means the authored form is explicit in the inventory direction —
  so the time-zero direction is forward evaluation, and only the
  runtime direction ever pays iteration.

- **Initial conditions are per-variable data in two modes.**  Each
  primary state needs exactly one independent condition at time
  zero, arriving either *directly* — a measured or otherwise known
  value of the primary state itself — or *indirectly* — measured
  values of secondary states from which the box determines the
  primary.  The choice is per-variable, not per-model; mixed
  specification is the normal case, and the indirect mode is the
  common one in practice because instruments read intensives.
  Both modes are rows in the one simultaneous time-zero solve:
  pins are residuals, the box equations are residuals — there is
  no separate inversion computation, no pipeline, and nothing
  piecemeal.  Initial-condition values are **data, never
  parameters and never equations**: they live in value cells
  (R-DATA-11 reference+snapshot rules apply) on the pinned
  variable — primary or secondary alike.  Provenance-rich
  measurement records (instrument, uncertainty, noise model) are
  identification-thread business and deliberately out of scope.

- **Sufficiency is structural, never numerical-after-the-fact.**
  Whether a set of measurements and direct pins determines the
  primary state is a matching question on the time-zero incidence:
  bipartite matching answers solvability, and Dulmage–Mendelsohn
  decomposition names the offenders — which states lack a
  condition, which measurements conflict — *before* anything is
  solved.  Numerical rank failure at solve time is the reactive
  anti-pattern: it reports that something failed, never what is
  missing.  The analysis needs no symbolic differentiation —
  incidence is syntactic occurrence, already carried by the
  var/expr graph; the machinery is graph algorithms adjacent to
  the scheduler's existing SCC/tearing work.  The forward
  architecture produces index-1 problems by construction, so no
  Pantelides/σ-method index reduction is needed; should
  identification one day invert the integration itself, index
  reduction is that thread's business.

- **Reference states are honest data — no delta quantities.**
  Conserved-quantity states are absolute in formulation, always:
  difference quantities (`ΔH` and its engineering kin) are never
  authored as states, because the frame must scale to reactive
  systems where formation enthalpies anchor the scale absolutely.
  The initial state is a consistent pair — `(T₀, H₀)` must lie on
  the material's caloric curve, established by the time-zero
  determination or by consistent reading from the material's data
  — and the reference state of the constraint is then *adopted* at
  the initial state: `T_ref = T₀`, `H_ref = H₀`.  The reference is
  thereby a certified point on the implicit curve, which seeds the
  runtime inversion exactly at the start and warm thereafter.
  Reference adoption is curation of honest data, never a
  restructuring of quantities.  Refined 2026-12-15: how far the
  zero of the frame may be placed is set by conversion, not by
  convenience.  In the inert corner — no conversion anywhere in
  the model — zero-at-initial is fully legitimate: the enthalpy
  scale's absolute position never enters a balance, and
  `(T_ref, H_ref) = (T₀, 0)` is an honest certified pair.  With
  conversion present the freedom collapses: shifting the zero
  species-by-species must leave every reaction invariant, which
  constrains the shift vector to the element-consistent subspace
  `im(Eᵀ)` — per-atom contributions, exactly what the atomic
  balance enforces — so formation tables are the canonical frame
  and ad-hoc zeros cease to be honest data.  The caloric
  constraint itself is frame-agnostic as an equation: the frame
  is a property of the data values and their provenance, never
  of the relation.

- **Cleanup consequences.**  The `initialise` equation class is
  narrowed to its one legitimate meaning: relations that hold
  *only* at time zero (initial-equilibrium assumptions and their
  kin) — a temporal-scope classification, never a direction.  An
  all-time relation such as the caloric constraint is never
  initialise-class business, and duplicating it into that class
  re-introduces exactly the two-representations drift the ruling
  forbids.  `SolveRoot`/`Root(...)` is retired: it was the
  machinery's early embryo of the same idea, but it *authors* a
  solve-for directive — implicitness is a matching outcome, not
  authored content.  The `par["ic0_*"]` caller channel is
  conceptually wrong-home legacy (initial conditions are data),
  tolerated until the value-cell pin channel covers secondary
  variables.

- **State, accumulation term, and the balance structure** (refined
  in dialogue 2026-12-15, BL §63, closing the rate-as-state inversion
  the early wiring carried).  The **state is the result of the time
  integral** — never the differentiated quantity.  The time
  derivative itself is the **accumulation term** (`dmdt`, `dHdt`,
  `dPdt`), distinct from flow and conversion.  Per token and
  mechanism, `accumulation(token, mechanism)` *is* the sum of the
  flows across the system boundary for that mechanism — the
  reduceSum structure over the mechanism's surface family.  The
  differential balance for a given token reads: total accumulation
  in differential time equals the sum of the mechanism-resolved
  accumulations plus conversion — and the mechanism decomposition
  is authored content, never flattened into a direct sum of
  boundary flows.  The accumulation term is the hinge of the whole
  architecture: it occurs both as the balance's lhs and as the
  integrand of the state's time integral, which is why the slot
  relation (`x := Integral(dx :: t in [to, t])`, R-EQ-3) and the
  balance are separate equations on separate variables.  Declaring
  the *rate* as the state — the old `etype_lumped` wiring — inverts
  the physics and is forbidden content.

- **The closure-level inverse box is degenerate resolution in a
  flat sequence** (ruled in dialogue 2026-12-15, BL §63; the
  representation question this section left open).  There is no box node, no
  nested structure in the assignment: the sequence stays flat and
  authored-order-free, and resolution is a structural analysis over
  it.  Slot relations are recognised structurally — the bare
  running time integral `Integral(dx :: t in [to, t])` — and are
  forward-only: the integrator owns the state, so the slot claims
  its lhs unconditionally and can never inversion-resolve anything.
  Horizon forms (`[to, te]`) are quadrature, and an integral over
  any other coordinate (the caloric T-integral) is ordinary
  direction-neutral content.  States are strictly
  integrator-owned: no algebraic equation ever claims a state lhs
  causally, whatever the authoring order.  Every other equation is
  direction-neutral at closure (R-EQ-20): when its lhs is already
  determined — by the slot, by another claim, or by integrator
  ownership — and exactly one incidence remains open after states,
  endpoints and definitions all pin, the equation inversion-
  resolves that variable; the resolution is a fixpoint because each
  inversion pins one more variable.  What can neither claim nor
  invert is reported with the distinction that matters: every
  incidence pinned is an overconstraint; two or more open is an
  implicit block beyond the degenerate machinery.  Two propagation
  consequences: the inversion *reads* its pinned lhs, so
  reachability traverses that edge (else the chain producing the
  state prunes as unreachable); and a declared state roots its
  slot's chain even when no algebra reads the state back — the
  declaration is itself the demand, since the integrator can carry
  the state only when the slot executes.  Implementation and probe
  validation land in `closure.py` (the `Resolution` analysis shared
  by re-close, ordering and evaluation) with regression coverage in
  `test_closure.py`; the degenerate case is exactly the caloric
  constraint resolving `T` off the integrator-pinned `H` in the
  corrected `etype_lumped` wiring.

Machinery consequences, partially landed 2026-12-30: the forward
state-slot emission is implemented — `PlanBlock.integrated_rate`
derives the named accumulation rate from a declared state's canonical
running time integral, and shared emission renders that rate as the
state derivative (and its t=0/steady-state residual counterpart) in
all three target dialects, with regression coverage in
`test_inventory_states`.  The runtime consumption of non-causal
residual carriers **landed 2026-12-30**: the instantiate pipeline
re-runs the closure engine's resolution analysis per instantiated
entity type (public `closure.resolve_definitions` — one analysis,
two consumers) with endpoints enriched by instantiation knowledge
(binding-derived data pins; constant/fixed/state class natures can
never be inversion unknowns), annotates `EqBinding.inversion_target`,
schedules the inverse box as a singleton algebraic loop that DEFINES
its target, and emits it as an implicit solve iterating the target
while the residual reads the pinned lhs value — derivative body and
t0 initial solve, all three dialects; regressions incl. numeric
end-to-end caloric inversion in `test_inverse_boxes`.  Still pending
implementation: the time-zero pin channel extended to
secondary-state variables; the structural sufficiency analysis at
plan time; editor support for the two specification modes per
variable.
The runtime architecture hosting these boxes is ruled in §28.

## 28. The solver architecture is nested — inversion in the integration loop

Ruled in dialogue 2026-12-14.  How the direction-neutral
state-variable box (§27) is hosted at runtime: numerical inversion
inside the forward integration loop, *not* a monolithic DAE
integrator (DASSL/IDA class).  The monolithic scheme was pushed hard
thirty years ago and never became the default even in large-scale
practice; the finite-volume community went nested with sparse inner
solves.  The target problem class confirms the fit: large but sparse
finite-volume networks mapped from distributed models, not
refinery-scale equation-oriented simultaneous systems.

- **The two architectures are one algebra.**  Block elimination of
  the algebraic variables in the monolithic Newton step *is* the
  nested solve — the Schur complement.  Accuracy therefore does not
  discriminate between them; what does is where error control lives,
  what the emitted code depends on, and how much of the structural
  analysis survives into runtime.

- **The integrator's state vector carries primary states only.**
  Error control applies to true dynamics exclusively — algebraic
  variables never enter the step-size test, so the DASSL-family
  algebraic error-control problem does not arise.  Every derivative
  evaluation first solves the inverse box: warm-started Newton,
  machine-precision tight, exact in one step whenever the residual
  is affine.  The classic objection — inner-solve noise
  contaminating the outer error estimate — evaporates when boxes
  are small and solved to machine precision, which the structural
  analysis below is what guarantees.

- **Stiffness is orthogonal.**  Stiff dynamics demand implicit outer
  integration in either architecture.  The nested frame supplies
  exact reduced Jacobians through the implicit function theorem —
  `dT/dH = 1/cp` for the caloric box — applied through sparse
  solves, never formed densely.  Nested never means explicit-only
  or approximate Jacobians.

- **Two species of inverse box, discovered not authored.**
  *Cell-local* boxes involve one network element's own quantities —
  the caloric inversion `T(H)` per lump or finite-volume cell — and
  fall out as trivial SCCs: elementwise-independent over the network
  index, embarrassingly parallel, scaling-free.  *Network-coupled*
  boxes span the topology — the pressure field of near-incompressible
  flow is the canonical case — and are one large sparse elliptic
  solve per step: the OpenFOAM pressure-projection pattern, itself
  a nested architecture that demonstrably scales to the largest
  finite-volume problems in existence.  Box boundaries are
  matching/SCC fallout over the var/expr incidence, never authored;
  large sparse inner solves are the one place emission complexity
  concentrates — sparse linear algebra in generated code, still far
  lighter than a DASSL-class dependency.

- **Emission weight decides the default.**  §11 demands
  self-contained bundles: a warm-started Newton plus a standard
  integrator is emittable as plain generated code in every dialect;
  a DASSL/IDA-class integrator is a serious external dependency per
  target.  And because direction is never authored (R-EQ-20), the
  architecture choice is an emission-backend decision invisible to
  content — monolithic integration remains a permanent backend
  option should a future model class demand it.  Nothing in the
  artefact layer would notice.

## 29. The configuration space is authored physics structure — conjugate pairs, potentials, and the Legendre lattice

Ruled in dialogue 2026-12-15, seeded by the state-classification
curation of the same day.  §19 ruled that the framework's physics
rests on contact geometry; this section fixes what of that
geometry is *structure the suite may author*, what is *relational
and must be encoded as such*, and what is *representation-relative
and must never be authored at all*.  The trigger question — do the
conjugate pairs affect the machinery of solving equations — has a
clean answer: the numerical kernel is pair-blind, but the pairs are
the grammar by which the mathematical framework is *formed*, and
formation is first-class.  Formulation errors are the highest-cost
errors — the project's founding motivation — so consistency of the
formed mathematics is not a future consumer of this structure but
a present-tense mission consumer, on the same value position as
numerical reliability itself.

- **The pairs are the absolute content.**  The conjugate pairs —
  `(T,S)`, `(p,V)`, per-species `(μᵢ,nᵢ)`, `(φ,Z)` for charge,
  and in mechanics the `(q̇,p)` Legendre pair joining the
  tangent- and cotangent-bundle pictures — are settled physics the
  suite does not redefine.  So is the potential set: `U`, `H`,
  `A`, `G` are the *same* thermodynamic information in four
  coordinate charts — the Legendre transformation is involutive,
  nothing is gained or lost — and the mechanical `L`/`H` pair is
  the same shape.  Each potential is a *complete representation*
  in its natural coordinates, intrinsic to the potential:
  `U:(S,V,n)`, `H:(S,p,n)`, `A:(T,V,n)`, `G:(T,p,n)` — one binary
  choice per conserved pair, the Legendre lattice.  Natural
  coordinates are a property of the potential, never of the
  coordinates themselves.
- **Representation-relative facts are never authored.**  Which
  member of a pair is the independent coordinate is chart-relative
  (`p` is conjugate to `V` in the `U`-chart, an independent
  coordinate in the `H`-chart) — no per-variable classification can
  express it, and any attempt contradicts some chart.  Which chart
  a model uses is model authorship, constrained by the §19 ruling
  that `V` and `n` are never transformed away in the dynamic
  representation.  This is the same discipline as
  fundamental/derived (§24): what the structure already determines
  must not be duplicated by hand.  The pressure pair member makes
  the split visible: `p` belongs to the configuration space
  intrinsically, yet in many process models it is not dynamic at
  all — quasi-static, often absent, or determined by a separate
  equation set established at the beginning with the environment
  fixing the pressure distribution across the internal dynamic
  network.  Configuration-space membership is intrinsic; dynamic
  presence is model representation — the two never constrain each
  other.
- **Implementation (2026-12-15).**  The kernel migrated: the seven
  quantities (`n`, `V`, `p_term`, `chemPot`, `H`, `A`, `G`) and
  their five lattice equations (`E_2`, `E_5`, `E_18`, `E_19`,
  `E_20`) moved from the library into the ontology foundation, joining
  `U`/`S`/`T` — the migration's operand-closure scan confirmed the
  lattice exactly closed, which is the physical content of the
  move: the foundation now carries the configuration space as authored
  equations.  What stayed behind is the boundary itself:
  material-parameterized closures (the caloric `E_86`, the
  ideal-mixture `E_mu_ideal`) and the dynamic determination forms
  (the `E_51`/`E_H` integrators over rates) remain library content
  anchored to the kernel IRIs.  Material properties stay out for a
  principled reason: `Cp` and its kin are partial-derivative
  expressions *of* the thermodynamic energy surface(s) —
  material-specific theory content, not universal structure (§19).
  `R-ONT-4` gained the universal-theory-kernel exception;
  `R-ONT-8` rules the relational facts; foundation self-containment
  (`test_ontology_floor_equations_are_self_contained`) is the
  standing enforcement.  Known gap: a fresh empty store never
  grows the kernel — the migration moves existing library content
  and does not author ab initio; if a from-scratch seed is ever
  wanted, that is a further ruling, not a mechanical addition.
- **Configuration-space membership is authored, never computed.**
  Unlike leaf-ness, membership is not readable from the var/expr
  graph: `T` has a defining equation (`ParDiff(U,S)`) yet is a
  coordinate, `H` has one (Legendre, E_18) yet is a potential,
  `cp` has defining equations and is downstream — identical graph
  shapes, different physics.  The information is genuinely
  semantic, so authored vocabulary is the honest home; it cannot
  contradict the graph because the graph does not speak it.
- **The pairs are the formation grammar.**  `T := ∂U/∂S` reads:
  differentiate the potential in the direction of the partner.
  Every definitional intensive relation is pair-indexed, and the
  integrability conditions are Maxwell's — cross-partials of one
  potential must agree — so thermodynamic consistency of an
  authored relation network becomes *checkable structure* rather
  than curator vigilance: is the network derivable from a single
  potential, are the cross-partials coherent, is the representation
  complete.  Completeness has teeth: `H(T,p,n)` — the shape the
  empirical tables actually ship — is calorically adequate but not
  a complete representation, since `T` is not a natural coordinate
  of `H`; nothing may be silently derived from it that completeness
  does not license.
- **The solving kernel is pair-blind, with one exception class.**
  Matching, decomposition, residuals and Jacobians operate on the
  formed system and need no pair knowledge.  The exception is
  inversion well-posedness: a chart-relation is invertible where
  the potential's curvature in the inverted pair is non-degenerate
  — `cp > 0` is the stability face of this, and across a phase
  change the caloric relation goes flat and `H → T` inversion is
  genuinely ill-posed.  Where inversions exist is therefore
  physics-indexed knowledge, arriving with the thermodynamic-space
  machinery (§27/§28), not a numerical afterthought.
- **Vocabulary consequences (ruled 2026-12-15).**  The relational
  core — the pairs themselves, with their per-species multiplicity,
  and the natural-coordinate sets on potentials — cannot be axis
  picks and is seeded as relational foundation content: settled physics,
  machine-seeded, never hand-authored per model.  No checking
  machinery is built with it — formation-consistency checking
  arrives with its first consumer.  The thin intrinsic shadow —
  potential/coordinate membership as axis picks — is deliberately
  *not* seeded: membership is derivable from the relational facts
  themselves (a potential is what carries natural coordinates, a
  coordinate is what participates in a pair), and a redundant axis
  would re-invite the classification confusion the curation of the
  same day had just cleaned up.  The chart-change edges already
  exist as authored equations (E_18 `H`, E_19 `A`, `G`, the
  `ParDiff` definitions) — the relational facts anchor to the
  variables those equations define; no new physics content and no
  equation-class distinction is authored.

## 30. Behaviour assignments have no base equation — the integrator input is structural

Ruled in dialogue 2026-12-16, one day after the state-semantics
implementation landed (§27/§28 closure half).  The behaviour linker
historically anchored every stated assignment on a picked **base
equation** — by tradition the differential balance, because the
balance is what the integrator consumes.  The tradition was shaped by
single-state entities, where the state was the rate and one balance
was everything.  Its content is true, but under the state/slot
semantics it is *derivable structure rather than authored marking*:

- **The integrator input falls out of the wiring.**  Each declared
  state is defined by its slot — the bare running time integral of
  its accumulation rate (R-EQ-21) — and the rate is defined by
  exactly one equation in the slot's cone: the differential balance.
  Per state, the integrator input is the rate-defining balance,
  automatically, for mass, momentum and energy alike.  A
  multi-content entity has no singular "the balance" to pick.
- **The roots are the demands, not an anchor.**  Declared states root
  their slots; declared outputs root their definers.  The cone is
  demand-driven recursion toward the unchanged endpoints —
  instantiated parameters, ports, states closing the integrator
  loops.  The event-dynamic transports always worked this way
  (stateless, base-less); stated capacities now share the shape, the
  slots providing the roots that exports provide for transports.
- **The base pick was the defect vector.**  The legacy coupling
  "the base equation's lhs becomes the state" is exactly the
  rates-as-states inversion of the physics when the base is a
  balance: picking `E_29` as base makes `dmdt` integrator-owned, and
  the balance can neither claim nor inversion-resolve its own lhs —
  closure fails.  Probe-verified on the real corrected `etype_lumped`
  wiring: base on a differential balance fails closure; no base
  closes perfectly, all twenty equations in natural dependency order,
  the caloric constraint inversion-resolving `T`.

The assignment artefact is unchanged — an ordered sequence plus role
markings.  What retires is the entry gesture: authoring begins from
the state/output declaration and auto-pull grows the sequence around
it, the user adjudicating genuine choices only.  Machinery follow-ups
queued: remove the base-lhs state injection, home the
prescribed-state constraint designation in instantiation, rethink
continuity coverage per token family.  (BL §64; R-INS-14)

**Amended 2026-12-16/17 — the boundary directions (BL §65).**  Two
rulings shape how the demand-driven cone treats boundary variables:

- **Flows are inputs by default (R-INS-15).**  A ``flow``-typed
  variable is determined by the neighbouring event-dynamic transport
  systems, so merely consuming one never auto-pulls its definer —
  input-ness needs no gesture.  The modeller marks it a port, or
  explicitly picks the definer when a conversion genuinely lives
  inside the entity.  An explicit demand (output/state mark)
  overrides the default, so a transport entity still auto-closes its
  output flow.  A dangling consumed flow auto-ports on move — the
  boundary is the only consistent reading.
- **The coupling is symmetric (R-INS-16).**  Flows are inputs,
  efforts are outputs: for every port-declared flow the tool derives
  the effort demand structurally — walking the flow's definers
  transitively (through other flows), collecting every non-flow,
  non-parameter incidence — and presents it as a
  *neighbours-require* advisory, never as sequence content.  Marking
  an advised effort as output is itself a demand whose cone
  auto-pulls the computing chain.  States and outputs are compatible
  marks: a state IS an effort the neighbours may demand.  Parameters
  never enter the advisory — they are auto-supplied endpoints.

## 31. Composite terms are generated from primitive IRIs — the ontology never enumerates products

Ruled in dialogue 2026-12-29.  The question surfaced from the
unit-composition work (§26): QUDT-style vocabularies assign a
distinct IRI to every composite term — `waterTemperature` beside
`water` and `temperature` — which multiplies the ontology by the
cross-product of its domains (materials × quantities × phases ×
positions × reference conditions × …).  The ruling is compositional:

- **Primitives live in their own domains; composites are generated.**
  `water` belongs to the material domain, `temperature` to
  thermodynamics; the composite *water temperature* is constructed
  from the two primitives under explicit roles (bearer/property —
  grammatically the property is the head, the material modifies it),
  and its IRI is **deterministically derived from the canonical
  role tuple**.  The ontology stores primitives plus the composites
  actually used — never the enumerated product space.
- **The semantics are composed, not the string.**  The IRI text is
  never parsed for meaning: the composite resource carries
  decomposition triples (roles → primitive IRIs), and those triples
  are authoritative.  The deterministic IRI is a convenience of
  identity, not a compression format.
- **Preference order at the use site.**  A primitive term alone when
  context supplies the rest (a variable's species/subject binding
  already says *whose* temperature); facet annotation at the use
  site for local composites; a deterministic composite resource only
  when the composition needs durable cross-artefact identity —
  referenceable as one object by data artefacts, closure
  conventions, controlled vocabularies.
- **Non-compositional terms are minted atomically.**  A genuinely
  irreducible term (idiomatic meanings, reference conditions like
  *standard temperature* that no role tuple expresses) gets an
  atomic ProMo IRI when no public one exists; a later-discovered or
  later-published external term is linked as annotation, never
  merged destructively.  This is the exception path, not the rule.
- **Composition must not collapse real distinctions.**  QUDT's many
  "temperatures" are not all redundant: thermodynamic vs Celsius
  temperature, temperature vs temperature difference, scale/frame
  qualifications are genuine primitives or separately constrained
  terms.  The compositional mechanism composes *across* domains
  (property × bearer × qualifiers); it never flattens distinctions
  *within* the quantity-kind domain itself.

Open machinery (first-consumer-driven): the exact minting scheme
for composite IRIs, the role vocabulary (`bearer`/property/
qualifiers), the constructor validation grammar, where composite
resources home (composition namespace vs owning artefact), and the
fork/version interaction when the same composition is built over
differing pins.  (R-ONT-9)

---

## Open deviations / known gaps

*Grouped 2026-12-07 (design review): implementation gaps are ruled
or partially-landed machinery with open work; open design questions
await rulings; deviation records and standing lessons are kept for
orientation, not action.*

### Implementation gaps

- **IC/constraint machinery (§27)** — ruled 2026-12-13, partially
  landed 2026-12-15: the **closure-level representation is
  implemented** — degenerate inversion resolution in the flat
  sequence, slots structurally forward-only, states strictly
  integrator-owned (R-INS-12/13, R-EQ-21) — and probe-validated
  against the real `etype_lumped` content (the caloric constraint
  inversion-resolves `T` off the integrator-pinned `H` with a
  fully closed report).  The `ic_targets` defect is fixed: only
  the bare running time integral binds an IC; horizon forms and
  thermodynamic-coordinate integrals do not.  Still pending: the
  time-zero pin channel extended to
  secondary-state variables (value-cell fed, replacing the
  wrong-home `par["ic0_*"]` legacy), the **emission** side of
  non-causal residual carriers — codegen/scheduling must consume
  the same resolution analysis the closure now reports in
  `ClosureReport.inverted` — the structural time-zero sufficiency
  analysis (bipartite matching + DM decomposition over the t=0
  incidence), editor support for the two per-variable IC
  specification modes, and retirement of the vestigial
  `SolveRoot`/`Root(...)` construct (never exercised by content;
  runtime emission path incomplete).
  Plus
  the §28 solver side (ruled 2026-12-14): emission of the nested
  inverse-box solves — warm-started Newton for cell-local boxes,
  sparse linear algebra for network-coupled ones — exact reduced
  Jacobians via the implicit function theorem, and the
  thermodynamic-space integral machinery (`H = ∫cp dT`, dummy a
  thermodynamic coordinate rather than time), whose first consumer
  is the canonical caloric constraint.  Consumer status
  2026-12-15: the corrected `etype_lumped` wiring is probe-verified
  and presented; persistence awaits the user's review.  Open
  design question: whether the caloric constraint wires manually
  into the assignment's equation sequence or is pulled
  automatically by the state-box machinery — the determination
  chain is supplied by the var/expr graph, which reads as
  auto-inclusion once `H` is a declared state.

- Transport **interface arity** — opened 2026-11-10; ruled: derive,
  don't declare.  Topology is per-instance by construction: *N*
  token arcs on one transport node = *N* boundaries (a cooling fin
  coupled to several solids and the air is legal topology).  The
  canvas refuses only same-pair same-carrier duplicates — never
  counts ports.  Arity is *derived from the assigned behaviour's
  index structure*: a per-arc-indexed constitutive (`F[A_arc]`,
  `k[A_arc]`) is open by construction; a scalar/pairwise coupling
  (`F = k·Δe`, scalar `k`) is exactly-2 by construction — a third
  arc has no slot to bind.  Residual gap: `port-coverage` flags
  the numeric mismatch (3 peers → 9 bound slots) but cannot name
  the semantic reason ("convection is pairwise"), and whether a
  mechanism *family* is intrinsically pairwise (through-law vs
  distributed) may still warrant an ontology-side note on the
  constitutive relation rather than the etype.

- Presence-derived conversion distribution — **ruled 2026-12-06,
  implementation pending** (§9, BL §61).  The engine must separate
  transport propagation from read-only conversion visibility, derive
  hosting from visible presence rather than `hostsReaction`, activate
  reactions on either complete written side, and write appearing
  species side-aware through aggregation/phase declarations.  The
  declarations themselves are the mixture-key prerequisite.

- `E_29` sibling sub-index contraction (`idx_arc_convection` vs
  `idx_arc_mass`) — checker machinery gap; the current model avoids it
  (uses same-index `F_conv . fmc`).  Options recorded in the
  2026-11-03 handoff.

- Component fold (BL §41/§42) — machinery **landed 2026-11-20**:
  `promo:elements` literal element sets on index records plus
  `idx_component` `C = {x,y,z}` (`index_class "component"`).
  Component selection **ruled 2026-11-23 — seeded basis vectors**:
  `e_x`/`e_y`/`e_z` are `[C]`-indexed constant+parameter scheme
  objects (the σ/`F_k` pattern — dimensionless, token-neutral)
  carrying the first foundation-seeded value-cell tables, keyed on the
  index's literal element names.  `v_i ≡ reduceSum(e_i * v, C)`
  extracts, `e_x*vx + e_y*vy + e_z*vz` injects, cross-component
  products contract each factor against its own `e_i` — so
  `E_26`/`E_27`-style terms need no `[C,C']` machinery.  Value
  cells resolve through the artefact's pin scope
  (`_binding_cells`, least→most specific — artefact's own cells
  win).  **Consumer fold landed 2026-11-24** — `r` (ontology
  `V_115`, physical, `[N,C]`, frame) and `v` (library `V_116`,
  macroscopic, `[N,C]`) declared; `v := ParDiff(r,t)` replaces
  `E_6`/`E_9`/`E_10`; the coefficient triples extract components
  (`kConvX := …·reduceSum(e_x·v,C)` &c.); `Axy`/`Axz`/`Ayz`,
  `fKin` and `fPot` contract `e_i·r` / `v·v`; `vx`/`vy`/`vz` and
  `r_x`/`r_y`/`r_z` deleted.  **X↔C seam landed 2026-11-24** —
  `promo:alignedComponent` literal on `ModelNode` declares which
  `C` element a transport's `X` aligns to (element *name*;
  direction cosines deferrable to a richer value).  Seeded
  `e_align [X,C]` (constant+parameter, dimensionless,
  token-neutral) binds it via the new `alignment` binding — the
  σ/`direction` pattern with a component axis: per contact, the
  touched node's unit `C` vector, demand-driven
  (`alignment-undeclared`/`-invalid`/`-ambiguous` problems only
  fire once a consumer binds).  `fP[C] := reduceSum(e_align *
  σ*p_mech, X)` lands a scalar `X` force on the right momentum
  component — the prerequisite for `P[C]` is in place.
  **Momentum slice landed 2026-11-24** — two subjects, per ruling:
  fluid-mechanics contact exports on the convection transport
  (`fP := e_align·σ·p_mech·Ayz`, `v_str := e_align·kConvX·inv(ρ)·Σσp,X`,
  `fmom := fmc·v_str`), mechanics content/balance on the lump
  (`P`, `F_g := m·g·e_z`, `dPdt := F_conv·(fmom+fP) + F_g`,
  `v := P·inv(m)`, `P := m·v`).  Per-contact exports declare the
  mechanism's arc index (`[A_conv,C,N]` — the `fmc` pattern): the
  node slot is what the peer gathers on, and the emit pairs
  elementwise axes **by index name**, not bound elements —
  `e_align{X,C} × fmc{A_conv,N}` is an outer product, so an
  `e_align` consumer may only multiply `X`-typed operands (an
  `A_conv` factor needs an `X`-view alias or a contraction).
  `v` could not go port (BL §18 lock) — `v_str` carries the
  stream-velocity role, token-scoped to `momentum` so it never
  candidates a mass-flow port.  `test_01`: transport wired
  (5-eq sequence), `Node_2` declares `x`; emit verified.
  *Remaining:* genuine tensor objects (`r:r'`, stress) stay BL §42.

  **Lumped balance landed 2026-11-24** — `etype_lumped` conserves
  two contents at once (`dmdt` + `dPdt`), which forced three
  rulings:
  - **`state_variables` is set-valued.**  A lumped entity
    conserves several contents simultaneously; the assignment
    carries a *list* (promo:hasStateVariable multi-valued), the
    closure engine still derives the primary state from the base
    equation's lhs, extras are declared.  `m` binds the live mass
    state through the `E_m_def` alias (`m := dmdt`), not a shadow
    datum — `dPdt` is marked an output so the closure counts it
    consumed.
    **Amended 2026-11-29:** every declared state owns an
    integrator loop — the closure engine's dependency ordering,
    auto-pull, cycle detection, and order-violation checks
    exempt reads of *all* declared states, not only the base
    lhs (the lumped pair never exercised the path: `dPdt`'s
    loop terminates at an output).  First real consumer:
    `model-charge-4`'s `theta` coverage state, whose
    `r_ads ↔ dtheta ↔ theta` feedback is legal only because
    the exemption is per-declared-state.
  - **Identity pairing wins at a port.**  A port var takes its
    own kind from the peer when the peer supplies it; ambiguity
    is only among token-comparable *substitutes* (`fP`/`fmom`/
    `v_str` are all momentum-tokened — identity disambiguates).
  - **Port gathers are axis-takes, not flat picks.**  `Gather.map`
    holds positions along the peer bound axis carrying the
    contact elements (`map_index`, `peer_indices`); each dialect
    emits a native axis-take (`np.take`/`selectdim`/subscripted
    `value`) so vector ports gather whole `[C]`-rows.  Coverage
    counts rows × span.
  `test_01` emits: `dPdt` is the second u-state, `fmom`/`fP`
  gather the transport's `[C]`-rows, balance residual verified.
  *Same-day addenda:* runtime-supplied universe variables are
  `instantiated` — `t` (`V_11`) joined `instantiated` on both
  lumped assignments after BL §48's `E_m_def` integral bound it and
  broke closure; BL §49 landed the queued Darcy law — `fl`
  keeps `port_variable` but computes via
  `E_fl = λ·(L/d)·ṁ·v²/2` (`v_str`, not `v`; `lam`/`Lp`/`dp`
  arc-bound `[A_conv]` instantiation params), upgrading it from
  imposed boundary port to computed export without changing the
  gather semantics for the lump; and BL §50 wired the mechanical
  balance into `etype_lumped` — `dEmdt` as diagnostic output
  (balances are readings), `E_P_int` replicating the BL §48
  slot-alias for `P`, `r` joining `instantiated` as per-node
  geometric datum.  *2026-11-25 addendum (BL §54/§55):* the BL §47
  "ΣF(v)=0 → v" upgrade resolved differently — velocity is
  determined pressure-driven *on the arc*: `E_v_str_darcy`/
  `E_fmc_darcy` (quadratic `Δp ∝ v²` via `sign`/`abs`/`sqrt`
  — explicit, no algebraic loop) sit beside the linear
  `kConvX` laws as alternatives on the same lhs; the
  assignment sequence picks the regime.  The lump's contact
  velocity arrives via the `v_str` port: `E_fKin` fixed in
  place (`v`→`v_str`, its only consumer — the BL §49 physics
  ruling applied consistently), `E_P_int`/`E_v_fromP` dropped
  from `etype_lumped` (dead cone), `v_str` joins `ports` on
  both lump assignments, and `etype_lumped_qss` carries the
  full energy wiring (`dEmdt` diagnostic, no `v`/`P`).

- Overdetermination check — **structural form landed 2026-12-01**
  (`structure.py`): maximum bipartite matching of each emitted
  solve's residual×unknown incidence — surplus independent residual
  rows report `overdetermined-equation` (the constraints compete;
  the solve keeps a minimum-residual solution but the state is
  algebraically constrained — index-1 shape), unclaimed unknown
  columns report `underdetermined-variable` (a free gauge direction
  — usually benign; structural cover does not prove full numeric
  rank).  Diagnostics only — no automatic rewriting, matching the
  CONTROL-semantics posture.  **Placement ruled 2026-12-03**: the
  check is *computed* at plan time — slot extents, the role
  partition and value pins only exist once binding is complete, so
  no earlier stage can state it truthfully (an intra-assignment
  check is impossible by construction: the closure write path
  dedupes same-lhs equations, so overdetermination can only arrive
  cross-entity or as stale/pre-guard data) — but it is *surfaced*
  at report time: `/model` runs the full assembly including
  `plan()` + the bipartite diagnostics, sharing one assembly path
  (`_assemble_instantiation`) with `/code` and `/initial`.
  Modelling-stage information must not be an export-time surprise.
  The deeper **declared-constraint** layer below (constancy pins,
  closures, normalization) remains designed-not-built.  Overdetermination = **declared constraints
  creating algebraic dependencies between vars declared
  independently**.  Sources:
  constancy constraints (`V` const → `m = ρV` links mass/density),
  constitutive closures (EOS, incompressibility), normalization
  (`Σ x_i = 1`), token granularity (`mass = Σ n_i·M_i`).
  **Constancy is instance-scoped** (ruled 2026-11-05): the same var
  may be dynamic on one entity and pinned on another — even within
  one model — so it cannot be `var_class=constant` on the record.
  It is a per-element pin like an IC but for all `t`; the natural
  home is the instantiation/value channel alongside `valueCell`
  (a `promo:hold`-style declaration), demoting the pinned element's
  state to a `der=0` constraint.  The check itself is DOF counting
  over declared structure: `states + algebraics` vs
  `equations + constraints`.

- Cross-artefact consistency review — deferred until all apps are
  operational (impact analysis, publish-boundary SHACL, transactional
  mutation, atomic multi-file persistence, stale `closed` assignments).

- Occurrence-path namespacing — **landed 2026-11-10** (BL §22 Option A:
  the use site is the unit of instantiation).  Each
  (occurrence, entity type) pair instantiates independently: nodes
  partition by longest occurrence-path prefix, inner arcs qualify
  like nodes (`{occ}/{inner}`), var instances carry the path
  (`{occ}/{internal_id}@{et}`), the schedule DAG runs on
  `(occ, et, eq)` nodes, plan slots/blocks carry explicit
  `occurrence` ownership (a bound boundary arc doesn't disqualify),
  emitted names get the occurrence's composite-IRI-fragment chain as
  tag (`c_2_V_5`-style), and value cells resolve qualified-first
  then prefix-stripped (submodel defaults apply, host pins win).
  Sub-plans persist populated per occurrence and replay standalone
  via `?instantiation=<artefact>#occ_N` (`_pinned_plan`).  *Remaining:* shared-`var_class`
  constants still duplicate per occurrence (dedup later); a
  spurious shared loop can tag an occurrence whose own DAG is
  acyclic (aggregated port edges are conservative).

- `promo:Mechanism` vocabulary (BL §32 stage 2) — **partially landed
  2026-11-11**: `promo:drives` foundation-seeded on mechanism leaves
  (effort-token coupling signature; `carries` = the inherited
  `promo:token` family — free) plus the `mechanism_drives`
  ancestry-union walk.  Still unbuilt: the pairing resolver in
  `builder.contact_arc_domain` (`port-domain-ambiguous` still
  terminates), the effort-availability advisory at contacts,
  `conjugates` (entropy — no consumer), and the `promo:Mechanism`
  resource layer (needed only when one etype hosts two mechanisms).
  First consumer = the first multi-mechanism model.
  *BL §56 progress 2026-11-25:* charge transport landed as a
  **single** mechanism — `etype_charge_transport` +
  `etype_conduction_transport` (`drives charge`), `idx_arc_charge`/`A_el`,
  `F_el`, and the `qel`/`fe`/`Ue`/`Cel`/`kEl`/`Rel` family with
  closed assignments (capacitive conductor ruled).  The electrode
  (charge + mass on one boundary) remains the pairing resolver's
  first real consumer.
  *BL §57 progress 2026-11-30:* the electrochemistry layer landed —
  `mu_el := mu + z_el·F·Ue` (charge+component_mass effort), `Pel`
  (energy port), `D_s`/`kel` Nernst-Einstein, the electrolyte lump
  with `E_qel_species`/`E_fnd_el` diffusion legs, and the DL
  electrode pair (phase-boundary point nodes, continuity by
  identity) — plus the `assignments-ct` line carrying the
  ct-adsorption variant (`theta` coverage state, `r_ads`/`r_des`/
  `r_et` kinetics).  `model-charge-4` is its first artefact; the
  electrode stays single-paired per side, so the pairing resolver
  is still unconsumed by real ambiguity.
  *charge-5 implementation rulings 2026-12-01 — recorded here, not
  in the BL discussion (BL §58 is a different, later section):*
  `model-charge-5` (discharge through a
  heating wire + room) instantiates clean in all three dialects and
  is the **first electrochemical model numerically run** — the t0
  solve converges, Radau integrates, and series-current continuity
  establishes correctly through the transient.  Three rulings:
  - **The sequence is the entity's computation plan.**  A variable
    surviving as a sequence lhs is *computed* there — the
    class-level `BOUND_KINDS` fallback (`constant`/`parameter`)
    only classifies what the sequence does not define.  `H`/`ahq`
    are var_class `parameter` yet equation-defined on the thermal
    lumps; class-first ordering emitted dead `par` reads in
    `derivative()` and stale closure captures in the t0 solve.
  - **Every bound peer contributes its producer edge.**  One
    port's contacts may bind *different* peers (the load gathers
    the conductor's effort at one contact, the environment pin at
    the other); collapsing the port to one entry drops the edge to
    the real producer whenever the survivor is a data pin, and the
    consumer mis-schedules before its gather exists.
  - **X↔A_el stays open — write join-free physics instead.**
    Direct probe: sub-index reduction itself is correct
    (`reduceSum(fe, A_el) → [N]`); the per-contact `Ue*fe` form
    still cannot emit because `Ue` binds `[X]` against `fe`'s
    `[A_el,N]` — the BL §32/§45 contract gap unchanged.  For a
    resistive element the correct spelling needs no join:
    `Pel := Gel·(reduceSum(σ·Ue, X))²` (element conductance ×
    contact-voltage-drop²).  Scripting trap: equation records key
    on durable IRI — the server mints numeric `internal_id`s
    (`E_Pel_tot`'s record is `E_108`), so `internal_id`-matched
    rewrites silently never fire.  *Settled 2026-12-24 — see the
    single-mint-authority ruling below.*

- **Single mint authority for internalIDs** — **ruled and implemented
  2026-12-24** (R-EQ-22, amending R-EQ-11): ids are generated in
  exactly one place — the store counter (`next_internal_id`), which
  scans the whole dataset because ids double as IRI fragments,
  expression surface symbols and codegen `par[...]` keys.  Write
  paths never honour a client-supplied `internal_id`: an existing
  record keeps its stored id, a new one mints fresh — or, for
  variables, derives the id from the durable client-authored IRI
  fragment (the keyed migration enforces `{graph}#{internalID}`, so
  the fragment *is* the id — derivation, not generation; a fragment
  colliding with another subject's id dataset-wide is a 409).
  Equation ids are numeric-only (`E_<digits>`) because the printed
  document hyperlinks by number; seeded floor records carry
  deterministic frags by design (reproducible by construction), and
  species/modeller internalIDs are their IRI fragments — derivation,
  exempt from the counter classes.  Scripts replace alternatives by
  echoing the server-minted id from a prior response; an unmatched
  echo mints fresh rather than replacing.  Defence in depth: the
  load migration rewrites legacy non-conforming equation ids and
  logs loudly (a firing rewrite is a defect signal — minting a
  *missing* id is the designed seed path), and the consistency
  report audits format and dataset-wide uniqueness passively.  The
  defect this closes: write paths once persisted client ids verbatim
  while the load migration renumbered non-numeric ones — authored
  semantic ids (`E_k1sel_zo`) were stomped on every load, so
  committed files and the live store diverged perpetually.  Numbers
  are additionally monotonic across deletion and restart: the mint
  floors at a persisted high-water mark (`promo:idHighWater`, one
  JSON literal on the ontology graph identifier) — the dataset scan
  alone would re-open a deleted top id's number, and an equation
  number once printed in a document must never rebind to a different
  equation.  (The old ProMo carried the same persisted counter.)

- **Piecewise-expression construct** — **ruled and implemented
  2026-12-07** (§25, BL §62): binary sign-keyed node
  `piecewise(cond, below, above)` — parser keyword, checker branch
  conformance (units + elementwise index structure, scalar
  broadcast, condition units unconstrained), canonical operation
  `promolg:Piecewise` with RDF persistence, branch-wise
  differentiation in `differentiate.py` (a Kronecker delta inside a
  piecewise within an index reduction refuses honestly — the mixed
  branch-sum is inexpressible), eager sign-mask emission per
  dialect (`np.where` / `promo_piecewise` MultiDimVar helper /
  broadcast `ifelse` / LaTeX cases), editor palette + help + latex
  preview + syntax diagram, 24 regression tests.  Remaining: the
  mandatory conserved-quantity zero-jump curation diagnostic
  (belongs to the data-curation machinery, not the expression
  language) and the masked-evaluation refinement.  First
  consumers: the Podlaha Table IV electrolyte correlations.

- Mediated-flow licensing (§14) — enforced 2026-11-10 via the
  ontology-declared `requiresMechanism` rule constraint.  Compatibility
  callers omitting endpoint entity types still skip this check; new
  callers must supply them.

- BL §33 machinery — authored/phantom ports: landed (`14d6aff`);
  strict referenced boundary: **enforced 2026-11-10** — the
  connect gesture's automaton swallows an armed completion at any
  leaf not declared a port (the artefact's root-composite open
  arcs, `externalIri` = inside leaf); standalone instantiation
  with phantom closures: ruled, partial — the overlay
  (`_phantom_overlay`) materializes phantom peers for severed and
  authored terminals; evaluate-on-use items remain open.

- **Existing token declarations and physical-interface licensing** —
  generic controller variables may still carry observation/manipulation
  memberships from earlier authoring. Correction requires explicit impact
  review, not automatic data rewriting. Transport-target actuation licensing
  is implemented; no persisted role sticker is needed where the role can
  be derived. General information processing remains open.

- **Value-layer eviction — resolved 2026-12-30 as realignment,
  not migration** — the ruled picture (§23, 2026-12-05) was
  "reference+snapshot; the model artefact never carries values".
  The data-layer machinery it called unbuilt has since landed
  (data artefacts, `usesData` pins, `/values/resolve`, staleness
  diagnostics).  The residual question — what the existing
  model-local `promo:ValueCell` tables are — was answered by
  looking at the content: the model's cells hold operating
  conditions (`to`, `te`, conversion and geometry constants),
  boundary pins (`p_mech`, `dmdt`) and initial loadings (`m`).
  **None of it has a species subject — it is not data, it is
  instantiation content** — so R-DATA-20 gives it no
  data-artefact home.  Un-referenced value cells are therefore
  the legal **fill-in channel**: local curation, never
  snapshots; the staleness machinery correctly ignores them.
  "Never carries values" scopes to *data-resolved* values.
  Scenario/operating-set artefact classes remain possible future
  vocabulary — deferred until a second consumer needs curated,
  versioned operating sets (premature for the battery example).

- **Closure-line machinery (R-DATA-15..17)** — ruled 2026-12-08
  (§26), landed in pieces since: `promo:usesClosure` pins and
  closure artefact typing are live; the zero-jump curation
  diagnostic landed 2026-12-30 (`contreq_zero_jump`,
  `/api/equation/consistency` — `E_ceqzn_sharp_p4` marked);
  the interpolated-closure binding landed the same day as
  materialization (`POST /api/instantiate/values/resolve-surface`).
  Still open: first committed table content (Zhang OCP
  candidate), codegen methods beyond `interp_multilinear`,
  indexed surfaces, the §26 bounds-check advisory.

### Open design questions

- Initial-loading presence seeding — presence is currently seeded
  only by reservoir injection, a continuing-feed picture.  A closed
  cell has no reservoir: its assembly contents are initial loading
  (amount-layer data, BL §61), and nonzero initial material
  presupposes presence.  How presence seeding interacts with either
  loading representation is unresolved — the closed cell is its
  first consumer.

- **Runtime mechanism switching** — opened 2026-12-07 (§25, BL
  §62): a mid-simulation change of physical mechanism — precipitation
  onset, phase appearance/disappearance — is physics, not data, and
  the piecewise construct is explicitly never its spelling.
  Candidates are complementarity formulations and event-dynamic
  structure switching; distinct from the ruled modelling-time regime
  mechanism (R-MOD-3 sibling etypes), which cannot switch
  mid-integration.  Nothing ruled.  First consumer: the zincate
  end-of-life knee on the flashlight refinement ladder.

- **Derivative estimation from noisy data** — opened 2026-12-08
  (§26): when tabled content originates in measurement rather than
  upstream smoothing, the interpolant's own derivative is not an
  honest answer — the derivative must be *estimated* under a noise
  model.  Candidates: modulation-function methods (convolution
  projection onto test functions; developed for time derivatives,
  dimension-agnostic in principle but unanalysed for property-data
  use), Savitzky–Golay, regularised splines, Gaussian processes.
  Ruled case-dependent by design — the method taxonomy
  (R-DATA-16) admits them as provenance-bearing instances; which
  noise models and scaling analyses apply is deferred analysis,
  first consumer drives.

- **Surface coverage `theta` — what is it?** — opened 2026-12-15
  (§27 refinement): coverage is the inventory of the surface-kinetic
  balance, integrated by the adsorbate rate equations, yet it is
  neither conserved nor part of the thermodynamic configuration
  space, and the user-curation dialogue could not place it — "not
  anymore sure what it is."  It carries the plain `function:state`
  pick meanwhile as the visible residual of the open case.  The
  question is whether the primary criterion's inventory character
  extends to kinetic inventories of this kind or whether a further
  distinction (surface-phase state? reaction-plane content?) is
  wanted.  First consumer: the surface-kinetics thread, when a
  model integrates coverage dynamics.

- **Cross-domain foundation linking — optics, molecular modelling** —
  opened 2026-12-18 (§17): moving into other physics domains poses a
  link-*and*-separate problem — how new-domain concepts and their
  mathematics link to the existing foundation (shared quantities,
  shared structure) while staying separated as their own domain
  articulation.  The two-leg admittance test (§17) governs what of
  the new domain may join the foundation at all; the open question
  is the representation of the boundary itself — domain artefact
  lines pinning a shared foundation vs foundation extension per
  domain.  Unruled; first consumer is the first non-thermal/
  non-electrochemical domain seriously attempted.

- **GUI per artefact class** — opened 2026-12-18: the artefact
  classes want different authoring postures, not one stretched
  surface.  Foundation: inspect-almost-never-edit — everything
  readable, mutation a deliberate, bannered act.  Empirical
  (closures): the equation editor's existing home ground, but the
  fit quadruple (form + subject + coefficients + provenance) is
  currently invisible as a unit — the editor should show a closure
  as form equations *plus* their coefficient-bank reference.
  Data: no authoring surface exists at all — every data artefact
  so far was script-transcribed, and data editing is grid-shaped
  (rows of quantity/value/unit/subject-key/provenance, plus table
  surfaces), not expression-tree-shaped.  Ruled direction: **two
  surfaces, not one stretched one** — the equation editor grows
  class-awareness; the data surface is new machinery, and it is
  linked to the instantiation and identification parts of the
  suite (value grids are what both consume and produce).

- **Functional templates deferred to identification** — ruled
  2026-12-18: generic functional templates (polynomial skeletons
  and other basis-function forms) are **not built now** — the
  duplication cost of spelling forms directly is minimal.  Their
  proper home is the identification domain, where building the
  approximation function *is* the problem (optimisation over sums
  of basis functions, many methods).  Revisit when identification
  work starts.  Amended same day with the production/housing split
  (user-ruled): identification produces coefficient sets; the
  data layer houses them.  Fitted coefficients are data-artefact
  content in the empirical-model domain regardless of who ran the
  fit — transcribed foreign fits (CoolProp/NIST), in-suite
  identification output, and unfitted measured values all share
  one artefact shape; provenance carries the production story
  (source reference vs in-suite method and residuals).  The
  identification machinery plugs in as a provenance-generating
  authoring client of the data layer, never as its owner.

- **Property data at scale — build or use a database?** — opened
  2026-12-18, directionally answered *neither, not now*: external
  databases (NIST REFPROP, CoolProp, ThermoData Engine) are
  **sources, never stores** — transcription into subject-keyed data
  artefacts is one-way and provenance-carrying, and the artefact
  model itself is already the graph-shaped store the semantics
  need.  The open residue is scale, not semantics: (a) lookup-time
  indexing once the population reaches hundreds of species ×
  property families — an implementation detail of the data service,
  with Oxigraph/oxrdflib noted as the realistic evolution path if
  store pain ever appears; (b) write-heavy use once identification
  work *produces* fitted coefficients rather than only consuming
  them — the fit-quadruple identity (form + subject + coefficients
  + provenance) must carry that.  Revisit when either pressure is
  real.  First consumer driving the shape: the methane EOS
  coefficient migration (81 CoolProp values currently stranded as
  pre-bound library values).

### Deviation records and standing lessons

- **Charge-series frame PURGED 2026-12-05** — the BL §56/§57
  progress notes and charge-5 rulings above describe the retired
  naked-charge battery
  architecture (models, `idx_arc_charge`/`F_el`, conduction
  transport types all deleted; archive tag
  `archive/pre-foundation-purge`).  The replacement frame is
  §21/§22 of this document.

- Seed-derived vs ruled drift — foundation migrations can silently
  re-implement superseded semantics (found 2026-11-06: F_* token
  decls resurrected post-strip).  Review audits the seed layer
  against the rulings, not just data files.
