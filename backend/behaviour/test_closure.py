"""Tests for the behaviour-linker closure engine and endpoints.

The engine tests exercise the §8/§12/§13 mechanics directly on plain
dicts; the endpoint tests run the FastAPI app against a throwaway
``PROMO_DATA_DIR`` store.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rdflib import URIRef

from backend.behaviour.closure import (
    EquationInfo,
    Selection,
    apply_move,
    evaluate,
)
from backend.core import graph_store
from backend.equation.canonical import (
    DEFINITE_INTEGRAL,
    Expression,
    VariableReference,
)
from backend.equation.canonical_rdf import attach_rhs_expression
from backend.main import app
from backend.testing import GraphClient


# ---------------------------------------------------------------------------
# Engine fixtures
# ---------------------------------------------------------------------------

def _eq(iri: str, lhs: str, incidence=(),
        time_integral: bool = False) -> EquationInfo:
    return EquationInfo(iri=iri, lhs=lhs, incidence=list(incidence),
                        time_integral=time_integral)


def _graph(*eqs: EquationInfo) -> dict:
    return {e.iri: e for e in eqs}


# A small capacity-like behaviour (corrected state semantics — the
# state is the time-integral result, the slot relation is its only
# causal definer):
#   E1: s  := Integral(...)  the integrator slot (time integral) — base
#   E2: x  := g(s, q)        property law feeding back on state (allowed)
#   p, q are endpoints (instantiated / port)
CHAIN = _graph(
    _eq("E1", "s", ["x", "p"], time_integral=True),
    _eq("E2", "x", ["s", "q"]),
)


# A heated-lump-shaped behaviour — the degenerate inverse box:
#   BAL: dh := legs              the balance — ordinary content
#   SLOT: h := Integral(dh)      time integral — the integrator slot
#   CAL: h := caloric(T,Hr,Cp,Tr) direction-neutral caloric constraint
# With h integrator-pinned and the reference data endpoints, T is the
# single open incidence of CAL — inversion-resolved.
THERMAL = _graph(
    _eq("BAL", "dh", ["flow"]),
    _eq("SLOT", "h", ["dh"], time_integral=True),
    _eq("CAL", "h", ["temp", "href", "cp", "tref"]),
)


# ---------------------------------------------------------------------------
# Engine: resolution & closure
# ---------------------------------------------------------------------------

def test_empty_selection_is_not_closed():
    report = evaluate(CHAIN, Selection())
    assert not report.closed
    assert report.state_variable is None
    assert report.unresolved == []


def test_base_equation_exposes_its_inputs():
    report = evaluate(CHAIN, Selection(sequence=["E1"], base_equation="E1"))
    assert report.state_variable == "s"
    assert {u.variable for u in report.unresolved} == {"x", "p"}
    # x has a candidate equation; p has none (endpoint-only variable)
    assert report.unresolved[0].candidates == ["E2"]
    assert report.unresolved[1].candidates == []
    assert not report.closed


def test_closed_chain_with_state_feedback():
    """E2 feeds back on the state variable — the one allowed cycle.
    The base equation is now the last step in the sequence."""
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"p"}, ports={"q"}))
    assert report.unresolved == []
    assert report.cycles == []
    assert report.conflicts == []
    assert report.order_violations == []
    assert report.closed


def test_declared_extra_state_owns_integrator_loop():
    """state_variables beyond the base lhs each own an integrator
    loop — a declared state's feedback edge is not an unwanted
    cycle, and its balance's reads of the loop don't violate order
    (dl_elyte dtheta/theta coverage chain)."""
    graph = _graph(
        _eq("E1", "s", ["x", "u", "p"], time_integral=True),
        _eq("E2", "x", ["s", "q"]),
        _eq("E3", "t", ["u"], time_integral=True),  # second state's slot
        _eq("E4", "th", ["t"]),      # integral-style feed on t
        _eq("E5", "u", ["th", "s"]), # feeds back through th and s
    )
    report = evaluate(graph, Selection(
        sequence=["E2", "E3", "E4", "E5", "E1"], base_equation="E1",
        instantiated={"p"}, ports={"q"}, state_variables={"t"}))
    assert report.cycles == []
    assert report.unresolved == []
    assert report.order_violations == []
    assert report.closed


def test_unwanted_cycle_is_reported():
    graph = _graph(
        _eq("E1", "s", ["x"]),
        _eq("E2", "x", ["y"]),
        _eq("E3", "y", ["x"]),      # x <-> y cycle not through state
    )
    report = evaluate(graph, Selection(
        sequence=["E2", "E3", "E1"], base_equation="E1"))
    assert report.cycles, "expected an unwanted cycle"
    assert not report.closed


def test_stateless_selection_has_no_state_variable():
    """Transport-style entity: acyclic subgraph, no base equation.
    With no integrator exemption the sequence is pure dependency
    order — the defining equation precedes its consumer.  §21: the
    tip variable must be declared an output for the assignment to
    close (a stateless entity's outputs are its interface)."""
    graph = _graph(_eq("E1", "f", ["a"]), _eq("E2", "a", []))
    report = evaluate(graph, Selection(sequence=["E2", "E1"]))
    assert report.state_variable is None
    assert report.unconsumed == ["f"]
    assert not report.closed
    report = evaluate(graph, Selection(
        sequence=["E2", "E1"], outputs={"f"}))
    assert report.closed


def test_stated_selection_closes_without_base():
    """R-INS-14 — a stated dynamic entity carries no base equation:
    the declared states root their slots and the declared outputs
    root their definers, so the cone closes on demand structure
    alone.  The integrator input is structurally derived — the
    balance defining the rate the state's slot integrates — and the
    caloric inversion survives the base-less shape."""
    report = evaluate(THERMAL, Selection(
        sequence=["BAL", "SLOT", "CAL"],
        base_equation=None,
        instantiated={"href", "cp", "tref"},
        ports={"flow"},
        outputs={"temp"},
        state_variables={"h"}))
    assert report.state_variable is None       # nothing base-injected
    assert report.inverted == {"temp": "CAL"}
    assert report.unresolved == []
    assert report.conflicts == []
    assert report.cycles == []
    assert report.order_violations == []
    assert report.closed


# ---------------------------------------------------------------------------
# Moves: the state-declaration entry gesture (R-INS-14)
# ---------------------------------------------------------------------------

def test_mark_states_auto_pulls_slot_then_cascades():
    """The ruling-A entry gesture: declare the state on an empty
    selection — the slot pulls because the declaration is itself the
    demand, then the cascade pulls the rate's balance.  ``h`` has
    two definers (SLOT, CAL) but exactly one time-integral — the
    structural slot preference picks SLOT; the constraint CAL must
    NOT follow: once the slot holds the state the demand ends."""
    result = apply_move(THERMAL, Selection(), kind="mark",
                        variable="h", role="states")
    sel = result["selection"]
    assert sel.state_variables == {"h"}
    assert "SLOT" in result["pulled"]
    assert "BAL" in result["pulled"]         # dh's unique definer
    assert "CAL" not in result["pulled"]
    assert "CAL" not in sel.sequence
    # flow has no candidate — it stays open for the user
    report = evaluate(THERMAL, sel)
    assert [u.variable for u in report.unresolved] == ["flow"]


def test_mark_states_does_not_drop_definer():
    """Endpoint marks drop the definer (the mark ends computation) —
    states are the exception: the slot must execute for the
    integrator to carry the state."""
    result = apply_move(THERMAL, Selection(sequence=["BAL", "SLOT"]),
                        kind="mark", variable="h", role="states")
    assert "SLOT" in result["selection"].sequence


def test_mark_states_is_endpoint_exclusive():
    result = apply_move(THERMAL, Selection(), kind="mark",
                        variable="h", role="outputs")
    assert result["selection"].outputs == {"h"}
    result = apply_move(THERMAL, result["selection"], kind="mark",
                        variable="h", role="states")
    sel = result["selection"]
    assert sel.state_variables == {"h"}
    # outputs survive: the coupling is symmetric — a state IS an
    # effort the neighbouring transport systems demand
    assert sel.outputs == {"h"}
    # but the computation endpoints stay exclusive: marking a state
    # as port unstates it
    result = apply_move(THERMAL, sel, kind="mark",
                        variable="h", role="ports")
    sel = result["selection"]
    assert sel.state_variables == set()
    assert sel.ports == {"h"}


def test_unmark_clears_state_declaration():
    result = apply_move(THERMAL, Selection(), kind="mark",
                        variable="h", role="states")
    assert result["selection"].state_variables == {"h"}
    result = apply_move(THERMAL, result["selection"], kind="unmark",
                        variable="h")
    assert result["selection"].state_variables == set()


# ---------------------------------------------------------------------------
# Moves: boundary variables default to input-ness (R-INS-15)
# ---------------------------------------------------------------------------

# A chain whose open end has exactly one candidate — the auto-pull
# would normally cascade straight through it:
#   B2: y := g(w)    consumed by the algebra
#   B3: w := fV      w uniquely definable; fV is a flow-typed boundary
FLOWS = dict(THERMAL)
FLOWS.update({
    "B2": _eq("B2", "y", ["h", "w"]),
    "B3": _eq("B3", "w", ["fV"]),
    "CONV": _eq("CONV", "fV", ["fmc"]),
})


def test_boundary_var_definer_not_pulled():
    """fV is uniquely definable (CONV) — but it is flow-typed: merely
    consuming it does not pull the conversion.  The user marks it a
    port (or explicitly picks the definer if the conversion genuinely
    belongs inside)."""
    result = apply_move(FLOWS, Selection(sequence=["BAL", "SLOT", "B2"]),
                        kind="mark", variable="h", role="states",
                        boundary_vars={"fV"})
    sel = result["selection"]
    assert "B3" not in result["pulled"] or "CONV" not in result["pulled"]
    assert "CONV" not in sel.sequence


def test_boundary_var_pulled_when_output_demanded():
    """The transport-entity direction: the user declares the flow an
    output — explicit demand overrides the input default and the
    unique definer pulls."""
    result = apply_move(FLOWS, Selection(), kind="mark",
                        variable="fV", role="outputs",
                        boundary_vars={"fV"})
    assert "CONV" in result["pulled"]


def test_no_boundary_set_keeps_greedy_pull():
    """Without boundary information the legacy greedy behaviour is
    unchanged — the service layer, not the engine, knows the types."""
    result = apply_move(FLOWS, Selection(sequence=["BAL", "SLOT", "B2"]),
                        kind="mark", variable="h", role="states")
    assert "CONV" in result["selection"].sequence


# ---------------------------------------------------------------------------
# Service: coupling requirements — the effort side of the network coupling
# ---------------------------------------------------------------------------

def test_coupling_requirements_walk():
    """Port-declared flows surface the efforts the transport chain
    consumes: parameters stay silent (auto-supplied), flows recurse
    transitively, already-demanded outputs drop off the advisory."""
    from types import SimpleNamespace as NS
    from backend.behaviour.service import _coupling_requirements
    variables = {
        "fV": NS(type="flow", label="fV"),
        "fmc": NS(type="flow", label="fmc"),
        "kConv": NS(type="parameter", label="kConv"),
        "p_mech": NS(type="secondary-state", label="p_mech"),
    }
    equations = {
        "CONV": _eq("CONV", "fV", ["fmc"]),
        "T1": _eq("T1", "fmc", ["kConv", "p_mech"]),
    }
    # parameters are auto-supplied → silent in the advisory
    out = _coupling_requirements(variables, equations,
                                 Selection(ports={"fV"}), {"kConv"})
    assert [c["variable"] for c in out] == ["p_mech"]
    assert out[0]["required_by"] == ["fmc"]
    # demanded as output → no longer advisory
    out = _coupling_requirements(
        variables, equations,
        Selection(ports={"fV"}, outputs={"p_mech"}), {"kConv"})
    assert out == []
    # no port flow → no advisory at all
    out = _coupling_requirements(variables, equations,
                                 Selection(), set())
    assert out == []


def _seed_flow_chain():
    """A state chain whose balance consumes a dangling flow.

    var_m (state) ← slot eq_mS; the rate var_dm is defined by eq_bal
    reading the flow-typed var_fmc, whose own definer eq_conv consumes
    the effort var_p and the parameter var_k.  Mirrors the library's
    lumped-capacity shape: declaring the state cascades down to the
    flow, which must auto-port rather than pull the conversion in.
    """
    ont = "https://w3id.org/promo/ontology"
    axis = f"{ont}#axis_function_physical"

    def cls(term):
        return {axis: f"{ont}#term_function_{term}"}

    store = graph_store.get_store()
    g = store.ontology_graph
    store.add_variable_dict(g, {
        "iri": f"{ont}#var_m", "label": "m", "network": "physical",
        "classifications": cls("state"),
        "equations": {"E_mS": {
            "iri": f"{ont}#eq_mS", "internal_id": "E_mS",
            "rhs": "Integral( dm :: t in [ to, t ] )",
            "incidence_list": [f"{ont}#var_dm"],
        }},
    })
    store.add_variable_dict(g, {
        "iri": f"{ont}#var_dm", "label": "dm", "network": "physical",
        "equations": {"E_bal": {
            "iri": f"{ont}#eq_bal", "internal_id": "E_bal",
            "rhs": "fmc",
            "incidence_list": [f"{ont}#var_fmc"],
        }},
    })
    store.add_variable_dict(g, {
        "iri": f"{ont}#var_fmc", "label": "fmc", "network": "physical",
        "classifications": cls("flow"),
        "equations": {"E_conv": {
            "iri": f"{ont}#eq_conv", "internal_id": "E_conv",
            "rhs": "k * p",
            "incidence_list": [f"{ont}#var_k", f"{ont}#var_p"],
        }},
    })
    store.add_variable_dict(g, {
        "iri": f"{ont}#var_p", "label": "p", "network": "physical",
        "classifications": cls("effort"),
    })
    store.add_variable_dict(g, {
        "iri": f"{ont}#var_k", "label": "k", "network": "physical",
        "classifications": cls("parameter"),
    })
    # The slot's canonical tree — the structural time-integral
    # discriminator (same pattern as _seed_vars).
    attach_rhs_expression(
        g, URIRef(f"{ont}#eq_mS"),
        Expression(DEFINITE_INTEGRAL, (
            VariableReference(f"{ont}#var_dm"),
            VariableReference(f"{ont}#V_11"),
            VariableReference(f"{ont}#V_21"),
            VariableReference(f"{ont}#V_11"),
        )))
    return store


def test_dangling_flow_auto_ports_on_move(client):
    """Input-ness needs no gesture: a consumed flow with no definer
    in the selection auto-ports on the move endpoint — the coupling
    advisory then fires without a single click."""
    _seed_flow_chain()
    ont = "https://w3id.org/promo/ontology"
    et = f"{ont}#Lumped"
    # state m declared → cascade consumes the dangling flow fmc
    r = client.post("/api/behaviour/move", json={
        "entity_type": et, "kind": "mark",
        "variable": f"{ont}#var_m", "role": "states"})
    assert r.status_code == 200
    out = r.json()
    assert f"{ont}#var_fmc" in out["selection"]["ports"]
    assert not any(u["variable"] == f"{ont}#var_fmc"
                   for u in out["report"]["unresolved"])
    # the conversion's definer stays outside — input-ness by default
    assert f"{ont}#eq_conv" not in out["selection"]["sequence"]
    # the effort demand surfaces unprompted; the parameter stays silent
    req = out["report"]["coupling_requirements"]
    assert any(c["variable"] == f"{ont}#var_p" for c in req)
    assert not any(c["variable"] == f"{ont}#var_k" for c in req)
    # explicit unmark is respected for that move — no re-porting loop
    r = client.post("/api/behaviour/move", json={
        **out["selection"], "kind": "unmark",
        "variable": f"{ont}#var_fmc"})
    assert f"{ont}#var_fmc" not in r.json()["selection"]["ports"]


# ---------------------------------------------------------------------------
# Engine: degenerate inversion resolution (the closure-level inverse box)
# ---------------------------------------------------------------------------

def test_inversion_resolves_single_open_incidence():
    """The caloric constraint's lhs is integrator-owned (the slot
    claims h); every other incidence is pinned except T — inversion
    resolves T, no duplicate-definition conflict, closure holds."""
    report = evaluate(THERMAL, Selection(
        sequence=["BAL", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}))
    assert report.inverted == {"temp": "CAL"}
    assert report.defined["temp"] == "CAL"
    assert report.defined["h"] == "SLOT"      # the slot keeps the state
    assert report.defined["dh"] == "BAL"
    assert not any(c.kind == "duplicate_definition"
                   for c in report.conflicts)
    assert report.closed


def test_inversion_resolution_is_order_independent():
    """The slot wins the state whichever sequence position it holds —
    the discriminator is structural (time integral), not ordering."""
    report = evaluate(THERMAL, Selection(
        sequence=["CAL", "BAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}))
    assert report.inverted == {"temp": "CAL"}
    assert report.defined["h"] == "SLOT"
    assert report.closed


def test_output_demand_does_not_auto_pin_inversion():
    """An output is a demand, not a value endpoint: even when its
    variable carries a class-based auto-instantiation hint, the hint
    must not pin the inversion's single open incidence."""
    report = evaluate(THERMAL, Selection(
        sequence=["BAL", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}),
        auto_instantiated={"temp"})
    assert report.inverted == {"temp": "CAL"}
    assert report.closed


def test_duplicate_slot_never_inversion_resolves():
    """Slots are forward-only even when they lose their lhs: a
    duplicate slot with exactly one open incidence is a conflict, not
    an inversion resolution."""
    graph = _graph(
        _eq("BAL", "dh", ["flow"]),
        _eq("SLOT", "h", ["dh"], time_integral=True),
        _eq("SLOT2", "h", ["dh", "temp"], time_integral=True),
    )
    report = evaluate(graph, Selection(
        sequence=["BAL", "SLOT", "SLOT2"], base_equation="SLOT",
        ports={"flow"}))
    assert report.defined["h"] == "SLOT"
    assert "temp" not in report.defined
    assert report.inverted == {}
    conflict = [c for c in report.conflicts
                if c.kind == "duplicate_definition"
                and c.equation == "SLOT2"]
    assert conflict
    assert "forward-only" in conflict[0].detail


def test_inversion_pinned_lhs_counts_as_consumed():
    """The inversion's pinned lhs is an input to the numerical solve:
    its producer is not dead code, and the resolved target is not
    self-consuming merely because it appears in the incidence list."""
    graph = _graph(
        _eq("Z", "z", []),
        _eq("PROD", "x", ["z"]),
        _eq("INV", "x", ["y"]),
    )
    report = evaluate(graph, Selection(
        sequence=["Z", "PROD", "INV"], outputs={"y"}))
    assert report.inverted == {"y": "INV"}
    assert report.unconsumed == []
    assert report.closed


def test_inversion_orders_after_algebraic_lhs_producer():
    """Reordering respects the inversion's read of its pinned lhs even
    when that lhs is algebraic rather than integrator-supplied."""
    graph = _graph(
        _eq("Z", "z", []),
        _eq("PROD", "x", ["z"]),
        _eq("INV", "x", ["y"]),
    )
    result = apply_move(graph, Selection(
        sequence=["Z", "PROD", "INV"], outputs={"y"}),
        kind="reorder", sequence=["INV", "Z", "PROD"])
    sequence = result["selection"].sequence
    assert sequence.index("PROD") < sequence.index("INV")
    assert evaluate(graph, result["selection"]).closed


def test_inversion_lhs_dependency_cycle_is_reported():
    """If the pinned lhs producer itself reads the inversion target,
    the lhs is not independently pinned: the resulting non-state cycle
    remains a closure violation."""
    graph = _graph(
        _eq("PROD", "x", ["y"]),
        _eq("INV", "x", ["y"]),
    )
    report = evaluate(graph, Selection(
        sequence=["PROD", "INV"], outputs={"y"}))
    assert report.inverted == {"y": "INV"}
    assert report.cycles
    assert not report.closed


def test_overconstraint_zero_open_incidence_is_a_conflict():
    """When T is otherwise determined too, the caloric constraint
    resolves nothing — an overconstraint, reported as before."""
    graph = dict(THERMAL)
    graph["E_T"] = EquationInfo(iri="E_T", lhs="temp", incidence=[])
    report = evaluate(graph, Selection(
        sequence=["BAL", "E_T", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}))
    assert "CAL" not in report.defined.values() \
        or report.defined.get("temp") != "CAL"
    conflict = [c for c in report.conflicts
                if c.kind == "duplicate_definition" and c.equation == "CAL"]
    assert conflict
    assert "overconstraint" in conflict[0].detail


def test_implicit_block_two_open_incidences_is_beyond_degenerate():
    """Two open incidences are an implicit block — the degenerate
    machinery refuses it and the conflict says so."""
    report = evaluate(THERMAL, Selection(
        sequence=["BAL", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href"}, ports={"flow"},
        outputs={"temp"}))
    conflict = [c for c in report.conflicts
                if c.kind == "duplicate_definition" and c.equation == "CAL"]
    assert conflict
    assert "implicit block" in conflict[0].detail
    assert "temp" not in report.defined


def test_algebraic_equation_cannot_claim_a_state():
    """State integrator-ownership is strict: an algebraic equation on
    the state lhs must inversion-resolve or conflict — it never
    defines the state causally, even with no slot present."""
    graph = _graph(
        _eq("ALG", "s", ["x"]),
        _eq("E2", "x", ["q"]),
    )
    report = evaluate(graph, Selection(
        sequence=["ALG", "E2"], base_equation="ALG",
        ports={"q"}))
    # x is determined by E2, q is a port: zero open incidences —
    # overconstraint, and s is never causally defined.
    assert report.defined.get("s") is None
    assert any(c.kind == "duplicate_definition" and c.equation == "ALG"
               for c in report.conflicts)
    assert any("no integrator-slot relation" in w
               for w in report.warnings)


def test_slot_completeness_warning_without_time_integral():
    """A declared state with no slot relation in the sequence warns —
    the integrator owns the variable but nothing defines the slot."""
    report = evaluate(THERMAL, Selection(
        sequence=["BAL"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"}))
    assert any("no integrator-slot relation" in w
               for w in report.warnings)


def test_reclose_keeps_inversion_resolving_duplicate():
    """The reorder path re-closes: CAL survives dedupe and reachability
    pruning because inversion makes it the definer of the output T."""
    result = apply_move(THERMAL, Selection(
        sequence=["BAL", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}),
        kind="reorder", sequence=["BAL", "CAL", "SLOT"])
    sel = result["selection"]
    assert "CAL" in sel.sequence
    assert "SLOT" in sel.sequence
    assert result["pruned"] == []
    report = evaluate(THERMAL, sel)
    assert report.closed
    assert report.inverted == {"temp": "CAL"}


def test_inversion_lhs_read_roots_state_chain_in_cone():
    """The inversion reads its pinned lhs — so when the inversion is
    the output's definer, the slot/balance chain producing that lhs
    is reachable through it.  Regression: the probe's thermal chain
    reported unreachable because the cone walk followed incidences
    only, and H is E_86's lhs, not an incidence."""
    report = evaluate(THERMAL, Selection(
        sequence=["BAL", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}))
    assert not any("not reachable" in w for w in report.warnings)
    assert report.closed


def test_declared_state_roots_its_slot_without_consumers():
    """A declared state is itself the demand: its slot chain stays
    reachable even when nothing reads the accumulated state back —
    the integrator carries it because it was declared (the momentum
    state P in etype_lumped, whose export is the rate, not P)."""
    graph = _graph(
        _eq("BAL_M", "dm", ["flow"], ),
        _eq("SLOT_M", "m", ["dm"], time_integral=True),
        _eq("BAL_P", "dp", ["fP"]),
        _eq("SLOT_P", "p", ["dp"], time_integral=True),
    )
    result = apply_move(graph, Selection(
        sequence=["BAL_M", "BAL_P", "SLOT_P", "SLOT_M"],
        base_equation="SLOT_M",
        ports={"flow", "fP"},
        outputs={"dp"},                    # the rate exports, not p
        state_variables={"m", "p"}),
        kind="reorder",
        sequence=["BAL_M", "BAL_P", "SLOT_P", "SLOT_M"])
    assert "SLOT_P" in result["selection"].sequence
    assert "BAL_P" in result["selection"].sequence
    report = evaluate(graph, result["selection"])
    assert not any("not reachable" in w for w in report.warnings)
    assert report.closed


def test_reclose_prunes_true_duplicate_loser():
    """An overconstraining duplicate still prunes in re-close exactly
    as plain duplicates always did."""
    graph = dict(THERMAL)
    graph["E_T"] = EquationInfo(iri="E_T", lhs="temp", incidence=[])
    result = apply_move(graph, Selection(
        sequence=["BAL", "E_T", "CAL", "SLOT"], base_equation="SLOT",
        instantiated={"href", "cp", "tref"}, ports={"flow"},
        outputs={"temp"}),
        kind="reorder", sequence=["BAL", "E_T", "CAL", "SLOT"])
    assert "CAL" in result["pruned"]
    assert "CAL" not in result["selection"].sequence


# ---------------------------------------------------------------------------
# Engine: frontier suggestions
# ---------------------------------------------------------------------------

def test_frontier_suggests_reachable_resolver():
    """The frontier lists equations that resolve an open variable and are
    reachable from the selected base cone."""
    report = evaluate(CHAIN, Selection(sequence=["E1"], base_equation="E1"))
    assert report.frontier == ["E2"]


def test_frontier_empty_when_closed():
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"p"}, ports={"q"}))
    assert report.frontier == []
    assert report.closed


def test_frontier_reachable_from_stateless_sequence():
    graph = _graph(_eq("E1", "f", ["a"]), _eq("E2", "a", []))
    report = evaluate(graph, Selection(sequence=["E1"]))
    assert report.frontier == ["E2"]


# ---------------------------------------------------------------------------
# Engine: conflicts & ordering
# ---------------------------------------------------------------------------

def test_duplicate_definition_conflict():
    graph = _graph(_eq("E1", "s"), _eq("E2", "s"), _eq("E3", "s"))
    report = evaluate(graph, Selection(
        sequence=["E2", "E1"], base_equation="E1"))
    kinds = [c.kind for c in report.conflicts]
    assert "duplicate_definition" in kinds
    assert not report.closed


def test_role_conflicts():
    graph = _graph(_eq("E1", "s", ["x"]), _eq("E2", "x"))
    report = evaluate(graph, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"x"}, ports={"x", "z"}))
    kinds = {c.kind for c in report.conflicts}
    assert "defined_and_instantiated" in kinds
    assert "defined_and_port" in kinds
    assert "instantiated_and_port" in kinds   # x is in both sets


def test_order_violation_late_dependency():
    """E2 consumes x before the equation defining it — not lower-
    triangular."""
    graph = _graph(
        _eq("E1", "s", ["y"]),
        _eq("E2", "y", ["x"]),
        _eq("E3", "x"),
    )
    report = evaluate(graph, Selection(
        sequence=["E2", "E3", "E1"], base_equation="E1"))
    assert report.order_violations
    assert report.order_violations[0].equation == "E2"
    assert report.order_violations[0].defined_by == "E3"
    assert not report.closed


def test_any_base_equation_yields_state_variable():
    """A base equation's LHS is always the privileged cycle variable,
    independent of ontology class."""
    graph = _graph(
        EquationInfo(iri="E1", lhs="a", lhs_class="generic",
                     incidence=["b"], time_integral=True),
        EquationInfo(iri="E2", lhs="b", lhs_class="generic",
                     incidence=[]),
    )
    report = evaluate(graph, Selection(
        sequence=["E2", "E1"], base_equation="E1"))
    assert report.state_variable == "a"
    assert report.cycles == []
    assert report.closed


def test_base_equation_must_close_sequence():
    report = evaluate(CHAIN, Selection(
        sequence=["E1", "E2"], base_equation="E1",
        instantiated={"p"}, ports={"q"}))
    assert any(v.equation == "E1" for v in report.order_violations)


def test_unknown_equation_conflict():
    report = evaluate(CHAIN, Selection(sequence=["E1", "ZZZ"],
                                       base_equation="E1"))
    assert any(c.kind == "unknown_equation" for c in report.conflicts)


def test_unused_port_warns():
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"p"}, ports={"q", "unused"}))
    assert any("unused" in w for w in report.warnings)
    assert report.closed          # warnings do not block closure


