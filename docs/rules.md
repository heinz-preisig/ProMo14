# Rules — ProMo suite

Living — realigned to rulings through 2026-12-30.

**The normative extract.** Every rule below is imperative, citable by
ID, and — where machinery exists — enforced by a guard or test named
in the margin.  Rationale, history, and rejected alternatives live in
`design-principles.md` (§ references below); this document carries
only *what must hold*.  If a rule here contradicts a principle entry,
the rule is stale — fix it in the same commit as the ruling that
moved.  Format discipline: one line per rule, no narrative, no dates
except in citations; bloat and vagueness are review findings.

Citation format in code reviews, tests, and commit messages:
`R-ONT-3`, `R-EQ-1`, …  Section citations: bare `§n` refers to
`design-principles.md`; `BL §nn` refers to
`behaviour-linker-design-discussion.md` — never bare, since the two
numberings collide.

---

## ONT — semantics & ontology

- **R-ONT-1** Semantics lives in the ontology.  Code reads
  ontology-declared categories (indexClass, token, capability, drives,
  etype ancestry); a missing semantic means *extend the ontology*,
  never special-case code.  (§1 — audit: no hardcoded
  mechanism/token/domain names in backend logic)
- **R-ONT-2** `promo#` is vocabulary only; instance IRIs live under
  `{graphIRI}#`.  (§1)
- **R-ONT-3** RDFS only — no OWL.  `promo:parent` ancestry supplies
  hierarchy; richer inference is resolved in code over declared
  predicates.  (§10 — audit: `grep 'owl:' data/*.trig` empty)
- **R-ONT-4** The seed foundation carries machinery, not physics: seeded
  constants are the algebraic numerals (`zero`/`one`/`half`) plus the
  mathematical-universal and defining-exact constants (the SI-2019
  defining set); measured or fitted physical constants are authored
  library/data-layer content, derived-exact constants
  (`F = e·N_A`) are equations, never numbers.  Seed migrations
  must never resurrect superseded semantics.  (§17)  Amended
  2026-12-15 with the universal-theory-kernel exception: the foundation
  additionally homes the configuration-space kernel — the quantities
  of the fundamental relation and their Legendre-lattice definitions
  (§29) — as curated records migrated from the library, plus the
  seeded relational facts over them (R-ONT-8).  The exception covers
  universal structure only: material-specific content (material
  properties such as `Cp`, fitted constants, empirical closures,
  rate-determination forms) is never foundation content, regardless of
  which variable it computes.  (§29)  Amended 2026-12-18: the
  foundation, once established, is **never mutated — it grows by
  extension and addition only**; and admittance obeys a two-leg
  test — (a) *architecture-pinned*: the machinery cannot operate
  without it (vocabulary, indices, the configuration-space kernel),
  or (b) *modeller-choice-free*: no modeller of the domain could
  coherently choose otherwise (settled physics, definitional
  structure).  Anything failing both legs is application content.
  (§17, §19)
- **R-ONT-5** Roles are declared in the ontology (grouping supertypes,
  `requiresMechanism`, `targetEntityType`), never derived from scale
  signatures or hardcoded per-gesture exceptions.  (§14, §16)
- **R-ONT-6** Equations stored in the ontology graph reference only
  foundation-resolvable operands — the foundation pins nothing and everything
  pins it, so an upward reference dangles in every artefact that
  pins only the ontology.  Empirical forms (fitted or idealized
  inverses like the constant-Cp caloric `T = H/Cp`) are closure
  content (R-DATA-12), never foundation content — no matter which
  variable they compute.  Equation alternatives nest inside the
  variable record in the variable's home graph, so the invariant
  is graph-level and the equation's own IRI namespace is
  irrelevant.  (§22 — ruled 2026-12-11, the E_T_cap migration;
  regression `test_ontology_floor_equations_are_self_contained`)
- **R-ONT-7** State classification is ontology-seeded vocabulary:
  primary/secondary (inventory-content state vs box-determined state)
  are children of `function:state` — a variable classified
  `primary-state` is discoverable as a state transitively.  The
  primary criterion is the inventory character — what the system
  *contains* — never a conservation gate: species amount holds its
  special role with the configuration space's geometry (reaction
  sources cost nothing), entropy as transportable content with
  production; production or consumption shows in the balance
  structure, not in the classification.  (§27 refined 2026-12-15)
  Fundamental/derived is never authored: it is structural (graph
  leaves / equation presence), computed not classified.  Machinery
  and editors consume the classification, never hard-code variable
  roles; consumers match term IRIs, never labels.  (§24/§27 — merged
  tree ruled 2026-12-14 evening, reversing the same-day orthogonal
  state-role axis whose premise evaporated with the structural
  reading of fundamental; regressions
  `test_seed_state_classification_merge`,
  `test_migrate_state_classification_picks`)
- **R-ONT-8** The configuration-space structure is seeded foundation
  content: the conjugate pairs (`T↔S`, `p↔V`, per-species `μ↔n` —
  `promo:conjugateTo` asserted both directions, RDFS having no
  inverse) and each potential's natural coordinates
  (`promo:naturalCoordinate`: `U:(S,V,n)`, `H:(S,p,n)`, `A:(T,V,n)`,
  `G:(T,p,n)`) are machine-seeded facts over the kernel variables,
  re-seeded after deletion, conditioned on the referents' presence
  (a store without the kernel carries no dangling claims).
  Membership in a pair or a chart is derivable from these facts —
  never a type or classification claim, no marker classes.  Facts
  that are representation-relative — which chart a model integrates
  in, whether `p` is dynamic or algebraically/environmentally
  determined in a given process model — are never authored anywhere.
  Application content computing kernel variables (material-property
  closures, integrator forms over rates) stays in the library
  anchored to the kernel IRIs (R-DATA-24), never in the foundation.
  (§29 — ruled 2026-12-15; regressions
  `test_migrate_config_space_kernel`,
  `test_seed_configuration_space`,
  `test_ontology_floor_equations_are_self_contained`)
