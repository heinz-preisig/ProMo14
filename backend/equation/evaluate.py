"""Evaluation of ``PartialDerivative`` nodes against defining equations.

§19: codegen differentiates the energy surface symbolically.  An
authored ``ParDiff(U, n)`` is intentional notation; this module is
the machinery that *evaluates* it at generation time:

1. **Substitution** — the first argument (typically a reference to
   the energy variable ``U``) is inlined with its defining equation's
   canonical tree, recursively, so the surface stands as one closed
   expression in the terminal variables (state variables, parameters).
2. **Differentiation** — the closed tree is differentiated with
   ``differentiate.py`` w.r.t. the second argument's variable.
3. **Rewrite** — the ``PartialDerivative`` node is replaced by the
   derived tree.  The result contains no differentials and can be
   rendered like any other expression.

The definitions map and the index resolver are caller-supplied
because canonical trees carry no metadata: at codegen time they come
from the artefact scope (every equation's stored ``rhsExpression``
keyed by its lhs variable, every variable's declared index
structures).  A variable with no defining equation is terminal — it
is data, not notation.

Cycles in definitions raise ``VarError`` — a circular surface is a
modelling error, not a machine limitation worth papering over.
``PartialDerivative`` nodes whose second argument is not a bare
variable reference, and differentials surviving substitution (a
``ParDiff`` inside a definition chain), are honest refusals for the
same reason as in ``differentiate.py``.
"""

from __future__ import annotations

from typing import Callable, Dict, FrozenSet, Mapping, Optional, Set

from .canonical import (
    PARTIAL_DERIVATIVE, TOTAL_DERIVATIVE, Argument, Expression,
    IndexReference, NumericConstant, VariableReference, validate_expression,
)
from .differentiate import differentiate
from .errors import VarError

#: var IRI → defining canonical tree (the rhs of its defining equation)
Definitions = Mapping[str, Argument]

#: var IRI → declared index-IRI set (empty for scalars/unknowns)
IndexResolver = Callable[[str], FrozenSet[str]]


def substitute(
    argument: Argument,
    definitions: Definitions,
    _active: Optional[Set[str]] = None,
) -> Argument:
    """Inline variable definitions recursively into ``argument``.

    A ``VariableReference`` present in ``definitions`` is replaced by
    its (recursively substituted) defining tree; all other references
    are terminal.  Re-expansion along nested chains is cycle-guarded.
    """
    active = _active if _active is not None else set()
    if isinstance(argument, (NumericConstant, IndexReference)):
        return argument
    if isinstance(argument, VariableReference):
        definition = definitions.get(argument.iri)
        if definition is None:
            return argument
        if argument.iri in active:
            raise VarError(
                "circular definition involving %s" % argument.iri
            )
        return substitute(
            definition, definitions, active | {argument.iri})
    return Expression(
        argument.operation_iri,
        tuple(substitute(child, definitions, active)
              for child in argument.arguments),
    )


def evaluate_pardiffs(
    argument: Argument,
    definitions: Definitions,
    index_resolver: Optional[IndexResolver] = None,
) -> Argument:
    """Replace every evaluable ``PartialDerivative`` in ``argument``.

    ``index_resolver`` maps a variable IRI to its declared index IRIs
    (drives the Kronecker-collapse semantics); unresolved variables
    default to scalar.  Nodes that cannot be evaluated raise
    ``VarError`` — silently emitting a runtime stub is how the old
    ``par_diff(x, y)`` hole behaved, and it was wrong every time.
    """
    resolve = index_resolver or (lambda iri: frozenset())
    return validate_expression(_rewrite(argument, definitions, resolve))


def _rewrite(
    argument: Argument,
    definitions: Definitions,
    resolve: IndexResolver,
) -> Argument:
    if not isinstance(argument, Expression):
        return argument

    children = tuple(_rewrite(child, definitions, resolve)
                     for child in argument.arguments)
    operation = argument.operation_iri

    if operation != PARTIAL_DERIVATIVE:
        return Expression(operation, children)

    if len(children) != 2:
        raise VarError("PartialDerivative requires 2 arguments")
    surface, wrt = children

    if operation == PARTIAL_DERIVATIVE and not isinstance(
            wrt, VariableReference):
        raise VarError(
            "PartialDerivative: the differentiation variable must be a "
            "bare variable reference"
        )
    if _contains_differential(surface):
        raise VarError(
            "PartialDerivative: nested differentials are not evaluable"
        )

    if isinstance(surface, VariableReference) \
            and surface.iri not in definitions:
        # Opaque notation: the surface variable has no defining
        # equation in scope — the sanctioned instantiation-data
        # workflow (h enters as a valued parameter).  Pass the node
        # through unevaluated rather than differentiating a terminal
        # to zero, which would be silently wrong.
        return Expression(operation, children)

    closed = substitute(surface, definitions)
    if _contains_differential(closed):
        raise VarError(
            "PartialDerivative: the definition chain introduces "
            "further differentials — evaluate them at definition level"
        )
    return differentiate(closed, wrt.iri, resolve(wrt.iri))


def _contains_differential(argument: Argument) -> bool:
    if not isinstance(argument, Expression):
        return False
    if argument.operation_iri in (PARTIAL_DERIVATIVE, TOTAL_DERIVATIVE):
        return True
    return any(_contains_differential(child) for child in argument.arguments)


def definitions_from_equations(
    equations: Mapping[str, Argument],
    lhs_of: Callable[[str], str],
) -> Dict[str, Argument]:
    """Build a definitions map from ``{equation_iri: canonical_tree}``.

    ``lhs_of`` maps an equation IRI to its lhs variable IRI.  Only a
    convenience over the obvious loop — kept here so the inversion
    (equation-keyed storage → variable-keyed substitution) is written
    once.
    """
    return {lhs_of(eq_iri): tree for eq_iri, tree in equations.items()}
