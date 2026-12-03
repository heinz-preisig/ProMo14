import pytest

from .canonical import (
    ADD, INDEX_PRESERVING_PRODUCT, POWER, SUBTRACT, Expression,
    NumericConstant, VariableReference, from_checked,
)
from .checker import check
from .differentiate import ONE, ZERO, depends, differentiate
from .errors import VarError
from .parser import parse
from .test_checker import _space

RHO = "http://promo.example/var/rho"
X = "http://promo.example/var/x"
M = "http://promo.example/var/M"
ONE_VAR = "http://promo.example/var/one"


def _canonical(source):
    space = _space()
    return from_checked(check(parse(source), space), space)


def _diff(source, var_iri):
    return differentiate(_canonical(source), var_iri)


def test_bare_variable_derivative_is_one():
    assert _diff("rho", RHO) == ONE


def test_independent_variable_derivative_is_zero():
    assert _diff("rho", X) == ZERO


def test_sum_distributes():
    result = _diff("rho + rho", RHO)
    # 1 + 1 folds to 2
    assert result == NumericConstant("2")


def test_subtract_rule():
    result = _diff("rho - rho", RHO)
    # 1 − 1 folds to 0
    assert result == ZERO


def test_product_rule():
    result = _diff("rho * M", RHO)
    # M·1 + rho·0 → M
    assert result == VariableReference(M)


NVAR = "http://promo.example/var/N"


def test_power_symbolic_exponent():
    # Exponents are symbolic in authored equations; verify the
    # symbolic-exponent form e·b^e·inv(b)·b'.
    result = _diff("N ^ one", NVAR)
    assert isinstance(result, Expression)
    assert result.operation_iri == INDEX_PRESERVING_PRODUCT


def test_power_constant_base():
    # one^N wrt N: one^N · ln(one) · 1
    result = _diff("one ^ N", NVAR)
    assert isinstance(result, Expression)
    assert result.operation_iri == INDEX_PRESERVING_PRODUCT


def test_chain_rule_exp():
    result = _diff("exp(N)", NVAR)
    # exp(N) · 1 → exp(N)
    assert isinstance(result, Expression)
    inner = result
    assert inner.arguments[0] == VariableReference(NVAR)


def test_chain_rule_ln():
    # ln is dimensionless-only; use dimensionless N
    result = _diff("ln(N * N)", "http://promo.example/var/N")
    assert isinstance(result, Expression)
    assert result.operation_iri == INDEX_PRESERVING_PRODUCT


def test_sqrt_produces_two():
    result = _diff("sqrt(N)", "http://promo.example/var/N")
    # 1 · inv(2 · sqrt(N)) — the 2 is a machinery NumericConstant
    text = repr(result)
    assert "2" in text


def test_inv_rule():
    result = _diff("inv(N)", "http://promo.example/var/N")
    # neg(1 · inv(N^2)) → neg(inv(N^2))
    assert isinstance(result, Expression)


def test_reduce_sum_distributes():
    result = _diff("reduceSum(rho * v, N)", RHO)  # contraction over shared N
    from .canonical import SUM_OVER_INDEX
    assert isinstance(result, Expression)
    assert result.operation_iri == SUM_OVER_INDEX


def test_max_not_differentiable():
    with pytest.raises(VarError, match="not differentiable"):
        _diff("max(rho, rho)", RHO)


def test_nested_pardiff_not_differentiable():
    with pytest.raises(VarError, match="not supported"):
        _diff("ParDiff(rho, rho)", RHO)


def test_integral_not_differentiable():
    with pytest.raises(VarError, match="not supported"):
        _diff("Integral(M :: M in [one, one])", RHO)


def test_depends():
    tree = _canonical("rho * x")
    assert depends(tree, RHO)
    assert depends(tree, X)
    assert not depends(tree, M)


def test_constant_folding_independent_expression():
    # Differentiating an expression with no occurrence yields plain 0
    assert _diff("M * one", RHO) == ZERO


def test_second_derivative_power_coefficient():
    # d²/drho² of rho^M: first derivative introduces inv(rho);
    # the machinery stays sound — verify it differentiates again.
    first = _diff("N ^ one", NVAR)
    second = differentiate(first, NVAR)
    assert isinstance(second, (Expression, NumericConstant))


def test_derived_tree_validates():
    from .canonical import validate_expression
    result = _diff("sqrt(N) + ln(N)", "http://promo.example/var/N")
    # units: sqrt(N)+ln(N) — both dimensionless, valid
    assert validate_expression(result) is result
