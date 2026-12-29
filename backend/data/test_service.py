"""Tests for the data-artefact authoring endpoints — the subject-
scoped quantity schema ruled 2026-12-10 (Q1 local quantity records,
Q2 strict artefact-level subject keys, Q4 TableSurface reuse)."""

from pathlib import Path

import pytest
from rdflib import RDF, URIRef

from backend.core import graph_store
from backend.core.graph_store import PROMO
from backend.main import app
from backend.testing import GraphClient

DATA = "https://example.org/data/zno"
MOLARMASS = f"{DATA}#molarMass"
KAPPA_T = f"{DATA}#kappa"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    """Yield a ``GraphClient`` bound to a fresh ``promo:Data``
    artefact in a temp-dir store."""
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(app, graph_iri=DATA) as c:
        store = graph_store.get_store()
        store.create_artefact_graph(
            DATA, "Data", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


def _method_iri(store) -> str:
    return str(store.mint_iri(store.ONTOLOGY_GRAPH_IRI,
                              "interp_multilinear"))


# ---------------------------------------------------------------------------
# Subject key
# ---------------------------------------------------------------------------

def test_subject_key_roundtrip(client):
    r = client.get("/api/data/subject", params={"graph": DATA})
    assert r.status_code == 200
    assert r.json()["subjectKey"] == ""
    key = "https://w3id.org/promo/ontology#aggstate_solid|CAS-1314-13-2"
    r = client.put("/api/data/subject", json={"subjectKey": key})
    assert r.status_code == 200, r.text
    r = client.get("/api/data/subject", params={"graph": DATA})
    assert r.json()["subjectKey"] == key
    # …and it is a literal on the graph IRI itself — artefact-level
    # scoping, not per-record metadata.
    store = graph_store.get_store()
    g = store.dataset.get_context(URIRef(DATA))
    assert str(g.value(URIRef(DATA), PROMO["subjectKey"])) == key


def test_subject_key_rejects_empty(client):
    r = client.put("/api/data/subject", json={"subjectKey": "  "})
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Quantity records
# ---------------------------------------------------------------------------

def test_quantity_upsert_and_list(client):
    r = client.put("/api/data/quantity",
                   json={"iri": MOLARMASS, "label": "molar mass"})
    assert r.status_code == 200, r.text
    assert r.json()["label"] == "molar mass"
    r = client.get("/api/data/quantities", params={"graph": DATA})
    rows = r.json()["quantities"]
    assert [q["iri"] for q in rows] == [MOLARMASS]
    # Relabel upsert: metadata replaces, no duplicate record.
    client.put("/api/data/quantity",
               json={"iri": MOLARMASS, "label": "molar mass of ZnO"})
    rows = client.get("/api/data/quantities",
                      params={"graph": DATA}).json()["quantities"]
    assert len(rows) == 1
    assert rows[0]["label"] == "molar mass of ZnO"


def test_quantity_iri_must_be_in_artefact_space(client):
    """Self-containment: records never layer over foreign nodes."""
    r = client.put("/api/data/quantity", json={
        "iri": "https://example.org/other#molarMass", "label": "x"})
    assert r.status_code == 422
    assert "IRI space" in r.json()["detail"]


def test_quantity_values_roundtrip(client):
    client.put("/api/data/quantity",
               json={"iri": MOLARMASS, "label": "molar mass"})
    r = client.put("/api/data/quantity/values",
                   json={"iri": MOLARMASS, "values": {"": 81.39}})
    assert r.status_code == 200, r.text
    assert r.json()["values"] == {"": 81.39}
    # Cells exist typed in the artefact graph.
    store = graph_store.get_store()
    g = store.dataset.get_context(URIRef(DATA))
    q = URIRef(MOLARMASS)
    cell = next(g.objects(q, PROMO["valueCell"]))
    assert (cell, RDF.type, PROMO["ValueCell"]) in g


def test_quantity_unit_vector_roundtrip_and_width_gate(client):
    """Ruled 2026-12-10 (Q3-A): records carry the 8-exponent
    unitVector as verification metadata — the import transformation's
    machine-checkable target."""
    molar_mass = [0, 0, -1, 1, 0, 0, 0, 0]   # mass·amount⁻¹
    r = client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "molar mass",
        "unitVector": molar_mass})
    assert r.status_code == 200, r.text
    assert r.json()["unitVector"] == molar_mass
    rows = client.get("/api/data/quantities",
                      params={"graph": DATA}).json()["quantities"]
    assert rows[0]["unitVector"] == molar_mass
    # Width/type violations are client errors — never silently stored.
    for bad in ([0, 0, -1, 1, 0, 0, 0], [0] * 7 + [0.5], [0] * 9):
        r = client.put("/api/data/quantity", json={
            "iri": MOLARMASS, "label": "x", "unitVector": bad})
        assert r.status_code == 422, bad
    # Upsert without the field clears it — replace semantics throughout.
    client.put("/api/data/quantity",
               json={"iri": MOLARMASS, "label": "molar mass"})
    rows = client.get("/api/data/quantities",
                      params={"graph": DATA}).json()["quantities"]
    assert rows[0]["unitVector"] is None


