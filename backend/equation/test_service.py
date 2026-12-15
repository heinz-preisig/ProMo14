"""Endpoint regression tests for ``/api/equation/check``.

5396acd added ``*_domain_iri`` fields to ``CheckRequest`` and
``_build_space`` forwarded them to ``CompileSpace.__init__``, which never
accepted the kwargs — every call returned 500.  Unit tests of
``check()`` itself could not catch that drift; these go through HTTP.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS

from backend.core import graph_store
from backend.main import app
from backend.testing import GraphClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PROMO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(graph_store, "_STORE", None)
    with GraphClient(
            app, graph_iri="https://w3id.org/promo/ontology") as c:
        yield c
    monkeypatch.setattr(graph_store, "_STORE", None)


BASE = "https://w3id.org/promo/ontology"


def _var(tag: str, **over):
    v = {"iri": f"{BASE}#{tag}", "label": tag, "network": "root",
         "type": "state"}
    v.update(over)
    return v


def test_context_refreshes_rhs_latex_on_alias_edit(client):
    """Stored rhs_latex is a save-time cache — an alias edit on a
    *referenced* variable must re-render the referencing equation in
    /context, not serve the stale symbol."""
    v_a = {"iri": f"{BASE}#V_a", "label": "a", "internal_id": "V_a",
           "aliases": {"global_ID": "V_a"}, "network": "root",
           "units": [0] * 8, "index_structures": [], "equations": {}}
    eq = {"iri": f"{BASE}#E_b", "lhs": f"{BASE}#V_b", "rhs": "sqrt(a)",
          "network": "root"}
    v_b = {"iri": f"{BASE}#V_b", "label": "b", "internal_id": "V_b",
           "aliases": {"global_ID": "V_b"}, "network": "root",
           "units": [0] * 8, "index_structures": [],
           "equations": {"root": eq}}
    for v in (v_a, v_b):
        r = client.post("/api/equation/variables", json=v)
        assert r.status_code == 200, r.text

    # Edit a's latex alias — b's equation references it.
    r = client.post("/api/equation/variables", json={
        **v_a, "aliases": {"global_ID": "V_a", "latex": "\\alpha"}})
    assert r.status_code == 200, r.text

    ctx = client.get("/api/equation/context").json()
    stored_b = next(v for v in ctx["variables"] if v["label"] == "b")
    latex = next(iter(stored_b["equations"].values()))["rhs_latex"]
    assert "\\alpha" in latex


def test_check_plain_expression(client):
    r = client.post("/api/equation/check", json={
        "text": "a + b",
        "lhs": "a",
        "variables": [_var("V_a", label="a"), _var("V_b", label="b")],
    })
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True


def test_check_instantiate_constant(client):
    """``Instantiate(c)`` with a constant-class LHS declares the value
    slot — incidence stays empty (type-level reference, ADR-008)."""
    r = client.post("/api/equation/check", json={
        "text": "Instantiate(c)",
        "lhs": "c",
        "variables": [_var("V_c", label="c", type="constant")],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["incidence"] == []


def test_check_instantiate_state_var_rejected(client):
    """A state variable may not sit on an Instantiate LHS — the error is
    a proper ``ok: false`` response, not a 500."""
    r = client.post("/api/equation/check", json={
        "text": "Instantiate(c)",
        "lhs": "c",
        "variables": [_var("V_c", label="c", type="state")],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False
    assert "constant" in body["error"] or "parameter" in body["error"]


@pytest.mark.parametrize("text", ["setPoint - u", "setPoint * u"])
def test_signal_membership_does_not_create_algebra(client, text):
    r = client.post("/api/equation/check", json={
        "text": text,
        "variables": [
            _var("V_s", label="setPoint", tokens=[f"{BASE}#token_signal"],
                 token_vector={"signal": 1}),
            _var("V_u", label="u", tokens=[f"{BASE}#token_signal"],
                 token_vector={}),
        ],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["units"] == [0] * 8
    assert "tokens" not in body
    assert "advisories" not in body


def test_units_still_reject_incompatible_signal_sum(client):
    r = client.post("/api/equation/check", json={
        "text": "a + b",
        "variables": [_var("V_a", label="a"),
                      _var("V_b", label="b", units=[1, 0, 0, 0, 0, 0, 0, 0])],
    })
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert r.json()["error_kind"] == "UnitError"


def _make_artefact(store, iri="https://w3id.org/promo/library"):
    store.create_artefact_graph(iri, "library", uses=[BASE])
    return iri


def test_save_scoped_to_other_artefact_writes_home(client):
    """A POST scoped to artefact B for a subject homed in A updates
    A's record — it must not shadow-copy into B (the V_10/V_23
    duplicate incident)."""
    LIB = _make_artefact(graph_store.get_store())
    v = {"iri": f"{BASE}#V_home", "label": "h", "internal_id": "V_home",
         "network": "root", "units": [0] * 8, "index_structures": [],
         "equations": {}}
    r = client.post("/api/equation/variables", json=v)
    assert r.status_code == 200, r.text

    r = client.post("/api/equation/variables", json=v,
                    params={"graph": LIB})
    assert r.status_code == 200, r.text

    store = graph_store.get_store()
    s = URIRef(v["iri"])
    assert (s, None, None) in store.graph(BASE)
    assert (s, None, None) not in store.graph(LIB)


def test_delete_targets_named_graph_copy(client):
    """``?graph=`` on DELETE removes only that graph's copy of a
    duplicated subject; deleting the last surviving copy is still
    reference-guarded."""
    LIB = _make_artefact(graph_store.get_store())
    v_dup = {"iri": f"{BASE}#V_dup", "label": "d",
             "internal_id": "V_dup", "network": "root",
             "units": [0] * 8, "index_structures": [], "equations": {}}
    eq = {"iri": f"{BASE}#E_user", "lhs": f"{BASE}#V_user", "rhs": "d",
          "network": "root"}
    v_user = {"iri": f"{BASE}#V_user", "label": "u",
              "internal_id": "V_user", "network": "root",
              "units": [0] * 8, "index_structures": [],
              "equations": {"root": eq}}
    for v in (v_dup, v_user):
        r = client.post("/api/equation/variables", json=v)
        assert r.status_code == 200, r.text
    store = graph_store.get_store()
    s = URIRef(v_dup["iri"])
    store.graph(LIB).add((s, RDF.type, graph_store.PROMO["Variable"]))
    store.graph(LIB).add((s, RDFS.label, Literal("d")))

    # The stray copy goes; the referenced original survives — another
    # editable owner keeps every reference satisfied.
    r = client.delete(
        "/api/equation/variables/" + quote(v_dup["iri"], safe=""),
        params={"graph": LIB})
    assert r.status_code == 200, r.text
    assert (s, None, None) not in store.graph(LIB)
    assert (s, None, None) in store.graph(BASE)

    # Now the ontology copy is the only owner — the guard returns.
    r = client.delete(
        "/api/equation/variables/" + quote(v_dup["iri"], safe=""),
        params={"graph": BASE})
    assert r.status_code == 409


# ---------------------------------------------------------------------------
# Lower-triangular enforcement on the write path (ruled 2026-11-30): an
# equation may only be recorded when every operand resolves.  Enforcement is
# scoped to what the save touches — an unchanged rhs is *carried* and can
# never be the reason a save fails; a new or edited rhs that fails check
# rejects the whole save before any mutation (was: silently stored
# literal-only, empty incidenceList, no canonical — the charge_04 incident).
# ---------------------------------------------------------------------------


def _full_var(tag: str, label: str, rhs: str = "", **over):
    v = {"iri": f"{BASE}#V_{tag}", "label": label,
         "internal_id": f"V_{tag}", "network": "root",
         "units": [0] * 8, "index_structures": [], "equations": {}}
    if rhs:
        v["equations"] = {"root": {
            "iri": f"{BASE}#E_{tag}", "lhs": f"{BASE}#V_{tag}",
            "rhs": rhs, "network": "root"}}
    v.update(over)
    return v


def test_new_equation_with_unresolved_operand_rejected(client):
    """A root operation may only be recorded once its operand exists —
    theta's Integral posted before dtheta exists rejects, not drops."""
    r = client.post("/api/equation/variables",
                    json=_full_var("s", "s", rhs="missing_rate"))
    assert r.status_code == 422
    detail = r.json()["detail"]["uncheckable_equations"]
    assert len(detail) == 1
    assert detail[0]["equation"].endswith("#E_s")
    assert "VarError" in detail[0]["error"] or \
        "ParseError" in detail[0]["error"]
    # The save was rejected before mutation — nothing landed.
    ctx = client.get("/api/equation/context").json()
    assert not any(v["label"] == "s" for v in ctx["variables"])