- **R-ONT-9** Composite terms are generated, never enumerated:
  primitive IRIs live in their own domains, and a composite term's
  IRI is deterministically derived from its canonical role tuple —
  the ontology stores primitives plus composites actually used,
  never the product space (the QUDT pre-enumerated-composite
  pattern is rejected).  Decomposition triples (roles → primitive
  IRIs) are authoritative; IRI text is never parsed for meaning.
  Preference order: primitive alone when context supplies the rest,
  facet annotation at the use site for local composites, a
  deterministic composite resource only for durable cross-artefact
  identity.  Genuinely non-compositional terms are minted
  atomically in ProMo when no public IRI exists, linked as
  annotation when an external term is later discovered — never
  destructively merged.  Composition must not collapse genuine
  intra-domain distinctions (thermodynamic vs Celsius temperature,
  temperature vs temperature difference).  (§31 — ruled
  2026-12-29; machinery pending: minting scheme, role vocabulary,
  constructor validation)

## EQ — equations

- **R-EQ-1** Equations are purely symbolic — no numeric literals in
  `promo:rhs` or expression trees.  Digits are legal only in
  value-cell literals and constant records; the pre-bound
  `promo:value` channel on library variables is evicted — values
  enter only through the data layer at instantiation.  (§2, §23 —
  audit per design-review §2)
- **R-EQ-2** Computed values are `initialise`-class
  equations — relations holding only at time zero.  Initial
  conditions are data, never equations (R-DATA-25).
  Expression-valued cells are rejected (user-ruled 2026-10-28)
  — do not re-propose.  (§2, §27)
- **R-EQ-3** A recorded equation must be a true relation.  State
  accumulation is `x := Integral(dx :: t in [to, t])` — bare running
  integral, slot-is-total, initial content via IC pins, never an
  additive datum inside the equation.  (§2 corollaries;
  `test_builder` IC/alias tests)
- **R-EQ-4** Write-path checkability: a new or edited `rhs` that fails
  check rejects the whole save (422, no mutation); an unchanged `rhs`
  is carried and can never fail the save.  (§15 — equation service
  tests)
- **R-EQ-5** `(domain, label)` is unique per resolution scope;
  variable writes 409 on collision.  Pin-imported duplicates surface
  in the report's `collisions` — detection, not a gate.  (§15)
- **R-EQ-6** A foreign-referenced variable keeps its units and index
  structures; only `via="rhs"/"incidence"` uses in *other* equations
  lock.  (§7 — write path 409s)
- **R-EQ-7** `a * b` is the index-preserving product (elementwise over
  shared indices, ordered union otherwise); contractions are always
  explicit and name the eliminated index:
  `reduceSum(body, K)`/`Product(body, K)`.  `.` is retired.  (§8)
- **R-EQ-8** A bare incidence factor's node axis is never a
  contraction index in linear position (`effort * F` forms are
  rejected); the through-drop spelling is `reduceSum(σ * effort, X)`.
  Nonlinear selectors (the upwind `half·(F − d·|F|)` pattern) are
  exempt.  Detection keys on `index_source`, never on `F_*` names.
  (§8 — checker tests)
- **R-EQ-9** Index conformity is by IRI *set* (ordered union;
  `permute` normalizes order); differing sets bind positionally
  (flat).  Element-wise `+`/`-` conform by set, result order follows
  the left operand.  (§8)
- **R-EQ-10** A contraction extracting a physical quantity gets its
  own named variable; a basis-vector projection or algebraic fragment
  stays inline.  (§18)
- **R-EQ-11** Equation records key on durable IRI.  Scripts must never
  match records by `internal_id` — the server mints numeric ids that
  diverge from display names.  For replace semantics, scripts echo the
  server-minted id from a prior response; an echoed id that matches a
  stored one keys the replace, anything else mints fresh.  (principles
  open gaps — charge-5 rulings, scripting-trap lesson; amended
  2026-12-24)
- **R-EQ-12** `ParDiff` evaluation is a codegen-time act: the surface
  is inlined from the defining equations in scope, differentiated by
  the scalar-symbol chain rule with Kronecker collapse (δ collapses
  shared-index reductions; indirect normaliser paths stay summed),
  and rendered through the canonical path — never a runtime stub.
  A surface variable with no defining equation in scope passes
  through as opaque notation.  Non-differentiable constructs refuse
  honestly; they never guess.  (§19 — `differentiate`/`evaluate`
  tests)
- **R-EQ-13** `NumericConstant`/`Number` nodes exist only in
  machinery-derived trees; the parser never produces them, so
  authored content stays purely symbolic (R-EQ-1 is unaffected).
  (§19)
- **R-EQ-14** An index-free operand in `+`/`−` broadcasts over the
  other operand's axes; units must still match.  Non-scalar index
  mismatch stays rejected.  (§19 — checker)
- **R-EQ-15** Repeated element spaces in one object are indexed by
  *copies*: distinct index IRIs (`S`, `S'`, `S''`, …) declared over
  the same element set and linked by the ontology same-element-space
  predicate — ontology data, not code.  Positional axis tags
  (`C@1`-style) are rejected.  (§8)
- **R-EQ-16** `view(x, I, I')` re-expresses a variable on a
  same-element-space copy — a linear pass-through, the only
  axis-moving construct.  There is no outer-product operator;
  contraction pairing stays by exact IRI.  (§8)
- **R-EQ-17** Kronecker deltas carry axis-copy identity; collapse
  binds the delta side matching the reduction's axis.  (§19 — lands
  with the first consumer: mixture EOS or Legendre Hessian)
