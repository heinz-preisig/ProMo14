"""Semantic checker — walk a ``syntax.Node`` tree and infer units / indices.

The checker is a second pass after parsing. It takes a plain AST and a
``CompileSpace`` (the variable/index context from the ontology) and produces
a checked tree in which every subexpression carries:

- ``units`` — the inferred SI unit vector;
- ``indices`` — the *ordered sequence* of index IRIs the subexpression
  has after the operation.  An index structure is a fixed sequence of
  unique indices: declaration order is preserved through the tree
  (ordered union for products, operand order minus the reduced index
  for reductions), so ``indices`` is the canonical axis order codegen
  emits — ``F[node, arc]`` means rows=nodes, cols=arcs.
- ``incidence`` — the set of variable IRIs referenced;
- ``label`` — a temporary variable label for codegen.

Ported from ProMo13 ``variable_framework.*Operator.__init__``. The rules are
kept; the old class hierarchy (operator as PhysicalVariable) is replaced by
a plain recursive dispatch on ``syntax.Node``.

Differences / fixes:

- No side effects: the ontology is read-only (ADR-006).
- Rendering state removed: no ``language`` attribute, no ``__str__``.
- ``Product`` and ``ReduceSum`` raise ``IndexStructureError`` if the index
  is not present in the argument, instead of the old silent ``ValueError``.
- ``Root`` performs the shallow incidence check (the LHS variable must appear
  in the RHS). The old code also searched dependent equations through the
  bipartite graph; that remains a future enhancement once the full var/expr
  graph is available.
- ``IndexPreservingProduct`` retains common indices and takes the ordered union
  of both index structures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import FrozenSet, List, Optional, Set

from .compile_space import BOUND_KINDS, CompileSpace
from .errors import IndexStructureError, UnitError, VarError
from .syntax import (
    Add, Call, Expand, Group, IndexPreservingProduct, Instantiate, Integral,
    MaxMin, Node, Number, ParDiff, Piecewise, Power, Product, ReduceSum,
    Root, TotalDiff, UFunc, Var,
)
from .units import Units


# Kept for readability: the LHS gate tests ``BOUND_KINDS`` (§24) — the
# derived kind tags ``constant``/``parameter`` produced by ``kind_tag``.



def _union(*seqs: List[str]) -> List[str]:
    """Ordered union of index sequences — first-seen order wins."""
    seen: Set[str] = set()
    out: List[str] = []
    for s in seqs:
        for i in s:
            if i not in seen:
                seen.add(i)
                out.append(i)
    return out


def _without(indices: List[str], iri: str) -> List[str]:
    """``indices`` minus ``iri``, order preserved."""
    return [i for i in indices if i != iri]


def _index_source(space: CompileSpace, iri: str) -> Optional[str]:
    """The ontology's index *source* (node/arc/token/coordinate/…) kept
    in ``aliases['index_source']`` by the context builder."""
    idx = space.indices.get(iri)
    return idx.aliases.get("index_source") if idx else None


def _arc_space_indices(space: CompileSpace) -> Set[str]:
    """Arc-source indices plus their declared sub-indices (``A_conv``
    and friends are arc-like through ``sub_index_of``)."""
    out = {
        iri
        for iri, idx in space.indices.items()
        if idx.aliases.get("index_source") == "arc"
    }
    for iri, idx in space.indices.items():
        if idx.sub_index_of in out:
            out.add(iri)
    return out


def _terms(tree: "Checked") -> List["Checked"]:
    """Top-level additive terms of a checked expression."""
    if isinstance(tree.node, Group):
        return _terms(tree.children[0])
    if isinstance(tree.node, Add):
        out: List[Checked] = []
        for child in tree.children:
            out.extend(_terms(child))
        return out
    return [tree]


def _factor_vars(tree: "Checked") -> List["Checked"]:
    """``Var`` leaves that are pure multiplicative factors of a term —
    reachable through ``IndexPreservingProduct`` / ``Group`` only.  A var
    nested under ``Add``, ``abs``, ``Power`` or any other node is part of
    a nonlinear form — e.g. the upwind selector
    ``half * (F - d * abs(F))`` — not a linear factor.
    """
    if isinstance(tree.node, Var):
        return [tree]
    if isinstance(tree.node, (IndexPreservingProduct, Group)):
        out: List[Checked] = []
        for child in tree.children:
            out.extend(_factor_vars(child))
        return out
    return []


def _linear_factor_vars(tree: "Checked") -> List["Checked"]:
    out: List[Checked] = []
    for term in _terms(tree):
        out.extend(_factor_vars(term))
    return out


def _check_contraction_index(space: CompileSpace, index_iri: str,
                             arg: "Checked") -> None:
    """A bare incidence factor's node axis is never a contraction index.

    ``reduceSum(F * f, A)`` contracts the arc axis (a balance); the
    through-drop is spelled ``reduceSum(sigma * effort, X)`` (§41).
    Contracting the *node* axis of an incidence factor appearing as a
    linear factor — e.g. ``reduceSum(effort * F, N)`` — type-checks in
    declared space but evaluates the wrong contraction once the effort's
    index binds the contact coordinate ``X`` at instantiation
    (the §40 incident).  Incidence factors inside nonlinear selectors
    (upwind weights like ``half * (F - d * abs(F))``) legitimately
    contract the node axis: they select a node per arc, not a
    through-drop (§45).
    """
    if _index_source(space, index_iri) != "node":
        return
    arc_like = _arc_space_indices(space)
    for var in _linear_factor_vars(arg):
        s = var.index_set()
        if index_iri in s and s & arc_like:
            raise IndexStructureError(
                "the node axis of an incidence factor cannot be "
                "contracted: %s carries [%s, N] — write the "
                "through-drop as reduceSum(sigma * effort, X) "
                "(§41), not a contraction over %s"
                % (
                    var.node.name,
                    ", ".join(space.index_alias(i)
                              for i in var.indices if i in arc_like),
                    space.index_alias(index_iri),
                )
            )


@dataclass
class Checked:
    """A type-checked / unit-checked subexpression."""

    node: Node
    units: Units
    indices: List[str]
    label: str
    incidence: FrozenSet[str] = field(default_factory=frozenset)
    children: List["Checked"] = field(default_factory=list)

    def __post_init__(self) -> None:
        if len(self.indices) != len(set(self.indices)):
            raise IndexStructureError(
                "checked expression repeats an index; index structures must be unique"
            )

    def index_set(self) -> Set[str]:
        return set(self.indices)


def check(node: Node, space: CompileSpace, lhs: Optional[Var] = None) -> Checked:
    """Check ``node`` in ``space``. ``lhs`` is the equation's LHS variable,
    needed by ``Root``.
    """
    if isinstance(node, Var):
        resolved = space.resolve(node.name)
        var = resolved.variable
        if len(set(var.index_structures)) != len(var.index_structures):
            raise IndexStructureError(
                "variable %s repeats an index %s — an index structure "
                "is a fixed sequence of unique indices"
                % (node.name,
                   space.pretty_index_list(var.index_structures))
            )
        return Checked(
            node=node,
            units=var.units,
            indices=list(var.index_structures),
            label=node.name,
            incidence=frozenset([var.iri]) if var.iri else frozenset(),
        )

    if isinstance(node, Number):
        # Machinery-derived literal (never parsed from authored
        # source) — dimensionless, index-free, no incidence.
        return Checked(
            node=node,
            units=Units(),
            indices=[],
            label=space.new_temp(),
        )

    if isinstance(node, Group):
        inner = check(node.body, space, lhs)
        return Checked(
            node=node,
            units=inner.units,
            indices=inner.indices,
            label=space.new_temp(),
            incidence=inner.incidence,
            children=[inner],
        )

    if isinstance(node, Add):
        left = check(node.left, space, lhs)
        right = check(node.right, space, lhs)
        units = left.units + right.units  # UnitError on mismatch (old order)
        indices = left.indices
        if left.index_set() != right.index_set():
            # Scalar broadcast: an index-free operand spreads over the
            # other's axes — mathematically the same value at every
            # element, and every emit target broadcasts scalars
            # natively.  Forced by the differentiation algebra: the
            # indirect (rank-one) part of a collapsed derivative is a
            # scalar while the direct part is indexed.
            if not left.indices:
                indices = right.indices
            elif not right.indices:
                indices = left.indices
            else:
                raise IndexStructureError(
                    "add incompatible index structures %s %s %s"
                    % (
                        space.pretty_index_list(left.indices),
                        node.op,
                        space.pretty_index_list(right.indices),
                    )
                )
        return Checked(
            node=node,
            units=units,
            indices=indices,
            label=space.new_temp(),
            incidence=left.incidence | right.incidence,
            children=[left, right],
        )

    if isinstance(node, Expand):
        left = check(node.left, space, lhs)
        right = check(node.right, space, lhs)
        common = left.index_set() & right.index_set()
        if common:
            raise IndexStructureError(
                "ExpandProduct -- the two operands must not have any common index"
                "\n first argument indices : %s"
                "\n second argument indices: %s"
                % (
                    space.pretty_index_list(left.indices),
                    space.pretty_index_list(right.indices),
                )
            )
        return Checked(
            node=node,
            units=left.units * right.units,
            indices=_union(left.indices, right.indices),
            label=space.new_temp(),
            incidence=left.incidence | right.incidence,
            children=[left, right],
        )

    if isinstance(node, IndexPreservingProduct):
        left = check(node.left, space, lhs)
        right = check(node.right, space, lhs)
        return Checked(
            node=node,
            units=left.units * right.units,
            indices=_union(left.indices, right.indices),
            label=space.new_temp(),
            incidence=left.incidence | right.incidence,
            children=[left, right],
        )

    if isinstance(node, Power):
        base = check(node.base, space, lhs)
        exp = check(node.exponent, space, lhs)
        if not (base.units.is_dimensionless() and exp.units.is_dimensionless()):
            raise UnitError(
                "units of basis and exponent must be zero",
                base.units.pretty(),
                exp.units.pretty(),
            )
        return Checked(
            node=node,
            units=base.units,
            indices=_union(base.indices, exp.indices),
            label=space.new_temp(),
            incidence=base.incidence | exp.incidence,
            children=[base, exp],
            # Symbolic exponent — token scaling not computable → untracked.

        )

    if isinstance(node, MaxMin):
        a = check(node.a, space, lhs)
        b = check(node.b, space, lhs)
        units = a.units + b.units  # UnitError on mismatch (old order)
        if a.indices != b.indices:
            raise IndexStructureError(
                "add incompatible index structures %s %s %s"
                % (
                    space.pretty_index_list(a.indices),
                    node.which,
                    space.pretty_index_list(b.indices),
                )
            )
        return Checked(
            node=node,
            units=units,
            indices=a.indices,
            label=space.new_temp(),
            incidence=a.incidence | b.incidence,
            children=[a, b],
        )

    if isinstance(node, Piecewise):
        # R-EQ-18: branches conform in units and index structure;
        # the condition is an ordinary expression whose sign selects
        # the branch — its units are unconstrained (sign is invariant
        # under positive unit scaling).  Index conformance is
        # elementwise with scalar broadcast: non-scalar operands must
        # share one index set; the result takes the first non-scalar
        # operand's order, branches before the condition.
        cond = check(node.cond, space, lhs)
        below = check(node.below, space, lhs)
        above = check(node.above, space, lhs)
        units = below.units + above.units  # UnitError on mismatch
        indexed = [c for c in (below, above, cond) if c.indices]
        if indexed:
            reference = indexed[0].index_set()
            for other in indexed[1:]:
                if other.index_set() != reference:
                    raise IndexStructureError(
                        "piecewise incompatible index structures %s vs %s"
                        % (
                            space.pretty_index_list(indexed[0].indices),
                            space.pretty_index_list(other.indices),
                        )
                    )
        return Checked(
            node=node,
            units=units,
            indices=list(indexed[0].indices) if indexed else [],
            label=space.new_temp(),
            incidence=cond.incidence | below.incidence | above.incidence,
            children=[cond, below, above],
        )

    if isinstance(node, UFunc):
        arg = check(node.arg, space, lhs)
        rule = space.table.ufunc_unit_rule(node.name)
        if rule is None:
            raise VarError(
                "there is no unitary function rule for : %s" % node.name
            )

        if rule == "retain":
            units = arg.units
        elif rule == "none":
            if not arg.units.is_dimensionless():
                raise UnitError(
                    "%s expression must have no units" % node.name,
                    arg.units.pretty(),
                    "-",
                )
            units = arg.units
        elif rule == "inverse":
            # Elementwise reciprocal: index-preserving, units invert.
            # inv(x[N]) -> [N]; realised as 1 ./ x in the runtimes.
            units = arg.units.inverse()
        elif rule == "sqrt":
            units = arg.units.square_root()
        elif rule == "loose":
            units = Units()
        else:
            raise VarError(
                "unknown ufunc unit rule %r for %s" % (rule, node.name)
            )

        indices = list(arg.indices)

        return Checked(
            node=node,
            units=units,
            indices=indices,
            label=space.new_temp(),
            incidence=arg.incidence,
            children=[arg],
        )

    if isinstance(node, Instantiate):
        # ``Instantiate(proto)`` — declares the LHS variable as a new
        # instance of the prototype: it inherits ``proto``'s units and
        # index structure (ADR-008).  The prototype is a type-level
        # reference, not a value dependency — the equation's incidence is
        # empty.  The LHS must be a bound-value class (constant/parameter):
        # an instance is a slot filled at instantiation, not a computed
        # quantity.
        proto = check(node.var, space, lhs)
        if lhs is not None:
            try:
                lhs_type = space.resolve(lhs.name).variable.type
            except VarError:
                lhs_type = None
            if lhs_type is not None and lhs_type not in BOUND_KINDS:
                raise VarError(
                    "Instantiate declares an instance — the LHS variable "
                    "must have bound-value kind 'constant' or 'parameter', "
                    "got %r" % lhs_type
                )
        return Checked(
            node=node,
            units=proto.units,
            indices=proto.indices,
            label=space.new_temp(),
            incidence=frozenset(),
            children=[proto],
        )

    if isinstance(node, Integral):
        y = check(node.body, space, lhs)
        x = check(node.var, space, lhs)
        xl = check(node.lower, space, lhs)
        xu = check(node.upper, space, lhs)
        if not (x.indices == xl.indices == xu.indices):
            raise IndexStructureError(
                "interval -- incompatible index structures %s != %s != %s"
                % (
                    space.pretty_index_list(x.indices),
                    space.pretty_index_list(xl.indices),
                    space.pretty_index_list(xu.indices),
                )
            )
        return Checked(
            node=node,
            units=y.units * x.units,
            indices=y.indices,
            label=space.new_temp(),
            # The integration variable is bound by ``::`` — the integrator
            # sweeps it, it is not a value dependency (same precedent as
            # ``Instantiate``'s prototype).  Bounds stay: their values are
            # real dependencies.
            incidence=y.incidence | xl.incidence | xu.incidence,
            children=[y, x, xl, xu],
        )

    if isinstance(node, Product):
        arg = check(node.body, space, lhs)
        if not arg.units.is_dimensionless():
            raise UnitError(
                "Product expression must have no units", arg.units.pretty(), "-"
            )
        index_iri = space.get_index(node.index.name)
        if index_iri is None:
            raise VarError(
                "no such index %s defined" % node.index.name
            )
        _check_contraction_index(space, index_iri, arg)
        if index_iri not in arg.index_set():
            raise IndexStructureError(
                "Product -- index %s not in argument indices %s"
                % (node.index.name, space.pretty_index_list(arg.indices))
            )
        return Checked(
            node=node,
            units=arg.units,
            indices=_without(arg.indices, index_iri),
            label=space.new_temp(),
            incidence=arg.incidence,
            children=[arg],
        )

    if isinstance(node, Root):
        if lhs is None:
            raise VarError(
                "Root requires the equation's LHS variable"
            )
        lhs_resolved = space.resolve(lhs.name)
        body = check(node.body, space, lhs)
        if lhs_resolved.variable.iri not in body.incidence:
            raise VarError(
                "root error -- no dependency on the variable to be solved for"
            )
        return Checked(
            node=node,
            units=lhs_resolved.variable.units,
            indices=list(lhs_resolved.variable.index_structures),
            label=space.new_temp(),
            incidence=body.incidence,
            children=[body],
            # Root solves for the LHS variable — its signature is the
            # declared one, but keep the computed body's for the warning
            # comparison in the service layer.

        )

    if isinstance(node, TotalDiff):
        x = check(node.x, space, lhs)
        y = check(node.y, space, lhs)
        return Checked(
            node=node,
            units=x.units - y.units,
            indices=_union(x.indices, y.indices),
            label=space.new_temp(),
            incidence=x.incidence | y.incidence,
            children=[x, y],
        )

    if isinstance(node, ParDiff):
        x = check(node.x, space, lhs)
        y = check(node.y, space, lhs)
        return Checked(
            node=node,
            units=x.units - y.units,
            indices=_union(x.indices, y.indices),
            label=space.new_temp(),
            incidence=x.incidence | y.incidence,
            children=[x, y],
        )

    if isinstance(node, ReduceSum):
        arg = check(node.body, space, lhs)
        index_iri = space.get_index(node.index.name)
        if index_iri is None:
            raise VarError(
                "no such index %s defined" % node.index.name
            )
        _check_contraction_index(space, index_iri, arg)
        return Checked(
            node=node,
            units=arg.units,
            indices=_without(arg.indices, index_iri),
            label=space.new_temp(),
            incidence=arg.incidence,
            children=[arg],
        )

    if isinstance(node, Call):
        args = [check(a, space, lhs) for a in node.args]
        # Generic function calls have no unit rule yet. Treat as dimensionless
        # with the union of argument indices; this is provisional.
        incidence: Set[str] = set()
        for a in args:
            incidence |= a.incidence
        return Checked(
            node=node,
            units=Units(),
            indices=_union(*[a.indices for a in args]),
            label=space.new_temp(),
            incidence=frozenset(incidence),
            children=args,
        )

    raise VarError("unknown node type: %s" % type(node).__name__)
