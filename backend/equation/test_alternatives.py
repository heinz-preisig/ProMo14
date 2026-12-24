"""POST /api/equation/alternatives — the closure consumption write path.

Ruled 2026-12-11 (root-formulation ruling): empirical closures supply
form equations as alternatives on canonical variables, hosted in the
closure graph, anchored sparse.  The endpoint validates pin visibility
and rhs checkability in the requested graph's scope, refuses home-graph
writes (the normal path owns those), and replaces per internal id.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from rdflib import URIRef
from rdflib.namespace import RDF

from backend.core import graph_store
from backend.core.graph_store import PROMO, get_store
from backend.main import app
from backend.ontology.rdf_context import scoped_context
from backend.testing import GraphClient

ONTO = "https://w3id.org/promo/ontology"
LIB = "https://example.org/lib"
CLO = "https://example.org/clo"
CP = f"{LIB}#V_cp"
C0 = f"{CLO}#V_c0"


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


def _author_cp(client):
    """Canonical heat capacity in the library-like graph."""
    var = {
        "iri": CP,
        "label": "Cp",
        "internal_id": "V_cp",
        "aliases": {"global_ID": CP},
        "network": "physical",
        "units": [-2, 2, 0, 1, -1, 0, 0, 0],
        "tokens": [],
        "index_structures": [],
        "classifications": {},
        "equations": {},
    }
    r = client.post(f"/api/equation/variables?graph={LIB}", json=var)
    assert r.status_code == 200, r.text


def _author_c0(client):
    """The closure-local coefficient the form equation references."""
    var = {
        "iri": C0,
        "label": "c0",
        "internal_id": "V_c0",
        "aliases": {"global_ID": C0},
        "network": "physical",
        "units": [-2, 2, 0, 1, -1, 0, 0, 0],
        "tokens": [],
        "index_structures": [],
        "classifications": {},
        "equations": {},
    }
    r = client.post(f"/api/equation/variables?graph={CLO}", json=var)
    assert r.status_code == 200, r.text


def _post_alternative(client, rhs="physical!c0", internal_id="E_cp_const",
                      variable=CP, graph=CLO):
    return client.post(
        f"/api/equation/alternatives?graph={graph}",
        json={"variable": variable, "rhs": rhs,
              "internal_id": internal_id,
              "doc": "constant-cp form — closure consumption test"})


def test_alternative_lands_in_closure_graph(client):
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["graph"] == CLO
    assert body["iri"].startswith(f"{CLO}#")
    assert body["incidence_list"] == [C0]

    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    eq = URIRef(body["iri"])
    assert (eq, RDF.type, PROMO["Equation"]) in clo
    assert (URIRef(CP), PROMO["hasEquation"], eq) in clo
    # The library graph stays clean — nothing lands home.
    lib = store.dataset.graph(URIRef(LIB))
    assert (eq, None, None) not in lib
    assert (URIRef(CP), PROMO["hasEquation"], eq) not in lib


def test_alternative_merged_in_closure_scope_only(client):
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    store = get_store()
    ctx_clo = scoped_context(store, CLO)
    iris = {e["iri"]
            for e in getattr(ctx_clo.variables()[CP], "equations").values()}
    assert eq_iri in iris
    # Metadata home-preference end-to-end through the write path.
    assert ctx_clo.variables()[CP].label == "Cp"

    ctx_lib = scoped_context(store, LIB)
    iris = {e["iri"]
            for e in getattr(ctx_lib.variables()[CP], "equations").values()}
    assert eq_iri not in iris


def test_canonical_tree_attached(client):
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    eq = URIRef(r.json()["iri"])
    from backend.equation.canonical_rdf import RHS_EXPRESSION
    assert (eq, RHS_EXPRESSION, None) in clo


def test_alternative_stamps_in_domain(client):
    """The write path must produce the fully-formed record directly —
    ``inDomain`` is the canonical domain predicate (416 uses
    dataset-wide); the wrong ``promo:domain`` spelling left the load
    migration re-healing every boot, dirtying the §7 round-trip."""
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    eq = URIRef(r.json()["iri"])
    assert (eq, PROMO["inDomain"], None) in clo
    assert (eq, PROMO["domain"], None) not in clo


def test_home_graph_write_refused(client):
    _author_cp(client)
    r = _post_alternative(client, graph=LIB)
    assert r.status_code == 422
    assert "home" in r.text


def test_unpinned_variable_refused(client):
    """A variable that doesn't resolve in the closure's scope can never
    be anchored there — pin discipline is enforced at the write."""
    _author_c0(client)
    r = client.post(
        f"/api/equation/alternatives?graph={CLO}",
        json={"variable": "https://example.org/nowhere#V_x",
              "rhs": "physical!c0", "internal_id": "E_x"})
    assert r.status_code == 422
    assert "scope" in r.text


def test_uncheckable_rhs_rejected_before_mutation(client):
    _author_cp(client)
    r = client.post(
        f"/api/equation/alternatives?graph={CLO}",
        json={"variable": CP, "rhs": "physical!nonexistent_coeff",
              "internal_id": "E_bad"})
    assert r.status_code == 422
    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    assert len(list(clo.subjects(RDF.type, PROMO["Equation"]))) == 0


def test_replace_semantics_per_internal_id(client):
    _author_cp(client)
    _author_c0(client)
    r1 = _post_alternative(client)
    assert r1.status_code == 200, r1.text
    # Single mint authority (ruled 2026-12-24): replace keys on the
    # server-minted id echoed back from the first post — a client-
    # invented id never matches and would mint a fresh equation.
    minted = r1.json()["internal_id"]
    r2 = client.post(
        f"/api/equation/alternatives?graph={CLO}",
        json={"variable": CP, "rhs": "( physical!c0 + physical!c0 )",
              "internal_id": minted})
    assert r2.status_code == 200, r2.text
    assert r2.json()["iri"] == r1.json()["iri"]
    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    eqs = list(clo.subjects(RDF.type, PROMO["Equation"]))
    assert len(eqs) == 1
    rhs = str(clo.value(eqs[0], PROMO["rhs"]))
    assert "c0 + physical!c0" in rhs or "+" in rhs


def _put_home_record(client, equations):
    """Round-trip the canonical variable through the normal write
    path — the shape an editor produces after the scoped merge echoes
    foreign alternatives into the equation list."""
    payload = {
        "iri": CP,
        "label": "Cp",
        "internal_id": "V_cp",
        "aliases": {"global_ID": CP},
        "network": "physical",
        "units": [-2, 2, 0, 1, -1, 0, 0, 0],
        "tokens": [],
        "index_structures": [],
        "classifications": {},
        "equations": equations,
    }
    from urllib.parse import quote
    return client.put(
        f"/api/equation/variables/{quote(CP, safe='')}?graph={LIB}",
        json=payload)


def test_home_write_never_rehomes_foreign_echo(client):
    """R-DATA-24 ownership partitioning: the merged editor round-trip
    carries foreign alternatives in the payload; an unchanged echo is
    dropped silently — its triples must never land in the home graph,
    and the foreign anchor alone owns the hasEquation link."""
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    echo = {"E_cp_const": {"iri": eq_iri, "rhs": "physical!c0"}}
    r = _put_home_record(client, echo)
    assert r.status_code == 200, r.text

    store = get_store()
    lib = store.dataset.graph(URIRef(LIB))
    eq = URIRef(eq_iri)
    # nothing of the foreign equation lands home — no triples, no link
    assert (eq, None, None) not in lib
    assert (URIRef(CP), PROMO["hasEquation"], eq) not in lib
    # the owning graph is untouched and complete
    clo = store.dataset.graph(URIRef(CLO))
    assert (eq, RDF.type, PROMO["Equation"]) in clo
    assert (URIRef(CP), PROMO["hasEquation"], eq) in clo


def test_home_write_rejects_edited_foreign_equation(client):
    """Editing foreign content through the home record is a 422 —
    alternatives are authored through their owning graph's endpoint."""
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    edited = {"E_cp_const": {"iri": eq_iri,
                             "rhs": "( physical!c0 + physical!c0 )"}}
    r = _put_home_record(client, edited)
    assert r.status_code == 422
    assert eq_iri in r.text

    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    eq = URIRef(eq_iri)
    # no mutation anywhere — the owning graph keeps the original rhs
    assert str(clo.value(eq, PROMO["rhs"])) == "physical!c0"
    lib = store.dataset.graph(URIRef(LIB))
    assert (eq, None, None) not in lib


