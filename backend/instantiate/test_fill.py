"""End-to-end tests for instantiation fill assistance (item 3).

Ruled shape (user, 2026-12-10): matching is transparent evidence —
species/dimension/hint vectors, never weighted scores; the fill-
obvious gesture is an explicit user action covering only the unique-
survivor tier, never silent adoption, never overwriting curation.

The fixture is the multi-species case the user cares about: a feed
allocation of water+ethanol, one data artefact per species plus one
for the mixture, a species-indexed cp parameter and a scalar density.
"""

import json as _json
from pathlib import Path

import pytest
from rdflib import RDF, Literal, URIRef

from backend.core import graph_store
from backend.core.graph_store import PROMO
from backend.main import app
from backend.testing import GraphClient

ONTO = "https://w3id.org/promo/ontology"
IDX_SPECIES = f"{ONTO}#idx_species"
AGG_LIQUID = f"{ONTO}#aggstate_liquid"
ET_ENV = f"{ONTO}#etype_environment"

SCHEME = "https://example.org/species/scheme"
WATER = f"{SCHEME}#water"
ETHANOL = f"{SCHEME}#ethanol"
ALLOC = f"{SCHEME}#feed"
WATER_CAS = "7732-18-5"
ETHANOL_CAS = "64-17-5"
# R-DATA-9 exact mixture key: aggregation-state IRI + sorted identity
# keys, pipe-joined — no subsumption, no reordering.
MIX_KEY = f"{AGG_LIQUID}|{ETHANOL_CAS}|{WATER_CAS}"

DATA_W = "https://example.org/data/water"
DATA_E = "https://example.org/data/ethanol"
DATA_M = "https://example.org/data/feed-mixture"
MODEL = "https://example.org/test-model-fill"

VAR_CP = f"{ONTO}#var_cp_fill"
VAR_RHO = f"{ONTO}#var_rho_fill"
CP_VEC = [0, 2, -1, 0, -1, 0, 0, 0]
RHO_VEC = [-3, 0, 0, 1, 0, 0, 0, 0]


def _stamp_vector(store, graph_iri: str, subject: str, vec) -> None:
    g = store.dataset.get_context(URIRef(graph_iri))
    g.set((URIRef(subject), PROMO["unitVector"],
           Literal(_json.dumps(vec))))


def _quantity(store, data_iri: str, frag: str, value: float,
              vec, feeds=()) -> None:
    """Curate one scalar DataQuantity record in a data artefact —
    typed, valued, dimension-stamped, optionally hinting the variable
    it feeds."""
    g = store.dataset.get_context(URIRef(data_iri))
    rec = URIRef(f"{data_iri}#{frag}")
    g.add((rec, RDF.type, PROMO["DataQuantity"]))
    store.set_value_cells(g, rec, {"": value})
    _stamp_vector(store, data_iri, str(rec), vec)
    for v in feeds:
        g.add((rec, PROMO["feedsVariable"], URIRef(v)))


