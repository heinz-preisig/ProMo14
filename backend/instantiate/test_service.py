"""Tests for the instantiate value-resolution endpoints (R-DATA-11).

The resolve gesture is the only channel by which curated data-layer
values enter instantiation-side cells — reference + snapshot, pin-
disciplined like provenance linking (R-DATA-5), atomic per batch.
"""

from pathlib import Path

import pytest
from rdflib import RDF, Literal, URIRef

from backend.core import graph_store
from backend.core.graph_store import PROMO
from backend.main import app
from backend.testing import GraphClient

DATA = "https://example.org/data/zno"
MODEL = "https://example.org/test-model-resolve"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    """Yield a ``GraphClient`` bound to a fresh ``promo:Model`` artefact
    pinning a ``promo:Data`` artefact that curates one scalar cell."""
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(app, graph_iri=MODEL) as c:
        store = graph_store.get_store()
        store.create_artefact_graph(
            DATA, "Data", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
        gd = store.dataset.get_context(URIRef(DATA))
        store.set_value_cells(gd, URIRef(f"{DATA}#molarMass"),
                              {"": 81.39})
        store.create_artefact_graph(
            MODEL, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)],
            uses_data=[DATA])
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


def _source_cell(store, graph_iri: str = DATA) -> str:
    """The curated cell's IRI — verbatim-shared between draft and
    frozen versions (freeze copies triples, never re-mints)."""
    g = store.dataset.get_context(URIRef(graph_iri))
    var = URIRef(f"{DATA}#molarMass")
    return str(next(g.objects(var, PROMO["valueCell"])))


def test_resolve_values_snapshot_and_stamps(client):
    """Happy path: resolving from a frozen version copies the value,
    stamps reference + version, and the line-level usesData pin
    satisfies a version-graph source."""
    store = graph_store.get_store()
    store.freeze_version("v1", DATA)
    src_cell = _source_cell(store)
    var = f"{MODEL}#M_ZnO"
    r = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": f"{DATA}/v1",
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    })
    assert r.status_code == 200, r.text
    rows = r.json()["resolved"]
    assert len(rows) == 1
    row = rows[0]
    assert row["variable"] == var
    assert row["value"] == 81.39
    assert row["valueReference"] == src_cell
    assert row["resolvedVersion"] == "v1"
    # RDF state: the instantiation-side cell exists typed, carrying
    # the snapshot + reference.
    gm = store.dataset.get_context(URIRef(MODEL))
    cell = URIRef(row["cell"])
    assert (cell, RDF.type, PROMO["ValueCell"]) in gm
    assert gm.value(cell, PROMO["valueReference"]) == URIRef(src_cell)
    # …and the value flows through the ordinary cell-read channel.
    rr = client.get("/api/instantiate/values",
                    params={"variable": var, "graph": MODEL})
    assert rr.status_code == 200
    assert rr.json()["values"] == {"": 81.39}


def test_resolve_requires_usesdata_pin(client):
    """Pin discipline: resolution into an artefact that does not pin
    the source in ``usesData`` is refused (422) — same enforcement
    shape as R-DATA-5 provenance linking; remediating the pin through
    the catalogue endpoint unlocks the gesture."""
    store = graph_store.get_store()
    orphan = "https://example.org/model-unpinned"
    store.create_artefact_graph(
        orphan, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    src_cell = _source_cell(store)
    body = {
        "sourceGraph": DATA,
        "resolutions": [
            {"variable": f"{orphan}#M", "key": "", "sourceCell": src_cell}],
    }
    r = client.post("/api/instantiate/values/resolve",
                    params={"graph": orphan}, json=body)
    assert r.status_code == 422
    assert "usesData" in r.json()["detail"]
    # Nothing was written.
    go = store.dataset.get_context(URIRef(orphan))
    assert list(go.subjects(PROMO["valueCell"], None)) == []
    # Remediate through the catalogue pin endpoint, then resolve.
    rp = client.put("/api/catalogue/pins", json={
        "iri": orphan, "usesData": [DATA]})
    assert rp.status_code == 200, rp.text
    r2 = client.post("/api/instantiate/values/resolve",
                     params={"graph": orphan}, json=body)
    assert r2.status_code == 200, r2.text
    assert r2.json()["resolved"][0]["value"] == 81.39


def test_resolve_batch_is_atomic(client):
    """A batch with one valueless source cell writes nothing at all —
    partial adoption would leave the curation state ambiguous."""
    store = graph_store.get_store()
    src_cell = _source_cell(store)
    hole = f"{DATA}#hole"
    r = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": DATA,
        "resolutions": [
            {"variable": f"{MODEL}#M_good", "key": "",
             "sourceCell": src_cell},
            {"variable": f"{MODEL}#M_bad", "key": "",
             "sourceCell": hole},
        ],
    })
    assert r.status_code == 422
    assert "nothing written" in r.json()["detail"]
    assert hole in r.json()["detail"]
    # The valid entry did not land either.
    gm = store.dataset.get_context(URIRef(MODEL))
    assert list(gm.subjects(PROMO["valueCell"], None)) == []


