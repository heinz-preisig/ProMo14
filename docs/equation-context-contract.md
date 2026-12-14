# Equation Editor Context Contract

Living — realigned to rulings through 2026-12-07 (edit rules:
`docs/README.md` tier map).

The equation editor (``backend/equation``) does not read the ontology graph
directly.  Instead it consumes a **context** — a read-only snapshot of the
variables, indices, and network domain tree that are visible while one
expression is being parsed and checked.

This contract is the seam between the ontology layer and the equation editor.
The ontology side only has to satisfy the contract; the checker, parser, and
units code stay unchanged when the storage backend (dict, RDF, SQL, …) changes.

## 1. Protocol: ``EquationContext``

``backend/equation/context.py``:

```python
class EquationContext(Protocol):
    def variables(self) -> Dict[str, Variable]:
        ...
    def indices(self) -> Dict[str, Index]:
        ...
    def accessible_networks(self, network: str) -> Set[str]:
        ...
```

- ``variables()`` — keyed by **variable IRI** (not label).  The label is a
  field on the ``Variable`` record and may appear multiple times in the graph
  (e.g. ``physical!V`` and ``reactions!V``).
- ``indices()`` — keyed by **index IRI**.
- ``accessible_networks(network)`` — returns the expression network plus all
  its ancestors in the domain tree.  Variables defined in any of those
  networks are visible from ``network``; siblings are not.

## 2. Concrete providers: ``DictContext`` and ``RdfContext``

Two implementations exist, serving different layers:

- ``DictContext`` — the in-memory implementation, built from posted
  arrays.  Used by unit and checker tests and by ``POST /check``,
  which consumes an ad-hoc posted context (§5).  It takes a
  parent → children ``tree`` and walks up to the root to compute
  ``accessible_networks``.
- ``RdfContext`` (``backend/ontology/rdf_context.py``) — the
  production provider since 2026-09-15.  Reads variables, indices,
  the domain tree, classification axes, entity types and connection
  rules straight from the named graphs, scoped to the artefact plus
  its transitive ``usesOntology`` pin closure (``scoped_context``,
  R4).  Backs ``GET /api/equation/context``, the variable write
  paths, and the global consistency report.

## 3. ``CompileSpace`` resolution rules

``CompileSpace`` is the concrete context object the checker uses.
``CompileSpace.__init__`` accepts an optional
``accessible_networks: Set[str]`` parameter.  If omitted it defaults to
``{expression_definition_network}`` (the pre-hierarchy behaviour).

Unqualified variable resolution is, in order:

1. **Local network** — a variable with the requested label in
   ``expression_definition_network``.  Resolved as *not imported*.
2. **Accessible networks** — variables with the same label in any ancestor
   network.  If exactly one, resolved as *imported*.  If several, raise
   ``AmbiguousVariableError`` and surface the candidates.
3. **Globally unique fallback** — if the label is unique in the entire
   visible graph (but not in an accessible network), resolve as *imported*.
4. **Not found** or **ambiguous** otherwise.

Qualified names (``network!label``) always bypass the hierarchy and require
an exact network + label match.

## 4. Classification axes (2026-09-24)

``RdfContext`` additionally exposes the ontology's classification
vocabulary so the editor can render per-axis dropdowns:

- ``axes()`` — ``promo:ClassificationAxis`` records: IRI, bound domain
  IRI, name, and their ``promo:AxisTerm`` terms (IRI, label, parent).
- ``domains()`` — ``promo:Domain`` records: IRI, name, parent IRI.
  The frontend maps a variable's ``network`` (a domain *name*) to its
  ancestor IRIs and shows the axes bound to any of them.

Variables carry ``classifications`` — a map of axis IRI → axis term IRI
(``promo:axisValue`` triples).  The axis classifications are the only
stored classification: **no flat ``promo:variableClass`` literal
exists**.  ``Variable.type`` is a derived display kind tag computed
from the classifications at load (``kind_tag``) — convenience for the
editors, never persisted, never semantic.

Physical-branch axes (seeded): ``determination`` {constant, variable},
``function`` {state — with ``fundamental-state`` and
``secondary-state`` as child terms — effort, flow, frame, reaction,
parameter}, and ``state-role`` {``primary-state``,
``secondary-state``} (seeded 2026-12-14, R-ONT-7: the
dynamic-integration role, orthogonal to ``function`` — fundamental
*and* primary / derived *and* primary both occur, so the pair lives
on its own axis; consumers match term IRIs, never labels — the
state-role ``secondary-state`` label deliberately collides with the
legacy function child, which stays unconsumed until consumers prove
it dead).
``port``/``derived`` are **not** axis terms — port-ness is the
structural ``promo:portVariable`` flag, derived-ness is implied by
having equations.  The information branch keeps a single ``role`` axis.

## 5. Service endpoint consumption

``/api/equation/check`` accepts:

- ``variables`` / ``indices`` arrays — enough to build a ``DictContext``.
- ``network_tree`` — the parent → children domain tree.
- ``variable_definition_network`` and ``expression_definition_network``.

It builds a ``DictContext``, asks for ``accessible_networks(expr_net)``, and
constructs ``CompileSpace``.  This posted-context shape is deliberate,
not a transition state: the checker stays provider-agnostic while the
frontend assembles the slice it needs from ``GET /context`` — which
*is* served by the production ``RdfContext`` over the artefact's pin
scope.  The checker does not change when storage changes; only the
providers do.

## 6. Hierarchy-aware resolution

The domain tree determines which variables are visible for unqualified
label resolution.  This is live in production: ``RdfContext`` builds
the tree from ``promo:Domain``/``promo:parent`` with ``universe`` as
the root, variables and equations carry authoritative
``promo:inDomain`` IRI links (the ``network`` string is the readable
qualifier), and the write path additionally enforces ``(domain,
label)`` uniqueness across the artefact's resolution scope
(409 on collision; pin-imported duplicates surface in the consistency
report's ``collisions`` section — see `design-principles.md` §15).