- **R-EQ-18** `piecewise(cond, below, above)` is the only
  conditional expression construct — binary, sign-keyed on the
  scalar expression `cond` (no comparison operators, no boolean
  type domain).  Branches conform in units and index structure and
  must be mathematically evaluable over the whole domain — validity
  is empirical, not mathematical.  The construct spells
  regime-indexed empirical closures only; it is never the spelling
  of a mechanism switch.  Piecewise content feeding
  conserved-quantity inventory relations must be continuous at its
  branch boundaries — the zero-jump check is a mandatory curation
  diagnostic.  The obligation is equation-level (ruled 2026-12-30):
  an equation marked
  `promo:continuityRequirement → contreq_zero_jump` must satisfy
  it; the instance set is ontology-seeded.  The diagnostic reads
  the canonical `rhsExpression` trees, locates each condition's
  root (affine conditions only — general root locating is solver
  machinery), evaluates both branches there, and reports
  marked+jump as error, unmarked+jump as advisory, unresolvable
  values as unresolved findings — never a write-path gate.  (§25,
  BL §62)
- **R-EQ-19** `piecewise` differentiates branch-wise —
  `∂piecewise(cond,a,b)/∂x = piecewise(cond, ∂a/∂x, ∂b/∂x)` — the
  breakpoint jump contributes no term, documented semantics.
  Codegen evaluates eagerly: both branches fully, then elementwise
  sign-mask selection; masked evaluation is a deferred refinement
  that changes no semantics.  (§25, BL §62)
- **R-EQ-20** Equation direction is never authored: an equation
  record is a direction-neutral residual; causality is a
  consumption decision of each context (runtime forward pass,
  time-zero determination).  Inverse spellings of invertible
  relations are forbidden content — inversion is a numerical act
  over the one authored form.  `SolveRoot`/`Root(...)` is retired:
  implicitness is a matching outcome, never an authored directive.
  (§27)
- **R-EQ-21** The state is the result of the time integral — never
  the differentiated quantity.  The time derivative is the
  accumulation term, distinct from flow and conversion; per token
  and mechanism, `accumulation(token, mechanism)` is the sum of
  the flows across the system boundary for that mechanism, and the
  per-token differential balance reads total accumulation equals
  the sum of the mechanism-resolved accumulations plus conversion —
  the mechanism decomposition is authored content, never flattened.
  Declaring a rate as the state inverts the physics and is
  forbidden content.  Only the bare running time integral
  `Integral(dx :: t in [to, t])` binds an initial condition —
  horizon forms (`[to, te]`) are quadrature and integrals over any
  other coordinate, including the caloric T-integral, are
  direction-neutral content.  Codegen must emit the named
  accumulation rate as the state derivative — never the integral
  expression — in every target dialect.  (§27 — `test_closure`
  inversion fixtures; `test_builder`:
  `test_ic_targets_integral_binds_lhs`,
  `test_ic_targets_caloric_integral_binds_nothing`,
  `test_ic_targets_horizon_integral_binds_nothing`;
  `test_inventory_states` — slot emission in all dialects,
  boundary recognition, committed species slot and assignments)

- **R-EQ-22** InternalIDs are generated in exactly one place — the
  store counter (`next_internal_id`).  Write paths never honour a
  client-supplied `internal_id`: an existing record keeps its stored
  id (preserve), a new one mints fresh or derives the id from its
  durable IRI fragment where the keyed migration enforces
  fragment == id (variables — derivation, not generation).  Equation
  ids are numeric-only (`E_<digits>`) because the printed document
  hyperlinks by number; variable/index ids may additionally be
  deterministic seed frags minted by the floor machinery.  Ids are
  unique dataset-wide — they double as IRI fragments, expression
  surface symbols and codegen `par[...]` keys — so a create whose
  fragment collides with another subject's id is a 409, and the
  consistency report audits conformance passively.  Species/modeller
  records are exempt: their internalID is the IRI fragment by design.
  The load migration rewrites legacy non-conforming equation ids and
  logs loudly — a firing rewrite is a defect signal, not routine
  healing.  Numbers are monotonic across deletion and restart: the
  mint floors at a persisted high-water mark (`promo:idHighWater` on
  the ontology graph), because an equation number once printed in a
  document must never rebind to a different equation.  (ruled
  2026-12-24 — `test_internal_ids`)

## TOK — token model

- **R-TOK-1** Three layers, no more: `sharedToken` = what may flow
  between domains; `promo:token` on mechanism groupings = family
  moved; `promo:drives` on leaves = driving effort; `carriesToken` on
  variables = connection licensing.  **Arcs declare no token.**  (§3)
- **R-TOK-2** Neutrality: extensives, rates/flows, and efforts carry
  tokens; frames, coefficients, constants, geometry, incidence factors
  (`F_*`), and direction flags stay token-free.  (§4 —
  `test_graph_store` neutrality assertions)
- **R-TOK-3** Token declarations license connectivity only.  They
  carry no algebraic exponent semantics; equation checking uses units
  and indices.  Legacy `tokenVector` metadata is inert.  (§3, §4)
- **R-TOK-4** Additive token declarations (superset additions) are
  exempt from the structural lock; altering or removing `carriesToken`
  on an equation-referenced variable 409s.  (§7)
- **R-TOK-5** Effort pairing is derived at connect time from
  `promo:drives` comparability — never stored on the arc.  Missing
  effort reports `effort-unavailable`.  (§3)
- **R-TOK-6** Export is classification-driven: a `function:flow` var
  is peer-readable without `portVariable`; a declared flow port that
  binds nothing is *absent* (no emitted term), while an unconnected
  non-flow demand is `unbound-port`.  (§3 — BL §43/§44 amendments)
- **R-TOK-7** Mass granularity is a per-model choice: species grain is
  the basic one; all-species-tracked *plus* total mass is a redundant
  balance; partial species + total is a valid closure.  (§5)

## MOD — model structure

- **R-MOD-1** Every token movement between two capacities is
  mediated by exactly one mechanism per token — transport or
  conversion — including movements to and from the environment.
  (§14, §21 — `requiresMechanism` licensing)
- **R-MOD-2** Arcs bind only leaf entities; the composite tree is an
  overlaid view, never a parallel node layer.  At artefact scope an
  open arc end is a declared port (the interface), never an
  incomplete arc.  (§13)