def test_resolve_unknown_source_404(client):
    r = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": "https://example.org/data/never-created",
        "resolutions": [
            {"variable": f"{MODEL}#M", "key": "",
             "sourceCell": "https://example.org/data/never-created#c"}],
    })
    assert r.status_code == 404


def test_stale_values_endpoint_lifecycle(client):
    """The standalone staleness scan mirrors the report advisory:
    silent while current, flagging after the data line advances,
    clearing on explicit re-resolution — never silently repaired."""
    store = graph_store.get_store()
    store.freeze_version("v1", DATA)
    src_cell = _source_cell(store)
    var = f"{MODEL}#M_ZnO"
    body = {
        "sourceGraph": f"{DATA}/v1",
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    }
    assert client.post(
        "/api/instantiate/values/resolve", json=body).status_code == 200
    # Current — no rows.
    r = client.get("/api/instantiate/values/stale",
                   params={"graph": MODEL})
    assert r.status_code == 200
    assert r.json() == []
    # Curation moves on: v2 supersedes v1.
    gd = store.dataset.get_context(URIRef(DATA))
    store.set_value_cells(gd, URIRef(f"{DATA}#molarMass"), {"": 81.40})
    store.freeze_version("v2", DATA)
    r = client.get("/api/instantiate/values/stale",
                   params={"graph": MODEL})
    rows = r.json()
    assert len(rows) == 1
    assert rows[0]["resolved"] == "v1"
    assert rows[0]["current"] == "v2"
    assert rows[0]["variable"] == var
    # The coordinate key rides along — re-resolution names cells by
    # (variable, key), and the row is the gesture's only input.
    assert rows[0]["key"] == ""
    # The snapshot is untouched — advisory only.
    rr = client.get("/api/instantiate/values",
                    params={"variable": var, "graph": MODEL})
    assert rr.json()["values"] == {"": 81.39}
    # Explicit re-resolution against v2 is the update gesture.
    body["sourceGraph"] = f"{DATA}/v2"
    r2 = client.post("/api/instantiate/values/resolve", json=body)
    assert r2.status_code == 200
    assert r2.json()["resolved"][0]["value"] == 81.40
    assert r2.json()["resolved"][0]["resolvedVersion"] == "v2"
    r = client.get("/api/instantiate/values/stale",
                   params={"graph": MODEL})
    assert r.json() == []


# ---------------------------------------------------------------------------
# Dimension validation at resolve time (R-DATA-20, ruled 2026-12-10)
# ---------------------------------------------------------------------------

MOLAR_MASS_VEC = [0, 0, -1, 1, 0, 0, 0, 0]   # mass·amount⁻¹
KELVIN_VEC = [0, 0, 0, 0, 1, 0, 0, 0]


def _stamp_vector(store, graph_iri: str, subject: str, vec) -> None:
    import json as _json
    g = store.dataset.get_context(URIRef(graph_iri))
    g.set((URIRef(subject), PROMO["unitVector"],
           Literal(_json.dumps(vec))))


