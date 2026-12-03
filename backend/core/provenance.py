"""Provenance authoring API — DataSource metadata, locations, links.

Implements the write path for the ruled provenance vocabulary
(``docs/provenance-proposal.md``, R-DATA-5..8).  The vocabulary is
ontology content; the records themselves are ordinary artefact content.
This router keeps the writes explicit and narrow: complete replacement
of the small records it owns, no generic triple editor.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS

from backend.core.deps import editable_param, graph_param
from backend.core.graph_store import PROMO, get_store

router = APIRouter()


class SourceRecordIn(BaseModel):
    """Complete replacement of a DataSource artefact's metadata."""

    source_citation: Optional[str] = None
    source_doi: Optional[str] = None
    source_type: Optional[str] = None
    source_license: Optional[str] = None
    retrieval_date: Optional[str] = None


class SourceLocationIn(BaseModel):
    """Complete replacement of one SourceLocation record."""

    iri: str
    locator: str
    extraction_fidelity: str
    fit_quality: Optional[str] = None


class ProvenanceLinksIn(BaseModel):
    """Replace a record's provenance links in the editable artefact."""

    record: str
    locations: List[str] = Field(default_factory=list)


def _fragment(iri: URIRef) -> str:
    return str(iri).rsplit("#", 1)[-1]


def _require_data_source(graph) -> None:
    if (graph.identifier, RDF.type, PROMO["DataSource"]) not in graph:
        raise HTTPException(
            status_code=422,
            detail=f"artefact is not a DataSource: {graph.identifier}")


def _axis_instances(store, graph, class_fragment: str) -> set[URIRef]:
    """Instances of one provenance query-axis class in resolution scope.

    Frozen ontology pins retain the original instance IRIs, so matching is
    by the seeded fragment rather than by reconstruction under the scope
    graph's own namespace.
    """
    values: set[URIRef] = set()
    for scope_iri in store.resolution_scope(graph.identifier):
        scope = store.dataset.graph(scope_iri)
        classes = [
            cls for cls in scope.subjects(RDF.type, RDFS.Class)
            if _fragment(cls) == class_fragment
        ]
        for cls in classes:
            values.update(scope.subjects(RDF.type, cls))
    return values


def _axis_value(store, graph, value: Optional[str], class_fragment: str,
                field: str) -> Optional[URIRef]:
    if value is None:
        return None
    iri = URIRef(value)
    if iri not in _axis_instances(store, graph, class_fragment):
        raise HTTPException(
            status_code=422,
            detail=f"{field} is not an ontology-seeded {class_fragment} "
                   f"instance: {value}")
    return iri


def _set_literal(graph, subject: URIRef, predicate, value: Optional[str]) -> None:
    graph.remove((subject, predicate, None))
    if value is not None:
        graph.set((subject, predicate, Literal(value)))


def _set_resource(graph, subject: URIRef, predicate, value: Optional[URIRef]) -> None:
    graph.remove((subject, predicate, None))
    if value is not None:
        graph.set((subject, predicate, value))


def _source_payload(graph) -> Dict[str, Any]:
    gid = graph.identifier

    def lit(pred):
        value = graph.value(gid, PROMO[pred])
        return str(value) if value is not None else None

    locations = []
    for loc in sorted(graph.subjects(RDF.type, PROMO["SourceLocation"])):
        fidelity = graph.value(loc, PROMO["extractionFidelity"])
        fit = graph.value(loc, PROMO["fitQuality"])
        locator = graph.value(loc, PROMO["locator"])
        locations.append({
            "iri": str(loc),
            "locator": str(locator) if locator is not None else "",
            "extraction_fidelity": str(fidelity) if fidelity else None,
            "fit_quality": str(fit) if fit else None,
        })
    return {
        "iri": str(gid),
        "source_citation": lit("sourceCitation"),
        "source_doi": lit("sourceDOI"),
        "source_type": lit("sourceType"),
        "source_license": lit("sourceLicense"),
        "retrieval_date": lit("retrievalDate"),
        "locations": locations,
    }


@router.get("/source")
def get_source(graph_iri: Optional[str] = Depends(graph_param)) -> Dict[str, Any]:
    """Read one DataSource artefact's metadata and locations."""
    store = get_store()
    graph = store.dataset.graph(URIRef(graph_iri)) if graph_iri else store.ontology_graph
    _require_data_source(graph)
    return _source_payload(graph)


