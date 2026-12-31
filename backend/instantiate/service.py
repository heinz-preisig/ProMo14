"""Instantiation service — resolves a model artefact's topology.

``GET /arc-indices?graph=`` runs the §16 membership resolution over the
model graph's ``ModelNode``/``ModelArc`` resources: each token-flow arc
is assigned to every arc sub-index whose ``selector`` entity type
matches an incident node's type or one of its ``promo:parent``
ancestors.  Entity types and indices are read across the artefact's
resolution scope (itself + ``usesOntology`` pins).

``GET /incidence?graph=`` builds the §15 signed incidence matrices
``F[N,A]`` — the base matrix over all token-flow arcs plus one per
declared arc sub-index — from membership + reference directions.

``GET /model?graph=&vars=`` assembles the §19 instantiation report:
per entity type, the behaviour assignment's equation sequence with
every variable bound — local (index structures → model element sets),
parameter, constant, port (resolved per contact across arcs), or
incidence (``[N,A]``-indexed vars → the numeric ``F`` matrices).
``vars`` selects the var/expr artefact (default: dataset-wide scope
and the default assignment graph).

``GET /code?graph=&vars=&target=`` renders the derivative function;
``POST /initial?graph=&vars=`` runs the same plan's t=0 solve
in-service — the emitted python module is exec'd and its ``initial``
called with the caller's ``par`` dict (``steady_state`` releases the
state pins and solves ``der = 0``).
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field
from rdflib import RDF, RDFS, Literal, URIRef

from backend.behaviour.service import (
    _assignment_graph_iri,
    _read_assignment,
)
from backend.core.capabilities import (
    entity_capabilities, graph_violations, mechanism_drives,
)
from backend.core.config import get_data_dir
from backend.core.graph_store import PROMO, get_store
from backend.core.iri import (assignments_graph_iri, canonical_graph_iri,
                              occurrence_prefix)
from backend.core.deps import editable_param, graph_param, resolve_graph
from backend.ontology.rdf_context import scoped_context
from backend.species.keys import (
    MixtureKeyError,
    allocation_mixture_key,
    component_identity_key,
)
from backend.species.service import (
    AllocationDoc,
    ComponentDoc,
    SpeciesDocument,
)

from backend.equation.canonical import (Argument, ic_targets,
                                        is_time_integral)
from backend.equation.canonical_rdf import read_rhs_expression
from backend.equation.compile_space import CompileSpace
from backend.equation.errors import VarError
from backend.equation.parser import ParseError

from . import router
from .builder import (
    AssignmentInfo,
    EqInfo,
    IndexInfo,
    Problem,
    VarInfo,
    _frag,
    is_initialise_class,
)
from .builder import build as build_model
from .match import (
    SourceRecord,
    SpeciesContext,
    TargetVariable,
    match_variable,
)
from .emit_common import emit_data, inst_name
from .emit_julia import (emit_julia, julia_project, julia_run_script,
                         julia_shell_script)
from .emit_matlab import emit_matlab, matlab_run_script
from .emit_python import (emit_python, python_run_script,
                          python_shell_script)
from .fbuilder import build
from .distribute import (
    Reaction,
    SpeciesArc,
    SpeciesArtefact,
    SpeciesDistribution,
    SpeciesNode,
    distribute,
)
from .plan import CodePlan, plan, code_plan_from_dict, sub_plan_slice
from .structure import structural_diagnostics
from .scheduler import schedule
from .resolver import (
    ArcInfo,
    NodeInfo,
    SubIndexInfo,
    arc_carrier,
    by_sub_index,
    resolve,
)


class ArcMembershipOut(BaseModel):
    arc: str
    carrier: Optional[str] = None
    sub_indices: List[str] = Field(default_factory=list)
    touches: List[str] = Field(default_factory=list)
    reference_from: Optional[str] = None
    reference_to: Optional[str] = None


class ArcIndexReport(BaseModel):
    arcs: List[ArcMembershipOut] = Field(default_factory=list)
    by_sub_index: Dict[str, List[str]] = Field(default_factory=dict)
    labels: Dict[str, str] = Field(default_factory=dict)


class IncidenceOut(BaseModel):
    """One ``F[N,A]`` matrix — sparse COO ``(row, col, ±1)`` entries."""

    index: str = ""
    short_name: str = ""
    nodes: List[str] = Field(default_factory=list)
    arcs: List[str] = Field(default_factory=list)
    entries: List[List[int]] = Field(default_factory=list)


class IncidenceReportOut(BaseModel):
    base: IncidenceOut
    sub_indices: List[IncidenceOut] = Field(default_factory=list)
    skipped: List[str] = Field(default_factory=list)
    labels: Dict[str, str] = Field(default_factory=dict)


class VarBindingOut(BaseModel):
    """One variable's binding within an entity-type instantiation."""

    var: str
    role: str                            # state|defined|port|parameter|input
    binding: str                         # local|port|parameter|constant|incidence
    instance: str
    indices: Dict[str, Optional[List[str]]] = Field(default_factory=dict)
    matrix: Optional[str] = None         # incidence: arc index IRI
    value: Optional[str] = None          # constant: pre-bound value
    values: Dict[str, Any] = Field(default_factory=dict)
    # parameter: supplied value cells, keyed by |-joined element IRIs


class EqBindingOut(BaseModel):
    equation: str
    lhs: str
    inputs: List[str] = Field(default_factory=list)
    constraint: bool = False


class EntityInstantiationOut(BaseModel):
    entity_type: str
    nodes: List[str] = Field(default_factory=list)
    #: §22 owning occurrence path — `""` = the host's own content.
    #: The same entity type may appear several times, once per
    #: occurrence (Option A: the use site is the unit of
    #: instantiation).
    occurrence: str = ""
    has_assignment: bool = False
    closed: bool = False
    state_variables: List[str] = Field(default_factory=list)
    #: §21 output sinks from the behaviour assignment.
    outputs: List[str] = Field(default_factory=list)
    variables: List[VarBindingOut] = Field(default_factory=list)
    equations: List[EqBindingOut] = Field(default_factory=list)
    # ``initialise``-class equations on this type's bound variables —
    # the t=0 layer.  Never in ``equations`` (the runtime sequence is
    # assignment-driven); gathered here by class so clients can assemble
    # the initial system.
    initial_equations: List[EqBindingOut] = Field(default_factory=list)


class PortBindingOut(BaseModel):
    node: str
    var: str
    status: str                          # bound|unbound|ambiguous
    arc: Optional[str] = None
    peer_node: Optional[str] = None
    peer_var: Optional[str] = None
    element: Optional[str] = None
    candidates: List[List[str]] = Field(default_factory=list)


class ProblemOut(BaseModel):
    kind: str
    message: str
    node: Optional[str] = None
    entity_type: Optional[str] = None
    var: Optional[str] = None    # variable context (e.g. fill problems)
    doc: Optional[str] = None    # catalogue anchor: /docs/<file>#<kind>


# Every Problem.kind is documented under an identical `### <kind>`
# heading in docs/problem-catalogue.md — the anchor is the kind itself.
_PROBLEM_DOC = "/docs/problem-catalogue.md#"


def _problem_out(p: "Problem") -> ProblemOut:
    return ProblemOut(
        kind=p.kind, message=p.message,
        node=p.node, entity_type=p.entity_type,
        var=p.var,
        doc=_PROBLEM_DOC + p.kind)


class SchedBlockOut(BaseModel):
    """One equation block in the evaluation plan."""

    entity_type: str
    equation: str
    lhs: str
    loop: int = -1                       # algebraic-loop id, or -1
    occurrence: str = ""                 # §22 owning occurrence path


class ScheduleOut(BaseModel):
    """Evaluation order: levels of independent blocks + SCC loops."""

    levels: List[List[SchedBlockOut]] = Field(default_factory=list)
    loops: List[List[List[str]]] = Field(default_factory=list)


class CodeOut(BaseModel):
    """Generated source for one target."""

    ok: bool
    target: str
    source: str = ""
    error: Optional[str] = None
    problems: List[str] = Field(default_factory=list)


class ExportOut(BaseModel):
    """Project-dir export result (``POST /code/export``): the bundle
    file set written under ``<PROMO_DATA_DIR>/generated/``."""

    ok: bool
    target: str = "matlab"
    dir: str = ""
    files: List[str] = Field(default_factory=list)
    error: Optional[str] = None
    problems: List[str] = Field(default_factory=list)


class InitialIn(BaseModel):
    """POST body for the server-side t=0 solve (``/initial``).

    ``par`` supplies the emitted module's parameter dict — keys are
    the emitted names (``V_5`` for a parameter slot, ``ic0_V_1`` for
    a ``par``-pinned IC); values are scalars or flat index-ordered
    lists.  ``steady_state`` releases the state pins and solves
    ``der = 0`` for the states instead."""

    par: Dict[str, Any] = Field(default_factory=dict)
    steady_state: bool = False


class InitialOut(BaseModel):
    """The t=0 solve result: the flat ``y0`` plus per-state slices
    (emitted name, var/entity-type IRIs, flat values).  ``par_needed``
    lists the keys the emitted module reads — non-cell parameters and
    ``ic0_<name>`` for par-pinned states (unused under
    ``steady_state``)."""

    ok: bool
    y0: List[float] = Field(default_factory=list)
    states: List[Dict[str, Any]] = Field(default_factory=list)
    par_needed: List[str] = Field(default_factory=list)
    steady_state: bool = False
    error: Optional[str] = None
    problems: List[str] = Field(default_factory=list)


class ValueCellsIn(BaseModel):
    """PUT body: one variable's value-cell table (§20 ν channel).

    ``values`` maps a coordinate key — ``|``-joined index-element IRIs
    in the variable's ``indexStructure`` order — to a scalar.  The
    report's ``indices`` on each parameter binding lists the element
    sets the key is drawn from."""

    variable: str
    values: Dict[str, Any] = Field(default_factory=dict)


class ValueCellMeta(BaseModel):
    """One cell's value plus its R-DATA-11 stamps when resolution-
    adopted — ``None`` reference/version mean direct local
    curation."""
    cell: Optional[str] = None
    value: Any
    reference: Optional[str] = None
    resolvedVersion: Optional[str] = None


class ValueCellsOut(BaseModel):
    variable: str
    values: Dict[str, Any] = Field(default_factory=dict)
    # Reference-aware per-key detail (additive): the resolve UI's
    # provenance display and staleness surface.  Cell coordinates
    # only — fill patterns carry no references.
    cells: Dict[str, ValueCellMeta] = Field(default_factory=dict)


class ResolveEntry(BaseModel):
    """One cell adoption: the curated value at ``sourceCell`` (in the
    data artefact) becomes the instantiation-side value of ``variable``
    at coordinate ``key`` — reference + snapshot (R-DATA-11)."""

    variable: str
    key: str = ""
    sourceCell: str


class ResolveValuesIn(BaseModel):
    """POST body for the resolve gesture: a batch of cell adoptions
    from one data artefact.  Atomic — every entry validates before any
    write lands."""

    sourceGraph: str
    resolutions: List[ResolveEntry]


class ResolvedCellOut(BaseModel):
    variable: str
    key: str
    cell: str
    value: Any
    valueReference: str
    resolvedVersion: str


class ResolveValuesOut(BaseModel):
    resolved: List[ResolvedCellOut]


class StaleValueOut(BaseModel):
    """One stale instantiation-side cell (R-DATA-11 advisory row).
    ``key`` is the cell's coordinate key — re-resolution names cells
    by ``(variable, key)``."""

    cell: str
    variable: str
    key: str = ""
    reference: str
    resolved: str
    current: str


class CandidateProposalOut(BaseModel):
    """One record proposing to fill one cell — evidence transparent,
    never weighted (ruled shape 2026-12-10: evidential ranking over
    hard structural filters, explicit adoption).  ``obvious`` marks
    the auto-fill tier's unique survivor."""

    record: str
    line: str
    sourceGraph: str
    version: str = ""
    frozen: bool = False
    sourceCell: str
    value: Any = None
    label: str = ""
    species: str                      # exact | unverified | na
    dimension: str                    # compatible | unverified
    hint: bool = False
    obvious: bool = False


class CandidateCellOut(BaseModel):
    key: str
    kind: str                         # scalar | species | indexed | multi
    proposals: List[CandidateProposalOut] = Field(default_factory=list)


class CandidateVariableOut(BaseModel):
    variable: str
    entityType: str
    cells: List[CandidateCellOut] = Field(default_factory=list)


class AutofillOut(BaseModel):
    """The fill-obvious gesture's audit trail: what was adopted,
    what was left because a cell already carries a value, and any
    per-(variable, source) batch failures.  Never silent — the rows
    are the user's review of what the gesture did."""

    adopted: List[ResolvedCellOut] = Field(default_factory=list)
    skippedFilled: int = 0
    failures: List[str] = Field(default_factory=list)


