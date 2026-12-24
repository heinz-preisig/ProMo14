"""Single-mint-authority regression tests (ruled 2026-12-24).

The store counter is the only place internalIDs are generated.
Write paths preserve-or-mint: an existing record keeps its stored id,
a new one mints fresh — client-supplied ids are never honoured.  Ids
double as IRI fragments, codegen names and document hyperlink numbers,
so a client-dictated id can collide with a live subject or drift
between file and store.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from rdflib import URIRef
from rdflib.namespace import RDF

from backend.core import graph_store
from backend.core.graph_store import PROMO, get_store
from backend.main import app
from backend.testing import GraphClient

ONTO = "https://w3id.org/promo/ontology"
LIB = "https://example.org/lib"
CLO = "https://example.org/clo"

NUMERIC_V = re.compile(r"^V_\d+$")
NUMERIC_E = re.compile(r"^E_\d+$")


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(
            app, graph_iri="https://w3id.org/promo/ontology") as c:
        store = get_store()
        store.create_artefact_graph(LIB, "Library", uses=[ONTO])
        store.create_artefact_graph(CLO, "Closure", uses_library=[LIB])
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


def _var(iri, label, internal_id="V_client_invented", equations=None):
    return {
        "iri": iri,
        "label": label,
        "internal_id": internal_id,
        "aliases": {"global_ID": iri},
        "network": "root",
        "units": [-2, 2, 0, 1, -1, 0, 0, 0],
        "tokens": [],
        "index_structures": [],
        "classifications": {},
        "equations": equations or {},
    }


def test_variable_create_ignores_client_internal_id(client):
    # Client IRI present: the id derives from the IRI fragment (the
    # keyed migration enforces fragment == id) — the invented
    # internal_id in the payload is ignored.
    r = client.post(f"/api/equation/variables?graph={LIB}",
                    json=_var(f"{LIB}#V_x", "x"))
    assert r.status_code == 200, r.text
    assert r.json()["internal_id"] == "V_x"
    assert r.json()["internal_id"] != "V_client_invented"


def test_variable_create_without_iri_mints_numeric(client):
    # No client IRI: the store counter mints — the only generation
    # site — and the IRI derives from the minted id.
    payload = _var(f"{LIB}#ignored", "xnum")
    payload["iri"] = ""
    r = client.post(f"/api/equation/variables?graph={LIB}", json=payload)
    assert r.status_code == 200, r.text
    assert NUMERIC_V.match(r.json()["internal_id"])
    assert r.json()["iri"].endswith("#" + r.json()["internal_id"])


def test_variable_create_fragment_collision_409(client):
    # A second variable keyed on the same fragment as an existing
    # record in another graph collides in the codegen namespace.
    r1 = client.post(f"/api/equation/variables?graph={LIB}",
                     json=_var(f"{LIB}#V_dup", "dup"))
    assert r1.status_code == 200, r1.text
    r2 = client.post(f"/api/equation/variables?graph={CLO}",
                     json=_var(f"{CLO}#V_dup", "dup2"))
    assert r2.status_code == 409, r2.text


def test_variable_update_preserves_stored_id(client):
    iri = f"{LIB}#V_y"
    r1 = client.post(f"/api/equation/variables?graph={LIB}",
                     json=_var(iri, "y"))
    assert r1.status_code == 200, r.text
    minted = r1.json()["internal_id"]
    # Re-post with a *different* client-supplied id — stored id wins.
    r2 = client.post(f"/api/equation/variables?graph={LIB}",
                     json=_var(iri, "y", internal_id="V_other_invented"))
    assert r2.status_code == 200, r2.text
    assert r2.json()["internal_id"] == minted


def _author_c0(client, graph=LIB):
    r = client.post(f"/api/equation/variables?graph={graph}",
                    json=_var(f"{graph}#V_c0", "c0"))
    assert r.status_code == 200, r.text


def test_nested_equation_create_ignores_client_id(client):
    _author_c0(client)
    eqs = {"E_client_frag": {
        "iri": f"{LIB}#E_client_frag",
        "rhs": "( c0 + c0 )",
        "internal_id": "E_client_invented",
        "equation_class": "generic",
    }}
    r = client.post(f"/api/equation/variables?graph={LIB}",
                    json=_var(f"{LIB}#V_z", "z", equations=eqs))
    assert r.status_code == 200, r.text
    out = r.json()["equations"]
    assert len(out) == 1
    eq = next(iter(out.values()))
    assert NUMERIC_E.match(eq["internal_id"])


def test_nested_equation_update_preserves_stored_id(client):
    _author_c0(client)
    eqs = {"k": {
        "iri": f"{LIB}#E_k",
        "rhs": "( c0 + c0 )",
        "equation_class": "generic",
    }}
    iri = f"{LIB}#V_w"
    r1 = client.post(f"/api/equation/variables?graph={LIB}",
                     json=_var(iri, "w", equations=eqs))
    assert r1.status_code == 200, r.text
    eq1 = next(iter(r1.json()["equations"].values()))
    # Round-trip: echo the equation back with a *wrong* client id.
    eqs2 = {"k": dict(eq1, internal_id="E_tampered")}
    r2 = client.post(f"/api/equation/variables?graph={LIB}",
                     json=_var(iri, "w", equations=eqs2))
    assert r2.status_code == 200, r2.text
    eq2 = next(iter(r2.json()["equations"].values()))
    assert eq2["internal_id"] == eq1["internal_id"]


def test_sequential_mints_never_collide(client):
    _author_c0(client)
    eqs = {
        "a": {"iri": f"{LIB}#E_a",
              "rhs": "( c0 + c0 )",
              "equation_class": "generic"},
        "b": {"iri": f"{LIB}#E_b",
              "rhs": "( c0 * c0 )",
              "equation_class": "generic"},
    }
    r = client.post(f"/api/equation/variables?graph={LIB}",
                    json=_var(f"{LIB}#V_q", "q", equations=eqs))
    assert r.status_code == 200, r.text
    ids = [e["internal_id"] for e in r.json()["equations"].values()]
    assert len(set(ids)) == 2


def test_alternative_invented_id_mints_fresh_not_replace(client):
    # Canonical variable in the library, closure-local coefficient,
    # then two alternatives posts with the same invented client id —
    # they must NOT collapse onto each other.
    client.post(f"/api/equation/variables?graph={LIB}",
                json=_var(f"{LIB}#V_cp", "Cp"))
    _author_c0(client, CLO)
    body = {"variable": f"{LIB}#V_cp", "rhs": "c0",
            "internal_id": "E_invented"}
    r1 = client.post(f"/api/equation/alternatives?graph={CLO}", json=body)
    assert r1.status_code == 200, r1.text
    r2 = client.post(f"/api/equation/alternatives?graph={CLO}", json=body)
    assert r2.status_code == 200, r2.text
    assert r1.json()["iri"] != r2.json()["iri"]
    assert NUMERIC_E.match(r1.json()["internal_id"])
    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    eqs = list(clo.subjects(RDF.type, PROMO["Equation"]))
    assert len(eqs) == 2


def test_alternative_echo_replaces(client):
    client.post(f"/api/equation/variables?graph={LIB}",
                json=_var(f"{LIB}#V_cp", "Cp"))
    _author_c0(client, CLO)
    r1 = client.post(f"/api/equation/alternatives?graph={CLO}",
                     json={"variable": f"{LIB}#V_cp", "rhs": "c0"})
    assert r1.status_code == 200, r1.text
    minted = r1.json()["internal_id"]
    r2 = client.post(f"/api/equation/alternatives?graph={CLO}",
                     json={"variable": f"{LIB}#V_cp", "rhs": "c0",
                           "internal_id": minted})
    assert r2.status_code == 200, r2.text
    assert r2.json()["iri"] == r1.json()["iri"]
    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    assert len(list(clo.subjects(RDF.type, PROMO["Equation"]))) == 1


def test_round_trip_ids_stable(client):
    _author_c0(client)
    r = client.post(f"/api/equation/variables?graph={LIB}",
                    json=_var(f"{LIB}#V_rt", "rt", equations={
                        "k": {"iri": f"{LIB}#E_rt",
                              "rhs": "( c0 + c0 )",
                              "equation_class": "generic"}}))
    assert r.status_code == 200, r.text
    var_id = r.json()["internal_id"]
    eq_id = next(iter(r.json()["equations"].values()))["internal_id"]
    store = get_store()
    store.save()
    store2 = graph_store.RdfStore()
    store2.load()
    lib = store2.dataset.graph(URIRef(LIB))
    assert str(lib.value(URIRef(f"{LIB}#V_rt"),
                         PROMO["internalID"])) == var_id
    eq_subjects = list(lib.subjects(RDF.type, PROMO["Equation"]))
    assert str(lib.value(eq_subjects[0], PROMO["internalID"])) == eq_id


def test_audit_detects_collision_and_format():
    from backend.equation.consistency import audit_internal_ids
    entries = [
        ("Variable", "V_1", "g#a", "g"),
        ("Variable", "V_1", "g#b", "g"),      # collision
        ("Equation", "E_semantic", "g#e1", "g"),  # format violation
        ("Equation", "E_3", "g#e2", "g"),
        ("Variable", "const_F", "o#const_F", "o"),  # seed frag: legal
    ]
    findings = audit_internal_ids(entries)
    kinds = {f["kind"] for f in findings}
    assert "id-collision" in kinds
    assert "id-format" in kinds
    format_subjects = [f["subject"] for f in findings
                       if f["kind"] == "id-format"]
    assert format_subjects == ["g#e1"]
    # The seed frag on a variable is conforming — no finding for it.
    assert all("const_F" not in str(f.get("subjects", []))
               and f.get("subject") != "o#const_F" for f in findings)


def test_high_water_persists_across_reload(client):
    """A minted id raises the persisted high-water floor — after a
    reload the counter never drops below it even when the top record
    is gone."""
    payload = _var("", "hw")
    payload["iri"] = ""
    r = client.post(f"/api/equation/variables?graph={LIB}", json=payload)
    assert r.status_code == 200, r.text
    minted = r.json()["internal_id"]
    n = int(minted.split("_")[1])
    store = get_store()
    store.save()
    store2 = graph_store.RdfStore()
    store2.load()
    marks = store2._high_water()
    assert marks.get("V", 0) >= n


def test_deleted_top_id_not_reminted_after_reload(client):
    """Delete the highest-numbered variable, reload — its number must
    stay out of the pool: a printed document reference must never
    rebind to a different record."""
    r1 = client.post(f"/api/equation/variables?graph={LIB}",
                     json=_var(f"{LIB}#V_keep", "keep"))
    assert r1.status_code == 200, r1.text
    payload = _var("", "ephemeral")
    payload["iri"] = ""
    r2 = client.post(f"/api/equation/variables?graph={LIB}", json=payload)
    assert r2.status_code == 200, r2.text
    top_iri = r2.json()["iri"]
    top_id = r2.json()["internal_id"]
    n = int(top_id.split("_")[1])
    # Remove the top record entirely, persist, reload.
    store = get_store()
    lib = store.dataset.graph(URIRef(LIB))
    lib.remove((URIRef(top_iri), None, None))
    store.save()
    store2 = graph_store.RdfStore()
    store2.load()
    fresh = store2.next_internal_id("V")
    assert int(fresh.split("_")[1]) > n