def _subject(store, data_iri: str, key: str) -> None:
    g = store.dataset.get_context(URIRef(data_iri))
    g.set((URIRef(data_iri), PROMO["subjectKey"], Literal(key)))


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    """The multi-species fill scene: water+ethanol species artefacts,
    a mixture artefact, a species-indexed cp and a scalar density —
    every join channel exercised at once."""
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(app, graph_iri=MODEL) as c:
        store = graph_store.get_store()
        onto = str(store.ONTOLOGY_GRAPH_IRI)

        # -- variables in the ontology scope (test-local store) -------
        for iri, label, idx in (
                (VAR_CP, "cp", [IDX_SPECIES]),
                (VAR_RHO, "rho", [])):
            store.add_variable_dict(store.ontology_graph, {
                "iri": iri, "label": label,
                "network": "physical",
                "classifications": {
                    f"{ONTO}#axis_function_physical":
                    f"{ONTO}#term_function_parameter"},
                "index_structures": idx})
        _stamp_vector(store, onto, VAR_CP, CP_VEC)
        _stamp_vector(store, onto, VAR_RHO, RHO_VEC)

        # -- species scheme -------------------------------------------
        store.create_artefact_graph(SCHEME, "Species", uses=[onto])
        r = c.put(f"/api/species/species?graph={SCHEME}", json={
            "components": [
                {"iri": WATER, "label": "water",
                 "casNumber": WATER_CAS, "inChI": ""},
                {"iri": ETHANOL, "label": "ethanol",
                 "casNumber": ETHANOL_CAS, "inChI": ""},
            ],
            "allocations": [
                {"iri": ALLOC, "label": "feed",
                 "members": [WATER, ETHANOL],
                 "aggregationState": AGG_LIQUID},
            ],
            "reactions": []})
        assert r.status_code == 200, r.text

        # -- data artefacts -------------------------------------------
        for data, key in ((DATA_W, WATER_CAS),
                          (DATA_E, ETHANOL_CAS),
                          (DATA_M, MIX_KEY)):
            store.create_artefact_graph(data, "Data", uses=[onto])
            _subject(store, data, key)
        _quantity(store, DATA_W, "cp", 75.3, CP_VEC, feeds=[VAR_CP])
        _quantity(store, DATA_E, "cp", 112.0, CP_VEC, feeds=[VAR_CP])
        _quantity(store, DATA_M, "rho", 890.0, RHO_VEC, feeds=[VAR_RHO])
        # Pure-water density in the water artefact — dimension-
        # compatible with rho, so it survives the structural filter
        # on the mixture-scalar cell as transparently species-
        # unverified (never excluded: rho might be species-free
        # content as far as the join can tell).
        _quantity(store, DATA_W, "rho", 997.0, RHO_VEC)

        # -- model: one environment reservoir carrying the feed -------
        store.create_artefact_graph(
            MODEL, "Model", uses=[onto],
            uses_species=[SCHEME], uses_data=[DATA_W, DATA_E, DATA_M])
        mg = store.dataset.graph(URIRef(MODEL))
        mg.add((URIRef(MODEL), PROMO["usesAssignment"],
                URIRef(f"{MODEL}/assignments")))
        node = URIRef(f"{MODEL}#Env")
        mg.add((node, RDF.type, PROMO["ModelNode"]))
        mg.add((node, PROMO["entityType"], URIRef(ET_ENV)))
        mg.add((node, PROMO["speciesAllocation"], URIRef(ALLOC)))

        # -- behaviour: both parameters instantiated on the environment
        r = c.put("/api/behaviour/assignment", json={
            "entity_type": ET_ENV,
            "sequence": [],
            "instantiated": [VAR_CP, VAR_RHO]})
        assert r.status_code == 200, r.text
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


# ---------------------------------------------------------------------------
# GET /candidates — transparent evidence
# ---------------------------------------------------------------------------

def test_candidates_species_indexed_cells_carry_exact_evidence(client):
    r = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    assert r.status_code == 200, r.text
    body = r.json()
    cp = next(v for v in body if v["variable"] == VAR_CP)
    keys = {cell["key"] for cell in cp["cells"]}
    # The species index resolves to the allocated component IRIs —
    # verbatim, no reformatting.
    assert keys == {WATER, ETHANOL}
    for cell in cp["cells"]:
        assert cell["kind"] == "species"
        assert len(cell["proposals"]) == 1
        p = cell["proposals"][0]
        expected = DATA_W if cell["key"] == WATER else DATA_E
        assert p["line"] == expected
        assert p["species"] == "exact"
        assert p["dimension"] == "compatible"
        assert p["hint"] is True
        assert p["obvious"] is True


def test_candidates_scalar_cell_mixture_exact_species_unverified(client):
    r = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    rho = next(v for v in r.json() if v["variable"] == VAR_RHO)
    (cell,) = [c for c in rho["cells"] if c["key"] == ""]
    assert cell["kind"] == "scalar"
    by_line = {p["line"]: p for p in cell["proposals"]}
    # The mixture record joins exactly through the R-DATA-9 key…
    assert by_line[DATA_M]["species"] == "exact"
    assert by_line[DATA_M]["obvious"] is True
    # …species records survive as transparently unverified — never
    # excluded from a scalar cell (the variable may be species-free
    # content), but shadowed in ranking and obviousness.
    assert by_line[DATA_W]["species"] == "unverified"
    assert by_line[DATA_W]["obvious"] is False


def test_candidates_dimension_mismatch_never_proposes(client):
    """A species record of the wrong dimension must not appear on a
    mismatched cell — positive mismatch is adoption corruption,
    refused by the same structural filter as the resolve gesture.
    The fixture's water-density record demonstrates it directly: it
    must never surface on cp cells (RHO vector against CP)."""
    r = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    cp = next(v for v in r.json() if v["variable"] == VAR_CP)
    water_cell = next(c for c in cp["cells"] if c["key"] == WATER)
    frags = [p["record"].rsplit("#", 1)[-1]
             for p in water_cell["proposals"]]
    assert "rho" not in frags
    # …while the honest cp record is untouched and still obvious.
    assert any(p["obvious"] for p in water_cell["proposals"])