@router.put("/source")
def put_source(
    record: SourceRecordIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> Dict[str, Any]:
    """Replace a DataSource artefact's source metadata.

    ``source_type`` must resolve to an ontology-seeded instance
    (R-DATA-6); the artefact normally reaches those instances through
    its ``usesOntology`` pin.
    """
    store = get_store()
    graph = store.dataset.graph(URIRef(graph_iri))
    _require_data_source(graph)
    gid = graph.identifier
    source_type = _axis_value(
        store, graph, record.source_type, "provclass_source_type", "source_type")

    _set_literal(graph, gid, PROMO["sourceCitation"], record.source_citation)
    _set_literal(graph, gid, PROMO["sourceDOI"], record.source_doi)
    _set_resource(graph, gid, PROMO["sourceType"], source_type)
    _set_literal(graph, gid, PROMO["sourceLicense"], record.source_license)
    _set_literal(graph, gid, PROMO["retrievalDate"], record.retrieval_date)
    store.declare_vocabulary(graph)
    return _source_payload(graph)


@router.put("/location")
def put_location(
    record: SourceLocationIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> Dict[str, Any]:
    """Create or replace one SourceLocation inside a DataSource artefact."""
    if not record.locator.strip():
        raise HTTPException(status_code=422, detail="locator must not be empty")
    store = get_store()
    graph = store.dataset.graph(URIRef(graph_iri))
    _require_data_source(graph)
    gid = graph.identifier
    loc = URIRef(record.iri)
    if not str(loc).startswith(f"{gid}#"):
        raise HTTPException(
            status_code=422,
            detail="SourceLocation IRIs live under the DataSource "
                   f"artefact namespace: {gid}#…")
    fidelity = _axis_value(
        store, graph, record.extraction_fidelity,
        "provclass_extraction_fidelity", "extraction_fidelity")
    fit = _axis_value(
        store, graph, record.fit_quality, "provclass_fit_quality", "fit_quality")

    graph.remove((loc, RDF.type, PROMO["SourceLocation"]))
    graph.remove((loc, PROMO["inSource"], None))
    graph.remove((loc, PROMO["locator"], None))
    graph.remove((loc, PROMO["extractionFidelity"], None))
    graph.remove((loc, PROMO["fitQuality"], None))
    graph.add((loc, RDF.type, PROMO["SourceLocation"]))
    graph.set((loc, PROMO["inSource"], gid))
    graph.set((loc, PROMO["locator"], Literal(record.locator)))
    graph.set((loc, PROMO["extractionFidelity"], fidelity))
    if fit is not None:
        graph.set((loc, PROMO["fitQuality"], fit))
    store.declare_vocabulary(graph)
    return _source_payload(graph)


def _exists_in_scope(store, graph, subject: URIRef) -> bool:
    for scope_iri in store.resolution_scope(graph.identifier):
        if (subject, None, None) in store.dataset.graph(scope_iri):
            return True
    return False


def _location_source(store, location: URIRef) -> Optional[URIRef]:
    """The owning source of a SourceLocation, searched dataset-wide."""
    for graph in store.dataset.graphs():
        if (location, RDF.type, PROMO["SourceLocation"]) in graph:
            source = graph.value(location, PROMO["inSource"])
            return source if isinstance(source, URIRef) else None
    return None


@router.get("/links")
def get_links(
    record: str,
    graph_iri: Optional[str] = Depends(graph_param),
) -> Dict[str, Any]:
    """Read provenance links for a record across the artefact's scope."""
    store = get_store()
    graph = store.dataset.graph(URIRef(graph_iri)) if graph_iri else store.ontology_graph
    subject = URIRef(record)
    locations: List[str] = []
    for scope_iri in store.resolution_scope(graph.identifier):
        scope = store.dataset.graph(scope_iri)
        for loc in scope.objects(subject, PROMO["provenance"]):
            if str(loc) not in locations:
                locations.append(str(loc))
    return {"record": record, "locations": locations}


@router.put("/links")
def put_links(
    record: ProvenanceLinksIn,
    graph_iri: Optional[str] = Depends(editable_param),
) -> Dict[str, Any]:
    """Replace a record's provenance links in the editable artefact.

    Every referenced location must be a SourceLocation whose owning source
    is pinned by this artefact (R-DATA-5).  Links are replace semantics:
    repeat multiple locations to represent multiple independent sources.
    """
    store = get_store()
    graph = store.dataset.graph(URIRef(graph_iri))
    gid = graph.identifier
    subject = URIRef(record.record)
    if not _exists_in_scope(store, graph, subject):
        raise HTTPException(
            status_code=422,
            detail=f"provenance record does not exist in scope: {record.record}")

    pinned = {str(o) for o in graph.objects(gid, PROMO["usesDataSource"])}
    locations: List[URIRef] = []
    for text in record.locations:
        loc = URIRef(text)
        source = _location_source(store, loc)
        if source is None:
            raise HTTPException(
                status_code=422,
                detail=f"not a located provenance source location: {text}")
        if str(source) not in pinned:
            raise HTTPException(
                status_code=422,
                detail=f"artefact does not pin data source {source} — "
                       "update usesDataSource before linking provenance")
        locations.append(loc)

    graph.remove((subject, PROMO["provenance"], None))
    for loc in locations:
        graph.add((subject, PROMO["provenance"], loc))
    store.declare_vocabulary(graph)
    return {"record": record.record,
            "locations": [str(loc) for loc in locations]}
