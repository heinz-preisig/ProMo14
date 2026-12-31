"""Tests for the species-distribution engine (§20/§61 semantics).

§61 migration: hosting is presence-derived (no hostsReaction
licence), activation is direction-free at side granularity, interface
couplings grant read-only visibility without propagation, and
bootstrapped species write side-aware — never guessed.
"""

from backend.instantiate.distribute import (
    Reaction,
    SpeciesArc,
    SpeciesArtefact,
    SpeciesNode,
    distribute,
)


def _artefact(**kw) -> SpeciesArtefact:
    base = dict(species=["A", "B", "C", "D"],
                allocations={}, reactions={})
    base.update(kw)
    return SpeciesArtefact(**base)


def test_reservoir_injects_allocation():
    """A reservoir seeds its allocated species; an isolated node gets
    nothing."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("reactor")]
    art = _artefact(allocations={"feed": ["A", "B"]})
    out = distribute(nodes, [], art)
    assert out.nodes["res"] == {"A", "B"}
    assert out.nodes["reactor"] == set()


def test_species_propagate_across_permeable_arc():
    """Species cross a fully-permeable arc to the connected node."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("reactor")]
    arcs = [SpeciesArc("a1", source="res", target="reactor")]
    art = _artefact(allocations={"feed": ["A", "B"]})
    out = distribute(nodes, [], art)  # no arcs → no spread
    assert out.nodes["reactor"] == set()
    out = distribute(nodes, arcs, art)
    assert out.nodes["reactor"] == {"A", "B"}
    assert out.arcs["a1"] == {"A", "B"}


def test_semipermeable_wall_blocks_species():
    """A transport passing only {A} blocks B from crossing."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("cell")]
    arcs = [SpeciesArc("mem", source="res", target="cell",
                       permeable={"A"})]
    art = _artefact(allocations={"feed": ["A", "B"]})
    out = distribute(nodes, arcs, art)
    assert out.nodes["cell"] == {"A"}        # B blocked
    assert out.arcs["mem"] == {"A"}


def test_non_species_arc_carries_nothing():
    """An energy/signal arc (carries_species=False) transports no
    species."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("heater")]
    arcs = [SpeciesArc("heat", source="res", target="heater",
                       carries_species=False)]
    art = _artefact(allocations={"feed": ["A", "B"]})
    out = distribute(nodes, arcs, art)
    assert out.nodes["heater"] == set()
    assert out.arcs["heat"] == set()


# ---------------------------------------------------------------------------
# §61 presence-derived hosting
# ---------------------------------------------------------------------------

def test_conversion_capable_activates_without_licence():
    """reactants ⊆ present → products appear at the conversion-capable
    node — no hostsReaction placement consulted."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("reactor", conversion_capable=True)]
    arcs = [SpeciesArc("a1", source="res", target="reactor")]
    art = _artefact(
        allocations={"feed": ["A", "B"]},
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, arcs, art)
    assert out.nodes["reactor"] == {"A", "B", "C"}
    assert out.reactions["reactor"] == {"r1"}


def test_non_capable_node_hosts_nothing():
    """A capacity without the conversion capability activates no
    reaction even when a complete side is visible."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("reactor")]          # not conversion-capable
    arcs = [SpeciesArc("a1", source="res", target="reactor")]
    art = _artefact(
        allocations={"feed": ["A", "B"]},
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, arcs, art)
    assert out.nodes["reactor"] == {"A", "B"}     # no C
    assert "reactor" not in out.reactions


def test_reaction_blocked_without_reactants():
    """A reaction whose reactants never arrive produces nothing."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("reactor", conversion_capable=True)]
    arcs = [SpeciesArc("mem", source="res", target="reactor",
                       permeable={"A"})]      # B blocked
    art = _artefact(
        allocations={"feed": ["A", "B"]},
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, arcs, art)
    assert out.nodes["reactor"] == {"A"}     # no B → no C
    assert "reactor" not in out.reactions


def test_partial_side_does_not_activate():
    """All members of a side are required — a partial side never
    fires the reaction."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("reactor", conversion_capable=True)]
    arcs = [SpeciesArc("mem", source="res", target="reactor",
                       permeable={"A"})]
    art = _artefact(
        allocations={"feed": ["A", "B"]},
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, arcs, art)
    assert "reactor" not in out.reactions


# ---------------------------------------------------------------------------
# §61 direction-free activation at side granularity
# ---------------------------------------------------------------------------

