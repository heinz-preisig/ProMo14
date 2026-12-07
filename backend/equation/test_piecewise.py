"""Regression tests for the piecewise-expression construct (R-EQ-18/19).

The construct: ``piecewise(cond, below, above)`` — binary, sign-keyed
(``cond < 0`` → ``below``, ``cond >= 0`` → ``above``), elementwise over
the conformant index structure, branches conforming in units and
indices, evaluated eagerly in codegen and differentiated branch-wise.
"""

import numpy as np
import pytest

from .canonical import (
    ADD, INDEX_PRESERVING_PRODUCT, PIECEWISE, SUBTRACT, SUM_OVER_INDEX,
    Expression, IndexReference, NumericConstant, VariableReference,
    from_checked, operation_arguments, to_source, to_syntax,
)
from .checker import check
from .codegen import render
from .compile_space import CompileSpace, Index, Variable
from .differentiate import differentiate
from .errors import IndexStructureError, UnitError, VarError
from .parser import parse
from .syntax import Piecewise, Var
from .units import Units
from .unparse import node_source

T = "http://promo.example/index/T"
N = "http://promo.example/index/N"

RHO = "http://promo.example/var/rho"
RHO2 = "http://promo.example/var/rho2"
CNC = "http://promo.example/var/c"
THR = "http://promo.example/var/thresh"
VEL = "http://promo.example/var/v"
XT = "http://promo.example/var/x"
RHO0 = "http://promo.example/var/rho0"


def _space():
    """rho[N], rho2[N] (same units), c[N] dimensionless, thresh scalar,
    v[N] velocity, x[t] — enough for conformance and broadcast cases."""
    t_idx = Index(iri=T, label="time", network="root",
                  aliases={"internal_code": "t"})
    n_idx = Index(iri=N, label="species", network="thermo",
                  aliases={"internal_code": "N"})

    def var(iri, iid, label, units, idx, type="state"):
        return Variable(iri=iri, internal_id=iid, label=label,
                        network="thermo", type=type, units=units,
                        index_structures=idx)

    variables = {v.iri: v for v in [
        var(RHO, "V_1", "rho", Units(mass=1, length=-3), [N]),
        var(RHO2, "V_2", "rho2", Units(mass=1, length=-3), [N]),
        var(CNC, "V_3", "c", Units(), [N]),
        var(THR, "V_4", "thresh", Units(), [], type="parameter"),
        var(VEL, "V_5", "v", Units(length=1, time=-1), [N]),
        var(XT, "V_6", "x", Units(mass=1, length=-3), [T]),
        var(RHO0, "V_7", "rho0", Units(mass=1, length=-3), [],
            type="parameter"),
    ]}
    indices = {i.iri: i for i in [t_idx, n_idx]}
    return CompileSpace(
        variables, indices,
        variable_definition_network="thermo",
        expression_definition_network="thermo",
    )


def _checked(text, space=None):
    space = space or _space()
    return check(parse(text), space), space


# -- parser / unparse --------------------------------------------------------

def test_parse_piecewise_node():
    tree = parse("piecewise(c - thresh, rho, rho2)")
    assert isinstance(tree, Piecewise)
    assert isinstance(tree.cond, type(tree.cond))
    assert isinstance(tree.below, Var)
    assert isinstance(tree.above, Var)


def test_parse_piecewise_nests():
    # n-ary regime stitching is spelled by nesting (R-EQ-18).
    tree = parse("piecewise(c, rho, piecewise(c - thresh, rho2, rho))")
    assert isinstance(tree, Piecewise)
    assert isinstance(tree.above, Piecewise)


def test_unparse_roundtrip():
    text = "piecewise( c - thresh, rho, rho2 )"
    assert node_source(parse(text)) == text


# -- checker (R-EQ-18 conformance) -------------------------------------------

def test_check_branch_units_conform():
    checked, _ = _checked("piecewise(c - thresh, rho, rho2)")
    assert checked.units == Units(mass=1, length=-3)
    assert checked.indices == [N]


def test_check_branch_unit_mismatch_raises():
    with pytest.raises(UnitError):
        _checked("piecewise(c - thresh, rho, v)")


def test_check_index_mismatch_raises():
    # rho[N] vs x[t] — same units, non-scalar operands with different
    # index sets.
    with pytest.raises(IndexStructureError):
        _checked("piecewise(c - thresh, rho, x)")


def test_check_scalar_branch_broadcasts():
    # A scalar operand spreads elementwise over the indexed structure —
    # same broadcast semantics as Add.
    checked, _ = _checked("piecewise(c - thresh, rho, rho0)")
    assert checked.indices == [N]


def test_check_condition_units_unconstrained():
    # The condition's sign is invariant under positive unit scaling —
    # a unit-carrying condition is legal.
    checked, _ = _checked("piecewise(v, rho, rho2)")
    assert checked.indices == [N]


def test_check_incidence_unions_all_operands():
    checked, _ = _checked("piecewise(c - thresh, rho, rho2)")
    assert checked.incidence == frozenset({RHO, RHO2, CNC, THR})


def test_check_all_scalar_piecewise():
    checked, _ = _checked("piecewise(thresh, thresh, thresh)")
    assert checked.indices == []


# -- canonical roundtrip -----------------------------------------------------

def test_canonical_signature():
    assert operation_arguments(PIECEWISE) == (
        "expression", "expression", "expression")


def test_canonical_roundtrip_source_stable():
    space = _space()
    checked = check(parse("piecewise(c - thresh, rho, rho2)"), space)
    canon = from_checked(checked, space)
    assert isinstance(canon, Expression)
    assert canon.operation_iri == PIECEWISE
    assert len(canon.arguments) == 3
    regenerated = to_source(canon, space)
    # re-parse + re-check + re-canonicalise lands on the same tree
    again = from_checked(check(parse(regenerated), space), space)
    assert again == canon