- **R-MOD-3** Time-scale regime is per-assignment via sibling entity
  types (`etype_lumped_qss`), never a runtime flag — emitted state
  count differs, so the binding is modelling-time.  (§14)
- **R-MOD-4** Manipulation acts on transport systems only, never
  directly on capacities; observation may read state, secondary state,
  or flow; control signals are unidirectional, normalised,
  dimensionless.  (§16)
- **R-MOD-5** Surfaces are volumes (`point` kinetic wall or `lumped`
  thin film); a phase interface is two plate capacities flanking a
  conversion locus.  `environment` is the generic source/sink for
  all token forms and never hosts reactions.  (§17, §21)
- **R-MOD-6a** Species distribution is computed by the fixpoint engine
  — never hand-declared in model artefacts.  Transport arcs are the
  only presence-propagation channel; conversion arcs never propagate.
  ν is a parameter-class variable indexed `[S,K]`, valued at
  instantiation.  (§9 — audit: no hand-declared S/K membership)
- **R-MOD-6b** Conversion hosting is presence-derived and
  direction-free: either complete reaction side activates; interface
  visibility is read-only — a heterogeneous locus reads adjacent
  inventories but never writes back; appearing-species writes are
  side-aware.  (§9 — BL §61)
- **R-MOD-6c** Presence is structural possibility, never an amount.
  Initial loading is amount-layer data: time-zero injection or
  initial-condition content are alternative representations of one
  inventory — never additive; nonzero initial material presupposes
  presence.  (§9 — BL §61)

*(R-MOD-6 split into 6a/6b/6c 2026-12-07 — one rule per clause group,
independently citable.)*
- **R-MOD-7** Composition stays two-tier: occurrence = tree node
  (label, layout, boundary wiring); definition in-doc or
  artefact-graph.  Referenced artefacts render read-only with strict
  declared-port boundary; copy/dissolve is private editable reuse.
  (§12)
- **R-MOD-8** Mathematical physics is the foundation in every
  discipline: contact geometry — `U(S, V, n, Z, …)` in natural
  variables, the coordinate set entity-dependent — for
  thermodynamics, Hamiltonian/Lagrangian structure for mechanics.
  Material properties are formulated from the energy surface through
  Legendre transformation and differentiation.  `V` and `n` are
  never transformed away (the mass–space connection); no ensemble
  switching.  Empirical equations of state are application-injected
  content, never part of the generic framework.  (§19, §21)
- **R-MOD-9** Only kinetic datums (bulk `v`, diffusivity,
  relaxation, carrier density) are primitive; everything else is a
  recorded derivation.  Chemical potentials are concentration-
  dependent by construction (`mu := mu0 + R·T·ln(chi)`);
  constant-mu shortcuts are ruled out.  (§19)
- **R-MOD-10** States are drawn only from the conserved-quantity
  inventory: **species amount** as per-species molar inventories
  `n` (mass derived `Σ nᵢMᵢ` — never state), **charge** `Z` (the
  symbol; `q` and `qel` are retired), **total energy** `U`, and
  **linear / rotational momentum** (unused so far, but the
  architecture must not structurally exclude them).  Intensities,
  densities and fractions are derived quantities, never states.
  (§19 — entity-foundation 2026-12-04, confirmed 2026-12-05;
  molar ruling 2026-12-05)
- **R-MOD-11** Time derivatives of states are never themselves
  states — they are the left-hand sides of balance equations,
  determined by the equation system.  A rate is a property of the
  process, never part of the inventory.  (§19 — same provenance;
  the inversion this corrects was `dndt`/`dqeldt` as integrator
  states, purged 2026-12-05)
- **R-MOD-12** Conversion is the third mechanism class beside
  storage and transport, ontology-declared.  Heterogeneous
  conversion at interfaces — charge crosses only embedded in
  reaction stoichiometry, affinity-driven; homogeneous conversion
  within volumes where the species scheme declares the reaction.
  Conversion is never licensed as a generic anywhere-link the way
  transport is.  (§21)
- **R-MOD-13** Mechanism scope is per token: storage-freedom
  applies to the transported tokens only.  A charge-transporting
  leg is algebraic in charge — uniform current — and may be
  dynamic in energy; emission is DAE throughout.  (§21)
- **R-MOD-14** Dynamic charge states live only on interface
  plates; bulk volumes carry no charge coordinate — their charge
  balance is algebraic (incident currents sum to zero).
  Double-layer electrostatic energy enters as a constant-C term
  split symmetrically into the two plate surfaces; `Δφ` derives
  as the conjugate difference, never imposed.  (§21)
- **R-MOD-15** No authored dissipation or heat-generation terms.
  The contact energy flux is total — carrier work flux plus
  conducted heat — and conversion/transport dissipation emerges
  from incidence arithmetic over those fluxes.  Losses are fluxes
  on explicit arcs with their own closures, never sink patches
  inside balances.  (§22)

## ART — artefacts & persistence

- **R-ART-1** Everything is a named graph in one `rdflib.Dataset`;
  pins (`usesOntology`/`usesLibrary`/`usesSpecies`/`usesAssignment`/
  `usesModel`/`usesDataSource`/`usesClosure`/`usesData`) form a
  dependency DAG;
  resolution is self-first then pins breadth-first.  (§6 — audit:
  slash-free IRIs, acyclic pins)
- **R-ART-2** `data/*.trig` is serialized persistence — mutations go
  through APIs only, never hand-edits.  (§7)
- **R-ART-3** Writes require `?graph=` (`editable_param`) and land in
  the editable graph only; reads resolve leniently across the
  artefact's scope.  (§6)
- **R-ART-4** Frozen (`promo:frozen`) resources are proven — unfreeze
  before editing.  (§7)
- **R-ART-5** In-memory store: un-saved mutations die on reload.
  Order is always: store mutations → save → backend edits / restarts.
  (AGENTS.md hard rule)