class IcNeedOut(BaseModel):
    """One t=0 requirement of the instantiated equation set.

    ``kind`` is ``ic`` (initial condition — the inducing equation's RHS
    differentiates or accumulates on a state) or ``guess`` (initial
    guess for an implicit ``SolveRoot`` solve).  ``status`` stays
    ``needed`` until ``supplied_by`` names a coverage source: an
    ``initialise``-class equation on the same variable or bound value
    cells on the model artefact.
    """

    var: str
    entity_type: str
    kind: str                            # ic | guess
    equation: str                        # inducing equation IRI
    instance: str = ""                   # matches VarBindingOut.instance
    supplied_by: Optional[str] = None    # initialise | cells
    status: str = "needed"               # needed | supplied


class BoundaryPortOut(BaseModel):
    """§33 standalone boundary port: one open arc declared on the
    artefact's root composite and how the instantiation closed it.

    ``phantom-closed`` — the imagined peer materialized as an
    instantiation-scoped node (overlay only, the artefact is never
    written); ``bound`` — the arc's far endpoint already resolved to
    a real node; ``unclosed`` — no declared peer (an informational
    boundary state, not an error)."""

    arc: str
    anchor: str                            # surviving inside endpoint
    peer_entity_type: Optional[str] = None
    status: str                            # phantom-closed|bound|unclosed
    peer_node: Optional[str] = None        # materialized phantom IRI


class InstantiationReportOut(BaseModel):
    """The assembled model equation-set report (§19)."""

    model: str
    vars_graph: Optional[str] = None
    indices: Dict[str, List[str]] = Field(default_factory=dict)
    #: §41 X↔C — node IRI → declared ``promo:alignedComponent``;
    #: inspected by the modeller's placement UI and e_align tooling.
    node_alignments: Dict[str, str] = Field(default_factory=dict)
    entity_types: List[EntityInstantiationOut] = Field(default_factory=list)
    ports: List[PortBindingOut] = Field(default_factory=list)
    boundary: List[BoundaryPortOut] = Field(default_factory=list)
    incidence: IncidenceReportOut
    schedule: ScheduleOut = Field(default_factory=ScheduleOut)
    problems: List[ProblemOut] = Field(default_factory=list)
    ic_needs: List[IcNeedOut] = Field(default_factory=list)
    labels: Dict[str, str] = Field(default_factory=dict)


def _json_value(graph, s, pred, default):
    """One JSON-decoded literal value of ``pred`` on ``s``."""
    raw = graph.value(s, pred)
    if raw is None:
        return default
    try:
        return json.loads(str(raw))
    except (ValueError, TypeError):
        return default


def _phantom_overlay(model_graph,
                     nodes: Dict[str, NodeInfo],
                     arcs: Dict[str, ArcInfo],
                     assignments: List[AssignmentInfo],
                     variables: Dict[str, VarInfo],
                     equations: Dict[str, EqInfo],
                     labels: Dict[str, str]) -> List[BoundaryPortOut]:
    """§33 standalone boundary: phantom-close the artefact's declared
    open arcs — the root composite's interface.

    Severed arcs already carry their dangling endpoint in the
    artefact: the phantom materializes AT that IRI and the arc binds
    untouched.  Authored terminals (no ModelArc yet) mint both the
    peer node and the arc, mirroring ``reconnectOpenArc``'s isSource
    / refToExternal semantics.  The peer's boundary vars — its
    ``port_variable`` exports plus its consumed port demands — are
    auto-fixed so they surface as fill-in boundary conditions.
    Overlay only: nothing is written to the artefact graph."""
    boundary: List[BoundaryPortOut] = []
    model = next(model_graph.subjects(RDF.type, PROMO["Model"]), None)
    root = (model_graph.value(model, PROMO["rootComposite"])
            if model is not None else None)
    if root is None:
        return boundary
    for o in _json_value(model_graph, root, PROMO["openArcs"], []):
        anchor = o.get("externalIri") or ""
        pet = o.get("phantomEntityType")
        arc_iri = o.get("iri") or ""
        if not pet:
            boundary.append(BoundaryPortOut(
                arc=arc_iri, anchor=anchor, status="unclosed"))
            continue
        arc = arcs.get(arc_iri)
        if arc is not None:
            # Severed port: the phantom fills the dangling endpoint.
            if arc.source == anchor:
                dangling = arc.target
            elif arc.target == anchor:
                dangling = arc.source
            else:
                dangling = None
            if dangling is None or dangling in nodes:
                boundary.append(BoundaryPortOut(
                    arc=arc_iri, anchor=anchor,
                    peer_entity_type=pet, status="bound",
                    peer_node=dangling))
                continue
            peer = dangling
        else:
            # Authored port: mint the peer node and the arc itself.
            peer = f"{arc_iri}/peer"
            is_source = bool(o.get("isSource"))
            ref_to_ext = o.get("refToExternal")
            arcs[arc_iri] = ArcInfo(
                iri=arc_iri,
                source=peer if is_source else anchor,
                target=anchor if is_source else peer,
                carrier=arc_carrier(o.get("arcType") or None),
                reference_from=(peer if ref_to_ext else anchor)
                if ref_to_ext is not None else None,
                reference_to=(anchor if ref_to_ext else peer)
                if ref_to_ext is not None else None)
        # Boundary-condition provider: every port-relevant var of the
        # imagined peer — its exports (exportable LHS vars: flagged or
        # function:flow) and its consumed port demands — becomes fill-in.
        fixes: List[str] = []
        asg = next((a for a in assignments if a.entity_type == pet),
                   None)
        if asg is not None:
            fixes += [equations[e].lhs for e in asg.sequence
                      if e in equations
                      and variables.get(equations[e].lhs) is not None
                      and variables[equations[e].lhs].exportable]
            fixes += [p for p in asg.ports if p not in fixes]
        nodes[peer] = NodeInfo(iri=peer, entity_type=pet, fixes=fixes)
        labels[peer] = f"phantom {_frag(pet)}"
        boundary.append(BoundaryPortOut(
            arc=arc_iri, anchor=anchor, peer_entity_type=pet,
            status="phantom-closed", peer_node=peer))
    return boundary


def _collect(store, model_graph, _seen: Tuple[str, ...] = ()):
    """Adapt the model graph + its resolution scope into resolver input.

    §22 reference expansion: every ``promo:Composite`` carrying
    ``promo:refersTo`` merges the referenced artefact's topology into
    this scope — each inner IRI re-homed under the occurrence path
    ``{composite IRI}/{inner IRI}`` (the ``comp/inner@frag`` instance
    path; nested references nest the path naturally).  Boundary arcs
    (the composite's openArcs) keep the host's copy with the dangling
    endpoint re-pointed at the occurrence instance.  Returns
    ``(nodes, arcs, sub_indices, parents, temporal_types, labels,
    occurrences)`` — ``temporal_types`` maps entity-type IRI → its
    ``temporalType`` literal (the §31 event-dynamic discriminator);
    occurrences carry ``refersTo``/``overrides``/``cycle`` for the
    per-occurrence context merge."""
    nodes: Dict[str, NodeInfo] = {}
    arcs: Dict[str, ArcInfo] = {}
    labels: Dict[str, str] = {}
    occurrences: List[Dict[str, Any]] = []
    for s in model_graph.subjects(RDF.type, PROMO["ModelNode"]):
        et = model_graph.value(s, PROMO["entityType"])
        align = model_graph.value(s, PROMO["alignedComponent"])
        nodes[str(s)] = NodeInfo(
            iri=str(s), entity_type=str(et) if et else None,
            fixes=[str(f) for f in
                   model_graph.objects(s, PROMO["fix"])],
            alignment=str(align) if align is not None else None)
        lbl = model_graph.value(s, RDFS.label)
        if lbl is not None:
            labels[str(s)] = str(lbl)
    for s in model_graph.subjects(RDF.type, PROMO["ModelArc"]):
        src = model_graph.value(s, PROMO["source"])
        tgt = model_graph.value(s, PROMO["target"])
        at = model_graph.value(s, PROMO["arcType"])
        rf = model_graph.value(s, PROMO["referenceFrom"])
        rt = model_graph.value(s, PROMO["referenceTo"])
        arcs[str(s)] = ArcInfo(
            iri=str(s),
            source=str(src) if src else None,
            target=str(tgt) if tgt else None,
            carrier=arc_carrier(str(at) if at else None),
            reference_from=str(rf) if rf else None,
            reference_to=str(rt) if rt else None,
        )

    # Ontology side: entity-type parent chain + arc sub-index selectors,
    # read across the artefact's resolution scope.
    parents: Dict[str, str] = {}
    temporal_types: Dict[str, str] = {}
    sub_indices: Dict[str, SubIndexInfo] = {}
    scope = store.resolution_scope(model_graph.identifier)
    for graph_iri in scope:
        g = store.dataset.graph(graph_iri)
        for et in g.subjects(RDF.type, PROMO["EntityType"]):
            parent = g.value(et, PROMO["parent"])
            if parent is not None:
                parents.setdefault(str(et), str(parent))
            tt = g.value(et, PROMO["temporalType"])
            if tt is not None:
                temporal_types.setdefault(str(et), str(tt))
        for idx in g.subjects(RDF.type, PROMO["Index"]):
            base = g.value(idx, PROMO["subIndexOf"])
            sel = g.value(idx, PROMO["selector"])
            if base is None or sel is None:
                continue
            iri = str(idx)
            if iri in sub_indices:
                continue
            short_name = str(g.value(idx, PROMO["shortName"]) or "")
            sub_indices[iri] = SubIndexInfo(
                iri=iri,
                sub_index_of=str(base),
                selector=str(sel),
                short_name=short_name,
            )
            if short_name:
                labels[iri] = short_name

    # -- §22 expand referenced composites ---------------------------------
    seen = set(_seen) | {str(model_graph.identifier)}
    for s in model_graph.subjects(RDF.type, PROMO["Composite"]):
        ref = model_graph.value(s, PROMO["refersTo"])
        if ref is None:
            continue
        ref_iri = str(ref)
        prefix = occurrence_prefix(s)
        open_iris = {o.get("iri") for o in
                     _json_value(model_graph, s, PROMO["openArcs"], [])}
        occ = {
            "comp": str(s), "path": prefix, "refersTo": ref_iri,
            "overrides": _json_value(model_graph, s,
                                     PROMO["overrides"], {}),
            "arcs": open_iris,
            "cycle": ref_iri in seen,
        }
        occurrences.append(occ)
        if ref_iri in seen:
            continue
        sub_graph = store.dataset.graph(URIRef(ref_iri))
        (sub_nodes, sub_arcs, sub_idx, sub_par, sub_temp,
         sub_lbl, sub_occ) = _collect(store, sub_graph, tuple(seen))
        sub_indices.update(sub_idx)
        for k, v in sub_par.items():
            parents.setdefault(k, v)
        for k, v in sub_temp.items():
            temporal_types.setdefault(k, v)

        # boundary arcs: the host's copy keeps its IRI; the end that
        # names a submodel node re-points at the occurrence instance
        for ai in open_iris:
            a = arcs.get(ai)
            if a is None:
                continue
            if a.source in sub_nodes:
                a.source = prefix + a.source
            if a.target in sub_nodes:
                a.target = prefix + a.target
            if a.reference_from in sub_nodes:
                a.reference_from = prefix + a.reference_from
            if a.reference_to in sub_nodes:
                a.reference_to = prefix + a.reference_to

        # inner topology: re-home under the occurrence path; inner
        # copies of boundary arcs are dropped (the host's copy wins).
        # Arc IRIs qualify like node IRIs — two occurrences of one
        # submodel must not share an arc identity.
        for iri, n in sub_nodes.items():
            nodes[prefix + iri] = NodeInfo(
                iri=prefix + iri, entity_type=n.entity_type,
                fixes=n.fixes, alignment=n.alignment)
            if iri in sub_lbl:
                labels[prefix + iri] = sub_lbl[iri]
        for iri, a in sub_arcs.items():
            if iri in arcs:
                continue
            if a.source not in sub_nodes or a.target not in sub_nodes:
                continue
            arcs[prefix + iri] = ArcInfo(
                iri=prefix + iri,
                source=prefix + a.source,
                target=prefix + a.target,
                carrier=a.carrier,
                reference_from=prefix + a.reference_from
                if a.reference_from in sub_nodes else a.reference_from,
                reference_to=prefix + a.reference_to
                if a.reference_to in sub_nodes else a.reference_to,
            )

        # nested occurrences join the host registry with full paths
        for inner_occ in sub_occ:
            inner_occ["path"] = prefix + inner_occ["path"]
            occurrences.append(inner_occ)

    return (nodes, arcs, sub_indices, parents, temporal_types,
            labels, occurrences)