def test_canonical_to_syntax_roundtrip():
    space = _space()
    checked = check(parse("piecewise(c - thresh, rho, rho2)"), space)
    canon = from_checked(checked, space)
    syntax = to_syntax(canon, space)
    assert isinstance(syntax, Piecewise)


# -- differentiation (R-EQ-19 branch-wise) -----------------------------------

def _v(iri):
    return VariableReference(iri)


def test_differentiate_branchwise():
    # d/dx piecewise(cond, a*x, b) = piecewise(cond, a, 0) — the
    # condition passes through verbatim, undifferentiated.
    x, a, b, cond = _v("x"), _v("a"), _v("b"), _v("cond")
    tree = Expression(PIECEWISE, (
        cond,
        Expression(INDEX_PRESERVING_PRODUCT, (a, x)),
        b,
    ))
    result = differentiate(tree, "x")
    assert isinstance(result, Expression)
    assert result.operation_iri == PIECEWISE
    assert result.arguments[0] == cond  # verbatim, not differentiated
    assert result.arguments[1] == a     # d(a*x)/dx = a
    assert result.arguments[2] == NumericConstant("0")


def test_differentiate_condition_not_differentiated():
    # Even when the differentiation variable occurs in the CONDITION,
    # the condition is carried verbatim — the x inside it does NOT
    # become 1; only the branches differentiate.
    x, a, t = _v("x"), _v("a"), _v("t")
    cond = Expression(SUBTRACT, (x, t))
    tree = Expression(PIECEWISE, (
        cond,
        Expression(INDEX_PRESERVING_PRODUCT, (a, x)),
        x,
    ))
    result = differentiate(tree, "x")
    assert isinstance(result, Expression)
    assert result.operation_iri == PIECEWISE
    assert result.arguments[0] == cond  # verbatim — x inside unchanged
    assert result.arguments[1] == a
    assert result.arguments[2] == NumericConstant("1")


def test_differentiate_independent_branches_zero():
    x, a, b, cond = _v("x"), _v("a"), _v("b"), _v("cond")
    tree = Expression(PIECEWISE, (cond, a, b))
    assert differentiate(tree, "x") == NumericConstant("0")


def test_differentiate_delta_in_reduction_refuses():
    # A Kronecker delta inside a piecewise sitting within an index
    # reduction cannot collapse (the mixed branch-sum is
    # inexpressible) — the honest nonlinear-position refusal fires
    # instead of a wrong derivative.
    x, y, cond = _v("x"), _v("y"), _v("cond")
    body = Expression(PIECEWISE, (cond, x, y))
    tree = Expression(SUM_OVER_INDEX, (body, IndexReference(N)))
    with pytest.raises(VarError, match="nonlinear"):
        differentiate(tree, "x", frozenset({N}))


def test_differentiate_bare_piecewise_resolves_diagonal():
    # Outside any reduction the delta resolves to the Jacobian's
    # identity diagonal — the elementwise reading.
    x, y, cond = _v("x"), _v("y"), _v("cond")
    tree = Expression(PIECEWISE, (cond, x, y))
    result = differentiate(tree, "x", frozenset({N}))
    assert isinstance(result, Expression)
    assert result.operation_iri == PIECEWISE
    assert result.arguments[1] == NumericConstant("1")


# -- codegen ------------------------------------------------------------------

def gen(text, target, space=None):
    checked, space = _checked(text, space)
    return render(checked, space, target)


def test_codegen_python():
    assert gen("piecewise(c - thresh, rho, rho2)", "python") == \
        "np.where((V_3 - V_4) >= 0, V_2, V_1)"


def test_codegen_julia():
    assert gen("piecewise(c - thresh, rho, rho2)", "julia") == \
        "ifelse.((V_3 - V_4) .>= 0, V_2, V_1)"


def test_codegen_matlab():
    assert gen("piecewise(c - thresh, rho, rho2)", "matlab") == \
        "promo_piecewise(V_3 - V_4, V_1, V_2)"


def test_codegen_latex_cases():
    out = gen("piecewise(c - thresh, rho, rho2)", "latex")
    assert "\\begin{cases}" in out
    assert "< 0" in out and "\\geq 0" in out


def test_codegen_python_numeric_selection():
    """The emitted numpy form selects elementwise by sign — the eager
    sign-mask semantics of R-EQ-19: negative → below, zero and
    positive → above."""
    expr = gen("piecewise(c - thresh, rho, rho2)", "python")
    namespace = {
        "np": np,
        "V_1": np.array([1.0, 2.0, 3.0]),     # below values
        "V_2": np.array([10.0, 20.0, 30.0]),  # above values
        "V_3": np.array([-1.0, 0.5, 0.0]),    # c
        "V_4": 0.0,                           # thresh
    }
    result = eval(expr, namespace)
    # c-thresh = [-1, +0.5, 0] → [below, above, above] (zero → above)
    np.testing.assert_array_equal(result, [1.0, 20.0, 30.0])


def test_codegen_python_scalar_broadcast():
    """A scalar branch spreads over the indexed structure."""
    expr = gen("piecewise(c - thresh, rho, rho0)", "python")
    namespace = {
        "np": np,
        "V_1": np.array([1.0, 2.0]),   # rho (below)
        "V_3": np.array([-1.0, 1.0]),  # c
        "V_4": 0.5,                    # thresh
        "V_7": 7.0,                    # rho0 scalar (above)
    }
    result = eval(expr, namespace)
    # c-thresh = [-1.5, +0.5] → [below, above] = [rho[0], rho0].
    np.testing.assert_array_equal(result, [1.0, 7.0])
