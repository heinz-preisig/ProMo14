"""Behaviour linker service — entity behaviour assignments.

Endpoints backing the behaviour linker
(``docs/behaviour-linker-design-discussion.md`` §8/§13):

- ``GET  /context``     — entity types, equations and variables of the
                          scoped var/expr graph, for the picker UI.
- ``POST /evaluate``    — run the closure engine on a selection and
                          return the full status report (drives the
                          UI's pick-by-pick feedback loop).
- ``POST /move``       — apply a §21 move (pick/exchange, delete,
                          mark/unmark, reorder, pick/unpick base) and
                          return the re-closed selection + report —
                          the UI's only mutation channel.
- ``GET  /assignment``  — read the stored assignment for an entity type.
- ``PUT  /assignment``  — re-close then persist a selection as the
                          entity type's assignment artefact (§13): an
                          ``rdf:List`` equation sequence plus
                          state/port/instantiated/output role
                          predicates in an ``Assignment`` graph.
- ``DELETE /assignment``— drop an entity type's assignment.

The assignment artefact lives in a derived named graph
``{var/expr graph}/assignments`` (``promo:Assignment`` type), created
lazily on first write and pinned to the graph's resolution scope.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from rdflib import BNode, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import RDF, RDFS, XSD

from backend.core.graph_store import PROMO, get_store
from backend.core.iri import assignment_iri, assignments_graph_iri
from backend.equation.compile_space import BOUND_KINDS, CompileSpace
from backend.equation.document import _rhs_latex, _var_symbol
from backend.core.deps import editable_param, graph_param
from backend.ontology.rdf_context import scoped_context

from .closure import (
    EquationInfo,
    Selection,
    apply_move,
    evaluate,
)

router = APIRouter()

# Default home for assignments when no var/expr graph is scoped
# (legacy single-graph mode, where variables live in the ontology).
DEFAULT_ASSIGNMENT_GRAPH = "https://w3id.org/promo/assignments"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class EntityTypeOut(BaseModel):
    iri: str
    label: str
    branch: str = ""
    parent: Optional[str] = None
    scale_values: List[str] = Field(default_factory=list)


class EquationOut(BaseModel):
    iri: str
    internal_id: Optional[str] = None
    lhs: str
    lhs_latex: Optional[str] = None
    rhs: str = ""
    rhs_latex: Optional[str] = None
    equation_class: Optional[str] = None
    lhs_class: Optional[str] = None
    network: Optional[str] = None
    incidence: List[str] = Field(default_factory=list)


class VariableOut(BaseModel):
    iri: str
    label: str
    network: str = "root"
    type: str = ""                        # derived kind tag (§24)
    port_variable: bool = False
    tokens: List[str] = Field(default_factory=list)


class BehaviourContextResponse(BaseModel):
    entity_types: List[EntityTypeOut] = Field(default_factory=list)
    equations: List[EquationOut] = Field(default_factory=list)
    variables: List[VariableOut] = Field(default_factory=list)


class SelectionIn(BaseModel):
    """The user's current assignment state for one entity type."""

    entity_type: str
    sequence: List[str] = Field(default_factory=list)
    base_equation: Optional[str] = None
    #: declared state vars — one per conserved content; empty means
    #: "derive from base_equation's lhs" (single-state legacy)
    state_variables: List[str] = Field(default_factory=list)
    instantiated: List[str] = Field(default_factory=list)
    ports: List[str] = Field(default_factory=list)
    outputs: List[str] = Field(default_factory=list)


class MoveIn(SelectionIn):
    """A §21 move over a posted selection."""

    kind: str
    variable: Optional[str] = None
    equation: Optional[str] = None
    role: Optional[str] = None