def test_candidates_wrong_species_never_on_component_cell(client):
    """Species B's records never fill species A's cell — definitional
    exclusion, not a score penalty."""
    store = graph_store.get_store()
    # Ethanol-artefact record hinting cp must stay off water's cell.
    r = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    cp = next(v for v in r.json() if v["variable"] == VAR_CP)
    water_cell = next(c for c in cp["cells"] if c["key"] == WATER)
    assert all(p["line"] != DATA_E for p in water_cell["proposals"])


def test_candidates_draft_when_unfrozen_frozen_preferred(client):
    """Unfrozen lines read the live draft (authoring needs fresh
    curation matchable); once frozen, the latest frozen version is
    the snapshot consumers match against."""
    store = graph_store.get_store()
    r = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    cp = next(v for v in r.json() if v["variable"] == VAR_CP)
    water_cell = next(c for c in cp["cells"] if c["key"] == WATER)
    p = water_cell["proposals"][0]
    assert p["frozen"] is False           # draft — nothing frozen yet
    assert p["sourceGraph"] == DATA_W
    assert p["value"] == 75.3
    # Freeze v1: the frozen graph becomes the match surface.
    store.freeze_version("v1", DATA_W)
    r = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    cp = next(v for v in r.json() if v["variable"] == VAR_CP)
    water_cell = next(c for c in cp["cells"] if c["key"] == WATER)
    p = water_cell["proposals"][0]
    assert p["frozen"] is True
    assert p["version"] == "v1"
    assert p["sourceGraph"] == f"{DATA_W}/v1"


# ---------------------------------------------------------------------------
# POST /values/autofill — the explicit fill-obvious gesture
# ---------------------------------------------------------------------------

def test_autofill_adopts_obvious_cells_with_provenance(client):
    r = client.post("/api/instantiate/values/autofill",
                    params={"graph": MODEL})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["failures"] == []
    adopted = {(row["variable"], row["key"]): row
               for row in body["adopted"]}
    # Three obvious cells: cp per species plus scalar rho.
    assert (VAR_CP, WATER) in adopted
    assert (VAR_CP, ETHANOL) in adopted
    assert (VAR_RHO, "") in adopted
    assert adopted[(VAR_CP, WATER)]["value"] == 75.3
    assert adopted[(VAR_CP, ETHANOL)]["value"] == 112.0
    assert adopted[(VAR_RHO, "")]["value"] == 890.0
    # Reference + snapshot (R-DATA-11): the same stamps the manual
    # resolve gesture would write.
    row = adopted[(VAR_CP, WATER)]
    assert row["valueReference"].startswith(DATA_W)
    # …and the ordinary read channel sees the values per key.
    rr = client.get("/api/instantiate/values",
                    params={"variable": VAR_CP, "graph": MODEL})
    assert rr.json()["values"] == {WATER: 75.3, ETHANOL: 112.0}


def test_autofill_never_overwrites_curation(client):
    """A second gesture adopts nothing — filled cells are curation,
    reported as skipped, never silently rewritten.  Assistance fills
    holes; it does not revise."""
    r1 = client.post("/api/instantiate/values/autofill",
                     params={"graph": MODEL})
    assert len(r1.json()["adopted"]) == 3
    r2 = client.post("/api/instantiate/values/autofill",
                     params={"graph": MODEL})
    body = r2.json()
    assert body["adopted"] == []
    assert body["skippedFilled"] == 3


def test_autofill_ambiguity_is_not_obvious(client):
    """Two equally-hinted same-species records — no unique survivor,
    nothing adopted for that cell.  Ambiguity is the review tier's
    content, never a coin flip."""
    store = graph_store.get_store()
    _quantity(store, DATA_W, "cpAlt", 75.4, CP_VEC, feeds=[VAR_CP])
    r = client.post("/api/instantiate/values/autofill",
                    params={"graph": MODEL})
    body = r.json()
    adopted_keys = {(row["variable"], row["key"])
                    for row in body["adopted"]}
    assert (VAR_CP, WATER) not in adopted_keys      # ambiguous — held
    assert (VAR_CP, ETHANOL) in adopted_keys        # still obvious
    assert (VAR_RHO, "") in adopted_keys
    # …and the candidates endpoint shows both rivals transparently.
    rc = client.get("/api/instantiate/candidates", params={"graph": MODEL})
    cp = next(v for v in rc.json() if v["variable"] == VAR_CP)
    water_cell = next(c for c in cp["cells"] if c["key"] == WATER)
    assert len(water_cell["proposals"]) == 2
    assert all(not p["obvious"] for p in water_cell["proposals"])
