"""Tests for the §19 instantiation builder.

Engine tests run on plain dicts; the endpoint test seeds a small model
(capacity —arc— diffusion transport —arc— capacity), variables,
equations and behaviour assignments into a throwaway store and checks
the assembled report.
"""

import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from rdflib import RDF, RDFS, BNode, Literal, URIRef
from rdflib.collection import Collection
from scipy.integrate import solve_ivp

from backend.core import graph_store
from backend.core.graph_store import PROMO
from backend.instantiate.builder import (
    AssignmentInfo,
    EntityInstantiation,
    EqBinding,
    EqInfo,
    IndexInfo,
    Instantiation,
    PortBinding,
    VarBinding,
    VarInfo,
    build,
)
from backend.instantiate.resolver import (
    ArcInfo,
    NodeInfo,
    SubIndexInfo,
    resolve,
)
from backend.equation.canonical import (
    ADD,
    DEFINITE_INTEGRAL,
    SOLVE_ROOT,
    TOTAL_DERIVATIVE,
    Expression,
    VariableReference,
    ic_targets,
)
from backend.equation.canonical_rdf import attach_rhs_expression
from backend.equation.compile_space import CompileSpace, Index, Variable
from backend.equation.errors import VarError
from backend.equation.units import Units
from backend.instantiate.service import _ic_needs
from backend.instantiate.emit_common import emit_data
from backend.instantiate.emit_julia import _Julia, emit_julia
from backend.instantiate.emit_matlab import _Matlab, emit_matlab
from backend.instantiate.emit_python import _Python, emit_python
from backend.instantiate.structure import structural_diagnostics
from backend.instantiate.fbuilder import build as fbuild
from backend.instantiate.plan import (
    CodePlan,
    Gather,
    ParamSlot,
    PlanBlock,
    StateSlot,
    code_plan_from_dict,
    plan,
    sub_plan_slice,
)
from backend.instantiate.scheduler import schedule
from backend.main import app
from backend.testing import GraphClient

BASE = "https://w3id.org/promo/ontology"


def _et(frag: str) -> str:
    return f"{BASE}#etype_{frag}"


def _idx(frag: str) -> str:
    return f"{BASE}#{frag}"


def _var(frag: str) -> str:
    return f"{BASE}#var_{frag}"


def _eq(frag: str) -> str:
    return f"{BASE}#eq_{frag}"


def _tok(frag: str) -> str:
    return f"{BASE}#tok_{frag}"


# ---------------------------------------------------------------------------
# Shared fixture: c1 —a1— t1 —a2— c2  (diffusion transport between capacities)
# ---------------------------------------------------------------------------

NODES = {
    "c1": NodeInfo("c1", _et("lumped_capacity")),
    "t1": NodeInfo("t1", _et("diffusion_transport")),
    "c2": NodeInfo("c2", _et("lumped_capacity")),
}

ARCS = {
    "a1": ArcInfo("a1", "c1", "t1", "token-flow"),
    "a2": ArcInfo("a2", "t1", "c2", "token-flow"),
}

PARENTS = {
    _et("diffusion_transport"): _et("mass_transport"),
    _et("mass_transport"): _et("transport_system"),
}

SUB_INDICES = {
    _idx("idx_arc_diffusion"): SubIndexInfo(
        _idx("idx_arc_diffusion"), _idx("idx_arc"),
        _et("diffusion_transport"), "A_diff"),
}

INDICES = {
    _idx("idx_node"): IndexInfo(_idx("idx_node"), source="node",
                                short_name="N"),
    _idx("idx_arc"): IndexInfo(_idx("idx_arc"), source="arc",
                               short_name="A"),
    _idx("idx_arc_diffusion"): IndexInfo(
        _idx("idx_arc_diffusion"), sub_index_of=_idx("idx_arc"),
        short_name="A_diff"),
    _idx("idx_x"): IndexInfo(
        _idx("idx_x"), source="coordinate",
        sub_index_of=_idx("idx_arc"), short_name="X"),
    _idx("idx_species"): IndexInfo(_idx("idx_species"), source="token",
                                   short_name="S"),
    _idx("idx_reaction_q"): IndexInfo(_idx("idx_reaction_q"),
                                      source="conversion",
                                      short_name="q"),
}

TOKEN_PARENTS = {_tok("observation"): _tok("signal")}
TOKEN_KINDS = {
    _tok("mass"): "conserved",
    _tok("signal"): "reference",
    _tok("observation"): "reference",
}

VARIABLES = {
    _var("m"): VarInfo(_var("m"), "mass", "V_1",
                       index_structures=[_idx("idx_node")],
                       tokens=[_tok("mass")]),
    _var("p"): VarInfo(_var("p"), "pressure", "V_2",
                       index_structures=[_idx("idx_node")],
                       tokens=[_tok("mass")], port_variable=True),
    # §43: unflagged function:flow — exportable by classification,
    # so the flow-port tests exercise the new path without a flag.
    _var("J"): VarInfo(_var("J"), "diffusive flow", "V_3",
                       index_structures=[_idx("idx_arc_diffusion")],
                       tokens=[_tok("mass")], flow=True),
    _var("F"): VarInfo(_var("F"), "F_diff", "V_4",
                       index_structures=[_idx("idx_node"),
                                         _idx("idx_arc_diffusion")],
                       var_class="constant"),
    _var("k"): VarInfo(_var("k"), "conductivity", "V_5",
                       var_class="parameter"),
    _var("p_in"): VarInfo(_var("p_in"), "effort in", "V_6",
                          index_structures=[_idx("idx_arc_diffusion")],
                          tokens=[_tok("mass")]),
    _var("sig"): VarInfo(_var("sig"), "sigma", "V_sig",
                         index_structures=[_idx("idx_x")],
                         var_class="constant"),
}

EQUATIONS = {
    _eq("bal"): EqInfo(_eq("bal"), _var("m"), [_var("F"), _var("J")],
                       "E_1", rhs="reduceSum(V_4 * V_3, A_diff)"),
    _eq("prop"): EqInfo(_eq("prop"), _var("p"), [_var("m")], "E_2",
                        rhs="V_1"),
    _eq("flow"): EqInfo(_eq("flow"), _var("J"),
                        [_var("k"), _var("p_in")], "E_3",
                        rhs="V_5 * V_6"),
}

ASSIGNMENTS = {
    _et("lumped_capacity"): AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal"), _eq("prop")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],
        ports=[_var("J")],
        closed=True),
    _et("diffusion_transport"): AssignmentInfo(
        entity_type=_et("diffusion_transport"),
        sequence=[_eq("flow")],
        # no base_equation: a stateless transport has no balance, so
        # no state variable — J stays a defined var.
        ports=[_var("p_in")],
        instantiated=[_var("k")],
        closed=True),
}


def _build(nodes=NODES, arcs=ARCS, assignments=ASSIGNMENTS,
           variables=VARIABLES, equations=EQUATIONS,
           species=None, species_index=None, reaction_index=None):
    memberships = resolve(nodes, arcs, SUB_INDICES, PARENTS)
    return build(nodes, arcs, memberships, SUB_INDICES, INDICES,
                 assignments, variables, equations,
                 TOKEN_PARENTS, TOKEN_KINDS,
                 species=species, species_index=species_index,
                 reaction_index=reaction_index)


def _entity(rep, et):
    return next(e for e in rep.entity_types if e.entity_type == et)


def _binding(entity, var):
    return next(v for v in entity.variables if v.var == var)


def test_literal_element_index_binds_declared_elements():
    """``promo:elements`` declares a fixed element set (e.g. the
    component axis ``{x,y,z}``) — bound to every var indexing it and
    published in ``report.indices`` (§41 fold dependency)."""
    c = _idx("idx_component")
    indices = {**INDICES,
               c: IndexInfo(c, source="component",
                            short_name="C", elements=["x", "y", "z"])}
    variables = {**VARIABLES,
                 _var("vcomp"): VarInfo(_var("vcomp"), "vel", "V_c",
                                        index_structures=[c],
                                        tokens=[_tok("mass")])}
    asg = {**ASSIGNMENTS,
           _et("lumped_capacity"): replace(
               ASSIGNMENTS[_et("lumped_capacity")],
               instantiated=[_var("vcomp")])}
    memberships = resolve(NODES, ARCS, SUB_INDICES, PARENTS)
    rep = build(NODES, ARCS, memberships, SUB_INDICES, indices,
                asg, variables, EQUATIONS,
                TOKEN_PARENTS, TOKEN_KINDS)
    assert rep.indices[c] == ["x", "y", "z"]
    cap = _entity(rep, _et("lumped_capacity"))
    assert _binding(cap, _var("vcomp")).indices[c] == ["x", "y", "z"]


def test_uncovered_flow_mechanism_flagged():
    """§30 continuity completeness (advisory): an incident arc whose
    mechanism no equation in the balance's cone touches conserves
    nothing — flagged, not gated."""
    nodes = {**NODES, "t4": NodeInfo("t4", _et("convection_transport"))}
    arcs = {**ARCS, "a4": ArcInfo("a4", "c1", "t4", "token-flow")}
    sub = {**SUB_INDICES,
           _idx("idx_arc_convection"): SubIndexInfo(
               _idx("idx_arc_convection"), _idx("idx_arc"),
               _et("convection_transport"), "A_conv")}
    parents = {**PARENTS,
               _et("convection_transport"): _et("mass_transport")}
    memberships = resolve(nodes, arcs, sub, parents)
    rep = build(nodes, arcs, memberships, sub, INDICES,
                ASSIGNMENTS, VARIABLES, EQUATIONS,
                TOKEN_PARENTS, TOKEN_KINDS)
    hits = [p for p in rep.problems if p.kind == "flow-uncovered"]
    assert len(hits) == 1
    assert "a4" in hits[0].message
    assert hits[0].entity_type == _et("lumped_capacity")


# ---------------------------------------------------------------------------
# Index element sets
# ---------------------------------------------------------------------------

def test_index_element_sets():
    rep = _build()
    assert rep.indices[_idx("idx_node")] == ["c1", "c2", "t1"]
    assert rep.indices[_idx("idx_arc")] == ["a1", "a2"]
    assert rep.indices[_idx("idx_arc_diffusion")] == ["a1", "a2"]


def test_empty_sub_index_yields_empty_set():
    sub = dict(SUB_INDICES)
    sub[_idx("idx_arc_heat")] = SubIndexInfo(
        _idx("idx_arc_heat"), _idx("idx_arc"), _et("heat_transport"),
        "A_heat")
    memberships = resolve(NODES, ARCS, sub, PARENTS)
    rep = build(NODES, ARCS, memberships, sub, INDICES,
                ASSIGNMENTS, VARIABLES, EQUATIONS,
                TOKEN_PARENTS, TOKEN_KINDS)
    assert rep.indices[_idx("idx_arc_heat")] == []


# ---------------------------------------------------------------------------
# Variable bindings
# ---------------------------------------------------------------------------

def test_local_var_binds_node_elements():
    rep = _build()
    cap = _entity(rep, _et("lumped_capacity"))
    m = _binding(cap, _var("m"))
    assert m.role == "state"
    assert m.binding == "local"
    assert m.indices[_idx("idx_node")] == ["c1", "c2"]   # N_T, not all N
    assert m.instance == "V_1@etype_lumped_capacity"


def test_arc_indexed_var_binds_incident_members():
    rep = _build()
    tr = _entity(rep, _et("diffusion_transport"))
    j = _binding(tr, _var("J"))
    assert j.role == "defined"
    assert j.binding == "local"
    assert j.indices[_idx("idx_arc_diffusion")] == ["a1", "a2"]


def test_incidence_var_binds_matrix():
    rep = _build()
    cap = _entity(rep, _et("lumped_capacity"))
    f = _binding(cap, _var("F"))
    assert f.binding == "incidence"
    assert f.matrix == _idx("idx_arc_diffusion")
    # The bound element sets define the restricted matrix's
    # rows/cols for codegen (the matrix IS the binding, but its
    # extent comes from these).
    assert f.indices[_idx("idx_node")] == ["c1", "c2"]
    assert f.indices[_idx("idx_arc_diffusion")] == ["a1", "a2"]


def test_incidence_requires_constant_class():
    """A non-constant [N,A]-indexed variable is data, not F — it never
    takes the incidence matrix (here: an unmarked external input)."""
    variables = dict(VARIABLES)
    variables[_var("F")] = VarInfo(
        _var("F"), "F_diff", "V_4",
        index_structures=[_idx("idx_node"), _idx("idx_arc_diffusion")],
        var_class="state")
    rep = _build(variables=variables)
    cap = _entity(rep, _et("lumped_capacity"))
    f = _binding(cap, _var("F"))
    assert f.binding == "input"      # data, not incidence
    assert f.matrix is None
    assert f.indices[_idx("idx_node")] == ["c1", "c2"]
    assert f.indices[_idx("idx_arc_diffusion")] == ["a1", "a2"]
    assert any(p.kind == "unmarked-input" for p in rep.problems)


def test_parameter_and_constant_bindings():
    rep = _build()
    tr = _entity(rep, _et("diffusion_transport"))
    k = _binding(tr, _var("k"))
    assert k.role == "parameter" and k.binding == "parameter"

    const = VarInfo(_var("half"), "half", "V_9", value="0.5",
                    var_class="constant")
    variables = dict(VARIABLES)
    variables[_var("half")] = const
    equations = dict(EQUATIONS)
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("half")], "E_2")
    rep = _build(variables=variables, equations=equations)
    cap = _entity(rep, _et("lumped_capacity"))
    h = _binding(cap, _var("half"))
    assert h.binding == "constant" and h.value == "0.5"


def test_sequence_lhs_beats_class_parameter_fallback():
    """A parameter-classed variable that survives as a sequence lhs is
    COMPUTED by the entity — the assignment's computation plan outranks
    the library-level BOUND_KINDS fallback (charge_05: H and ahq are
    var_class 'parameter' yet equation-defined on the thermal lumps;
    class-first ordering emitted dead par reads in derivative() and
    stale closure captures in the t0 solve)."""
    equations = dict(EQUATIONS)
    equations[_eq("kcal")] = EqInfo(_eq("kcal"), _var("k"), [_var("m")],
                                    "E_4", rhs="V_1")
    asg = {**ASSIGNMENTS,
           _et("diffusion_transport"): replace(
               ASSIGNMENTS[_et("diffusion_transport")],
               sequence=[_eq("kcal"), _eq("flow")],
               instantiated=[])}
    rep = _build(assignments=asg, equations=equations)
    tr = _entity(rep, _et("diffusion_transport"))
    k = _binding(tr, _var("k"))
    assert k.role == "defined"
    assert k.binding == "local"


def test_unresolved_index_stays_symbolic():
    variables = dict(VARIABLES)
    variables[_var("c")] = VarInfo(
        _var("c"), "concentration", "V_7",
        index_structures=[_idx("idx_node"), _idx("idx_species")],
        tokens=[_tok("mass")])
    equations = dict(EQUATIONS)
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("c")], "E_2")
    rep = _build(variables=variables, equations=equations)
    cap = _entity(rep, _et("lumped_capacity"))
    c = _binding(cap, _var("c"))
    assert c.indices[_idx("idx_node")] == ["c1", "c2"]
    assert c.indices[_idx("idx_species")] is None   # not topology


def test_species_index_binds_from_distribution():
    """§20: with a species distribution, the species index binds to
    the union of species over the variable's topological extent —
    here the capacity's nodes."""
    from backend.instantiate.distribute import SpeciesDistribution
    variables = dict(VARIABLES)
    variables[_var("c")] = VarInfo(
        _var("c"), "concentration", "V_7",
        index_structures=[_idx("idx_node"), _idx("idx_species")],
        tokens=[_tok("mass")])
    equations = dict(EQUATIONS)
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("c")], "E_2")
    # c1 carries {A,B}, c2 carries {B,C} → the type's S = {A,B,C}.
    dist = SpeciesDistribution(
        nodes={"c1": {"A", "B"}, "c2": {"B", "C"}, "t1": set()},
        arcs={})
    rep = _build(variables=variables, equations=equations,
                 species=dist, species_index=_idx("idx_species"))
    cap = _entity(rep, _et("lumped_capacity"))
    c = _binding(cap, _var("c"))
    assert c.indices[_idx("idx_node")] == ["c1", "c2"]
    assert c.indices[_idx("idx_species")] == ["A", "B", "C"]


def test_reaction_index_binds_active_reactions():
    """§20: a ``[Q,S]``-indexed parameter (stoichiometry ν) binds Q to
    the union of *active* reactions over the type's nodes — hosted but
    starved reactions are not elements."""
    from backend.instantiate.distribute import SpeciesDistribution
    variables = dict(VARIABLES)
    variables[_var("nu")] = VarInfo(
        _var("nu"), "stoichiometry", "V_8",
        index_structures=[_idx("idx_reaction_q"), _idx("idx_species")],
        var_class="parameter")
    assignments = {et: AssignmentInfo(**{**a.__dict__})
                   for et, a in ASSIGNMENTS.items()}
    assignments[_et("lumped_capacity")].instantiated = [_var("nu")]
    # r1 fired on c1; c2 hosts r2 but its reactants never arrived.
    dist = SpeciesDistribution(
        nodes={"c1": {"A", "B"}, "c2": {"B", "C"}, "t1": set()},
        arcs={},
        reactions={"c1": {"r1"}, "c2": set()})
    rep = _build(assignments=assignments, variables=variables,
                 species=dist, species_index=_idx("idx_species"),
                 reaction_index=_idx("idx_reaction_q"))
    cap = _entity(rep, _et("lumped_capacity"))
    nu = _binding(cap, _var("nu"))
    assert nu.binding == "parameter"
    assert nu.indices[_idx("idx_reaction_q")] == ["r1"]
    assert nu.indices[_idx("idx_species")] == ["A", "B", "C"]


# ---------------------------------------------------------------------------
# Port resolution
# ---------------------------------------------------------------------------

def test_arc_indexed_port_binds_per_contact():
    """Transport's effort port binds to the peer capacity's exported
    effort at each incident arc — one binding per contact."""
    rep = _build()
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert len(ports) == 2                       # two contacts
    by_arc = {p.arc: p for p in ports}
    assert by_arc["a1"].status == "bound"
    assert by_arc["a1"].peer_var == _var("p")
    assert by_arc["a1"].element == "c1"          # p is node-indexed
    assert by_arc["a2"].element == "c2"


def test_event_dynamic_port_binds_contact_arcs():
    """§41: a node-declared port var on an event-dynamic entity
    binds its contact arcs under the reference coordinate ``X`` —
    the contacts ARE the coordinate elements.  The direction factor
    σ binds the ``direction`` literal: the per-contact signs of the
    transport's F row (+1 at the in-contact a1, −1 at the
    out-contact a2), so ``reduceSum(σ * p, X)`` is the through-drop.
    The plan carries the bound form to the emit-time check —
    declared-space typing would green-light the wrong math."""
    equations = dict(EQUATIONS)
    equations[_eq("flow")] = EqInfo(
        _eq("flow"), _var("J"),
        [_var("k"), _var("sig"), _var("p")],
        "E_3", rhs="V_5 * reduceSum(V_sig * V_2, X)")
    # J declared [N, A_diff] — the flow law produces a scalar
    # through-rate that broadcasts onto the contact arcs
    # (test_01's fmc shape).
    variables = dict(VARIABLES)
    variables[_var("J")] = VarInfo(
        _var("J"), "diffusive flow", "V_3",
        index_structures=[_idx("idx_node"), _idx("idx_arc_diffusion")],
        tokens=[_tok("mass")], port_variable=True)
    assignments = dict(ASSIGNMENTS)
    assignments[_et("diffusion_transport")] = AssignmentInfo(
        entity_type=_et("diffusion_transport"),
        sequence=[_eq("flow")],
        ports=[_var("p")],
        instantiated=[_var("k")],
        closed=True)
    memberships = resolve(NODES, ARCS, SUB_INDICES, PARENTS)
    rep = build(NODES, ARCS, memberships, SUB_INDICES, INDICES,
                assignments, variables, equations,
                TOKEN_PARENTS, TOKEN_KINDS,
                temporal_types={_et("diffusion_transport"):
                                "event-dynamic"},
                parents=PARENTS)
    ent = _entity(rep, _et("diffusion_transport"))
    p = _binding(ent, _var("p"))
    assert p.indices == {_idx("idx_x"): ["a1", "a2"]}
    sig = _binding(ent, _var("sig"))
    assert sig.binding == "direction"
    assert sig.indices == {_idx("idx_x"): ["a1", "a2"]}
    cp = plan(rep, schedule(rep),
              fbuild(NODES, ARCS, memberships, SUB_INDICES),
              equations, INDICES, variables=variables)
    blk = next(b for lvl in cp.levels for b in lvl
               if b.entity_type == _et("diffusion_transport"))
    assert blk.var_bound == {_var("p"): [_idx("idx_x")]}
    sig_slot = next(s for s in cp.params if s.var == _var("sig"))
    assert sig_slot.values == [1, -1]
    src = emit_python(cp, _emit_space())
    assert "broadcast" in src