def test_quantity_values_missing_record_404(client):
    r = client.put("/api/data/quantity/values",
                   json={"iri": MOLARMASS, "values": {"": 1.0}})
    assert r.status_code == 404


def test_quantity_table_roundtrip_and_method_gate(client):
    store = graph_store.get_store()
    client.put("/api/data/quantity",
               json={"iri": KAPPA_T, "label": "conductivity"})
    temp = f"{DATA}#temperature"
    client.put("/api/data/quantity",
               json={"iri": temp, "label": "temperature"})
    kelvin = [0, 0, 0, 0, 1, 0, 0, 0]   # temperature exponent
    body = {
        "iri": KAPPA_T,
        "axes": [{"variable": temp, "units": kelvin,
                  "grid": [298.0, 323.0]}],
        "values": [1.2, 1.5],
        "method": _method_iri(store),
    }
    r = client.put("/api/data/quantity/table", json=body)
    assert r.status_code == 200, r.text
    tab = r.json()["table"]
    assert tab["values"] == [1.2, 1.5]
    assert tab["axes"][0]["grid"] == [298.0, 323.0]
    assert tab["method"] == _method_iri(store)
    # Length mismatch is a curation error, surfaced as a clean 422.
    bad = dict(body, values=[1.0])
    r = client.put("/api/data/quantity/table", json=bad)
    assert r.status_code == 422
    assert "!=" in r.json()["detail"]
    # An unseeded method literal never passes — R-DATA-16 enforcement.
    bad2 = dict(body, method="https://example.org/adhoc#mySpline")
    r = client.put("/api/data/quantity/table", json=bad2)
    assert r.status_code == 422
    assert "ontology-seeded" in r.json()["detail"]
    # Axis units follow the 8-element unitVector convention.
    bad3 = dict(body, axes=[dict(body["axes"][0],
                                 units=[0, 0, 0, 1, 0, 0, 0])])
    r = client.put("/api/data/quantity/table", json=bad3)
    assert r.status_code == 422
    assert "8 integer" in r.json()["detail"]


def test_delete_quantity_cascades(client):
    client.put("/api/data/quantity",
               json={"iri": MOLARMASS, "label": "molar mass"})
    client.put("/api/data/quantity/values",
               json={"iri": MOLARMASS, "values": {"": 81.39}})
    r = client.delete("/api/data/quantity",
                      params={"iri": MOLARMASS})
    assert r.status_code == 200, r.text
    assert r.json()["quantities"] == []
    store = graph_store.get_store()
    g = store.dataset.get_context(URIRef(DATA))
    assert list(g.subjects(PROMO["valueCell"], None)) == []
    assert (URIRef(MOLARMASS), None, None) not in g
    # Deleting a hole is loud.
    assert client.delete("/api/data/quantity",
                         params={"iri": MOLARMASS}).status_code == 404


# ---------------------------------------------------------------------------
# The loop closure: author → freeze → resolve
# ---------------------------------------------------------------------------

def test_authored_data_resolves_into_model(client):
    """End-to-end across the two endpoint surfaces: values authored
    through /api/data are exactly what /values/resolve adopts."""
    store = graph_store.get_store()
    client.put("/api/data/subject", json={"subjectKey": "k-zno"})
    client.put("/api/data/quantity",
               json={"iri": MOLARMASS, "label": "molar mass"})
    client.put("/api/data/quantity/values",
               json={"iri": MOLARMASS, "values": {"": 81.39}})
    store.freeze_version("v1", DATA)
    model = "https://example.org/model-zinc"
    store.create_artefact_graph(
        model, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)],
        uses_data=[DATA])
    g = store.dataset.get_context(URIRef(DATA))
    cell = str(next(g.objects(URIRef(MOLARMASS), PROMO["valueCell"])))
    r = client.post("/api/instantiate/values/resolve",
                    params={"graph": model},
                    json={
                        "sourceGraph": f"{DATA}/v1",
                        "resolutions": [{
                            "variable": f"{model}#M_ZnO", "key": "",
                            "sourceCell": cell}],
                    })
    assert r.status_code == 200, r.text
    row = r.json()["resolved"][0]
    assert row["value"] == 81.39
    assert row["valueReference"] == cell
    assert row["resolvedVersion"] == "v1"


