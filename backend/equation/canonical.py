from __future__ import annotations

from dataclasses import dataclass
from typing import List, Literal, Tuple, Union

from backend.core.vocab import PROMOLG

from .checker import Checked
from .compile_space import CompileSpace
from .errors import VarError
from .syntax import (
    Add, Call, Expand, Group, IndexPreservingProduct, Instantiate, Integral,
    MaxMin, ParDiff, Piecewise, Power, Product, ReduceSum, Root, TotalDiff,
    UFunc, Var,
)


@dataclass(frozen=True)
class VariableReference:
    iri: str


@dataclass(frozen=True)
class IndexReference:
    iri: str


@dataclass(frozen=True)
class NumericConstant:
    """A literal number in a *machinery-derived* canonical tree.

    Authored equations are purely symbolic (R-EQ) — ``from_checked``
    never produces this node and the parser cannot express it.  It
    exists because symbolic differentiation is irreducibly
    constant-producing (``dx/dx = 1``, the 2 in ``d sqrt(x)``,
    ``ln 10`` in ``d log(x)``); derived trees must carry those
    constants, and codegen emits them as target-language literals.
    """
    value: str


@dataclass(frozen=True)
class Expression:
    operation_iri: str
    arguments: Tuple["Argument", ...]


Argument = Union[Expression, VariableReference, IndexReference, NumericConstant]


def _operation(name: str) -> str:
    return str(PROMOLG[name])


ADD = _operation("Add")
SUBTRACT = _operation("Subtract")
POWER = _operation("Power")
EXPAND_PRODUCT = _operation("ExpandProduct")
INDEX_PRESERVING_PRODUCT = _operation("IndexPreservingProduct")
#: Retired §40 operation — kept ONLY as a read-side signature so stored
#: ``rhsExpression`` trees containing it stay loadable for the
#: load-time migration (``_migrate_product_operators``); ``from_checked``
#: never emits it and ``to_source`` never prints it.
REDUCE_PRODUCT = _operation("ReduceProduct")
PRODUCT_OVER_INDEX = _operation("ProductOverIndex")
SUM_OVER_INDEX = _operation("SumOverIndex")
DEFINITE_INTEGRAL = _operation("DefiniteIntegral")
TOTAL_DERIVATIVE = _operation("TotalDerivative")
PARTIAL_DERIVATIVE = _operation("PartialDerivative")
SOLVE_ROOT = _operation("SolveRoot")
INSTANTIATE = _operation("Instantiate")
PIECEWISE = _operation("Piecewise")

#: The time coordinate and initial-time parameter — floor content with
#: fixed IRIs.  A *running* definite integral over time is the
#: integrator-slot relation (forward-only: it accumulates the state);
#: an integral over any other coordinate (the caloric T-integral) or
#: over a horizon interval is ordinary direction-neutral/quadrature
#: content.
TIME_COORDINATE = "https://w3id.org/promo/ontology#V_11"
INITIAL_TIME = "https://w3id.org/promo/ontology#V_21"


def is_time_integral(argument: Argument) -> bool:
    """True when ``argument`` is the running time-integral slot.

    The integrator slot has the R-EQ-3 shape ``state := Integral(rate
    :: t in [to, t])``: integration variable and upper bound are the
    time coordinate, with the initial-time parameter as lower bound.
    Horizon forms (``[to, te]``, e.g. archival quadrature) are not
    slots, and neither is an integral over a thermodynamic coordinate
    such as the caloric T-integral.
    """
    if not (isinstance(argument, Expression)
            and argument.operation_iri == DEFINITE_INTEGRAL
            and len(argument.arguments) == 4):
        return False
    _body, variable, lower, upper = argument.arguments
    return (
        isinstance(variable, VariableReference)
        and variable.iri == TIME_COORDINATE
        and isinstance(lower, VariableReference)
        and lower.iri == INITIAL_TIME
        and isinstance(upper, VariableReference)
        and upper.iri == TIME_COORDINATE
    )

ArgumentKind = Literal["expression", "variable", "index"]