def test_access_arc_shared_vars_bind_by_identity():
    """§57 — the DL pair's shared vars ride access arcs
    (carrier=reference): a signal-tokened port sees only reference
    arcs and binds the peer's exported same-IRI var — continuity
    by identity, the phase-boundary pair's coupling.  One access
    arc hosts BOTH reads (binding is direction-blind for
    non-carried vars); token-flow arcs cannot host them."""
    nodes = {
        "m": NodeInfo("m", _et("dl_metal")),
        "e": NodeInfo("e", _et("dl_elyte")),
        "x": NodeInfo("x", _et("lumped_capacity")),
    }
    arcs = {
        "ax": ArcInfo("ax", "m", "e", "reference"),
        "af": ArcInfo("af", "m", "x", "token-flow"),
    }
    variables = {
        _var("phi"): VarInfo(_var("phi"), "surface potential", "V_ph",
                             index_structures=[_idx("idx_node")],
                             tokens=[_tok("signal")],
                             port_variable=True, effort=True),
        _var("i"): VarInfo(_var("i"), "Faradaic current", "V_i",
                           index_structures=[_idx("idx_node")],
                           tokens=[_tok("signal")],
                           port_variable=True),
        _var("q"): VarInfo(_var("q"), "charge", "V_q",
                           index_structures=[_idx("idx_node")],
                           tokens=[_tok("mass")]),
        _var("p"): VarInfo(_var("p"), "effort", "V_p",
                           index_structures=[_idx("idx_node")],
                           tokens=[_tok("mass")]),
        _var("fe"): VarInfo(_var("fe"), "charge flow", "V_fe",
                            index_structures=[_idx("idx_node")],
                            tokens=[_tok("mass")],
                            port_variable=True),
        _var("s"): VarInfo(_var("s"), "stray signal", "V_s",
                           index_structures=[_idx("idx_node")],
                           tokens=[_tok("signal")]),
    }
    equations = {
        _eq("phi"): EqInfo(_eq("phi"), _var("phi"), [_var("q")],
                           "E_phi", rhs="V_q"),
        _eq("i"): EqInfo(_eq("i"), _var("i"), [_var("q")],
                         "E_i", rhs="V_q"),
        _eq("p"): EqInfo(_eq("p"), _var("p"), [_var("q")],
                         "E_p", rhs="V_q"),
        _eq("s"): EqInfo(_eq("s"), _var("s"), [_var("q")],
                         "E_s", rhs="V_q"),
    }
    assignments = {
        _et("dl_metal"): AssignmentInfo(
            entity_type=_et("dl_metal"),
            sequence=[_eq("phi")],
            outputs=[_var("phi")],
            ports=[_var("i"), _var("fe")],
            closed=True),
        _et("dl_elyte"): AssignmentInfo(
            entity_type=_et("dl_elyte"),
            sequence=[_eq("i")],
            outputs=[_var("i")],
            ports=[_var("phi")],
            closed=True),
        _et("lumped_capacity"): AssignmentInfo(
            entity_type=_et("lumped_capacity"),
            sequence=[_eq("p"), _eq("s")],
            closed=True),
    }
    rep = _build(nodes, arcs, assignments, variables, equations)
    m_ent = _entity(rep, _et("dl_metal"))
    e_ent = _entity(rep, _et("dl_elyte"))
    # Declared as ports on the demanding side.
    assert _binding(m_ent, _var("i")).binding == "port"
    assert _binding(e_ent, _var("phi")).binding == "port"
    ports = rep.ports
    # i — exported by the elyte half, read by the metal as the
    # Faradaic sink.  Identity match across the access arc, exactly
    # once.
    i_pbs = [p for p in ports if p.var == _var("i")]
    assert len(i_pbs) == 1
    i_pb = i_pbs[0]
    assert i_pb.node == "m"
    assert i_pb.status == "bound"
    assert i_pb.arc == "ax"
    assert i_pb.peer_node == "e"
    assert i_pb.peer_var == _var("i")
    assert i_pb.element == "e"
    # phi — exported by the metal half, read by the elyte for eta.
    # Same arc, opposite read direction: reference reads are
    # direction-blind for non-carried vars.
    phi_pbs = [p for p in ports if p.var == _var("phi")]
    assert len(phi_pbs) == 1
    phi_pb = phi_pbs[0]
    assert phi_pb.node == "e"
    assert phi_pb.status == "bound"
    assert phi_pb.arc == "ax"
    assert phi_pb.peer_node == "m"
    assert phi_pb.peer_var == _var("phi")
    assert phi_pb.element == "m"
    # The token-flow port rides its own carrier only; the signal
    # ports never see the token-flow arc — the stray signal var on
    # the charge peer could otherwise steal the binding.
    fe_pbs = [p for p in ports if p.var == _var("fe")]
    assert len(fe_pbs) == 1
    fe_pb = fe_pbs[0]
    assert fe_pb.status == "bound"
    assert fe_pb.arc == "af"
    assert fe_pb.peer_var == _var("p")
    assert all(p.arc != "af" for p in ports
               if p.var in (_var("phi"), _var("i")))


def test_access_arc_surface_triple_binds_once_per_identity():
    """charge_07 — the electrode surface is a triple's middle node:
    TWO access arcs (metal contact + elyte contact).  Each shared
    variable must bind exactly once, from whichever peer exports it —
    phi comes only from the metal, Apart_e only from the elyte.
    Per-contact emission would report effort-unavailable on the
    contact that cannot supply the var, and substitute-ambiguity
    where only token-comparable vars are visible; the access-carrier
    path binds by identity across the access channel instead."""
    nodes = {
        "m": NodeInfo("m", _et("dl_metal")),
        "s": NodeInfo("s", _et("dl_surface")),
        "e": NodeInfo("e", _et("dl_elyte")),
    }
    arcs = {
        "ams": ArcInfo("ams", "m", "s", "reference"),
        "aes": ArcInfo("aes", "e", "s", "reference"),
    }
    variables = {
        _var("phi"): VarInfo(_var("phi"), "surface potential", "V_ph",
                             index_structures=[_idx("idx_node")],
                             tokens=[_tok("signal")],
                             port_variable=True, effort=True),
        _var("apm"): VarInfo(_var("apm"), "metal partial", "V_am",
                             index_structures=[_idx("idx_node")],
                             tokens=[_tok("signal")],
                             port_variable=True),
        _var("ape"): VarInfo(_var("ape"), "elyte partial", "V_ae",
                             index_structures=[_idx("idx_node")],
                             tokens=[_tok("signal")],
                             port_variable=True),
        _var("xi"): VarInfo(_var("xi"), "extent", "V_xi",
                            index_structures=[_idx("idx_node")],
                            tokens=[_tok("signal")],
                            port_variable=True),
        _var("q"): VarInfo(_var("q"), "charge", "V_q",
                           index_structures=[_idx("idx_node")],
                           tokens=[_tok("mass")]),
    }
    equations = {
        _eq("phi"): EqInfo(_eq("phi"), _var("phi"), [_var("q")],
                           "E_phi", rhs="V_q"),
        _eq("apm"): EqInfo(_eq("apm"), _var("apm"), [_var("q")],
                           "E_apm", rhs="V_q"),
        _eq("ape"): EqInfo(_eq("ape"), _var("ape"), [_var("q")],
                           "E_ape", rhs="V_q"),
        _eq("xi"): EqInfo(_eq("xi"), _var("xi"), [_var("q")],
                          "E_xi", rhs="V_q"),
    }
    assignments = {
        _et("dl_metal"): AssignmentInfo(
            entity_type=_et("dl_metal"),
            sequence=[_eq("phi"), _eq("apm")],
            outputs=[_var("phi"), _var("apm")],
            ports=[_var("xi")],
            closed=True),
        _et("dl_elyte"): AssignmentInfo(
            entity_type=_et("dl_elyte"),
            sequence=[_eq("ape")],
            outputs=[_var("ape")],
            ports=[_var("xi")],
            closed=True),
        _et("dl_surface"): AssignmentInfo(
            entity_type=_et("dl_surface"),
            sequence=[_eq("xi")],
            outputs=[_var("xi")],
            ports=[_var("phi"), _var("apm"), _var("ape")],
            closed=True),
    }
    rep = _build(nodes, arcs, assignments, variables, equations)
    ports = rep.ports

    # phi on the surface — only the metal exports it: exactly one
    # binding, no effort-unavailable ghost on the elyte contact.
    phi_pbs = [p for p in ports if p.var == _var("phi")]
    assert len(phi_pbs) == 1
    assert phi_pbs[0].status == "bound"
    assert phi_pbs[0].peer_node == "m"
    assert phi_pbs[0].peer_var == _var("phi")

    # Apart_e — only the elyte exports it.  The metal contact exposes
    # token-comparable substitutes (Apart_m): substitutes must not
    # render the identity match ambiguous.
    ape_pbs = [p for p in ports if p.var == _var("ape")]
    assert len(ape_pbs) == 1
    assert ape_pbs[0].status == "bound"
    assert ape_pbs[0].peer_node == "e"
    assert ape_pbs[0].peer_var == _var("ape")

    # xi — exported by the surface, read back on BOTH phase nodes:
    # one binding per reading node.
    xi_pbs = [p for p in ports if p.var == _var("xi")]
    assert len(xi_pbs) == 2
    assert all(p.status == "bound" for p in xi_pbs)
    assert {p.node for p in xi_pbs} == {"m", "e"}
    assert all(p.peer_node == "s" for p in xi_pbs)

    # no access port may surface as a problem
    access_probs = [p for p in rep.problems
                    if "port" in p.kind and p.node == "s"]
    assert not access_probs


_COMPONENT_INDICES = {
    **INDICES,
    _idx("idx_component"): IndexInfo(
        _idx("idx_component"), source="component",
        short_name="C", elements=["x", "y", "z"]),
}


def _alignment_setup(nodes=None, arcs=None):
    """c1—a1—t1—a2—c2 with an e_align [X,C] consumer on the
    transport's law — the §41 X↔C seam fixture."""
    nodes = nodes or NODES
    arcs = arcs or ARCS
    variables = dict(VARIABLES)
    variables[_var("eal")] = VarInfo(
        _var("eal"), "e_align", "V_ea",
        index_structures=[_idx("idx_x"), _idx("idx_component")],
        var_class="constant")
    equations = dict(EQUATIONS)
    equations[_eq("flow")] = EqInfo(
        _eq("flow"), _var("J"),
        [_var("k"), _var("sig"), _var("eal")],
        "E_3", rhs="V_5 * reduceSum(V_ea * V_sig * V_2, X)")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("diffusion_transport")] = AssignmentInfo(
        entity_type=_et("diffusion_transport"),
        sequence=[_eq("flow")],
        instantiated=[_var("k")],
        closed=True)
    memberships = resolve(nodes, arcs, SUB_INDICES, PARENTS)
    rep = build(nodes, arcs, memberships, SUB_INDICES,
                _COMPONENT_INDICES, assignments, variables, equations,
                TOKEN_PARENTS, TOKEN_KINDS,
                temporal_types={_et("diffusion_transport"):
                                "event-dynamic"},
                parents=PARENTS)
    cp = plan(rep, schedule(rep),
              fbuild(nodes, arcs, memberships, SUB_INDICES),
              equations, _COMPONENT_INDICES, variables=variables)
    return rep, cp


def test_aligned_component_binds_e_align_table():
    """§41 X↔C: a constant [X,C] var binds the ``alignment`` literal —
    per contact (bound X order), the unit component vector of the
    touched node's declared ``promo:alignedComponent``.  t1 aligned
    to ``x`` → both its contacts emit the x row."""
    nodes = {**NODES,
             "t1": NodeInfo("t1", _et("diffusion_transport"),
                            alignment="x")}
    rep, cp = _alignment_setup(nodes=nodes)
    assert rep.node_alignments == {"t1": "x"}
    ent = _entity(rep, _et("diffusion_transport"))
    ea = _binding(ent, _var("eal"))
    assert ea.binding == "alignment"
    assert ea.indices == {_idx("idx_x"): ["a1", "a2"],
                          _idx("idx_component"): ["x", "y", "z"]}
    slot = next(s for s in cp.params if s.var == _var("eal"))
    assert slot.kind == "alignment"
    assert slot.values == [1, 0, 0, 1, 0, 0]


def test_alignment_problems_for_missing_and_bad_literals():
    """Undeclared and invalid placement literals surface as problems
    and emit zero rows — placement is inert until an e_align
    consumer binds (demand-driven)."""
    rep, cp = _alignment_setup()                     # t1: no literal
    slot = next(s for s in cp.params if s.var == _var("eal"))
    assert slot.values == [0] * 6
    hits = [p for p in rep.problems if p.kind == "alignment-undeclared"]
    assert len(hits) == 2                            # one per contact

    nodes = {**NODES,
             "t1": NodeInfo("t1", _et("diffusion_transport"),
                            alignment="w")}
    rep, cp = _alignment_setup(nodes=nodes)
    slot = next(s for s in cp.params if s.var == _var("eal"))
    assert slot.values == [0] * 6
    hits = [p for p in rep.problems if p.kind == "alignment-invalid"]
    assert len(hits) == 2


def test_alignment_per_node_and_ambiguous_contact():
    """Two same-type transports with different placements: each
    contact row carries its own node's component; an arc internal
    to the entity (two ends in scope) reports
    ``alignment-ambiguous`` — which side's X is it?"""
    nodes = {**NODES,
             "t1": NodeInfo("t1", _et("diffusion_transport"),
                            alignment="x"),
             "t2": NodeInfo("t2", _et("diffusion_transport"),
                            alignment="z"),
             "c3": NodeInfo("c3", _et("lumped_capacity"))}
    arcs = {**ARCS,
            "a3": ArcInfo("a3", "t1", "t2", "token-flow"),
            "a4": ArcInfo("a4", "t2", "c3", "token-flow")}
    rep, cp = _alignment_setup(nodes=nodes, arcs=arcs)
    ent = _entity(rep, _et("diffusion_transport"))
    ea = _binding(ent, _var("eal"))
    assert ea.indices[_idx("idx_x")] == ["a1", "a2", "a3", "a4"]
    slot = next(s for s in cp.params if s.var == _var("eal"))
    # a1→t1 (x), a2→t1 (x), a3 touches the entity at both ends → 0,
    # a4→t2 (z) — per-node alignment, one row per contact.
    assert slot.values == [1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1]
    hits = [p for p in rep.problems if p.kind == "alignment-ambiguous"]
    assert len(hits) == 1 and "a3" in hits[0].message


def test_exportable_flag_or_flow():
    """§43: exportable = flagged override OR function:flow — an
    unflagged non-flow stays internal, an unflagged flow exports."""
    assert VarInfo(_var("x"), port_variable=True).exportable
    assert VarInfo(_var("x"), flow=True).exportable
    assert not VarInfo(_var("x")).exportable


def test_flow_port_binds_at_arc_element():
    """Capacity's flow port binds to the transport's arc-indexed J —
    the element is the arc itself.  J is unflagged ``function:flow``
    (§43): classification alone makes it exportable."""
    rep = _build()
    ports = [p for p in rep.ports if p.var == _var("J")]
    assert len(ports) == 2                       # c1 via a1, c2 via a2
    by_node = {p.node: p for p in ports}
    assert by_node["c1"].status == "bound"
    assert by_node["c1"].peer_var == _var("J")
    assert by_node["c1"].element == "a1"         # J is arc-indexed
    assert by_node["c2"].element == "a2"


def test_absent_flow_port_is_silent():
    """§44: a declared flow port binding nothing — the contacts' peers
    export no comparable flow — is absent, not unbound: no problem, so
    the balance simply has no term for it.  A non-flow demand on the
    same topology still reports, and an effort keeps its dedicated
    status."""
    variables = dict(VARIABLES)
    variables[_var("f_heat")] = VarInfo(
        _var("f_heat"), "heat flow", "V_h",
        index_structures=[_idx("idx_arc")],
        tokens=[_tok("energy")], flow=True)
    variables[_var("q_heat")] = VarInfo(
        _var("q_heat"), "heat-like demand", "V_q",
        index_structures=[_idx("idx_arc")],
        tokens=[_tok("energy")])
    assignments = dict(ASSIGNMENTS)
    lumped = assignments[_et("lumped_capacity")]
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=lumped.entity_type, sequence=lumped.sequence,
        base_equation=lumped.base_equation,
        state_variables=list(lumped.state_variables),
        instantiated=list(lumped.instantiated),
        ports=[_var("J"), _var("f_heat"), _var("q_heat")],
        closed=True)
    rep = _build(assignments=assignments, variables=variables)
    # Absent: f_heat emits no PortBinding at all.
    assert not any(p.var == _var("f_heat") for p in rep.ports)
    # The non-flow twin on the same topology still reports unbound.
    assert any(p.var == _var("q_heat") and p.status == "unbound"
               for p in rep.ports)
    assert any(p.kind == "unbound-port" for p in rep.problems)


def test_unbound_and_ambiguous_ports():
    variables = dict(VARIABLES)
    # Peer defines nothing comparable: p carries an incomparable token
    # and the state m — though comparable — is unflagged → internal.
    variables[_var("p")] = VarInfo(_var("p"), "pressure", "V_2",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("energy")])
    rep = _build(variables=variables)
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert all(p.status == "unbound" for p in ports)
    assert any(pr.kind == "unbound-port" for pr in rep.problems)
    # …with the state-hidden hint.
    assert any("not exported" in pr.message for pr in rep.problems)

    # Two flagged comparable vars on the peer → ambiguous.
    variables = dict(VARIABLES)
    variables[_var("m")] = VarInfo(_var("m"), "mass", "V_1",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")],
                                  port_variable=True)
    rep = _build(variables=variables)
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert all(p.status == "ambiguous" for p in ports)
    assert any(pr.kind == "ambiguous-port" for pr in rep.problems)


def test_unflagged_secondary_state_binds():
    """R3: port_variable is an override, not a gate — an unflagged
    defined var carrying a comparable token is still a candidate."""
    variables = dict(VARIABLES)
    variables[_var("p")] = VarInfo(_var("p"), "pressure", "V_2",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")],
                                  port_variable=False)
    rep = _build(variables=variables)
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert all(p.status == "bound" for p in ports)
    assert all(p.peer_var == _var("p") for p in ports)


def test_flagged_state_exports():
    """Flagging the state marks it exportable — and preferred over
    unflagged same-token candidates."""
    variables = dict(VARIABLES)
    variables[_var("m")] = VarInfo(_var("m"), "mass", "V_1",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")],
                                  port_variable=True)
    variables[_var("p")] = VarInfo(_var("p"), "pressure", "V_2",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")],
                                  port_variable=False)
    rep = _build(variables=variables)
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert all(p.status == "bound" and p.peer_var == _var("m")
               for p in ports)


def test_flag_disambiguates_same_token_vars():
    """Two comparable defined vars: ambiguous unflagged, the flag
    selects the export."""
    variables = dict(VARIABLES)
    variables[_var("h")] = VarInfo(_var("h"), "enthalpy", "V_8",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")])
    variables[_var("p")] = VarInfo(_var("p"), "pressure", "V_2",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")],
                                  port_variable=False)
    equations = dict(EQUATIONS)
    equations[_eq("prop2")] = EqInfo(_eq("prop2"), _var("h"),
                                     [_var("m")], "E_5")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal"), _eq("prop"), _eq("prop2")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],
        ports=[_var("J")],
        closed=True)

    rep = _build(variables=variables, equations=equations,
                 assignments=assignments)
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert all(p.status == "ambiguous" for p in ports)

    variables[_var("h")] = VarInfo(_var("h"), "enthalpy", "V_8",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("mass")],
                                  port_variable=True)
    rep = _build(variables=variables, equations=equations,
                 assignments=assignments)
    ports = [p for p in rep.ports if p.var == _var("p_in")]
    assert all(p.status == "bound" and p.peer_var == _var("h")
               for p in ports)


def test_chained_port_follows_reference_direction():
    """§15 donor selection for a carried-through port (the chained
    ``c`` issue): the donor is the UPSTREAM end of the contact arc —
    ``reference_from`` (draw order when unset).  Forward a2
    (t1→c2): env donates through the transport.  Reversed a2
    (c2→t1): c2's own exported c donates."""
    c_var = _var("c")
    variables = dict(VARIABLES)
    variables[c_var] = VarInfo(
        c_var, "concentration", "V_7",
        index_structures=[_idx("idx_arc_diffusion"),
                          _idx("idx_species")],
        tokens=[_tok("mass")], port_variable=True)
    equations = dict(EQUATIONS)
    equations[_eq("cc")] = EqInfo(_eq("cc"), c_var, [_var("m")], "E_7")
    nodes = {
        "env": NodeInfo("env", _et("environment")),
        "t1": NODES["t1"],
        "c2": NODES["c2"],
    }
    assignments = {
        _et("environment"): AssignmentInfo(
            entity_type=_et("environment"),
            instantiated=[c_var], closed=True),
        _et("diffusion_transport"): AssignmentInfo(
            entity_type=_et("diffusion_transport"),
            ports=[c_var], closed=True),
        _et("lumped_capacity"): AssignmentInfo(
            entity_type=_et("lumped_capacity"),
            sequence=[_eq("cc")], ports=[c_var], closed=True),
    }

    def _arcs(forward: bool):
        return {
            "a1": ArcInfo("a1", "env", "t1", "token-flow"),
            "a2": ArcInfo("a2", "t1", "c2", "token-flow",
                          reference_from="t1" if forward else "c2",
                          reference_to="c2" if forward else "t1"),
        }

    def _donor(rep, node, arc):
        return next(p for p in rep.ports
                    if p.node == node and p.var == c_var and p.arc == arc)

    # Forward: env's instantiated c propagates env → t1@a1 → t1@a2 → c2.
    rep = _build(nodes=nodes, arcs=_arcs(True),
                 assignments=assignments,
                 variables=variables, equations=equations)
    assert _donor(rep, "t1", "a1").peer_node == "env"
    assert _donor(rep, "t1", "a2").peer_node == "env"
    assert _donor(rep, "c2", "a2").peer_node == "env"

    # Reversed a2: c2 is upstream — its own defined c donates, and the
    # transport's a2 contact reads c2 instead of chaining to env.
    rep = _build(nodes=nodes, arcs=_arcs(False),
                 assignments=assignments,
                 variables=variables, equations=equations)
    assert _donor(rep, "c2", "a2").peer_node == "c2"
    assert _donor(rep, "c2", "a2").peer_var == c_var
    assert _donor(rep, "t1", "a2").peer_node == "c2"
    # a1's contact is unaffected: env still donates there.
    assert _donor(rep, "t1", "a1").peer_node == "env"


def test_signal_token_comparability():
    """A port carrying plain `signal` matches an `observation` export
    (ancestor comparability, §14) — through a reference arc."""
    arcs = dict(ARCS)
    arcs["a3"] = ArcInfo("a3", "t1", "c1", "reference")
    variables = dict(VARIABLES)
    variables[_var("sensor")] = VarInfo(
        _var("sensor"), "sensor out", "V_8",
        tokens=[_tok("observation")], port_variable=True)
    variables[_var("sig_in")] = VarInfo(
        _var("sig_in"), "signal in", "V_9",
        tokens=[_tok("signal")])
    equations = dict(EQUATIONS)
    equations[_eq("sense")] = EqInfo(_eq("sense"), _var("sensor"),
                                     [_var("m")], "E_4")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal"), _eq("prop"), _eq("sense")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],
        ports=[_var("J")],
        closed=True)
    assignments[_et("diffusion_transport")] = AssignmentInfo(
        entity_type=_et("diffusion_transport"),
        sequence=[_eq("flow")],
        base_equation=_eq("flow"),
        ports=[_var("p_in"), _var("sig_in")],
        instantiated=[_var("k")],
        closed=True)
    rep = _build(nodes=NODES, arcs=arcs, assignments=assignments,
                 variables=variables, equations=equations)
    ports = [p for p in rep.ports if p.var == _var("sig_in")]
    # scalar port over the reference arc: c1's exported `sensor`
    # (observation) is comparable to `signal` → bound at the peer node.
    assert len(ports) == 1
    assert ports[0].status == "bound"
    assert ports[0].arc == "a3"
    assert ports[0].peer_var == _var("sensor")
    assert ports[0].element == "c1"