def test_feedback_set_authored_lower_triangularly(client):
    """State feedback is cyclic in the dependency graph but triangular
    in construction: state shell first, rate next, root op last."""
    s = _full_var("s", "s")                    # state shell — the root
    r_ = _full_var("r", "r", rhs="s")          # rate reads the state
    for v in (s, r_):
        res = client.post("/api/equation/variables", json=v)
        assert res.status_code == 200, res.text
    # Root operation attached last — its operand now exists.
    s2 = dict(s)
    s2["equations"] = {"root": {
        "iri": f"{BASE}#E_s", "lhs": f"{BASE}#V_s",
        "rhs": "r", "network": "root"}}
    res = client.post("/api/equation/variables", json=s2)
    assert res.status_code == 200, res.text
    store = graph_store.get_store()
    eq = URIRef(f"{BASE}#E_s")
    assert store.graph(BASE).value(
        eq, graph_store.PROMO["rhsExpression"]) is not None


def test_unchanged_rhs_carried_through_metadata_edit(client):
    """A save never fails over state it did not touch: an operand rename
    leaves b's stored rhs unresolvable, but a doc edit carries it."""
    a = _full_var("a", "a")
    b = _full_var("b", "b", rhs="a")
    for v in (a, b):
        assert client.post(
            "/api/equation/variables", json=v).status_code == 200
    # Rename the operand — surface edit, allowed on a used variable.
    a2 = dict(a)
    a2["label"] = "aa"
    assert client.post(
        "/api/equation/variables", json=a2).status_code == 200
    # b's rhs no longer resolves, but it is unchanged — carried.
    b2 = dict(b)
    b2["doc"] = "metadata only"
    res = client.post("/api/equation/variables", json=b2)
    assert res.status_code == 200, res.text


