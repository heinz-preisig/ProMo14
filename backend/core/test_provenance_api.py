"""HTTP regression tests for the provenance authoring API."""

from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import URIRef

from backend.core import graph_store
from backend.core.graph_store import PROMO
from backend.main import app
from backend.testing import GraphClient

ONT = "https://w3id.org/promo/ontology"
SRC = "https://example.org/ds/podlaha94"
SRC2 = "https://example.org/ds/other"
LIB = "https://example.org/library"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(app, graph_iri=ONT) as c:
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


def _new_source(client, iri: str):
    r = client.post("/api/catalogue/new", json={
        "iri": iri, "type": "DataSource", "label": "source",
        "uses": [ONT],
    })
    assert r.status_code == 200, r.text


def _put_source(client, iri: str = SRC):
    return client.put(
        "/api/provenance/source",
        params={"graph": iri},
        json={
            "source_citation": "E. J. Podlaha, H. Y. Cheh, JES 141(1) 15 (1994)",
            "source_doi": "10.1149/1.2054677",
            "source_type": f"{ONT}#provsrc_journal_article",
            "source_license": "publisher copyright — extracted facts only",
            "retrieval_date": "2026-12-03",
        })


def _put_location(client, source: str = SRC, frag: str = "tableII"):
    return client.put(
        "/api/provenance/location",
        params={"graph": source},
        json={
            "iri": f"{source}#{frag}",
            "locator": "Table II, p. 19",
            "extraction_fidelity": f"{ONT}#provfid_ocr_unverified",
            "fit_quality": f"{ONT}#provfit_measured",
        })


def test_source_and_location_authoring_roundtrip(client):
    _new_source(client, SRC)

    r = _put_source(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source_type"] == f"{ONT}#provsrc_journal_article"
    assert body["retrieval_date"] == "2026-12-03"

    r = _put_location(client)
    assert r.status_code == 200, r.text
    loc = next(x for x in r.json()["locations"] if x["iri"].endswith("#tableII"))
    assert loc["extraction_fidelity"] == f"{ONT}#provfid_ocr_unverified"
    assert loc["fit_quality"] == f"{ONT}#provfit_measured"

    r = client.get("/api/provenance/source", params={"graph": SRC})
    assert r.status_code == 200, r.text
    assert r.json()["source_doi"] == "10.1149/1.2054677"
    assert [x["locator"] for x in r.json()["locations"]] == ["Table II, p. 19"]


def test_axis_values_are_enforced(client):
    _new_source(client, SRC)
    r = client.put(
        "/api/provenance/source",
        params={"graph": SRC},
        json={"source_type": f"{ONT}#provfid_verified"})
    assert r.status_code == 422
    assert "ontology-seeded" in r.text

    r = _put_source(client)
    assert r.status_code == 200, r.text
    r = client.put(
        "/api/provenance/location",
        params={"graph": SRC},
        json={
            "iri": "https://example.org/elsewhere#tableII",
            "locator": "Table II",
            "extraction_fidelity": f"{ONT}#provfid_verified",
        })
    assert r.status_code == 422
    assert "namespace" in r.text


def test_links_replace_and_require_data_source_pin(client):
    _new_source(client, SRC)
    assert _put_source(client).status_code == 200
    assert _put_location(client).status_code == 200

    # Catalogue creation accepts uses_data_source and the pin is born with
    # the artefact (R-DATA-5).
    r = client.post("/api/catalogue/new", json={
        "iri": LIB, "type": "Library", "label": "library",
        "uses": [ONT], "uses_data_source": [SRC],
    })
    assert r.status_code == 200, r.text
    store = graph_store.get_store()
    lib_graph = store.dataset.graph(URIRef(LIB))
    assert (URIRef(LIB), PROMO["usesDataSource"], URIRef(SRC)) in lib_graph

    var = f"{LIB}#V_1"
    r = client.post(
        "/api/equation/variables",
        params={"graph": LIB},
        json={
            "iri": var, "label": "x", "network": "root",
            "internal_id": "V_1", "units": [0] * 8,
            "index_structures": [], "equations": {},
        })
    assert r.status_code == 200, r.text

    loc = f"{SRC}#tableII"
    r = client.put(
        "/api/provenance/links",
        params={"graph": LIB},
        json={"record": var, "locations": [loc]})
    assert r.status_code == 200, r.text
    assert r.json()["locations"] == [loc]
    assert (URIRef(var), PROMO["provenance"], URIRef(loc)) in lib_graph

    r = client.get("/api/provenance/links",
                   params={"graph": LIB, "record": var})
    assert r.status_code == 200, r.text
    assert r.json()["locations"] == [loc]

    # A location in an unpinned source is rejected before any link is written.
    _new_source(client, SRC2)
    assert _put_location(client, SRC2).status_code == 200
    before = set(lib_graph.objects(URIRef(var), PROMO["provenance"]))
    r = client.put(
        "/api/provenance/links",
        params={"graph": LIB},
        json={"record": var, "locations": [f"{SRC2}#tableII"]})
    assert r.status_code == 422
    assert "does not pin data source" in r.text
    assert set(lib_graph.objects(URIRef(var), PROMO["provenance"])) == before