def test_resolve_refuses_positive_dimension_mismatch(client):
    """Both sides declared + disagreeing = adoption corruption,
    refused atomically like a valueless hole."""
    store = graph_store.get_store()
    src_var = f"{DATA}#molarMass"
    var = f"{MODEL}#M_ZnO"
    _stamp_vector(store, DATA, src_var, MOLAR_MASS_VEC)
    _stamp_vector(store, MODEL, var, KELVIN_VEC)
    src_cell = _source_cell(store)
    r = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": DATA,
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    })
    assert r.status_code == 422
    assert "dimension mismatch" in r.json()["detail"]
    assert "nothing written" in r.json()["detail"]
    gm = store.dataset.get_context(URIRef(MODEL))
    assert list(gm.subjects(PROMO["valueCell"], None)) == []


def test_resolve_adopts_matching_vectors(client):
    store = graph_store.get_store()
    src_var = f"{DATA}#molarMass"
    var = f"{MODEL}#M_ZnO"
    _stamp_vector(store, DATA, src_var, MOLAR_MASS_VEC)
    _stamp_vector(store, MODEL, var, list(MOLAR_MASS_VEC))
    src_cell = _source_cell(store)
    r = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": DATA,
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    })
    assert r.status_code == 200, r.text
    assert r.json()["resolved"][0]["value"] == 81.39


def test_resolve_undeclared_either_side_adopts_unchecked(client):
    """Undeclared is unverifiable, never dimensionless — the check is
    positive-mismatch-only, so partial metadata never blocks adoption."""
    store = graph_store.get_store()
    src_var = f"{DATA}#molarMass"
    var = f"{MODEL}#M_ZnO"
    # Record declares, variable does not.
    _stamp_vector(store, DATA, src_var, MOLAR_MASS_VEC)
    src_cell = _source_cell(store)
    r = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": DATA,
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    })
    assert r.status_code == 200, r.text


def test_values_read_carries_reference_stamps(client):
    """The reference-aware read: after resolution the per-key detail
    carries source cell + version; direct curation reads as nulls."""
    store = graph_store.get_store()
    var = f"{MODEL}#M_ZnO"
    store.freeze_version("v1", DATA)
    src_cell = _source_cell(store)
    rr = client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": f"{DATA}/v1",
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    })
    assert rr.status_code == 200, rr.text
    r = client.get("/api/instantiate/values",
                   params={"variable": var, "graph": MODEL})
    detail = r.json()["cells"][""]
    assert detail["value"] == 81.39
    assert detail["reference"] == src_cell
    assert detail["resolvedVersion"] == "v1"
    assert detail["cell"].startswith(MODEL)


def test_put_preserves_provenance_on_unchanged_values(client):
    """R-DATA-11 provenance survives an innocent save: PUT rewrites
    the whole table, but a cell rewritten with its UNCHANGED value
    keeps its resolution stamps — hand-edits to other cells must not
    erode the resolution record.  A cell whose value CHANGED drops
    the stamps: the snapshot no longer reflects the source, and the
    drop is the deliberate hand-curation signal."""
    store = graph_store.get_store()
    store.freeze_version("v1", DATA)
    src_cell = _source_cell(store)
    var = f"{MODEL}#M_ZnO"
    assert client.post("/api/instantiate/values/resolve", json={
        "sourceGraph": f"{DATA}/v1",
        "resolutions": [
            {"variable": var, "key": "", "sourceCell": src_cell}],
    }).status_code == 200
    # Innocent save — same value rewritten: stamps survive.
    r = client.put("/api/instantiate/values", json={
        "variable": var, "values": {"": 81.39},
    })
    assert r.status_code == 200, r.text
    detail = r.json()["cells"][""]
    assert detail["reference"] == src_cell
    assert detail["resolvedVersion"] == "v1"
    # Hand-edit — the value changes: stamps drop with the snapshot's
    # accuracy.
    r = client.put("/api/instantiate/values", json={
        "variable": var, "values": {"": 80.0},
    })
    assert r.status_code == 200, r.text
    detail = r.json()["cells"][""]
    assert detail["value"] == 80.0
    assert detail["reference"] is None
    assert detail["resolvedVersion"] is None
