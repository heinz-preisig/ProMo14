"""Mixture-key derivation (R-DATA-9, ruled refined 2026-12-10).

Mixtures key on **(canonical component set, declared aggregation
state)** — derived from species-scheme content, never stored, never
hand-synchronised.  This module is the single definition site for
that derivation.  It is deliberately pure: functions operate on plain
strings and the species-document structures, so the semantics are
testable without a store.

Ruled semantics:

- **Component identity** is a fallback chain: CAS number if curated,
  else InChI, else the component's ProMo IRI.  The ProMo fallback
  keeps keys derivable for unregistered species but cannot join
  across artefacts — partial registry curation is a data-quality
  concern surfaced through advisories, never silently repaired here.
- **Canonical ordering**: identity keys sort lexicographically, so
  authoring order never affects the key.
- **Aggregation state is declared, never derived** — aqueous is a
  data-organisation fact (the standard-state convention of the
  thermodynamic tables), not a consequence of water presence.  The
  key carries the declared node IRI *exactly*: the instance hierarchy
  (``aqueous`` under ``liquid``) serves refinement and selection,
  never subsumption in joins.

Key format: ``<state-iri>|<key1>|<key2>|...`` with keys sorted.
``|`` is collision-free as a separator: it appears in neither CAS
numbers, InChI strings, nor IRIs (it is not a valid IRI character).
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Tuple


class MixtureKeyError(ValueError):
    """Raised when a mixture key cannot be derived honestly — the
    allocation carries no aggregation-state declaration, has no
    members, or references a component the scheme does not declare.
    These are curation errors surfaced to the user, never silently
    repaired."""


def component_identity_key(cas_number: str, inchi: str, iri: str) -> str:
    """The component's contribution to a mixture key: CAS primary,
    InChI fallback, ProMo IRI last (user-ruled chain, 2026-12-10)."""
    if cas_number:
        return cas_number
    if inchi:
        return inchi
    return iri


def canonical_component_keys(
    members: Iterable[str],
    components: Dict[str, Tuple[str, str]],
) -> List[str]:
    """Sorted, de-duplicated identity keys for the member IRIs.

    ``components`` maps component IRI → ``(casNumber, inChI)`` as
    curated in the species scheme.  A member IRI the scheme does not
    declare is a curation error — allocation membership must resolve
    inside the scheme.
    """
    keys = []
    for m in members:
        if m not in components:
            raise MixtureKeyError(
                f"allocation member {m} is not a declared component "
                f"of the species scheme")
        cas, inchi = components[m]
        keys.append(component_identity_key(cas, inchi, m))
    return sorted(set(keys))


def mixture_key(state_iri: str, identity_keys: Iterable[str]) -> str:
    """The canonical mixture key: declared aggregation-state node IRI
    exactly (no subsumption) + sorted component identity keys,
    pipe-joined."""
    if not state_iri:
        raise MixtureKeyError(
            "allocation carries no aggregation-state declaration — "
            "declare one of the ontology-seeded aggstate_* instances")
    keys = sorted(identity_keys)
    if not keys:
        raise MixtureKeyError(
            "allocation has no members — a mixture key needs at "
            "least one component")
    return "|".join([state_iri, *keys])


def allocation_mixture_key(doc, allocation_iri: str) -> str:
    """Derive the mixture key of one allocation of a species document
    (``backend.species.service.SpeciesDocument`` shape)."""
    components = {c.iri: (c.casNumber, c.inChI) for c in doc.components}
    alloc = next((a for a in doc.allocations if a.iri == allocation_iri),
                 None)
    if alloc is None:
        raise MixtureKeyError(
            f"no allocation {allocation_iri} in the species scheme")
    keys = canonical_component_keys(alloc.members, components)
    return mixture_key(alloc.aggregationState, keys)