def _entity_capabilities(store, model_graph) -> Dict[str, Set[str]]:
    """entity-type IRI → capability fragments, resolved through
    ``promo:parent`` ancestry — delegates to the shared gesture rules."""
    return entity_capabilities(store, model_graph.identifier)


def _species_index_iri(store, model_graph) -> Optional[str]:
    """The species index — discriminated by its token: species
    enumerate chemical components, so the index carries
    ``token_component_mass`` (the seed's declared binding)."""
    for gi in store.resolution_scope(model_graph.identifier):
        g = store.dataset.graph(gi)
        for idx in g.subjects(RDF.type, PROMO["Index"]):
            if str(g.value(idx, PROMO["token"]) or "").endswith(
                    "#token_component_mass"):
                return str(idx)
    return None


def _reaction_index_iri(store, model_graph) -> Optional[str]:
    """The ``K`` index — ``indexClass "conversion"`` (reactions carry
    no token; the class is the discriminator)."""
    for gi in store.resolution_scope(model_graph.identifier):
        g = store.dataset.graph(gi)
        for idx in g.subjects(RDF.type, PROMO["Index"]):
            if str(g.value(idx, PROMO["indexClass"]) or "") \
                    == "conversion":
                return str(idx)
    return None


def _species_pin(model_graph) -> Optional[str]:
    """The model artefact's ``promo:usesSpecies`` pin (first), if any —
    the persistent form of the ``?species=`` param (§20)."""
    pin = model_graph.value(model_graph.identifier, PROMO["usesSpecies"])
    return str(pin) if pin is not None else None


def _species_distribution(store, model_graph, species_graph_iri
                          ) -> Optional[SpeciesDistribution]:
    """Run the §20 distribution for a model against a species artefact.

    Reads the species placements off the model graph (reservoir
    ``speciesAllocation``, ``hostsReaction``, arc ``permeable``) and the
    vocabulary off the species artefact (components, allocations,
    reactions).  ``carries_species`` is set on arcs touching a
    species-transport-capable node (mass/species transport).
    """
    if not species_graph_iri:
        return None
    caps = _entity_capabilities(store, model_graph)
    sp_transport = {et for et, c in caps.items()
                    if "species_transport" in c}
    rxn_host = {et for et, c in caps.items()
                if "reaction_host" in c}

    snodes: List[SpeciesNode] = []
    node_is_transport: Dict[str, bool] = {}
    for s in model_graph.subjects(RDF.type, PROMO["ModelNode"]):
        et = model_graph.value(s, PROMO["entityType"])
        alloc = model_graph.value(s, PROMO["speciesAllocation"])
        # §61: conversion hosting is presence-derived from the entity
        # type's capability — hostsReaction placement is not consumed
        # (target semantics: not a licence).
        snodes.append(SpeciesNode(
            iri=str(s),
            allocation=str(alloc) if alloc else None,
            conversion_capable=(str(et) in rxn_host if et else False)))
        node_is_transport[str(s)] = (
            str(et) in sp_transport if et else False)

    sarcs: List[SpeciesArc] = []
    for s in model_graph.subjects(RDF.type, PROMO["ModelArc"]):
        src = model_graph.value(s, PROMO["source"])
        tgt = model_graph.value(s, PROMO["target"])
        perm = sorted(str(p) for p in
                      model_graph.objects(s, PROMO["permeable"]))
        carries = bool(node_is_transport.get(str(src))
                       or node_is_transport.get(str(tgt)))
        sarcs.append(SpeciesArc(
            iri=str(s),
            source=str(src) if src else None,
            target=str(tgt) if tgt else None,
            carries_species=carries,
            permeable=set(perm) if perm else None))

    sg = resolve_graph(store, species_graph_iri)
    artefact = SpeciesArtefact(
        species=[str(c) for c in sg.subjects(RDF.type, PROMO["Component"])],
        allocations={
            str(a): [str(m) for m in sg.objects(a, PROMO["member"])]
            for a in sg.subjects(RDF.type, PROMO["Allocation"])},
        reactions={
            str(r): Reaction(
                str(r),
                {str(x) for x in sg.objects(r, PROMO["reactant"])},
                {str(x) for x in sg.objects(r, PROMO["product"])})
            for r in sg.subjects(RDF.type, PROMO["Reaction"])})
    return distribute(snodes, sarcs, artefact)


class SpeciesDistributionOut(BaseModel):
    """§20 readout: species present per node / carried per arc, and
    the active reaction set per node (the ``K`` index's elements)."""
    species: Optional[str] = None   # resolved species artefact IRI
    nodes: Dict[str, List[str]] = {}
    arcs: Dict[str, List[str]] = {}
    reactions: Dict[str, List[str]] = {}


@router.get("/species-distribution", response_model=SpeciesDistributionOut)
def species_distribution(
    graph_iri: Optional[str] = Depends(graph_param),
    species: Optional[str] = None,
) -> SpeciesDistributionOut:
    """Which species occupy each node and arc (§20).

    ``?species=`` overrides the model artefact's ``usesSpecies`` pin;
    with neither, the maps come back empty.  This is the live readout
    the modeller shows while placements are edited — the same engine
    that binds ``S`` at instantiation.
    """
    if not graph_iri:
        raise HTTPException(
            status_code=400,
            detail="graph= (model artefact IRI) is required")
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    sg_iri = species or _species_pin(model_graph)
    dist = _species_distribution(store, model_graph, sg_iri)
    if dist is None:
        return SpeciesDistributionOut(species=sg_iri)
    return SpeciesDistributionOut(
        species=sg_iri,
        nodes={k: sorted(v) for k, v in dist.nodes.items()},
        arcs={k: sorted(v) for k, v in dist.arcs.items()},
        reactions={k: sorted(v) for k, v in dist.reactions.items()})


@router.get("/arc-indices", response_model=ArcIndexReport)
def arc_indices(
    graph_iri: Optional[str] = Depends(graph_param),
) -> ArcIndexReport:
    """Sub-index membership for every arc in the model artefact."""
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    nodes, arcs, sub_indices, parents, _tt, labels, _occ = _collect(
        store, model_graph)
    memberships = resolve(nodes, arcs, sub_indices, parents)
    return ArcIndexReport(
        arcs=[ArcMembershipOut(
            arc=m.arc, carrier=m.carrier,
            sub_indices=m.sub_indices, touches=m.touches,
            reference_from=m.reference_from, reference_to=m.reference_to)
            for m in memberships],
        by_sub_index=by_sub_index(memberships),
        labels=labels,
    )


@router.get("/incidence", response_model=IncidenceReportOut)
def incidence(
    graph_iri: Optional[str] = Depends(graph_param),
) -> IncidenceReportOut:
    """§15 signed incidence matrices F[N,A] for the model artefact.

    ``base`` covers every token-flow arc; ``sub_indices`` carries one
    matrix per declared arc sub-index (columns = member arcs).  All
    matrices share the same row space (``nodes``).  Entries are sparse
    ``[row, col, ±1]`` triples: +1 at the ``reference_to`` end, −1 at
    ``reference_from`` — ``F·f`` = net inflow per node.
    """
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    nodes, arcs, sub_indices, parents, _tt, labels, _occ = _collect(
        store, model_graph)
    memberships = resolve(nodes, arcs, sub_indices, parents)
    report = build(nodes, arcs, memberships, sub_indices)

    def out(m) -> IncidenceOut:
        return IncidenceOut(
            index=m.index, short_name=m.short_name,
            nodes=m.nodes, arcs=m.arcs,
            entries=[list(e) for e in m.entries])

    return IncidenceReportOut(
        base=out(report.base),
        sub_indices=[out(m) for m in report.sub_indices],
        skipped=report.skipped,
        labels=labels,
    )


# ---------------------------------------------------------------------------
# §19 model instantiation
# ---------------------------------------------------------------------------


def _incidence_out(report, labels) -> IncidenceReportOut:
    def out(m) -> IncidenceOut:
        return IncidenceOut(
            index=m.index, short_name=m.short_name,
            nodes=m.nodes, arcs=m.arcs,
            entries=[list(e) for e in m.entries])

    return IncidenceReportOut(
        base=out(report.base),
        sub_indices=[out(m) for m in report.sub_indices],
        skipped=report.skipped,
        labels=labels,
    )


def _token_taxonomy(store, model_graph):
    """Token parent chain + kinds, read across the model's scope."""
    parents: Dict[str, str] = {}
    kinds: Dict[str, str] = {}
    for graph_iri in store.resolution_scope(model_graph.identifier):
        g = store.dataset.graph(graph_iri)
        for t in g.subjects(RDF.type, PROMO["Token"]):
            p = g.value(t, PROMO["parent"])
            if p is not None:
                parents.setdefault(str(t), str(p))
            k = g.value(t, PROMO["tokenKind"])
            if k is not None:
                kinds.setdefault(str(t), str(k))
    return parents, kinds


def _vars_collect(store, vars_graph: Optional[str]):
    """Variables, equations and indices from the var/expr scope."""
    ctx = scoped_context(store, vars_graph)
    variables: Dict[str, VarInfo] = {}
    equations: Dict[str, EqInfo] = {}
    labels: Dict[str, str] = {}
    for iri, v in ctx.variables().items():
        variables[iri] = VarInfo(
            iri=iri,
            label=v.label,
            internal_id=v.internal_id,
            index_structures=list(v.index_structures),
            tokens=list(v.tokens),
            value=v.value,
            var_class=v.type,
            port_variable=v.port_variable,
            # §38: function:effort — the conjugate-potential role the
            # mechanism's promo:drives pairing matches against.
            effort=any(
                t.split("#")[-1] == "term_function_effort"
                for t in getattr(v, "classifications", {}).values()),
            # §43: function:flow — through-flows are contact quantities
            # and export without an explicit port_variable flag.
            flow=any(
                t.split("#")[-1] == "term_function_flow"
                for t in getattr(v, "classifications", {}).values()),
        )
        labels[iri] = v.label
        for eq in getattr(v, "equations", {}).values():
            equations[eq["iri"]] = EqInfo(
                iri=eq["iri"],
                lhs=eq["lhs"],
                inputs=list(eq.get("incidence_list") or []),
                internal_id=eq.get("internal_id"),
                rhs=eq.get("rhs") or "",
                equation_class=eq.get("equation_class"),
                network=eq.get("network") or v.network,
            )
    # R-DATA-15 opaque tabled surfaces: the table triples live on the
    # variable's home artefact graph (a pinned closure line), so scan
    # the dataset like the canonical RHS trees below rather than the
    # merged-context variable view.
    for iri in list(variables):
        var_node = URIRef(iri)
        for g in store.dataset.graphs():
            tab = store.table_surface(g, var_node)
            if tab is not None:
                variables[iri].table = tab
                break
    indices: Dict[str, IndexInfo] = {}
    for iri, idx in ctx.indices().items():
        indices[iri] = IndexInfo(
            iri=iri,
            source=idx.aliases.get("index_source", ""),
            sub_index_of=idx.sub_index_of,
            short_name=idx.aliases.get("internal_code", ""),
            elements=list(getattr(idx, "elements", []) or []),
        )
        labels[iri] = idx.aliases.get("internal_code", idx.label)
    # Canonical RHS trees for IC-need derivation.  rdf_context drops
    # them after regenerating ``promo:rhs`` (non-JSON payload), so the
    # trees are re-read here straight off the equation resources.
    canonicals: Dict[str, Argument] = {}
    for eq_iri in equations:
        eq_node = URIRef(eq_iri)
        for g in store.dataset.graphs():
            if (eq_node, PROMO["rhsExpression"], None) in g:
                try:
                    canonicals[eq_iri] = read_rhs_expression(g, eq_node)
                except VarError:
                    pass
    # §19 codegen differentiation: evaluate ParDiff nodes against the
    # defining equations in scope.  Definitions are keyed by lhs
    # variable; the index resolver reads declared index structures.
    # Trees that change are the evaluated set — blocks carrying them
    # render through the canonical path (derived trees contain
    # NumericConstant nodes, unparseable as source).  Evaluation
    # failures leave the tree untouched: an unevaluated ParDiff is the
    # legacy notation path, never a silent wrong answer.
    from backend.equation.evaluate import evaluate_pardiffs
    definitions = {
        eq.lhs: canonicals[eq_iri]
        for eq_iri, eq in equations.items()
        if eq_iri in canonicals and eq.lhs
    }
    index_of = {
        iri: frozenset(v.index_structures)
        for iri, v in variables.items()
    }
    evaluated: Dict[str, Argument] = {}
    for eq_iri, tree in canonicals.items():
        try:
            result = evaluate_pardiffs(
                tree, definitions,
                lambda iri: index_of.get(iri, frozenset()))
        except VarError:
            continue
        if result != tree:
            evaluated[eq_iri] = result
    return variables, equations, indices, labels, canonicals, evaluated


