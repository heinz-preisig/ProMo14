"""Roundtrip test for the species artefact service (§20)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.core import graph_store
from backend.core.graph_store import get_store
from backend.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    """Fresh store in a temp dir — artefact creation must not touch
    the tracked ``data/ontology.trig``."""
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with TestClient(app) as c:
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


_n = [0]


def _fresh_species_graph() -> str:
    """Mint a unique Species artefact graph and return its IRI."""
    store = get_store()
    _n[0] += 1
    iri = store.mint_iri("https://example.org/test",
                         "species_doc_%d" % _n[0])
    store.create_artefact_graph(iri, "Species", label="test species")
    return str(iri)


def test_species_roundtrip(client):
    graph = _fresh_species_graph()
    doc = {
        "components": [
            {"iri": f"{graph}/Component_A", "label": "A",
             "casNumber": "7732-18-5", "inChI": "InChI=1S/H2O/h1H2"},
            {"iri": f"{graph}/Component_B", "label": "B",
             "inChI": "InChI=1S/K.H2O/h;1H2/q+1;;/p-1"},
            {"iri": f"{graph}/Component_C", "label": "C"},
        ],
        "allocations": [
            {"iri": f"{graph}/Allocation_feed", "label": "feed",
             "members": [f"{graph}/Component_A", f"{graph}/Component_B"],
             "aggregationState":
                 "https://w3id.org/promo/ontology#aggstate_aqueous"},
        ],
        "reactions": [
            {"iri": f"{graph}/Reaction_r1", "label": "r1",
             "reactants": [f"{graph}/Component_A", f"{graph}/Component_B"],
             "products": [f"{graph}/Component_C"]},
        ],
    }
    r = client.put("/api/species/species",
                   params={"graph": graph}, json=doc)
    assert r.status_code == 200, r.text

    r = client.get("/api/species/species", params={"graph": graph})
    assert r.status_code == 200, r.text
    out = r.json()

    comps = {c["iri"]: c for c in out["components"]}
    assert {k: v["label"] for k, v in comps.items()} == {
        f"{graph}/Component_A": "A",
        f"{graph}/Component_B": "B",
        f"{graph}/Component_C": "C"}
    # R-DATA-9 registry keys round-trip; absent keys read back empty.
    assert comps[f"{graph}/Component_A"]["casNumber"] == "7732-18-5"
    assert comps[f"{graph}/Component_A"]["inChI"] == "InChI=1S/H2O/h1H2"
    assert comps[f"{graph}/Component_B"]["casNumber"] == ""
    assert comps[f"{graph}/Component_B"]["inChI"] == \
        "InChI=1S/K.H2O/h;1H2/q+1;;/p-1"
    assert comps[f"{graph}/Component_C"]["casNumber"] == ""
    assert comps[f"{graph}/Component_C"]["inChI"] == ""

    alloc = {a["iri"]: a for a in out["allocations"]}
    assert alloc[f"{graph}/Allocation_feed"]["members"] == [
        f"{graph}/Component_A", f"{graph}/Component_B"]
    assert alloc[f"{graph}/Allocation_feed"]["aggregationState"] == \
        "https://w3id.org/promo/ontology#aggstate_aqueous"

    rxn = {x["iri"]: x for x in out["reactions"]}
    assert rxn[f"{graph}/Reaction_r1"]["reactants"] == [
        f"{graph}/Component_A", f"{graph}/Component_B"]
    assert rxn[f"{graph}/Reaction_r1"]["products"] == [
        f"{graph}/Component_C"]


def test_species_artefact_type_in_catalogue(client):
    """A Species graph classifies as ``species`` in the catalogue."""
    graph = _fresh_species_graph()
    r = client.get("/api/catalogue")
    assert r.status_code == 200
    lines = r.json()["lines"]
    match = [l for l in lines if l["iri"] == graph]
    assert match and match[0]["type"] == "species"
