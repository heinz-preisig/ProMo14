"""Data-artefact authoring — the subject-scoped quantity schema.

Ruled 2026-12-10 (design-principles §23), amended 2026-12-11: a
data artefact curates values about one coherent scope.  Species-
or mixture-subject artefacts carry ``promo:subjectKey`` on the
graph IRI — the exact key literal (R-DATA-9 derivation);
species-independent artefacts (empirical-model coefficient sets,
environment constants) carry no subjectKey at all — absence IS
the species-independence declaration, never a missing-curation
default.  Inside, values hang off local ``promo:DataQuantity``
records — self-contained quantity nodes, never references to
var/expr variables.  The match to model variables is the curator's
selection act at resolve time (R-DATA-11), not an identity claim.

Scalars and coordinate-keyed tables reuse the ``promo:valueCell``
machinery verbatim; tabulated measurements reuse the ruled
``promo:tableSurface`` shape (R-DATA-15/16) with axis IRIs naming
in-artefact quantity nodes.  Provenance attaches per record through
the existing ``/api/provenance/links`` channel (R-DATA-5 pin
enforcement unchanged) — this service adds nothing provenance-
shaped.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from rdflib import RDF, RDFS, Literal, URIRef

from backend.core.deps import editable_param, graph_param, resolve_graph
from backend.core.graph_store import PROMO, get_store
from backend.equation.errors import VarError

from . import router


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SubjectOut(BaseModel):
    subjectKey: str = ""


class SubjectIn(BaseModel):
    subjectKey: str


class CoefficientsForOut(BaseModel):
    coefficientsFor: str = ""


class CoefficientsForIn(BaseModel):
    coefficientsFor: str


class UnitConventionsOut(BaseModel):
    unitConventions: List[str] = Field(default_factory=list)


class UnitConventionsIn(BaseModel):
    unitConventions: List[str]


class QuantityIn(BaseModel):
    """Upsert of one quantity record's metadata.  Values and tables
    land through their own endpoints; this record is the carrier."""
    iri: str
    label: str = ""
    # 8 SI dimension exponents (time, length, amount, mass,
    # temperature, current, light, nil) — verification metadata per
    # R-DATA-4/20: the import transformation's machine-checkable
    # target; resolve refuses positive mismatches.  Optional —
    # undeclared means unverifiable, never dimensionless.
    unitVector: Optional[List[int]] = None
    # Optional multi-valued matching hint (R-DATA-21): the
    # library/ontology variables this record's quantity can feed.
    # Pin-required — every reference must resolve to a promo:Variable
    # in the artefact's resolution scope.
    feedsVariable: List[str] = Field(default_factory=list)


class QuantityCellOut(BaseModel):
    """One value cell of a record — the IRI is what the resolve
    gesture adopts (``sourceCell``)."""
    cell: str
    value: Any


class QuantityOut(BaseModel):
    iri: str
    label: str = ""
    unitVector: Optional[List[int]] = None
    feedsVariable: List[str] = Field(default_factory=list)
    values: Dict[str, Any] = Field(default_factory=dict)
    # Per-key cell detail: the resolve picker adopts by cell IRI.
    cells: Dict[str, QuantityCellOut] = Field(default_factory=dict)
    table: Optional[Dict[str, Any]] = None


class QuantitiesOut(BaseModel):
    quantities: List[QuantityOut] = Field(default_factory=list)


class QuantityValuesIn(BaseModel):
    """Replace one quantity's value-cell table — whole-table replace
    semantics, same coordinate-key convention as the instantiate
    channel (``docs/value-cells.md``)."""
    iri: str
    values: Dict[str, Any]


class TableAxisIn(BaseModel):
    variable: str            # axis quantity node — in-artefact by convention
    units: List[int]         # 8 SI dimension exponents — the unitVector convention
    grid: List[float]        # sorted grid coordinates


class QuantityTableIn(BaseModel):
    """Replace one quantity's table surface (R-DATA-15/16): opaque
    interpolant — axes in signature order, flat row-major values,
    ontology-seeded interpolation method."""
    iri: str
    axes: List[TableAxisIn]
    values: List[float]
    method: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_UNIT_VECTOR_WIDTH = 8   # the equation.units.Units field count


def _check_unit_vector(vec: Optional[List[int]]) -> None:
    if vec is None:
        return
    if len(vec) != _UNIT_VECTOR_WIDTH or not all(
            isinstance(x, int) for x in vec):
        raise HTTPException(
            status_code=422,
            detail=f"unitVector must be {_UNIT_VECTOR_WIDTH} integer "
                   f"dimension exponents (time, length, amount, mass, "
                   f"temperature, current, light, nil)")


def _quantity_or_422(graph, iri: str) -> URIRef:
    """The record must exist *in this artefact* — values never land
    on foreign content, and scope-leakage would shadow-write."""
    q = URIRef(iri)
    if (q, RDF.type, PROMO["DataQuantity"]) not in graph:
        raise HTTPException(
            status_code=404,
            detail=f"no such quantity record in this artefact: {iri}")
    return q


def _quantity_out(graph, q: URIRef) -> QuantityOut:
    store = get_store()
    label = graph.value(q, RDFS.label)
    raw = graph.value(q, PROMO["unitVector"])
    vector = None
    if raw is not None:
        try:
            vector = [int(x) for x in json.loads(str(raw))]
        except (json.JSONDecodeError, ValueError, TypeError):
            vector = None
    # Per-key cell IRIs — the same machinery as the instantiate-side
    # read; the details reader is the single definition of key
    # serialisation and carries the cell IRI verbatim.
    cells = {key: QuantityCellOut(cell=meta["cell"],
                                  value=meta["value"])
             for key, meta in store.value_cell_details(graph, q).items()}
    return QuantityOut(
        iri=str(q),
        label=str(label) if label is not None else "",
        unitVector=vector,
        feedsVariable=[str(o) for o in graph.objects(
            q, PROMO["feedsVariable"])],
        values=store.value_cells(graph, q),
        cells=cells,
        table=store.table_surface(graph, q))


# ---------------------------------------------------------------------------
# Subject key — strict artefact-level scoping
# ---------------------------------------------------------------------------


@router.get("/subject", response_model=SubjectOut)
def get_subject(graph_iri: Optional[str] = Depends(graph_param)
                ) -> SubjectOut:
    """Read the artefact's subject key (empty string when unstamped)."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    key = graph.value(graph.identifier, PROMO["subjectKey"])
    return SubjectOut(subjectKey=str(key) if key is not None else "")