def _ic_needs(report, canonicals: Dict[str, Argument],
              initialise_lhs: set, has_cells) -> List[IcNeedOut]:
    """The instantiated set's t=0 requirements, in assignment order.

    Each need is deduplicated per ``(var, kind, entity_type)`` and
    marked ``supplied`` once a coverage source exists — an
    ``initialise``-class equation on the variable or bound value cells
    on the model artefact.
    """
    needs: List[IcNeedOut] = []
    seen = set()
    for e in report.entity_types:
        bound = {v.var: v for v in e.variables}
        for q in e.equations:
            arg = canonicals.get(q.equation)
            if arg is None:
                continue
            for var, kind in ic_targets(arg, q.lhs):
                key = (var, kind, e.occurrence, e.entity_type)
                if key in seen:
                    continue
                seen.add(key)
                b = bound.get(var)
                supplied_by = (
                    "initialise" if var in initialise_lhs
                    else "cells" if has_cells(var, e.occurrence)
                    else None)
                needs.append(IcNeedOut(
                    var=var, entity_type=e.entity_type, kind=kind,
                    equation=q.equation,
                    instance=b.instance if b else "",
                    supplied_by=supplied_by,
                    status="supplied" if supplied_by else "needed"))
    return needs


def _assignments_collect(store, assignment_graph: Optional[str],
                         labels: Dict[str, str]) -> Dict[str, AssignmentInfo]:
    """All §13 behaviour assignments in the pinned assignment graph."""
    out: Dict[str, AssignmentInfo] = {}
    if not assignment_graph:
        return out
    ag = store.dataset.graph(URIRef(assignment_graph))
    for res in ag.subjects(RDF.type, PROMO["BehaviourAssignment"]):
        a = _read_assignment(ag, res)
        if a is None or not a.entity_type:
            continue
        out[a.entity_type] = AssignmentInfo(
            entity_type=a.entity_type,
            sequence=list(a.sequence),
            base_equation=a.base_equation,
            state_variables=list(a.state_variables),
            instantiated=list(a.instantiated),
            ports=list(a.ports),
            outputs=list(a.outputs),
            closed=a.closed,
        )
    return out


def _first_pin(graph, predicate) -> Optional[str]:
    pin = next(iter(graph.objects(graph.identifier, predicate)), None)
    return str(pin) if pin is not None else None


def _model_dependencies(model_graph, vars_override: Optional[str]):
    library = vars_override or _first_pin(model_graph, PROMO["usesLibrary"])
    assignment = _first_pin(model_graph, PROMO["usesAssignment"])
    if assignment is None and vars_override:
        assignment = assignments_graph_iri(vars_override)
    return library, assignment


def _merged_arc_key(k: str, occ: Dict[str, Any],
                    occurrences: List[Dict[str, Any]],
                    arcs: Dict[str, ArcInfo]) -> str:
    """The merged-registry IRI of an occurrence's inner arc ``k``.

    An inner arc re-homes at the full occurrence path
    (``occ.path + k``); a boundary arc keeps the IRI it was minted
    with — at some *shallower* level of the comp chain (or the host
    itself).  Probe deepest-first and take the registered form;
    fall back to the full path when nothing is registered (e.g. a
    permeable arc that never made topology).
    """
    chain = [o["comp"] for o in sorted(
        (o for o in occurrences
         if o.get("path") and occ["path"].startswith(o["path"])),
        key=lambda o: len(o["path"]))]
    for i in range(len(chain), -1, -1):
        cand = "".join(c + "/" for c in chain[:i]) + k
        if cand in arcs:
            return cand
    return occ["path"] + k


