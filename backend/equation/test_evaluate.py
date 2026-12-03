import pytest

from .canonical import (
    PARTIAL_DERIVATIVE, Expression, NumericConstant, VariableReference,
    from_checked,
)
from .checker import check
from .errors import VarError
from .evaluate import (
    definitions_from_equations, evaluate_pardiffs, substitute,
)
from .parser import parse
from .test_checker import _space

RHO = "http://promo.example/var/rho"
M = "http://promo.example/var/M"
NVAR = "http://promo.example/var/N"
ONE = "http://promo.example/var/one"
SPECIES = "http://promo.example/index/N"


def _canonical(source):
    space = _space()
    return from_checked(check(parse(source), space), space)


def test_substitute_inlines_definition():
    defs = {M: _canonical("one + one")}
    result = substitute(VariableReference(M), defs)
    assert isinstance(result, Expression)


def test_substitute_recurses_through_chains():
    defs = {
        M: _canonical("one + one"),
        ONE: VariableReference(NVAR),
    }
    result = substitute(VariableReference(M), defs)
    # M → one+one → N+N
    assert result == Expression(
        result.operation_iri,
        (VariableReference(NVAR), VariableReference(NVAR)),
    )


def test_terminal_variables_untouched():
    assert substitute(VariableReference(RHO), {}) == VariableReference(RHO)


def test_circular_definition_raises():
    defs = {M: VariableReference(ONE), ONE: VariableReference(M)}
    with pytest.raises(VarError, match="circular"):
        substitute(VariableReference(M), defs)


def test_evaluate_simple_pardiff():
    # U := N * N (species-indexed); ParDiff(U, N) should evaluate to
    # the sum rule derivative — no PartialDerivative nodes survive.
    defs = {NVAR: None}  # placeholder — U defined below
    energy = _canonical("N * N")
    defs = {"http://promo.example/var/U": energy}
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference("http://promo.example/var/U"),
         VariableReference(NVAR)),
    )
    result = evaluate_pardiffs(
        tree, defs, lambda iri: frozenset({SPECIES}) if iri == NVAR
        else frozenset())
    assert not isinstance(result, Expression) \
        or result.operation_iri != PARTIAL_DERIVATIVE
    # d(N·N)/dN = 1·N + N·1 = 2·N folded — contains N, no partial
    assert "PartialDerivative" not in repr(result)


def test_undefined_surface_passes_through_as_notation():
    # ParDiff(H, n) where H has no defining equation in scope is
    # opaque notation — the sanctioned instantiation-data workflow.
    # It must NOT silently differentiate to zero.
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference(M), VariableReference(NVAR)),
    )
    result = evaluate_pardiffs(tree, {})
    assert isinstance(result, Expression)
    assert result.operation_iri == PARTIAL_DERIVATIVE


def test_non_bare_wrt_raises():
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference(M), _canonical("M + M")),
    )
    with pytest.raises(VarError, match="bare variable"):
        evaluate_pardiffs(tree, {})


def test_nested_undefined_differential_raises():
    # With no definitions the inner ParDiff passes through as notation,
    # so the outer surface still contains a differential — honest
    # refusal rather than a guess.
    inner = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference(M), VariableReference(M)),
    )
    outer = Expression(
        PARTIAL_DERIVATIVE,
        (inner, VariableReference(M)),
    )
    with pytest.raises(VarError, match="nested"):
        evaluate_pardiffs(outer, {})


def test_nested_evaluable_differential_evaluates():
    # When the surface IS defined, bottom-up evaluation handles
    # nesting naturally: d/dM of d(M²)/dM = d(2M)/dM = 2.
    defs = {"http://promo.example/var/U": _canonical("M * M")}
    inner = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference("http://promo.example/var/U"),
         VariableReference(M)),
    )
    outer = Expression(
        PARTIAL_DERIVATIVE,
        (inner, VariableReference(M)),
    )
    # outer surface is a bare expression (not a variable reference),
    # so it substitutes to the evaluated inner derivative directly
    result = evaluate_pardiffs(outer, defs)
    assert result == NumericConstant("2")


def test_differential_in_definition_chain_raises():
    # A definition that itself contains an unevaluated differential
    # (here TotalDiff, which evaluate_pardiffs does not rewrite) is
    # an honest refusal.
    from .canonical import TOTAL_DERIVATIVE
    defs = {"http://promo.example/var/U": Expression(
        TOTAL_DERIVATIVE,
        (VariableReference(M), VariableReference(M)),
    )}
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference("http://promo.example/var/U"),
         VariableReference(M)),
    )
    with pytest.raises(VarError, match="differential"):
        evaluate_pardiffs(tree, defs)


def test_result_validates():
    from .canonical import validate_expression
    energy = _canonical("N * N")
    defs = {"http://promo.example/var/U": energy}
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference("http://promo.example/var/U"),
         VariableReference(NVAR)),
    )
    result = evaluate_pardiffs(tree, defs)
    assert validate_expression(result) is result


def test_definitions_from_equations_inverts_keys():
    trees = {"eq/1": VariableReference(M)}
    defs = definitions_from_equations(trees, lambda eq: "var/x")
    assert defs == {"var/x": VariableReference(M)}


def test_ideal_mixing_end_to_end_numerically():
    # The full §19 pipeline: U_mix defined symbolically, mu derived
    # by evaluation — matches ln(chi) numerically.
    import numpy as np
    from .test_differentiate import _evaluate
    energy = _canonical("reduceSum(N * ln(N * inv(reduceSum(N, N))), N)")
    defs = {"http://promo.example/var/U": energy}
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference("http://promo.example/var/U"),
         VariableReference(NVAR)),
    )
    result = evaluate_pardiffs(
        tree, defs, lambda iri: frozenset({SPECIES}) if iri == NVAR
        else frozenset())
    rng = np.random.default_rng(7)
    n = rng.uniform(0.5, 2.0, size=4)
    symbolic = _evaluate(result, {NVAR: n})
    chi = n / n.sum()
    assert np.allclose(symbolic, np.log(chi), rtol=1e-9, atol=1e-9)