_OPERATION_ARGUMENTS: dict[str, Tuple[ArgumentKind, ...]] = {
    ADD: ("expression", "expression"),
    SUBTRACT: ("expression", "expression"),
    POWER: ("expression", "expression"),
    EXPAND_PRODUCT: ("expression", "expression"),
    INDEX_PRESERVING_PRODUCT: ("expression", "expression"),
    REDUCE_PRODUCT: ("expression", "expression"),
    PRODUCT_OVER_INDEX: ("expression", "index"),
    SUM_OVER_INDEX: ("expression", "index"),
    DEFINITE_INTEGRAL: (
        "expression", "variable", "variable", "variable"
    ),
    TOTAL_DERIVATIVE: ("expression", "expression"),
    PARTIAL_DERIVATIVE: ("expression", "expression"),
    SOLVE_ROOT: ("expression",),
    INSTANTIATE: ("variable",),
    PIECEWISE: ("expression", "expression", "expression"),
}


def operation_arguments(operation_iri: str) -> Tuple[ArgumentKind, ...]:
    """Return the declared canonical argument kinds for ``operation_iri``."""
    signature = _OPERATION_ARGUMENTS.get(operation_iri)
    if signature is not None:
        return signature

    name = _operation_name(operation_iri)
    # Registered unary and binary functions share the same canonical shape as
    # named operations. Generic Call nodes are deliberately excluded.
    from .symbols import DEFAULT_TABLE

    if name in DEFAULT_TABLE.ufuncs:
        return ("expression",)
    if name in DEFAULT_TABLE.maxmin:
        return ("expression", "expression")
    raise VarError(
        "canonical expression: unknown operation IRI %s" % operation_iri
    )


def validate_expression(argument: Argument) -> Argument:
    """Validate canonical argument types recursively and return ``argument``."""
    if isinstance(argument, (VariableReference, IndexReference, NumericConstant)):
        return argument
    signature = operation_arguments(argument.operation_iri)
    if len(argument.arguments) != len(signature):
        raise VarError(
            "%s requires %d arguments"
            % (_operation_name(argument.operation_iri), len(signature))
        )
    expected_type = {
        "expression": (Expression, VariableReference, NumericConstant),
        "variable": (VariableReference,),
        "index": (IndexReference,),
    }
    for value, kind in zip(argument.arguments, signature):
        if not isinstance(value, expected_type[kind]):
            raise VarError(
                "%s argument must be %s, got %s"
                % (_operation_name(argument.operation_iri), kind,
                   type(value).__name__)
            )
        validate_expression(value)
    return argument


def from_checked(checked: Checked, space: CompileSpace) -> Argument:
    node = checked.node
    children = checked.children

    if isinstance(node, Var):
        return VariableReference(space.resolve(node.name).variable.iri)
    if isinstance(node, Group):
        return from_checked(children[0], space)
    if isinstance(node, Add):
        operation = ADD if node.op == "+" else SUBTRACT
        return Expression(operation, _children(children, space))
    if isinstance(node, Expand):
        return Expression(EXPAND_PRODUCT, _children(children, space))
    if isinstance(node, IndexPreservingProduct):
        return Expression(INDEX_PRESERVING_PRODUCT, _children(children, space))
    if isinstance(node, Power):
        return Expression(POWER, _children(children, space))
    if isinstance(node, Instantiate):
        return Expression(INSTANTIATE, _children(children, space))
    if isinstance(node, Integral):
        return Expression(DEFINITE_INTEGRAL, _children(children, space))
    if isinstance(node, Product):
        return Expression(
            PRODUCT_OVER_INDEX,
            (from_checked(children[0], space), _index(node.index, space)),
        )
    if isinstance(node, ReduceSum):
        return Expression(
            SUM_OVER_INDEX,
            (from_checked(children[0], space), _index(node.index, space)),
        )
    if isinstance(node, Root):
        return Expression(SOLVE_ROOT, _children(children, space))
    if isinstance(node, TotalDiff):
        return Expression(TOTAL_DERIVATIVE, _children(children, space))
    if isinstance(node, ParDiff):
        return Expression(PARTIAL_DERIVATIVE, _children(children, space))
    if isinstance(node, MaxMin):
        return Expression(_operation(node.which), _children(children, space))
    if isinstance(node, Piecewise):
        return Expression(PIECEWISE, _children(children, space))
    if isinstance(node, UFunc):
        return Expression(_operation(node.name), _children(children, space))
    if isinstance(node, Call):
        raise VarError("canonical expression requires an IRI-bound function")
    raise VarError("canonical expression: unsupported node %s" % type(node).__name__)


