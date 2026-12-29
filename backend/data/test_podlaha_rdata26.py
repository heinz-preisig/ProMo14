"""Regression guard for the R-DATA-26 Podlaha Table IV migration.

The migration detached the verbatim mol/cm3 equations, re-homed the
canonical input/output quantities as per-node ``[N]`` variables (Option
B: separate species quantities, no species axis), and replayed the
closure equations with the ``conv_*`` conversion spelled explicitly as
``inv(conv_*)``.  The test loads the committed ``data/*.trig`` read-only
and asserts the shape survives any future save/migration cycle.
"""

import re
from pathlib import Path

import pytest
from rdflib import URIRef

from ..core.graph_store import RdfStore
from ..core.iri import PROMO

REPO_DATA = Path(__file__).resolve().parents[2] / "data"

LIBRARY = URIRef("https://w3id.org/promo/library")
PODLAHA = URIRef("https://w3id.org/promo/closure-podlaha-tableIV")
IDX_NODE = URIRef("https://w3id.org/promo/ontology#idx_node")
IDX_SPECIES = URIRef("https://w3id.org/promo/ontology#idx_species")

CANONICALS = [
    LIBRARY + "#V_new_cOH",
    LIBRARY + "#V_new_cZn",
    LIBRARY + "#V_new_ceqZn",
    LIBRARY + "#V_new_kappa",
]


@pytest.fixture(scope="module")
def store():
    s = RdfStore(REPO_DATA)
    s.load()
    return s


def _graph(store, iri):
    return store.dataset.graph(iri)


def test_library_canonicals_are_per_node(store):
    lib = _graph(store, LIBRARY)
    for var in CANONICALS:
        idx = list(lib.objects(var, PROMO["indexStructure"]))
        assert idx == [IDX_NODE], (var, idx)
        assert (var, None, None) in lib


def test_closure_scaled_vars_are_per_node(store):
    g = _graph(store, PODLAHA)
    scaled = [v for v in g.subjects(PROMO["unitVector"], None)
              if str(v).rsplit("#", 1)[-1].startswith("V_new")]
    assert scaled, "expected migrated V_new_* variables in the closure artefact"
    for var in scaled:
        idx = list(g.objects(var, PROMO["indexStructure"]))
        assert IDX_SPECIES not in idx
        assert all(i == IDX_NODE for i in idx), (var, idx)


def test_equations_spell_conversion_explicitly(store):
    g = _graph(store, PODLAHA)
    rhs = [str(o) for o in g.objects(None, PROMO["rhs"])]
    joined = "\n".join(rhs)
    # The verbatim mol/cm3 / g/cm3 / S/cm forms must reach canonical SI
    # through an explicit inverse conversion factor (R-DATA-26).
    for conv in ("conv_mol_cm3", "conv_g_cm3", "conv_S_cm"):
        assert re.search(rf"inv\(\s*\w+!{conv}\s*\)", joined), conv
