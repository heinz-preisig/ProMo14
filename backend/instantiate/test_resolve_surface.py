"""Regression tests for the interpolated-closure bind gesture
(ruled 2026-12-30): ``resolve_surface`` materializes a data
artefact's table onto a variable — reference + snapshot, the
R-DATA-11 pattern lifted from cells to surfaces.

The tests load the committed ``data/*.trig`` read-only and mutate
the in-memory store only: a ``DataQuantity`` table surface is
synthesized in ``data-ocp-zhang`` and bound onto a test variable
in ``closure-ocp-zhang`` (which pins ``usesData``).
"""

import json
from pathlib import Path

import pytest
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS

from backend.core.graph_store import RdfStore
from backend.core.vocab import PROMO

REPO_DATA = Path(__file__).resolve().parents[2] / "data"
DATA_OCP = "https://w3id.org/promo/data-ocp-zhang"
CLOSURE_OCP = "https://w3id.org/promo/closure-ocp-zhang"


@pytest.fixture(scope="module")
def store():
    s = RdfStore(REPO_DATA)
    s.load()
    return s


def _tabled_quantity(store):
    """A synthetic DataQuantity table in data-ocp-zhang (in-memory
    only): one axis over [0, 1, 2], linear values, seeded method."""
    g = store.dataset.graph(DATA_OCP)
    q = store.mint_iri(g.identifier, "q_test_surface")
    g.add((q, RDF.type, PROMO["DataQuantity"]))
    g.add((q, RDFS.label, Literal("test surface")))
    ax_q = store.mint_iri(g.identifier, "q_test_axis")
    axes = [{"variable": str(ax_q), "units": [0] * 8,
             "grid": [0.0, 1.0, 2.0]}]
    tab = store.set_table_surface(
        g, q, axes, [10.0, 11.0, 12.0],
        store.mint_iri(store.ONTOLOGY_GRAPH_IRI,
                       "interp_multilinear"))
    return q, tab, axes


def _scope_variables(store, n):
    """n variables resolvable in the OCP closure's scope."""
    iri = str(CLOSURE_OCP)
    out = []
    for gi in store.resolution_scope(iri):
        g = store.dataset.graph(gi)
        for v in g.subjects(RDF.type, PROMO["Variable"]):
            if str(v) not in out:
                out.append(str(v))
            if len(out) >= n:
                return out
    return out


def test_resolve_surface_materializes(store):
    g = store.dataset.graph(CLOSURE_OCP)
    q, tab, source_axes = _tabled_quantity(store)
    # A fresh variable to bind — minted in-memory only.
    var = store.mint_iri(g.identifier, "V_test_surface")
    g.add((var, RDF.type, PROMO["Variable"]))
    axis_vars = _scope_variables(store, len(source_axes))

    new_tab = store.resolve_surface(
        g, var, axis_vars, store.dataset.graph(DATA_OCP), tab)

    # Snapshot: grid + values + method copied verbatim.
    spec = store.table_surface(g, var)
    assert spec is not None
    assert spec["iri"] == str(new_tab)
    assert [a["grid"] for a in spec["axes"]] == [
        a["grid"] for a in source_axes]
    values = store.dataset.graph(DATA_OCP).value(
        tab, PROMO["tableValues"])
    assert spec["values"] == json.loads(str(values))
    # Closure-side signature: axis variables are the supplied IRIs.
    assert [a["variable"] for a in spec["axes"]] == axis_vars
    # Reference + snapshot stamps on the surface node.
    assert g.value(new_tab, PROMO["valueReference"]) == tab
    assert g.value(new_tab, PROMO["resolvedVersion"]) is not None


def test_resolve_surface_axis_count_mismatch(store):
    g = store.dataset.graph(CLOSURE_OCP)
    _, tab, source_axes = _tabled_quantity(store)
    var = store.mint_iri(g.identifier, "V_test_surface2")
    g.add((var, RDF.type, PROMO["Variable"]))
    with pytest.raises(ValueError, match="axis signature"):
        store.resolve_surface(
            g, var, ["https://w3id.org/promo/ontology#V_1"] *
            (len(source_axes) + 1),
            store.dataset.graph(DATA_OCP), tab)


def test_resolve_surface_rejects_non_table(store):
    g = store.dataset.graph(CLOSURE_OCP)
    var = store.mint_iri(g.identifier, "V_test_surface3")
    g.add((var, RDF.type, PROMO["Variable"]))
    with pytest.raises(ValueError, match="not a complete table"):
        store.resolve_surface(
            g, var, [],
            store.dataset.graph(DATA_OCP),
            URIRef(DATA_OCP + "#does_not_exist"))


def test_stale_table_surfaces_draft_never_stale(store):
    """A draft-resolved surface never goes stale — draft drift is
    authoring, not versioning."""
    g = store.dataset.graph(CLOSURE_OCP)
    _, tab, source_axes = _tabled_quantity(store)
    var = store.mint_iri(g.identifier, "V_test_surface4")
    g.add((var, RDF.type, PROMO["Variable"]))
    store.resolve_surface(
        g, var, _scope_variables(store, len(source_axes)),
        store.dataset.graph(DATA_OCP), tab)
    assert store.stale_table_surfaces(g) == []