def to_source(argument: Argument, space: CompileSpace) -> str:
    if isinstance(argument, NumericConstant):
        # Derived-only node: source regeneration exists for diagnostics,
        # not for re-parsing (the language has no literal syntax).
        return "#%s" % argument.value
    if isinstance(argument, VariableReference):
        return _variable_source(argument, space)
    if isinstance(argument, IndexReference):
        return space.index_alias(argument.iri)

    operation = argument.operation_iri
    args = argument.arguments
    if operation in (ADD, SUBTRACT, POWER, EXPAND_PRODUCT,
                     INDEX_PRESERVING_PRODUCT):
        symbols = {
            ADD: "+",
            SUBTRACT: "-",
            POWER: "^",
            EXPAND_PRODUCT: ":",
            INDEX_PRESERVING_PRODUCT: "*",
        }
        _arity(argument, 2)
        return "( %s %s %s )" % (
            to_source(args[0], space), symbols[operation],
            to_source(args[1], space),
        )
    if operation == PRODUCT_OVER_INDEX:
        _arity(argument, 2)
        return "Product( %s, %s )" % (
            to_source(args[0], space), to_source(args[1], space))
    if operation == SUM_OVER_INDEX:
        _arity(argument, 2)
        return "reduceSum( %s, %s )" % (
            to_source(args[0], space), to_source(args[1], space))
    if operation == DEFINITE_INTEGRAL:
        _arity(argument, 4)
        return "Integral( %s :: %s in [ %s, %s ] )" % tuple(
            to_source(value, space) for value in args)
    if operation in (TOTAL_DERIVATIVE, PARTIAL_DERIVATIVE):
        _arity(argument, 2)
        name = "TotalDiff" if operation == TOTAL_DERIVATIVE else "ParDiff"
        return "%s( %s, %s )" % (
            name, to_source(args[0], space), to_source(args[1], space))
    if operation == PIECEWISE:
        _arity(argument, 3)
        return "piecewise( %s, %s, %s )" % (
            to_source(args[0], space), to_source(args[1], space),
            to_source(args[2], space))
    if operation == SOLVE_ROOT:
        _arity(argument, 1)
        return "Root( %s )" % to_source(args[0], space)
    if operation == INSTANTIATE:
        _arity(argument, 1)
        return "Instantiate( %s )" % to_source(args[0], space)

    name = _operation_name(operation)
    if name in space.table.ufuncs:
        _arity(argument, 1)
        return "%s( %s )" % (name, to_source(args[0], space))
    if name in space.table.maxmin:
        _arity(argument, 2)
        return "%s( %s, %s )" % (
            name, to_source(args[0], space), to_source(args[1], space))
    raise VarError("canonical expression: unknown operation IRI %s" % operation)