# ---------------------------------------------------------------------------
# feedsVariable — optional matching hints, pin-required (R-DATA-21)
# ---------------------------------------------------------------------------

LIB = "https://example.org/library"
LIB_VAR = f"{LIB}#V_7"
ONTO_CONST = ("https://w3id.org/promo/ontology#const_zero")


def _make_library(store):
    store.create_artefact_graph(
        LIB, "Library", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    gl = store.dataset.get_context(URIRef(LIB))
    gl.add((URIRef(LIB_VAR), RDF.type, PROMO["Variable"]))


def test_feeds_variable_pin_required_then_remediated(client):
    """Ruled 2026-12-10: the reference is pin-required per the
    R-DATA-5 precedent — you may only reference what you can see."""
    store = graph_store.get_store()
    _make_library(store)
    # Without the usesLibrary pin the reference is refused — loudly,
    # with the remediation named.
    r = client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "molar mass",
        "feedsVariable": [LIB_VAR]})
    assert r.status_code == 422
    assert "resolution scope" in r.json()["detail"]
    assert "usesLibrary" in r.json()["detail"]
    # Pinning the owning line is the remediation — then the same
    # write lands and roundtrips.
    gd = store.dataset.get_context(URIRef(DATA))
    gd.add((URIRef(DATA), PROMO["usesLibrary"], URIRef(LIB)))
    r = client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "molar mass",
        "feedsVariable": [LIB_VAR]})
    assert r.status_code == 200, r.text
    assert r.json()["feedsVariable"] == [LIB_VAR]
    rows = client.get("/api/data/quantities",
                      params={"graph": DATA}).json()["quantities"]
    assert rows[0]["feedsVariable"] == [LIB_VAR]


def test_feeds_variable_ontology_scope_accepted(client):
    """The fixture pins the ontology — seeded constants are visible,
    so referencing them needs no extra pin (scope-transitive)."""
    r = client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "molar mass",
        "feedsVariable": [ONTO_CONST]})
    assert r.status_code == 200, r.text
    assert r.json()["feedsVariable"] == [ONTO_CONST]


def test_feeds_variable_nonexistent_refused(client):
    r = client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "x",
        "feedsVariable": ["https://example.org/nowhere#V_99"]})
    assert r.status_code == 422


def test_feeds_variable_replace_semantics(client):
    client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "molar mass",
        "feedsVariable": [ONTO_CONST]})
    # Upsert with a different list replaces; upsert without clears.
    client.put("/api/data/quantity", json={
        "iri": MOLARMASS, "label": "molar mass"})
    rows = client.get("/api/data/quantities",
                      params={"graph": DATA}).json()["quantities"]
    assert rows[0]["feedsVariable"] == []


def test_quantities_expose_cell_iris(client):
    """The resolve picker adopts by cell IRI — the read carries them
    per coordinate key."""
    client.put("/api/data/quantity",
               json={"iri": MOLARMASS, "label": "molar mass"})
    client.put("/api/data/quantity/values",
               json={"iri": MOLARMASS, "values": {"": 81.39}})
    rows = client.get("/api/data/quantities",
                      params={"graph": DATA}).json()["quantities"]
    cells = rows[0]["cells"]
    assert set(cells) == {""}
    assert cells[""]["value"] == 81.39
    assert cells[""]["cell"].startswith(DATA)


# ---------------------------------------------------------------------------
# coefficientsFor — the empirical-model backlink (ruled 2026-12-11)
# ---------------------------------------------------------------------------

CLOSURE = "https://example.org/closure-tableIV"


def _make_closure(store):
    store.create_artefact_graph(
        CLOSURE, "Closure", uses=[str(store.ONTOLOGY_GRAPH_IRI)])


