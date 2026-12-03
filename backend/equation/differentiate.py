"""Symbolic differentiation of canonical expression trees.

Machinery for the §19 ruling: material properties are determinations
from the energy surface through differentiation, and codegen
differentiates the surface *symbolically*.  ``differentiate`` turns a
canonical tree (``canonical.py``) into its partial derivative with
respect to one variable.

Semantics
---------

**Scalar-symbol chain rule.**  Variables are atomic symbols regardless
of index structure: ``ParDiff(f, x)`` treats ``x`` as one independent
scalar, which *is* the partial-derivative semantics — every other
quantity, including the other components of an indexed ``x``, is held
constant.  For an indexed differentiation variable the result is
therefore the diagonal of the Jacobian, elementwise over ``x``'s
indices — exactly what ``mu = ∂U/∂n`` means in thermodynamics.  Sums
distribute (``d/dx reduceSum(f, i) = reduceSum(df/dx, i)``), which is
exact under the same diagonal semantics.

**Numeric constants.**  Differentiation is irreducibly
constant-producing; derived trees carry ``NumericConstant`` nodes
(never authored — see the node's docstring).  A lightweight
simplifier folds constant arithmetic and eliminates identity
operations so derived trees stay small.

Non-differentiable constructs (``max``/``min`` kinks, nested
differentials, integrals, root solves, index products) raise
``VarError`` — refusing to differentiate is honest; a wrong derivative
is not.
"""

from __future__ import annotations

from backend.core.vocab import PROMOLG

from .canonical import (
    ADD, DEFINITE_INTEGRAL, EXPAND_PRODUCT, INDEX_PRESERVING_PRODUCT,
    INSTANTIATE, PARTIAL_DERIVATIVE, POWER, PRODUCT_OVER_INDEX, SOLVE_ROOT,
    SUBTRACT, SUM_OVER_INDEX, TOTAL_DERIVATIVE, Argument, Expression,
    IndexReference, NumericConstant, VariableReference, _operation,
)
from .errors import VarError

ZERO = NumericConstant("0")
ONE = NumericConstant("1")
TWO = NumericConstant("2")


def depends(argument: Argument, var_iri: str) -> bool:
    """True when ``var_iri`` occurs anywhere in ``argument``."""
    if isinstance(argument, VariableReference):
        return argument.iri == var_iri
    if isinstance(argument, (NumericConstant, IndexReference)):
        return False
    return any(depends(child, var_iri) for child in argument.arguments)


def differentiate(argument: Argument, var_iri: str) -> Argument:
    """Partial derivative of canonical ``argument`` w.r.t. ``var_iri``.

    The result is simplified on the fly.  Non-differentiable
    constructs raise ``VarError``.
    """
    if isinstance(argument, NumericConstant):
        return ZERO
    if isinstance(argument, VariableReference):
        return ONE if argument.iri == var_iri else ZERO
    if isinstance(argument, IndexReference):
        raise VarError("cannot differentiate an index reference")

    operation = argument.operation_iri
    args = argument.arguments

    if operation in (ADD, SUBTRACT):
        return _addsub(
            operation,
            differentiate(args[0], var_iri),
            differentiate(args[1], var_iri),
        )

    if operation in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        # Product rule — both operators are products; they differ only
        # in their index assertions, which the derivative inherits.
        left, right = args
        return _add(
            _product(operation, differentiate(left, var_iri), right),
            _product(operation, left, differentiate(right, var_iri)),
        )

    if operation == POWER:
        base, exponent = args
        dbase = differentiate(base, var_iri)
        if not depends(exponent, var_iri):
            if isinstance(exponent, NumericConstant):
                # c·b^(c−1)·b' — literal decrement is machinery arithmetic.
                reduced = NumericConstant(_numeric_minus_one(exponent.value))
                return _mul(
                    exponent,
                    _mul(_power(base, reduced), dbase),
                )
            # Symbolic exponent independent of x: e·b^e·inv(b)·b'
            # — stays purely symbolic where b^(e−1) is unavailable.
            return _mul(
                exponent,
                _mul(_power(base, exponent), _mul(_ufunc("inv", base), dbase)),
            )
        dexponent = differentiate(exponent, var_iri)
        if not depends(base, var_iri):
            # b constant, exponent varies: b^e · ln(b) · e'
            return _mul(
                _power(base, exponent),
                _mul(_ufunc("ln", base), dexponent),
            )
        # General: b^e · (e'·ln(b) + e·b'·inv(b))
        return _mul(
            _power(base, exponent),
            _add(
                _mul(dexponent, _ufunc("ln", base)),
                _mul(exponent, _mul(dbase, _ufunc("inv", base))),
            ),
        )

    if operation == SUM_OVER_INDEX:
        # Linearity — exact under the diagonal semantics (above).
        return Expression(
            SUM_OVER_INDEX,
            (differentiate(args[0], var_iri), args[1]),
        )

    if operation in (PRODUCT_OVER_INDEX, DEFINITE_INTEGRAL, SOLVE_ROOT,
                     INSTANTIATE, TOTAL_DERIVATIVE, PARTIAL_DERIVATIVE):
        raise VarError(
            "differentiation of %s is not supported"
            % _operation_label(operation)
        )

    # Unary functions and max/min share the canonical shape.
    name = _operation_label(operation)
    if len(args) == 1 and isinstance(args[0], (Expression, VariableReference,
                                               NumericConstant)):
        return _differentiate_ufunc(name, args[0], var_iri)
    if name in ("max", "min"):
        raise VarError(
            "max/min is not differentiable — piecewise semantics "
            "must be resolved at equation-definition level"
        )
    raise VarError(
        "differentiation: unsupported operation %s" % operation
    )