def to_syntax(argument: Argument, space: CompileSpace):
    """Convert a canonical tree back to a ``syntax.Node`` tree.

    Inverse of ``from_checked`` — needed so machinery-derived trees
    (evaluated ``PartialDerivative`` results carrying
    ``NumericConstant`` nodes, hence unparseable as source text) can
    flow through the existing check/render pipeline.  ``Number`` nodes
    appear exactly where the canonical tree holds constants; the
    parser still never produces them, so authored content is
    unaffected.
    """
    from . import syntax as sx
    from .symbols import DEFAULT_TABLE

    if isinstance(argument, NumericConstant):
        return sx.Number(argument.value)
    if isinstance(argument, VariableReference):
        return sx.Var(_variable_source(argument, space))
    if isinstance(argument, IndexReference):
        return sx.Var(space.index_alias(argument.iri))

    args = [to_syntax(child, space) for child in argument.arguments]
    operation = argument.operation_iri
    if operation in (ADD, SUBTRACT):
        return sx.Add("+" if operation == ADD else "-", args[0], args[1])
    if operation == EXPAND_PRODUCT:
        return sx.Expand(args[0], args[1])
    if operation == INDEX_PRESERVING_PRODUCT:
        return sx.IndexPreservingProduct(args[0], args[1])
    if operation == POWER:
        return sx.Power(args[0], args[1])
    if operation == INSTANTIATE:
        return sx.Instantiate(args[0])
    if operation == DEFINITE_INTEGRAL:
        return sx.Integral(args[0], args[1], args[2], args[3])
    if operation == PRODUCT_OVER_INDEX:
        return sx.Product(args[0], args[1])
    if operation == SUM_OVER_INDEX:
        return sx.ReduceSum(args[0], args[1])
    if operation == PIECEWISE:
        return sx.Piecewise(args[0], args[1], args[2])
    if operation == SOLVE_ROOT:
        return sx.Root(args[0])
    if operation == TOTAL_DERIVATIVE:
        return sx.TotalDiff(args[0], args[1])
    if operation == PARTIAL_DERIVATIVE:
        return sx.ParDiff(args[0], args[1])

    name = _operation_name(operation)
    if name in DEFAULT_TABLE.maxmin:
        return sx.MaxMin(name, args[0], args[1])
    if name in DEFAULT_TABLE.ufuncs:
        return sx.UFunc(name, args[0])
    raise VarError("canonical expression: unknown operation IRI %s" % operation)


def _children(children: list[Checked], space: CompileSpace) -> Tuple[Argument, ...]:
    return tuple(from_checked(child, space) for child in children)


def _index(node: Var, space: CompileSpace) -> IndexReference:
    iri = space.get_index(node.name)
    if iri is None:
        raise VarError("no such index %s defined" % node.name)
    return IndexReference(iri)


def _variable_source(reference: VariableReference, space: CompileSpace) -> str:
    variable = space.variables.get(reference.iri)
    if variable is None:
        raise VarError("canonical expression: unknown variable IRI %s" % reference.iri)
    if variable.network == space.expression_definition_network:
        return variable.label
    return "%s!%s" % (variable.network, variable.label)


def _operation_name(iri: str) -> str:
    prefix = str(PROMOLG)
    if not iri.startswith(prefix):
        raise VarError("canonical expression: operation outside language namespace %s" % iri)
    return iri[len(prefix):]


def _arity(expression: Expression, expected: int) -> None:
    if len(expression.arguments) != expected:
        raise VarError(
            "%s requires %d arguments" % (
                _operation_name(expression.operation_iri), expected,
            )
        )


def ic_targets(argument: Argument, lhs: str) -> List[Tuple[str, str]]:
    """``(variable_iri, kind)`` t=0 requirements induced by a canonical RHS.

    A ``TotalDerivative`` needs an initial condition for the
    differentiated quantity — the referenced variable when its argument
    is a bare ``VariableReference``, otherwise the equation's LHS state
    variable.  A ``DefiniteIntegral`` *over time* accumulates on the
    LHS state, so the IC binds there; an integral over any other
    coordinate (the caloric T-integral) is ordinary direction-neutral
    content — the integrator never carries it, so it induces no IC.
    A ``SolveRoot`` LHS variable needs an initial
    guess.  ``kind`` is ``"ic"`` or ``"guess"``; ``lhs`` is the IRI of
    the equation's left-hand variable.
    """
    out: List[Tuple[str, str]] = []
    if not isinstance(argument, Expression):
        return out
    operation = argument.operation_iri
    if operation == TOTAL_DERIVATIVE:
        target = argument.arguments[0]
        out.append((
            target.iri if isinstance(target, VariableReference) else lhs,
            "ic"))
    elif operation == DEFINITE_INTEGRAL:
        if is_time_integral(argument):
            out.append((lhs, "ic"))
    elif operation == SOLVE_ROOT:
        out.append((lhs, "guess"))
    for child in argument.arguments:
        out.extend(ic_targets(child, lhs))
    return out