class AssignmentOut(BaseModel):
    entity_type: str
    sequence: List[str] = Field(default_factory=list)
    base_equation: Optional[str] = None
    #: state vars — one per conserved content on the entity
    #: (mass, momentum, energy…).  Multi-valued; the base equation's
    #: lhs is the primary state, extras are declared explicitly.
    state_variables: List[str] = Field(default_factory=list)
    instantiated: List[str] = Field(default_factory=list)
    ports: List[str] = Field(default_factory=list)
    outputs: List[str] = Field(default_factory=list)
    closed: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _collect(ctx):
    """Flatten the scoped context into the engine's input structures.

    Also derives the auto-instantiated set: variables that are
    instantiation endpoints by nature — bound-value classes
    (``BOUND_KINDS``: constant/parameter) or carrying a
    pre-bound ``promo:value``.  The engine treats them as resolved
    without an explicit marking (hint/binding pattern).
    """
    variables: Dict[str, object] = {}
    equations: Dict[str, EquationInfo] = {}
    auto: set = set()
    for iri, var in ctx.variables().items():
        variables[iri] = var
        if (getattr(var, "type", None) in BOUND_KINDS
                or getattr(var, "value", None) is not None):
            auto.add(iri)
        for eq in getattr(var, "equations", {}).values():
            equations[eq["iri"]] = EquationInfo(
                iri=eq["iri"],
                lhs=eq["lhs"],
                lhs_class=getattr(var, "type", ""),
                incidence=list(eq.get("incidence_list") or []),
                time_integral=bool(eq.get("time_integral")),
            )
    return variables, equations, auto


def _coupling_requirements(variables, equations, selection,
                           auto) -> List[dict]:
    """The effort side of the network coupling (symmetric to R-INS-15).

    For every flow-typed variable declared a port, walk the definers
    of that flow — the transport chain living in the neighbouring
    event-dynamic systems — and collect what they consume: those are
    the effort variables THIS entity must supply for the neighbours'
    flow calculations.  Pure advisory: nothing enters the sequence;
    the user marks the relevant ones as outputs, and the output
    demand then pulls the computing chain.

    Walk is transitive through flow definers (a flow may depend on
    another flow), stops at other flows (their own requirements
    surface via their own port mark), and skips variables already
    supplied inside (defined in the sequence, instantiated, auto)
    or already demanded as output.
    """
    boundary = {iri for iri, v in variables.items()
                if getattr(v, "type", None) == "flow"}
    defined = {eq.lhs for eq in equations.values()
               if eq.iri in selection.sequence}
    supplied = set(selection.instantiated) | set(auto) | defined
    demanded = set(selection.outputs) | set(selection.state_variables)

    def walk(flow_var, acc, visited):
        for eq in equations.values():
            if eq.lhs != flow_var:
                continue
            for inc in eq.incidence:
                if inc not in variables or inc in visited:
                    continue
                visited.add(inc)
                if inc in boundary:
                    walk(inc, acc, visited)     # recurse the chain
                else:
                    acc.setdefault(inc, set()).add(flow_var)

    out: List[dict] = []
    for port in sorted(set(selection.ports) & boundary):
        acc: Dict[str, set] = {}
        walk(port, acc, {port})
        for var in sorted(acc):
            if var in supplied or var in demanded:
                continue
            out.append({"variable": var,
                        "required_by": sorted(acc[var])})
    # merge duplicate variables arising from distinct port flows
    merged: Dict[str, set] = {}
    for item in out:
        merged.setdefault(item["variable"], set()).update(
            item["required_by"])
    return [{"variable": var, "required_by": sorted(reqs)}
            for var, reqs in sorted(merged.items())]


def _labels(variables, equations) -> Dict[str, str]:
    """Display labels for every IRI the report can mention."""
    labels: Dict[str, str] = {}
    for iri, var in variables.items():
        labels[iri] = getattr(var, "label", iri)
    for iri, eq in equations.items():
        labels[iri] = iri
    return labels


def _assignment_graph_iri(store, graph_iri: Optional[str]) -> str:
    """The derived assignment artefact for a var/expr graph — or the
    graph itself when ``graph_iri`` already names an ``Assignment``
    artefact (e.g. the hub reopening a saved ``…/assignments`` line;
    deriving again would nest ``…/assignments/assignments``).
    """
    if graph_iri:
        iri = URIRef(graph_iri)
        if (iri, RDF.type, PROMO["Assignment"]) in store.dataset.graph(iri):
            return graph_iri
        return assignments_graph_iri(graph_iri)
    return DEFAULT_ASSIGNMENT_GRAPH


def _assignment_res(store, graph_iri: Optional[str],
                    entity_type: str) -> URIRef:
    return assignment_iri(
        _assignment_graph_iri(store, graph_iri), entity_type)