@router.put("/subject", response_model=SubjectOut)
def put_subject(body: SubjectIn,
                graph_iri: Optional[str] = Depends(editable_param)
                ) -> SubjectOut:
    """Stamp the artefact's subject key — the exact species/mixture
    key literal (R-DATA-9) this artefact curates data about.  Strict
    single-subject scoping: one artefact, one key; compendium sources
    split per subject at import.  Joins are exact-match — the key is
    metadata describing the subject, never identity machinery."""
    if not body.subjectKey.strip():
        raise HTTPException(status_code=422,
                            detail="subjectKey must be a non-empty key literal")
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    graph.set((graph.identifier, PROMO["subjectKey"],
               Literal(body.subjectKey)))
    store.declare_vocabulary(graph)
    store.dirty = True
    return SubjectOut(subjectKey=body.subjectKey)


# ---------------------------------------------------------------------------
# Empirical-model backlink — what a coefficient artefact IS
# ---------------------------------------------------------------------------


@router.get("/coefficients-for", response_model=CoefficientsForOut)
def get_coefficients_for(graph_iri: Optional[str] = Depends(graph_param)
                         ) -> CoefficientsForOut:
    """Read the artefact's empirical-model backlink (empty when the
    artefact is not a closure coefficient set)."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    target = graph.value(graph.identifier, PROMO["coefficientsFor"])
    return CoefficientsForOut(
        coefficientsFor=str(target) if target is not None else "")


@router.put("/coefficients-for", response_model=CoefficientsForOut)
def put_coefficients_for(body: CoefficientsForIn,
                         graph_iri: Optional[str] = Depends(editable_param)
                         ) -> CoefficientsForOut:
    """Stamp the empirical-model backlink (ruled 2026-12-11): the
    closure artefact this artefact's records are the fitted
    coefficient set of.  Fitted coefficients belong to exactly one
    empirical model form — never to the physical property, never
    shared across closure families.  Distinct from the usesClosure
    pin: the pin is scope plumbing, this declaration is meaning.
    The target must be an existing artefact line in the store."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    target = URIRef(body.coefficientsFor)
    if not body.coefficientsFor.strip():
        raise HTTPException(status_code=422,
                            detail="coefficientsFor must name a closure "
                                   "artefact IRI")
    target_graph = store.dataset.graph(target)
    if len(target_graph) == 0:
        raise HTTPException(
            status_code=422,
            detail=f"no such artefact in the store: "
                   f"{body.coefficientsFor}")
    graph.set((graph.identifier, PROMO["coefficientsFor"], target))
    store.declare_vocabulary(graph)
    store.dirty = True
    return CoefficientsForOut(coefficientsFor=body.coefficientsFor)