def test_unreferenced_instantiated_no_warning():
    """An instantiated mark with no internal reference is a legitimate
    interface declaration (bound value provided outward), not a hint."""
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"p", "provided"}, ports={"q"}))
    assert not any("provided" in w for w in report.warnings)
    assert report.closed


def test_unreachable_equation_warns():
    """Evaluate-only view of an unmoved selection: an equation outside
    every root cone warns and blocks closure (§21 dead code)."""
    graph = _graph(
        _eq("E1", "s", ["p"]),
        _eq("E9", "other"),        # disconnected from the base cone
    )
    report = evaluate(graph, Selection(
        sequence=["E9", "E1"], base_equation="E1", instantiated={"p"}))
    assert any("E9" in w for w in report.warnings)
    assert report.unconsumed == ["other"]
    assert not report.closed


# ---------------------------------------------------------------------------
# Engine: auto-instantiated endpoints (constant/parameter class, bound value)
# ---------------------------------------------------------------------------

def test_auto_instantiated_resolves_without_marking():
    """A bound-value variable terminates the search on its own."""
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        ports={"q"}),
        auto_instantiated={"p"})
    assert report.unresolved == []
    assert [u.variable for u in report.auto_instantiated] == ["p"]
    assert report.closed


def test_auto_instantiated_offers_override_candidates():
    """The hint is overridable — candidate equations are still listed."""
    graph = _graph(
        _eq("E1", "s", ["p"], time_integral=True),
        _eq("E2", "p"),            # could define the constant anyway
    )
    report = evaluate(graph, Selection(
        sequence=["E1"], base_equation="E1"),
        auto_instantiated={"p"})
    assert report.unresolved == []
    assert report.auto_instantiated[0].candidates == ["E2"]
    assert report.closed


