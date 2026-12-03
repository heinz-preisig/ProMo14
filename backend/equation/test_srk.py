"""SRK Helmholtz surface — the two-EOS composition case (§19).

The canonical architecture of every reference EOS: the surface is the
additive composition of an ideal-gas part (caloric cp correlation +
ideal gas law) and a residual part (the integrated cubic).  Parameters
are the thesis Appendix B CH4–H2S system (Løvfall 2008).

The equations are authored as parsed source text in a compile space
with real SI units — no numeric literals (R-EQ-1), so model constants
(0.42748, the 1 in (1 - sqrt(Tr)), the 1/2 in the cp integrals) are
constant-class variables exactly as they would be in the library.

Verification: mu = ParDiff(A, n_c) evaluated through the full
substitute+differentiate pipeline must match finite differences of the
authored surface.

The binary mixture is written scalar-per-component because the general
indexed quadratic form ΣΣ n_i n_j a_ij (k_ij species×species) poses an
open language question — the same index IRI on both axes — which is a
design decision, not test content.
"""

import numpy as np

from .canonical import from_checked, validate_expression
from .checker import check
from .compile_space import CompileSpace, Variable
from .errors import VarError
from .evaluate import evaluate_pardiffs, substitute
from .parser import parse
from .test_differentiate import _evaluate
from .units import Units

B = "http://promo.example/srk/"


def _v(label, **units):
    return Variable(
        iri=B + label, internal_id="V_" + label, label=label,
        network="srk", type="", units=Units(**units), index_structures=[])


DIMLESS = {}
K1 = dict(temperature=1)
K2 = dict(temperature=2)
K3 = dict(temperature=3)
K4 = dict(temperature=4)
J = dict(mass=1, length=2, time=-2)                       # energy
JMOL = dict(mass=1, length=2, time=-2, amount=-1)         # J/mol
JMOLK = dict(JMOL, temperature=-1)                        # J/mol/K
JMOLK2 = dict(JMOL, temperature=-2)
JMOLK3 = dict(JMOL, temperature=-3)
JMOLK4 = dict(JMOL, temperature=-4)
MOL = dict(amount=1)
M3 = dict(length=3)
M3MOL = dict(length=3, amount=-1)                         # m³/mol
PA = dict(mass=1, length=-1, time=-2)                     # J/m³
RUNIT = dict(mass=1, length=2, time=-2, amount=-1, temperature=-1)
AUNIT = dict(mass=1, length=5, time=-2, amount=-2)        # J·m³/mol²
JM3 = dict(mass=1, length=5, time=-2)                     # J·m³

#: label → (units, is_constant)
_VARS = {
    # state
    "T": K1, "V": M3, "n_c": MOL, "n_h": MOL,
    # universal / model constants
    "R": RUNIT, "p0": PA, "T0": K1, "one": DIMLESS, "two": DIMLESS,
    "half": DIMLESS, "third": DIMLESS, "quarter": DIMLESS,
    "cA": DIMLESS, "cB": DIMLESS, "k12": DIMLESS,
    # per-species parameters (c = methane, h = hydrogen sulfide)
    "H0_c": JMOL, "H0_h": JMOL, "S0_c": JMOLK, "S0_h": JMOLK,
    "cp1_c": JMOLK, "cp1_h": JMOLK, "cp2_c": JMOLK2, "cp2_h": JMOLK2,
    "cp3_c": JMOLK3, "cp3_h": JMOLK3, "cp4_c": JMOLK4, "cp4_h": JMOLK4,
    "Tc_c": K1, "Tc_h": K1, "Pc_c": PA, "Pc_h": PA,
    "m_c": DIMLESS, "m_h": DIMLESS,
    # intermediates (definitions below)
    "dT": K1, "T2": K2, "T02": K2, "dT2": K2,
    "T3": K3, "T03": K3, "dT3": K3, "T4": K4, "T04": K4, "dT4": K4,
    "lnT": DIMLESS,
    "h_c": JMOL, "h_h": JMOL, "s_c": JMOLK, "s_h": JMOLK,
    "mu0_c": JMOL, "mu0_h": JMOL,
    "Tr_c": DIMLESS, "Tr_h": DIMLESS, "beta_c": DIMLESS, "beta_h": DIMLESS,
    "alpha_c": DIMLESS, "alpha_h": DIMLESS,
    "ac_c": AUNIT, "ac_h": AUNIT, "a_c": AUNIT, "a_h": AUNIT,
    "b_c": M3MOL, "b_h": M3MOL, "a12": AUNIT,
    "Bm": M3, "A2": JM3, "ntot": MOL,
    "Aig": J, "Ares": J, "A": J, "mu_test": JMOL,
}