def _occurrence_contexts(store, model_graph, occurrences,
                         variables, equations,
                         indices, assignments, labels, canonicals,
                         dist, arcs=None, evaluated=None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """§22 per-occurrence context merge.

    Each referenced-composite occurrence resolves its content under
    the *submodel's own pins* as re-pointed by its override map
    (``library``/``species``/``values`` keys).  The resulting
    variables, equations, indices and behaviour assignments union
    into the host's scope keyed by IRI — entity types from the
    occurrence's own library stay distinct, and a shared library is
    idempotent.  The species distribution merges per occurrence
    (node/reaction keys re-homed under the occurrence path; boundary
    arc sets union, since both sides hold the same arc IRI).

    Returns ``(ctx, cell_source)``: ``ctx["problems"]`` carries
    ``reference-cycle`` and ``uncovered-override`` problems;
    ``ctx["dist"]`` is the merged distribution; ``cell_source`` maps
    ``(occurrence_path, var_iri)`` to the graph whose value cells
    apply (the override's ``values`` artefact or the submodel
    itself) — per-occurrence, so two uses of one submodel can pin
    different tables via their own ``values`` overrides."""
    problems: List[Problem] = []
    cell_source: Dict[Tuple[str, str], Any] = {}
    for occ in occurrences:
        if occ["cycle"]:
            problems.append(Problem(
                kind="reference-cycle",
                message=(f"transitive self-reference at {occ['comp']}: "
                         f"{occ['refersTo']} is already on the "
                         "reference path")))
            continue
        ov = occ["overrides"]
        sub_graph = store.dataset.graph(URIRef(occ["refersTo"]))

        # var/expr + assignment scope: the submodel's pins re-pointed
        # by the occurrence's override map
        lib2, asg2 = _model_dependencies(sub_graph, ov.get("library"))
        v2, e2, i2, l2, c2, ev2 = _vars_collect(store, lib2)
        variables.update(v2)
        equations.update(e2)
        indices.update(i2)
        labels.update(l2)
        canonicals.update(c2)
        if evaluated is not None:
            evaluated.update(ev2)
        assignments.update(
            _assignments_collect(store, asg2, labels))

        # value cells come from the effective values context
        vals_graph = (store.dataset.graph(URIRef(ov["values"]))
                      if ov.get("values") else sub_graph)
        for v in v2:
            cell_source[(occ["path"], v)] = vals_graph

        # §22 sub-plan provenance: the effective pins this occurrence
        # instantiated under — persisted on the nested
        # promo:Instantiation (see save_instantiation).
        occ["pins"] = {
            "library": lib2,
            "assignment": asg2,
            "values": str(vals_graph.identifier)}

        # species: effective pin = occurrence override else the
        # submodel's own pin; the distribution merges re-homed under
        # the occurrence path
        sg2 = ov.get("species") or _species_pin(sub_graph)
        dist2 = _species_distribution(store, sub_graph, sg2)
        if dist2 is not None:
            # species crossing a port is checked both sides: each
            # boundary arc's transport set must be coverable by the
            # host vocabulary AND the submodel's effective vocabulary
            if occ["arcs"]:
                host_sg = _species_pin(model_graph)
                vocab = {}
                for tag, sg in (("host", host_sg), ("sub", sg2)):
                    vocab[tag] = ({str(x) for x in resolve_graph(
                        store, sg).subjects(RDF.type,
                                            PROMO["Component"])}
                                  if sg else set())
                for ai in occ["arcs"]:
                    crossing = dist2.arcs.get(ai, set())
                    if not crossing:
                        continue
                    for tag in ("host", "sub"):
                        missing = sorted(crossing - vocab[tag])
                        if missing:
                            problems.append(Problem(
                                kind="species-port-mismatch",
                                message=(f"occurrence {occ['comp']}: "
                                         f"arc {ai} species "
                                         + ", ".join(missing)
                                         + f" not in {tag} vocabulary")))
            if dist is None:
                dist = SpeciesDistribution()
            for k, sp in dist2.nodes.items():
                dist.nodes.setdefault(
                    occ["path"] + k, set()).update(sp)
            for k, sp in dist2.arcs.items():
                # Inner arcs live at the full path; boundary arcs
                # keep the IRI they were minted with — probe the
                # comp chain for the registered form.
                key = (_merged_arc_key(k, occ, occurrences, arcs)
                       if arcs is not None else occ["path"] + k)
                dist.arcs.setdefault(key, set()).update(sp)
            for k, rx in dist2.reactions.items():
                dist.reactions.setdefault(
                    occ["path"] + k, set()).update(rx)

        # overrides must COVER the submodel's placements: every
        # component/allocation/reaction the submodel references has
        # to exist in the effective species artefact
        if ov.get("species") and sg2:
            eff = resolve_graph(store, sg2)
            have = {str(x)
                    for t in ("Component", "Allocation", "Reaction")
                    for x in eff.subjects(RDF.type, PROMO[t])}
            needed = set()
            for sn in sub_graph.subjects(RDF.type, PROMO["ModelNode"]):
                for pred in (PROMO["speciesAllocation"],
                             PROMO["hostsReaction"]):
                    needed |= {str(o) for o in
                               sub_graph.objects(sn, pred)}
            for sa in sub_graph.subjects(RDF.type, PROMO["ModelArc"]):
                needed |= {str(o) for o in
                           sub_graph.objects(sa, PROMO["permeable"])}
            missing = sorted(needed - have)
            if missing:
                problems.append(Problem(
                    kind="uncovered-override",
                    message=(f"occurrence {occ['comp']}: override "
                             f"species artefact {sg2} lacks "
                             + ", ".join(missing))))

    return {"problems": problems, "dist": dist}, cell_source


def _binding_cells(store, model_graph,
                   cell_source: Dict[Tuple[str, str], Any],
                   occurrence: str, var: str) -> Dict[str, Any]:
    """The effective value-cell table for one (occurrence, var)
    binding: the artefact's pin scope (ontology floor tables like
    the §41 e_i basis vectors, library constants) first — least
    specific wins first, so the artefact's own cells always
    overwrite on the same coordinate — then the occurrence's own
    value source (submodel or its ``values`` override) and finally
    the host artefact's cells.  Host pins win on exact
    coordinates, which never collide since qualified and
    unqualified element IRIs differ."""
    cells: Dict[str, Any] = {}
    for gi in reversed(store.resolution_scope(model_graph.identifier)):
        cells.update(store.value_cells(store.dataset.graph(gi), var))
    src = cell_source.get((occurrence, var))
    if src is not None:
        cells.update(store.value_cells(src, var))
    cells.update(store.value_cells(model_graph, var))
    return cells


@router.put("/values", response_model=ValueCellsOut)
def put_values(
    body: ValueCellsIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> ValueCellsOut:
    """Store a variable's value cells on the model artefact (§20).

    The artefact named by ``?graph=`` owns the table — values are
    model data, not var/expr vocabulary.  Replace semantics: the
    variable's whole cell set is rewritten.
    """
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    store.set_value_cells(graph, body.variable, body.values)
    return ValueCellsOut(
        variable=body.variable,
        values=store.value_cells(graph, body.variable),
        cells={k: ValueCellMeta(**meta) for k, meta in
               store.value_cell_details(graph, body.variable).items()})


@router.get("/values", response_model=ValueCellsOut)
def get_values(
    variable: str,
    graph_iri: Optional[str] = Depends(graph_param),
) -> ValueCellsOut:
    """Read a variable's stored value cells from the artefact."""
    if not graph_iri:
        raise HTTPException(
            status_code=400,
            detail="graph= (model artefact IRI) is required")
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    return ValueCellsOut(
        variable=variable,
        values=store.value_cells(graph, variable),
        cells={k: ValueCellMeta(**meta) for k, meta in
               store.value_cell_details(graph, variable).items()})


def _unit_vector(scope_graphs, subject: URIRef) -> Optional[list]:
    """The subject's declared 8-exponent SI unit vector (R-DATA-20
    verification metadata), first scope graph that carries it —
    ``None`` when undeclared or unparseable.  Undeclared is
    unverifiable, never dimensionless."""
    for sg in scope_graphs:
        raw = sg.value(subject, PROMO["unitVector"])
        if raw is not None:
            try:
                return [int(x) for x in json.loads(str(raw))]
            except (json.JSONDecodeError, ValueError, TypeError):
                return None
    return None


def _resolve_batch(store, graph, source_graph: str,
                   entries) -> List[ResolvedCellOut]:
    """One atomic R-DATA-11 adoption batch from a single source
    artefact — the resolve endpoint's core, shared with the
    fill-obvious gesture so pin validation, dimension refusal and
    the write discipline exist in exactly one place.

    Raises HTTPException before any write when validation fails."""
    source_iri = URIRef(canonical_graph_iri(source_graph))
    source = store.dataset.graph(source_iri)
    if not len(source):
        raise HTTPException(
            status_code=404,
            detail=f"no such artefact: {source_graph}")
    pins = {str(o) for o in graph.objects(
        graph.identifier, PROMO["usesData"])}
    line = source.value(source.identifier, PROMO["versionOf"])
    line = str(line) if line is not None else str(source.identifier)
    if str(source.identifier) not in pins and line not in pins:
        raise HTTPException(
            status_code=422,
            detail=f"{graph.identifier} does not pin {line} in its "
                   "usesData set — update usesData before resolving "
                   "(same discipline as R-DATA-5 provenance linking)")
    target_scope = [store.dataset.graph(iri)
                    for iri in store.resolution_scope(graph.identifier)]
    failures = []
    for entry in entries:
        cell_iri = URIRef(entry.sourceCell)
        if source.value(cell_iri, PROMO["value"]) is None:
            failures.append(
                f"{entry.variable} key '{entry.key}': source cell "
                f"carries no value: {entry.sourceCell}")
            continue
        # Dimension check (R-DATA-20, ruled 2026-12-10): when both
        # the source record and the target variable declare unit
        # vectors, a positive mismatch is adoption corruption —
        # refused like a valueless hole.  Undeclared on either side
        # is unverifiable, never dimensionless: adopt unchecked.
        record = source.value(None, PROMO["valueCell"], cell_iri)
        if record is not None:
            rec_vec = _unit_vector([source], URIRef(str(record)))
            var_vec = _unit_vector(target_scope, URIRef(entry.variable))
            if (rec_vec is not None and var_vec is not None
                    and rec_vec != var_vec):
                failures.append(
                    f"{entry.variable} key '{entry.key}': dimension "
                    f"mismatch — record {record} carries {rec_vec}, "
                    f"the variable declares {var_vec}")
    if failures:
        raise HTTPException(
            status_code=422,
            detail="resolution refused — nothing written:\n"
                   + "\n".join(failures))
    out = []
    for entry in entries:
        cell = store.resolve_value_cell(
            graph, entry.variable, entry.key, source, entry.sourceCell)
        stamp = graph.value(cell, PROMO["resolvedVersion"])
        out.append(ResolvedCellOut(
            variable=entry.variable,
            key=entry.key,
            cell=str(cell),
            value=graph.value(cell, PROMO["value"]).toPython(),
            valueReference=str(entry.sourceCell),
            resolvedVersion=str(stamp) if stamp is not None else ""))
    return out


@router.post("/values/resolve", response_model=ResolveValuesOut)
def resolve_values(
    body: ResolveValuesIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> ResolveValuesOut:
    """The R-DATA-11 resolve gesture: adopt curated values from a data
    artefact into instantiation-side cells — reference + snapshot.

    The artefact named by ``?graph=`` must pin the source data artefact
    in its ``usesData`` set — the same discipline as provenance linking
    (R-DATA-5): resolution IS the dependency use, and pins are managed
    through the catalogue, never silently auto-stamped.  Either the
    source graph IRI itself or its artefact line (when resolving from
    a frozen version) satisfies the pin.

    Re-resolution is the explicit update gesture: the deterministic
    cell IRI overwrites value, reference and version stamp.  Values
    never flow implicitly — this copy is the only channel.

    Atomic batch: every entry's source cell is validated (exists in
    the source artefact and carries a value) before any write lands.
    """
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    return ResolveValuesOut(
        resolved=_resolve_batch(store, graph, body.sourceGraph,
                                body.resolutions))


class ResolveSurfaceIn(BaseModel):
    """POST body for the surface-bind gesture: materialize one data-
    artefact table onto a variable's ``promo:tableSurface`` —
    reference + snapshot, the R-DATA-11 pattern lifted to surfaces
    (ruled 2026-12-30, interpolated-closure binding).

    ``axisVariables`` is the closure-side signature — the ordered
    argument variables the interpolant is called with at each
    reference site (axis count must equal the source table's)."""
    sourceGraph: str
    sourceSurface: str
    variable: str
    axisVariables: List[str]


class ResolvedSurfaceOut(BaseModel):
    variable: str
    surface: str
    axes: int
    method: str
    valueReference: str
    resolvedVersion: str


class ResolveSurfaceOut(BaseModel):
    resolved: ResolvedSurfaceOut


@router.post("/values/resolve-surface", response_model=ResolveSurfaceOut)
def resolve_surface(
    body: ResolveSurfaceIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> ResolveSurfaceOut:
    """The interpolated-closure bind gesture: adopt a data artefact's
    table surface onto a variable — reference + snapshot, same
    discipline as cell resolution.

    The artefact named by ``?graph=`` must pin the source data
    artefact in its ``usesData`` set (R-DATA-5 precedent), and the
    target variable must resolve in the artefact's scope.  The copy
    lands via ``set_table_surface`` (deterministic IRI, replace
    semantics) — re-resolution is the update gesture; the
    staleness scan flags version drift, never silently updates.
    """
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    source_iri = URIRef(canonical_graph_iri(body.sourceGraph))
    source = store.dataset.graph(source_iri)
    if not len(source):
        raise HTTPException(
            status_code=404,
            detail=f"no such artefact: {body.sourceGraph}")
    pins = {str(o) for o in graph.objects(
        graph.identifier, PROMO["usesData"])}
    line = source.value(source.identifier, PROMO["versionOf"])
    line = str(line) if line is not None else str(source.identifier)
    if str(source.identifier) not in pins and line not in pins:
        raise HTTPException(
            status_code=422,
            detail=f"{graph.identifier} does not pin {line} in its "
                   "usesData set — update usesData before resolving "
                   "(same discipline as R-DATA-5 provenance linking)")
    target_scope = [store.dataset.graph(iri)
                    for iri in store.resolution_scope(graph.identifier)]
    var = URIRef(body.variable)
    if not any((var, RDF.type, PROMO["Variable"]) in sg
               for sg in target_scope):
        raise HTTPException(
            status_code=422,
            detail=f"{body.variable} does not resolve in this "
                   "artefact's scope")
    for av in body.axisVariables:
        avu = URIRef(av)
        if not any((avu, RDF.type, PROMO["Variable"]) in sg
                   for sg in target_scope):
            raise HTTPException(
                status_code=422,
                detail=f"axis argument {av} does not resolve in "
                       "this artefact's scope")
    try:
        tab = store.resolve_surface(
            graph, var, body.axisVariables, source,
            body.sourceSurface)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    stamp = graph.value(tab, PROMO["resolvedVersion"])
    return ResolveSurfaceOut(resolved=ResolvedSurfaceOut(
        variable=body.variable,
        surface=str(tab),
        axes=len(body.axisVariables),
        method=str(graph.value(tab, PROMO["interpolationMethod"])),
        valueReference=body.sourceSurface,
        resolvedVersion=str(stamp) if stamp is not None else ""))


@router.get("/values/stale", response_model=List[StaleValueOut])
def get_stale_values(
    graph_iri: Optional[str] = Depends(graph_param),
) -> List[StaleValueOut]:
    """Standalone R-DATA-11 staleness scan — the rows the instantiation
    report surfaces as ``stale-value-reference`` problems, without
    running full assembly.  Advisory, read-only: staleness is flagged,
    never silently repaired; re-resolution is the update gesture."""
    if not graph_iri:
        raise HTTPException(
            status_code=400,
            detail="graph= (artefact IRI) is required")
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    return [StaleValueOut(**row) for row in store.stale_value_cells(graph)]


# ---------------------------------------------------------------------------
# Fill assistance — candidate matching and the fill-obvious gesture.
# Ruled shape (user, 2026-12-10): matching is transparent evidence,
# never weighted scores; auto-fill covers only the obvious tier and
# is an explicit user gesture, never silent.  The matching algebra
# itself is pure and lives in backend.instantiate.match — this layer
# only extracts plain structures from the store.
# ---------------------------------------------------------------------------


def _frozen_versions(store, line: str) -> List[Tuple[str, str, str]]:
    """``(published_on, version_info, graph_iri)`` rows of a line's
    frozen versions, sorted — the latest row is the snapshot data
    consumers read.  Same line-level comparison as the staleness
    scan."""
    rows = []
    for cand in store.dataset.graphs():
        if str(cand.value(cand.identifier,
                          PROMO["versionOf"]) or "") == line:
            info = cand.value(cand.identifier, PROMO["versionInfo"])
            if info is not None:
                date = cand.value(cand.identifier, PROMO["publishedOn"])
                rows.append((str(date or ""), str(info),
                             str(cand.identifier)))
    return sorted(rows)


def _data_lines(store, pins) -> List[str]:
    """Normalise ``usesData`` pins to artefact line IRIs — a version-
    graph pin contributes its line.  Deterministic order."""
    lines: List[str] = []
    for pin in sorted(pins):
        g = store.dataset.graph(URIRef(pin))
        vo = g.value(g.identifier, PROMO["versionOf"])
        line = str(vo) if vo is not None else pin
        if line not in lines:
            lines.append(line)
    return lines


def _species_context(store, model_graph):
    """The species scheme's join surface: component identity keys
    (R-DATA-9 fallback chain) plus mixture keys per allocation —
    both derived through backend.species.keys, never reimplemented.
    Curation errors (MixtureKeyError) yield no key for that
    allocation: no honest join, no match."""
    sg_iri = _species_pin(model_graph)
    if not sg_iri:
        return SpeciesContext(), {}
    sg = resolve_graph(store, sg_iri)
    comp_keys: Dict[str, str] = {}
    comp_docs = []
    for c in sg.subjects(RDF.type, PROMO["Component"]):
        cas = sg.value(c, PROMO["casNumber"])
        inchi = sg.value(c, PROMO["inChI"])
        cas_s = str(cas) if cas is not None else ""
        inchi_s = str(inchi) if inchi is not None else ""
        comp_keys[str(c)] = component_identity_key(cas_s, inchi_s, str(c))
        comp_docs.append(ComponentDoc(
            iri=str(c), casNumber=cas_s, inChI=inchi_s))
    alloc_docs = []
    for a in sg.subjects(RDF.type, PROMO["Allocation"]):
        members = sorted(str(m) for m in sg.objects(a, PROMO["member"]))
        state = sg.value(a, PROMO["aggregationState"])
        alloc_docs.append(AllocationDoc(
            iri=str(a), members=members,
            aggregationState=str(state) if state is not None else ""))
    doc = SpeciesDocument(components=comp_docs, allocations=alloc_docs)
    mixture_keys: Dict[str, str] = {}
    for a in alloc_docs:
        try:
            mixture_keys[a.iri] = allocation_mixture_key(doc, a.iri)
        except MixtureKeyError:
            pass
    return SpeciesContext(comp_keys=comp_keys), mixture_keys


def _source_records(store, lines) -> List[SourceRecord]:
    """The candidate source set: scalar-carrying quantity records of
    every pinned data line, read at the latest frozen version when
    one exists (the snapshot data consumers should use), else the
    live draft — draft drift is authoring, and authors need their
    fresh curation matchable too."""
    records: List[SourceRecord] = []
    for line in lines:
        versions = _frozen_versions(store, line)
        if versions:
            _, version, giri = versions[-1]
            frozen = True
        else:
            version, giri, frozen = "", line, False
        g = store.dataset.graph(URIRef(giri))
        if not len(g):
            continue
        # The subject key is the artefact LINE's self-description —
        # freeze copies triples verbatim, so the triple's subject is
        # the line IRI in drafts and frozen versions alike.
        subj = g.value(URIRef(line), PROMO["subjectKey"])
        subject = str(subj) if subj is not None else ""
        for rec in g.subjects(RDF.type, PROMO["DataQuantity"]):
            vec = _unit_vector([g], rec)
            feeds = frozenset(
                str(o) for o in g.objects(rec, PROMO["feedsVariable"]))
            scalar = store.value_cell_details(g, str(rec)).get("")
            label = g.value(rec, RDFS.label)
            records.append(SourceRecord(
                record=str(rec), line=line, graph=giri,
                version=version, frozen=frozen, subject=subject,
                label=(str(label) if label is not None
                       else str(rec).rsplit("#", 1)[-1]),
                unit_vector=tuple(vec) if vec is not None else None,
                feeds=feeds,
                scalar_cell=scalar["cell"] if scalar else None,
                scalar_value=scalar["value"] if scalar else None))
    return records


def _coord_keys(indices: Dict[str, Optional[List[str]]]) -> List[str]:
    """All coordinate keys of a binding — the cartesian product of
    its index element sets in ``indexStructure`` order, ``|``-joined,
    scalar the single empty key.  Mirrors the client convention
    verbatim (docs/value-cells.md): an unbound index (null element
    set) collapses the product to nothing — no honest cells."""
    keys = [""]
    for els in indices.values():
        keys = [f"{k}|{e}" if k else e
                for k in keys for e in (els or [])]
    return keys


def _target_variables(store, model_graph, report,
                      mixture_by_alloc) -> List[TargetVariable]:
    """The editable variables of the host occurrence — parameters,
    inputs and unvalued constants, the same set the UI's coverage
    logic treats as fill targets.  Occurrence-overlay content is
    v1-deferred, as it is for the resolve gesture: value cells key
    by variable IRI without occurrence scoping."""
    scope = [store.dataset.graph(iri)
             for iri in store.resolution_scope(model_graph.identifier)]
    out: List[TargetVariable] = []
    for e in report.entity_types:
        if getattr(e, "occurrence", ""):
            continue
        mkeys = set()
        for node in e.nodes:
            alloc = model_graph.value(
                URIRef(node), PROMO["speciesAllocation"])
            if alloc is not None and str(alloc) in mixture_by_alloc:
                mkeys.add(mixture_by_alloc[str(alloc)])
        for v in e.variables:
            if not (v.binding in ("parameter", "input")
                    or (v.binding == "constant" and v.value is None)):
                continue
            vec = _unit_vector(scope, URIRef(v.var))
            out.append(TargetVariable(
                var=v.var, entity_type=e.entity_type,
                keys=tuple(_coord_keys(v.indices)),
                unit_vector=tuple(vec) if vec is not None else None,
                mixture_keys=frozenset(mkeys)))
    return out


def _match_inputs(store, model_graph, report):
    """Compose the plain matching inputs: targets, records, species
    context — the service layer's whole contribution before the pure
    algebra runs."""
    ctx, mixture_by_alloc = _species_context(store, model_graph)
    pins = {str(o) for o in model_graph.objects(
        model_graph.identifier, PROMO["usesData"])}
    records = _source_records(store, _data_lines(store, pins))
    targets = _target_variables(
        store, model_graph, report, mixture_by_alloc)
    return targets, records, ctx


@router.get("/candidates", response_model=List[CandidateVariableOut])
def get_candidates(
    graph_iri: Optional[str] = Depends(graph_param),
) -> List[CandidateVariableOut]:
    """Evidence-carried fill candidates for every editable variable's
    concrete cells — the review panel's content.  Read-only: matching
    never writes; adoption is the resolve gesture's channel (manual
    rows) or the fill-obvious gesture (the ``obvious`` tier)."""
    if not graph_iri:
        raise HTTPException(
            status_code=400,
            detail="graph= (model artefact IRI) is required")
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    asm = _assemble_instantiation(graph_iri, None, None)
    targets, records, ctx = _match_inputs(store, model_graph, asm.report)
    out = []
    for t in targets:
        cells = []
        for m in match_variable(t, records, ctx):
            cells.append(CandidateCellOut(
                key=m.key, kind=m.kind,
                proposals=[CandidateProposalOut(
                    record=p.record.record, line=p.record.line,
                    sourceGraph=p.record.graph,
                    version=p.record.version, frozen=p.record.frozen,
                    sourceCell=p.record.scalar_cell,
                    value=p.record.scalar_value, label=p.record.label,
                    species=p.species, dimension=p.dimension,
                    hint=p.hint, obvious=(p is m.fill))
                    for p in m.proposals]))
        out.append(CandidateVariableOut(
            variable=t.var, entityType=t.entity_type, cells=cells))
    return out


@router.post("/values/autofill", response_model=AutofillOut)
def autofill_values(
    graph_iri: Optional[str] = Depends(editable_param),
) -> AutofillOut:
    """The fill-obvious gesture: adopt every cell's unique obvious
    candidate through the resolve path — reference + snapshot, pin-
    and dimension-validated exactly like manual resolution.

    Empty cells only: a cell already carrying a value is curation,
    and curation is never overwritten by assistance — it is reported
    as ``skippedFilled``.  The response is the gesture's audit
    trail, shown to the user verbatim: assistance is transparent
    about what it did, never silent."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    asm = _assemble_instantiation(graph_iri, None, None)
    targets, records, ctx = _match_inputs(store, graph, asm.report)
    groups: Dict[Tuple[str, str], List[ResolveEntry]] = {}
    skipped = 0
    for t in targets:
        current = store.value_cells(graph, t.var)
        for m in match_variable(t, records, ctx):
            if m.fill is None:
                continue
            existing = current.get(m.key)
            if existing is not None and str(existing).strip() != "":
                skipped += 1
                continue
            groups.setdefault((t.var, m.fill.record.graph), []).append(
                ResolveEntry(variable=t.var, key=m.key,
                             sourceCell=m.fill.record.scalar_cell))
    adopted: List[ResolvedCellOut] = []
    failures: List[str] = []
    for (var, source), batch in sorted(groups.items()):
        try:
            adopted.extend(_resolve_batch(store, graph, source, batch))
        except HTTPException as exc:
            failures.append(f"{var}: {exc.detail}")
    return AutofillOut(adopted=adopted, skippedFilled=skipped,
                       failures=failures)


def _filter_fixed_unbound(store, model_graph, report) -> None:
    """Retract ``fixed-unbound`` problems for vars whose value cells
    supply the data — the builder only sees ``promo:value``, not the
    cell store."""
    report.problems[:] = [
        p for p in report.problems
        if not (p.kind == "fixed-unbound" and p.var
                and store.value_cells(model_graph.identifier, p.var))]


@dataclass
class _Assembly:
    """The full instantiate pipeline's intermediate products — shared
    by ``/model`` (report surface), ``/code`` and ``/initial`` (plan
    consumers) so there is exactly one assembly path."""
    store: Any
    model_graph: Any
    library: Optional[str]
    labels: Dict[str, str]
    boundary: Any
    report: Any
    sched: Any
    inc: Any
    cp: Any
    canonicals: Dict[str, Any]
    values: Dict[Tuple[str, str], Dict[str, Any]]
    occurrences: List[Dict[str, Any]]
    cell_source: Dict[Tuple[str, str], Any]
    equations: Dict[str, Any]


def _assemble_instantiation(graph_iri: str, vars: Optional[str],
                            species: Optional[str]) -> _Assembly:
    """Resolve a model artefact end to end: topology collect →
    phantom boundary → memberships/incidence → species distribution →
    occurrence contexts → behaviour binding → schedule → value cells
    → ``plan()`` → structural diagnostics.

    The structural bipartite check needs the *plan* — slot extents,
    role partition and value pins only exist once binding is complete
    — but the report surface is where modelling decisions are made,
    so the assembly always carries it: overdetermined equations and
    underdetermined variables surface in ``/model``'s problem list
    exactly as they do for ``/code``."""
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    library, assignment_graph = _model_dependencies(model_graph, vars)
    nodes, arcs, sub_indices, parents, temporal_types, labels, occurrences = _collect(
        store, model_graph)

    variables, equations, indices, var_labels, canonicals, evaluated = \
        _vars_collect(store, library)
    labels.update(var_labels)
    token_parents, token_kinds = _token_taxonomy(store, model_graph)
    assignments = _assignments_collect(store, assignment_graph, labels)

    # §33 standalone boundary: phantom-close the artefact's declared
    # open arcs — the imagined peers materialize in this view only.
    boundary = _phantom_overlay(
        model_graph, nodes, arcs, assignments, variables, equations,
        labels)

    memberships = resolve(nodes, arcs, sub_indices, parents)
    inc = build(nodes, arcs, memberships, sub_indices)

    # §20 species distribution → bind the species index.  The
    # ?species= param overrides the artefact's usesSpecies pin.
    sg_iri = species or _species_pin(model_graph)
    dist = _species_distribution(store, model_graph, sg_iri)

    # §22 per-occurrence context: each referenced composite resolves
    # its content under the submodel's own pins as re-pointed by the
    # override map; the resulting vars/assignments/species union into
    # the host's scope keyed by IRI.
    occ_ctx, cell_source = _occurrence_contexts(
        store, model_graph, occurrences,
        variables, equations, indices, assignments,
        labels, canonicals, dist, arcs, evaluated=evaluated)
    dist = occ_ctx["dist"]

    species_index = _species_index_iri(store, model_graph) \
        if dist is not None else None
    reaction_index = _reaction_index_iri(store, model_graph) \
        if dist is not None else None

    # Species element labels for the report: the artefact's component
    # label as base, the model's speciesAlias overriding (§20
    # aliasing) — so index element sets render as names, not IRIs.
    if sg_iri:
        sg = resolve_graph(store, sg_iri)
        for c in sg.subjects(RDF.type, PROMO["Component"]):
            lbl = sg.value(c, RDFS.label)
            if lbl is not None:
                labels.setdefault(str(c), str(lbl))
        for c, alias in model_graph.subject_objects(
                PROMO["speciesAlias"]):
            labels[str(c)] = str(alias)

    # Entity-type labels for display.
    for graph in store.resolution_scope(model_graph.identifier):
        g = store.dataset.graph(graph)
        for et in g.subjects(RDF.type, PROMO["EntityType"]):
            lbl = g.value(et, RDFS.label)
            if lbl is not None:
                labels.setdefault(str(et), str(lbl))

    report = build_model(
        nodes, arcs, memberships, sub_indices, indices,
        assignments, variables, equations,
        token_parents, token_kinds,
        species=dist, species_index=species_index,
        reaction_index=reaction_index,
        temporal_types=temporal_types,
        parents=parents,
        occurrence_paths=[o["path"] for o in occurrences],
        drives={et: mechanism_drives(store, model_graph.identifier, et)
                for et in assignments},
        time_integrals={eq_iri for eq_iri, tree in canonicals.items()
                        if is_time_integral(tree)})
    # §20 gesture admissibility — persisted model may predate the save
    # gate or have been written by another client; report violations
    # instead of silently instantiating them.
    for msg in graph_violations(store, model_graph):
        report.problems.append(Problem(
            kind="inadmissible-gesture", message=msg))
    report.problems.extend(occ_ctx["problems"])
    sched = schedule(report)
    for i, scc in enumerate(sched.loops):
        report.problems.append(Problem(
            kind="algebraic-loop",
            message=(f"algebraic loop {i}: "
                     + ", ".join(_frag(q) for _o, _t, q in scc))))
    _filter_fixed_unbound(store, model_graph, report)
    # §20 ν channel: stored value-cell tables keyed (occurrence,
    # var) — the occurrence's own source overlaid by host pins;
    # plan() expands them over each binding's element sets;
    # emitters render them as literals.
    values = {(v.occurrence, v.var): _binding_cells(
                  store, model_graph, cell_source,
                  v.occurrence, v.var)
              for e in report.entity_types for v in e.variables}
    # Value-table problems (bad-fill/fill-conflict) arise at plan()
    # time; the structural bipartite check needs the plan's slot
    # extents and role partition.  Both surface in the shared report.
    cp = plan(report, sched, inc, equations, indices,
              values=values, canonicals=canonicals,
              occurrences=occurrences, variables=variables,
              evaluated=evaluated)
    report.problems.extend(structural_diagnostics(cp))
    # R-DATA-11 mandatory advisory: instantiation-side cells whose
    # resolved-version no longer matches the source data artefact's
    # latest frozen version.  Flagged, never silently updated —
    # corrections propagate only through explicit re-resolve.
    for row in store.stale_value_cells(model_graph):
        report.problems.append(Problem(
            kind="stale-value-reference",
            var=row["variable"],
            message=(f"{_frag(row['variable'])} resolved from data "
                     f"version {row['resolved']} — current is "
                     f"{row['current']}; re-resolve to update")))
    # Same advisory for materialized table surfaces — the
    # interpolated-closure binding shares the R-DATA-11 stamp
    # discipline (ruled 2026-12-30).
    for row in store.stale_table_surfaces(model_graph):
        report.problems.append(Problem(
            kind="stale-surface-reference",
            var=row["variable"],
            message=(f"{_frag(row['variable'])} table surface "
                     f"resolved from data version "
                     f"{row['resolved']} — current is "
                     f"{row['current']}; re-resolve to update")))
    return _Assembly(
        store=store, model_graph=model_graph, library=library,
        labels=labels, boundary=boundary, report=report, sched=sched,
        inc=inc, cp=cp, canonicals=canonicals, values=values,
        occurrences=occurrences, cell_source=cell_source,
        equations=equations)


@router.get("/model", response_model=InstantiationReportOut)
def model_instantiation(
    graph_iri: Optional[str] = Depends(graph_param),
    vars: Optional[str] = None,
    species: Optional[str] = None,
) -> InstantiationReportOut:
    """§19 instantiation report for a model artefact.

    ``graph`` is the model artefact (required); ``vars`` the var/expr
    artefact supplying variables, equations and the assignment graph
    (default: dataset-wide scope + the default assignment graph);
    ``species`` the species artefact supplying the §20 distribution
    vocabulary (optional — without it species indices stay symbolic).

    The report runs the full assembly including ``plan()`` and the
    structural bipartite diagnostics — overdetermined equations and
    underdetermined variables are modelling-stage information, not
    export-time surprises.
    """
    if not graph_iri:
        raise HTTPException(
            status_code=400,
            detail="graph= (model artefact IRI) is required")
    asm = _assemble_instantiation(graph_iri, vars, species)
    store, model_graph = asm.store, asm.model_graph
    report, sched, inc = asm.report, asm.sched, asm.inc
    labels, boundary = asm.labels, asm.boundary
    canonicals, values = asm.canonicals, asm.values

    return InstantiationReportOut(
        model=str(model_graph.identifier),
        vars_graph=asm.library,
        indices=report.indices,
        node_alignments=report.node_alignments,
        entity_types=[EntityInstantiationOut(
            entity_type=e.entity_type,
            nodes=e.nodes,
            occurrence=e.occurrence,
            has_assignment=e.has_assignment,
            closed=e.closed,
            state_variables=list(e.state_variables),
            outputs=e.outputs,
            variables=[VarBindingOut(
                var=v.var, role=v.role, binding=v.binding,
                instance=v.instance, indices=v.indices,
                matrix=v.matrix, value=v.value,
                values=values.get((v.occurrence, v.var)) or {})
                for v in e.variables],
            equations=[EqBindingOut(
                equation=q.equation, lhs=q.lhs, inputs=q.inputs, constraint=q.constraint)
                for q in e.equations],
            initial_equations=[EqBindingOut(
                equation=q.equation, lhs=q.lhs, inputs=q.inputs, constraint=q.constraint)
                for q in e.initial_equations])
            for e in report.entity_types],
        ports=[PortBindingOut(
            node=p.node, var=p.var, status=p.status,
            arc=p.arc, peer_node=p.peer_node, peer_var=p.peer_var,
            element=p.element,
            candidates=[list(c) for c in p.candidates])
            for p in report.ports],
        boundary=boundary,
        incidence=_incidence_out(inc, labels),
        schedule=ScheduleOut(
            levels=[[SchedBlockOut(
                entity_type=b.entity_type, equation=b.equation,
                lhs=b.lhs, loop=b.loop, occurrence=b.occurrence)
                for b in lvl]
                for lvl in sched.levels],
            loops=[list(scc) for scc in sched.loops]),
        problems=[_problem_out(p) for p in report.problems],
        ic_needs=_ic_needs(
            report, canonicals,
            {q.lhs for q in asm.equations.values()
             if is_initialise_class(q.equation_class)},
            lambda v, occ: bool(values.get((occ, v)))),
        labels=labels,
    )


def _code_space(store, vars_graph: Optional[str]) -> CompileSpace:
    """A CompileSpace over the var/expr scope for RHS rendering —
    every variable's network is accessible so unqualified labels
    resolve."""
    ctx = scoped_context(store, vars_graph)
    variables = ctx.variables()
    return CompileSpace(
        variables, ctx.indices(),
        variable_definition_network="",
        expression_definition_network="",
        accessible_networks={v.network for v in variables.values()},
        network_tree=ctx.tree())


def _plan_for(graph_iri: str, vars: Optional[str],
              species: Optional[str]) -> Tuple:
    """The shared ``/code`` + ``/initial`` assembly: resolve the
    model artefact, build the instantiation report and schedule, then
    ``plan()`` lowers them (with stored value cells and canonical RHS
    trees) to a ``CodePlan``.  Returns ``(cp, report, store)``.

    Delegates to ``_assemble_instantiation`` — one assembly path for
    the report surface (``/model``) and the plan consumers alike."""
    asm = _assemble_instantiation(graph_iri, vars, species)
    return asm.cp, asm.report, asm.store


def _pinned_plan(store, instantiation: str):
    """Replay a persisted ``promo:Instantiation``'s plan — the
    ``?instantiation=`` path of ``/code``, ``/initial`` and
    ``/code/export``.

    The artefact graph holds ``promo:plan`` JSON on its identifier
    subject; a ``#occ_N`` fragment names the nested sub-instantiation
    persisted by ``save_instantiation`` (its own plan, pins and
    overrides — replays the submodel's contribution standalone).
    Returns ``(cp, problems, pin)``: the deserialised ``CodePlan``,
    the recorded problem kinds, and the ``usesLibrary`` pin the
    plan was computed against (the emitter's var/expr scope).
    """
    # The artefact IRI itself carries '#' (``{model}#instantiation_…``)
    # and sub-plan subjects extend it (``…#occ_0``), so the graph IRI
    # is found by peeling trailing fragments until ``promo:plan``
    # turns up on the subject.
    subj = URIRef(instantiation)
    g = raw = None
    cand = instantiation
    while True:
        gg = store.dataset.graph(URIRef(cand))
        raw = (gg.value(subj, PROMO["plan"])
               or gg.value(URIRef(cand), PROMO["plan"]))
        if raw is not None:
            g = gg
            subj = (subj if gg.value(subj, PROMO["plan"]) is not None
                    else URIRef(cand))
            break
        if "#" not in cand:
            break
        cand = cand.rsplit("#", 1)[0]
    if g is None:
        raise HTTPException(
            status_code=404,
            detail=f"{instantiation} is not a promo:Instantiation artefact")
    raw_problems = (g.value(subj, PROMO["problems"])
                    or g.value(g.identifier, PROMO["problems"]))
    problems = (json.loads(str(raw_problems))
                if raw_problems is not None else [])
    pin = g.value(subj, PROMO["usesLibrary"]) or g.value(
        g.identifier, PROMO["usesLibrary"])
    return (code_plan_from_dict(json.loads(str(raw))), problems,
            str(pin) if pin is not None else None)


_EMITTERS = {"python": emit_python, "julia": emit_julia,
             "matlab": emit_matlab, "data": emit_data}


@router.get("/code", response_model=CodeOut)
def model_code(
    graph_iri: Optional[str] = Depends(graph_param),
    vars: Optional[str] = None,
    target: str = "python",
    species: Optional[str] = None,
    instantiation: Optional[str] = None,
) -> CodeOut:
    """§19 codegen: emit the model's derivative function.

    Same assembly as ``/model`` (report + schedule + incidence),
    then ``plan()`` lowers it to a ``CodePlan`` and the target
    emitter renders the source.  ``target`` is ``python`` or
    ``julia`` (matlab pending).

    ``instantiation=<artefact-iri>`` replays a *pinned*
    ``promo:Instantiation`` plan instead of recomputing — the
    var/expr scope comes from the artefact's ``usesLibrary`` pin
    (``?vars=`` still overrides)."""
    if not graph_iri and not instantiation:
        raise HTTPException(
            status_code=400,
            detail="graph= or instantiation= is required")
    if target not in _EMITTERS:
        raise HTTPException(
            status_code=400,
            detail="target must be one of %s" % sorted(_EMITTERS))
    if instantiation:
        store = get_store()
        cp, problems, pin = _pinned_plan(store, instantiation)
        try:
            source = _EMITTERS[target](
                cp, _code_space(store, vars or pin))
        except (ParseError, VarError) as e:
            return CodeOut(ok=False, target=target, error=str(e),
                           problems=problems)
        return CodeOut(ok=True, target=target, source=source,
                       problems=problems)
    cp, report, store = _plan_for(graph_iri, vars, species)
    try:
        source = _EMITTERS[target](cp, _code_space(store, vars))
    except (ParseError, VarError) as e:
        return CodeOut(ok=False, target=target, error=str(e),
                       problems=[p.kind for p in report.problems])
    return CodeOut(ok=True, target=target, source=source,
                   problems=[p.kind for p in report.problems])


_MDV_DIR = (Path(__file__).resolve().parents[2]
            / "runtime" / "matlab" / "@MultiDimVar")

_GENERATED_MARKER = """\
GENERATED — do not edit.
Every file under generated/ is re-emitted on each export and the
whole directory may be deleted: it reproduces from the model
artefact via POST /api/instantiate/code/export (or the /code/bundle
zip, which carries the same file set).
"""


def _plan_and_name(
    name: Optional[str],
    graph_iri: Optional[str],
    vars: Optional[str],
    species: Optional[str],
    instantiation: Optional[str],
):
    """Shared plan + artefact-name resolution for the code-bundle
    sinks (zip download and project-dir export).  Returns
    ``(cp, problems, store, scope_vars, safe)``."""
    if not graph_iri and not instantiation:
        raise HTTPException(
            status_code=400,
            detail="graph= or instantiation= is required")
    if instantiation:
        store = get_store()
        cp, problems, pin = _pinned_plan(store, instantiation)
        scope_vars = vars or pin
    else:
        cp, report, store = _plan_for(graph_iri, vars, species)
        problems = [p.kind for p in report.problems]
        scope_vars = vars
    if not name:
        src = graph_iri or instantiation or "model"
        ref = URIRef(src)
        g = store.dataset.get_context(ref)
        lbl = g.value(ref, RDFS.label)
        name = str(lbl) if lbl else src.rstrip("/").rsplit("/", 1)[-1]
    safe = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not safe or not safe[0].isalpha():
        safe = "m_" + safe
    return cp, problems, store, scope_vars, safe


#: Source-file extension per codegen target — the bundle names the
#: emitted file ``<safe>.<ext>``.
_EXT = {"python": "py", "julia": "jl", "matlab": "m", "data": "json"}


def _bundle_files(safe: str, cp: CodePlan, space: CompileSpace,
                  target: str = "matlab") -> Dict[str, bytes]:
    """The model directory as ``{relpath: bytes}`` — served as a zip
    by ``/code/bundle`` or written into the mounted data dir by
    ``/code/export``.

    ``<safe>/<safe>.<ext>`` is the emitted source (matlab gets the
    dispatcher renamed to the model — no filename-mismatch warning)
    plus ``model_data.json``.  Matlab additionally carries the
    ``run.m`` driver and a shared ``@MultiDimVar`` copy one level up;
    python carries ``run.py`` and ``run_python.sh`` (a dependency-
    resolving launcher that works from any cwd)."""
    if target == "data":
        return {"%s/model_data.json" % safe:
                emit_data(cp, space).encode()}
    src = (emit_matlab(cp, space, function_name=safe)
           if target == "matlab"
           else _EMITTERS[target](cp, space))
    files = {
        "%s/%s.%s" % (safe, safe, _EXT[target]): src.encode(),
        "%s/model_data.json" % safe: emit_data(cp, space).encode(),
    }
    if target == "python":
        # ready-to-run too: run.py driver + run_python.sh, a shell
        # bootstrap that resolves numpy/scipy (uv → system → .venv)
        # and works from any cwd.
        files["%s/run.py" % safe] = python_run_script(safe, cp).encode()
        files["%s/run_python.sh" % safe] = python_shell_script().encode()
    if target == "julia":
        # ready-to-run: run.jl + run_julia.sh + Project.toml — run.jl
        # activates and instantiates the declared env on first use.
        files["%s/Project.toml" % safe] = julia_project(src).encode()
        files["%s/run.jl" % safe] = julia_run_script(safe, cp).encode()
        files["%s/run_julia.sh" % safe] = julia_shell_script().encode()
    if target == "matlab":
        files["%s/run.m" % safe] = matlab_run_script(safe, cp).encode()
        for f in sorted(_MDV_DIR.glob("*.m")):
            files["@MultiDimVar/%s" % f.name] = f.read_bytes()
    return files


def _check_target(target: str) -> str:
    if target not in _EMITTERS:
        raise HTTPException(
            status_code=400,
            detail="target must be one of %s" % sorted(_EMITTERS))
    return target


@router.get("/code/bundle")
def code_bundle(
    name: Optional[str] = None,
    graph_iri: Optional[str] = Depends(graph_param),
    vars: Optional[str] = None,
    species: Optional[str] = None,
    instantiation: Optional[str] = None,
    target: str = "matlab",
) -> Response:
    """A model directory, zipped — the ``_bundle_files`` set for
    ``target`` delivered over HTTP.  Unpack anywhere.  Matlab,
    python and julia are ready-to-run (``run.m`` + ``@MultiDimVar``,
    ``run.py`` + ``run_python.sh``, ``run.jl`` + ``run_julia.sh`` +
    ``Project.toml``).

    ``name`` defaults to the artefact's rdfs:label — the zip and the
    dispatcher are then named like the catalogue line (``test_01``)."""
    target = _check_target(target)
    cp, problems, store, scope_vars, safe = _plan_and_name(
        name, graph_iri, vars, species, instantiation)
    try:
        files = _bundle_files(safe, cp, _code_space(store, scope_vars),
                              target)
    except (ParseError, VarError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in files.items():
            # writestr stamps 0600 by default — a distributed bundle
            # wants the conventional 0644 after unzip.
            zi = zipfile.ZipInfo(path, date_time=datetime.now().timetuple()[:6])
            zi.external_attr = (0o755 if path.endswith(".sh")
                                else 0o644) << 16
            z.writestr(zi, data)
    headers = {"Content-Disposition":
               'attachment; filename="%s.zip"' % safe}
    if problems:
        headers["X-ProMo-Problems"] = json.dumps(problems)
    return Response(content=buf.getvalue(),
                    media_type="application/zip", headers=headers)


@router.post("/code/export", response_model=ExportOut)
def code_export(
    name: Optional[str] = None,
    graph_iri: Optional[str] = Depends(graph_param),
    vars: Optional[str] = None,
    species: Optional[str] = None,
    instantiation: Optional[str] = None,
    target: str = "matlab",
) -> ExportOut:
    """Write the same ``_bundle_files`` set into the mounted data
    dir: ``<PROMO_DATA_DIR>/generated/<name>/…`` plus a shared
    ``generated/@MultiDimVar/`` — the Docker-volume delivery channel
    (the browser zip needs no writable mount; this one does).

    POST because it mutates the host filesystem — it writes no
    triples, so it is exempt from dirty tracking.  ``generated/`` is
    a pure re-emission target: files may be wiped on each export, a
    ``_GENERATED`` marker tells the user not to hand-edit."""
    target = _check_target(target)
    cp, problems, store, scope_vars, safe = _plan_and_name(
        name, graph_iri, vars, species, instantiation)
    try:
        files = _bundle_files(safe, cp, _code_space(store, scope_vars),
                              target)
    except (ParseError, VarError) as e:
        return ExportOut(ok=False, error=str(e), problems=problems)
    gen = get_data_dir() / "generated"
    try:
        (gen / "_GENERATED.txt").parent.mkdir(parents=True,
                                             exist_ok=True)
        (gen / "_GENERATED.txt").write_text(_GENERATED_MARKER)
        for rel, data in files.items():
            p = gen / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            if rel.endswith(".sh"):
                p.chmod(0o755)
    except OSError as e:
        return ExportOut(ok=False, error=str(e), problems=problems)
    return ExportOut(ok=True, target=target, dir=str(gen.resolve()),
                     files=sorted(files), problems=problems)


@router.post("/initial", response_model=InitialOut)
def model_initial(
    body: InitialIn,
    graph_iri: Optional[str] = Depends(graph_param),
    vars: Optional[str] = None,
    species: Optional[str] = None,
    instantiation: Optional[str] = None,
) -> InitialOut:
    """§19 t=0 solve, in-service: plan as for ``/code``, emit the
    python module, exec it and call ``initial(par, steady_state)``.

    ``par`` keys are emitted names — parameter slots plus
    ``ic0_<name>`` for par-pinned ICs (value-cell literals and
    ``initialise`` equations need nothing).  ``steady_state=true``
    releases the state pins and solves ``der = 0`` for the states.  The
    response echoes ``par_needed`` so callers can see which keys the
    module reads.

    ``instantiation=<artefact-iri>`` replays a *pinned*
    ``promo:Instantiation`` plan instead of recomputing."""
    if not graph_iri and not instantiation:
        raise HTTPException(
            status_code=400,
            detail="graph= or instantiation= is required")
    if instantiation:
        store = get_store()
        cp, problems, pin = _pinned_plan(store, instantiation)
        emit_scope = vars or pin
    else:
        cp, report, store = _plan_for(graph_iri, vars, species)
        problems = [p.kind for p in report.problems]
        emit_scope = vars
    par_needed = [
        p.name or inst_name(p.instance)
        for p in cp.params + cp.inputs
        if not (p.kind == "constant" and p.value is not None)
        and p.values is None]
    if not body.steady_state:
        # steady-state releases the pins — the emitted module never
        # touches ic0_ keys in that branch.
        par_needed += [
            "ic0_%s" % (s.name or inst_name(s.instance))
            for s in cp.states if s.ic_source == "par"]
    try:
        source = emit_python(cp, _code_space(store, emit_scope))
    except (ParseError, VarError) as e:
        return InitialOut(ok=False, steady_state=body.steady_state,
                          par_needed=par_needed,
                          error=str(e), problems=problems)
    missing = [k for k in par_needed if k not in body.par]
    if missing:
        return InitialOut(ok=False, steady_state=body.steady_state,
                          par_needed=par_needed,
                          error="missing par values: %s"
                                % ", ".join(missing),
                          problems=problems)
    try:
        # the data/code split: emitted python references _DATA — inject
        # it so no model_data.json file is needed server-side.
        mod: Dict[str, Any] = {"_DATA": json.loads(
            emit_data(cp, _code_space(store, emit_scope)))}
        exec(source, mod)
        par = {k: np.atleast_1d(np.asarray(v, dtype=float))
               for k, v in body.par.items()}
        y0 = np.atleast_1d(
            mod["initial"](par, steady_state=body.steady_state))
    except Exception as e:  # numeric/par errors → diagnostic payload
        return InitialOut(ok=False, steady_state=body.steady_state,
                          par_needed=par_needed,
                          error="%s: %s" % (type(e).__name__, e),
                          problems=problems)
    states = [{
        "name": s.name or inst_name(s.instance),
        "var": s.var, "entity_type": s.entity_type,
        "values": [float(x) for x in np.atleast_1d(
            y0[s.offset:s.offset + s.size])]}
        for s in cp.states]
    return InitialOut(ok=True, y0=[float(x) for x in y0],
                      states=states, par_needed=par_needed,
                      steady_state=body.steady_state,
                      problems=problems)


# ---------------------------------------------------------------------------
# Instantiation artefact — the computed CodePlan, persisted
# ---------------------------------------------------------------------------
#
# The report+plan were computed-on-demand like the §15/§16 resolvers;
# codegen that consumes a *pinned* instantiation needs them as an
# artefact.  A promo:Instantiation graph stamps generatedFrom → model
# plus the ontology/library/species pins the plan was computed against,
# and carries the serialised plan as a promo:plan JSON literal.


class InstantiationSaveIn(BaseModel):
    """Body for POST /instantiations."""

    iri: Optional[str] = None        # artefact graph IRI; minted if absent
    label: Optional[str] = None
    vars: Optional[str] = None
    species: Optional[str] = None


class InstantiationSaveOut(BaseModel):
    iri: str
    generated_from: str
    problems: List[str] = Field(default_factory=list)


class InstantiationPlanOut(BaseModel):
    iri: str
    generated_from: Optional[str] = None
    uses: List[str] = Field(default_factory=list)
    plan: Optional[Dict[str, Any]] = None


@router.post("/instantiations", response_model=InstantiationSaveOut)
def save_instantiation(
    body: InstantiationSaveIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> InstantiationSaveOut:
    """Compute the §19 report+plan for a model and persist the plan as
    a ``promo:Instantiation`` artefact graph.

    The artefact carries the full pin set the plan was computed against
    (ontology, library, assignment, species) plus ``generatedFrom`` —
    so a pinned plan is replayable and auditable, not a recomputation.
    """
    if not graph_iri:
        raise HTTPException(
            status_code=400,
            detail="graph= (model artefact IRI) is required")
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    cp, report, _ = _plan_for(graph_iri, body.vars, body.species)

    model_iri = model_graph.identifier
    iri = body.iri or (
        f"{model_iri}#instantiation_"
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}")
    if len(store.dataset.graph(URIRef(iri))):
        raise HTTPException(
            status_code=409, detail=f"artefact {iri} already exists")

    def _pins(pred: str) -> List[URIRef]:
        return [o for o in model_graph.objects(model_iri, PROMO[pred])
                if isinstance(o, URIRef)]

    store.create_artefact_graph(
        iri, "instantiation",
        label=body.label or f"instantiation of {model_iri}",
        uses=_pins("usesOntology"),
        uses_library=_pins("usesLibrary"),
        uses_assignment=_pins("usesAssignment"),
        uses_species=_pins("usesSpecies"))
    g = store.dataset.graph(URIRef(iri))
    g.add((URIRef(iri), PROMO["generatedFrom"], model_iri))
    g.set((URIRef(iri), PROMO["plan"],
           Literal(json.dumps(asdict(cp)))))
    g.set((URIRef(iri), PROMO["computedAt"],
           Literal(datetime.now(timezone.utc).isoformat())))
    g.set((URIRef(iri), PROMO["problems"],
           Literal(json.dumps([p.kind for p in report.problems]))))

    # §22 nested sub-plans: one promo:Instantiation per referenced-
    # composite occurrence — provenance (instantiates + the effective
    # pins + overrides) plus the sliced plan, so the submodel's
    # contribution replays standalone and audits against its pins.
    for i, occ in enumerate(cp.occurrences):
        sub_iri = URIRef(f"{iri}#occ_{i}")
        g.add((URIRef(iri), PROMO["hasSubPlan"], sub_iri))
        g.add((sub_iri, RDF.type, PROMO["Instantiation"]))
        g.set((sub_iri, PROMO["occurrencePath"],
               Literal(occ["path"])))
        if occ.get("refersTo"):
            g.add((sub_iri, PROMO["instantiates"],
                   URIRef(occ["refersTo"])))
        if occ.get("overrides"):
            g.set((sub_iri, PROMO["overrides"],
                   Literal(json.dumps(occ["overrides"]))))
        pins = occ.get("pins") or {}
        for key, pred in (("library", "usesLibrary"),
                          ("assignment", "usesAssignment"),
                          ("species", "usesSpecies"),
                          ("values", "usesValues")):
            if pins.get(key):
                g.add((sub_iri, PROMO[pred], URIRef(pins[key])))
        g.set((sub_iri, PROMO["plan"],
               Literal(json.dumps(
                   asdict(sub_plan_slice(cp, occ["path"]))))))

    return InstantiationSaveOut(
        iri=iri, generated_from=str(model_iri),
        problems=[p.kind for p in report.problems])


@router.get("/instantiation-plan", response_model=InstantiationPlanOut)
def instantiation_plan(
    iri: str,
) -> InstantiationPlanOut:
    """Read a persisted ``promo:Instantiation`` artefact's plan back."""
    store = get_store()
    g = resolve_graph(store, iri)
    subj = g.identifier
    if (subj, RDF.type, PROMO["Instantiation"]) not in g:
        raise HTTPException(
            status_code=404,
            detail=f"{iri} is not a promo:Instantiation artefact")
    raw = g.value(subj, PROMO["plan"])
    return InstantiationPlanOut(
        iri=iri,
        generated_from=(str(g.value(subj, PROMO["generatedFrom"]))
                        if g.value(subj, PROMO["generatedFrom"]) else None),
        uses=[str(o) for o in g.objects(subj, PROMO["usesOntology"])],
        plan=json.loads(str(raw)) if raw is not None else None)


class EntityVariableOut(BaseModel):
    """One fixable variable of an entity type (the modeller's
    fix-marking picker list)."""

    var: str
    label: str = ""
    role: str = ""          # state|port|instantiated|defined|input


@router.get("/entity-variables", response_model=List[EntityVariableOut])
def entity_variables(
    entity_type: str,
    graph_iri: Optional[str] = Depends(graph_param),
    vars: Optional[str] = None,
) -> List[EntityVariableOut]:
    """The variables an entity type's assignment mentions — the
    candidate set for ``promo:fix`` marks in the modeller.

    Same resolution scope as ``/model``: the model artefact's pins
    (or ``?vars=`` override) supply the var/expr + assignment graphs.
    """
    store = get_store()
    model_graph = resolve_graph(store, graph_iri)
    library, assignment_graph = _model_dependencies(model_graph, vars)
    variables, equations, _idx, var_labels, _c, _ev = _vars_collect(
        store, library)
    assignments = _assignments_collect(
        store, assignment_graph, var_labels)
    asg = assignments.get(entity_type)
    if asg is None:
        return []

    ordered: List[str] = []
    seen: Set[str] = set()

    def _add(v: Optional[str], role: str, roles: Dict[str, str]) -> None:
        if v and v not in seen:
            seen.add(v)
            ordered.append(v)
            roles[v] = role

    roles: Dict[str, str] = {}
    for eq_iri in asg.sequence:
        eq = equations.get(eq_iri)
        if eq is None:
            continue
        _add(eq.lhs, "defined", roles)
        for v in eq.inputs:
            _add(v, "input", roles)
    for sv in asg.state_variables:
        _add(sv, "state", roles)
    for v in asg.instantiated:
        roles[v] = "instantiated"
        if v not in seen:
            seen.add(v)
            ordered.append(v)
    for v in asg.ports:
        roles[v] = "port"
        if v not in seen:
            seen.add(v)
            ordered.append(v)

    return [EntityVariableOut(
        var=v,
        label=var_labels.get(v, ""),
        role=roles[v]) for v in ordered]