def test_editing_carried_broken_rhs_must_resolve(client):
    """Touching the broken relation re-engages enforcement: an edit to a
    still-unresolvable rhs rejects; a healing edit stores checked."""
    a = _full_var("a", "a")
    b = _full_var("b", "b", rhs="a")
    for v in (a, b):
        assert client.post(
            "/api/equation/variables", json=v).status_code == 200
    a2 = dict(a)
    a2["label"] = "aa"
    assert client.post(
        "/api/equation/variables", json=a2).status_code == 200

    # Edit to a still-unresolvable operand → 422.
    b3 = dict(b)
    b3["equations"] = {"root": {
        "iri": f"{BASE}#E_b", "lhs": f"{BASE}#V_b",
        "rhs": "zz", "network": "root"}}
    res = client.post("/api/equation/variables", json=b3)
    assert res.status_code == 422

    # Healing edit — resolves against the renamed operand.
    b4 = dict(b)
    b4["equations"] = {"root": {
        "iri": f"{BASE}#E_b", "lhs": f"{BASE}#V_b",
        "rhs": "aa", "network": "root"}}
    res = client.post("/api/equation/variables", json=b4)
    assert res.status_code == 200, res.text
    store = graph_store.get_store()
    eq = URIRef(f"{BASE}#E_b")
    assert store.graph(BASE).value(
        eq, graph_store.PROMO["rhsExpression"]) is not None