def test_auto_instantiated_overridden_by_equation():
    """Selecting a defining equation wins over the class hint."""
    graph = _graph(
        _eq("E1", "s", ["p"], time_integral=True),
        _eq("E2", "p"),
    )
    report = evaluate(graph, Selection(
        sequence=["E2", "E1"], base_equation="E1"),
        auto_instantiated={"p"})
    assert report.auto_instantiated == []
    assert report.defined["p"] == "E2"
    assert report.closed


def test_auto_instantiated_overridden_by_port():
    """An explicit port declaration wins over the class hint."""
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        ports={"p", "q"}),
        auto_instantiated={"p"})
    assert report.auto_instantiated == []
    assert report.unresolved == []
    assert report.closed


def test_auto_instantiated_unreferenced_not_listed():
    """Auto vars the selection never touches stay out of the report."""
    report = evaluate(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"p"}, ports={"q"}),
        auto_instantiated={"p", "other_const"})
    assert [u.variable for u in report.auto_instantiated] == []
    assert report.closed


# ---------------------------------------------------------------------------
# Engine: §21 moves — every gesture is a re-closure
# ---------------------------------------------------------------------------

def _moved(graph, sel, **kw):
    return apply_move(graph, sel, **kw)["selection"]


def test_move_pick_base_then_pick_closes_chain():
    sel = _moved(CHAIN, Selection(), kind="pick_base", equation="E1")
    assert sel.base_equation == "E1"
    sel = _moved(CHAIN, sel, kind="pick", variable="x", equation="E2")
    sel = _moved(CHAIN, sel, kind="mark", variable="p",
                 role="instantiated")
    sel = _moved(CHAIN, sel, kind="mark", variable="q", role="ports")
    report = evaluate(CHAIN, sel)
    assert sel.sequence == ["E2", "E1"]       # ordered, base last
    assert report.closed


