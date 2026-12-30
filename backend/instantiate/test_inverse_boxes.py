"""§63 inverse-box consumption: builder → scheduler → plan → emission.

The canonical scenario: the integrator carries the enthalpy state H
(running time integral of its accumulation rate); the caloric
constraint ``H = Cp*(T*T + T)`` cannot claim its state lhs, so it
inversion-resolves the temperature T — the degenerate inverse box.
Inside every derivative evaluation T is recovered by a nested solve
that reads the pinned integrator value H.
"""
import json
from dataclasses import asdict, replace

import numpy as np
from scipy.integrate import solve_ivp

from backend.equation.canonical import (
    DEFINITE_INTEGRAL, INITIAL_TIME, TIME_COORDINATE,
    Expression, VariableReference,
)
from backend.equation.compile_space import Variable
from backend.equation.units import Units
from backend.instantiate.builder import EqInfo, VarInfo, build
from backend.instantiate.emit_common import emit_data
from backend.instantiate.emit_python import emit_python
from backend.instantiate.plan import code_plan_from_dict
from backend.instantiate.scheduler import schedule
from backend.instantiate.resolver import resolve
from backend.instantiate.test_builder import (
    ARCS, ASSIGNMENTS, EQUATIONS, INDICES, NODES, PARENTS, SUB_INDICES,
    TOKEN_KINDS, TOKEN_PARENTS, VARIABLES, _build, _emit_space, _eq,
    _et, _idx, _plan, _var,
)

CAL = _eq("cal")
SLOT = _eq("slot")
BAL = _eq("bal")


def _caloric():
    """The inverse-box fixture: state H over the lumped capacity's
    nodes; slot/balance/caloric sequence."""
    variables = dict(VARIABLES)
    variables[_var("H")] = VarInfo(
        _var("H"), "enthalpy", "V_H",
        index_structures=[_idx("idx_node")])
    variables[_var("rate")] = VarInfo(
        _var("rate"), "rate", "V_rate",
        index_structures=[_idx("idx_node")])
    variables[_var("T")] = VarInfo(
        _var("T"), "temperature", "V_T",
        index_structures=[_idx("idx_node")])
    variables[_var("Cp")] = VarInfo(
        _var("Cp"), "heat capacity", "V_Cp", var_class="parameter")
    variables[_var("Qin")] = VarInfo(
        _var("Qin"), "heat input", "V_Qin", var_class="parameter")
    variables[_var("invTref")] = VarInfo(
        _var("invTref"), "inverse reference temperature", "V_invTref",
        var_class="parameter")
    equations = dict(EQUATIONS)
    equations[SLOT] = EqInfo(
        SLOT, _var("H"), [_var("rate")], "E_slot",
        rhs="Integral(rate :: t in [to, t])")
    equations[BAL] = EqInfo(
        BAL, _var("rate"), [_var("Qin"), _var("k"), _var("T")], "E_bal",
        rhs="V_Qin - V_5 * V_T")
    equations[CAL] = EqInfo(
        CAL, _var("H"), [_var("Cp"), _var("T"), _var("invTref")],
        "E_cal",
        rhs="V_Cp * (V_T * V_T * V_invTref + V_T)")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = replace(
        assignments[_et("lumped_capacity")], base_equation=None,
        sequence=[BAL, CAL, SLOT],
        state_variables=[_var("H")])
    return variables, equations, assignments


def _caloric_build():
    variables, equations, assignments = _caloric()
    return _build(assignments=assignments, variables=variables,
                  equations=equations), equations


def _time_integrals():
    return {SLOT}


def _full_build():
    """build() with the slot marked as the running time integral —
    what the service layer passes once canonicals are known."""
    variables, equations, assignments = _caloric()
    memberships = resolve(NODES, ARCS, SUB_INDICES, PARENTS)
    rep = build(NODES, ARCS, memberships, SUB_INDICES, INDICES,
                assignments, variables, equations,
                TOKEN_PARENTS, TOKEN_KINDS,
                time_integrals=_time_integrals())
    return rep, equations


def _slot_tree():
    return Expression(DEFINITE_INTEGRAL, (
        VariableReference(_var("rate")), VariableReference(TIME_COORDINATE),
        VariableReference(INITIAL_TIME), VariableReference(TIME_COORDINATE)))


def _caloric_plan():
    rep, equations = _full_build()
    cp = _plan(rep, equations=equations, canonicals={SLOT: _slot_tree()})
    return cp


def test_builder_marks_caloric_inversion_target():
    rep, _ = _full_build()
    entity = next(e for e in rep.entity_types
                  if e.entity_type == _et("lumped_capacity"))
    cal = next(q for q in entity.equations if q.equation == CAL)
    assert cal.inversion_target == _var("T")
    # forward blocks carry no inversion metadata
    bal = next(q for q in entity.equations if q.equation == BAL)
    slot = next(q for q in entity.equations if q.equation == SLOT)
    assert bal.inversion_target is None
    assert slot.inversion_target is None


def test_parameter_binding_pins_heat_capacity():
    """Cp is a parameter — binding-derived data.  The inversion
    fixpoint must see it as pinned, or it would treat the caloric
    constraint as two-open-incidence and resolve nothing."""
    rep, _ = _full_build()
    entity = next(e for e in rep.entity_types
                  if e.entity_type == _et("lumped_capacity"))
    cp_var = next(v for v in entity.variables if v.var == _var("Cp"))
    assert cp_var.binding == "parameter"
    cal = next(q for q in entity.equations if q.equation == CAL)
    assert cal.inversion_target == _var("T")