def _echoed_equation(client, eq_iri):
    """The foreign echo exactly as the scoped merge surfaces it —
    the shape a real editor round-trip carries back."""
    store = get_store()
    ctx = scoped_context(store, CLO)
    echo = next(e for e in getattr(
        ctx.variables()[CP], "equations").values()
        if e["iri"] == eq_iri)
    # Response payloads spell the absent class as null; the write
    # schema's default is the same content.
    echo = {k: v for k, v in echo.items() if not k.startswith("_")}
    if echo.get("equation_class") is None:
        echo["equation_class"] = "generic"
    echo.pop("time_integral", None)
    return echo


def test_full_echo_roundtrip_unchanged_drops_silently(client):
    """A full-fidelity echo — every authored field explicitly sent,
    all unchanged — is still dropped silently: nothing re-homes."""
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    echo = _echoed_equation(client, eq_iri)
    r = _put_home_record(client, {"E_cp_const": echo})
    assert r.status_code == 200, r.text

    store = get_store()
    lib = store.dataset.graph(URIRef(LIB))
    eq = URIRef(eq_iri)
    assert (eq, None, None) not in lib
    assert (URIRef(CP), PROMO["hasEquation"], eq) not in lib


def test_home_write_rejects_edited_foreign_doc(client):
    """Metadata-only edits of foreign content are edits — an unchanged
    rhs no longer launders them through the silent-drop path."""
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    echo = _echoed_equation(client, eq_iri)
    echo["doc"] = "rewritten through the home record"
    r = _put_home_record(client, {"E_cp_const": echo})
    assert r.status_code == 422
    assert eq_iri in r.text

    store = get_store()
    clo = store.dataset.graph(URIRef(CLO))
    assert str(clo.value(URIRef(eq_iri), PROMO["doc"])) == \
        "constant-cp form — closure consumption test"


def test_home_write_rejects_edited_foreign_network(client):
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    echo = _echoed_equation(client, eq_iri)
    echo["network"] = "electrochemical"
    echo["domain_iri"] = None
    r = _put_home_record(client, {"E_cp_const": echo})
    assert r.status_code == 422
    assert eq_iri in r.text


def test_home_write_rejects_edited_foreign_class(client):
    _author_cp(client)
    _author_c0(client)
    r = _post_alternative(client)
    assert r.status_code == 200, r.text
    eq_iri = r.json()["iri"]

    echo = _echoed_equation(client, eq_iri)
    echo["equation_class"] = "balance"
    r = _put_home_record(client, {"E_cp_const": echo})
    assert r.status_code == 422
    assert eq_iri in r.text