def test_complete_product_side_activates_and_bootstraps_reactants():
    """Zincate initially present makes the reverse direction
    structurally possible: the reaction activates on its complete
    PRODUCT side and the opposite-side species bootstrap as present —
    zero implied amount."""
    nodes = [SpeciesNode("cell", allocation="feed",
                         conversion_capable=True)]
    art = _artefact(
        allocations={"feed": ["C"]},     # only the product present
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, [], art)
    assert out.reactions["cell"] == {"r1"}
    assert out.nodes["cell"] == {"A", "B", "C"}   # reactants bootstrapped


def test_activation_is_not_double_counted():
    """The reaction activates once per volume; the active set is a
    set, not an event count."""
    nodes = [SpeciesNode("cell", allocation="feed",
                         conversion_capable=True)]
    art = _artefact(
        allocations={"feed": ["A", "B", "C"]},
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, [], art)
    assert out.reactions["cell"] == {"r1"}


# ---------------------------------------------------------------------------
# cascades
# ---------------------------------------------------------------------------

def test_reaction_cascade_propagates_product():
    """A product made in one volume crosses an arc and completes a
    side downstream — the fixpoint cascades."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("r1", conversion_capable=True),
             SpeciesNode("r2", conversion_capable=True)]
    arcs = [SpeciesArc("a1", source="res", target="r1"),
            SpeciesArc("a2", source="r1", target="r2")]
    art = _artefact(
        allocations={"feed": ["A"]},
        reactions={
            "make_c": Reaction("make_c", {"A"}, {"C"}),
            "make_d": Reaction("make_d", {"A", "C"}, {"D"}),
        })
    out = distribute(nodes, arcs, art)
    # A reaches r1 → make_c active → C bootstraps → A,C cross to r2
    # → make_d active → D.  Bidirectional spread converges the whole
    # permeable region to one pool {A,C,D}.
    assert out.nodes["res"] == {"A", "C", "D"}
    assert out.nodes["r1"] == {"A", "C", "D"}
    assert out.nodes["r2"] == {"A", "C", "D"}
    assert "make_c" in out.reactions["r1"]
    assert "make_d" in out.reactions["r2"]


def test_bidirectional_spread():
    """Species cross a permeable arc both ways — a species at the
    target reaches the source."""
    nodes = [SpeciesNode("res", allocation="feed"),
             SpeciesNode("other", allocation="makeup")]
    arcs = [SpeciesArc("a1", source="res", target="other")]
    art = _artefact(allocations={"feed": ["A"], "makeup": ["B"]})
    out = distribute(nodes, arcs, art)
    assert out.nodes["res"] == {"A", "B"}    # B spread back
    assert out.nodes["other"] == {"A", "B"}


# ---------------------------------------------------------------------------
# §61 interface couplings: read-only visibility, side-aware writes
# ---------------------------------------------------------------------------

def test_heterogeneous_activation_through_read_only_visibility():
    """The heterogeneous case: the reaction is ANCHORED in the
    electrolyte volume by its own species A (present there), while
    the metal-side species B participates through read-only
    visibility across the surface.  B — black on the coupling —
    never becomes present in the electrolyte, yet the reaction
    fires.  The reverse does not hold: the metal volume, having no
    own-member of the firing side, does not host it."""
    nodes = [SpeciesNode("metal", allocation="mfeed"),
             SpeciesNode("elyte", allocation="efeed",
                         conversion_capable=True)]
    arcs = [SpeciesArc("dl", source="metal", target="elyte",
                       coupling=True, permeable=set())]  # all black
    art = _artefact(
        allocations={"mfeed": ["B"], "efeed": ["A"]},
        reactions={"r1": Reaction("r1", {"A", "B"}, {"C"})})
    out = distribute(nodes, arcs, art)
    # A anchors in elyte; B visible across → complete side visible
    # with an own-inventory member → r1 fires in elyte.
    assert out.reactions["elyte"] == {"r1"}
    # B never propagates — black species stay on their side.
    assert out.nodes["metal"] == {"B"}
    assert "B" not in out.nodes["elyte"]
    # C bootstraps into the host volume; black on the coupling, it
    # stays there.
    assert "C" in out.nodes["elyte"]
    assert "C" not in out.nodes["metal"]


def test_unanchored_reaction_does_not_activate():
    """A reaction whose firing species are all visible-only (none in
    the volume's own inventory) does NOT activate — visible is the
    firing input, never presence."""
    nodes = [SpeciesNode("metal", allocation="mfeed"),
             SpeciesNode("elyte", conversion_capable=True)]
    arcs = [SpeciesArc("dl", source="metal", target="elyte",
                       coupling=True, permeable=set())]
    art = _artefact(
        allocations={"mfeed": ["B"]},
        reactions={"r1": Reaction("r1", {"B"}, {"C"})})
    out = distribute(nodes, arcs, art)
    # B is visible in elyte but never present → r1 cannot activate.
    assert "elyte" not in out.reactions
    assert "C" not in out.nodes["elyte"]


def test_white_species_pass_through_the_surface():
    """White species cross the surface by ordinary propagation: C,
    white on the coupling, becomes present on both sides regardless
    of where the bootstrap write lands first — that is the physics
    of a mobile species.  B, black on the coupling, never crosses."""
    nodes = [SpeciesNode("metal", conversion_capable=True,
                         allocation="mfeed"),
             SpeciesNode("elyte")]
    arcs = [SpeciesArc("dl", source="metal", target="elyte",
                       coupling=True, permeable={"C"})]
    art = _artefact(
        allocations={"mfeed": ["A"]},
        reactions={"r1": Reaction("r1", {"A"}, {"B", "C"})})
    out = distribute(nodes, arcs, art)
    assert out.reactions["metal"] == {"r1"}
    # C is white → present on both sides of the surface.
    assert "C" in out.nodes["elyte"]
    assert "C" in out.nodes["metal"]
    # B is black → immobile → host only.
    assert "B" in out.nodes["metal"]
    assert "B" not in out.nodes["elyte"]
    assert not out.problems


def test_ambiguous_side_is_a_problem_never_guessed():
    """A species white toward several adjacent inventories must not
    be guessed: reported, kept in host."""
    nodes = [SpeciesNode("host", conversion_capable=True,
                         allocation="feed"),
             SpeciesNode("left"), SpeciesNode("right")]
    arcs = [SpeciesArc("c1", source="host", target="left",
                       coupling=True, permeable={"C"}),
            SpeciesArc("c2", source="host", target="right",
                       coupling=True, permeable={"C"})]
    art = _artefact(
        allocations={"feed": ["A"]},
        reactions={"r1": Reaction("r1", {"A"}, {"C"})})
    out = distribute(nodes, arcs, art)
    kinds = {p.kind for p in out.problems}
    assert "ambiguous-side" in kinds
    # the write is not guessed — the species materialises in the
    # host and the problem is reported.  Presence in the adjacent
    # volumes then follows ordinary white-species propagation.
    assert "C" in out.nodes["host"]


def test_undeclared_side_is_a_problem():
    """A coupling with no black/white classification cannot classify
    the write — reported, species kept in host."""
    nodes = [SpeciesNode("host", conversion_capable=True,
                         allocation="feed"),
             SpeciesNode("other")]
    arcs = [SpeciesArc("dl", source="host", target="other",
                       coupling=True, permeable=None)]
    art = _artefact(
        allocations={"feed": ["A"]},
        reactions={"r1": Reaction("r1", {"A"}, {"C"})})
    out = distribute(nodes, arcs, art)
    kinds = {p.kind for p in out.problems}
    assert "undeclared-side" in kinds
    assert "C" in out.nodes["host"]


def test_homogeneous_write_is_in_volume():
    """No coupling → no side question: bootstrapped species land in
    the one volume, no problems."""
    nodes = [SpeciesNode("cell", allocation="feed",
                         conversion_capable=True)]
    art = _artefact(
        allocations={"feed": ["A"]},
        reactions={"r1": Reaction("r1", {"A"}, {"B", "C"})})
    out = distribute(nodes, [], art)
    assert out.nodes["cell"] == {"A", "B", "C"}
    assert not out.problems


def test_volume_local_chemistry_independent_reaction_sets():
    """The two volumes flanking a coupling host DIFFERENT reactions:
    chemistry is volume-local — the coupling couples state, not
    process."""
    nodes = [SpeciesNode("metal", conversion_capable=True,
                         allocation="mfeed"),
             SpeciesNode("elyte", conversion_capable=True,
                         allocation="efeed")]
    arcs = [SpeciesArc("dl", source="metal", target="elyte",
                       coupling=True, permeable=set())]
    art = _artefact(
        allocations={"mfeed": ["A"], "efeed": ["B"]},
        reactions={
            "m_rxn": Reaction("m_rxn", {"A"}, {"C"}),
            "e_rxn": Reaction("e_rxn", {"B"}, {"D"}),
        })
    out = distribute(nodes, arcs, art)
    # metal sees A (own) — m_rxn fires.  elyte sees B (own) — e_rxn
    # fires.  Cross-visibility does not invent chemistry: m_rxn needs
    # only A which elyte never has, e_rxn needs only B which metal
    # never has.
    assert out.reactions["metal"] == {"m_rxn"}
    assert out.reactions["elyte"] == {"e_rxn"}