# ---------------------------------------------------------------------------
# Scheduling
# ---------------------------------------------------------------------------

def _levels(rep):
    """(type, eq) -> level map from a schedule."""
    sched = schedule(rep)
    return {b.equation: i
            for i, lvl in enumerate(sched.levels) for b in lvl}, sched


def test_schedule_linear_chain():
    """states → secondary states → flows → balances: prop (level 0)
    feeds the transport's flow (level 1) which feeds the balance
    (level 2).  The state var creates no edge — it is the
    integrator's output, not the balance equation's product."""
    rep = _build()
    lvl, sched = _levels(rep)
    assert lvl[_eq("prop")] == 0
    assert lvl[_eq("flow")] == 1
    assert lvl[_eq("bal")] == 2
    assert sched.loops == []


def test_schedule_algebraic_loop():
    """prop consuming the flow port closes an algebraic cycle
    {prop, flow} — reported as a loop; the balance stays outside."""
    equations = dict(EQUATIONS)
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("J")], "E_2")
    rep = _build(equations=equations)
    lvl, sched = _levels(rep)
    assert len(sched.loops) == 1
    assert {q for _o, _t, q in sched.loops[0]} == {
        _eq("prop"), _eq("flow")}
    block_loop = {b.equation: b.loop
                  for lvl_ in sched.levels for b in lvl_}
    assert block_loop[_eq("prop")] == 0
    assert block_loop[_eq("flow")] == 0
    assert block_loop[_eq("bal")] == -1
    assert lvl[_eq("bal")] > lvl[_eq("prop")]


def test_schedule_unbound_port_no_edge():
    """An unbound port contributes no dependency — flow drops to
    level 0 alongside prop."""
    variables = dict(VARIABLES)
    variables[_var("p")] = VarInfo(_var("p"), "pressure", "V_2",
                                  index_structures=[_idx("idx_node")],
                                  tokens=[_tok("energy")])
    rep = _build(variables=variables)
    lvl, sched = _levels(rep)
    assert lvl[_eq("prop")] == 0
    assert lvl[_eq("flow")] == 0
    assert lvl[_eq("bal")] == 1     # J port still bound → flow→bal
    assert sched.loops == []


def test_schedule_multi_contact_port_edges_all_peers():
    """A port whose contacts bind DIFFERENT peers must edge to every
    peer producer — charge_05's load gathers the conductor's effort at
    one contact and the environment pin at the other.  Collapsing the
    port to one (node, var) entry kept whichever binding wrote last —
    when that was the data pin, the edge to the real producer vanished
    and the load's equations mis-scheduled before their input."""
    ue, out = _var("Ue"), _var("out")
    e_uecap, e_use = _eq("uecap"), _eq("use")
    producer = EntityInstantiation(
        entity_type=_et("conductor"), nodes=["pn"],
        variables=[VarBinding(ue, "defined", "local", "inst")],
        equations=[EqBinding(e_uecap, ue, inputs=[_var("q")])])
    env = EntityInstantiation(
        entity_type=_et("environment"), nodes=["envn"],
        variables=[VarBinding(ue, "parameter", "parameter", "inst")])
    consumer = EntityInstantiation(
        entity_type=_et("load"), nodes=["cn"],
        variables=[VarBinding(out, "defined", "local", "inst"),
                   VarBinding(ue, "port", "port", "inst")],
        equations=[EqBinding(e_use, out, inputs=[ue])])
    # env binding written LAST — the overwrite order that hid the edge.
    rep = Instantiation(
        entity_types=[producer, env, consumer],
        ports=[PortBinding(node="cn", var=ue, status="bound",
                           peer_node="pn", peer_var=ue),
               PortBinding(node="cn", var=ue, status="bound",
                           peer_node="envn", peer_var=ue)])
    lvl, sched = _levels(rep)
    assert lvl[e_uecap] < lvl[e_use]


# ---------------------------------------------------------------------------
# Codegen plan
# ---------------------------------------------------------------------------

def _plan(rep, values=None, equations=EQUATIONS, canonicals=None):
    memberships = resolve(NODES, ARCS, SUB_INDICES, PARENTS)
    inc = fbuild(NODES, ARCS, memberships, SUB_INDICES)
    return plan(
        rep, schedule(rep), inc, equations, INDICES,
        # (occurrence, var) keys — the fixture's tables are
        # host-authored, so occurrence "".
        values={(k if isinstance(k, tuple) else ("", k)): v
                for k, v in (values or {}).items()},
        canonicals=canonicals)


def _build_indexed_k():
    """The shared fixture with k arc-indexed over A_diff — an
    instantiated parameter with a real element set for the ν tests."""
    variables = dict(VARIABLES)
    variables[_var("k")] = VarInfo(
        _var("k"), "conductivity", "V_5",
        index_structures=[_idx("idx_arc_diffusion")],
        var_class="parameter")
    return _build(variables=variables)


def test_plan_states_and_matrices():
    """The capacity's state m gets the [c1,c2] slot; F is restricted
    to the type's bound elements — the stateless transport row
    drops out of the global matrix."""
    cp = _plan(_build())
    assert len(cp.states) == 1
    st = cp.states[0]
    assert st.var == _var("m")
    assert st.instance == "V_1@etype_lumped_capacity"
    assert st.indices[_idx("idx_node")] == ["c1", "c2"]
    assert (st.offset, st.size) == (0, 2)

    assert len(cp.matrices) == 1
    mx = cp.matrices[0]
    assert mx.instance == "V_4@etype_lumped_capacity"
    assert mx.rows == ["c1", "c2"] and mx.cols == ["a1", "a2"]
    # a1: c1 -1 (t1's row dropped); a2: c2 +1.
    assert sorted(mx.entries) == [(0, 0, -1), (1, 1, 1)]

    assert [p.instance for p in cp.params] == [
        "V_5@etype_diffusion_transport"]
    assert cp.inputs == []


def test_plan_multiple_states():
    """state_variables is set-valued — a capacity conserving several
    contents (mass AND momentum) gets one StateSlot per state var,
    laid out consecutively."""
    assignments = dict(ASSIGNMENTS)
    a = assignments[_et("lumped_capacity")]
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=a.entity_type,
        sequence=list(a.sequence),
        base_equation=a.base_equation,
        state_variables=[_var("m"), _var("p")],
        ports=list(a.ports),
        closed=True)
    cp = _plan(_build(assignments=assignments))
    assert [st.var for st in cp.states] == [_var("m"), _var("p")]
    assert (cp.states[0].offset, cp.states[0].size) == (0, 2)
    assert (cp.states[1].offset, cp.states[1].size) == (2, 2)


def test_plan_gathers():
    """Both ports become index maps over their bound arc elements:
    p_in gathers p at the arc's peer node; J is identity (the peer
    var is arc-indexed over the same set)."""
    cp = _plan(_build())
    by_var = {g.var: g for g in cp.gathers}
    pin = by_var[_var("p_in")]
    assert pin.elements == ["a1", "a2"]
    assert pin.map == [0, 1]          # a1→c1, a2→c2 in p's [c1,c2]
    assert pin.peer_instance == "V_2@etype_lumped_capacity"
    j = by_var[_var("J")]
    assert j.elements == ["a1", "a2"]
    assert j.map == [0, 1]            # identity over A_diff
    assert j.peer_instance == "V_3@etype_diffusion_transport"
    # map entries are flat positions in the peer's bound product —
    # the contact pins the arc axis AND the peer-node axis; any
    # remaining axes broadcast (emit takes the flat path).
    for g in (pin, j):
        assert g.map_index == ""
        flat = 1
        for els in g.peer_indices.values():
            flat *= max(1, len(els or []))
        assert all(-1 <= m < flat for m in g.map)


def test_plan_blocks_carry_rhs_and_indices():
    """Blocks follow the schedule; each carries its lhs instance and
    bound element sets for the emitter."""
    cp = _plan(_build())
    seq = [b.equation for lvl in cp.levels for b in lvl]
    assert seq == [_eq("prop"), _eq("flow"), _eq("bal")]
    prop = cp.levels[0][0]
    assert prop.lhs_instance == "V_2@etype_lumped_capacity"
    assert prop.lhs_indices[_idx("idx_node")] == ["c1", "c2"]
    assert all(b.loop == -1 for lvl in cp.levels for b in lvl)


def test_plan_param_values():
    """§20 ν → plan: a parameter's stored cells expand over its bound
    element sets in index order.  A table with unfilled cells can't
    be a numeric literal — the slot falls back to the par lookup and
    an ``unfilled-cells`` problem is reported; no table → par too."""
    rep = _build_indexed_k()
    cp = _plan(rep, values={_var("k"): {"a1": 1.5}})
    k = next(p for p in cp.params if p.var == _var("k"))
    assert k.indices[_idx("idx_arc_diffusion")] == ["a1", "a2"]
    assert k.values is None                     # a2 missing → par
    assert any(p.kind == "unfilled-cells" and p.var == _var("k")
               for p in rep.problems)

    cp = _plan(rep, values={_var("k"): {"a1": 1.5, "a2": 2.5}})
    k = next(p for p in cp.params if p.var == _var("k"))
    assert k.values == [1.5, 2.5]

    cp = _plan(rep)
    assert next(p for p in cp.params
                if p.var == _var("k")).values is None


def _emit_space():
    """A CompileSpace over the fixture variables/indices — names are
    the internal_ids (V_N), which resolve via the space's
    internal-id map."""
    variables = {
        iri: Variable(
            iri=iri, internal_id=v.internal_id, label=v.label,
            network="", type=v.var_class, units=Units(),
            index_structures=v.index_structures, value=v.value)
        for iri, v in VARIABLES.items()
    }
    indices = {
        iri: Index(iri=iri, label=idx.short_name, network="",
                   index_class="index",
                   aliases={"internal_code": idx.short_name},
                   sub_index_of=idx.sub_index_of)
        for iri, idx in INDICES.items()
    }
    return CompileSpace(variables, indices,
                        variable_definition_network="",
                        expression_definition_network="")


def test_render_rhs_evaluated_pardiff_emits_derived_math():
    """§19 wiring end to end: a block whose canonical tree was
    evaluated at assembly time renders the *derived* expression —
    never a ``par_diff`` runtime stub.  The EOS here is ``U := m*m``
    (dimensionless fixture units), ``mu = ParDiff(U, m)`` evaluates
    to ``2·m``-form math carrying machinery NumericConstants."""
    from backend.equation.evaluate import evaluate_pardiffs
    from backend.equation.canonical import (
        PARTIAL_DERIVATIVE, from_checked, to_syntax)
    from backend.equation.checker import check
    from backend.equation.parser import parse

    space = _emit_space()
    energy = from_checked(check(parse("V_1 * V_1"), space), space)
    defs = {"ir:U": energy}
    tree = Expression(
        PARTIAL_DERIVATIVE,
        (VariableReference("ir:U"), VariableReference(_var("m"))))
    evaluated = evaluate_pardiffs(tree, defs)
    assert not isinstance(evaluated, Expression) \
        or evaluated.operation_iri != PARTIAL_DERIVATIVE

    block = PlanBlock(
        entity_type="et", equation="e:mu", lhs="v:mu",
        lhs_instance="v:mu@et", rhs="ParDiff(U, m)",
        evaluated=evaluated)
    src = _Python().render_rhs(block, space, {})
    assert "par_diff" not in src
    # d(m·m)/dm = 1·m + m·1, simplified to m + m — correct derived
    # math through the canonical path, no runtime stub.
    assert src == "V_1 + V_1"


def test_render_rhs_uses_equation_network():
    """Stored ``promo:rhs`` text is scope-relative to the equation's
    authoring network — bare labels stay local.  The emit path
    re-parses each block's text, so the check space must carry the
    equation's network or a same-label var in another in-scope
    network ambiguities the ref (the model-charge-2 ``r`` incident:
    ``reactions!r`` vs ``physical!r``)."""
    space = _emit_space()
    variables = dict(space.variables)
    variables["v:r_react"] = Variable(
        iri="v:r_react", internal_id="V_r_react", label="r",
        network="reactions", type="", units=Units(),
        index_structures=[])
    variables["v:r_phys"] = Variable(
        iri="v:r_phys", internal_id="V_r_phys", label="r",
        network="physical", type="", units=Units(),
        index_structures=[])
    space = CompileSpace(
        variables, space.indices,
        variable_definition_network="",
        expression_definition_network="",
        accessible_networks={"reactions", "physical"})
    block = PlanBlock(
        entity_type="et", equation="e:x", lhs="v:x",
        lhs_instance="v:x@et", rhs="r", equation_network="reactions")
    assert _Python().render_rhs(block, space, {}) == "V_r_react"


def test_emit_python():
    """The NumPy emitter: state unpack, param lookup, gathers, the
    rendered blocks in schedule order, and the balance into dy.
    J is shared (capacity port + transport defined) → its instances
    get type-suffixed names."""
    src = emit_python(_plan(_build()), _emit_space())
    assert "import scipy.sparse" in src
    # the data/code split — F comes from model_data.json via _mx
    assert '_DATA = _json.load' in src
    assert 'V_4 = _mx("V_4")  # F over [2 x 2]' in src
    assert "def derivative(t, y, par):" in src
    assert "V_1 = y[0:2]" in src
    assert 'V_5 = par["V_5"]' in src
    # level 0: p = m
    assert "V_2 = V_1" in src
    # level 1: p_in gathers p at peer nodes; J = k ⊙ p_in
    assert "V_6 = V_2.flat[[0, 1]]" in src
    assert "V_3_diffusion_transport = V_5 * V_6" in src
    # level 2: J gather (identity over A_diff); dm = F·J
    assert ("V_3_lumped_capacity = "
            "V_3_diffusion_transport.flat[[0, 1]]"
            in src)
    assert ("dy[0:2] = np.ravel(_d(V_4 @ V_3_lumped_capacity))" in src)
    assert "return dy" in src


def test_qss_assignment_emits_balance_algebraically():
    """§47 quasi-steady regime: the same balance equation emits as a
    plain scheduled block when its lhs leaves ``state_variables``.
    The sibling assignment integrates only mass; the net-force block
    is an algebraic diagnostic (support reaction), not a second
    state — the non-stiff alternative for large models."""
    variables = dict(VARIABLES)
    variables[_var("P")] = VarInfo(_var("P"), "net force", "V_P",
                                   index_structures=[_idx("idx_node")],
                                   tokens=[_tok("mass")])
    equations = dict(EQUATIONS)
    equations[_eq("mom")] = EqInfo(
        _eq("mom"), _var("P"), [_var("F"), _var("J")], "E_5",
        rhs="reduceSum(V_4 * V_3, A_diff)")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal"), _eq("mom"), _eq("prop")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],            # P dropped — QSS
        ports=[_var("J")],
        outputs=[_var("P")],
        closed=True)
    cp = _plan(_build(assignments=assignments,
                      variables=variables, equations=equations))
    assert len(cp.states) == 1                  # only m integrates
    src = emit_python(cp, _emit_space())
    assert "V_P = y[" not in src                # no state unpack
    assert "dy[2:" not in src                   # no second dy slot
    assert "V_P = " in src                      # algebraic block
    assert 'out["V_P"]' in src                  # §21 output tap
    assert ("dy[0:2] = np.ravel(_d(V_4 @ V_3_lumped_capacity))" in src)


def test_integral_of_state_emits_slot_alias():
    """§48 content-of-state alias — ``lhs := Integral(s :: t in
    [to, t])`` over a declared state emits the accumulator slot
    (the ODE integrator already carries that integral), not a
    quadrature; the equation record stays dimensionally honest
    (kg·s⁻¹·s = kg) where the ``m := dmdt`` pun was not."""
    variables = dict(VARIABLES)
    variables[_var("Mc")] = VarInfo(_var("Mc"), "content", "V_9",
                                    index_structures=[_idx("idx_node")],
                                    tokens=[_tok("mass")])
    equations = dict(EQUATIONS)
    equations[_eq("mint")] = EqInfo(
        _eq("mint"), _var("Mc"), [_var("m")], "E_9",
        rhs="Integral( m :: t in [ to, t ] )")
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal"), _eq("prop"), _eq("mint")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],
        ports=[_var("J")],
        closed=True)
    canonicals = {
        _eq("mint"): Expression(
            DEFINITE_INTEGRAL,
            (VariableReference(_var("m")),
             VariableReference(_var("t")),
             VariableReference(_var("to")),
             VariableReference(_var("t")))),
    }
    cp = _plan(_build(assignments=assignments, variables=variables,
                      equations=equations),
               equations=equations, canonicals=canonicals)
    block = next(b for lvl in cp.levels for b in lvl
                 if b.equation == _eq("mint"))
    assert block.alias_of == _var("m")
    src = emit_python(cp, _emit_space())
    assert "V_9 = V_1" in src                   # slot alias
    assert "quad_vec" not in src                # no quadrature
    # horizon form [to, te] is NOT an alias — var != upper
    canonicals[_eq("mint")] = Expression(
        DEFINITE_INTEGRAL,
        (VariableReference(_var("m")),
         VariableReference(_var("t")),
         VariableReference(_var("to")),
         VariableReference(_var("te"))))
    cp = _plan(_build(assignments=assignments, variables=variables,
                      equations=equations),
               equations=equations, canonicals=canonicals)
    block = next(b for lvl in cp.levels for b in lvl
                 if b.equation == _eq("mint"))
    assert block.alias_of is None


def test_thermal_balance_wires_species_legs_as_readings():
    """§51 thermal balances: ``dHdt``-style balances wire into a
    capacity as diagnostic *outputs*, not states — the species-
    carried flows enter as ports and the properties-layer ``h``
    (``ParDiff(H, n)`` on the EOS side) enters as instantiation
    data, so the un-emittable EOS closure stays out of the plan.
    The [A,N,S] gather × [N,S] param broadcast feeds the arc and
    species contractions; only ``m`` integrates."""
    from backend.instantiate.distribute import SpeciesDistribution
    variables = dict(VARIABLES)
    variables[_var("Js")] = VarInfo(
        _var("Js"), "species flow", "V_7",
        index_structures=[_idx("idx_arc_diffusion"), _idx("idx_node"),
                          _idx("idx_species")],
        tokens=[_tok("mass")], flow=True)
    variables[_var("h")] = VarInfo(
        _var("h"), "partial molar enthalpy", "V_8",
        index_structures=[_idx("idx_node"), _idx("idx_species")],
        var_class="parameter")
    variables[_var("fhd")] = VarInfo(
        _var("fhd"), "enthalpy flow", "V_9",
        index_structures=[_idx("idx_arc_diffusion"), _idx("idx_node"),
                          _idx("idx_species")],
        tokens=[_tok("mass")])
    variables[_var("ahd")] = VarInfo(
        _var("ahd"), "enthalpy inflow", "V_10",
        index_structures=[_idx("idx_node"), _idx("idx_species")],
        tokens=[_tok("mass")])
    variables[_var("dH")] = VarInfo(
        _var("dH"), "enthalpy rate", "V_11",
        index_structures=[_idx("idx_node")],
        tokens=[_tok("mass")])
    equations = dict(EQUATIONS)
    equations[_eq("js")] = EqInfo(_eq("js"), _var("Js"), [_var("J")],
                                  "E_8", rhs="V_3")
    equations[_eq("fhd")] = EqInfo(
        _eq("fhd"), _var("fhd"), [_var("Js"), _var("h")], "E_4",
        rhs="V_7 * V_8")
    equations[_eq("ahd")] = EqInfo(
        _eq("ahd"), _var("ahd"), [_var("F"), _var("fhd")], "E_5",
        rhs="reduceSum(V_4 * V_9, A_diff)")
    equations[_eq("dH")] = EqInfo(
        _eq("dH"), _var("dH"), [_var("ahd")], "E_6",
        rhs="reduceSum(V_10, S)")
    assignments = dict(ASSIGNMENTS)
    t = assignments[_et("diffusion_transport")]
    assignments[_et("diffusion_transport")] = AssignmentInfo(
        entity_type=t.entity_type,
        sequence=[_eq("flow"), _eq("js")],
        ports=list(t.ports),
        instantiated=list(t.instantiated),
        closed=True)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal"), _eq("prop"), _eq("fhd"), _eq("ahd"),
                  _eq("dH")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],
        ports=[_var("J"), _var("Js")],
        instantiated=[_var("h")],
        outputs=[_var("dH")],
        closed=True)
    dist = SpeciesDistribution(
        nodes={"c1": {"A", "B"}, "c2": {"B", "C"}, "t1": {"A", "C"}},
        arcs={})
    rep = _build(assignments=assignments, variables=variables,
                 equations=equations,
                 species=dist, species_index=_idx("idx_species"))
    cap = _entity(rep, _et("lumped_capacity"))
    assert _binding(cap, _var("Js")).binding == "port"
    assert _binding(cap, _var("h")).binding == "parameter"
    assert (_binding(cap, _var("h"))
            .indices[_idx("idx_species")] == ["A", "B", "C"])
    cp = _plan(rep, equations=equations)
    assert len(cp.states) == 1                    # only m integrates
    space = CompileSpace(
        {iri: Variable(iri=iri, internal_id=v.internal_id,
                       label=v.label, network="", type=v.var_class,
                       units=Units(), index_structures=v.index_structures,
                       value=v.value)
         for iri, v in variables.items()},
        {iri: Index(iri=iri, label=idx.short_name, network="",
                    index_class="index",
                    aliases={"internal_code": idx.short_name},
                    sub_index_of=idx.sub_index_of)
         for iri, idx in INDICES.items()},
        variable_definition_network="", expression_definition_network="")
    src = emit_python(cp, space)
    assert "V_9 = " in src                        # fhd computed
    assert "broadcast_to" in src                  # h [N,S] over A_diff
    assert 'out["V_11"]' in src                   # balance is a reading
    assert "dy[0:2]" in src and "dy[2" not in src


def test_emit_julia():
    """The Julia emitter: in-place OrdinaryDiffEq signature, 1-based
    slices/maps, sparse F literal, broadcast Hadamard, plain ``*``
    for the matrix·vector balance."""
    src = emit_julia(_plan(_build()), _emit_space())
    assert 'V_4 = _mx("V_4")  # F over [2 x 2]' in src
    assert "using JSON" in src
    assert "function derivative!(dy, y, par, t)" in src
    assert "V_1 = @view y[1:2]" in src
    assert "V_5 = par.V_5" in src
    assert "V_2 = V_1" in src
    assert ("V_6 = V_2[[1, 2]]" in src)
    assert "V_3_diffusion_transport = V_5 .* V_6" in src
    assert ("V_3_lumped_capacity = "
            "V_3_diffusion_transport[[1, 2]]" in src)
    assert "dy[1:2] = V_4 * V_3_lumped_capacity" in src
    assert "return nothing" in src