## INS — instantiation & codegen

- **R-INS-1** The use site is the unit of instantiation: each
  (occurrence, entity type) pair instantiates independently — nodes,
  arcs, var instances, schedule nodes, plan blocks, emitted names all
  carry occurrence ownership.  (BL §22 — Option A)
- **R-INS-2** The assignment sequence is the entity's computation
  plan: a sequence lhs is *computed* there; the class-level
  `BOUND_KINDS` fallback only classifies what the sequence does not
  define.  (principles open gaps — charge-5 rulings;
  `test_builder` builder tests)
- **R-INS-3** Every bound peer contributes its producer scheduling
  edge — ports may bind different peers per contact; collapsing to one
  edge mis-schedules consumers.  (principles open gaps — charge-5
  rulings; scheduler tests)
- **R-INS-4** Instantiation is numeric-only: literal numbers in value
  cells (selectors `*`/sub-index per `value-fill` contract); anything
  computed is an equation (R-EQ-2).  (§2)
- **R-INS-5** The suite emits; the user runs.  No server-side
  simulation execution beyond the `POST /initial` t=0 verification;
  exports are self-contained bundles per target.  (§11)
- **R-INS-6** Structural over/underdetermination is *computed* at
  plan time and *surfaced* in the `/model` report — one assembly path
  (`_assemble_instantiation`) shared with `/code` and `/initial`.
  Diagnostics only; structure is never auto-rewritten.  (ruled
  2026-12-03 — `test_model_endpoint_surfaces_structural_diagnostics`)
- **R-INS-7** Donated variables are declared `outputs`; ports are
  declared demand.  Undeclared structure is invisible to peers and
  closure — declarations are the contract.  (§21)
- **R-INS-8** Port gathers are axis-takes along the peer's bound axis,
  not flat picks; identity pairing wins at ports, ambiguity is only
  among token-comparable substitutes.  (BL §41 lumped-balance
  rulings — gather tests)
- **R-INS-9** Time-zero determination is one simultaneous solve:
  runtime equations participate as residuals, direct pins land on
  primary states, measurement pins land on secondary-state
  variables — the inverse-box determination emerges from the same
  system, never a separate computation path.  Pin channels cover
  secondary-state variables exactly like primary states.  (§27 —
  secondary pin channel pending)
- **R-INS-10** Initial-condition sufficiency is structural, never
  numerical-after-the-fact: bipartite matching and DM
  decomposition over the time-zero incidence report which states
  lack a condition and which measurements conflict, before
  anything is solved.  Diagnostics only — structure is never
  auto-rewritten.  (§27 — machinery pending)
- **R-INS-11** The solver architecture is nested: inverse boxes are
  solved numerically inside the forward integration loop,
  warm-started and machine-precision tight; the integrator state
  vector carries primary states only.  Reduced Jacobians are exact
  via the implicit function theorem, applied through sparse
  solves, never formed densely.  Inverse-box boundaries are
  matching/SCC fallout over the var/expr incidence, never authored
  content.  Monolithic DAE integration is a permanent backend
  option, invisible to content.  (§28 — machinery pending)
- **R-INS-12** The closure-level inverse box is degenerate
  resolution in the flat assignment sequence — no box nodes, no
  authored direction.  Slot relations are bare running time
  integrals, `Integral(dx :: t in [to, t])` — recognised
  structurally, forward-only, claiming the state unconditionally;
  horizon forms and integrals over any other coordinate are
  direction-neutral or quadrature content.  States are strictly
  integrator-owned: no algebraic equation ever claims a state lhs
  causally.  A direction-neutral equation whose lhs is otherwise
  determined inversion-resolves exactly one open incidence — the
  fixpoint resolution is shared by re-close, ordering and
  evaluation.  Equations that can neither claim nor invert are
  reported as overconstraints (every incidence pinned) or implicit
  blocks (two or more open).  (§27 — `test_closure`:
  `test_inversion_resolves_single_open_incidence`,
  `test_inversion_resolution_is_order_independent`,
  `test_overconstraint_zero_open_incidence_is_a_conflict`,
  `test_implicit_block_two_open_incidences_is_beyond_degenerate`,
  `test_algebraic_equation_cannot_claim_a_state`,
  `test_output_demand_does_not_auto_pin_inversion`,
  `test_duplicate_slot_never_inversion_resolves`,
  `test_reclose_keeps_inversion_resolving_duplicate`,
  `test_reclose_prunes_true_duplicate_loser`)
- **R-INS-13** A declared state roots its slot's chain even when no
  algebra reads the state back — the declaration is itself the
  demand, since the integrator carries the state only when the slot
  executes.  The inversion reads its pinned lhs, so reachability
  traverses that edge into the chain producing the state.
  (§27 — `test_closure`:
  `test_declared_state_roots_its_slot_without_consumers`,
  `test_inversion_lhs_read_roots_state_chain_in_cone`)
- **R-INS-14** A stated behaviour assignment carries no base
  equation: declared states root their slots and declared outputs
  root their definers — the cone is demand-driven recursion to the
  endpoints.  The integrator input is structurally derived, never
  authored: per state, the unique definer of the rate its running
  time-integral slot integrates.  Picking a differential balance as
  base injects the rate as integrator-owned state — the
  rates-as-states defect (R-EQ-21) entering through the wiring
  gesture.  (§30 — `test_closure`:
  `test_stated_selection_closes_without_base`)
- **R-INS-15** A ``flow``-typed variable is an input by default:
  transport tokens are determined by the neighbouring event-dynamic
  transport systems, so merely consuming one never auto-pulls its
  definer — the modeller marks it a port, or explicitly picks the
  definer when a conversion genuinely lives inside the entity.  An
  explicit demand (output/state mark) overrides the default, so a
  transport entity still auto-closes its output flow.  (ruled in
  dialogue 2026-12-16 — `test_closure`:
  `test_boundary_var_definer_not_pulled`)