def test_move_pick_pulls_unique_definers():
    """p's only definer is pulled in automatically; x (two candidates)
    and q (none) stay open."""
    graph = _graph(
        _eq("E1", "s", ["x", "p", "q"], time_integral=True),
        _eq("E2", "x", ["s"]),
        _eq("E2b", "x"),
        _eq("E3", "p"),                        # unique definer of p
    )
    sel = _moved(graph, Selection(), kind="pick_base", equation="E1")
    sel = _moved(graph, sel, kind="pick", variable="x", equation="E2")
    assert "E3" in sel.sequence               # auto-pulled
    report = evaluate(graph, sel)
    assert {u.variable for u in report.unresolved} == {"q"}


def test_move_delete_cascades_exclusive_cone():
    """Deleting E2 drops its exclusive provider E3; x reopens."""
    graph = _graph(
        _eq("E1", "s", ["x", "p"], time_integral=True),
        _eq("E2", "x", ["s", "q"]),
        _eq("E3", "q"),                        # only feeds E2
    )
    sel = _moved(graph, Selection(), kind="pick_base", equation="E1")
    sel = _moved(graph, sel, kind="pick", variable="x", equation="E2")
    sel = _moved(graph, sel, kind="mark", variable="p",
                 role="instantiated")
    assert set(sel.sequence) == {"E1", "E2", "E3"}
    sel = _moved(graph, sel, kind="delete", equation="E2")
    assert sel.sequence == ["E1"]             # E3 pruned with E2's cone
    report = evaluate(graph, sel)
    assert {u.variable for u in report.unresolved} == {"x"}


