"""Species distribution (§20/§61) — which species occupy each node
and arc, and which reactions are active where.

Species presence is a *computed* property, not a topological one: a
reservoir (constant environment system) injects an allocated set,
transport arcs pass a permeable subset, and conversion bootstraps
species where reactions activate.  The result is the element set for
the species index ``S`` on every node and arc — the input the §19
builder needs to bind ``S`` — plus the element set for the reaction
index ``K``: the active reactions on each conversion-capable node.

**§61 semantics (migrated 2026-12-31):**

- **Hosting is presence-derived, never licensed.**  A conversion-
  capable capacity activates every scheme reaction whose complete
  reactant OR product side is visible there; ``hostsReaction``
  placement is not consumed (target semantics: not a licence).
- **Activation is direction-free at side granularity.**  Either
  complete side fires the reaction; the opposite side's species then
  bootstrap as structurally present — zero implied amount.
- **Chemistry is volume-local, anchored in presence.**  A reaction
  activates in a volume only when a member of the complete firing
  side is present in the volume's OWN inventory — visibility across
  a coupling is the firing input, never presence.  Interface-
  adjacent volumes additionally read the inventory across the
  coupling read-only; black species never cross yet stay visible,
  white species pass through the surface by ordinary propagation.
- **Writes are side-aware.**  Homogeneous conversion writes inside
  the one volume.  Across a coupling, a bootstrapped species writes
  into the inventory compatible with it — read off the coupling's
  black/white classification (``permeable``): exactly one compatible
  adjacent volume means the species materialises there; none means it
  is immobile and stays in the host; several — or an undeclared
  classification — is a reported problem, never silently guessed.

The engine is a pure function over a minimal input contract so it can
be shared by the modeller (live "species present" feedback) and the
instantiation builder (binding) — and tested without the artefact
machinery.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass
class SpeciesNode:
    """The slice of a model node the distribution needs."""

    iri: str
    allocation: Optional[str] = None      # reservoir → allocation name
    conversion_capable: bool = False      # entity-type capability


@dataclass
class SpeciesArc:
    """The slice of a model arc the distribution needs."""

    iri: str
    source: Optional[str] = None          # node IRI
    target: Optional[str] = None          # node IRI
    carries_species: bool = True          # mass/species transport only
    permeable: Optional[Set[str]] = None  # None = passes all species
    #: Interface coupling (the surface artifact): white species pass
    #: through (``permeable`` — ordinary propagation); black species
    #: never cross yet remain visible read-only at the far endpoint
    #: for conversion activation.  The classification is also what
    #: the side-aware bootstrap writes read compatibility from.
    coupling: bool = False


@dataclass
class Reaction:
    """A stoichiometric rule, direction-free at side granularity:
    a complete visible side activates it; the opposite side's species
    bootstrap as structurally present."""

    iri: str
    reactants: Set[str] = field(default_factory=set)
    products: Set[str] = field(default_factory=set)


@dataclass
class SpeciesArtefact:
    """The slice of the species artefact the distribution needs."""

    species: List[str] = field(default_factory=list)        # global S
    allocations: Dict[str, List[str]] = field(default_factory=dict)
    reactions: Dict[str, Reaction] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


@dataclass
class DistributionProblem:
    """A structural distribution problem — reported, never silently
    guessed (§61: missing or ambiguous side information)."""

    kind: str           # ambiguous-side|undeclared-side
    message: str
    node: str = ""
    species: str = ""


@dataclass
class SpeciesDistribution:
    """The computed species set per node and per arc, and the active
    reaction set per conversion-capable node (the ``K`` index's
    element set — only nodes with at least one active reaction
    appear)."""

    nodes: Dict[str, Set[str]] = field(default_factory=dict)
    arcs: Dict[str, Set[str]] = field(default_factory=dict)
    reactions: Dict[str, Set[str]] = field(default_factory=dict)
    problems: List[DistributionProblem] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


def distribute(nodes: List[SpeciesNode],
               arcs: List[SpeciesArc],
               artefact: SpeciesArtefact) -> SpeciesDistribution:
    """Propagate presence to a fixpoint.

    ``species(n) = injected(n) ∪ transported_in(n) ∪ bootstrapped(n)``;
    transport crosses a permeable arc both ways (sizing over-
    approximation: what *could* be present counts as present).
    Species only accumulate, so the iteration terminates.
    """
    all_species = set(artefact.species)
    node_sp: Dict[str, Set[str]] = {n.iri: set() for n in nodes}
    arc_sp: Dict[str, Set[str]] = {a.iri: set() for a in arcs}
    capable = {n.iri for n in nodes if n.conversion_capable}
    problems: List[DistributionProblem] = []
    active: Dict[str, Set[str]] = {n.iri: set() for n in nodes}

    # Interface couplings per endpoint — for visibility and the
    # side-aware write compatibility classification.
    couplings: Dict[str, List[SpeciesArc]] = {n.iri: [] for n in nodes}
    for a in arcs:
        if a.coupling:
            if a.source in couplings:
                couplings[a.source].append(a)
            if a.target in couplings:
                couplings[a.target].append(a)

    def other_end(arc: SpeciesArc, n_iri: str) -> Optional[str]:
        if arc.source == n_iri:
            return arc.target
        if arc.target == n_iri:
            return arc.source
        return None

    def visible(n_iri: str) -> Set[str]:
        """The firing input: own inventory plus, read-only, the
        inventory across every interface coupling.  Never propagated,
        never written back."""
        vis = set(node_sp[n_iri])
        for c in couplings[n_iri]:
            m = other_end(c, n_iri)
            if m is not None:
                vis |= node_sp.get(m, set())
        return vis

    def write_species(n_iri: str, sp: str) -> Optional[str]:
        """Side-aware write target for a bootstrapped species — the
        node IRI the species materialises in, or None when classified
        into the host directly.  Homogeneous (no couplings): always
        the host volume."""
        if not couplings[n_iri]:
            return n_iri
        targets = []
        undeclared = False
        for c in couplings[n_iri]:
            m = other_end(c, n_iri)
            if m is None:
                continue
            if c.permeable is None:
                undeclared = True
            elif sp in c.permeable:
                targets.append(m)
        if len(targets) == 1:
            return targets[0]
        if len(targets) > 1:
            problems.append(DistributionProblem(
                kind="ambiguous-side",
                message=f"{sp} bootstrapped at {n_iri} transfers "
                        f"toward several adjacent inventories — the "
                        f"compatible side must not be guessed",
                node=n_iri, species=sp))
            return n_iri
        if undeclared:
            problems.append(DistributionProblem(
                kind="undeclared-side",
                message=f"{sp} bootstrapped at {n_iri} but a coupling "
                        f"carries no black/white classification — "
                        f"missing side information, kept in host",
                node=n_iri, species=sp))
        # no compatible adjacent inventory: the species is immobile
        # across the interface and materialises in the host volume.
        return n_iri

    # Seed the reservoirs.
    for n in nodes:
        if n.allocation is not None:
            node_sp[n.iri] |= set(artefact.allocations.get(n.allocation,
                                                         []))

    changed = True
    while changed:
        changed = False

        # Transport: species cross a permeable arc both ways —
        # couplings included: white species pass through the surface,
        # black species do not (but remain visible for activation).
        for a in arcs:
            if not a.carries_species \
                    or a.source is None or a.target is None:
                continue
            pool = node_sp[a.source] | node_sp[a.target]
            crossing = pool if a.permeable is None \
                else pool & (a.permeable & all_species)
            if crossing != arc_sp[a.iri]:
                arc_sp[a.iri] = set(crossing)
            for n in (a.source, a.target):
                if not crossing <= node_sp[n]:
                    node_sp[n] |= crossing
                    changed = True

        # Conversion: presence-derived activation, direction-free at
        # side granularity.  Every scheme reaction is a candidate on
        # every conversion-capable volume — hosting is not licensed.
        for n_iri in capable:
            vis = visible(n_iri)
            own = node_sp[n_iri]
            for r_id, r in artefact.reactions.items():
                if r_id in active[n_iri]:
                    continue
                fired_side, opposite = None, None
                # Anchoring: the complete side must be visible, AND
                # at least one of its members present in the volume's
                # OWN inventory — visible across the surface is the
                # firing input, never presence.
                for side, opp in ((r.reactants, r.products),
                                  (r.products, r.reactants)):
                    if side and side <= vis and side & own:
                        fired_side, opposite = side, opp
                        break
                if fired_side is None:
                    continue
                active[n_iri].add(r_id)
                # The opposite side bootstraps as structurally
                # present — zero implied amount — written side-aware.
                for sp in opposite - visible(n_iri):
                    target = write_species(n_iri, sp)
                    if target is not None and sp not in node_sp[target]:
                        node_sp[target].add(sp)
                        changed = True

    return SpeciesDistribution(
        nodes=node_sp, arcs=arc_sp,
        reactions={n: rxns for n, rxns in active.items()
                   if rxns and n in capable},
        problems=problems)