# ---------------------------------------------------------------------------
# Unary function derivatives (chain rule: outer' · inner')
# ---------------------------------------------------------------------------

def _differentiate_ufunc(name: str, arg: Argument, var_iri: str) -> Argument:
    darg = differentiate(arg, var_iri)
    if darg == ZERO:
        return ZERO

    if name in ("neg",):
        return _ufunc("neg", darg)
    if name in ("left", "right"):
        # Pass-through selectors — identity within their branch.
        return darg
    if name == "exp":
        return _mul(_ufunc("exp", arg), darg)
    if name == "ln":
        return _mul(darg, _ufunc("inv", arg))
    if name == "log":
        # d log10(x) = x' · inv(x · ln 10)
        ln10 = NumericConstant("2.302585092994046")
        return _mul(darg, _ufunc("inv", _mul(arg, ln10)))
    if name == "sin":
        return _mul(_ufunc("cos", arg), darg)
    if name == "cos":
        return _ufunc("neg", _mul(_ufunc("sin", arg), darg))
    if name == "tan":
        return _mul(darg, _ufunc("inv", _power(_ufunc("cos", arg), TWO)))
    if name == "sqrt":
        return _mul(darg, _ufunc("inv", _mul(TWO, _ufunc("sqrt", arg))))
    if name == "inv":
        # d(1/x) = −x'·inv(x²)
        return _ufunc(
            "neg", _mul(darg, _ufunc("inv", _power(arg, TWO))))
    if name == "abs":
        return _mul(_ufunc("sign", arg), darg)
    if name == "sign":
        return ZERO
    if name == "asin":
        return _mul(darg, _ufunc(
            "inv", _ufunc("sqrt", _addsub(SUBTRACT, ONE, _power(arg, TWO)))))
    if name == "acos":
        return _ufunc("neg", _mul(darg, _ufunc(
            "inv", _ufunc("sqrt", _addsub(SUBTRACT, ONE, _power(arg, TWO))))))
    if name == "atan":
        return _mul(darg, _ufunc("inv", _add(ONE, _power(arg, TWO))))
    raise VarError("differentiation: unknown unary function %s" % name)


# ---------------------------------------------------------------------------
# Simplifying constructors — constant folding and identity elimination
# ---------------------------------------------------------------------------

def _is(argument: Argument, value: str) -> bool:
    return isinstance(argument, NumericConstant) and argument.value == value


def _numeric_minus_one(value: str) -> str:
    return repr(float(value) - 1.0) if "." in value else str(int(value) - 1)


def _fold_binary(operation: str, a: NumericConstant,
                 b: NumericConstant) -> NumericConstant | None:
    try:
        x, y = float(a.value), float(b.value)
    except ValueError:
        return None
    if operation == ADD:
        result = x + y
    elif operation == SUBTRACT:
        result = x - y
    elif operation in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        result = x * y
    elif operation == POWER:
        result = x ** y
    else:
        return None
    if result == int(result):
        return NumericConstant(str(int(result)))
    return NumericConstant(repr(result))


def _addsub(operation: str, left: Argument, right: Argument) -> Argument:
    if _is(left, "0"):
        return _ufunc("neg", right) if operation == SUBTRACT else right
    if _is(right, "0"):
        return left
    if isinstance(left, NumericConstant) and isinstance(right, NumericConstant):
        folded = _fold_binary(operation, left, right)
        if folded is not None:
            return folded
    return Expression(operation, (left, right))


def _add(left: Argument, right: Argument) -> Argument:
    return _addsub(ADD, left, right)


def _product(operation: str, left: Argument, right: Argument) -> Argument:
    if _is(left, "0") or _is(right, "0"):
        return ZERO
    if _is(left, "1"):
        return right
    if _is(right, "1"):
        return left
    if isinstance(left, NumericConstant) and isinstance(right, NumericConstant):
        folded = _fold_binary(operation, left, right)
        if folded is not None:
            return folded
    return Expression(operation, (left, right))


def _mul(left: Argument, right: Argument) -> Argument:
    return _product(INDEX_PRESERVING_PRODUCT, left, right)


def _power(base: Argument, exponent: Argument) -> Argument:
    if _is(exponent, "0"):
        return ONE
    if _is(exponent, "1"):
        return base
    if _is(base, "0"):
        return ZERO
    if _is(base, "1"):
        return ONE
    if isinstance(base, NumericConstant) and isinstance(exponent, NumericConstant):
        folded = _fold_binary(POWER, base, exponent)
        if folded is not None:
            return folded
    return Expression(POWER, (base, exponent))


def _ufunc(name: str, arg: Argument) -> Argument:
    if name == "neg":
        if _is(arg, "0"):
            return ZERO
        if isinstance(arg, NumericConstant):
            try:
                value = float(arg.value)
                negated = -value
                if negated == int(negated):
                    return NumericConstant(str(int(negated)))
                return NumericConstant(repr(negated))
            except ValueError:
                pass
    return Expression(_operation(name), (arg,))


def _operation_label(operation_iri: str) -> str:
    prefix = str(PROMOLG)
    if operation_iri.startswith(prefix):
        return operation_iri[len(prefix):]
    return operation_iri