def test_move_pick_exchanges_definer():
    """Picking a different equation for an already-defined variable
    swaps it and prunes the displaced cone."""
    graph = _graph(
        _eq("E1", "s", ["x", "p"], time_integral=True),
        _eq("E2", "x", ["s", "q"]),
        _eq("E2b", "x", ["p"]),                # alternative definer
        _eq("E3", "q"),
    )
    sel = _moved(graph, Selection(), kind="pick_base", equation="E1")
    sel = _moved(graph, sel, kind="pick", variable="x", equation="E2")
    sel = _moved(graph, sel, kind="pick", variable="x", equation="E2b")
    assert "E2" not in sel.sequence and "E2b" in sel.sequence
    assert "E3" not in sel.sequence           # exclusive cone pruned


def test_move_mark_endpoint_drops_definer():
    """Marking a defined variable instantiated/port ends its
    computation — the definer and its exclusive cone prune."""
    graph = _graph(
        _eq("E1", "s", ["x", "p"], time_integral=True),
        _eq("E2", "x", ["s", "q"]),
        _eq("E3", "q"),
    )
    sel = _moved(graph, Selection(), kind="pick_base", equation="E1")
    sel = _moved(graph, sel, kind="pick", variable="x", equation="E2")
    sel = _moved(graph, sel, kind="mark", variable="x",
                 role="instantiated")
    assert "E2" not in sel.sequence and "E3" not in sel.sequence
    assert "x" in sel.instantiated


