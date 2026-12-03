"""Tests for ``backend/equation/checker.py``."""

from .checker import check
from .compile_space import CompileSpace, Index, Variable
from .errors import IndexStructureError, UnitError, VarError
from .parser import parse
from .units import Units


def _space():
    """Tiny compile context used by the parser's test suite plus density/rate."""
    t_idx = Index(
        iri="http://promo.example/index/T",
        label="time",
        network="root",
        index_class="index",
        aliases={"internal_code": "t"},
    )
    n_idx = Index(
        iri="http://promo.example/index/N",
        label="species",
        network="thermo",
        index_class="index",
        aliases={"internal_code": "N"},
    )
    dx_idx = Index(
        iri="http://promo.example/index/dx",
        label="differential_space",
        network="thermo",
        index_class="index",
        aliases={"internal_code": "dx"},
    )

    rho = Variable(
        iri="http://promo.example/var/rho",
        internal_id="V_1",
        label="rho",
        network="thermo",
        type="state",
        units=Units(mass=1, length=-3),
        index_structures=[n_idx.iri],
    )
    v = Variable(
        iri="http://promo.example/var/v",
        internal_id="V_2",
        label="v",
        network="thermo",
        type="state",
        units=Units(length=1, time=-1),
        index_structures=[n_idx.iri],
    )
    M = Variable(
        iri="http://promo.example/var/M",
        internal_id="V_3",
        label="M",
        network="thermo",
        type="state",
        units=Units(mass=1),
        index_structures=[],
    )
    N = Variable(
        iri="http://promo.example/var/N",
        internal_id="V_4",
        label="N",
        network="thermo",
        type="state",
        units=Units(),
        index_structures=[n_idx.iri],
    )
    x = Variable(
        iri="http://promo.example/var/x",
        internal_id="V_5",
        label="x",
        network="thermo",
        type="state",
        units=Units(length=1),
        index_structures=[t_idx.iri],
    )
    A = Variable(
        iri="http://promo.example/var/A",
        internal_id="V_6",
        label="A",
        network="thermo",
        type="state",
        units=Units(mass=1, length=2, time=-2),
        index_structures=[n_idx.iri],
    )
    rhoT = Variable(
        iri="http://promo.example/var/rhoT",
        internal_id="V_7",
        label="rhoT",
        network="thermo",
        type="state",
        units=Units(mass=1, length=-3),
        index_structures=[t_idx.iri],
    )
    one = Variable(
        iri="http://promo.example/var/one",
        internal_id="V_8",
        label="one",
        network="thermo",
        type="constant",
        units=Units(),
        index_structures=[],
    )

    variables = {v.iri: v for v in [rho, v, M, N, x, A, rhoT, one]}
    indices = {i.iri: i for i in [t_idx, n_idx, dx_idx]}
    return CompileSpace(
        variables,
        indices,
        variable_definition_network="thermo",
        expression_definition_network="thermo",
    )


def test_simple_var():
    space = _space()
    node = parse("rho")
    c = check(node, space)
    assert c.units == Units(mass=1, length=-3)
    assert c.indices == ["http://promo.example/index/N"]


def test_add_compatible():
    space = _space()
    node = parse("rho + rho")
    c = check(node, space)
    assert c.units == Units(mass=1, length=-3)
    assert c.indices == ["http://promo.example/index/N"]


def test_add_incompatible_units():
    space = _space()
    # same index [N], different units -> UnitError
    node = parse("rho + v")
    try:
        check(node, space)
    except UnitError:
        return
    raise AssertionError("expected UnitError")


def test_add_scalar_broadcasts():
    # R-EQ-14: an index-free operand spreads over the other's axes —
    # N is dimensionless [N], one a dimensionless scalar.
    space = _space()
    c = check(parse("N + one"), space)
    assert c.indices == ["http://promo.example/index/N"]
    c = check(parse("one + N"), space)
    assert c.indices == ["http://promo.example/index/N"]


def test_add_scalar_broadcast_requires_matching_units():
    space = _space()
    # rho is kg/m³, one is dimensionless — broadcast never rescues units
    try:
        check(parse("rho + one"), space)
    except UnitError:
        return
    raise AssertionError("expected UnitError")


def test_add_incompatible_indices():
    space = _space()
    # same units, different indices -> IndexStructureError
    node = parse("rho + rhoT")
    try:
        check(node, space)
    except IndexStructureError:
        return
    raise AssertionError("expected IndexStructureError")


def test_reduce_sum_contracts_shared_index():
    space = _space()
    # rho and v both carry species index; reduceSum removes N
    node = parse("reduceSum(rho * v, N)")
    c = check(node, space)
    assert c.units == Units(mass=1, length=-2, time=-1)
    assert c.indices == []