- **R-INS-16** The network coupling is symmetric: flows are inputs,
  efforts are outputs.  For every port-declared flow the tool derives
  the effort demand structurally — walking the flow's definers
  transitively (through other flows) and collecting every non-flow,
  non-parameter incidence — and presents it as a *coupling
  requirements* advisory, never as sequence content.  Marking an
  advised effort as output makes the demand pull its computing chain.
  States and outputs are compatible marks: a state IS an effort the
  neighbours may demand.  (ruled in dialogue 2026-12-17 —
  `test_closure`: `test_coupling_requirements_walk`)

## DATA — external data import

- **R-DATA-1** Import is an authoring-time act: adapters fetch and
  *materialise* artefact content (species data, EOS equation
  records, coefficient constants).  Nothing fetches at codegen or
  execution time; databases are never runtime dependencies.  (§20)
- **R-DATA-2** Imported data is ordinary ProMo content — frozen,
  versioned, pinned.  A database update means importing a new
  artefact version, never mutating in place.  (§20)
- **R-DATA-3** Imported records carry provenance — source, retrieval
  date, upstream version/citation, license — via the ontology's
  provenance vocabulary.  (§20)
- **R-DATA-4** Unit transformation happens at the import boundary,
  never in models or equations — ProMo content is standard-units
  only.  (§20)
- **R-DATA-5** Artefacts pin (`promo:usesDataSource`) every data
  source their provenance links reference — data sources join the
  pin discipline like ontologies and species schemes.  (ruled
  2026-12-03, docs/provenance-proposal.md)
- **R-DATA-6** Provenance value sets (`promo:fitQuality`,
  `promo:extractionFidelity`, `promo:sourceType`) are ontology-seeded
  instances, extensible only through ontology edits — they are
  cross-artefact query axes, never ad hoc data-graph instances.
  (ruled 2026-12-03)
- **R-DATA-7** `promo:SourceLocation` carries a `promo:locator`
  string; no Table/Figure subclasses.  Granularity comes from
  minting more locations, not type structure.  (ruled 2026-12-03)
- **R-DATA-8** `promo:provenance` applies uniformly to variables,
  equations, networks and value cells; `promo:DataSource` covers
  experimental records as well as literature.  (ruled 2026-12-03)
- **R-DATA-9** Species key on external registry identifiers: two
  flat literal predicates `promo:casNumber` / `promo:inChI` on
  `promo:Component`; data artefacts join species schemes on the
  same key.  Mixtures key on (canonical component set, state of
  aggregation), derivable from species-scheme content — never
  hand-synchronised, never stored.  Component identity is the
  fallback chain CAS → InChI → ProMo IRI; canonical ordering is
  lexicographic over identity keys.  State of aggregation is
  *declared* on allocations (`promo:aggregationState`), never
  derived — aqueous is a data-organisation fact, not a consequence
  of water presence.  Aggregation states are ontology-seeded
  instances in a `promo:parent` hierarchy (the R-DATA-6 pattern);
  the key carries the declared node **exactly** — the hierarchy
  serves refinement and selection, never subsumption in joins.
  (§23 — ruled 2026-12-05; key semantics refined 2026-12-10,
  `backend/species/keys.py`, `test_keys`)
- **R-DATA-10** Exact-by-definition constants (the SI-2019 exact
  set and exact-derived `F`/`R`) live in the ontology citing the
  defining authority.  Anything measured — however precisely,
  molar masses included — is data.  (§23 — same provenance)
- **R-DATA-11** Instantiation values are reference + snapshot: a
  cell resolved from the data layer carries value, source
  reference, and resolved-version; the model artefact never
  carries *data* values.  Un-referenced `promo:ValueCell`s are the
  legal **fill-in channel** (ruled 2026-12-30) — hand-curated
  instantiation content: operating conditions, boundary pins,
  initial loadings — which has no species subject and therefore
  no data-artefact home under R-DATA-20.  Stale-reference
  diagnostics are mandatory and advisory — flag, never silently
  update; corrections propagate only through explicit re-resolve.
  Resolution is an explicit gesture
  (`POST /api/instantiate/values/resolve`) and joins the R-DATA-5
  enforcement shape: the receiving artefact must pin the source
  data artefact in `usesData` — the line pin satisfies resolution
  from any of its frozen versions — never silently auto-stamped.
  `usesData` is a resource pin, never a resolution pin: data
  values enter instantiation cells only through this copy
  gesture, never through scope.  Direct curation coexists with
  provenance by value: a value-table rewrite that restates a
  cell's value unchanged preserves its reference and version
  stamps; a changed value drops them — hand-curation is the
  deliberate end of the resolution record, never a side effect
  of an unrelated save.  (§23 — same provenance;
  enforcement ruled 2026-12-10; curation coexistence ruled
  2026-12-10)
- **R-DATA-12** Empirical closures live in separate pinned var/expr
  artefact lines per family — contradicting content never shares
  one flat namespace.  Closure equations stay symbolic (R-EQ-1
  intact); fitted coefficients are data even when species-
  independent.  Applicability domains are metadata with advisory
  diagnostics, never hard enforcement; the taxonomy is shallow and
  ontology-extensible (the R-DATA-6 pattern).  (§23 — same
  provenance)
- **R-DATA-13** Computed data is ordinary modelling: a meta-model
  is a model of a specimen in the ordinary editors — no topology-
  free composition mode.  Outputs curate into the data layer with
  provenance; estimation methods contribute provenance types,
  never new structure.  (§23 — same provenance)
- **R-DATA-14** Fitting is the inverse problem and stays separate;
  the forward architecture must not bend to accommodate it.  (§23 —
  same provenance)