def test_move_unpick_base_surfaces_cycle():
    """Removing the state endpoint leaves the integrator loop as an
    ordinary cycle — kept, reported, not silently wiped."""
    sel = _moved(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1"),
        kind="pick_base", equation=None)
    assert sel.base_equation is None
    assert set(sel.sequence) == {"E1", "E2"}
    report = evaluate(CHAIN, sel)
    assert report.cycles
    assert not report.closed


def test_move_reorder_yields_legal_order():
    """A desired permutation is a position hint; the engine emits the
    closest lower-triangular order."""
    graph = _graph(
        _eq("E1", "s", ["y"], time_integral=True),
        _eq("E2", "y", ["x"]),
        _eq("E3", "x"),
    )
    sel = _moved(graph, Selection(
        sequence=["E2", "E3", "E1"], base_equation="E1"),
        kind="reorder", sequence=["E2", "E3", "E1"])
    assert sel.sequence == ["E3", "E2", "E1"]


def test_move_reorder_prunes_unknown_equations():
    """Equations not in scope are dropped, not kept (found by auditing
    legacy artefacts — the filter kept them and the dedupe crashed)."""
    result = apply_move(CHAIN, Selection(
        sequence=["E2", "E_missing", "E1"], base_equation="E1"),
        kind="reorder", sequence=["E2", "E_missing", "E1"])
    assert result["pruned"] == ["E_missing"]
    assert result["selection"].sequence == ["E2", "E1"]