def test_product_keeps_multiple_common_indices():
    # §40: `*` never contracts — w1 * w2 is elementwise over {N, T}
    space = _space()
    _add_var(space, "w1", Units(), [N, T])
    _add_var(space, "w2", Units(), [N, T])
    c = check(parse("w1 * w2"), space)
    assert set(c.indices) == {N, T}


def test_index_preserving_product():
    space = _space()
    node = parse("rho * N")
    c = check(node, space)
    assert c.units == Units(mass=1, length=-3)
    assert c.indices == ["http://promo.example/index/N"]


def test_index_preserving_product_expands_index_set():
    c = check(parse("rho * x"), _space())
    assert c.indices == [
        "http://promo.example/index/N",
        "http://promo.example/index/T",
    ]


def test_expand_requires_disjoint_indices():
    space = _space()
    # rho : one -> one is a scalar (no index), so result is rho's index N
    node = parse("rho : one")
    c = check(node, space)
    assert c.indices == ["http://promo.example/index/N"]
    # both rho and v carry N -> common -> error
    node2 = parse("rho : v")
    try:
        check(node2, space)
    except IndexStructureError:
        return
    raise AssertionError("expected IndexStructureError")


def test_power_dimensionless():
    space = _space()
    # N ^ N with dimensionless N
    node = parse("N ^ N")
    c = check(node, space)
    assert c.units.is_dimensionless()
    assert c.indices == ["http://promo.example/index/N"]


def test_power_indexed_exponent_unions_indices():
    """Activity kinetics: a[S] ^ α[Q,S] is [S,Q] (broadcast like the
    index-preserving product), so Product(…, S) leaves [Q]."""
    space = _space()
    T = "http://promo.example/index/T"
    N = "http://promo.example/index/N"
    _add_var(space, "alpha", Units(), [T, N])
    c = check(parse("N ^ alpha"), space)
    assert c.indices == [N, T]
    c = check(parse("Product(N ^ alpha, N)"), space)
    assert c.indices == [T]


def test_power_rejects_dimensioned_exponent():
    space = _space()
    node = parse("N ^ rho")
    try:
        check(node, space)
    except UnitError:
        return
    raise AssertionError("expected UnitError")


def test_sqrt_accepts_even_unit_exponents():
    space = _space()
    _add_var(space, "area", Units(length=2, time=-4), [])
    c = check(parse("sqrt(area)"), space)
    assert c.units == Units(length=1, time=-2)


def test_sqrt_rejects_odd_unit_exponents():
    space = _space()
    try:
        check(parse("sqrt(M)"), space)
    except UnitError as exc:
        assert "even" in str(exc)
        assert "mass" in str(exc)
        return
    raise AssertionError("expected UnitError")


def test_ufunc_retain():
    space = _space()
    node = parse("abs(rho)")
    c = check(node, space)
    assert c.units == Units(mass=1, length=-3)


def test_ufunc_none_requires_dimensionless():
    space = _space()
    node = parse("sin(rho)")
    try:
        check(node, space)
    except UnitError:
        return
    raise AssertionError("expected UnitError")


def test_ufunc_inverse():
    space = _space()
    c = check(parse("inv(M)"), space)
    assert c.units == Units(mass=-1)
    assert c.indices == []


def test_inverse_preserves_index_structure():
    # inv is the elementwise reciprocal: inv(rho[N]) -> [N], units invert.
    space = _space()
    c = check(parse("inv(rho)"), space)
    assert c.units == Units(mass=-1, length=3)
    assert c.indices == ["http://promo.example/index/N"]


def test_ufunc_loose():
    space = _space()
    node = parse("sign(rho)")
    c = check(node, space)
    assert c.units.is_dimensionless()


def test_instantiate():
    space = _space()
    # ADR-008: Instantiate(proto) — the instance inherits the prototype's
    # units and index structure; incidence is empty (the prototype is a
    # type-level reference, not a value dependency).  'one' is class
    # constant — an allowed LHS.
    c = check(parse("Instantiate(rho)"), space, parse("one"))
    assert c.units == Units(mass=1, length=-3)
    assert c.indices == ["http://promo.example/index/N"]
    assert c.incidence == frozenset()


def test_instantiate_lhs_class_enforced():
    space = _space()
    # 'rho' is class state — an instance must be constant|parameter.
    try:
        check(parse("Instantiate(M)"), space, parse("rho"))
    except VarError:
        return
    raise AssertionError("expected VarError for state-class LHS")


