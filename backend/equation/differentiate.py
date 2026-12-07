"""Symbolic differentiation of canonical expression trees.

Machinery for the §19 ruling: material properties are determinations
from the energy surface through differentiation, and codegen
differentiates the surface *symbolically*.  ``differentiate`` turns a
canonical tree (``canonical.py``) into its partial derivative with
respect to one variable.

Semantics
---------

**Scalar-symbol chain rule with Kronecker collapse.**  Variables are
atomic symbols regardless of index structure: ``ParDiff(f, x)`` treats
every quantity other than the differentiated component as constant —
which *is* the partial-derivative semantics.  For an indexed
differentiation variable ``x[i]`` the derivative of a bare occurrence
is the Kronecker delta ``δ``; deltas propagate linearly through the
chain rule (they stay multiplicative factors) and **collapse any
enclosing sum over a shared index** (``Σ_i δ_ik h_i = h_k``).  This is
what mixtures require: in ``Σ_i n_i ln(n_i/n_tot)`` the direct
dependence collapses the outer sum while the indirect dependence
through the normaliser ``n_tot = Σ_j n_j`` (whose derivative is 1,
not a delta) stays summed — together yielding ``mu = ln(chi)``.
Deltas that reach the top level uncollapsed are the identity diagonal
of the Jacobian and simplify to 1 — the elementwise semantics of a
bare ``dx/dx``.

Because canonical trees carry no index metadata, the caller supplies
the differentiation variable's index IRIs (``var_indices``); a scalar
variable passes an empty set and the delta machinery never engages.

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

from dataclasses import dataclass
from typing import FrozenSet, Tuple

from .canonical import (
    ADD, DEFINITE_INTEGRAL, EXPAND_PRODUCT, INDEX_PRESERVING_PRODUCT,
    INSTANTIATE, PARTIAL_DERIVATIVE, PIECEWISE, POWER, PRODUCT_OVER_INDEX,
    SOLVE_ROOT, SUBTRACT, SUM_OVER_INDEX, TOTAL_DERIVATIVE, Argument,
    Expression, IndexReference, NumericConstant, VariableReference,
    _operation,
)
from .errors import VarError

ZERO = NumericConstant("0")
ONE = NumericConstant("1")
TWO = NumericConstant("2")


@dataclass(frozen=True)
class KroneckerDelta:
    """Internal derivative token ``δ`` over a set of index IRIs.

    Never part of a finished canonical tree: it arises only at bare
    occurrences of an indexed differentiation variable and is consumed
    either by collapsing an enclosing reduction over a shared index or
    by the final diagonal resolution (uncollapsed → 1).  It is
    constant w.r.t. further differentiation.
    """
    indices: FrozenSet[str]


def depends(argument, var_iri: str) -> bool:
    """True when ``var_iri`` occurs anywhere in ``argument``."""
    if isinstance(argument, VariableReference):
        return argument.iri == var_iri
    if isinstance(argument, (NumericConstant, IndexReference, KroneckerDelta)):
        return False
    return any(depends(child, var_iri) for child in argument.arguments)


def differentiate(
    argument: Argument,
    var_iri: str,
    var_indices: FrozenSet[str] = frozenset(),
) -> Argument:
    """Partial derivative of canonical ``argument`` w.r.t. ``var_iri``.

    ``var_indices`` is the set of index IRIs the differentiation
    variable carries (empty for scalars) — the driver of the
    Kronecker-collapse semantics described in the module docstring.
    The result is simplified on the fly and contains no residual
    delta tokens.  Non-differentiable constructs raise ``VarError``.
    """
    result = _differentiate(argument, var_iri, frozenset(var_indices))
    return simplify(_resolve_diagonal(result))


def simplify(argument):
    """Rebuild a canonical tree through the simplifying constructors.

    Needed after delta resolution: an uncollapsed delta becomes 1 deep
    inside products that were built while the factor was still a
    token, so identity eliminations never fired.
    """
    if not isinstance(argument, Expression):
        return argument
    children = tuple(simplify(c) for c in argument.arguments)
    operation = argument.operation_iri
    if operation in (ADD, SUBTRACT) and len(children) == 2:
        return _addsub(operation, children[0], children[1])
    if operation in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT) \
            and len(children) == 2:
        return _product(operation, children[0], children[1])
    if operation == POWER and len(children) == 2:
        return _power(children[0], children[1])
    if len(children) == 1 and not isinstance(children[0], IndexReference):
        label = _operation_label(operation)
        if label in ("neg", "exp", "ln", "log", "sin", "cos", "tan",
                     "sqrt", "inv", "abs", "sign", "asin", "acos", "atan",
                     "left", "right"):
            return _ufunc(label, children[0])
    return Expression(operation, children)


def _differentiate(
    argument,
    var_iri: str,
    var_indices: FrozenSet[str],
):
    if isinstance(argument, KroneckerDelta):
        return ZERO
    if isinstance(argument, NumericConstant):
        return ZERO
    if isinstance(argument, VariableReference):
        if argument.iri != var_iri:
            return ZERO
        if not var_indices:
            return ONE
        return KroneckerDelta(var_indices)
    if isinstance(argument, IndexReference):
        raise VarError("cannot differentiate an index reference")

    operation = argument.operation_iri
    args = argument.arguments

    if operation in (ADD, SUBTRACT):
        return _addsub(
            operation,
            _differentiate(args[0], var_iri, var_indices),
            _differentiate(args[1], var_iri, var_indices),
        )

    if operation in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        # Product rule — both operators are products; they differ only
        # in their index assertions, which the derivative inherits.
        left, right = args
        return _add(
            _product(operation, _differentiate(left, var_iri, var_indices), right),
            _product(operation, left, _differentiate(right, var_iri, var_indices)),
        )

    if operation == POWER:
        base, exponent = args
        dbase = _differentiate(base, var_iri, var_indices)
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
        dexponent = _differentiate(exponent, var_iri, var_indices)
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
        # Distribute, then collapse delta terms against the summed
        # index: Σ_i δ_ik h_i = h_k while non-delta parts stay summed.
        index = args[1]
        if not isinstance(index, IndexReference):
            raise VarError("reduceSum argument must be an index reference")
        body = _differentiate(args[0], var_iri, var_indices)
        return _collapse_sum(body, index.iri)

    if operation == PIECEWISE:
        # Branch-wise (R-EQ-19): the sign of the condition selects the
        # branch, so the condition itself passes through
        # undifferentiated and the breakpoint jump contributes no
        # term.  The elementwise kink stays visible in the derived
        # tree.  Note: a Kronecker delta inside a piecewise that sits
        # within an index reduction is NOT collapsed — the mixed
        # branch-sum is inexpressible in this algebra, so the
        # nonlinear-position refusal fires (honest, not wrong).
        dbelow = _differentiate(args[1], var_iri, var_indices)
        dabove = _differentiate(args[2], var_iri, var_indices)
        if dbelow == ZERO and dabove == ZERO:
            return ZERO
        return Expression(PIECEWISE, (args[0], dbelow, dabove))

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
        return _differentiate_ufunc(name, args[0], var_iri, var_indices)
    if name in ("max", "min"):
        raise VarError(
            "max/min is not differentiable — spell the branch "
            "selection explicitly as piecewise(cond, below, above) "
            "(R-EQ-18), which differentiates branch-wise"
        )
    raise VarError(
        "differentiation: unsupported operation %s" % operation
    )


# ---------------------------------------------------------------------------
# Kronecker collapse and diagonal resolution
# ---------------------------------------------------------------------------

def _additive_terms(argument):
    """Flatten a top-level Add/Subtract chain into signed terms.

    Returns a list of ``(sign, term)`` with ``sign`` +1/-1.  Non-additive
    arguments yield a single positive term.
    """
    if isinstance(argument, Expression) and argument.operation_iri in (
            ADD, SUBTRACT):
        left = _additive_terms(argument.arguments[0])
        right = _additive_terms(argument.arguments[1])
        if argument.operation_iri == SUBTRACT:
            right = [(-sign, term) for sign, term in right]
        return left + right
    if isinstance(argument, Expression) and _operation_label(
            argument.operation_iri) == "neg" and len(argument.arguments) == 1:
        # neg is linear — the additive structure shows through.
        return [(-sign, term)
                for sign, term in _additive_terms(argument.arguments[0])]
    return [(1, argument)]


def _delta_covering(term, index_iri: str):
    """The KroneckerDelta in ``term`` covering ``index_iri``, else None.

    The delta must sit in multiplicative positions only — a delta inside
    a nonlinear position (ufunc argument, exponent) means the collapse
    algebra does not apply and we refuse honestly.
    """
    if isinstance(term, KroneckerDelta):
        return term if index_iri in term.indices else None
    if isinstance(term, Expression):
        if term.operation_iri in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT,
                                  ADD, SUBTRACT) or _operation_label(
                term.operation_iri) in ("neg", "left", "right"):
            found = None
            for child in term.arguments:
                hit = _delta_covering(child, index_iri)
                if hit is not None:
                    if found is not None:
                        raise VarError(
                            "differentiation: multiple deltas over the same "
                            "index in one term — cannot collapse"
                        )
                    found = hit
            return found
        if _contains_delta(term, index_iri):
            raise VarError(
                "differentiation: Kronecker delta in nonlinear position — "
                "collapse algebra does not apply"
            )
    return None


def _contains_delta(argument, index_iri: str) -> bool:
    if isinstance(argument, KroneckerDelta):
        return index_iri in argument.indices
    if isinstance(argument, Expression):
        return any(_contains_delta(child, index_iri)
                   for child in argument.arguments)
    return False


def _strip_delta(term, index_iri: str):
    """Remove the delta factor covering ``index_iri`` from ``term``.

    Multiplicative collapse: ``δ·h`` collapses to ``h`` with the summed
    index now bound to the differentiation component.  The index is
    removed from the delta's covering set; an empty set means the delta
    is fully consumed (factor 1).
    """
    if isinstance(term, KroneckerDelta):
        remaining = term.indices - {index_iri}
        if not remaining:
            return ONE
        return KroneckerDelta(remaining)
    if isinstance(term, Expression) and term.operation_iri in (
            INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        stripped = tuple(
            _strip_delta(child, index_iri) if _contains_delta(child, index_iri)
            else child
            for child in term.arguments
        )
        return _product(term.operation_iri, stripped[0], stripped[1])
    if isinstance(term, Expression) and _operation_label(
            term.operation_iri) in ("neg", "left", "right") \
            and len(term.arguments) == 1:
        # Linear positions — the delta propagates through unchanged.
        return Expression(
            term.operation_iri,
            (_strip_delta(term.arguments[0], index_iri),),
        )
    return term


def _rebuild_sum(terms):
    """Reassemble signed terms into an Add/Subtract chain."""
    result = None
    for sign, term in terms:
        if term == ZERO:
            continue
        if result is None:
            if sign < 0:
                result = _ufunc("neg", term)
            else:
                result = term
        elif sign < 0:
            result = _addsub(SUBTRACT, result, term)
        else:
            result = _add(result, term)
    return result if result is not None else ZERO


def _distribute(term):
    """Expand products over additive factors — exact algebra.

    Needed before the collapse split: in ``h·(δ·a + b)`` the delta is
    hidden inside a product factor; only after distribution does the
    additive structure surface so direct and indirect parts separate.
    Distribution along product chains and through the linear ``neg``
    only — ufunc arguments and exponents are untouched.
    """
    if not isinstance(term, Expression):
        return term
    operation = term.operation_iri
    if operation in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        left = _distribute(term.arguments[0])
        right = _distribute(term.arguments[1])
        lt = _additive_terms(left)
        rt = _additive_terms(right)
        if len(lt) == 1 and len(rt) == 1:
            sign = lt[0][0] * rt[0][0]
            product = _product(operation, lt[0][1], rt[0][1])
            return product if sign > 0 else _ufunc("neg", product)
        terms = [
            (sl * sr, _product(operation, l, r))
            for sl, l in lt for sr, r in rt
        ]
        return _rebuild_sum(terms)
    if operation in (ADD, SUBTRACT):
        return _addsub(
            operation,
            _distribute(term.arguments[0]),
            _distribute(term.arguments[1]),
        )
    if _operation_label(operation) == "neg" and len(term.arguments) == 1:
        return _ufunc("neg", _distribute(term.arguments[0]))
    return term


def _collapse_sum(body, index_iri: str):
    """Distribute a reduction over the derivative, collapsing deltas.

    ``Σ_i (δ_ik·h_i + r_i)`` becomes ``h_k + Σ_i r_i``: terms carrying a
    delta over the summed index drop the sum (the index is bound to the
    differentiated component), everything else stays summed.
    """
    body = _distribute(body)
    direct = []
    indirect = []
    for sign, term in _additive_terms(body):
        if term == ZERO:
            continue
        delta = _delta_covering(term, index_iri)
        if delta is not None:
            direct.append((sign, _strip_delta(term, index_iri)))
        else:
            indirect.append((sign, term))

    parts = []
    if direct:
        parts.append((1, _rebuild_sum(direct)))
    if indirect:
        parts.append((1, Expression(
            SUM_OVER_INDEX,
            (_rebuild_sum(indirect), IndexReference(index_iri)),
        )))
    if not parts:
        return ZERO
    return _rebuild_sum(parts)


def _resolve_diagonal(argument):
    """Replace uncollapsed deltas with 1 — the Jacobian's identity diagonal.

    A delta reaching the top level means the differentiated variable's
    component appears outside any reduction over its indices, so the
    partial derivative of ``x_k`` w.r.t. ``x_k`` is simply 1.
    """
    if isinstance(argument, KroneckerDelta):
        return ONE
    if isinstance(argument, Expression):
        return Expression(
            argument.operation_iri,
            tuple(_resolve_diagonal(child) for child in argument.arguments),
        )
    return argument


# ---------------------------------------------------------------------------
# Unary function derivatives (chain rule: outer' · inner')
# ---------------------------------------------------------------------------

def _differentiate_ufunc(
    name: str,
    arg,
    var_iri: str,
    var_indices: FrozenSet[str],
):
    darg = _differentiate(arg, var_iri, var_indices)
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