def test_move_output_demands_definer():
    """An output mark on an undefined variable opens a demand; the
    picker offers its definers and picking one closes it."""
    graph = _graph(
        _eq("E1", "f", ["a"]),
        _eq("E1b", "f", ["b"]),               # second definer — no pull
        _eq("E2", "a", []),
        _eq("E3", "b", []),
    )
    sel = _moved(graph, Selection(), kind="mark", variable="f",
                 role="outputs")
    report = evaluate(graph, sel)
    assert [u.variable for u in report.unresolved] == ["f"]
    assert report.unresolved[0].as_output
    assert sorted(report.frontier) == ["E1", "E1b"]
    sel = _moved(graph, sel, kind="pick", variable="f", equation="E1")
    report = evaluate(graph, sel)
    assert report.closed                      # E2 auto-pulled
    assert sel.sequence == ["E2", "E1"]


def test_move_output_mark_auto_pulls_unique_cone():
    """With a unique definer chain the mark alone closes the entity —
    there is no choice to offer."""
    graph = _graph(_eq("E1", "f", ["a"]), _eq("E2", "a", []))
    sel = _moved(graph, Selection(), kind="mark", variable="f",
                 role="outputs")
    assert sel.sequence == ["E2", "E1"]
    assert evaluate(graph, sel).closed


def test_move_output_roots_cone():
    """An equation needed only by an output survives — outputs are
    reachability roots alongside the base cone."""
    graph = _graph(
        _eq("E1", "s", ["x", "p"], time_integral=True),
        _eq("E2", "x", ["s", "q"]),
        _eq("E4", "m", ["s"]),                  # measurement off state
    )
    sel = _moved(graph, Selection(), kind="pick_base", equation="E1")
    sel = _moved(graph, sel, kind="pick", variable="x", equation="E2")
    sel = _moved(graph, sel, kind="mark", variable="p",
                 role="instantiated")
    sel = _moved(graph, sel, kind="mark", variable="q", role="ports")
    sel = _moved(graph, sel, kind="mark", variable="m",
                 role="outputs")
    sel = _moved(graph, sel, kind="pick", variable="m", equation="E4")
    report = evaluate(graph, sel)
    assert "E4" in sel.sequence
    assert report.closed


def test_move_unmark_output_prunes_cone():
    """Unmarking the only root of a based side-cone prunes it (§21:
    unreachable is a transient)."""
    graph = _graph(
        _eq("E1", "s", ["x", "p"], time_integral=True),
        _eq("E2", "x", ["s", "q"]),
        _eq("E4", "m", ["s"]),
    )
    sel = _moved(graph, Selection(
        sequence=["E4", "E2", "E1"], base_equation="E1",
        instantiated={"p"}, ports={"q"}, outputs={"m"}),
        kind="unmark", variable="m")
    assert "E4" not in sel.sequence


def test_move_mark_output_exclusive():
    """Output marking clears instantiated/port marks on the variable."""
    sel = _moved(CHAIN, Selection(
        sequence=["E2", "E1"], base_equation="E1",
        instantiated={"p", "x"}, ports={"q"}),
        kind="mark", variable="x", role="outputs")
    assert "x" in sel.outputs and "x" not in sel.instantiated


def test_prescribed_base_retains_balance():
    equations = _graph(_eq("balance", "rate", ["flow"]),
                       _eq("law", "flow", ["pressure"]))
    selection = Selection(sequence=["law", "balance"],
                          base_equation="balance", ports={"pressure"})
    result = apply_move(equations, selection, "mark", variable="rate",
                        role="instantiated")
    selected = result["selection"]
    assert selected.sequence == ["law", "balance"]
    assert selected.base_equation == "balance"
    assert selected.instantiated == {"rate"}
    report = evaluate(equations, selected)
    assert report.closed
    assert report.state_variable is None
    saved = apply_move(equations, selected, "reorder")["selection"]
    assert saved.instantiated == {"rate"}
    assert evaluate(equations, saved).closed
    restored = apply_move(equations, saved, "unmark", variable="rate")["selection"]
    assert evaluate(equations, restored).state_variable == "rate"


# ---------------------------------------------------------------------------
# Endpoint tests (real store in a throwaway data dir)
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(
            app, graph_iri="https://w3id.org/promo/ontology") as c:
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