def test_emit_matlab():
    """The Matlab emitter: out-of-place ode45 signature, 1-based
    slices/maps, sparse F wrapped in a MultiDimVar, gathers relabel
    to the port's index, einsum for Hadamard and contraction, dy
    unwraps via a d<lhs> temp."""
    src = emit_matlab(_plan(_build()), _emit_space())
    assert ("V_4 = MultiDimVar({'N', 'A_diff'}, [2 2], "
            "{'N', 'A_diff'}, full(promo_mx(\"V_4\")));"
            in src)
    assert "function [dy, outs] = promo_derivative(t, y, par)" in src
    assert "V_1 = MultiDimVar({'N'}, 2, {'N'}, y(1:2));" in src
    assert "V_5 = MultiDimVar({}, 1, {}, par.V_5);" in src
    assert "V_2 = V_1;" in src
    assert ("V_6 = MultiDimVar({'A_diff'}, 2, {'A_diff'}, "
            "V_2.value([1 2]));" in src)
    assert "V_3_diffusion_transport = einsum(V_5, V_6);" in src
    assert ("V_3_lumped_capacity = MultiDimVar({'A_diff'}, 2, "
            "{'A_diff'}, V_3_diffusion_transport.value([1 2]));"
            in src)
    assert ("dV_1 = einsum(V_4, V_3_lumped_capacity, {'A_diff'});"
            in src)
    assert "dy(1:2) = dV_1.value;" in src
    # dispatcher structure: every emitted function nests INSIDE it so
    # the matrix binds (dispatcher locals) are visible — as siblings
    # they couldn't see them (F_conv_* undefined inside _t0).  The
    # call is followed by the nested defs; the dispatcher 'end' is the
    # file's last line.
    tail = src.splitlines()
    call = tail.index(
        "  [result, outs] = promo_derivative(varargin{:});")
    assert tail[call + 1].startswith(
        "function [dy, outs] = promo_derivative")
    assert tail[-1] == "end"


def test_emit_values_indexed():
    """ν → emitters: a fully filled arc-indexed parameter table
    lands in ``model_data.json`` and emits as a ``_tab`` reference
    instead of the par lookup — python, julia, matlab.  A partial
    table falls back to ``par``."""
    cp = _plan(_build_indexed_k(),
               values={_var("k"): {"a1": 1.5, "a2": 2.5}})

    src = emit_python(cp, _emit_space())
    assert 'V_5 = _tab("V_5")  # value cells' in src
    assert 'par["V_5"]' not in src

    src = emit_julia(cp, _emit_space())
    assert 'V_5 = _tab("V_5")  # value cells' in src
    assert "par.V_5" not in src

    src = emit_matlab(cp, _emit_space())
    # value-cell tables are static: bound once at dispatcher scope
    assert ("V_5 = MultiDimVar({'A_diff'}, 2, {'A_diff'}, "
            'promo_tab("V_5"));  % bound once' in src)
    assert "par.V_5" not in src

    cp = _plan(_build_indexed_k(), values={_var("k"): {"a1": 1.5}})
    assert 'par["V_5"]' in emit_python(cp, _emit_space())
    assert '_tab("V_5")' not in emit_python(cp, _emit_space())


def test_value_fills_resolve():
    """'*' selectors (docs/value-fill.md): a wildcard fills every cell;
    an exact coordinate beats the fill; unfilled cells stay None."""
    k = _var("k")
    slot = _plan(_build_indexed_k(),
                 values={k: {"*": 1.5}}).params[0]
    assert slot.values == [1.5, 1.5]

    slot = _plan(_build_indexed_k(),
                 values={k: {"*": 1.5, "a1": 2.0}}).params[0]
    assert slot.values == [2.0, 1.5]          # exact beats fill

    slot = _plan(_build_indexed_k(),
                 values={k: {"a1": 2.0}}).params[0]
    assert slot.values is None                 # unfilled → par lookup


def test_value_fills_conflict():
    """Equal-specificity fills covering the same cell report a
    ``fill-conflict`` problem — never a silent winner."""
    from backend.instantiate.plan import _value_table
    vb = VarBinding(var="v", role="parameter", binding="parameter",
                    instance="V_9@et",
                    indices={"I": ["a1", "a2"], "J": ["b1", "b2"]})
    problems = []
    flat = _value_table(vb, {"v": {"a1|*": 1.0, "*|b1": 2.0}},
                        problems)
    # coord (a1,b1) is covered by both — deterministic pick ('*|b1'
    # sorts first), problem recorded; (a2,b2) is unfilled → None.
    assert [p.kind for p in problems] == ["fill-conflict"]
    assert "a1|b1" in problems[0].message
    assert flat == [2.0, 1.0, 2.0, None]


def test_value_fills_sub_index():
    """Element-class selectors: a fill segment naming a sub-index
    matches its element set — more specific than ``*``, less than a
    concrete element (weights 2/1/0 per axis)."""
    from backend.instantiate.plan import _value_table
    vb = VarBinding(var="v", role="parameter", binding="parameter",
                    instance="V_9@et",
                    indices={"I": ["a1", "a2", "a3"]})
    subsets = {"idx_diff": {"a1", "a2"}}       # a3 not in the class

    # the class selector fills only its members
    flat = _value_table(vb, {"v": {"idx_diff": 1.5}}, [], subsets)
    assert flat == [1.5, 1.5, None]

    # wildcard under the class, concrete on top
    flat = _value_table(
        vb, {"v": {"*": 0.0, "idx_diff": 1.5, "a2": 9.0}},
        [], subsets)
    assert flat == [1.5, 9.0, 0.0]


def test_emit_values_2d():
    """A 2-index table emits as a ``_tab`` reference; the data file
    carries the C-order flat list + bound dims (missing cell → null),
    and the loaders reshape per-language (numpy row-major direct,
    julia/matlab reverse+permute for column-major)."""
    idx = {_idx("idx_reaction_q"): ["r1", "r2"],
           _idx("idx_species"): ["A", "B"]}
    slot = ParamSlot(var="v", instance="V_9@et", kind="parameter",
                     name="V_9", indices=idx,
                     values=[-1.0, -2.0, 1.0, None])
    cp = CodePlan(params=[slot], names={})

    data = json.loads(emit_data(cp, _emit_space()))
    assert data["values"]["V_9"] == {
        "flat": [-1.0, -2.0, 1.0, None], "dims": [2, 2]}

    assert 'V_9 = _tab("V_9")' in emit_python(cp, _emit_space())
    assert 'V_9 = _tab("V_9")' in emit_julia(cp, _emit_space())
    assert 'promo_tab("V_9")' in emit_matlab(cp, _emit_space())


def test_value_cell_layout_convention(tmp_path, monkeypatch):
    """Golden layout (docs/value-cells.md): the canonical flat list
    enumerates the coordinate product last-index-fastest; the data
    file carries it verbatim + the bound dims, and each loader must
    land every value on its coordinate.

    The table is 2x3 — deliberately non-square: a square table keeps
    its shape under a transpose and cannot detect an ordering bug.
    ``flat`` is C-order [v(i1,j1), v(i1,j2), v(i1,j3), v(i2,j1), …].
    """
    np = pytest.importorskip("numpy")

    flat = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    idx = {_idx("idx_reaction_q"): ["r1", "r2"],
           _idx("idx_species"): ["A", "B", "C"]}
    slot = ParamSlot(var="v", instance="V_9@et", kind="parameter",
                     name="V_9", indices=idx, values=flat)
    cp = CodePlan(params=[slot], names={})
    space = _emit_space()
    canonical = np.array(flat).reshape((2, 3))

    data = json.loads(emit_data(cp, space))
    assert data["values"]["V_9"] == {"flat": flat, "dims": [2, 3]}

    # Python — exec the emitted module against the data file and
    # call the real _tab loader.
    (tmp_path / "model_data.json").write_text(emit_data(cp, space))
    ns = {}
    monkeypatch.chdir(tmp_path)
    exec(emit_python(cp, space), ns)
    assert (ns["_tab"]("V_9") == canonical).all()

    # Julia / MATLAB can't exec here — golden the loader idiom
    # (reverse dims + permute back, column-major == numpy order="F").
    assert "reverse(d)..." in emit_julia(cp, space)
    assert "reverse(1:length(d))" in emit_julia(cp, space)
    assert "fliplr(d)" in emit_matlab(cp, space)
    assert "fliplr(1:numel(d))" in emit_matlab(cp, space)


def test_emit_python_algebraic_loop():
    """A 2-cycle emits an fsolve residual block: the loop's lhs vars
    are the unknowns (packed flat), each residual is rhs - lhs."""
    n2 = {_idx("idx_node"): ["c1", "c2"]}
    cp = CodePlan(
        loops=[[("et", "e1"), ("et", "e2")]],
        names={"et": {}},
        levels=[[
            PlanBlock(entity_type="et", equation="e1", lhs=_var("p"),
                      lhs_instance="V_2@et", lhs_name="V_2",
                      lhs_indices=n2, inputs=[_var("J")],
                      rhs="V_3", loop=0),
            PlanBlock(entity_type="et", equation="e2", lhs=_var("J"),
                      lhs_instance="V_3@et", lhs_name="V_3",
                      lhs_indices=n2, inputs=[_var("p")],
                      rhs="V_2", loop=0),
        ]],
    )
    src = emit_python(cp, _emit_space())
    assert "from scipy.optimize import fsolve" in src
    # cone-blocked: V_2 is the torn unknown; V_3 sweeps inside the
    # residual — the solve is 2-dim, not 4
    assert "V_2 = x[0:2]" in src
    assert "        V_3 = V_2\n        _r_V_2 = (V_3) - V_2" in src
    assert "_x0 = fsolve(_loop0, np.zeros(2))" in src
    assert "V_2 = _x0[0:2]" in src
    # eliminated var re-binds at the solved tear values
    assert "    V_3 = V_2\n    return dy" in src


def test_emit_python_lhs_index_conformity():
    """A rhs is rendered in the lhs variable's *declared* index
    order: a permutation of the same index set transposes at the
    assign point; a different index set binds positionally — legal
    while the flat sizes match, a ``VarError`` once they don't."""
    n2 = {_idx("idx_node"): ["c1", "c2"]}
    na = {_idx("idx_node"): ["c1", "c2"],
          _idx("idx_arc_diffusion"): ["a1", "a2"]}
    perm = CodePlan(
        names={"et": {}},
        levels=[[PlanBlock(
            entity_type="et", equation="e_x", lhs=_var("F"),
            lhs_instance="V_4@et", lhs_name="V_4", lhs_indices=na,
            bound=dict(na), rhs="V_3 * V_2")]],
    )
    src = emit_python(perm, _emit_space())
    assert "V_4 = (V_3[:, None] * V_2).transpose((1, 0))" in src

    # same size, different index set → positional pass-through
    pos = CodePlan(
        names={"et": {}},
        levels=[[PlanBlock(
            entity_type="et", equation="e_z", lhs=_var("p"),
            lhs_instance="V_2@et", lhs_name="V_2", lhs_indices=n2,
            bound=dict(na), rhs="V_3")]],
    )
    assert "V_2 = V_3" in emit_python(pos, _emit_space())

    # size gap → unemittable, regardless of which index set the rhs
    # computed; without a bound map the extents are unknown and the
    # legacy positional behaviour is kept.
    bad = CodePlan(
        names={"et": {}},
        levels=[[PlanBlock(
            entity_type="et", equation="e_y", lhs=_var("p"),
            lhs_instance="V_2@et", lhs_name="V_2", lhs_indices=n2,
            bound=dict(na), rhs="V_4")]],
    )
    with pytest.raises(VarError, match="index mismatch in e_y"):
        emit_python(bad, _emit_space())
    legacy = CodePlan(
        names={"et": {}},
        levels=[[PlanBlock(
            entity_type="et", equation="e_y", lhs=_var("p"),
            lhs_instance="V_2@et", lhs_name="V_2", lhs_indices=n2,
            rhs="V_4")]],
    )
    assert "V_2 = V_4" in emit_python(legacy, _emit_space())


def test_emit_matlab_lhs_index_conformity():
    """Same declared-order rule on the Matlab dialect: a permuted
    rhs unwraps ``.value``, ``permute``s into the lhs order and
    re-wraps with the lhs's index labels (MultiDimVar doesn't
    reorder axes on assignment)."""
    na = {_idx("idx_node"): ["c1", "c2"],
          _idx("idx_arc_diffusion"): ["a1", "a2"]}
    perm = CodePlan(
        names={"et": {}},
        levels=[[PlanBlock(
            entity_type="et", equation="e_x", lhs=_var("F"),
            lhs_instance="V_4@et", lhs_name="V_4", lhs_indices=na,
            bound=dict(na), rhs="V_3 * V_2")]],
    )
    src = emit_matlab(perm, _emit_space())
    assert ("V_4 = MultiDimVar({'N', 'A_diff'}, [2 2], "
            "{'N', 'A_diff'}, permute((einsum(V_3, V_2)).value, "
            "[2 1]));" in src)


def _loop_plan() -> CodePlan:
    """A hand-built 2-cycle plan: V_2 = V_3, V_3 = V_2 (loop 0)."""
    n2 = {_idx("idx_node"): ["c1", "c2"]}
    return CodePlan(
        loops=[[("O", "et", "e1"), ("O", "et", "e2")]],
        names={"et": {}},
        levels=[[
            PlanBlock(entity_type="et", equation="e1", lhs=_var("p"),
                      lhs_instance="V_2@et", lhs_name="V_2",
                      lhs_indices=n2, inputs=[_var("J")],
                      rhs="V_3", loop=0),
            PlanBlock(entity_type="et", equation="e2", lhs=_var("J"),
                      lhs_instance="V_3@et", lhs_name="V_3",
                      lhs_indices=n2, inputs=[_var("p")],
                      rhs="V_2", loop=0),
        ]],
    )


def _occ_plan() -> CodePlan:
    """A hand-built plan with one referenced occurrence owning two
    same-level blocks (``V_2 = V_1``, ``V_3 = V_2``)."""
    return CodePlan(
        occurrences=[{
            "path": "MODEL/Composite_2",
            "comp": "MODEL/Composite_2",
            "refersTo": "https://example.org/sub",
            "overrides": {}}],
        params=[ParamSlot(var=_var("m"), instance="V_1@et",
                          kind="parameter", name="V_1")],
        names={"et": {}},
        levels=[[
            PlanBlock(entity_type="et", equation="e1", lhs=_var("p"),
                      lhs_instance="V_2@et", lhs_name="V_2",
                      inputs=[_var("m")], rhs="V_1",
                      occurrence="MODEL/Composite_2"),
            PlanBlock(entity_type="et", equation="e2", lhs=_var("J"),
                      lhs_instance="V_3@et", lhs_name="V_3",
                      inputs=[_var("p")], rhs="V_2",
                      occurrence="MODEL/Composite_2"),
        ]],
    )


def test_sub_plan_slice_direct_ownership():
    """§22 nested sub-plans: the slice keeps blocks and slots owned
    directly by the occurrence; host content, nested occurrences and
    boundary-crossing loops stay out."""
    path = "MODEL/Composite_2"
    inner = path + "/MODEL/Composite_9"
    cp = _occ_plan()
    cp.occurrences.append({
        "path": inner, "comp": "MODEL/Composite_9",
        "refersTo": "https://example.org/deep", "overrides": {}})
    cp.levels[0].append(
        PlanBlock(entity_type="et", equation="e3", lhs=_var("x"),
                  lhs_instance="V_4@et", lhs_name="V_4",
                  inputs=[], rhs="1", occurrence=inner))
    cp.levels[0].append(
        PlanBlock(entity_type="et", equation="e4", lhs=_var("y"),
                  lhs_instance="V_5@et", lhs_name="V_5",
                  inputs=[], rhs="1", occurrence=""))
    sub = sub_plan_slice(cp, path)
    lhs = {b.lhs for lvl in sub.levels for b in lvl}
    assert lhs == {_var("p"), _var("J")}
    # nested occurrence registers below the slice — deeper slices nest
    assert [o["path"] for o in sub.occurrences] == [inner]
    # the host-owned block is not part of the slice
    assert _var("y") not in lhs
    # the nested occurrence's own block is not either
    assert _var("x") not in lhs


def test_tear_order_topological():
    """§22 ordinal-aware Jacobian: torn unknowns sequence producer-
    before-consumer over their intra-torn DAG — residual i reads only
    unknowns j<=i wherever the torn structure is acyclic; a mutually
    dependent pair stays adjacent as one dense diagonal block."""
    from backend.instantiate.emit_common import _tear_order
    blocks = [PlanBlock(entity_type="et", equation=f"e{i}",
                        lhs=_var(f"v{i}"), lhs_instance=f"V_{i}@et")
              for i in range(4)]
    # e1 consumes e2's var, e3 consumes e2's var; e0 unconsumed
    deps = {0: [], 1: [2], 2: [], 3: [2]}
    out = _tear_order(blocks, deps, {0, 1, 2, 3})
    seq = [blocks.index(b) for b in out]
    assert seq.index(2) < seq.index(1) and seq.index(2) < seq.index(3)
    # mutually dependent tears stay adjacent (one dense block)
    deps2 = {0: [1], 1: [0], 2: [], 3: [2]}
    out2 = [blocks.index(b) for b in
            _tear_order(blocks, deps2, {0, 1})]
    assert out2 == [0, 1]


def test_sub_plan_slice_loop_membership():
    """A loop survives the slice only when every member is owned by
    the occurrence — coupling loops belong to the host."""
    cp = _loop_plan()
    for b in cp.levels[0]:
        b.occurrence = "O"
    cp.occurrences = [{"path": "O", "comp": "O",
                       "refersTo": "r", "overrides": {}}]
    assert sub_plan_slice(cp, "O").loops == cp.loops
    cp.levels[0][0].occurrence = ""
    assert sub_plan_slice(cp, "O").loops == []


def test_emit_python_occurrence_fn():
    """§22 call-style: an occurrence's non-loop blocks lift into a
    helper function — the call site binds the produced locals and the
    consumed externals become the signature.  Scheduling order is
    unchanged; this is emission formatting."""
    src = emit_python(_occ_plan(), _emit_space())
    # helper emitted before the main function; consumed externals in
    # the signature, produced locals returned
    assert "def _occ_2_L0(V_1):" in src
    assert src.index("def _occ_2_L0") < src.index("def derivative")
    assert "    V_2 = V_1\n    V_3 = V_2\n    return V_2, V_3" in src
    # call site binds the produced locals
    assert "    V_2, V_3 = _occ_2_L0(V_1)" in src
    # the occurrence marker labels the call segment
    assert "--- occurrence Composite_2 (https://example.org/sub) ---" \
        in src


def test_emit_julia_occurrence_fn():
    """Same extraction in Julia — function/end blocks before
    ``derivative!``, tuple destructure at the call site."""
    src = emit_julia(_occ_plan(), _emit_space())
    assert "function _occ_2_L0(V_1)" in src
    assert src.index("function _occ_2_L0") < src.index(
        "function derivative!")
    assert "    V_2 = V_1\n    V_3 = V_2\n    return (V_2, V_3)\nend" \
        in src
    assert "    V_2, V_3 = _occ_2_L0(V_1)" in src


def test_emit_julia_level_parallel():
    """§22 level-parallel: two independent units at one schedule
    level emit as spawned tasks; the fetch barrier binds every
    produced name before later levels consume them."""
    cp = CodePlan(
        occurrences=[{
            "path": "MODEL/Composite_2",
            "comp": "MODEL/Composite_2",
            "refersTo": "https://example.org/sub",
            "overrides": {}}],
        params=[ParamSlot(var=_var("m"), instance="V_1@et",
                          kind="parameter", name="V_1")],
        names={"et": {}},
        levels=[[
            PlanBlock(entity_type="et", equation="e1", lhs=_var("p"),
                      lhs_instance="V_2@et", lhs_name="V_2",
                      inputs=[_var("m")], rhs="V_1"),
            PlanBlock(entity_type="et", equation="e2", lhs=_var("J"),
                      lhs_instance="V_3@et", lhs_name="V_3",
                      inputs=[_var("m")], rhs="V_1",
                      occurrence="MODEL/Composite_2"),
        ]],
    )
    src = emit_julia(cp, _emit_space())
    assert "_t0 = Threads.@spawn V_1" in src
    # the occurrence call is a spawned unit too
    assert "_t1 = Threads.@spawn _occ_2_L0(V_1)" in src
    assert "V_2 = fetch(_t0)" in src
    assert "V_3 = fetch(_t1)" in src
    # barrier after all spawns
    assert src.index("Threads.@spawn") < src.index("fetch(_t0)")
    # same plan stays sequential on the other targets
    assert "Threads" not in emit_python(cp, _emit_space())
    assert "@spawn" not in emit_matlab(cp, _emit_space())


def test_emit_matlab_occurrence_fn():
    """Same extraction in Matlab — returns named in the signature;
    local functions live after the main function's ``end``."""
    src = emit_matlab(_occ_plan(), _emit_space())
    assert "function [V_2, V_3] = promo_occ_2_L0(V_1)" in src
    main_end = src.index("  dy = zeros")
    assert src.index("function [V_2, V_3] = promo_occ_2_L0") > main_end
    assert "  [V_2, V_3] = promo_occ_2_L0(V_1);" in src


def test_tear_loop_boundary_first():
    """§22 cone-blocked solve: on a coupling loop that crosses the
    artefact boundary, the torn unknown is a *boundary* producer —
    the shared port var — and the occurrence's interior blocks sweep.
    A 2-block coupling needs only one tear."""
    from backend.instantiate.emit_common import tear_loop
    n2 = {_idx("idx_node"): ["c1", "c2"]}
    blocks = [
        PlanBlock(entity_type="et", equation="e1", lhs=_var("p"),
                  lhs_instance="V_2@et", lhs_name="V_2", lhs_indices=n2,
                  inputs=[_var("J")], rhs="V_3", loop=0,
                  occurrence="MODEL/Composite_2"),
        PlanBlock(entity_type="et", equation="e2", lhs=_var("J"),
                  lhs_instance="V_3@et", lhs_name="V_3", lhs_indices=n2,
                  inputs=[_var("p")], rhs="V_2", loop=0),
    ]
    tears, sweep = tear_loop(blocks)
    assert len(tears) == 1
    # the producer consumed across the boundary is the tear — the
    # host-side J (boundary var) or the occurrence's p; whichever
    # side, exactly one boundary var is iterated, the rest sweeps
    torn = tears[0]
    assert torn.lhs_name in {"V_2", "V_3"}
    assert len(sweep) == 1 and sweep[0] is not torn