# ---------------------------------------------------------------------------
# Input-unit-convention declaration (R-DATA-26)
# ---------------------------------------------------------------------------


@router.get("/unit-conventions", response_model=UnitConventionsOut)
def get_unit_conventions(graph_iri: Optional[str] = Depends(graph_param)
                         ) -> UnitConventionsOut:
    """Read the artefact's declared input-unit conventions — the
    unit-composition instance IRIs its fitted forms read inputs in."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    return UnitConventionsOut(
        unitConventions=sorted(
            str(o) for o in graph.objects(graph.identifier,
                                          PROMO["inputUnitConvention"])))


@router.put("/unit-conventions", response_model=UnitConventionsOut)
def put_unit_conventions(body: UnitConventionsIn,
                         graph_iri: Optional[str] = Depends(editable_param)
                         ) -> UnitConventionsOut:
    """Declare the artefact's input-unit conventions (R-DATA-26,
    ruled 2026-12-29) — replace semantics, multi-valued; the empty
    list clears the declaration (artefacts without unit-baked forms
    declare nothing).  Every entry must be an existing unit-
    composition instance — compositions are ontology-seeded shared
    instances, so new units enter through ontology edits, never ad
    hoc in closure graphs.  Declaration for verification, never
    performance: nothing anywhere performs unit conversion."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    entries = []
    scope_graphs = [store.dataset.graph(scope_iri)
                    for scope_iri in store.resolution_scope(graph.identifier)]
    ontology_graphs = [
        scope for scope in scope_graphs
        if (scope.identifier, RDF.type, PROMO["Ontology"]) in scope]
    for raw in body.unitConventions:
        iri = URIRef(raw)
        seeded = False
        for scope in ontology_graphs:
            for cls in scope.objects(iri, RDF.type):
                if str(cls).endswith("#unitcomp_unit_composition"):
                    seeded = True
        if not seeded:
            raise HTTPException(
                status_code=422,
                detail="not a unit-composition instance in an ontology "
                       "visible here: " + raw)
        entries.append(iri)
    graph.remove((graph.identifier, PROMO["inputUnitConvention"], None))
    for iri in entries:
        graph.add((graph.identifier, PROMO["inputUnitConvention"], iri))
    store.declare_vocabulary(graph)
    store.dirty = True
    return UnitConventionsOut(
        unitConventions=sorted(str(i) for i in entries))


# ---------------------------------------------------------------------------
# Quantity records
# ---------------------------------------------------------------------------