def _assignment_graph(store, graph_iri: Optional[str]):
    """The assignment artefact graph, created on first use."""
    iri = _assignment_graph_iri(store, graph_iri)
    g = store.dataset.graph(URIRef(iri))
    if not len(g):
        if graph_iri:
            source = URIRef(graph_iri)
            source_graph = store.dataset.graph(source)
            ontologies = [
                str(i) for i in source_graph.objects(
                    source, PROMO["usesOntology"]
                )
            ]
            libraries = [graph_iri]
        else:
            ontologies = [str(store.ONTOLOGY_GRAPH_IRI)]
            libraries = []
        store.create_artefact_graph(
            iri, "Assignment", uses=ontologies, uses_library=libraries
        )
        g = store.dataset.graph(URIRef(iri))
    return g


def _drop_list(graph, head) -> None:
    """Remove every cons cell of an rdf:List (they are bnodes — a plain
    ``remove`` on the head would leave the tail orphaned)."""
    while isinstance(head, BNode):
        nxt = graph.value(head, RDF.rest)
        graph.remove((head, None, None))
        head = nxt


def _read_assignment(graph, res: URIRef) -> Optional[AssignmentOut]:
    if (res, RDF.type, PROMO["BehaviourAssignment"]) not in graph:
        return None
    head = graph.value(res, PROMO["hasEquationSequence"])
    sequence = [str(i) for i in Collection(graph, head)] if head else []
    base = graph.value(res, PROMO["hasBaseEquation"])
    states = [str(s) for s in
              graph.objects(res, PROMO["hasStateVariable"])]
    closed = graph.value(res, PROMO["closed"])
    return AssignmentOut(
        entity_type=str(graph.value(res, PROMO["forEntityType"]) or ""),
        sequence=sequence,
        base_equation=str(base) if base else None,
        state_variables=states,
        instantiated=[str(v) for v in
                      graph.objects(res, PROMO["hasInstantiatedVariable"])],
        ports=[str(v) for v in
               graph.objects(res, PROMO["hasPortVariable"])],
        outputs=[str(v) for v in
                 graph.objects(res, PROMO["hasOutputVariable"])],
        closed=bool(closed) if closed is not None else False,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/context", response_model=BehaviourContextResponse)
def context_endpoint(
    graph_iri: Optional[str] = Depends(graph_param),
) -> BehaviourContextResponse:
    """Entity types plus the scoped var/expr graph for the picker UI."""
    store = get_store()
    ctx = scoped_context(store, graph_iri)
    variables, equations, _auto = _collect(ctx)

    entity_types = []
    for et in ctx.entity_types():
        scale_values = [str(sv) for sv in ctx.graph.objects(
            URIRef(et["iri"]), PROMO["hasScaleValue"])]
        entity_types.append(EntityTypeOut(
            iri=et["iri"], label=et["label"], branch=et["branch"],
            parent=et.get("parent"), scale_values=scale_values))

    # Symbol rendering only needs index aliases — same CompileSpace
    # shortcut as document.build_document.
    space = CompileSpace(
        ctx.variables(), ctx.indices(),
        variable_definition_network="",
        expression_definition_network="",
    )

    return BehaviourContextResponse(
        entity_types=entity_types,
        equations=[EquationOut(
            iri=e["iri"],
            internal_id=e.get("internal_id"),
            lhs=e["lhs"],
            lhs_latex=_var_symbol(var, space),
            rhs=e.get("rhs") or "",
            rhs_latex=_rhs_latex(e, var, ctx),
            equation_class=e.get("equation_class"),
            lhs_class=getattr(var, "type", ""),
            network=e.get("network"),
            incidence=list(e.get("incidence_list") or []),
        ) for iri, var in ctx.variables().items()
          for e in getattr(var, "equations", {}).values()],
        variables=[VariableOut(
            iri=iri,
            label=getattr(v, "label", iri),
            network=getattr(v, "network", "root"),
            type=getattr(v, "type", ""),
            port_variable=getattr(v, "port_variable", False),
            tokens=list(getattr(v, "tokens", []) or []),
        ) for iri, v in variables.items()],
    )


def _to_engine(selection: SelectionIn) -> Selection:
    return Selection(
        sequence=list(selection.sequence),
        base_equation=selection.base_equation,
        instantiated=set(selection.instantiated),
        ports=set(selection.ports),
        outputs=set(selection.outputs),
        state_variables=set(selection.state_variables),
    )


def _from_engine(sel: Selection, entity_type: str,
                 state_variables: Optional[List[str]] = None,
                 closed: bool = False) -> AssignmentOut:
    return AssignmentOut(
        entity_type=entity_type,
        sequence=list(sel.sequence),
        base_equation=sel.base_equation,
        state_variables=list(state_variables or []),
        instantiated=sorted(sel.instantiated),
        ports=sorted(sel.ports),
        outputs=sorted(sel.outputs),
        closed=closed,
    )


@router.post("/evaluate")
def evaluate_endpoint(
    selection: SelectionIn,
    graph_iri: Optional[str] = Depends(graph_param),
) -> dict:
    """Evaluate a selection — read-only; the mutation channel is
    ``POST /move``."""
    store = get_store()
    ctx = scoped_context(store, graph_iri)
    variables, equations, auto = _collect(ctx)
    eng = _to_engine(selection)
    report = evaluate(equations, eng, auto_instantiated=auto)
    out = asdict(report)
    out["labels"] = _labels(variables, equations)
    out["coupling_requirements"] = _coupling_requirements(
        variables, equations, eng, auto)
    return out


@router.post("/move")
def move_endpoint(
    body: MoveIn,
    graph_iri: Optional[str] = Depends(graph_param),
) -> dict:
    """Apply a §21 move and return the re-closed selection + report.

    The engine computes the minimal invariant-restoring sequence
    change: dead cones prune to the reachability roots (base equation
    + declared outputs; stateless tips), unique-candidate definers
    pull in on ``pick``/``mark``, and the order re-derives
    lower-triangularly.  ``reorder`` moves pass a desired sequence as
    position hints.
    """
    store = get_store()
    ctx = scoped_context(store, graph_iri)
    variables, equations, auto = _collect(ctx)
    # Flow-typed variables are inputs by architecture — determined by
    # the neighbouring transport systems, not computed inside the
    # entity — so auto-pull leaves their definers alone unless the
    # user explicitly demands the variable (R-INS-15).
    boundary = {iri for iri, v in variables.items()
                if getattr(v, "type", None) == "flow"}
    try:
        result = apply_move(equations, _to_engine(body),
                            kind=body.kind,
                            variable=body.variable,
                            equation=body.equation,
                            sequence=list(body.sequence),
                            role=body.role,
                            auto_instantiated=auto,
                            boundary_vars=boundary)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    sel = result["selection"]
    report = evaluate(equations, sel, auto_instantiated=auto)
    # Flow-typed dangling variables are ports by default (R-INS-15):
    # input-ness needs no gesture — the user only clicks when the
    # flow is genuinely computed inside (picking the definer removes
    # it from the dangling set).  Adding endpoints cannot invalidate
    # anything, so a single re-evaluation suffices.  An explicit
    # unmark of that very variable is respected for this move.
    unmarked = body.variable if body.kind == "unmark" else None
    auto_ported = {u.variable for u in report.unresolved
                   if u.variable in boundary and u.variable != unmarked}
    if auto_ported:
        sel.ports |= auto_ported
        report = evaluate(equations, sel, auto_instantiated=auto)
    out = asdict(report)
    out["labels"] = _labels(variables, equations)
    out["coupling_requirements"] = _coupling_requirements(
        variables, equations, sel, auto)
    return {
        "selection": _from_engine(
            sel, body.entity_type,
            state_variables=(sorted(sel.state_variables)
                             or ([report.state_variable]
                                 if report.state_variable else [])),
            closed=report.closed).model_dump(),
        "report": out,
        "pulled": result["pulled"],
        "pruned": result["pruned"],
    }


@router.get("/assignments", response_model=List[AssignmentOut])
def list_assignments(
    graph_iri: Optional[str] = Depends(graph_param),
) -> List[AssignmentOut]:
    """All stored assignments in the scope's assignment graph."""
    store = get_store()
    g = store.dataset.graph(
        URIRef(_assignment_graph_iri(store, graph_iri)))
    out = []
    for res in g.subjects(RDF.type, PROMO["BehaviourAssignment"]):
        found = _read_assignment(g, res)
        if found is not None:
            out.append(found)
    return out


@router.get("/assignment", response_model=AssignmentOut)
def get_assignment(
    entity_type: str,
    graph_iri: Optional[str] = Depends(graph_param),
) -> AssignmentOut:
    """Read the stored assignment for an entity type (404 if none)."""
    store = get_store()
    g = store.dataset.graph(
        URIRef(_assignment_graph_iri(store, graph_iri)))
    found = _read_assignment(
        g, _assignment_res(store, graph_iri, entity_type))
    if found is None:
        raise HTTPException(
            status_code=404,
            detail="no assignment for entity type %s" % entity_type)
    return found


@router.put("/assignment", response_model=AssignmentOut)
def put_assignment(
    selection: SelectionIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> AssignmentOut:
    """Persist a selection as the entity type's assignment artefact.

    The selection is evaluated first; the resulting ``closed`` flag is
    stamped on the resource so consumers can tell a finished assignment
    from work in progress.
    """
    store = get_store()
    ctx = scoped_context(store, graph_iri)
    variables, equations, auto = _collect(ctx)
    # Persist the canonical (re-closed) selection — a PUT that never
    # went through /move still lands lower-triangular and pruned.
    try:
        result = apply_move(equations, _to_engine(selection),
                            kind="reorder",
                            sequence=list(selection.sequence),
                            auto_instantiated=auto)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    sel = result["selection"]
    report = evaluate(equations, sel, auto_instantiated=auto)

    g = _assignment_graph(store, graph_iri)
    res = _assignment_res(store, graph_iri, selection.entity_type)

    # Replace semantics: drop the old list cells before the resource's
    # own triples so no orphaned cons cells survive.
    old_head = g.value(res, PROMO["hasEquationSequence"])
    if old_head is not None:
        _drop_list(g, old_head)
    g.remove((res, None, None))

    g.add((res, RDF.type, PROMO["BehaviourAssignment"]))
    g.add((res, PROMO["forEntityType"], URIRef(selection.entity_type)))
    if sel.base_equation:
        g.add((res, PROMO["hasBaseEquation"],
               URIRef(sel.base_equation)))
    # declared state vars (request body) win; the closure engine's
    # derived state (the base equation's lhs) is the fallback so a
    # body that only sets base_equation still round-trips.
    for sv in (selection.state_variables
               or ([report.state_variable]
                   if report.state_variable else [])):
        g.add((res, PROMO["hasStateVariable"], URIRef(sv)))
    head = BNode()
    Collection(g, head, [URIRef(e) for e in sel.sequence])
    g.add((res, PROMO["hasEquationSequence"], head))
    for var in sel.instantiated:
        g.add((res, PROMO["hasInstantiatedVariable"], URIRef(var)))
    for var in sel.ports:
        g.add((res, PROMO["hasPortVariable"], URIRef(var)))
    for var in sel.outputs:
        g.add((res, PROMO["hasOutputVariable"], URIRef(var)))
    g.add((res, PROMO["closed"],
           Literal(report.closed, datatype=XSD.boolean)))
    store.declare_vocabulary(g)

    return _from_engine(sel, selection.entity_type,
                        state_variables=(selection.state_variables
                                         or ([report.state_variable]
                                             if report.state_variable
                                             else [])),
                        closed=report.closed)


@router.delete("/assignment", status_code=204)
def delete_assignment(
    entity_type: str,
    graph_iri: Optional[str] = Depends(editable_param),
) -> None:
    """Drop an entity type's assignment (404 if none)."""
    store = get_store()
    g = store.dataset.graph(
        URIRef(_assignment_graph_iri(store, graph_iri)))
    res = _assignment_res(store, graph_iri, entity_type)
    if (res, RDF.type, PROMO["BehaviourAssignment"]) not in g:
        raise HTTPException(
            status_code=404,
            detail="no assignment for entity type %s" % entity_type)
    old_head = g.value(res, PROMO["hasEquationSequence"])
    if old_head is not None:
        _drop_list(g, old_head)
    g.remove((res, None, None))