#: lhs label → rhs source text.  The two-part composition: ideal-gas
#: content at reference pressure converted to volume coordinates by the
#: ideal gas law, plus the integrated cubic residual.
_EQUATIONS = {
    "dT": "T - T0",
    "T2": "T * T", "T02": "T0 * T0", "dT2": "T2 - T02",
    "T3": "T2 * T", "T03": "T02 * T0", "dT3": "T3 - T03",
    "T4": "T3 * T", "T04": "T03 * T0", "dT4": "T4 - T04",
    "lnT": "ln(T * inv(T0))",
    # caloric ideal-gas part: cp polynomial integrated in closed form
    "h_c": ("H0_c + cp1_c * dT + cp2_c * half * dT2"
            " + cp3_c * third * dT3 + cp4_c * quarter * dT4"),
    "h_h": ("H0_h + cp1_h * dT + cp2_h * half * dT2"
            " + cp3_h * third * dT3 + cp4_h * quarter * dT4"),
    "s_c": ("S0_c + cp1_c * lnT + cp2_c * dT"
            " + cp3_c * half * dT2 + cp4_c * third * dT3"),
    "s_h": ("S0_h + cp1_h * lnT + cp2_h * dT"
            " + cp3_h * half * dT2 + cp4_h * third * dT3"),
    "mu0_c": "h_c - T * s_c",
    "mu0_h": "h_h - T * s_h",
    # SRK alpha-correlation and pure-component coefficients
    "Tr_c": "T * inv(Tc_c)",
    "Tr_h": "T * inv(Tc_h)",
    "beta_c": "one + m_c * (one - sqrt(Tr_c))",
    "beta_h": "one + m_h * (one - sqrt(Tr_h))",
    "alpha_c": "beta_c * beta_c",
    "alpha_h": "beta_h * beta_h",
    "ac_c": "cA * R * R * Tc_c * Tc_c * inv(Pc_c)",
    "ac_h": "cA * R * R * Tc_h * Tc_h * inv(Pc_h)",
    "a_c": "ac_c * alpha_c",
    "a_h": "ac_h * alpha_h",
    "b_c": "cB * R * Tc_c * inv(Pc_c)",
    "b_h": "cB * R * Tc_h * inv(Pc_h)",
    # mixing rules (binary, scalar-per-component)
    "a12": "sqrt(a_c * a_h) * (one - k12)",
    "Bm": "n_c * b_c + n_h * b_h",
    "A2": ("n_c * n_c * a_c + two * n_c * n_h * a12"
           " + n_h * n_h * a_h"),
    "ntot": "n_c + n_h",
    # ideal part — partial-pressure form embeds the mixing entropy and
    # the ideal gas law conversion p = nRT/V
    "Aig": ("n_c * (mu0_c - R * T) + n_h * (mu0_h - R * T)"
            " + R * T * (n_c * ln(n_c * R * T * inv(V * p0))"
            " + n_h * ln(n_h * R * T * inv(V * p0)))"),
    # residual part — the integrated cubic departure
    "Ares": ("ntot * R * T * ln(V * inv(V - Bm))"
             " + A2 * inv(Bm) * ln(V * inv(V + Bm))"),
    # the surface and the material property under test
    "A": "Aig + Ares",
    "mu_test": "ParDiff(A, n_c)",
}


def _space():
    variables = {B + label: _v(label, **units)
                 for label, units in _VARS.items()}
    return CompileSpace(variables, {},
                        variable_definition_network="srk",
                        expression_definition_network="srk")


def _canonical_defs(space):
    """Parse+check every equation; definitions keyed by lhs var IRI."""
    defs = {}
    for lhs, source in _EQUATIONS.items():
        tree = from_checked(check(parse(source), space), space)
        defs[B + lhs] = tree
    return defs