def test_emit_julia_algebraic_loop():
    """The Julia loop: in-place _loopN!(r, x) residual, nlsolve,
    1-based slices."""
    src = emit_julia(_loop_plan(), _emit_space())
    assert "function _loop0!(r, x)  # algebraic loop 0" in src
    # torn: V_2 is the unknown; V_3 sweeps inside the residual
    assert "V_2 = x[1:2]" in src
    assert "V_3 = x" not in src
    assert "        V_3 = V_2\n        r[1:2] = (V_3) .- V_2" in src
    assert "_x0 = nlsolve(_loop0!, zeros(2))" in src
    assert "V_2 = _x0.zero[1:2]" in src


def test_emit_matlab_algebraic_loop():
    """The Matlab loop: nested function, MultiDimVar-wrapped torn
    guess, interior sweep, .value residual, fsolve."""
    src = emit_matlab(_loop_plan(), _emit_space())
    assert "function r = promo_loop0(x)  % algebraic loop 0" in src
    assert ("V_2 = MultiDimVar({'N'}, 2, {'N'}, x(1:2));" in src)
    assert "x(3:4)" not in src
    assert "    V_3 = V_2;" in src
    assert "promo_r0 = (V_3) - V_2;" in src
    assert "_r1" not in src
    assert "r = [promo_r0.value];" in src
    assert "promo_x0 = fsolve(@promo_loop0, zeros(2, 1));" in src
    assert ("V_2 = MultiDimVar({'N'}, 2, {'N'}, promo_x0(1:2));" in src)


# ---------------------------------------------------------------------------
# t=0 solve (initial conditions)
# ---------------------------------------------------------------------------

def _init_equations(ic_rhs="V_2"):
    """The shared fixture's equations plus an ``initialise`` equation
    pinning m's x0 to the pressure (computed IC, not a bound value)."""
    equations = dict(EQUATIONS)
    equations[_eq("ic_m")] = EqInfo(
        _eq("ic_m"), _var("m"), [_var("p")], "E_9",
        rhs=ic_rhs, equation_class=f"{BASE}#eqclass_initialise")
    return equations


def test_builder_initial_equations():
    """``initialise`` equations land in the entity's t0 layer — gathered
    by class, never via the assignment sequence (which is runtime)."""
    rep = _build(equations=_init_equations())
    cap = _entity(rep, _et("lumped_capacity"))
    assert [q.equation for q in cap.initial_equations] == [_eq("ic_m")]
    assert _eq("ic_m") not in [q.equation for q in cap.equations]
    tr = _entity(rep, _et("diffusion_transport"))
    assert tr.initial_equations == []


def test_plan_ic_sources():
    """ic_source precedence: value cells > initialise equation > the
    ``par[\"ic0_<name>\"]`` fallback (caller-supplied IC)."""
    st = _plan(_build()).states[0]
    assert st.ic_source == "par" and st.ic_values is None

    st = _plan(_build(), values={
        _var("m"): {"c1": 1.0, "c2": 2.0}}).states[0]
    assert st.ic_source == "cells" and st.ic_values == [1.0, 2.0]

    eqs = _init_equations()
    st = _plan(_build(equations=eqs), equations=eqs).states[0]
    assert st.ic_source == "initialise" and st.ic_values is None


def test_plan_initials():
    """cp.initials carries the initialise blocks with rendered lhs
    names and bound element sets, in entity-type order."""
    eqs = _init_equations()
    cp = _plan(_build(equations=eqs), equations=eqs)
    assert len(cp.initials) == 1
    b = cp.initials[0]
    assert b.equation == _eq("ic_m") and b.lhs_name == "V_1"
    assert b.rhs == "V_2"
    assert b.lhs_indices[_idx("idx_node")] == ["c1", "c2"]


def test_plan_guess_flag():
    """A ``SolveRoot`` canonical flags the block: its lhs needs an
    initial guess, seeded from the outer t0 iterate."""
    canon = Expression(SOLVE_ROOT, (VariableReference(_var("p_in")),))
    cp = _plan(_build(), canonicals={_eq("flow"): canon})
    flow = next(b for lvl in cp.levels for b in lvl
                if b.equation == _eq("flow"))
    assert flow.guess
    bal = next(b for lvl in cp.levels for b in lvl
               if b.equation == _eq("bal"))
    assert not bal.guess


def test_emit_python_initial():
    """``initial`` on the shared fixture: every state is a ``u``
    unknown; non-steady appends the ``par["ic0_…"]`` pin residual,
    ``steady_state`` swaps it for der=0 — the system stays square."""
    src = emit_python(_plan(_build()), _emit_space())
    assert "def initial(par, steady_state=False):" in src
    assert 'V_5 = par["V_5"]' in src
    assert "def _t0(u):  # t=0 residual system" in src
    assert "V_1 = u[0:2]" in src                  # state — always unknown
    assert "V_2 = u[2:4]" in src
    assert "dV_1 = u[6:8]" in src
    assert "_r0 = (_d(V_1)) - V_2" in src         # prop at t0
    assert ("_r2 = (_d(V_4 @ V_3_lumped_capacity)) - dV_1" in src)
    assert "total_diff = lambda x, y: np.zeros_like(x)" in src
    assert "_rs += [np.ravel(dV_1)]  # der = 0" in src
    assert '_e0 = (par["ic0_V_1"]) - V_1  # IC pin' in src
    assert "_u = fsolve(_t0, _seed)" in src
    assert "return np.concatenate([np.ravel(V_1)])" in src


def test_emit_python_initial_steady_square():
    """``steady_state=True`` keeps the residual count square: the pin
    residuals live in the ``else`` branch so ``u``'s layout never
    changes between modes."""
    src = emit_python(_plan(_build()), _emit_space())
    assert "if steady_state:" in src
    assert "else:" in src
    # non-steady pins are guarded — steady mode never reads par.ic0_*
    pin = src.index('_e0 = (par["ic0_V_1"]) - V_1')
    assert src.rindex("else:", 0, pin) > src.index("if steady_state:")
    assert "_u = fsolve(_t0, _seed)" in src  # 6 runtime + 2 pin


def test_emit_python_initial_cells():
    """Cell-supplied IC: the cells literal becomes the state's pin
    residual in the non-steady branch; m is still a ``u`` unknown."""
    src = emit_python(
        _plan(_build(), values={_var("m"): {"c1": 1.0, "c2": 2.0}}),
        _emit_space())
    assert '_e0 = (_ictab("V_1")) - V_1  # IC pin' in src
    assert '_seed[0:2] = np.ravel(_ictab("V_1"))' in src  # IC-seeded
    assert 'par["ic0_V_1"]' not in src
    assert "V_1 = u[0:2]" in src            # state — always unknown
    assert "V_1 = _u[0:2]" in src
    assert "return np.concatenate([np.ravel(V_1)])" in src


def test_emit_python_initial_equation():
    """Computed IC: the init-covered state is a u unknown and the
    ``initialise`` block contributes the first residual."""
    eqs = _init_equations()
    src = emit_python(
        _plan(_build(equations=eqs), equations=eqs), _emit_space())
    assert "V_1 = u[0:2]" in src            # x0 solved, not pinned
    assert "V_2 = u[2:4]" in src
    assert "dV_1 = u[6:8]" in src
    assert "_e0 = (V_2) - V_1" in src       # initialise residual first
    assert 'par["ic0_V_1"]' not in src     # init-covered — no par pin
    assert "_u = fsolve(_t0, _seed)" in src
    assert "V_1 = _u[0:2]" in src           # y0 pulls the solved slice


def test_emit_python_initial_guess():
    """``root!`` lhs vars seed the nested solve's x0 from the outer
    iterate."""
    canon = Expression(SOLVE_ROOT, (VariableReference(_var("p_in")),))
    src = emit_python(
        _plan(_build(), canonicals={_eq("flow"): canon}),
        _emit_space())
    assert ("x0 = np.ravel(V_3_diffusion_transport)  "
            "# root! guess" in src)


def test_emit_python_executes(tmp_path, monkeypatch):
    """The emitted module actually runs: ``initial`` fsolves the t=0
    system (pin residual honoured, ``steady_state`` releases it and
    solves der = 0), ``derivative`` feeds ``solve_ivp``.  Skips without
    numpy/scipy — the backend venv doesn't carry them; emitted code
    runs standalone."""
    np = pytest.importorskip("numpy")
    sivp = pytest.importorskip("scipy.integrate")
    pytest.importorskip("scipy.optimize")
    cp = _plan(_build())
    space = _emit_space()
    (tmp_path / "model_data.json").write_text(emit_data(cp, space))
    monkeypatch.chdir(tmp_path)
    mod = {}
    exec(emit_python(cp, space), mod)
    par = {"V_5": 0.1, "ic0_V_1": np.array([1.0, 0.0])}
    y0 = mod["initial"](par)
    np.testing.assert_allclose(y0, [1.0, 0.0])
    dy = mod["derivative"](0.0, y0, par)
    np.testing.assert_allclose(dy, [-0.1, 0.0])   # dm1 = -k*m1 outflow
    sol = sivp.solve_ivp(lambda t, y: mod["derivative"](t, y, par),
                         (0, 10), y0)
    assert sol.success
    ys = mod["initial"]({"V_5": 0.1}, steady_state=True)
    np.testing.assert_allclose(ys, [0.0, 0.0], atol=1e-8)


def test_emit_julia_initial():
    """The Julia t0 block: keyword flag, 1-based slices, ``. -``
    residuals, out-of-place nlsolve, ``;``-concat y0."""
    src = emit_julia(_plan(_build()), _emit_space())
    assert "function initial(par; steady_state=false)" in src
    assert "V_1 = u[1:2]" in src            # state — always unknown
    assert "V_2 = u[3:4]" in src
    assert "dV_1 = u[7:8]" in src
    assert "_r0 = vec((V_1) .- V_2)" in src
    assert ("_r2 = vec((V_4 * V_3_lumped_capacity) .- dV_1)" in src)
    assert "total_diff = (x, y) -> x .* 0" in src
    assert "append!(_rs, Any[vec(dV_1)])  # der = 0" in src
    assert "_e0 = vec((par.ic0_V_1) .- V_1)  # IC pin" in src
    assert "_u = nlsolve(_t0, zeros(8)).zero" in src
    assert "return vcat(V_1)" in src


def test_emit_julia_constrained():
    """The Julia prescribed-balance block: a nested out-of-place
    ``_balance`` residual over the non-state unknowns solved via the
    module-level ``_solve_balance`` (footer), ``vec``'d residuals,
    ``d<state>`` slots dropping into ``dy``; ``initial`` routes
    through the same checked solve."""
    cp = CodePlan(
        params=[ParamSlot(var=_var("m"), instance="V_1@et",
                          name="V_1", kind="parameter"),
                ParamSlot(var=_var("J"), instance="V_3@et",
                          name="V_3", kind="parameter")],
        levels=[[PlanBlock(entity_type="et", equation="law",
                           lhs=_var("p"), lhs_instance="V_2@et",
                           lhs_name="V_2", rhs="V_1")]],
        constraints=[PlanBlock(entity_type="et", equation="balance",
                               lhs=_var("J"), lhs_instance="V_3@et",
                               lhs_name="V_3", rhs="V_2")])
    src = emit_julia(cp, _emit_space())
    assert "using NLsolve" in src
    assert "    function _balance(u)" in src        # nested
    assert "V_2 = u[1:1]" in src
    assert "_r0 = vec((V_1) .- V_2)" in src
    assert "_r1 = vec((V_2) .- V_3)" in src
    assert "return vcat(_r0, _r1)" in src
    assert "_u = _solve_balance(_balance, 1, :balance)" in src
    assert "V_2 = _u[1:1]" in src
    assert ("\nfunction _solve_balance(fun, count, key)" in src
            )                                        # module-level
    assert "res = nlsolve(fun, zeros(count))" in src
    assert "return res.zero" in src

    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et",
                          entity_type="et", name="V_1", size=1)],
        params=[ParamSlot(var=_var("k"), instance="V_5@et",
                          name="V_5", kind="parameter"),
                ParamSlot(var=_var("J"), instance="V_3@et",
                          name="V_3", kind="parameter")],
        levels=[[PlanBlock(entity_type="et", equation="law",
                           lhs=_var("p"), lhs_instance="V_2@et",
                           lhs_name="V_2", rhs="V_5")],
                [PlanBlock(entity_type="et", equation="mass",
                           lhs=_var("m"), lhs_instance="V_1@et",
                           lhs_name="V_1", rhs="V_2")]],
        constraints=[PlanBlock(entity_type="et", equation="balance",
                               lhs=_var("J"), lhs_instance="V_3@et",
                               lhs_name="V_3", rhs="V_2 - V_2")])
    src = emit_julia(cp, _emit_space())
    assert "dV_1 = _u[2:2]" in src
    assert "dy[1:1] = vec(dV_1)" in src
    assert ("_u = _solve_balance(_t0, 3, (:t0, steady_state))" in src
            )                                        # t0 solve checked


def test_emit_matlab_initial():
    """The Matlab t0 block: explicit flag arg (no defaults), MultiDimVar
    wraps inside the nested _t0, .value residuals, fsolve."""
    src = emit_matlab(_plan(_build()), _emit_space())
    assert "function y0 = initial(par, steady_state)" in src
    assert ("V_1 = MultiDimVar({'N'}, 2, {'N'}, u(1:2));" in src)
    assert ("V_2 = MultiDimVar({'N'}, 2, {'N'}, u(3:4));" in src)
    assert ("dV_1 = MultiDimVar({'N'}, 2, {'N'}, u(7:8));" in src)
    assert "promo_r0 = (V_1) - V_2;" in src
    assert "r = [promo_r0.value; promo_r1.value; promo_r2.value];" in src
    assert "totalDiff = @(x, y) x .* 0;" in src
    assert "r = [r; dV_1.value];  % der = 0" in src
    # the pin wrap references no u-local name — hoisted to a
    # function-level bind; the residual keeps just the reference.
    assert ("promo_k1 = MultiDimVar({'N'}, 2, {'N'}, par.ic0_V_1);"
            "  % u-independent" in src)
    assert "promo_e0 = (promo_k1) - V_1;  % IC pin" in src
    assert "promo_u = fsolve(@promo_t0, zeros(8, 1));" in src
    assert "y0 = [V_1.value(:)];" in src


def test_emit_python_instantiated_pressure():
    """Two capacities with the pressure *instantiated* in each: p
    binds as a parameter slot (par lookup), the prop equation drops
    out of the schedule, and flow sits at level 0 — an instantiated
    var is a source, like a constant."""
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal")],
        base_equation=_eq("bal"),
        state_variables=[_var("m")],
        instantiated=[_var("p")],
        ports=[_var("J")],
        closed=True)
    cp = _plan(_build(assignments=assignments))
    # prop is gone: flow at level 0, bal at level 1.
    seq = [b.equation for lvl in cp.levels for b in lvl]
    assert seq == [_eq("flow"), _eq("bal")]
    src = emit_python(cp, _emit_space())
    assert 'V_2 = par["V_2"]' in src      # p is a parameter now
    assert "V_2 = V_1" not in src         # no prop block
    assert "V_6 = V_2.flat[[0, 1]]" in src
    assert "V_3_diffusion_transport = V_5 * V_6" in src
    assert ("dy[0:2] = np.ravel(_d(V_4 @ V_3_lumped_capacity))" in src)


# ---------------------------------------------------------------------------
# Problems
# ---------------------------------------------------------------------------

def test_missing_assignment_and_untyped_node():
    nodes = dict(NODES)
    nodes["x1"] = NodeInfo("x1", _et("reactor"))      # no assignment
    nodes["x2"] = NodeInfo("x2", None)                # untyped
    rep = _build(nodes=nodes)
    kinds = {p.kind for p in rep.problems}
    assert "no-assignment" in kinds
    assert "untyped-node" in kinds


def test_open_assignment_flagged():
    assignments = dict(ASSIGNMENTS)
    assignments[_et("lumped_capacity")] = AssignmentInfo(
        entity_type=_et("lumped_capacity"),
        sequence=[_eq("bal")], base_equation=_eq("bal"),
        state_variables=[_var("m")], ports=[_var("J")], closed=False)
    rep = _build(assignments=assignments)
    cap = _entity(rep, _et("lumped_capacity"))
    assert cap.has_assignment and not cap.closed
    assert any(p.kind == "assignment-open" for p in rep.problems)


def test_unmarked_input_problem():
    equations = dict(EQUATIONS)
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("k")], "E_2")
    rep = _build(equations=equations)
    cap = _entity(rep, _et("lumped_capacity"))
    k = _binding(cap, _var("k"))
    # k is parameter-class → parameter binding, not an unmarked input.
    assert k.binding == "parameter"
    variables = dict(VARIABLES)
    variables[_var("ext")] = VarInfo(_var("ext"), "external", "V_9")
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("ext")], "E_2")
    rep = _build(variables=variables, equations=equations)
    assert any(p.kind == "unmarked-input" for p in rep.problems)


# ---------------------------------------------------------------------------
# Endpoint test (throwaway store)
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(
            app, graph_iri="https://w3id.org/promo/ontology") as c:
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


def _seed_endpoint_model(store, canonical_slot=True):
    """Seed nodes/arcs, variables, equations into the ontology graph."""
    g = store.ontology_graph
    base = str(store.ONTOLOGY_GRAPH_IRI)

    def node(frag, et_frag, label):
        iri = URIRef(f"{base}/ModelNode_{frag}")
        g.add((iri, RDF.type, PROMO["ModelNode"]))
        g.add((iri, PROMO["entityType"], URIRef(_et(et_frag))))
        g.add((iri, RDFS.label, Literal(label)))
        return str(iri)

    def arc(frag, src, tgt):
        iri = URIRef(f"{base}/ModelArc_{frag}")
        g.add((iri, RDF.type, PROMO["ModelArc"]))
        g.add((iri, PROMO["source"], URIRef(src)))
        g.add((iri, PROMO["target"], URIRef(tgt)))
        g.add((iri, PROMO["arcType"], Literal("promo:ArcType/token-flow")))
        return str(iri)

    def var(frag, label, indices=(), tokens=(), cls="state",
            port=False, internal_id=None):
        iri = URIRef(_var(frag))
        g.add((iri, RDF.type, PROMO["Variable"]))
        g.add((iri, RDFS.label, Literal(label)))
        # §24: cls is expressed as an axisValue triple on the real
        # ontology terms — no flat variableClass literal exists anymore.
        _CLASS_TERM = {
            "constant": "term_determination_constant",
            "parameter": "term_function_parameter",
            "state": "term_function_state",
            "effort": "term_function_effort",
            "transport": "term_function_flow",
            "frame": "term_function_frame",
        }
        if cls in _CLASS_TERM:
            g.add((iri, PROMO["axisValue"],
                   URIRef(BASE + "#" + _CLASS_TERM[cls])))
        if internal_id:
            g.add((iri, PROMO["internalID"], Literal(internal_id)))
        for i in indices:
            g.add((iri, PROMO["indexStructure"], URIRef(i)))
        for t in tokens:
            g.add((iri, PROMO["carriesToken"], URIRef(t)))
        if port:
            g.add((iri, PROMO["portVariable"], Literal(True)))
        return str(iri)

    def eq(frag, lhs_iri, inputs, internal_id, rhs=""):
        iri = URIRef(_eq(frag))
        g.add((iri, RDF.type, PROMO["Equation"]))
        g.add((iri, PROMO["internalID"], Literal(internal_id)))
        g.add((iri, PROMO["incidenceList"],
               Literal(json.dumps(inputs))))
        if rhs:
            g.add((iri, PROMO["rhs"], Literal(rhs)))
        g.add((URIRef(lhs_iri), PROMO["hasEquation"], iri))
        return str(iri)

    n1 = node("c1", "lumped_capacity", "C1")
    n2 = node("t1", "diffusion_transport", "T")
    n3 = node("c2", "lumped_capacity", "C2")
    arc("a1", n1, n2)
    arc("a2", n2, n3)

    m = var("m", "mass", [_idx("idx_node")], [_tok("mass")],
            internal_id="V_1")
    p = var("p", "pressure", [_idx("idx_node")], [_tok("mass")],
            port=True, internal_id="V_2")
    j = var("J", "diffusive flow", [_idx("idx_arc_diffusion")],
            [_tok("mass")], port=True, internal_id="V_3")
    f = var("F", "F_diff",
            [_idx("idx_node"), _idx("idx_arc_diffusion")],
            cls="constant", internal_id="V_4")
    k = var("k", "conductivity", cls="parameter", internal_id="V_5")
    pin = var("p_in", "effort in", [_idx("idx_arc_diffusion")],
              [_tok("mass")], internal_id="V_6")

    e_bal = eq("bal", m, [f, j], "E_1", rhs="reduceSum(V_4 * V_3, A_diff)")
    e_prop = eq("prop", p, [m], "E_2", rhs="V_1")
    e_flow = eq("flow", j, [k, pin], "E_3", rhs="V_5 * V_6")

    # Corrected state semantics: the state m is the time-integral
    # result, so the base equation is the integrator slot — a definite
    # integral over the floor time coordinate.  (Fixture scaffolding:
    # the plumbing under test keys off the structure, not the model
    # physics.  ``canonical_slot`` is off only where a test's premise
    # is literal-only legacy equations.)
    if canonical_slot:
        time_t = f"{BASE}#V_11"
        time_to = f"{BASE}#V_21"
        attach_rhs_expression(
            g, URIRef(e_bal),
            Expression(DEFINITE_INTEGRAL, (
                VariableReference(j),
                VariableReference(time_t),
                VariableReference(time_to),
                VariableReference(time_t),
            )))
    return {
        "nodes": (n1, n2, n3), "m": m, "p": p, "j": j, "f": f,
        "k": k, "pin": pin,
        "e_bal": e_bal, "e_prop": e_prop, "e_flow": e_flow,
    }


