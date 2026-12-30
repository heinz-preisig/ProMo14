import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp
from rdflib import Dataset, RDF, URIRef

from backend.core.vocab import PROMO
from backend.equation.canonical_rdf import read_rhs_expression

from backend.equation.canonical import (
    ADD, DEFINITE_INTEGRAL, INITIAL_TIME, TIME_COORDINATE,
    Expression, VariableReference, is_time_integral,
)
from backend.equation.compile_space import Variable
from backend.equation.errors import VarError
from backend.equation.units import Units
from backend.instantiate.emit_common import emit_data
from backend.instantiate.emit_julia import emit_julia
from backend.instantiate.emit_matlab import emit_matlab
from backend.instantiate.emit_python import emit_python
from backend.instantiate.plan import code_plan_from_dict
from backend.instantiate.builder import EqInfo, VarInfo
from backend.instantiate.test_builder import (
    ASSIGNMENTS, EQUATIONS, VARIABLES, _build, _emit_space, _eq, _et,
    _idx, _plan, _var,
)


def _inventory_plan(tree=None):
    variables = dict(VARIABLES)
    variables[_var("rate")] = VarInfo(
        _var("rate"), "rate", "V_rate",
        index_structures=[_idx("idx_node")])
    equations = dict(EQUATIONS)
    equations[_eq("bal")] = replace(equations[_eq("bal")], lhs=_var("rate"))
    equations[_eq("slot")] = EqInfo(
        _eq("slot"), _var("m"), [_var("rate")], "E_slot",
        rhs="Integral(rate :: t in [to, t])")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = replace(
        assignments[_et("lumped_capacity")], base_equation=None,
        sequence=[_eq("bal"), _eq("prop"), _eq("slot")])
    tree = tree or Expression(DEFINITE_INTEGRAL, (
        VariableReference(_var("rate")), VariableReference(TIME_COORDINATE),
        VariableReference(INITIAL_TIME), VariableReference(TIME_COORDINATE)))
    cp = _plan(_build(assignments=assignments, variables=variables,
                      equations=equations), equations=equations,
               canonicals={_eq("slot"): tree})
    space = _emit_space()
    space.variables[_var("rate")] = Variable(
        iri=_var("rate"), internal_id="V_rate", label="rate", network="",
        type="", units=Units(), index_structures=[_idx("idx_node")])
    for var in ("m", "p", "p_in"):
        space.variables[_var(var)] = replace(space.variables[_var(var)],
                                             units=Units(amount=1))
    for var in ("rate", "J"):
        space.variables[_var(var)] = replace(space.variables[_var(var)],
                                             units=Units(amount=1, time=-1))
    space.variables[_var("k")] = replace(space.variables[_var("k")],
                                          units=Units(time=-1))
    return cp, space


@pytest.mark.parametrize("emitter", [emit_python, emit_julia, emit_matlab])
def test_inventory_slot_emits_rate_without_quadrature(emitter):
    cp, space = _inventory_plan()
    block = next(b for level in cp.levels for b in level
                 if b.equation == _eq("slot"))
    assert block.integrated_rate == _var("rate")
    assert block.alias_of is None
    assert code_plan_from_dict(asdict(cp)).levels == cp.levels
    source = emitter(cp, space)
    expected = {
        emit_python: "dy[0:2] = np.ravel(_d(V_rate))",
        emit_julia: "dy[1:2] = V_rate",
        emit_matlab: "dV_1 = V_rate;",
    }
    assert expected[emitter] in source
    assert "quad_vec" not in source
    assert "quadgk" not in source
    assert "integral(" not in source