def test_scheduler_singleton_loop_for_inverse_box():
    rep, _ = _full_build()
    sched = schedule(rep)
    loops = [{q for _o, _t, q in loop} for loop in sched.loops]
    assert {CAL} in loops
    # the inversion target is what the block defines: the balance
    # reading T must schedule AFTER the caloric solve.
    lvl = {}
    for level, blocks in enumerate(sched.levels):
        for b in blocks:
            lvl[b.equation] = level
    assert lvl[CAL] < lvl[BAL]


def test_plan_block_carries_inversion_metadata():
    cp = _caloric_plan()
    cal = next(b for level in cp.levels for b in level
               if b.equation == CAL)
    assert cal.inversion_target == _var("T")
    assert cal.target_instance is not None
    assert cal.target_name
    assert cal.target_indices is not None
    # the dataclass round-trips through dict serialization
    rt = code_plan_from_dict(asdict(cp))
    cal_rt = next(b for level in rt.levels for b in level
                  if b.equation == CAL)
    assert cal_rt.inversion_target == _var("T")
    assert cal_rt.target_name == cal.target_name


def _exec_space():
    space = _emit_space()
    for iri, internal, units in (
            (_var("H"), "V_H", Units(amount=1)),
            (_var("rate"), "V_rate", Units(amount=1, time=-1)),
            (_var("T"), "V_T", Units(amount=1)),
            (_var("Cp"), "V_Cp", Units(amount=-1)),
            (_var("Qin"), "V_Qin", Units(amount=1, time=-1)),
            (_var("invTref"), "V_invTref", Units(amount=-1))):
        space.variables[iri] = Variable(
            iri=iri, internal_id=internal, label=internal, network="",
            type="", units=units,
            index_structures=([_idx("idx_node")]
                              if iri not in (_var("Cp"), _var("Qin"),
                                             _var("invTref"))
                              else []))
    space.variables[_var("k")] = replace(space.variables[_var("k")],
                                          units=Units(time=-1))
    return space


def test_inverse_box_numeric_end_to_end():
    """dH/dt = Qin − k·T with T recovered by inversion of
    H = Cp·(T²+T) — the generated derivative matches the analytically
    inverted reference to solver precision at every evaluation."""
    cp = _caloric_plan()
    space = _exec_space()
    module = {"_DATA": json.loads(emit_data(cp, space))}
    exec(emit_python(cp, space), module)
    derivative = module["derivative"]

    Cp, k, Qin, invTref = 2.0, 0.1, 0.5, 1.0
    par = {"V_Cp": Cp, "V_5_lumped_capacity": k,
           "V_5_diffusion_transport": k,
           "V_Qin": Qin, "V_invTref": invTref,
           "ic0_V_H": np.array([8.0, 24.0])}

    def reference_T(H):
        # Cp·(invTref·T² + T) = H  ⇒  positive root of the quadratic
        a = invTref * np.asarray(H) / Cp
        return (np.sqrt(1.0 + 4.0 * a) - 1.0) / (2.0 * invTref)

    def reference(H):
        return Qin - k * reference_T(H)

    # pointwise derivative correctness over a range of state values
    for H in ([8.0, 24.0], [1.0, 100.0], [0.5, 3.0]):
        y = np.array(H)
        np.testing.assert_allclose(
            derivative(0.0, y, dict(par)), reference(y),
            atol=1e-8, rtol=1e-8)

    # integrated trajectory matches the reference ODE integration
    y0 = np.array([8.0, 24.0])
    times = np.linspace(0, 20, 101)
    sol = solve_ivp(lambda t, y: derivative(t, y, dict(par)),
                    (0, 20), y0, t_eval=times, rtol=1e-9, atol=1e-11)
    assert sol.success
    ref = solve_ivp(lambda t, y: reference(y), (0, 20), y0,
                    t_eval=times, rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(sol.y, ref.y, atol=1e-7, rtol=1e-7)


def test_inverse_box_initial_solve():
    """The t0 system iterates the inversion TARGET as an unknown and
    reads the pinned state value — the IC-pinned enthalpy must come
    back exactly, with the caloric residual consistent."""
    cp = _caloric_plan()
    space = _exec_space()
    module = {"_DATA": json.loads(emit_data(cp, space))}
    exec(emit_python(cp, space), module)
    Cp, k, Qin, invTref = 2.0, 0.1, 0.5, 1.0
    par = {"V_Cp": Cp, "V_5_lumped_capacity": k,
           "V_5_diffusion_transport": k,
           "V_Qin": Qin, "V_invTref": invTref,
           "ic0_V_H": np.array([8.0, 24.0])}
    y0 = module["initial"](dict(par))
    np.testing.assert_allclose(y0, [8.0, 24.0], atol=1e-9)
    # the initial-solve layout carries the temperature as an unknown
    from backend.instantiate.emit_common import t0_layout
    layout = t0_layout(cp)
    names = [nm for nm, _sz, _ix in layout.unknowns]
    assert "V_T" in names
    residuals = {b.equation: term for b, term in layout.residuals}
    assert residuals[CAL] == "V_H"     # pinned state value, never dV_H
    assert residuals[SLOT] == "dV_H"   # forward slot: derivative slot


def test_inverse_box_loop_emission_shape():
    cp = _caloric_plan()
    space = _exec_space()
    source = emit_python(cp, space)
    # singleton loop solve over the temperature, residual subtracts
    # the PINNED enthalpy — not the unknown.
    assert "fsolve(_loop" in source
    assert "V_T = x[0:2]" in source
    assert "- V_H" in source
    # the pinned lhs is the state unpack, bound before the solve
    unpack = source.index("V_H = y[")
    solve = source.index("fsolve(_loop")
    assert unpack < solve