def test_model_endpoint(client):
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    # Behaviour assignments via the BL endpoint (evaluates + stamps
    # closed).
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": _et("lumped_capacity"),
        "sequence": [ids["e_bal"], ids["e_prop"]],
        "base_equation": ids["e_bal"],
        "ports": [ids["j"]],
        # p is computed for the transport's effort port — a donated
        # variable, declared output under §21 (else its definer prunes).
        "outputs": [ids["p"]],
    })
    assert r.status_code == 200, r.text
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": _et("diffusion_transport"),
        "sequence": [ids["e_flow"]],
        # no base_equation: stateless transport — otherwise the closure
        # would stamp J as state variable and the scheduler would treat
        # it as integrator output.  §21: J is the exported flow — an
        # output; without the mark the tip blocks closure.
        "instantiated": [ids["k"]],
        "ports": [ids["pin"]],
        "outputs": [ids["j"]],
    })
    assert r.status_code == 200, r.text

    # vars= names the artefact the assignments were PUT under — its
    # derived <iri>/assignments graph is where they live.
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    body = r.json()

    # Index element sets.
    assert body["indices"][_idx("idx_node")] == list(body["indices"][_idx("idx_node")])
    assert set(body["indices"][_idx("idx_arc")]) == {
        f"{graph}/ModelArc_a1", f"{graph}/ModelArc_a2"}

    ets = {e["entity_type"]: e for e in body["entity_types"]}
    cap = ets[_et("lumped_capacity")]
    tr = ets[_et("diffusion_transport")]
    assert cap["has_assignment"] and tr["has_assignment"]
    assert len(cap["nodes"]) == 2 and len(tr["nodes"]) == 1
    assert ids["m"] in cap["state_variables"]

    cap_vars = {v["var"]: v for v in cap["variables"]}
    assert cap_vars[ids["f"]]["binding"] == "incidence"
    assert cap_vars[ids["f"]]["matrix"] == _idx("idx_arc_diffusion")
    assert cap_vars[ids["m"]]["indices"][_idx("idx_node")] == cap["nodes"]
    tr_vars = {v["var"]: v for v in tr["variables"]}
    assert tr_vars[ids["k"]]["binding"] == "parameter"
    assert tr_vars[ids["pin"]]["binding"] == "port"

    # Equation sequence: canonical topological order, base last.
    assert [e["equation"] for e in cap["equations"]] == [
        ids["e_prop"], ids["e_bal"]]

    # Ports: transport's effort port bound per contact; capacity's
    # flow port bound at the arc element.
    pin_ports = [p for p in body["ports"] if p["var"] == ids["pin"]]
    assert len(pin_ports) == 2
    assert all(p["status"] == "bound" for p in pin_ports)
    assert {p["peer_var"] for p in pin_ports} == {ids["p"]}
    j_ports = [p for p in body["ports"] if p["var"] == ids["j"]]
    assert all(p["status"] == "bound" for p in j_ports)
    assert {p["element"] for p in j_ports} == {
        f"{graph}/ModelArc_a1", f"{graph}/ModelArc_a2"}

    # Incidence matrices ride along.
    assert body["incidence"]["base"]["arcs"] == [
        f"{graph}/ModelArc_a1", f"{graph}/ModelArc_a2"]

    # A closed two-assignment model: no unbound/ambiguous port problems.
    assert not [p for p in body["problems"]
                if p["kind"].endswith("-port")]

    # Schedule: prop → flow → bal, no algebraic loops.
    lvl = {b["equation"]: i
           for i, level in enumerate(body["schedule"]["levels"])
           for b in level}
    assert lvl[ids["e_prop"]] == 0
    assert lvl[ids["e_flow"]] == 1
    assert lvl[ids["e_bal"]] == 2
    assert body["schedule"]["loops"] == []


def test_model_endpoint_requires_graph(client):
    r = client.get("/api/instantiate/model")
    assert r.status_code == 400


def test_model_endpoint_surfaces_structural_diagnostics(client):
    """The /model report runs plan() + the structural bipartite check
    (ruled 2026-12-03): overdetermination is modelling-stage
    information, not an export-time surprise.  A redundant second
    equation competing for the same variable's slots must surface as
    ``overdetermined-equation`` in the report's problems; the
    well-posed seeded model carries no structural kinds."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    # A redundant equation competing with e_prop for p's slots.
    g = store.dataset.graph(URIRef(graph))
    extra = URIRef(_eq("prop_redundant"))
    g.add((extra, RDF.type, PROMO["Equation"]))
    g.add((extra, PROMO["internalID"], Literal("E_9")))
    g.add((extra, PROMO["incidenceList"],
           Literal(json.dumps([ids["m"]]))))
    g.add((extra, PROMO["rhs"], Literal("V_1")))
    g.add((URIRef(ids["p"]), PROMO["hasEquation"], extra))

    # The guarded write path dedupes same-lhs equations out of the
    # sequence (closure._reclose) — overdetermination cannot be
    # authored intra-assignment; it arrives as stale/pre-guard data
    # or through cross-entity coupling.  Simulate the stale case:
    # write the clean assignment, then append the redundant equation
    # to the persisted rdf:List directly.
    _seed_assignments(client, ids)
    ag = store.dataset.graph(
        URIRef(f"{graph}/assignments"))
    res = next(ag.subjects(PROMO["forEntityType"],
                           URIRef(_et("lumped_capacity"))))
    head = ag.value(res, PROMO["hasEquationSequence"])
    seq = [str(i) for i in Collection(ag, head)]
    from backend.behaviour.service import _drop_list
    _drop_list(ag, head)
    ag.remove((res, PROMO["hasEquationSequence"], None))
    new_head = BNode()
    Collection(ag, new_head,
               [URIRef(e) for e in seq] + [extra])
    ag.add((res, PROMO["hasEquationSequence"], new_head))

    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    kinds = [p["kind"] for p in r.json()["problems"]]
    assert "overdetermined-equation" in kinds

    # /code sees the same problem list — one assembly path.
    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "python"})
    assert r.status_code == 200, r.text
    assert "overdetermined-equation" in r.json()["problems"]


def test_model_endpoint_wellposed_has_no_structural_problems(client):
    """The seeded two-assignment model is structurally well-posed —
    no overdetermined/underdetermined kinds in the report."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    kinds = [p["kind"] for p in r.json()["problems"]]
    assert "overdetermined-equation" not in kinds
    assert "underdetermined-variable" not in kinds


def _seed_assignments(client, ids):
    """The two behaviour assignments for the seeded model.

    §21: donated variables are declared outputs — ``p`` feeds the
    transport's effort port, ``J`` is the transport's exported flow.
    """
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": _et("lumped_capacity"),
        "sequence": [ids["e_bal"], ids["e_prop"]],
        "base_equation": ids["e_bal"],
        "ports": [ids["j"]],
        "outputs": [ids["p"]],
    })
    assert r.status_code == 200, r.text
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": _et("diffusion_transport"),
        "sequence": [ids["e_flow"]],
        "instantiated": [ids["k"]],
        "ports": [ids["pin"]],
        "outputs": [ids["j"]],
    })
    assert r.status_code == 200, r.text



def test_interpolated_surface_end_to_end(client, tmp_path, monkeypatch):
    """R-DATA-15/16 end-to-end: a tabled surface seeded on the store
    binds as ``surface`` in the plan, ships its grid in
    ``model_data.json``, and the emitted python evaluates it through
    ``promo_interp_multilinear`` at the reference site.

    Table: z(x, y) = x + 2y on the unit square (axes x, y grid
    [0, 1] each; row-major flat [z(0,0), z(0,1), z(1,0), z(1,1)]).
    Bilinear interpolation reproduces it exactly, so interior probes
    check the corner-weight machinery to machine precision."""
    np = pytest.importorskip("numpy")
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    graph = str(store.ONTOLOGY_GRAPH_IRI)
    g = store.ontology_graph

    # Closure content: two scalar inputs + the opaque surface + a
    # donor variable whose equation references the surface.
    def scalar(frag, label, internal_id):
        iri = URIRef(_var(frag))
        g.add((iri, RDF.type, PROMO["Variable"]))
        g.add((iri, RDFS.label, Literal(label)))
        g.add((iri, PROMO["internalID"], Literal(internal_id)))
        return str(iri)

    x_in = scalar("x_in", "table input x", "V_7")
    y_in = scalar("y_in", "table input y", "V_8")
    sigma = scalar("sig_tab", "tabled surface", "V_9")
    q = scalar("q_probe", "surface probe", "V_10")
    e_q = str(URIRef(_eq("probe")))
    g.add((URIRef(e_q), RDF.type, PROMO["Equation"]))
    g.add((URIRef(e_q), PROMO["internalID"], Literal("E_4")))
    g.add((URIRef(e_q), PROMO["incidenceList"],
           Literal(json.dumps([sigma]))))
    g.add((URIRef(e_q), PROMO["rhs"], Literal("V_9")))
    g.add((URIRef(q), PROMO["hasEquation"], URIRef(e_q)))

    method = f"{BASE}#interp_multilinear"
    store.set_table_surface(
        g, sigma,
        axes=[{"variable": x_in, "units": [0] * 7, "grid": [0.0, 1.0]},
              {"variable": y_in, "units": [0] * 7, "grid": [0.0, 1.0]}],
        values=[0.0, 2.0, 1.0, 3.0],          # z = x + 2y, x outer
        method=method)

    # round-trip the storage channel
    tab = store.table_surface(g, sigma)
    assert tab is not None
    assert [a["grid"] for a in tab["axes"]] == [[0.0, 1.0], [0.0, 1.0]]
    assert tab["values"] == [0.0, 2.0, 1.0, 3.0]
    assert tab["method"] == method

    # assignments: capacity gains the probe equation and the two
    # closure inputs as instantiated parameters; q rides the §21
    # outputs channel so the emitted module exposes it.
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": _et("lumped_capacity"),
        "sequence": [ids["e_bal"], ids["e_prop"], e_q],
        "base_equation": ids["e_bal"],
        "ports": [ids["j"]],
        "outputs": [ids["p"], q],
        "instantiated": [x_in, y_in],
    })
    assert r.status_code == 200, r.text
    r = client.put("/api/behaviour/assignment", json={
        "entity_type": _et("diffusion_transport"),
        "sequence": [ids["e_flow"]],
        "instantiated": [ids["k"]],
        "ports": [ids["pin"]],
        "outputs": [ids["j"]],
    })
    assert r.status_code == 200, r.text

    # -- plan level: the surface binding class -----------------------
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    body = r.json()
    cap = {e["entity_type"]: e
           for e in body["entity_types"]}[_et("lumped_capacity")]
    cap_vars = {v["var"]: v for v in cap["variables"]}
    assert cap_vars[sigma]["binding"] == "surface"
    assert cap_vars[sigma]["role"] == "surface"
    assert cap_vars[x_in]["binding"] == "parameter"
    assert not [p for p in body["problems"]
                if p["kind"].startswith("surface-")]

    # -- emit level: helper, constant, data-file section -------------
    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "python"})
    assert r.status_code == 200, r.text
    src = r.json()["source"]
    assert "def promo_interp_multilinear(table, *args):" in src
    assert "_surftab(\"_promo_tab_var_sig_tab_" in src
    assert "promo_interp_multilinear(_promo_tab_var_sig_tab_" in src
    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "data"})
    data = json.loads(r.json()["source"])
    tname = next(iter(data["tables"]))
    assert data["tables"][tname]["axes"] == [[0.0, 1.0], [0.0, 1.0]]
    assert data["tables"][tname]["values"] == [0.0, 2.0, 1.0, 3.0]
    assert data["tables"][tname]["method"] == "interp_multilinear"

    # -- execution: interior probes reproduce z = x + 2y exactly -----
    (tmp_path / "model_data.json").write_text(r.json()["source"])
    monkeypatch.chdir(tmp_path)
    mod = {}
    exec(src, mod)
    par = {"V_5": 0.1, "V_7": 0.5, "V_8": 0.5,
           "ic0_V_1": np.array([1.0, 0.0])}
    y0 = mod["initial"](par)
    out = mod["outputs"](0.0, y0, par)
    np.testing.assert_allclose(out["V_10"], 0.5 + 2 * 0.5, atol=1e-12)
    par["V_7"], par["V_8"] = 0.25, 0.75
    out = mod["outputs"](0.0, y0, par)
    np.testing.assert_allclose(out["V_10"], 0.25 + 2 * 0.75, atol=1e-12)


def test_code_endpoint(client):
    """GET /api/instantiate/code emits the derivative function for
    the seeded model — python and julia."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "python"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] and body["target"] == "python"
    src = body["source"]
    assert "def derivative(t, y, par, out=None):" in src
    assert "V_1 = y[0:2]" in src
    assert 'V_5 = par["V_5"]' in src
    assert "V_6 = V_2.flat[[0, 1]]" in src
    assert "V_3_diffusion_transport = V_5 * V_6" in src
    assert ("dy[0:2] = np.ravel(_d(V_3_lumped_capacity))" in src)
    # §21 outputs — p (lumped, V_2) and j (transport export,
    # V_3_diffusion_transport) ride the out channel; the wrapper
    # returns the recorded dict.
    assert "if out is not None:  # §21 outputs" in src
    assert 'out["V_2"] = _d(V_2)' in src
    assert ('out["V_3_diffusion_transport"] = '
            '_d(V_3_diffusion_transport)' in src)
    assert "def outputs(t, y, par):" in src
    assert "derivative(t, y, par, out=_o)" in src

    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "julia"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] and body["target"] == "julia"
    assert ("function derivative!(dy, y, par, t; outs=nothing)"
            in body["source"])
    assert "outs[:V_2] = V_2" in body["source"]
    assert "outs[:V_3_diffusion_transport]" in body["source"]
    assert "function outputs(y, par, t)" in body["source"]
    assert "dy[1:2] = V_3_lumped_capacity" in body["source"]

    # ?target=data — the shared model_data.json the generated code
    # loads (F's COO entries are 0-based; loaders shift per-language).
    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "data"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] and body["target"] == "data"
    data = json.loads(body["source"])
    assert data["matrices"]["V_4"] == {
        "m": 2, "n": 2, "i": [0, 1], "j": [0, 1], "v": [-1, 1]}

    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "target": "cobol"})
    assert r.status_code == 400


def _seed_referenced_composite(store):
    """§22: host artefact with one referenced-composite occurrence of a
    t1—a2—c2 submodel (capacity + diffusion transport), open arc = the
    boundary contact between host c1 and the occurrence's transport."""
    onto = str(store.ONTOLOGY_GRAPH_IRI)
    asg = f"{onto}/assignments"
    HOST = "https://example.org/host"
    SUB = "https://example.org/sub"

    host_iri = store.create_artefact_graph(
        HOST, "model", uses=[onto], uses_library=[onto],
        uses_assignment=[asg])
    sub_iri = store.create_artefact_graph(
        SUB, "model", uses=[onto], uses_library=[onto],
        uses_assignment=[asg])
    hg = store.dataset.graph(host_iri)
    sg = store.dataset.graph(sub_iri)

    def node(g, base, frag, et_frag, label):
        iri = URIRef(f"{base}/ModelNode_{frag}")
        g.add((iri, RDF.type, PROMO["ModelNode"]))
        g.add((iri, PROMO["entityType"], URIRef(_et(et_frag))))
        g.add((iri, RDFS.label, Literal(label)))
        return str(iri)

    def arc(g, base, frag, src, tgt):
        iri = URIRef(f"{base}/ModelArc_{frag}")
        g.add((iri, RDF.type, PROMO["ModelArc"]))
        g.add((iri, PROMO["source"], URIRef(src)))
        g.add((iri, PROMO["target"], URIRef(tgt)))
        g.add((iri, PROMO["arcType"],
               Literal("promo:ArcType/token-flow")))
        return str(iri)

    # sub doc: t —a2— c2  (what extract-submodel would have written)
    st = node(sg, SUB, "t1", "diffusion_transport", "T")
    sc = node(sg, SUB, "c2", "lumped_capacity", "C2")
    arc(sg, SUB, "a2", st, sc)

    # host doc: c1 —b1— {ref(sub)}; b1's target names the submodel's
    # transport node (the terminal the open arc surfaces).
    hc = node(hg, HOST, "c1", "lumped_capacity", "C1")
    b1 = arc(hg, HOST, "b1", hc, st)
    comp = URIRef(f"{HOST}/Composite_1")
    hg.add((comp, RDF.type, PROMO["Composite"]))
    hg.add((comp, PROMO["refersTo"], sub_iri))
    hg.add((comp, PROMO["openArcs"],
            Literal(json.dumps([{"iri": b1, "isSource": False}]))))
    return {"host": HOST, "sub": SUB, "comp": str(comp),
            "hc": hc, "b1": b1, "st": st, "sc": sc}