def test_coefficients_for_roundtrip(client):
    """The backlink is artefact-level meaning: a URIRef on the graph
    IRI naming the closure line this artefact's records are the
    fitted coefficient set of.  Fitted coefficients belong to exactly
    one empirical model form — never to the physical property."""
    store = graph_store.get_store()
    _make_closure(store)
    r = client.get("/api/data/coefficients-for", params={"graph": DATA})
    assert r.status_code == 200
    assert r.json()["coefficientsFor"] == ""
    r = client.put("/api/data/coefficients-for",
                   json={"coefficientsFor": CLOSURE})
    assert r.status_code == 200, r.text
    r = client.get("/api/data/coefficients-for", params={"graph": DATA})
    assert r.json()["coefficientsFor"] == CLOSURE
    # …as a resource reference on the graph IRI itself, not a literal.
    g = store.dataset.get_context(URIRef(DATA))
    assert (URIRef(DATA), PROMO["coefficientsFor"], URIRef(CLOSURE)) in g
    # Replace semantics — one backlink, never a collection: the
    # coefficient set of exactly one empirical model form.
    other = "https://example.org/closure-other"
    store.create_artefact_graph(
        other, "Closure", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    client.put("/api/data/coefficients-for",
               json={"coefficientsFor": other})
    assert len(list(g.objects(URIRef(DATA),
                              PROMO["coefficientsFor"]))) == 1


def test_coefficients_for_rejects_empty(client):
    r = client.put("/api/data/coefficients-for",
                   json={"coefficientsFor": "  "})
    assert r.status_code == 422


def test_coefficients_for_target_must_exist(client):
    """The backlink names an existing artefact line — a dangling
    IRI is a curation error, never stored."""
    r = client.put("/api/data/coefficients-for", json={
        "coefficientsFor": "https://example.org/no-such-closure"})
    assert r.status_code == 422
    assert "no such artefact" in r.json()["detail"]


# ---------------------------------------------------------------------------
# inputUnitConvention — R-DATA-26 verification metadata
# ---------------------------------------------------------------------------


def _unitcomp(store, frag):
    return str(store.mint_iri(store.ONTOLOGY_GRAPH_IRI, frag))


def test_unit_conventions_roundtrip_replace_and_clear(client):
    """Declarations are resource references on the artefact graph IRI,
    multi-valued with replace semantics; the empty list is the honest
    no-convention state, not a missing-curation default."""
    store = graph_store.get_store()
    mol = _unitcomp(store, "unitcomp_mol_cm3")
    density = _unitcomp(store, "unitcomp_g_cm3")
    r = client.get("/api/data/unit-conventions", params={"graph": DATA})
    assert r.status_code == 200
    assert r.json()["unitConventions"] == []

    r = client.put("/api/data/unit-conventions",
                   json={"unitConventions": [mol, density]})
    assert r.status_code == 200, r.text
    assert r.json()["unitConventions"] == sorted([mol, density])
    g = store.dataset.get_context(URIRef(DATA))
    assert (URIRef(DATA), PROMO["inputUnitConvention"], URIRef(mol)) in g
    assert (URIRef(DATA), PROMO["inputUnitConvention"], URIRef(density)) in g

    # Replace, never accumulate.
    client.put("/api/data/unit-conventions",
               json={"unitConventions": [mol]})
    assert [str(o) for o in g.objects(
        URIRef(DATA), PROMO["inputUnitConvention"])] == [mol]

    # Clearing is explicit and legal.
    r = client.put("/api/data/unit-conventions",
                   json={"unitConventions": []})
    assert r.status_code == 200
    assert r.json()["unitConventions"] == []
    assert (URIRef(DATA), PROMO["inputUnitConvention"], None) not in g


def test_unit_conventions_reject_non_composition(client):
    store = graph_store.get_store()
    r = client.put("/api/data/unit-conventions", json={
        "unitConventions": [MOLARMASS]})
    assert r.status_code == 422
    assert "unit-composition" in r.json()["detail"]
    g = store.dataset.get_context(URIRef(DATA))
    assert (URIRef(DATA), PROMO["inputUnitConvention"], None) not in g


def test_unit_conventions_require_visible_ontology(client):
    store = graph_store.get_store()
    lonely = "https://example.org/data-lonely"
    store.create_artefact_graph(lonely, "Data")
    mol = _unitcomp(store, "unitcomp_mol_cm3")
    r = client.put(f"/api/data/unit-conventions?graph={lonely}",
                   json={"unitConventions": [mol]})
    assert r.status_code == 422
    assert "visible" in r.json()["detail"]
