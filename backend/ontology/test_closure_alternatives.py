"""Cross-graph closure alternatives — the closure consumption pattern.

Ruled 2026-12-11 (the caloric root-formulation ruling): empirical
closures supply cp(T)-style form equations as *alternatives on
canonical variables* — never copies on closure-local formals.  The
equation triples are hosted in the closure graph itself, attached to
the canonical variable IRI: the library/ontology graphs stay clean
(R-ONT-6), nothing sees the alternative without the ``usesClosure``
pin (R-DATA-17), and pinned consumers get it merged into the
variable's alternatives by ``_load_variables``.

These tests pin down the machinery contract with direct triple writes
(the write-path endpoint for foreign attachment is separate design
work — the consumption semantics are what matter here):

- the closure-hosted alternative is visible in the closure's scope
- it is invisible without the pin
- the canonical variable's metadata (label/units/classifications)
  comes from its home graph even when the closure graph loads first
  in scope order — the sparse closure anchor must never shadow the
  home copy
"""

import json

import pytest
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS

from backend.core.graph_store import PROMO, RdfStore
from backend.equation.units import Units
from backend.ontology.rdf_context import scoped_context

ONTO = "https://w3id.org/promo/ontology"
LIB = "https://example.org/lib"
CLO = "https://example.org/clo"
CP = f"{LIB}#V_cp"
C0 = f"{CLO}#V_c0"
EQ = f"{CLO}#E_cp_const"


def _author_canonical_cp(store):
    """A canonical heat-capacity variable living in the library-like
    graph — metadata rich, no equations."""
    g = store.dataset.graph(URIRef(LIB))
    cp = URIRef(CP)
    g.add((cp, RDF.type, PROMO["Variable"]))
    g.add((cp, RDFS.label, Literal("Cp")))
    g.add((cp, PROMO["network"], Literal("physical")))
    g.add((cp, PROMO["internalID"], Literal("V_cp")))
    g.add((cp, PROMO["unitVector"],
           Literal(json.dumps([-2, 2, 0, 1, -1, 0, 0, 0]))))
    g.add((cp, PROMO["doc"], Literal("total heat capacity at constant "
                                     "pressure — canonical, library-owned")))


def _author_closure_anchor(store, with_equation=True):
    """The closure graph's sparse anchor: type + hasEquation only, no
    metadata — plus the closure-local coefficient and the form equation
    ``Cp := physical!c0`` hosted entirely on closure turf."""
    g = store.dataset.graph(URIRef(CLO))
    c0 = URIRef(C0)
    g.add((c0, RDF.type, PROMO["Variable"]))
    g.add((c0, RDFS.label, Literal("c0")))
    g.add((c0, PROMO["network"], Literal("physical")))
    g.add((c0, PROMO["internalID"], Literal("V_c0")))
    if not with_equation:
        return
    cp = URIRef(CP)
    eq = URIRef(EQ)
    g.add((cp, RDF.type, PROMO["Variable"]))
    g.add((cp, PROMO["hasEquation"], eq))
    g.add((eq, RDF.type, PROMO["Equation"]))
    g.add((eq, PROMO["internalID"], Literal("E_cp_const")))
    g.add((eq, PROMO["network"], Literal("physical")))
    g.add((eq, PROMO["rhs"], Literal("physical!c0")))
    g.add((eq, PROMO["incidenceList"], Literal(json.dumps([C0]))))


@pytest.fixture()
def store(tmp_path):
    store = RdfStore(tmp_path)
    store.load()
    store.create_artefact_graph(LIB, "Library", uses=[ONTO])
    store.create_artefact_graph(CLO, "Closure", uses_library=[LIB])
    _author_canonical_cp(store)
    return store


def test_closure_alternative_merged_in_closure_scope(store):
    _author_closure_anchor(store)
    ctx = scoped_context(store, CLO)
    var = ctx.variables()[CP]
    by_iri = {e["iri"]: e for e in getattr(var, "equations").values()}
    assert EQ in by_iri
    eq = by_iri[EQ]
    assert eq["rhs"] == "physical!c0"
    assert C0 in (eq.get("incidence_list") or [])


def test_closure_alternative_invisible_without_pin(store):
    _author_closure_anchor(store)
    ctx = scoped_context(store, LIB)
    var = ctx.variables()[CP]
    iris = {e["iri"] for e in getattr(var, "equations").values()}
    assert EQ not in iris


def test_sparse_anchor_never_shadows_home_metadata(store):
    """Scope order loads the closure graph first (artefact-first,
    breadth-first pins) — the sparse anchor would win the merge race
    if metadata came from the first-loaded copy.  The home graph owns
    metadata regardless."""
    _author_closure_anchor(store)
    ctx = scoped_context(store, CLO)
    var = ctx.variables()[CP]
    assert var.label == "Cp"
    assert var.units == Units.from_list([-2, 2, 0, 1, -1, 0, 0, 0])
    assert "canonical, library-owned" in var.doc


def test_anchor_without_equation_adds_no_variable_content(store):
    """The coefficient alone does not drag the canonical variable into
    a broken state: without the anchor the closure scope still resolves
    Cp through the library pin, unchanged."""
    _author_closure_anchor(store, with_equation=False)
    ctx = scoped_context(store, CLO)
    var = ctx.variables()[CP]
    assert var.label == "Cp"
    assert getattr(var, "equations") == {}