def test_label_unique_per_domain_on_create(client):
    """Duplicate names in the same domain are not allowed; the same
    label in a different domain is fine."""
    r = client.post("/api/equation/variables",
                    json=_var("V_a", label="x", network="root"))
    assert r.status_code == 200, r.text
    # Same (domain, label) → 409 naming the collision.
    r = client.post("/api/equation/variables",
                    json=_var("V_b", label="x", network="root"))
    assert r.status_code == 409
    assert "V_a" in r.text
    # Same label, different domain → fine.
    r = client.post("/api/equation/variables",
                    json=_var("V_c", label="x", network="physical"))
    assert r.status_code == 200, r.text
    # Re-saving an unchanged record does not collide with itself.
    r = client.post("/api/equation/variables",
                    json=_var("V_a", label="x", network="root"))
    assert r.status_code == 200, r.text


def test_domain_move_into_existing_label_is_rejected(client):
    """A domain move is an update — moving a variable into a domain
    where its label already exists would manufacture a (domain, label)
    duplicate, so it 409s like any colliding write."""
    for v in (_var("V_p", label="x", network="root"),
              _var("V_q", label="x", network="physical")):
        r = client.post("/api/equation/variables", json=v)
        assert r.status_code == 200, r.text
    r = client.post("/api/equation/variables",
                    json=_var("V_q", label="x", network="root"))
    assert r.status_code == 409
    store = graph_store.get_store()
    assert store.graph(BASE).value(
        URIRef(f"{BASE}#V_q"),
        graph_store.PROMO["network"]) == Literal("physical")


def test_cross_network_label_overlap_warns_but_allows(client):
    """Creating a variable whose label exists in another network is
    legal (network qualification disambiguates) but the write path
    surfaces the overlap as a non-blocking X-Label-Overlap header —
    the treachery class behind the position/reaction-rate r incident."""
    r = client.post("/api/equation/variables",
                    json=_var("V_oa", label="ovl", network="root"))
    assert r.status_code == 200, r.text
    assert "x-label-overlap" not in {k.lower() for k in r.headers}
    r = client.post("/api/equation/variables",
                    json=_var("V_ob", label="ovl", network="physical"))
    assert r.status_code == 200, r.text
    import json as jsonlib
    warn = r.headers.get("x-label-overlap")
    assert warn, "expected an overlap warning header"
    entries = jsonlib.loads(warn)
    # "root" canonicalises to "universe" at write time (legacy alias)
    assert entries == [{"iri": f"{BASE}#V_oa", "network": "universe"}]
    # re-saving an unchanged record does not warn about itself
    r = client.post("/api/equation/variables",
                    json=_var("V_ob", label="ovl", network="physical"))
    assert r.status_code == 200, r.text
    entries = jsonlib.loads(r.headers["x-label-overlap"])
    assert entries == [{"iri": f"{BASE}#V_oa", "network": "universe"}]
    # a third variable with a fresh label carries no warning
    r = client.post("/api/equation/variables",
                    json=_var("V_oc", label="fresh", network="root"))
    assert r.status_code == 200, r.text
    assert not r.headers.get("x-label-overlap")


def test_put_nonexistent_variable_404s_before_label_guard(client):
    """PUT against a subject that does not exist is a 404 whatever the
    payload — the label-collision guard used to run before the
    existence check and report a misleading 409 (surfaced when a
    fragment-truncated path IRI 409'd against the very variable it
    never named)."""
    r = client.post("/api/equation/variables",
                    json=_var("V_na", label="clash", network="root"))
    assert r.status_code == 200, r.text
    # a different, nonexistent IRI carrying the colliding label
    ghost = _var("V_ghost", label="clash", network="root")
    r = client.put(
        f"/api/equation/variables/{quote(ghost['iri'], safe='')}",
        json=ghost)
    assert r.status_code == 404, r.text
    # control: updating the real variable with its own unchanged
    # label still passes the self-exclusion
    r = client.put(
        f"/api/equation/variables/{quote(f'{BASE}#V_na', safe='')}",
        json=_var("V_na", label="clash", network="root"))
    assert r.status_code == 200, r.text
