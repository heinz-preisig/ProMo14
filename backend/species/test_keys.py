"""Regression tests for mixture-key derivation (R-DATA-9, ruled
refined 2026-12-10 — R-PROC-1).

Ruled semantics under test:
- canonical ordering: authoring order never affects the key
- component identity fallback chain: CAS → InChI → ProMo IRI
- exact-node aggregation-state identity: no subsumption in joins
- curation errors (no state declared, no members, undeclared member)
  raise — never silently repaired
"""

import pytest

from backend.species.keys import (
    MixtureKeyError,
    allocation_mixture_key,
    canonical_component_keys,
    component_identity_key,
    mixture_key,
)
from backend.species.service import (
    AllocationDoc,
    ComponentDoc,
    SpeciesDocument,
)

G = "https://example.org/species"
AQ = "https://w3id.org/promo/ontology#aggstate_aqueous"
LIQ = "https://w3id.org/promo/ontology#aggstate_liquid"
SOL = "https://w3id.org/promo/ontology#aggstate_solid"

WATER = f"{G}#Component_water"
KOH = f"{G}#Component_koh"
ZINCATE = f"{G}#Component_zincate"

# The KOH electrolyte: water keyed by CAS, potassium hydroxide by
# InChI only, zincate unregistered (ProMo fallback).
COMPONENTS = {
    WATER: ("7732-18-5", "InChI=1S/H2O/h1H2"),
    KOH: ("", "InChI=1S/K.H2O/h;1H2/q+1;;/p-1"),
    ZINCATE: ("", ""),
}


def test_fallback_chain_cas_primary():
    assert component_identity_key("7732-18-5", "InChI=1S/H2O/h1H2",
                                  WATER) == "7732-18-5"


def test_fallback_chain_inchi_when_no_cas():
    assert component_identity_key("", "InChI=1S/K.H2O/h;1H2/q+1;;/p-1",
                                  KOH) == "InChI=1S/K.H2O/h;1H2/q+1;;/p-1"


def test_fallback_chain_promo_iri_last():
    assert component_identity_key("", "", ZINCATE) == ZINCATE


def test_ordering_invariance():
    forward = canonical_component_keys([WATER, KOH, ZINCATE], COMPONENTS)
    backward = canonical_component_keys([ZINCATE, KOH, WATER], COMPONENTS)
    assert forward == backward
    key_a = mixture_key(AQ, forward)
    key_b = mixture_key(AQ, backward)
    assert key_a == key_b


def test_duplicates_collapse():
    single = canonical_component_keys([WATER, KOH], COMPONENTS)
    doubled = canonical_component_keys([WATER, KOH, WATER, KOH],
                                       COMPONENTS)
    assert single == doubled


def test_exact_node_state_identity_no_subsumption():
    """Aqueous is-a liquid in the seeded tree, but the key carries the
    declared node exactly — the two must key DIFFERENTLY.  This is
    the no-subsumption ruling: the hierarchy never enters joins."""
    members = [WATER, KOH]
    keys = canonical_component_keys(members, COMPONENTS)
    assert mixture_key(AQ, keys) != mixture_key(LIQ, keys)
    assert mixture_key(SOL, keys) != mixture_key(LIQ, keys)


def test_key_format_pipe_joined_sorted():
    keys = canonical_component_keys([WATER, KOH, ZINCATE], COMPONENTS)
    key = mixture_key(AQ, keys)
    parts = key.split("|")
    assert parts[0] == AQ
    assert parts[1:] == sorted(keys)


def test_missing_aggregation_state_raises():
    with pytest.raises(MixtureKeyError, match="aggregation-state"):
        mixture_key("", ["7732-18-5"])


def test_empty_members_raise():
    with pytest.raises(MixtureKeyError, match="no members"):
        mixture_key(AQ, [])


def test_undeclared_member_raises():
    with pytest.raises(MixtureKeyError, match="not a declared"):
        canonical_component_keys([WATER, f"{G}#Component_unknown"],
                                 COMPONENTS)


def _electrolyte_doc() -> SpeciesDocument:
    return SpeciesDocument(
        components=[
            ComponentDoc(iri=WATER, label="water",
                         casNumber="7732-18-5",
                         inChI="InChI=1S/H2O/h1H2"),
            ComponentDoc(iri=KOH, label="potassium hydroxide",
                         inChI="InChI=1S/K.H2O/h;1H2/q+1;;/p-1"),
            ComponentDoc(iri=ZINCATE, label="zincate"),
        ],
        allocations=[
            AllocationDoc(iri=f"{G}#Allocation_elyte", label="elyte",
                          members=[WATER, KOH, ZINCATE],
                          aggregationState=AQ),
        ],
    )


def test_allocation_mixture_key_end_to_end():
    doc = _electrolyte_doc()
    key = allocation_mixture_key(doc, f"{G}#Allocation_elyte")
    expected_keys = canonical_component_keys(
        [WATER, KOH, ZINCATE], COMPONENTS)
    assert key == mixture_key(AQ, expected_keys)


def test_allocation_key_unknown_allocation_raises():
    with pytest.raises(MixtureKeyError, match="no allocation"):
        allocation_mixture_key(_electrolyte_doc(),
                               f"{G}#Allocation_missing")