@pytest.mark.parametrize("coordinate,lower,upper", [
    (TIME_COORDINATE, INITIAL_TIME, "horizon"),
    ("temperature", INITIAL_TIME, "temperature"),
    (TIME_COORDINATE, "other_start", TIME_COORDINATE),
])
def test_only_running_time_integral_defines_derivative(coordinate, lower, upper):
    tree = Expression(DEFINITE_INTEGRAL, tuple(VariableReference(v) for v in
        (_var("rate"), coordinate, lower, upper)))
    cp, _ = _inventory_plan(tree)
    block = next(b for level in cp.levels for b in level
                 if b.equation == _eq("slot"))
    assert block.integrated_rate is None


def test_inventory_slot_requires_named_rate():
    tree = Expression(DEFINITE_INTEGRAL, (
        Expression(ADD, (VariableReference(_var("rate")),
                         VariableReference(_var("rate")))),
        VariableReference(TIME_COORDINATE), VariableReference(INITIAL_TIME),
        VariableReference(TIME_COORDINATE)))
    with pytest.raises(VarError, match="named accumulation rate"):
        _inventory_plan(tree)


def test_inventory_and_legacy_trajectories_agree():
    plans = [(_plan(_build()), _emit_space()), _inventory_plan()]
    times = np.linspace(0, 10, 101)
    trajectories = []
    for cp, space in plans:
        module = {"_DATA": json.loads(emit_data(cp, space))}
        exec(emit_python(cp, space), module)
        parameters = {"V_5": 0.1, "ic0_V_1": np.array([1.0, 0.0])}
        initial = module["initial"](parameters)
        np.testing.assert_allclose(initial, [1.0, 0.0], atol=1e-12)
        derivative = lambda t, y: module["derivative"](t, y, parameters)
        solution = solve_ivp(derivative, (0, 10), initial, t_eval=times,
                             rtol=1e-10, atol=1e-12)
        assert solution.success
        np.testing.assert_allclose(solution.y[0], np.exp(-0.1 * times),
                                   atol=5e-11, rtol=0)
        for t, y in zip(times, solution.y.T):
            np.testing.assert_allclose(derivative(t, y), [-0.1*y[0], 0],
                                       atol=1e-12)
        np.testing.assert_allclose(module["initial"]({"V_5": 0.1}, True),
                                   [0, 0], atol=1e-8)
        trajectories.append(solution.y)
    np.testing.assert_allclose(trajectories[0], trajectories[1],
                               atol=1e-12, rtol=0)


@pytest.fixture(scope="module")
def committed_dataset():
    dataset = Dataset()
    for path in sorted((Path(__file__).resolve().parents[2] / "data").glob("*.trig")):
        dataset.parse(path, format="trig")
    return dataset


def test_committed_species_slot_is_running_and_library_owned(committed_dataset):
    library = URIRef("https://w3id.org/promo/library")
    inventory = URIRef("https://w3id.org/promo/ontology#V_6")
    equation = URIRef(f"{library}#E_51")
    graph = committed_dataset.graph(library)
    tree = read_rhs_expression(graph, equation)
    assert is_time_integral(tree)
    assert tree.arguments[0] == VariableReference(f"{library}#V_94")
    assert str(graph.value(equation, PROMO["internalID"])) == "E_51"
    assert (inventory, PROMO["hasEquation"], equation) in graph
    assert [str(g.identifier) for g in committed_dataset.graphs()
            if (equation, PROMO["rhsExpression"], None) in g] == [str(library)]


def test_committed_assignments_never_declare_slot_rates_as_states(committed_dataset):
    rates = set()
    for graph in committed_dataset.graphs():
        for equation in graph.subjects(PROMO["rhsExpression"]):
            tree = read_rhs_expression(graph, equation)
            if is_time_integral(tree) and isinstance(tree.arguments[0], VariableReference):
                rates.add(URIRef(tree.arguments[0].iri))
    for graph in committed_dataset.graphs():
        for assignment in graph.subjects(RDF.type, PROMO["BehaviourAssignment"]):
            states = set(graph.objects(assignment, PROMO["hasStateVariable"]))
            assert not states & rates, (str(assignment), states & rates)