def test_instantiate_unknown_proto():
    space = _space()
    try:
        check(parse("Instantiate(nosuch)"), space, parse("one"))
    except VarError:
        return
    raise AssertionError("expected VarError for unknown prototype")


def test_total_diff():
    space = _space()
    # TotalDiff(A, x) -> energy / length units
    node = parse("TotalDiff(A, x)")
    c = check(node, space)
    assert c.units == Units(mass=1, length=1, time=-2)


def test_product():
    space = _space()
    # Product(N, N) removes species index; N is dimensionless -> OK
    node = parse("Product(N, N)")
    c = check(node, space)
    assert c.units.is_dimensionless()
    assert c.indices == []


def test_reduce_sum():
    space = _space()
    # reduceSum(rho, N) removes N from density
    node = parse("reduceSum(rho, N)")
    c = check(node, space)
    assert c.units == Units(mass=1, length=-3)
    assert c.indices == []


def test_root_finds_lhs():
    space = _space()
    # Root(expr) — the LHS variable must appear in the body
    node = parse("Root(rho + rho)")
    lhs = parse("rho")
    c = check(node, space, lhs)
    assert c.units == Units(mass=1, length=-3)
    assert c.indices == ["http://promo.example/index/N"]


def test_root_missing_dependency():
    space = _space()
    node = parse("Root(M)")
    lhs = parse("rho")
    try:
        check(node, space, lhs)
    except VarError:
        return
    raise AssertionError("expected VarError")


def test_root_requires_lhs():
    space = _space()
    node = parse("Root(rho)")
    try:
        check(node, space)
    except VarError:
        return
    raise AssertionError("expected VarError")


# ---------------------------------------------------------------------------
# Index discipline: a fixed sequence of *unique* indices, declaration order
# ---------------------------------------------------------------------------

T = "http://promo.example/index/T"
N = "http://promo.example/index/N"


def _add_var(space, label, units, index_structures):
    iri = "http://promo.example/var/%s" % label
    space.variables[iri] = Variable(
        iri=iri, internal_id="V_x", label=label, network="thermo",
        type="state", units=units, index_structures=index_structures)
    return iri


def test_duplicate_index_rejected():
    # Rejected at Variable construction — the read-side funnel seals the
    # invariant before the checker ever sees the variable.
    space = _space()
    try:
        _add_var(space, "bad", Units(), [N, N])
        check(parse("bad"), space)
    except IndexStructureError:
        return
    raise AssertionError("expected IndexStructureError")


def test_declaration_order_preserved():
    """[T, N] declared stays [T, N] — no silent sorting (sorted would
    give [N, T])."""
    space = _space()
    _add_var(space, "w", Units(), [T, N])
    c = check(parse("w"), space)
    assert c.indices == [T, N]


def test_expand_order_is_left_then_right():
    """x[T] : N[N] → [T, N]: the expand product's axis order follows
    the operands' declaration order."""
    space = _space()
    c = check(parse("x : N"), space)
    assert c.indices == [T, N]


def test_add_same_set_any_order_conforms():
    """[T,N] + [N,T] conforms (ruled 2026-11-13): the set is the
    structure; the result order follows the left operand and emission
    permutes the right one (§8)."""
    space = _space()
    _add_var(space, "w1", Units(), [T, N])
    _add_var(space, "w2", Units(), [N, T])
    c = check(parse("w1 + w2"), space)
    assert c.indices == [T, N]
    c = check(parse("w2 - w1"), space)
    assert c.indices == [N, T]


def test_add_different_set_rejected():
    """[T,N] + [N] still fails — a different set is a real mismatch."""
    space = _space()
    _add_var(space, "w1", Units(), [T, N])
    _add_var(space, "w3", Units(), [N])
    try:
        check(parse("w1 + w3"), space)
    except IndexStructureError:
        return
    raise AssertionError("expected IndexStructureError")