@router.get("/quantities", response_model=QuantitiesOut)
def get_quantities(graph_iri: Optional[str] = Depends(graph_param)
                   ) -> QuantitiesOut:
    """List the artefact's quantity records with their values/tables —
    the selection surface the resolve gesture browses."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    out = QuantitiesOut()
    for q in sorted(graph.subjects(RDF.type, PROMO["DataQuantity"])):
        out.quantities.append(_quantity_out(graph, q))
    return out


@router.put("/quantity", response_model=QuantityOut)
def put_quantity(body: QuantityIn,
                 graph_iri: Optional[str] = Depends(editable_param)
                 ) -> QuantityOut:
    """Upsert one quantity record's metadata (type + label).

    The record must live in the artefact's own IRI space — a data
    artefact is self-contained curation, never a layer over foreign
    nodes.  Values and tables are separate granular PUTs so partial
    re-imports never wipe sibling content."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    if not body.iri.startswith(f"{graph_iri}#"):
        raise HTTPException(
            status_code=422,
            detail=f"quantity IRI must live in the artefact's IRI space "
                   f"({graph_iri}#…): {body.iri}")
    _check_unit_vector(body.unitVector)
    # Pin-required references (R-DATA-21): every feedsVariable target
    # must be a promo:Variable visible in this artefact's resolution
    # scope — the R-DATA-5 pattern, one mechanism: you may only
    # reference what you can see.  Remediation is pinning the owning
    # line, never weakening the reference discipline.
    if body.feedsVariable:
        scope = [store.dataset.graph(iri)
                 for iri in store.resolution_scope(graph.identifier)]
        missing = []
        for ref in body.feedsVariable:
            r = URIRef(ref)
            if not any((r, RDF.type, PROMO["Variable"]) in sg
                       for sg in scope):
                missing.append(ref)
        if missing:
            raise HTTPException(
                status_code=422,
                detail="not a promo:Variable in this artefact's "
                       "resolution scope: " + ", ".join(missing) +
                       " — pin the owning line (usesLibrary/"
                       "usesOntology) before referencing it")
    q = URIRef(body.iri)
    if (q, RDF.type, PROMO["DataQuantity"]) not in graph:
        graph.add((q, RDF.type, PROMO["DataQuantity"]))
    if body.label:
        graph.set((q, RDFS.label, Literal(body.label)))
    else:
        graph.remove((q, RDFS.label, None))
    if body.unitVector is not None:
        graph.set((q, PROMO["unitVector"],
                   Literal(json.dumps(body.unitVector))))
    else:
        graph.remove((q, PROMO["unitVector"], None))
    graph.remove((q, PROMO["feedsVariable"], None))
    for ref in dict.fromkeys(body.feedsVariable):
        graph.add((q, PROMO["feedsVariable"], URIRef(ref)))
    store.declare_vocabulary(graph)
    store.dirty = True
    return _quantity_out(graph, q)


@router.delete("/quantity", response_model=QuantitiesOut)
def delete_quantity(iri: str,
                    graph_iri: Optional[str] = Depends(editable_param)
                    ) -> QuantitiesOut:
    """Remove a quantity record wholesale — its cells, table surface
    and provenance links go with it; dangling curation debris is
    worse than an honest hole."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    q = _quantity_or_422(graph, iri)
    for cell in list(graph.objects(q, PROMO["valueCell"])):
        graph.remove((cell, None, None))
    tab = graph.value(q, PROMO["tableSurface"])
    if tab is not None:
        graph.remove((tab, None, None))
    graph.remove((q, None, None))
    store.dirty = True
    return get_quantities(graph_iri)


@router.put("/quantity/values", response_model=QuantityOut)
def put_quantity_values(body: QuantityValuesIn,
                        graph_iri: Optional[str] = Depends(editable_param)
                        ) -> QuantityOut:
    """Replace a quantity record's value-cell table — the scalar case
    is the single empty key ``""``."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    q = _quantity_or_422(graph, body.iri)
    store.set_value_cells(graph, q, body.values)
    store.dirty = True
    return _quantity_out(graph, q)


@router.put("/quantity/table", response_model=QuantityOut)
def put_quantity_table(body: QuantityTableIn,
                       graph_iri: Optional[str] = Depends(editable_param)
                       ) -> QuantityOut:
    """Replace a quantity record's table surface.  The interpolation
    method must be an ontology-seeded instance visible in the
    artefact's scope (R-DATA-16 — the R-DATA-6 pattern: methods are
    a cross-artefact curation axis, never ad hoc literals).  Axis
    IRIs pass through mechanically — axis identity is part of the
    open quantity-identity question (Q3, 2026-12-10)."""
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    q = _quantity_or_422(graph, body.iri)
    method = URIRef(body.method)
    cls = store.mint_iri(store.ONTOLOGY_GRAPH_IRI, "interpclass_method")
    seeded = False
    for scope_iri in store.resolution_scope(graph.identifier):
        scope = store.dataset.graph(scope_iri)
        if (method, RDF.type, cls) in scope:
            seeded = True
            break
    if not seeded:
        raise HTTPException(
            status_code=422,
            detail=f"not an ontology-seeded interpolation method in "
                   f"scope: {body.method} — methods enter only through "
                   f"ontology edits (R-DATA-16)")
    for axis in body.axes:
        _check_unit_vector(axis.units)
    try:
        store.set_table_surface(
            graph, q,
            [a.model_dump() for a in body.axes],
            body.values, method)
    except VarError as exc:
        # Shape/length mismatches are client curation errors, never
        # server crashes.
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store.dirty = True
    return _quantity_out(graph, q)