def _seed_vars():
    """Two variables + equations in the working ontology graph.

    eq_E1 is the integrator slot — s is the time-integral result
    (corrected state semantics): its canonical RHS is a definite
    integral over the time coordinate, which is what makes the slot
    forward-only at closure.  eq_E2 is ordinary content feeding back
    on the state.
    """
    store = graph_store.get_store()
    g = store.ontology_graph
    store.add_variable_dict(g, {
        "iri": "https://w3id.org/promo/ontology#var_s",
        "label": "s", "network": "physical",
        "classifications": {
            "https://w3id.org/promo/ontology#axis_function_physical":
            "https://w3id.org/promo/ontology#term_function_state"},
        "equations": {"E_1": {
            "iri": "https://w3id.org/promo/ontology#eq_E1",
            "internal_id": "E_1",
            "rhs": "Integral( x :: t in [ to, t ] )",
            "incidence_list": ["https://w3id.org/promo/ontology#var_x"],
        }},
    })
    store.add_variable_dict(g, {
        "iri": "https://w3id.org/promo/ontology#var_x",
        "label": "x", "network": "physical",
        "classifications": {
            "https://w3id.org/promo/ontology#axis_function_physical":
            "https://w3id.org/promo/ontology#term_function_state"},
        "equations": {"E_2": {
            "iri": "https://w3id.org/promo/ontology#eq_E2",
            "internal_id": "E_2", "rhs": "s",
            "incidence_list": ["https://w3id.org/promo/ontology#var_s"],
        }},
    })
    # The slot's canonical tree: Integral( x :: t in [ to, t ] ) with
    # the floor time-coordinate IRI — the structural slot discriminator.
    time_t = "https://w3id.org/promo/ontology#V_11"
    time_to = "https://w3id.org/promo/ontology#V_21"
    var_x = "https://w3id.org/promo/ontology#var_x"
    attach_rhs_expression(
        g, URIRef("https://w3id.org/promo/ontology#eq_E1"),
        Expression(DEFINITE_INTEGRAL, (
            VariableReference(var_x),
            VariableReference(time_t),
            VariableReference(time_to),
            VariableReference(time_t),
        )))
    return store


def test_context_endpoint_lists_entity_types_and_equations(client):
    _seed_vars()
    r = client.get("/api/behaviour/context")
    assert r.status_code == 200
    body = r.json()
    assert any(et["label"] == "Lumped" for et in body["entity_types"])
    eq_iris = {e["iri"] for e in body["equations"]}
    assert "https://w3id.org/promo/ontology#eq_E1" in eq_iris
    var_iris = {v["iri"] for v in body["variables"]}
    assert "https://w3id.org/promo/ontology#var_s" in var_iris


def test_evaluate_endpoint(client):
    _seed_vars()
    r = client.post("/api/behaviour/evaluate", json={
        "entity_type": "https://w3id.org/promo/ontology#Lumped",
        "sequence": ["https://w3id.org/promo/ontology#eq_E2",
                     "https://w3id.org/promo/ontology#eq_E1"],
        "base_equation": "https://w3id.org/promo/ontology#eq_E1",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["closed"]
    assert body["state_variable"].endswith("#var_s")
    assert body["labels"]["https://w3id.org/promo/ontology#var_x"] == "x"


def test_assignment_roundtrip(client):
    _seed_vars()
    et = "https://w3id.org/promo/ontology#Lumped"
    payload = {
        "entity_type": et,
        "sequence": ["https://w3id.org/promo/ontology#eq_E2",
                     "https://w3id.org/promo/ontology#eq_E1"],
        "base_equation": "https://w3id.org/promo/ontology#eq_E1",
        "instantiated": [],
        "ports": [],
    }
    r = client.put("/api/behaviour/assignment", json=payload)
    assert r.status_code == 200
    assert r.json()["closed"]

    r = client.get("/api/behaviour/assignment",
                   params={"entity_type": et,
                           "graph": "https://w3id.org/promo/ontology"})
    assert r.status_code == 200
    body = r.json()
    assert body["sequence"] == payload["sequence"]
    assert body["base_equation"] == payload["base_equation"]
    assert any(v.endswith("#var_s") for v in body["state_variables"])
    assert body["closed"]

    r = client.delete("/api/behaviour/assignment",
                      params={"entity_type": et,
                           "graph": "https://w3id.org/promo/ontology"})
    assert r.status_code == 204
    r = client.get("/api/behaviour/assignment",
                   params={"entity_type": et,
                           "graph": "https://w3id.org/promo/ontology"})
    assert r.status_code == 404


def test_assignment_update_replaces_sequence(client):
    """A second PUT must not leave orphaned rdf:List cells behind."""
    _seed_vars()
    et = "https://w3id.org/promo/ontology#Lumped"
    base = "https://w3id.org/promo/ontology#eq_E1"
    client.put("/api/behaviour/assignment", json={
        "entity_type": et, "sequence": [base], "base_equation": base})
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": et,
        "sequence": ["https://w3id.org/promo/ontology#eq_E2", base],
        "base_equation": base})
    assert r.json()["closed"]
    r = client.get("/api/behaviour/assignment",
                   params={"entity_type": et,
                           "graph": "https://w3id.org/promo/ontology"})
    assert len(r.json()["sequence"]) == 2


def test_move_endpoint_recloses(client):
    """The /move channel returns the re-closed selection + report."""
    _seed_vars()
    et = "https://w3id.org/promo/ontology#Lumped"
    base = "https://w3id.org/promo/ontology#eq_E1"
    r = client.post("/api/behaviour/move", json={
        "entity_type": et, "kind": "pick_base", "equation": base})
    assert r.status_code == 200
    body = r.json()
    sel = body["selection"]
    assert sel["base_equation"] == base
    assert body["report"]["state_variable"].endswith("#var_s")
    # Pick the definer for x — auto order places it before the base.
    r = client.post("/api/behaviour/move", json={
        "entity_type": et, "kind": "pick",
        "variable": "https://w3id.org/promo/ontology#var_x",
        "equation": "https://w3id.org/promo/ontology#eq_E2",
        "sequence": sel["sequence"], "base_equation": base})
    assert r.status_code == 200
    body = r.json()
    assert body["selection"]["sequence"] == [
        "https://w3id.org/promo/ontology#eq_E2", base]
    assert body["report"]["closed"]


def test_assignment_outputs_roundtrip(client):
    """promo:hasOutputVariable persists on the artefact (§21)."""
    _seed_vars()
    et = "https://w3id.org/promo/ontology#Lumped"
    base = "https://w3id.org/promo/ontology#eq_E1"
    var_x = "https://w3id.org/promo/ontology#var_x"
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": et,
        "sequence": ["https://w3id.org/promo/ontology#eq_E2", base],
        "base_equation": base,
        "outputs": [var_x]})
    assert r.status_code == 200
    assert r.json()["outputs"] == [var_x]
    r = client.get("/api/behaviour/assignment",
                   params={"entity_type": et,
                           "graph": "https://w3id.org/promo/ontology"})
    assert r.json()["outputs"] == [var_x]