def test_code_bundle_endpoint(client):
    """GET /api/instantiate/code/bundle — the model directory as a
    zip: <name>/<name>.m (dispatcher renamed → no filename
    mismatch), model_data.json, run.m, and a self-contained
    @MultiDimVar copy."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    r = client.get("/api/instantiate/code/bundle",
                   params={"graph": graph, "vars": graph,
                           "name": "test_01"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert "test_01.zip" in r.headers["content-disposition"]
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(zf.namelist())
    assert {"test_01/test_01.m", "test_01/model_data.json",
            "test_01/run.m",
            "@MultiDimVar/MultiDimVar.m"} <= names
    assert not any(n.startswith("test_01/@MultiDimVar") for n in names)
    src = zf.read("test_01/test_01.m").decode()
    assert "function [result, outs] = test_01(varargin)" in src
    assert "function [dy, outs] = promo_derivative" in src
    data = json.loads(zf.read("test_01/model_data.json"))
    assert "matrices" in data
    run = zf.read("test_01/run.m").decode()
    assert "m = test_01();" in run
    assert "fullfile(here, '..')" in run and "m.initial" in run
    assert "V_5" in run                        # param names listed

    # no name= — falls back to the artefact label / IRI tail
    r = client.get("/api/instantiate/code/bundle",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    base = (r.headers["content-disposition"]
            .rsplit('filename="', 1)[-1].rstrip('".zip'))
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert f"{base}/{base}.m" in set(zf.namelist())
    assert f"{base}(varargin)" in zf.read(
        f"{base}/{base}.m").decode()


def test_code_export_endpoint(client, tmp_path, monkeypatch):
    """POST /api/instantiate/code/export — the same file set as the
    zip, written under <PROMO_DATA_DIR>/generated/: the Docker-volume
    delivery channel (the bundle needs no writable mount; this does).
    generated/ is a pure re-emission target — _GENERATED.txt marks
    the subtree."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    store.dirty = False               # seed POSTs dirtied it already

    r = client.post("/api/instantiate/code/export",
                    params={"graph": graph, "vars": graph,
                            "name": "test_01"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["ok"] and out["target"] == "matlab"
    gen = tmp_path / "generated"
    assert out["dir"] == str(gen.resolve())
    assert (gen / "_GENERATED.txt").read_text().startswith("GENERATED")
    for rel in ("test_01/test_01.m", "test_01/model_data.json",
                "test_01/run.m", "@MultiDimVar/MultiDimVar.m"):
        assert (gen / rel).exists(), rel
        assert rel in out["files"]
    src = (gen / "test_01" / "test_01.m").read_text()
    assert "function [result, outs] = test_01(varargin)" in src
    assert not store.dirty        # file write, not a store mutation

    # non-matlab target: source + data only — no run.m/@MultiDimVar
    r = client.post("/api/instantiate/code/export",
                    params={"graph": graph, "vars": graph,
                            "name": "test_01", "target": "julia"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["ok"] and out["target"] == "julia"
    assert (gen / "test_01" / "test_01.jl").exists()
    assert (gen / "test_01" / "model_data.json").exists()
    assert "test_01/run.m" not in out["files"]

    r = client.post("/api/instantiate/code/export",
                    params={"graph": graph, "vars": graph,
                            "name": "test_01", "target": "fortran"})
    assert r.status_code == 400


def test_referenced_composite_endpoint(client):
    """§22 end to end: host model artefact + referenced submodel →
    /model expands the occurrence, /code emits call-style helpers,
    POST /instantiations persists a nested sub-plan with pins."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    onto = str(store.ONTOLOGY_GRAPH_IRI)
    fx = _seed_referenced_composite(store)
    prefix = fx["comp"] + "/"

    # -- /model: occurrence content merged under the path prefix ------
    r = client.get("/api/instantiate/model",
                   params={"graph": fx["host"], "vars": onto})
    assert r.status_code == 200, r.text
    body = r.json()
    occ_nodes = [n for e in body["entity_types"] for n in e["nodes"]
                 if n.startswith(prefix)]
    assert set(occ_nodes) == {prefix + fx["st"], prefix + fx["sc"]}

    # §22 Option A — the use site is the unit of instantiation: the
    # shared capacity entity type yields two instantiations, one per
    # occurrence, with disjoint node sets.
    caps = [e for e in body["entity_types"]
            if e["entity_type"] == _et("lumped_capacity")]
    trs = [e for e in body["entity_types"]
           if e["entity_type"] == _et("diffusion_transport")]
    host_cap = next(e for e in caps if e["occurrence"] == "")
    occ_cap = next(e for e in caps if e["occurrence"] == prefix)
    tr = next(e for e in trs if e["occurrence"] == prefix)
    assert host_cap["nodes"] == [fx["hc"]]
    assert occ_cap["nodes"] == [prefix + fx["sc"]]
    assert tr["nodes"] == [prefix + fx["st"]]
    assert occ_cap["has_assignment"] and tr["has_assignment"]
    # instances carry the occurrence path — disjoint identities
    assert all(v["instance"].startswith(prefix)
               for v in occ_cap["variables"])
    assert all(not v["instance"].startswith(prefix)
               for v in host_cap["variables"])

    # boundary arc b1 survives in the host registry, re-pointed at the
    # occurrence instance; the inner copy is not duplicated.
    assert fx["b1"] in body["indices"][_idx("idx_arc")]

    # ports across the boundary: the transport's effort port binds at
    # each capacity contact — host c1 (via b1) and the occurrence's
    # own c2 (via inner a2).
    pin_ports = [p for p in body["ports"] if p["var"] == ids["pin"]]
    assert {p["element"] for p in pin_ports} == {
        fx["hc"], prefix + fx["sc"]}
    assert all(p["status"] == "bound" for p in pin_ports)
    assert {p["peer_var"] for p in pin_ports} == {ids["p"]}

    # -- /code: occurrence blocks emitted call-style ------------------
    r = client.get("/api/instantiate/code",
                   params={"graph": fx["host"], "vars": onto,
                           "target": "python"})
    assert r.status_code == 200, r.text
    src = r.json()["source"]
    assert "def derivative(t, y, par, out=None):" in src
    # occurrence blocks emitted under the helper-function style — the
    # submodel contributes flow/balance blocks on its own slice
    assert "Composite_1" in src or "occ" in src

    # -- POST /instantiations: nested sub-plan persisted --------------
    r = client.post("/api/instantiate/instantiations",
                    params={"graph": fx["host"]},
                    json={"vars": onto})
    assert r.status_code == 200, r.text
    inst_iri = URIRef(r.json()["iri"])
    hg = store.dataset.graph(inst_iri)
    subs = list(hg.objects(inst_iri, PROMO["hasSubPlan"]))
    assert len(subs) == 1
    sub_inst = subs[0]
    assert str(hg.value(sub_inst, PROMO["occurrencePath"])) == prefix
    assert str(hg.value(sub_inst, PROMO["instantiates"])) == fx["sub"]
    assert str(hg.value(sub_inst, PROMO["usesLibrary"])) == onto
    plan = json.loads(str(hg.value(sub_inst, PROMO["plan"])))
    # §22 Option A: per-occurrence bindings — the slice owns the
    # occurrence capacity's state and both occurrences' blocks on
    # occurrence types (a bound boundary arc does not disqualify a
    # block; ownership is the instantiation's).
    assert plan["states"] != []
    assert all(s["occurrence"] == prefix for s in plan["states"])
    flat = [b for lvl in plan["levels"] for b in lvl]
    assert flat
    assert all(b["occurrence"] == prefix for b in flat)
    lhs_ets = {(b["entity_type"], b["equation"]) for b in flat}
    assert (_et("lumped_capacity"), _eq("bal")) in lhs_ets
    assert (_et("diffusion_transport"), _eq("flow")) in lhs_ets


def _seed_two_occurrences(store):
    """§22: host artefact with TWO occurrences of the same submodel —
    the Option-A regression case.  Two host capacities each connect a
    boundary arc to their own occurrence's transport terminal."""
    onto = str(store.ONTOLOGY_GRAPH_IRI)
    asg = f"{onto}/assignments"
    HOST = "https://example.org/host2"
    SUB = "https://example.org/sub2"

    host_iri = store.create_artefact_graph(
        HOST, "model", uses=[onto], uses_library=[onto],
        uses_assignment=[asg])
    sub_iri = store.create_artefact_graph(
        SUB, "model", uses=[onto], uses_library=[onto],
        uses_assignment=[asg])
    hg = store.dataset.graph(host_iri)
    sg = store.dataset.graph(sub_iri)

    def node(g, base, frag, et_frag, label):
        iri = URIRef(f"{base}/ModelNode_{frag}")
        g.add((iri, RDF.type, PROMO["ModelNode"]))
        g.add((iri, PROMO["entityType"], URIRef(_et(et_frag))))
        g.add((iri, RDFS.label, Literal(label)))
        return str(iri)

    def arc(g, base, frag, src, tgt):
        iri = URIRef(f"{base}/ModelArc_{frag}")
        g.add((iri, RDF.type, PROMO["ModelArc"]))
        g.add((iri, PROMO["source"], URIRef(src)))
        g.add((iri, PROMO["target"], URIRef(tgt)))
        g.add((iri, PROMO["arcType"],
               Literal("promo:ArcType/token-flow")))
        return str(iri)

    # one shared submodel: t —a2— c2
    st = node(sg, SUB, "t1", "diffusion_transport", "T")
    sc = node(sg, SUB, "c2", "lumped_capacity", "C2")
    a2 = arc(sg, SUB, "a2", st, sc)

    # host doc: c1 —b1— {ref(sub)} and c3 —b2— {ref(sub)} — the same
    # submodel used at two sites
    out = {"host": HOST, "sub": SUB, "st": st, "sc": sc, "a2": a2}
    for n, (hfrag, hlabel, bfrag, cfrag) in enumerate(
            [("c1", "C1", "b1", "Composite_1"),
             ("c3", "C3", "b2", "Composite_2")], start=1):
        hc = node(hg, HOST, hfrag, "lumped_capacity", hlabel)
        b = arc(hg, HOST, bfrag, hc, st)
        comp = URIRef(f"{HOST}/{cfrag}")
        hg.add((comp, RDF.type, PROMO["Composite"]))
        hg.add((comp, PROMO["refersTo"], sub_iri))
        hg.add((comp, PROMO["openArcs"],
                Literal(json.dumps([{"iri": b, "isSource": False}]))))
        out[f"hc{n}"] = hc
        out[f"b{n}"] = b
        out[f"comp{n}"] = str(comp)
    return out


def test_two_occurrences_of_one_submodel(client):
    """§22 Option A regression: two occurrences of ONE submodel.
    Pre-split, both uses collapsed onto shared var IRIs and the
    second occurrence's inner arcs were silently dropped.  Now each
    use site instantiates independently: disjoint instance IRIs,
    disjoint emitted names, both inner arcs, two populated
    sub-plans."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    onto = str(store.ONTOLOGY_GRAPH_IRI)
    fx = _seed_two_occurrences(store)
    p1, p2 = fx["comp1"] + "/", fx["comp2"] + "/"

    # -- /model -----------------------------------------------------
    r = client.get("/api/instantiate/model",
                   params={"graph": fx["host"], "vars": onto})
    assert r.status_code == 200, r.text
    body = r.json()

    trs = [e for e in body["entity_types"]
           if e["entity_type"] == _et("diffusion_transport")]
    assert {e["occurrence"] for e in trs} == {p1, p2}
    t1 = next(e for e in trs if e["occurrence"] == p1)
    t2 = next(e for e in trs if e["occurrence"] == p2)
    assert t1["nodes"] == [p1 + fx["st"]]
    assert t2["nodes"] == [p2 + fx["st"]]
    # disjoint instance identities across occurrences
    inst1 = {v["instance"] for v in t1["variables"]}
    inst2 = {v["instance"] for v in t2["variables"]}
    assert inst1.isdisjoint(inst2)
    assert all(i.startswith(p1) for i in inst1)
    assert all(i.startswith(p2) for i in inst2)

    # arc-collision regression: BOTH occurrences' inner arcs are in
    # the merged arc index — the second used to be dropped.
    arc_idx = set(body["indices"][_idx("idx_arc")])
    assert p1 + fx["a2"] in arc_idx
    assert p2 + fx["a2"] in arc_idx
    assert fx["b1"] in arc_idx and fx["b2"] in arc_idx

    # ports: each occurrence's effort port binds at its own two
    # contacts — the host peer and the occurrence's own capacity.
    pin_ports = [p for p in body["ports"] if p["var"] == ids["pin"]]
    assert len(pin_ports) == 4
    assert all(p["status"] == "bound" for p in pin_ports)
    assert {p["node"] for p in pin_ports} == {p1 + fx["st"], p2 + fx["st"]}
    assert {p["element"] for p in pin_ports} == {
        fx["hc1"], fx["hc2"], p1 + fx["sc"], p2 + fx["sc"]}

    # -- /code: disjoint emitted names ------------------------------
    r = client.get("/api/instantiate/code",
                   params={"graph": fx["host"], "vars": onto,
                           "target": "python"})
    assert r.status_code == 200, r.text
    src = r.json()["source"]
    assert "Composite_1_" in src and "Composite_2_" in src

    # -- POST /instantiations: one populated sub-plan per use -------
    r = client.post("/api/instantiate/instantiations",
                    params={"graph": fx["host"]},
                    json={"vars": onto})
    assert r.status_code == 200, r.text
    inst_iri = URIRef(r.json()["iri"])
    hg = store.dataset.graph(inst_iri)
    subs = list(hg.objects(inst_iri, PROMO["hasSubPlan"]))
    assert len(subs) == 2
    paths = {str(hg.value(s, PROMO["occurrencePath"])) for s in subs}
    assert paths == {p1, p2}
    for s in subs:
        plan = json.loads(str(hg.value(s, PROMO["plan"])))
        assert plan["levels"] != []
        assert plan["states"] != []


def test_pinned_plan_replay(client):
    """§22 pinned replay regression: ``POST /instantiations`` persists
    ``promo:plan`` on the artefact and one ``#occ_N`` sub-plan per
    referenced occurrence; ``?instantiation=`` on ``/code`` replays
    each without recomputing — identical source top-level, and each
    sub-plan emits its own contribution standalone."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    onto = str(store.ONTOLOGY_GRAPH_IRI)
    fx = _seed_referenced_composite(store)

    # fresh plan → pinned artefact (explicit IRI for deterministic #occ)
    inst = f"{fx['host']}#inst_1"
    r = client.post("/api/instantiate/instantiations",
                    params={"graph": fx["host"]},
                    json={"vars": onto, "iri": inst})
    assert r.status_code == 200, r.text
    assert r.json()["iri"] == inst

    # -- top-level replay: byte-identical source to fresh emission ----
    fresh = client.get("/api/instantiate/code",
                       params={"graph": fx["host"], "vars": onto,
                               "target": "python"})
    assert fresh.status_code == 200 and fresh.json()["ok"], fresh.text
    r = client.get("/api/instantiate/code",
                   params={"instantiation": inst, "target": "python"})
    assert r.status_code == 200, r.text
    replay = r.json()
    assert replay["ok"], replay.get("error")
    assert replay["source"] == fresh.json()["source"]
    assert replay["problems"] == fresh.json()["problems"]

    # -- #occ_N: each nested sub-plan replays standalone --------------
    hg = store.dataset.graph(URIRef(inst))
    subs = list(hg.objects(URIRef(inst), PROMO["hasSubPlan"]))
    assert subs
    for s in subs:
        r = client.get("/api/instantiate/code",
                       params={"instantiation": str(s),
                               "target": "python"})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["ok"], out.get("error")
        assert "def derivative(t, y, par, out=None):" in out["source"]
        # the slice's emitted names carry the occurrence tag
        assert "Composite_1_" in out["source"]

    # -- unknown instantiation → 404 ----------------------------------
    r = client.get("/api/instantiate/code",
                   params={"instantiation": f"{fx['host']}#nope",
                           "target": "python"})
    assert r.status_code == 404


def test_initial_endpoint(client):
    """POST /api/instantiate/initial runs the t=0 solve in-service:
    ``par`` supplies the parameter slot plus the ic0 pin; the response
    echoes ``par_needed`` and the solved state slices.
    ``steady_state`` releases the pins and solves der = 0."""
    np = pytest.importorskip("numpy")
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    r = client.post("/api/instantiate/initial",
                    params={"graph": graph, "vars": graph},
                    json={"par": {"V_5": 0.1, "ic0_V_1": [1.0, 0.0]}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"], body
    np.testing.assert_allclose(body["y0"], [1.0, 0.0])
    assert body["par_needed"] == ["V_5", "ic0_V_1"]
    st = body["states"][0]
    assert st["var"] == _var("m") and st["values"] == [1.0, 0.0]

    # Steady state: the pin is released — no ic0 in par.  der = 0
    # forces F·J = 0 → J = 0 → p = 0 → m = 0 (F invertible).
    r = client.post("/api/instantiate/initial",
                    params={"graph": graph, "vars": graph},
                    json={"par": {"V_5": 0.1}, "steady_state": True})
    body = r.json()
    assert body["ok"], body
    np.testing.assert_allclose(body["y0"], [0.0, 0.0], atol=1e-8)
    assert body["steady_state"]

    # Missing par keys → ok=False diagnostic, par_needed unchanged.
    r = client.post("/api/instantiate/initial",
                    params={"graph": graph, "vars": graph}, json={})
    body = r.json()
    assert not body["ok"]
    assert "V_5" in body["par_needed"] and body["error"]


def test_species_distribution_endpoint(client):
    """§20 readout: per-node/arc species sets, resolved through the
    model artefact's usesSpecies pin (no ?species= param)."""
    store = graph_store.get_store()
    base = str(store.ONTOLOGY_GRAPH_IRI)
    g = store.ontology_graph

    # Capabilities on the entity types used below (frag-stripped by
    # _entity_capabilities: cap_species_source -> species_source).
    for et, cap in (("lumped_capacity", "cap_species_source"),
                    ("diffusion_transport", "cap_species_transport")):
        e = URIRef(_et(et))
        g.add((e, RDF.type, PROMO["EntityType"]))
        g.add((e, PROMO["capability"], Literal(cap)))
    g.add((URIRef(_et("lumped_capacity")), PROMO["capability"],
           Literal("cap_reaction_host")))

    # Species artefact: components A, B, C; allocation "feed" = {A, B};
    # r1 fires on the feed (A+B→C), r2 starves (D never present).
    sg = store.dataset.graph(store.create_artefact_graph(
        "https://example.org/scheme", "species"))
    for c in ("A", "B", "C"):
        sg.add((URIRef(f"https://example.org/scheme#{c}"),
                RDF.type, PROMO["Component"]))
    sg.add((URIRef("https://example.org/scheme#A"), RDFS.label,
            Literal("comp A")))
    sg.add((URIRef("https://example.org/scheme#B"), RDFS.label,
            Literal("comp B")))
    for c in ("A", "B"):
        sg.add((URIRef("https://example.org/scheme#feed"),
                PROMO["member"],
                URIRef(f"https://example.org/scheme#{c}")))
    sg.add((URIRef("https://example.org/scheme#feed"),
            RDF.type, PROMO["Allocation"]))
    for rid, reactants, products in (
            ("r1", ("A", "B"), ("C",)),
            ("r2", ("D",), ("E",))):
        r = URIRef(f"https://example.org/scheme#{rid}")
        sg.add((r, RDF.type, PROMO["Reaction"]))
        for c in reactants:
            sg.add((r, PROMO["reactant"],
                    URIRef(f"https://example.org/scheme#{c}")))
        for c in products:
            sg.add((r, PROMO["product"],
                    URIRef(f"https://example.org/scheme#{c}")))

    # Model artefact pinned to the scheme (and the ontology for the
    # entity types): reservoir injects feed, transport node passes it.
    miri = store.create_artefact_graph(
        "https://example.org/m", "model",
        uses=[base], uses_species=["https://example.org/scheme"])
    mg = store.dataset.graph(miri)
    r_, t_, a_ = (URIRef(f"{miri}/ModelNode_r"),
                  URIRef(f"{miri}/ModelNode_t"),
                  URIRef(f"{miri}/ModelArc_a"))
    mg.add((r_, RDF.type, PROMO["ModelNode"]))
    mg.add((r_, PROMO["entityType"], URIRef(_et("lumped_capacity"))))
    mg.add((r_, PROMO["speciesAllocation"],
            URIRef("https://example.org/scheme#feed")))
    mg.add((r_, PROMO["hostsReaction"],
            URIRef("https://example.org/scheme#r1")))
    mg.add((r_, PROMO["hostsReaction"],
            URIRef("https://example.org/scheme#r2")))
    # §20 model-level alias: A reads as H2O in this model.
    mg.add((URIRef("https://example.org/scheme#A"),
            PROMO["speciesAlias"], Literal("H2O")))
    mg.add((t_, RDF.type, PROMO["ModelNode"]))
    mg.add((t_, PROMO["entityType"], URIRef(_et("diffusion_transport"))))
    mg.add((a_, RDF.type, PROMO["ModelArc"]))
    mg.add((a_, PROMO["source"], r_))
    mg.add((a_, PROMO["target"], t_))

    resp = client.get("/api/instantiate/species-distribution",
                      params={"graph": str(miri)})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["species"] == "https://example.org/scheme"  # pin fallback
    both = {"https://example.org/scheme#A",
            "https://example.org/scheme#B",
            "https://example.org/scheme#C"}     # C produced by r1
    assert set(body["nodes"][str(r_)]) == both
    assert set(body["nodes"][str(t_)]) == both   # transported
    assert set(body["arcs"][str(a_)]) == both

    # Q: r1 is active on the reservoir (reactants present); r2 is
    # hosted but starves; the transport node hosts nothing.
    assert body["reactions"] == {
        str(r_): ["https://example.org/scheme#r1"]}

    # §20 report labels: the alias wins over the artefact label;
    # unlabelled components get no entry.
    resp = client.get("/api/instantiate/model",
                      params={"graph": str(miri)})
    assert resp.status_code == 200, resp.text
    labels = resp.json()["labels"]
    assert labels["https://example.org/scheme#A"] == "H2O"
    assert labels["https://example.org/scheme#B"] == "comp B"
    assert "https://example.org/scheme#C" not in labels

    # A model with no pin and no ?species= -> empty maps.
    resp = client.get("/api/instantiate/species-distribution",
                      params={"graph": base})
    assert resp.status_code == 200
    assert resp.json()["nodes"] == {}


def test_values_endpoint(client):
    """§20 ν channel: value cells persist on the model artefact and
    surface on the parameter binding in the /model report."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    cells = {"r1|A": -1.0, "r1|B": -1.0, "r1|C": 1.0}
    r = client.put("/api/instantiate/values",
                   json={"variable": ids["k"], "values": cells})
    assert r.status_code == 200, r.text
    assert r.json()["values"] == cells

    # GET reads the same table back.
    r = client.get("/api/instantiate/values",
                   params={"graph": graph, "variable": ids["k"]})
    assert r.status_code == 200
    assert r.json()["values"] == cells

    # Fill rules (docs/value-fill.md): '*' keys round-trip as
    # promo:ValueFill resources — same API surface.
    fills = {"*|B": -1.0, "r1|C": 1.0}
    r = client.put("/api/instantiate/values",
                   json={"variable": ids["k"], "values": fills})
    assert r.status_code == 200, r.text
    assert r.json()["values"] == fills
    r = client.get("/api/instantiate/values",
                   params={"graph": graph, "variable": ids["k"]})
    assert r.json()["values"] == fills
    # restore the concrete table for the report check below
    client.put("/api/instantiate/values",
               json={"variable": ids["k"], "values": cells})

    # The /model report surfaces supplied cells on the binding.
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    tr = next(e for e in r.json()["entity_types"]
              if e["entity_type"] == _et("diffusion_transport"))
    k = next(v for v in tr["variables"] if v["var"] == ids["k"])
    assert k["binding"] == "parameter"
    assert k["values"] == cells

    # Replace semantics: a second PUT rewrites the whole table.
    r = client.put("/api/instantiate/values",
                   json={"variable": ids["k"], "values": {"r2|D": 2.0}})
    assert r.status_code == 200, r.text
    assert r.json()["values"] == {"r2|D": 2.0}


def test_code_endpoint_values(client):
    """§20 ν → codegen: a stored cell turns the scalar parameter into
    a literal in the emitted source (no par lookup)."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    r = client.put("/api/instantiate/values",
                   json={"variable": ids["k"], "values": {"": 1.5}})
    assert r.status_code == 200, r.text

    r = client.get("/api/instantiate/code",
                   params={"graph": graph, "vars": graph,
                           "target": "python"})
    assert r.status_code == 200, r.text
    src = r.json()["source"]
    assert 'V_5 = _tab("V_5")  # value cells' in src
    assert 'par["V_5"]' not in src

    # plan-time value problems reach the /model report (cell editor
    # badges) — a fill pattern with the wrong axis count.
    r = client.put("/api/instantiate/values",
                   json={"variable": ids["k"],
                         "values": {"*|x": 1.0}})
    assert r.status_code == 200, r.text
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    assert any(p["kind"] == "bad-fill" and p["var"] == ids["k"]
               for p in r.json()["problems"])


# ---------------------------------------------------------------------------
# IC-need derivation — t=0 requirements read off canonical RHS trees
# ---------------------------------------------------------------------------

def _tdiff(arg_iri: str) -> Expression:
    """``TotalDiff(arg, t)`` — the independent var as a plain reference."""
    return Expression(TOTAL_DERIVATIVE, (
        VariableReference(arg_iri), VariableReference(_var("t"))))


def _einst(var_iris, eq_pairs):
    """An EntityInstantiation with local-bound vars and bare equations."""
    return EntityInstantiation(
        entity_type=_et("lumped_capacity"),
        variables=[VarBinding(v, "state", "local", "inst")
                   for v in var_iris],
        equations=[EqBinding(q, lhs) for q, lhs in eq_pairs])


def test_ic_targets_totaldiff_bare_var():
    assert ic_targets(_tdiff(_var("m")), _var("bal_lhs")) == [
        (_var("m"), "ic")]


def test_ic_targets_totaldiff_expression_falls_back_to_lhs():
    inner = Expression(ADD, (VariableReference(_var("m")),
                             VariableReference(_var("u"))))
    rhs = Expression(TOTAL_DERIVATIVE,
                     (inner, VariableReference(_var("t"))))
    assert ic_targets(rhs, _var("bal_lhs")) == [(_var("bal_lhs"), "ic")]


def test_ic_targets_integral_binds_lhs():
    rhs = Expression(DEFINITE_INTEGRAL, (
        VariableReference(_var("j")), VariableReference(f"{BASE}#V_11"),
        VariableReference(f"{BASE}#V_21"), VariableReference(f"{BASE}#V_11")))
    assert ic_targets(rhs, _var("m")) == [(_var("m"), "ic")]


def test_ic_targets_caloric_integral_binds_nothing():
    """A definite integral over a thermodynamic coordinate — the
    caloric ``∫Cp dT`` — is direction-neutral content, not the
    integrator slot: it accumulates over T, not time, so it induces
    no initial condition.  Regression for the noted defect: any
    definite integral used to bind an IC regardless of coordinate."""
    temp = f"{BASE}#V_9"
    rhs = Expression(DEFINITE_INTEGRAL, (
        VariableReference(_var("cp")), VariableReference(temp),
        VariableReference(_var("tref")), VariableReference(temp)))
    assert ic_targets(rhs, _var("h")) == []


def test_ic_targets_horizon_integral_binds_nothing():
    """A horizon-form time integral (``[to, te]``, the archival
    quadrature shape) is not the running integrator slot either — only
    the bare running form ``[to, t]`` accumulates on an integrator
    state and binds an IC."""
    rhs = Expression(DEFINITE_INTEGRAL, (
        VariableReference(_var("j")), VariableReference(f"{BASE}#V_11"),
        VariableReference(f"{BASE}#V_21"), VariableReference(f"{BASE}#V_22")))
    assert ic_targets(rhs, _var("m")) == []


def test_ic_targets_root_is_a_guess():
    rhs = Expression(SOLVE_ROOT, (VariableReference(_var("f")),))
    assert ic_targets(rhs, _var("x")) == [(_var("x"), "guess")]


def test_ic_targets_plain_rhs_empty():
    rhs = Expression(ADD, (VariableReference(_var("a")),
                           VariableReference(_var("b"))))
    assert ic_targets(rhs, _var("x")) == []


def test_ic_needs_coverage_states():
    rep = Instantiation(entity_types=[_einst(
        [_var("m"), _var("p")], [(_eq("bal"), _var("m"))])])
    canonicals = {_eq("bal"): _tdiff(_var("m"))}

    needs = _ic_needs(rep, canonicals, set(), lambda v, occ: False)
    assert [(n.var, n.kind, n.status, n.supplied_by) for n in needs] == [
        (_var("m"), "ic", "needed", None)]
    assert needs[0].instance == "inst"
    assert needs[0].entity_type == _et("lumped_capacity")

    # An initialise-class equation on the var supplies the need.
    needs = _ic_needs(rep, canonicals, {_var("m")}, lambda v, occ: False)
    assert (needs[0].status, needs[0].supplied_by) == (
        "supplied", "initialise")

    # Bound value cells supply it too.
    needs = _ic_needs(rep, canonicals, set(), lambda v, occ: True)
    assert (needs[0].status, needs[0].supplied_by) == (
        "supplied", "cells")


def test_ic_needs_dedup_per_var_kind_type():
    # Two equations both differentiating m → one ic need per type.
    rep = Instantiation(entity_types=[_einst(
        [_var("m"), _var("x")],
        [(_eq("bal"), _var("m")), (_eq("aux"), _var("x"))])])
    canonicals = {q: _tdiff(_var("m")) for q in (_eq("bal"), _eq("aux"))}
    needs = _ic_needs(rep, canonicals, set(), lambda v, occ: False)
    assert [(n.var, n.kind, n.equation) for n in needs] == [
        (_var("m"), "ic", _eq("bal"))]


def test_ic_needs_unbound_state_still_listed():
    rep = Instantiation(entity_types=[_einst(
        [_var("m")], [(_eq("bal"), _var("m"))])])
    canonicals = {_eq("bal"): _tdiff(_var("ghost"))}
    needs = _ic_needs(rep, canonicals, set(), lambda v, occ: False)
    assert (needs[0].var, needs[0].instance) == (_var("ghost"), "")


def test_model_endpoint_ic_needs(client):
    """The integrator slot's DefiniteIntegral surfaces the state's ic
    need in /model (corrected state semantics: the slot accumulates on
    the lhs state, so the IC binds there).  The literal-only-no-needs
    premise is unit-covered in the ``_ic_needs`` tests above."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    graph = str(store.ONTOLOGY_GRAPH_IRI)
    _seed_assignments(client, ids)
    g = store.ontology_graph

    # The slot in the seed induces the state's ic need immediately.
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    needs = r.json()["ic_needs"]
    assert [[n["var"], n["kind"], n["status"]] for n in needs] == [
        [ids["m"], "ic", "needed"]]
    assert needs[0]["entity_type"] == _et("lumped_capacity")

    # An initialise equation on the state supplies the IC.
    e_ic = URIRef(_eq("ic0"))
    g.add((e_ic, RDF.type, PROMO["Equation"]))
    g.add((e_ic, PROMO["internalID"], Literal("E_9")))
    g.add((e_ic, PROMO["equationClass"],
           URIRef(f"{graph}#eqclass_initialise")))
    g.add((URIRef(ids["m"]), PROMO["hasEquation"], e_ic))
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    needs = r.json()["ic_needs"]
    assert [[n["var"], n["status"], n["supplied_by"]] for n in needs] == [
        [ids["m"], "supplied", "initialise"]]

    # The initialise equation surfaces in the type's t0 layer and stays
    # out of the runtime sequence (it is not in the assignment).
    cap = [e for e in r.json()["entity_types"]
           if e["entity_type"] == _et("lumped_capacity")][0]
    assert [[q["equation"], q["lhs"]] for q in cap["initial_equations"]] == [
        [str(e_ic), ids["m"]]]
    assert all(q["equation"] != str(e_ic) for q in cap["equations"])


# ---------------------------------------------------------------------------
# Fix marking (ADR-008 layer 2 — promo:fix on ModelNode)
# ---------------------------------------------------------------------------

def _fixed_nodes(fix_map):
    """NODES with promo:fix marks: {node_key: [var_iris]}."""
    nodes = {}
    for key, n in NODES.items():
        nodes[key] = NodeInfo(n.iri, n.entity_type,
                              fixes=list(fix_map.get(key, [])))
    return nodes


def test_fix_binds_fixed_and_drops_equation():
    """p is defined by eq_prop on lumped_capacity; fixing it on BOTH
    capacity nodes binds 'fixed' and drops the defining equation."""
    nodes = _fixed_nodes({"c1": [_var("p")], "c2": [_var("p")]})
    rep = _build(nodes=nodes)
    cap = _entity(rep, _et("lumped_capacity"))
    p = _binding(cap, _var("p"))
    assert p.binding == "fixed"
    assert p.role == "fixed"
    # Fix wins: the defining equation is out of the entity's set.
    assert all(q.lhs != _var("p") for q in cap.equations)
    kinds = [pr.kind for pr in rep.problems]
    assert "fix-conflict" in kinds
    # No promo:value and (engine level) no cells → value missing.
    assert "fixed-unbound" in kinds
    assert "fix-partial" not in kinds


def test_fix_partial_marks_widen_to_type():
    """A fix on only one of the type's nodes still binds 'fixed' but
    is reported — per-node marks can't express partial bindings."""
    nodes = _fixed_nodes({"c1": [_var("p")]})
    rep = _build(nodes=nodes)
    cap = _entity(rep, _et("lumped_capacity"))
    assert _binding(cap, _var("p")).binding == "fixed"
    kinds = [pr.kind for pr in rep.problems]
    assert "fix-partial" in kinds
    assert "fix-conflict" in kinds


def test_fix_with_value_is_quiet():
    """A fixed var carrying promo:value binds 'fixed' with no
    fixed-unbound problem (it inlines like a constant downstream)."""
    nodes = _fixed_nodes({"c1": [_var("p")], "c2": [_var("p")]})
    variables = dict(VARIABLES)
    p = variables[_var("p")]
    variables[_var("p")] = VarInfo(
        p.iri, p.label, p.internal_id,
        index_structures=p.index_structures, tokens=p.tokens,
        value="101325", var_class=p.var_class,
        port_variable=p.port_variable)
    rep = _build(nodes=nodes, variables=variables)
    cap = _entity(rep, _et("lumped_capacity"))
    binding = _binding(cap, _var("p"))
    assert binding.binding == "fixed"
    kinds = [pr.kind for pr in rep.problems]
    assert "fixed-unbound" not in kinds


def test_fix_unmarked_input_var():
    """Fixing an input-class var gives it a source — no unmarked-input
    problem even though it is neither port nor instantiated."""
    # p_in on the transport is an external input of eq_flow; marking
    # it fixed on t1 resolves the input without a port.
    nodes = _fixed_nodes({"t1": [_var("p_in")]})
    rep = _build(nodes=nodes)
    tr = _entity(rep, _et("diffusion_transport"))
    assert _binding(tr, _var("p_in")).binding == "fixed"
    assert not any(pr.kind == "unmarked-input"
                   for pr in rep.problems)


def test_code_plan_round_trip():
    """A persisted CodePlan (asdict → JSON → code_plan_from_dict)
    rebuilds an equal plan — the promo:Instantiation replay path."""
    cp = _plan(_build())
    raw = json.loads(json.dumps(asdict(cp)))
    rt = code_plan_from_dict(raw)
    assert rt == cp


def test_prescribed_balance_python_execution():
    cp = CodePlan(
        params=[ParamSlot(var=_var("m"), instance="V_1@et", name="V_1", kind="parameter"),
                ParamSlot(var=_var("J"), instance="V_3@et", name="V_3", kind="parameter")],
        levels=[[PlanBlock(entity_type="et", equation="law", lhs=_var("p"),
                           lhs_instance="V_2@et", lhs_name="V_2", rhs="V_1")]],
        constraints=[PlanBlock(entity_type="et", equation="balance", lhs=_var("J"),
                               lhs_instance="V_3@et", lhs_name="V_3", rhs="V_2")])
    module = {}
    exec(emit_python(cp, _emit_space()), module)
    assert module["derivative"](0, [], {"V_1": [4.0], "V_3": [4.0]}).size == 0
    with pytest.raises(ValueError, match="balance solve failed"):
        module["derivative"](0, [], {"V_1": [4.0], "V_3": [0.0]})
    restored = code_plan_from_dict(asdict(cp))
    assert restored.constraints == cp.constraints


def test_invariant_gathers_hoist_out_of_residuals():
    """§31 shared-variable coupling: a port gather whose peer is bound
    outside the solve (parameter/state-unpack) is emitted once at
    function level — the iterated residual body carries only gathers
    whose peers are solved unknowns."""
    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et",
                          entity_type="et", name="V_1", size=1)],
        params=[ParamSlot(var=_var("k"), instance="V_5@et",
                          name="V_5", kind="parameter")],
        gathers=[
            Gather(var=_var("p_conv"), instance="V_9@et",
                   peer_instance="V_5@et", name="V_9",
                   peer_name="V_5", map=[0], scalar=True),
            Gather(var=_var("fmc"), instance="V_10@et",
                   peer_instance="V_3@et", name="V_10",
                   peer_name="V_3", map=[0], scalar=True)],
        levels=[[PlanBlock(entity_type="et", equation="law",
                           lhs=_var("J"), lhs_instance="V_3@et",
                           lhs_name="V_3", rhs="V_5")]],
        constraints=[PlanBlock(entity_type="et", equation="balance",
                               lhs=_var("m"), lhs_instance="V_1@et",
                               lhs_name="V_1", rhs="V_3")])
    src = emit_python(cp, _emit_space())
    bal = src.index("def _balance(u):")
    init = src.index("def initial")
    t0 = src.index("def _t0(u):")
    assert src.index("V_9 = V_5.flat[0]") < bal           # hoisted
    assert bal < src.index("V_10 = V_3.flat[0]")          # stays inside
    assert init < src.index("V_9 = V_5.flat[0]", init) < t0
    assert t0 < src.index("V_10 = V_3.flat[0]", init)

    src = emit_julia(cp, _emit_space())
    assert src.index("V_9 = V_5[1]") < src.index("function _balance(u)")
    assert (src.index("function _balance(u)")
            < src.index("V_10 = V_3[1]"))


def test_diagonal_port_gather_scatters_by_slot():
    """Multi-occurrence {N, A} port bound: a contact is a (node,
    contact-arc) pair — diagonal in the bound product, so positional
    concat lands peer values on slots the incidence masks and leaves
    real contact slots zero.  ``Gather.scatter`` carries the target
    slot of each peer value; emit must place them there (charge_03
    regression: fe@dl_metal bound {A_el, N} gathered [6, 29] →
    slots [1, 2] of the 2×2 product)."""
    bound = {_idx("idx_arc"): ["a3", "a4"],
             _idx("idx_node"): ["n1", "n2"]}
    g = Gather(var=_var("fe"), instance="V_10@et",
               peer_instance="V_3@et", name="V_10",
               peer_name="V_3", map=[6, 29], scatter=[1, 2],
               indices=bound)
    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et",
                          entity_type="et", name="V_1", size=1)],
        gathers=[g],
        constraints=[PlanBlock(entity_type="et", equation="balance",
                               lhs=_var("m"), lhs_instance="V_1@et",
                               lhs_name="V_1", rhs="V_3")])

    src = emit_python(cp, _emit_space())
    assert ("np.bincount([1, 2], weights=np.concatenate("
            "[np.ravel(V_3.flat[6]), np.ravel(V_3.flat[29])]),"
            " minlength=4).reshape((2, 2))") in src
    assert "np.pad" not in src

    src = emit_julia(cp, _emit_space())
    # C-order slots [1,2] on (2,2) = coords (0,1),(1,0) →
    # column-major linear indices 3, 2.
    assert "sparsevec([3, 2]" in src
    assert "reshape(Vector(sparsevec" in src

    src = emit_matlab(cp, _emit_space())
    assert "sparse([3 2]" in src

    # contiguous contacts still take the positional path
    g2 = Gather(var=_var("fe"), instance="V_10@et",
                peer_instance="V_3@et", name="V_10",
                peer_name="V_3", map=[6, 29], scatter=[0, 1],
                indices=bound)
    cp2 = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et",
                          entity_type="et", name="V_1", size=1)],
        gathers=[g2],
        constraints=[PlanBlock(entity_type="et", equation="balance",
                               lhs=_var("m"), lhs_instance="V_1@et",
                               lhs_name="V_1", rhs="V_3")])
    src = emit_python(cp2, _emit_space())
    assert "bincount" not in src