- **R-DATA-15** Empirical closures split by epistemic class:
  symbolic-regime closures are spelled `piecewise` in closure
  var/expr lines; numeric tables are opaque-surface variables whose
  interpolation is binding machinery, never expression content.  The
  parser is never extended for data interpolation — a table is
  numbers, and numbers never enter the expression language.  The
  binding is materialization (ruled 2026-12-30): the bind gesture
  copies grid+values+method from the data artefact's
  `promo:TableSurface` onto the closure variable's surface, with
  `promo:valueReference`/`promo:resolvedVersion` stamps — the
  R-DATA-11 reference+snapshot discipline lifted from cells to
  surfaces; drift flags staleness, never silently updates.  The
  axis signature is closure-side: source axes name in-artefact
  quantities, so the bind request supplies the ordered argument
  variables.  (§26 — ruled 2026-12-08, binding 2026-12-30)
- **R-DATA-16** Interpolation methods are ontology-seeded instances
  (the R-DATA-6 pattern) carrying declared differentiability order
  and derivative semantics; the method choice is per-table curation
  metadata — case-dependent by design.  (§26 — same provenance)
- **R-DATA-17** Closure artefact lines are pinned via
  `promo:usesClosure`; the behaviour linker draws closure candidates
  only from pinned closure lines.  (§26 — same provenance)
- **R-DATA-18** Deployed closures are curated smooth — continuous
  transitions spelled in ordinary algebra (sigmoid-family blends),
  with the sharp `piecewise` transcription as their provenance
  parent; blend location/width parameters are data.  (§26 — ruled
  2026-12-08)
- **R-DATA-19** No empirical closure may impose event-detection
  requirements on the runtime — smoothness of emitted residuals is a
  curation obligation; event machinery is reserved for physical
  mechanism switching.  (§26 — same provenance)
- **R-DATA-20** Data artefacts are strictly single-subject: the
  species/mixture key (R-DATA-9) is stamped once as
  `promo:subjectKey` on the artefact's graph IRI — compendium
  sources split per subject at import.  Inside, values hang off
  local `promo:DataQuantity` records in the artefact's own IRI
  space — never references to var/expr variables; the match to
  model variables is the curator's selection act at resolve time,
  not an identity claim.  Scalars and coordinate-keyed tables
  reuse the value-cell machinery verbatim; tabulated measurements
  reuse the TableSurface shape (R-DATA-15/16).  Records carry
  `promo:unitVector` — the same 8-exponent convention as variables
  — as verification metadata: when both the record and the target
  variable declare it, the resolve gesture refuses a positive
  dimension mismatch; undeclared on either side is unverifiable,
  never dimensionless.  (§23 — ruled 2026-12-10)
  Amended 2026-12-11: the single-subject discipline applies to
  species- or mixture-subject artefacts.  Species-independent
  artefacts — empirical-model coefficient sets (R-DATA-23),
  environment constants — carry no `subjectKey` at all: absence
  IS the species-independence declaration, never a missing-
  curation default, and joins treat absence as exactly-matchable
  by no species key.
  Amended 2026-12-22 with subject classes: the class types the
  *subject*, never the quantities.  Three exhaustive cases —
  (a) species/mixture subjects, registry-keyed per R-DATA-9, for
  intrinsic material data that transfers to any system built
  with the same chemistry; (b) system/device subjects, keyed by
  a designator literal (e.g. `duracell-aa-podlaha1994`,
  exact-match, no derivation machinery) — the artefact IS a
  system characterisation and legitimately carries geometry and
  the as-characterised effective properties (i0ref, alpha, kx)
  together, because those numbers belong to the manufactured
  artefact as a coherent set; (c) subject-free artefacts as
  ruled 2026-12-11.  Placement test: does the number transfer
  to a different cell built with the same chemistry?  yes
  intrinsically → species-keyed; only by re-characterisation →
  system artefact.  Geometry-vs-property is record-level
  browsing metadata if ever needed, never an artefact-scoping
  axis.
- **R-DATA-21** `promo:feedsVariable` on a quantity record is an
  optional, multi-valued matching hint naming the library/ontology
  variable(s) the record can feed — a reference, never an identity
  claim; values stay local.  Pin-required per the R-DATA-5
  precedent: every reference must resolve to a `promo:Variable`
  visible in the artefact's resolution scope — remediation is
  pinning the owning line, never weakening the discipline.  (§23 —
  ruled 2026-12-10)
- **R-DATA-22** Fill assistance matches by transparent evidence,
  never weighted scores, and writes only through explicit gesture.
  Candidate matching carries evidence vectors — species
  exact/unverified/na (R-DATA-9 `subjectKey` joins), dimension
  compatible/unverified, the `feedsVariable` hint, frozen-version
  preference — ranked lexicographically; labels are display-only,
  never evidence.  Hard structural filters exclude before evidence
  applies: positive dimension mismatch (the resolve gesture's own
  refusal), species-mismatched or mixture-scoped records on
  single-component cells, non-scalar source records, and
  multi-position target keys.  The auto-fill tier is deliberately
  conservative: after exact-species filtering and hint filtering,
  exactly one surviving proposal with *declared* dimension
  compatibility is obvious — unverifiable metadata is never
  agreement.  Fill-obvious is an explicit user gesture adopting
  through the resolve path — reference + snapshot, pin- and
  dimension-validated identically — and touches empty cells only:
  a cell already carrying a value is curation, skipped and
  reported, never overwritten.  Candidates read each pinned data
  line at its latest frozen version, else the live draft — draft
  drift is authoring, and authors need fresh curation matchable.
  (§23 — ruled 2026-12-10)
- **R-DATA-23** A data artefact holding fitted coefficients stamps
  `promo:coefficientsFor` on its graph IRI naming the closure
  artefact its records are the fitted coefficient set of — the
  semantic backlink of the empirical-model binding.  Fitted
  coefficients belong to exactly one empirical model form, never
  to the physical property, never shared across closure families:
  refitting against a different form is a different artefact.
  The stamp is single-valued (replace semantics) and must name an
  existing artefact line in the store.  Distinct from the
  `usesClosure` pin: the pin is scope plumbing (it makes closure
  variables visible for `feedsVariable` validation), the
  declaration is meaning — what the data artefact IS.  Absent on
  subject-free artefacts that are not coefficient sets.
  (§23 — ruled 2026-12-11)