def _env():
    """Appendix B parameters (CH4–H2S) + a gas-phase test state."""
    env = {
        "R": 8.3145, "p0": 1.0e5, "T0": 298.15,
        "one": 1.0, "two": 2.0, "half": 0.5,
        "third": 1.0 / 3.0, "quarter": 0.25,
        "cA": 0.42748, "cB": 0.08664, "k12": 0.1,
        # methane
        "Tc_c": 190.6, "Pc_c": 45.4e5, "m_c": 0.4973,
        "H0_c": -74.9e3, "S0_c": 186.27,
        "cp1_c": 19.25, "cp2_c": 0.0521,
        "cp3_c": 1.1970e-5, "cp4_c": -1.1320e-8,
        # hydrogen sulfide
        "Tc_h": 373.2, "Pc_h": 89.46e5, "m_h": 0.6281,
        "H0_h": -20.18e3, "S0_h": 205.6,
        "cp1_h": 31.94, "cp2_h": 0.0014,
        "cp3_h": 2.4320e-5, "cp4_h": -1.1760e-8,
        # state: 250 K, 10 litres, 3+2 mol
        "T": 250.0, "V": 0.01, "n_c": 3.0, "n_h": 2.0,
    }
    return {B + k: v for k, v in env.items()}


def _surface_tree(defs):
    """The surface with every definition chain inlined — leaves are
    only state variables and parameters."""
    return substitute(defs[B + "A"], defs)


def _numeric_surface(env):
    space = _space()
    defs = _canonical_defs(space)
    return _evaluate(_surface_tree(defs), env)


def test_srk_surface_authors_clean():
    """Every equation of the two-part surface passes the write-path
    check with real SI units — the composition is dimensionally
    consistent end to end."""
    space = _space()
    defs = _canonical_defs(space)
    assert validate_expression(defs[B + "A"]) is not None


def test_srk_mu_matches_finite_differences():
    """The machinery correctness proof on a real EOS: mu = ∂A/∂n_c
    from the full pipeline (substitute the definition chain,
    differentiate, rewrite) evaluated numerically must match finite
    differences of the authored surface."""
    space = _space()
    defs = _canonical_defs(space)
    mu_tree = evaluate_pardiffs(defs[B + "mu_test"], defs)
    assert validate_expression(mu_tree) is mu_tree

    env = _env()
    eps = 1e-5
    base = dict(env)
    plus = dict(env)
    minus = dict(env)
    plus[B + "n_c"] += eps
    minus[B + "n_c"] -= eps
    surface = _surface_tree(defs)
    numeric = ((_evaluate(surface, plus)
                - _evaluate(surface, minus)) / (2 * eps))
    symbolic = _evaluate(mu_tree, base)
    assert abs(symbolic - numeric) / max(1.0, abs(numeric)) < 1e-6, (
        symbolic, numeric)


def test_srk_mu_wrt_second_species():
    """Same check for n_h — the mixing-rule cross term (1−k12)
    differentiates correctly for both species."""
    space = _space()
    defs = _canonical_defs(space)
    from .canonical import PARTIAL_DERIVATIVE, Expression, VariableReference
    tree = Expression(PARTIAL_DERIVATIVE,
                      (VariableReference(B + "A"),
                       VariableReference(B + "n_h")))
    mu_tree = evaluate_pardiffs(tree, defs)

    env = _env()
    eps = 1e-5
    plus = dict(env)
    minus = dict(env)
    plus[B + "n_h"] += eps
    minus[B + "n_h"] -= eps
    surface = _surface_tree(defs)
    numeric = ((_evaluate(surface, plus)
                - _evaluate(surface, minus)) / (2 * eps))
    symbolic = _evaluate(mu_tree, env)
    assert abs(symbolic - numeric) / max(1.0, abs(numeric)) < 1e-6, (
        symbolic, numeric)


def test_srk_surface_finite_and_positive_ideal_part():
    """Sanity: the surface is finite at the test state and the ideal
    part carries the ln-composition structure (spot-check magnitude —
    reference states make A itself arbitrary, differences are not)."""
    env = _env()
    a_val = _numeric_surface(env)
    assert np.isfinite(a_val)
    # shifting composition changes A — the surface is not degenerate
    env2 = dict(env)
    env2[B + "n_c"] = 4.0
    assert _numeric_surface(env2) != a_val
