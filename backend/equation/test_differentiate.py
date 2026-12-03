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


# ---------------------------------------------------------------------------
# Indexed differentiation — Kronecker collapse semantics
# ---------------------------------------------------------------------------

SPECIES_INDEX = "http://promo.example/index/N"


def _diff_indexed(source, var_iri, indices):
    return differentiate(_canonical(source), var_iri, frozenset(indices))


def _no_delta(tree):
    from backend.equation.differentiate import KroneckerDelta
    if isinstance(tree, KroneckerDelta):
        return False
    if isinstance(tree, Expression):
        return all(_no_delta(c) for c in tree.arguments)
    return True


def test_indexed_bare_variable_resolves_to_one():
    # dx_k/dx_k — the uncollapsed delta is the identity diagonal → 1
    assert _diff_indexed("rho", RHO, {SPECIES_INDEX}) == ONE


def test_sum_collapse_direct_dependence():
    # d/drho[S] reduceSum(rho * v, S): the delta collapses the sum,
    # leaving the cofactor v — no reduction survives.
    result = _diff_indexed("reduceSum(rho * v, N)", RHO, {SPECIES_INDEX})
    assert result == VariableReference("http://promo.example/var/v")


def test_normaliser_derivative_is_one():
    # d/dN[S] reduceSum(N, S): inner collapse of the bare occurrence
    # gives exactly 1 — the rank-one normaliser response.
    result = _diff_indexed("reduceSum(N, N)", NVAR, {SPECIES_INDEX})
    assert result == ONE


def test_ideal_mixing_structure():
    # The mixture benchmark: U_mix = Σ n·ln(n/Σn).  The derivative
    # must combine the collapsed direct part with the summed indirect
    # (rank-one) part — and carry no residual delta tokens.
    from .canonical import SUM_OVER_INDEX, validate_expression
    source = "reduceSum(N * ln(N * inv(reduceSum(N, N))), N)"
    result = _diff_indexed(source, NVAR, {SPECIES_INDEX})
    assert validate_expression(result) is result
    assert _no_delta(result)
    # Both parts present: a collapsed elementwise piece (ln term) and
    # a surviving reduction (the indirect normaliser response).
    text = repr(result)
    assert "ln" in text
    assert SUM_OVER_INDEX in text


def test_scalar_and_indexed_agree_without_reductions():
    # Outside reductions the indexed derivative reduces to the
    # elementwise diagonal — same tree as the scalar treatment.
    scalar = _diff("rho * M", RHO)
    indexed = _diff_indexed("rho * M", RHO, {SPECIES_INDEX})
    assert scalar == indexed


# ---------------------------------------------------------------------------
# Numerical verification against finite differences
# ---------------------------------------------------------------------------

def _evaluate(tree, env):
    """Tiny numeric evaluator for canonical trees (numpy vectorised)."""
    import numpy as np
    from .canonical import (
        ADD, EXPAND_PRODUCT, INDEX_PRESERVING_PRODUCT, POWER, SUBTRACT,
        SUM_OVER_INDEX,
    )
    if isinstance(tree, NumericConstant):
        return float(tree.value)
    if isinstance(tree, VariableReference):
        return env[tree.iri]
    args = tree.arguments
    if tree.operation_iri == ADD:
        return _evaluate(args[0], env) + _evaluate(args[1], env)
    if tree.operation_iri == SUBTRACT:
        return _evaluate(args[0], env) - _evaluate(args[1], env)
    if tree.operation_iri in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        return _evaluate(args[0], env) * _evaluate(args[1], env)
    if tree.operation_iri == POWER:
        return _evaluate(args[0], env) ** _evaluate(args[1], env)
    if tree.operation_iri == SUM_OVER_INDEX:
        return np.sum(_evaluate(args[0], env))
    label = tree.operation_iri.rsplit("#", 1)[-1]
    value = _evaluate(args[0], env)
    if label == "ln":
        return np.log(value)
    if label == "exp":
        return np.exp(value)
    if label == "inv":
        return 1.0 / value
    if label == "neg":
        return -value
    if label == "sqrt":
        return np.sqrt(value)
    raise AssertionError("evaluator: unsupported " + label)


def test_ideal_mixing_matches_finite_differences():
    # THE mixture correctness proof: d/dn_k Σ n ln(n/Σn) evaluated
    # numerically must match finite differences of the original
    # expression for every species component k.
    import numpy as np
    source = "reduceSum(N * ln(N * inv(reduceSum(N, N))), N)"
    tree = _canonical(source)
    derivative = _diff_indexed(source, NVAR, {SPECIES_INDEX})

    rng = np.random.default_rng(42)
    n = rng.uniform(0.5, 2.0, size=4)
    eps = 1e-7

    def energy(vec):
        return _evaluate(tree, {NVAR: vec})

    numeric = np.array([
        (energy(n + eps * np.eye(4)[k]) - energy(n - eps * np.eye(4)[k]))
        / (2 * eps)
        for k in range(4)
    ])
    symbolic = _evaluate(derivative, {NVAR: n})
    assert np.allclose(symbolic, numeric, rtol=1e-5, atol=1e-7), (
        symbolic, numeric)

    # And the physically expected closed form: mu_k = ln(chi_k)
    chi = n / n.sum()
    assert np.allclose(symbolic, np.log(chi), rtol=1e-9, atol=1e-9), (
        symbolic, np.log(chi))