- **R-DATA-24** A symbolic closure line contributes its form
  equations as *alternatives on the canonical variables they
  compute* — never as equations on closure-local copies of those
  quantities.  The equation triples are hosted in the closure
  graph, anchored sparse to the canonical variable IRI: the anchor
  carries only the type marker and the `hasEquation` link; all
  variable metadata (label, units, classifications, index
  structures) lives exclusively in the variable's home graph, and
  the home copy wins the scope merge regardless of load order.
  Authoring goes through the foreign-alternative write path
  (`POST /api/equation/alternatives`), which validates pin
  visibility and rhs checkability in the closure's own scope and
  refuses home-graph targets — the normal variable write path
  routes home by IRI and can never author foreign content.
  Amended 2026-12-17 with ownership partitioning: the scoped
  merge echoes foreign alternatives into the variable's equation
  list, so the normal write path must partition by ownership —
  an unchanged foreign echo is dropped silently (the foreign
  anchor alone owns the `hasEquation` link), and edited foreign
  content rejects the whole save 422 pointing at the
  alternatives endpoint.  Refined 2026-12-22: *unchanged* is
  judged against the merged echo itself, never the raw triples —
  the echo regenerates the rhs source from the canonical tree,
  so either server-generated spelling (echo text or stored
  authoring-time literal) round-tripped verbatim is unchanged,
  and the comparison covers every authored field the payload
  carries (rhs, doc, class, network/domain), not rhs alone.
  Partitioning runs before domain resolution, which rewrites
  network/domain in place and must never touch foreign content.
  Enforcement:
  `test_home_write_never_rehomes_foreign_echo`,
  `test_home_write_rejects_edited_foreign_equation`,
  `test_full_echo_roundtrip_unchanged_drops_silently`,
  `test_home_write_rejects_edited_foreign_doc`,
  `test_home_write_rejects_edited_foreign_network`,
  `test_home_write_rejects_edited_foreign_class`.
  Inputs a form equation references are the canonical variables
  directly — closure-local input copies are redundant for
  unit-coherent closures and forbidden for the quantities they
  duplicate.  Closures whose fitted forms bake non-coherent units
  into coefficients (the Podlaha mol/cm³ family) attach through
  the explicit conversion spelling of R-DATA-26 (amended
  2026-12-29); the ban on closure-local copies of canonical
  quantities stands throughout.  (§26 — ruled 2026-12-11;
  anchor typing enforced: `test_heal_anchor_typing`,
  `test_migrate_config_space_kernel`)
- **R-DATA-25** Initial-condition values — direct primary-state
  and measured secondary-state alike — are instantiation data
  living in value cells under the R-DATA-11 reference+snapshot
  discipline; they are never `par` slots, never equation content.
  The `par["ic0_*"]` caller channel is tolerated legacy pending
  the value-cell pin channel.  Provenance-rich measurement records
  (instrument, uncertainty, noise model) are identification-thread
  business.  (§27 — ruled 2026-12-13)
- **R-DATA-26** A closure whose fitted form bakes a non-coherent
  input scaling spells the conversion in ordinary algebra: one
  scaled-input variable per converted argument, defined by an
  exact conversion equation referencing the canonical variable,
  feeding the literature-verbatim form.  The scaled input is
  derived closure content, never a copy of the canonical
  quantity — R-DATA-24's copy ban is untouched.  Conversion
  factors are exact mathematics — dimensionless ratios, affine
  where the scale demands — seeded once as foundation constants
  under the two-leg admittance test (R-ONT-4), never re-authored
  per closure.  No binding-time or codegen-time unit conversion
  anywhere: machinery never performs conversion.  Each such
  closure artefact declares its input-unit convention as
  artefact metadata (joining the fit-quadruple identity), and
  curation machinery validates the spelled conversions against
  the declaration — verification, never performance.  Units in
  the declaration are named by QUDT unit IRIs — reference and
  annotation only, never an import, never conversion machinery
  (amended 2026-12-29, same day).  (§26 —
  ruled and implemented 2026-12-29; enforcement:
  `test_seed_unit_compositions`,
  `test_unit_conventions_roundtrip_replace_and_clear`,
  `test_unit_conventions_reject_non_composition`,
  `test_unit_conventions_require_visible_ontology`,
  `test_unit_conventions_undeclared_conversion_is_error`,
  `test_unit_conventions_conversion_shape_is_error`,
  `test_unit_conventions_declared_unused_is_advisory`,
  `test_unit_conventions_clean_silence`)

## PROC — process & documentation

- **R-PROC-1** Every ruled semantic rule gets a regression test in the
  same change.  (house style)
- **R-PROC-2** Rulings land twice: `design-principles.md` plus the
  living docs they touch, in the same commit.  Tier A records are
  append-only; guidance docs never contradict the living tier.
  (`docs/README.md`)
- **R-PROC-3** A newly emitted problem `kind` gets a
  `problem-catalogue.md` section in the same commit.  (enforced:
  `test_problem_catalogue_coverage`)
- **R-PROC-4** Minimal upstream fixes over downstream workarounds;
  root cause first.  (house style)
- **R-PROC-5** Commit messages are conventional
  (`feat(scope): …`).  (house style)
- **R-PROC-6** Authored equations and declarations are never
  rewritten by tooling to silence errors — reports diagnose; the user
  decides.  (§15)
- **R-PROC-7** Frontend source edits require a dist rebuild before
  the user refreshes (`npm run build -w @promo/<app>`); the hub serves
  `dist`, not Vite sources.  (AGENTS.md)

---

*Maintenance:* rules enter this file only by user ruling (moved here
from `design-principles.md` when a principle stabilises) or by
design-review proposal accepted by the user.  The `/design-review`
workflow audits repo against these rules and flags any rule lacking a
stated enforcement path.