def test_structural_overdetermination_flags_competing_constraints():
    """Two equations defining the same variable's slots: the emitted
    residual×unknown matching can't give each row a distinct unknown —
    the surplus rows surface as ``overdetermined-equation``."""
    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et",
                          entity_type="et", name="V_1", size=1)],
        levels=[[
            PlanBlock(entity_type="et", equation="eq_a",
                      lhs=_var("x"), lhs_instance="V_2@et",
                      lhs_name="V_2", rhs="V_1"),
            PlanBlock(entity_type="et", equation="eq_b",
                      lhs=_var("x"), lhs_instance="V_2@et",
                      lhs_name="V_2", rhs="V_1")]])
    kinds = [p.kind for p in structural_diagnostics(cp)]
    assert "overdetermined-equation" in kinds
    # a well-posed plan reports no structural problems
    assert structural_diagnostics(_plan(_build())) == []


def test_gather_waits_for_its_own_peer():
    """Two instances of the same var IRI: an early level consuming
    instance A must not drag instance B's gather before its peer is
    produced (charge_03 regression — the level-0 consumption of the
    zero-contact fe@lumped_electrolyte instance emitted fe@dl_metal's
    gather ahead of fe@conduction_transport → UnboundLocalError)."""
    fe = _var("fe")
    g_zero = Gather(var=fe, instance="V_z@et_z",
                    peer_instance="V_z_src@et_z", name="V_z",
                    peer_name="V_z_src", map=[], scalar=True)
    g_late = Gather(var=fe, instance="V_port@et_cons",
                    peer_instance="V_p@et_prod", name="V_port",
                    peer_name="V_p", map=[0], scalar=True)
    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et_cons",
                          entity_type="et_cons", name="V_1", size=1)],
        gathers=[g_zero, g_late],
        names={"": {"et_z": {fe: "V_z"},
                    "et_cons": {fe: "V_port"},
                    "et_prod": {_var("p"): "V_p"}}},
        levels=[
            [PlanBlock(entity_type="et_z", equation="ez",
                       lhs=_var("z2"), lhs_instance="V_z2@et_z",
                       lhs_name="V_z2", inputs=[fe], rhs="V_1")],
            [PlanBlock(entity_type="et_prod", equation="ep",
                       lhs=_var("p"), lhs_instance="V_p@et_prod",
                       lhs_name="V_p", rhs="V_1")],
            [PlanBlock(entity_type="et_cons", equation="ec",
                       lhs=_var("c"), lhs_instance="V_c@et_cons",
                       lhs_name="V_c", inputs=[fe], rhs="V_1")]])
    src = emit_python(cp, _emit_space())
    # the zero-contact gather still emits at level 0 (nothing to
    # read); the peer-fed gather waits for V_p's producing level.
    assert src.index("V_z =") < src.index("V_p =")
    assert src.index("V_p =") < src.index("V_port =")


@contextmanager
def _octave_scratch(tmp_path):
    """A cwd Octave can actually read: snap builds can't see
    ``/tmp/pytest-*`` (``load_path: .: Permission denied``), so run in
    a non-hidden dir under $HOME — snap's ``home`` plug allows that.
    Non-snap Octave just uses ``tmp_path``."""
    if "/snap/" in shutil.which("octave"):
        d = Path(tempfile.mkdtemp(prefix="promo-octave-",
                                  dir=str(Path.home())))
        try:
            yield d
        finally:
            shutil.rmtree(d, ignore_errors=True)
    else:
        yield tmp_path


def test_prescribed_balance_octave_execution(tmp_path):
    if not shutil.which("octave"):
        pytest.skip("Octave is not installed")
    cp = CodePlan(
        params=[ParamSlot(var=_var("m"), instance="V_1@et", name="V_1", kind="parameter"),
                ParamSlot(var=_var("J"), instance="V_3@et", name="V_3", kind="parameter")],
        levels=[[PlanBlock(entity_type="et", equation="law", lhs=_var("p"),
                           lhs_instance="V_2@et", lhs_name="V_2", rhs="V_1")]],
        constraints=[PlanBlock(entity_type="et", equation="balance", lhs=_var("J"),
                               lhs_instance="V_3@et", lhs_name="V_3", rhs="V_2")])
    runtime = Path(__file__).resolve().parents[2] / "runtime" / "matlab"
    expression = (f"addpath('{runtime}'); model=derivative(); "
                  "par=struct('V_1',4,'V_3',4); result=model.derivative(0,[],par); "
                  "assert(isempty(result)); par.V_3=0; failed=false; "
                  "try model.derivative(0,[],par); catch failed=true; end; assert(failed);")
    with _octave_scratch(tmp_path) as cwd:
        (cwd / "derivative.m").write_text(emit_matlab(cp, _emit_space()))
        result = subprocess.run(["octave", "--no-gui", "--quiet", "--eval", expression],
                                cwd=cwd, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_prescribed_balance_initial_and_simulation(tmp_path):
    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et", entity_type="et",
                          name="V_1", size=1)],
        params=[ParamSlot(var=_var("k"), instance="V_5@et", name="V_5", kind="parameter"),
                ParamSlot(var=_var("J"), instance="V_3@et", name="V_3", kind="parameter")],
        levels=[[PlanBlock(entity_type="et", equation="law", lhs=_var("p"),
                           lhs_instance="V_2@et", lhs_name="V_2", rhs="V_5")],
                [PlanBlock(entity_type="et", equation="mass", lhs=_var("m"),
                           lhs_instance="V_1@et", lhs_name="V_1", rhs="V_2")]],
        constraints=[PlanBlock(entity_type="et", equation="balance", lhs=_var("J"),
                               lhs_instance="V_3@et", lhs_name="V_3", rhs="V_2 - V_2")])
    module = {}
    exec(emit_python(cp, _emit_space()), module)
    par = {"V_5": [4.0], "V_3": [0.0], "ic0_V_1": [2.0]}
    y0 = module["initial"](par)
    assert y0 == pytest.approx([2.0])
    solution = solve_ivp(lambda t, y: module["derivative"](t, y, par), (0, 3), y0)
    assert solution.success
    assert solution.y[0, -1] == pytest.approx(14.0)
    if not shutil.which("octave"):
        return
    runtime = Path(__file__).resolve().parents[2] / "runtime" / "matlab"
    expression = (f"addpath('{runtime}'); model=derivative(); "
                  "par=struct('V_5',4,'V_3',0,'ic0_V_1',2); y0=model.initial(par,false); "
                  "assert(abs(y0-2)<1e-8); "
                  "[t,y]=ode45(@(t,y) model.derivative(t,y,par),[0,3],y0); "
                  "assert(abs(y(end)-14)<1e-6);")
    with _octave_scratch(tmp_path) as cwd:
        (cwd / "derivative.m").write_text(emit_matlab(cp, _emit_space()))
        result = subprocess.run(["octave", "--no-gui", "--quiet", "--eval", expression],
                                cwd=cwd, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_model_endpoint_surfaces_stale_value_references(client):
    """R-DATA-11 regression: the /model report surfaces the mandatory
    advisory staleness diagnostic — a value cell resolved from a
    superseded data-artefact version flags stale-value-reference;
    current-resolution cells stay silent."""
    store = graph_store.get_store()
    ids = _seed_endpoint_model(store)
    _seed_assignments(client, ids)
    graph = str(store.ONTOLOGY_GRAPH_IRI)

    # Curate a data artefact: v1 published, a value inside.
    data = "https://example.org/data/zno"
    store.create_artefact_graph(
        data, "Data", uses=[graph])
    gd = store.dataset.get_context(URIRef(data))
    src_var = URIRef(f"{data}#molarMass")
    store.set_value_cells(gd, src_var, {"": 81.39})
    store.freeze_version("v1", data)
    frozen = store.dataset.get_context(URIRef(f"{data}/v1"))
    frozen_cell = next(frozen.objects(src_var, PROMO["valueCell"]))

    # Resolve into a model-side cell, then supersede the version.
    gm = store.dataset.get_context(URIRef(graph))
    model_var = URIRef(f"{graph}#M_ZnO")
    store.resolve_value_cell(gm, model_var, "", frozen, frozen_cell)
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    kinds = [p["kind"] for p in r.json()["problems"]]
    assert "stale-value-reference" not in kinds

    store.set_value_cells(gd, src_var, {"": 81.40})
    store.freeze_version("v2", data)
    r = client.get("/api/instantiate/model",
                   params={"graph": graph, "vars": graph})
    assert r.status_code == 200, r.text
    rows = [p for p in r.json()["problems"]
            if p["kind"] == "stale-value-reference"]
    assert len(rows) == 1
    assert "v1" in rows[0]["message"]
    assert "v2" in rows[0]["message"]
    # Advisory only — the model still instantiates; other problems
    # are unaffected and the snapshot is untouched.
    assert gm.value(
        next(gm.objects(model_var, PROMO["valueCell"])),
        PROMO["value"]).toPython() == 81.39


def test_unresolved_index_reported_as_problem():
    """The builder contract: unresolved indices are reported as
    problems, never silently dropped — a species-indexed var without
    a covering distribution stays symbolic (None) AND surfaces."""
    variables = dict(VARIABLES)
    variables[_var("c")] = VarInfo(
        _var("c"), "concentration", "V_7",
        index_structures=[_idx("idx_node"), _idx("idx_species")],
        tokens=[_tok("mass")])
    equations = dict(EQUATIONS)
    equations[_eq("prop")] = EqInfo(_eq("prop"), _var("p"),
                                    [_var("m"), _var("c")], "E_2")
    rep = _build(variables=variables, equations=equations)
    hits = [p for p in rep.problems if p.kind == "unresolved-index"]
    assert len(hits) == 1
    assert "idx_species" in hits[0].message
    assert hits[0].var == _var("c")
    # a covered distribution reports nothing
    from backend.instantiate.distribute import SpeciesDistribution
    dist = SpeciesDistribution(
        nodes={"c1": {"A"}, "c2": {"A"}, "t1": set()}, arcs={})
    rep2 = _build(variables=variables, equations=equations,
                  species=dist, species_index=_idx("idx_species"))
    assert not [p for p in rep2.problems if p.kind == "unresolved-index"]


def test_structural_diagnostics_tolerate_unresolved_indices():
    """Regression: ``len(None)`` in ``structure._size`` 500ed the live
    test_01 /model and /code endpoints.  Unresolved (None) index sets
    degrade to size-1 slots so the bipartite report completes and the
    upstream ``unresolved-index`` problem stays visible."""
    cp = CodePlan(
        states=[StateSlot(var=_var("m"), instance="V_1@et",
                          entity_type="et", name="V_1", size=1)],
        levels=[[
            PlanBlock(entity_type="et", equation="eq_a",
                      lhs=_var("x"), lhs_instance="V_2@et",
                      lhs_name="V_2", rhs="V_1",
                      lhs_indices={_idx("idx_node"): ["c1"],
                                   _idx("idx_species"): None})]])
    problems = structural_diagnostics(cp)   # must not raise
    assert all(p.kind in ("overdetermined-equation",
                          "underdetermined-variable") for p in problems)