def _flow_space():
    """A minimal flow-system space: node/arc/coordinate indices, an
    incidence factor F[N,A], an effort p[N], a flow f[A] and sigma[X]."""
    n_idx = Index(
        iri="http://promo.example/index/node",
        label="node",
        network="physical",
        index_class="index",
        aliases={"internal_code": "N", "index_source": "node"},
    )
    a_idx = Index(
        iri="http://promo.example/index/arc",
        label="arc",
        network="physical",
        index_class="index",
        aliases={"internal_code": "A", "index_source": "arc"},
    )
    x_idx = Index(
        iri="http://promo.example/index/x",
        label="reference coordinate",
        network="physical",
        index_class="index",
        aliases={"internal_code": "X", "index_source": "coordinate"},
        sub_index_of=a_idx.iri,
    )
    F = Variable(
        iri="http://promo.example/var/F",
        internal_id="F_conv",
        label="F_conv",
        network="root",
        type="constant",
        units=Units(),
        index_structures=[a_idx.iri, n_idx.iri],
    )
    p = Variable(
        iri="http://promo.example/var/p",
        internal_id="V_10",
        label="p",
        network="physical",
        type="state",
        units=Units(mass=1, length=-1, time=-2),
        index_structures=[n_idx.iri],
    )
    f = Variable(
        iri="http://promo.example/var/f",
        internal_id="V_11",
        label="f",
        network="physical",
        type="state",
        units=Units(mass=1, time=-1),
        index_structures=[a_idx.iri],
    )
    sig = Variable(
        iri="http://promo.example/var/sigma",
        internal_id="sigma",
        label="sigma",
        network="root",
        type="constant",
        units=Units(),
        index_structures=[x_idx.iri],
    )
    half = Variable(
        iri="http://promo.example/var/half",
        internal_id="half",
        label="half",
        network="root",
        type="constant",
        units=Units(),
        index_structures=[],
    )
    d = Variable(
        iri="http://promo.example/var/d",
        internal_id="d",
        label="d",
        network="physical",
        type="constant",
        units=Units(),
        index_structures=[a_idx.iri],
    )
    variables = {v.iri: v for v in [F, p, f, sig, half, d]}
    indices = {i.iri: i for i in [n_idx, a_idx, x_idx]}
    return CompileSpace(
        variables,
        indices,
        variable_definition_network="physical",
        expression_definition_network="physical",
    )


def test_incidence_node_axis_not_contractable():
    """§41: ``reduceSum(p * F, N)`` — contracting an incidence factor's
    node axis type-checks in declared space but evaluates the wrong
    contraction once the effort binds X at instantiation."""
    space = _flow_space()
    node = parse("reduceSum(p * F_conv, N)")
    try:
        check(node, space)
    except IndexStructureError as e:
        assert "incidence" in str(e) or "through-drop" in str(e)
        return
    raise AssertionError("expected IndexStructureError")


def test_incidence_node_axis_product_form_also_rejected():
    """Same rule on the ``Product`` contraction form (its body must be
    dimensionless — ``F * F`` qualifies and is incidence-shaped)."""
    space = _flow_space()
    node = parse("Product(F_conv * F_conv, N)")
    try:
        check(node, space)
    except IndexStructureError:
        return
    raise AssertionError("expected IndexStructureError")


def test_balance_arc_contraction_still_legal():
    """``reduceSum(F * f, A)`` contracts the arc axis — the balance."""
    space = _flow_space()
    node = parse("reduceSum(F_conv * f, A)")
    c = check(node, space)
    assert c.indices == ["http://promo.example/index/node"]


def test_sigma_law_still_legal():
    """``reduceSum(sigma * p, X)`` — the §41 through-drop spelling."""
    space = _flow_space()
    node = parse("reduceSum(sigma * p, X)")
    c = check(node, space)
    assert c.indices == ["http://promo.example/index/node"]


def test_node_contraction_without_incidence_operand_legal():
    """Reducing a plain node-indexed expression over N stays legal —
    the rule only fires on incidence-shaped operands."""
    space = _flow_space()
    node = parse("reduceSum(p * p, N)")
    c = check(node, space)
    assert c.indices == []


def test_upwind_selector_node_contraction_legal():
    """§45 refinement: the upwind weight ``half * (F - d * abs(F))``
    contracts F's node axis legitimately — F sits inside a nonlinear
    selector (subtraction + abs), not as a bare linear factor.  Only
    linear ``effort * F`` contractions are banned."""
    space = _flow_space()
    node = parse(
        "reduceSum( half * (F_conv - d * abs(F_conv)) * p, N )"
    )
    c = check(node, space)
    assert c.indices == ["http://promo.example/index/arc"]


def test_banned_linear_factor_inside_sum_still_rejected():
    """A ``p * F`` term keeps the ban even when other terms are added —
    additive-term splitting happens before the linear-factor test."""
    space = _flow_space()
    node = parse("reduceSum( p * F_conv + F_conv * p, N )")
    try:
        check(node, space)
    except IndexStructureError:
        return
    raise AssertionError("expected IndexStructureError")


if __name__ == "__main__":
    import sys

    for name, fn in globals().items():
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as e:
                print(f"FAIL {name}: {e}")
                import traceback

                traceback.print_exc()
                sys.exit(1)
    print("All tests passed")
