"""Tests for ``backend/core/graph_store.py``."""

import json

from rdflib import BNode, Dataset, Literal, URIRef
from rdflib.namespace import RDF, RDFS

from .graph_store import PROMO, RdfStore

ARTEFACT = "https://example.org/artefact"


def _graph_ids(path):
    """Non-empty graph IRIs in a .trig file."""
    probe = Dataset()
    probe.parse(str(path), format="trig")
    return {str(g.identifier) for g in probe.graphs() if len(g)}


def _store_with_equations(tmp_path, eq_ids):
    store = RdfStore(tmp_path)
    g = store.dataset.get_context(URIRef(ARTEFACT))
    store.add_variable_dict(g, {
        "iri": f"{ARTEFACT}#V_1",
        "label": "rho",
        "internal_id": "V_1",
        "network": "thermo",
        "equations": {
            eq_id: {"iri": "", "internal_id": eq_id, "rhs": "a + b"}
            for eq_id in eq_ids
        },
    })
    return store, g


def _equation_ids(g):
    return {
        str(g.value(s, PROMO["internalID"]))
        for s in g.subjects(RDF.type, PROMO["Equation"])
    }


def test_migrate_equation_ids_renumbers_epoch_ids(tmp_path):
    store, g = _store_with_equations(
        tmp_path, ["E_3", "E_1750000000000", "E_1789990282783"],
    )
    store._migrate_equation_ids()
    # E_3 is conforming and stays; the two epoch ids take the smallest
    # free numbers (sorted by IRI: E_1750… < E_1789…).
    assert _equation_ids(g) == {"E_1", "E_2", "E_3"}
    assert store.dirty


def test_migrate_equation_ids_is_idempotent(tmp_path):
    store, g = _store_with_equations(tmp_path, ["E_1750000000000"])
    store._migrate_equation_ids()
    store.dirty = False
    store._migrate_equation_ids()
    assert _equation_ids(g) == {"E_1"}
    assert not store.dirty


def test_migrate_equation_ids_noop_when_conforming(tmp_path):
    store, g = _store_with_equations(tmp_path, ["E_1", "E_2"])
    store._migrate_equation_ids()
    assert _equation_ids(g) == {"E_1", "E_2"}
    assert not store.dirty


def test_migrate_equation_iris_rehomes_promo_namespace(tmp_path):
    """promo#-minted equation IRIs move into the graph's own namespace
    ({graphIRI}#) — promo# is vocabulary only — and object references
    follow, including references from other graphs (assignment
    sequences)."""
    store = RdfStore(tmp_path)
    g = store.dataset.get_context(URIRef(ARTEFACT))
    var = URIRef(f"{ARTEFACT}#V_1")
    old = URIRef(f"{PROMO}E_7")
    g.add((var, RDF.type, PROMO["Variable"]))
    g.add((old, RDF.type, PROMO["Equation"]))
    g.add((old, PROMO["internalID"], Literal("E_7")))
    g.add((var, PROMO["hasEquation"], old))
    # A reference from a different graph (e.g. an assignment artefact).
    other = store.dataset.get_context(URIRef("https://example.org/asg"))
    res = URIRef("https://example.org/asg#a1")
    other.add((res, PROMO["hasBaseEquation"], old))

    store._migrate_equation_iris()

    new = URIRef(f"{ARTEFACT}#E_7")
    assert (new, RDF.type, PROMO["Equation"]) in g
    assert (old, None, None) not in g
    assert (var, PROMO["hasEquation"], new) in g
    assert (var, PROMO["hasEquation"], old) not in g
    assert (res, PROMO["hasBaseEquation"], new) in other
    assert store.dirty


def test_migrate_equation_iris_noop_when_conforming(tmp_path):
    """Equations minted via add_variable_dict already land under the
    artefact's namespace — the migration is a no-op."""
    store, g = _store_with_equations(tmp_path, ["E_1"])
    store._migrate_equation_iris()
    assert not store.dirty
    assert all(str(s).startswith(ARTEFACT)
               for s in g.subjects(RDF.type, PROMO["Equation"]))


def test_migrate_domain_membership_uses_universe_iri(tmp_path):
    store = RdfStore(tmp_path)
    graph = store.ontology_graph
    root = store.mint_iri(graph.identifier, "domain_root")
    physical = store.mint_iri(graph.identifier, "domain_physical")
    variable = store.mint_iri(graph.identifier, "V_1")
    graph.add((root, RDF.type, PROMO["Domain"]))
    graph.add((root, PROMO["name"], Literal("root")))
    graph.add((physical, RDF.type, PROMO["Domain"]))
    graph.add((physical, PROMO["name"], Literal("physical")))
    graph.add((physical, PROMO["parent"], root))
    graph.add((variable, RDF.type, PROMO["Variable"]))
    graph.add((variable, PROMO["network"], Literal("physical")))

    store._migrate_domain_membership()

    universe = store.mint_iri(graph.identifier, "domain_universe")
    assert (universe, RDF.type, PROMO["Domain"]) in graph
    assert graph.value(universe, PROMO["name"]) == Literal("universe")
    assert graph.value(physical, PROMO["parent"]) == universe
    assert graph.value(variable, PROMO["inDomain"]) == physical

    store.dirty = False
    store._migrate_domain_membership()
    assert not store.dirty


def _store_with_legacy_equation(tmp_path, rhs="rho + rho"):
    """Build a saved artefact containing a literal-only, checkable RHS."""
    store = RdfStore(tmp_path)
    store.load()
    store.create_artefact_graph(
        ARTEFACT,
        "Library",
        uses=[str(store.ONTOLOGY_GRAPH_IRI)],
    )
    graph = store.graph(ARTEFACT)
    store.add_variable_dict(graph, {
        "iri": f"{ARTEFACT}#V_rho",
        "label": "rho",
        "internal_id": "V_1",
        "network": "universe",
        "units": [0] * 8,
    })
    store.add_variable_dict(graph, {
        "iri": f"{ARTEFACT}#V_result",
        "label": "result",
        "internal_id": "V_2",
        "network": "universe",
        "units": [0] * 8,
        "equations": {
            "E_1": {
                "iri": f"{ARTEFACT}#E_1",
                "internal_id": "E_1",
                "rhs": rhs,
                "network": "universe",
            },
        },
    })
    store.save()
    return URIRef(f"{ARTEFACT}#E_1")


def test_load_migrates_literal_rhs_to_canonical_expression(tmp_path):
    equation = _store_with_legacy_equation(tmp_path)

    store = RdfStore(tmp_path)
    store.load()

    graph = store.graph(ARTEFACT)
    canonical = graph.value(equation, PROMO["rhsExpression"])
    assert canonical is not None
    assert graph.value(equation, PROMO["rhs"]) == Literal("( rho + rho )")
    incidence = graph.value(equation, PROMO["incidenceList"])
    assert json.loads(str(incidence)) == [f"{ARTEFACT}#V_1"]
    assert store.dirty


def test_canonical_rhs_migration_leaves_uncheckable_legacy_rhs(tmp_path):
    equation = _store_with_legacy_equation(tmp_path, rhs="missing + rho")

    store = RdfStore(tmp_path)
    store.load()

    graph = store.graph(ARTEFACT)
    assert graph.value(equation, PROMO["rhsExpression"]) is None
    assert graph.value(equation, PROMO["rhs"]) == Literal("missing + rho")


def test_canonical_rhs_migration_is_idempotent(tmp_path):
    equation = _store_with_legacy_equation(tmp_path)
    store = RdfStore(tmp_path)
    store.load()
    canonical = store.graph(ARTEFACT).value(equation, PROMO["rhsExpression"])

    store.dirty = False
    store._migrate_canonical_rhs()

    assert store.graph(ARTEFACT).value(equation, PROMO["rhsExpression"]) == canonical
    assert not store.dirty


def test_save_fans_out_per_artefact_line(tmp_path):
    """Hub #4: save() writes one .trig per artefact line — the draft
    plus its frozen versions — named by the line IRI's last segment."""
    store = RdfStore(tmp_path)
    store.load()  # seeds the ontology line
    store.create_artefact_graph(
        "https://example.org/lib", "Library", label="lib",
        uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    store.freeze_version("1.0", "https://example.org/lib")
    store.save()

    ont = tmp_path / "ontology.trig"
    lib = tmp_path / "lib.trig"
    assert ont.is_file() and lib.is_file()
    # ontology.trig holds only the ontology line; lib.trig holds the
    # draft plus its frozen version ("the file is the history").
    assert _graph_ids(ont) == {str(store.ONTOLOGY_GRAPH_IRI)}
    assert _graph_ids(lib) == {
        "https://example.org/lib", "https://example.org/lib/1.0"}
    assert not store.dirty


def test_load_splits_legacy_single_file(tmp_path):
    """Hub #4 migration: an ontology.trig holding the whole dataset is
    split into per-line files on first load."""
    store = RdfStore(tmp_path)
    store.load()
    store.create_artefact_graph("https://example.org/m", "Model")
    store.save("ontology.trig")  # legacy whole-dataset layout
    assert not (tmp_path / "m.trig").exists()

    fresh = RdfStore(tmp_path)
    fresh.load()
    assert (tmp_path / "m.trig").is_file()
    assert _graph_ids(tmp_path / "ontology.trig") == \
        {str(store.ONTOLOGY_GRAPH_IRI)}
    # the model graph survived the split
    assert len(fresh.dataset.graph(URIRef("https://example.org/m")))


def test_save_removes_stale_line_files(tmp_path):
    """A .trig whose line no longer exists is removed on save."""
    store = RdfStore(tmp_path)
    store.load()
    stale = tmp_path / "ghost.trig"
    stale.write_text(
        "<https://example.org/ghost> { "
        "<https://example.org/ghost> a <urn:x> }")
    store.save()
    assert not stale.exists()

ONTO = "https://w3id.org/promo/ontology"
# §26: variable IRIs live under the owning artefact's namespace —
# seeded factors are ``{ontology}#F_<mech>``.
PVAR = f"{ONTO}#"


def test_seed_mechanism_drives(tmp_path):
    """§32 stage-2: mechanism leaves carry promo:drives — the token
    their driving effort carries — resolving through promo:parent
    ancestry (union, not nearest-wins).  The carried side stays
    promo:token on the grouping types."""
    from .capabilities import mechanism_drives, mechanism_token
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph

    expected = {
        "convection_transport": "momentum",
        "diffusion_transport": "component_mass",
        "heat_transport": "energy",
        "radiation_transport": "energy",
        "work_transport": "momentum",
    }
    for frag, tok in expected.items():
        et = URIRef(f"{ONTO}#etype_{frag}")
        assert set(ont.objects(et, PROMO["drives"])) == {
            URIRef(f"{ONTO}#token_{tok}")}, frag
        assert mechanism_drives(store, ont.identifier, str(et)) == {
            f"{ONTO}#token_{tok}"}, frag
        # carries side unchanged: family on the grouping ancestor
        assert mechanism_token(store, ont.identifier, str(et)) is not None

    # Groupings declare no drives themselves; a non-mechanism type
    # resolves nothing.
    assert mechanism_drives(
        store, ont.identifier, f"{ONTO}#etype_mass_transport") == set()
    assert mechanism_drives(
        store, ont.identifier, f"{ONTO}#etype_lumped") == set()

    # Ancestry union: a user subtype inherits its parent's drive and
    # may add a coupled one alongside it.
    sub = URIRef(f"{ONTO}#etype_test_coupled")
    ont.add((sub, RDF.type, PROMO["EntityType"]))
    ont.add((sub, PROMO["parent"],
             URIRef(f"{ONTO}#etype_convection_transport")))
    ont.add((sub, PROMO["drives"], URIRef(f"{ONTO}#token_energy")))
    assert mechanism_drives(store, ont.identifier, str(sub)) == {
        f"{ONTO}#token_momentum", f"{ONTO}#token_energy"}


def test_seed_charge_transport_tree_retired(tmp_path):
    """2026-12-05 purge regression: the naked-charge conduction frame
    (§56, 2026-11-25) is non-conforming — charge is species-carried
    and crosses interfaces only in reaction stoichiometry
    (entity-foundation draft).  The seed must NOT plant
    ``etype_charge_transport``/``etype_conduction_transport``,
    ``idx_arc_charge`` or the derived ``F_el`` — floor seeds are
    idempotent, so seeding them would resurrect the purge at every
    load.  The charge TOKEN stays: charge is still a conserved
    quantity in the new frame."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph

    assert (URIRef(f"{ONTO}#etype_charge_transport"),
            RDF.type, PROMO["EntityType"]) not in ont
    assert (URIRef(f"{ONTO}#etype_conduction_transport"),
            RDF.type, PROMO["EntityType"]) not in ont
    assert (URIRef(f"{ONTO}#idx_arc_charge"),
            RDF.type, PROMO["Index"]) not in ont
    assert (URIRef(f"{PVAR}F_el"),
            RDF.type, PROMO["Variable"]) not in ont
    # the conserved-quantity token survives the frame's retirement
    assert (URIRef(f"{ONTO}#token_charge"),
            RDF.type, PROMO["Token"]) in ont


def test_seed_component_index(tmp_path):
    """§41: the component index ``C`` is floor-seeded with a literal
    element set — ``promo:elements`` ``[x,y,z]`` — no selector, no
    subIndexOf.  The element list is enforced exactly on re-seed."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    c = URIRef(f"{ONTO}#idx_component")
    assert (c, RDF.type, PROMO["Index"]) in ont
    assert str(ont.value(c, PROMO["shortName"])) == "C"
    assert json.loads(str(ont.value(c, PROMO["elements"]))) == \
        ["x", "y", "z"]
    assert (c, PROMO["selector"], None) not in ont
    assert (c, PROMO["subIndexOf"], None) not in ont
    # Floor: user edits to the element set do not drift.
    ont.set((c, PROMO["elements"], Literal('["x"]')))
    store._seed_component(ont, ONTO)
    assert json.loads(str(ont.value(c, PROMO["elements"]))) == \
        ["x", "y", "z"]


def test_seed_basis_vectors(tmp_path):
    """§41: the Cartesian basis ``e_x``/``e_y``/``e_z`` is floor-seeded
    on ``C`` — constant+parameter, dimensionless, token-neutral —
    each carrying a literal cell table (the component selectors).
    Element keys are literal names, not IRIs: no ``atIndexElement``
    links, and the tables re-seed exactly."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    c = URIRef(f"{ONTO}#idx_component")
    for el in ("x", "y", "z"):
        e = URIRef(f"{PVAR}e_{el}")
        assert (e, RDF.type, PROMO["Variable"]) in ont
        assert set(ont.objects(e, PROMO["indexStructure"])) == {c}
        assert set(ont.objects(e, PROMO["carriesToken"])) == set()
        assert (e, PROMO["tokenVector"], None) not in ont
        assert store.value_cells(ont, e) == {
            ax: (1 if ax == el else 0) for ax in ("x", "y", "z")}
        for cell in ont.objects(e, PROMO["valueCell"]):
            assert (cell, PROMO["atIndexElement"], None) not in ont
    # Floor: a doctored table is rewritten exactly on re-seed.
    ex = URIRef(f"{PVAR}e_x")
    store.set_value_cells(ont, ex, {"x": 7})
    store._seed_basis(ont, ONTO)
    assert store.value_cells(ont, ex) == {"x": 1, "y": 0, "z": 0}


def test_seed_pi_constant(tmp_path):
    """2026-12-11: π is a floor-seeded universal constant — exact
    mathematics, not measurement.  Equations are symbolic-only, so
    the constant must exist as a referenceable variable wherever a
    closed form uses trigonometric structure (empirical blending
    windows, geometric factors).  Deterministic internalID, pre-bound
    value, latex alias — the ADR-008 constant pattern."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    pi = URIRef(f"{PVAR}const_pi")
    assert (pi, RDF.type, PROMO["Variable"]) in ont
    assert str(ont.value(pi, PROMO["internalID"])) == "const_pi"
    assert str(ont.value(pi, PROMO["value"])) == "3.141592653589793"
    aliases = json.loads(str(ont.value(pi, PROMO["aliases"])))
    assert aliases["latex"] == r"\pi"
    # Idempotent floor: re-seed neither duplicates nor drifts.
    store._seed_constants(ont, ONTO)
    assert len(list(ont.subjects(RDF.type, PROMO["Variable"]))) == \
        len(set(ont.subjects(RDF.type, PROMO["Variable"])))
    # Deletion resurrects — constants are floor content, not
    # user-deletable initial state.
    ont.remove((pi, None, None))
    store._seed_constants(ont, ONTO)
    assert (pi, RDF.type, PROMO["Variable"]) in ont
    assert str(ont.value(pi, PROMO["value"])) == "3.141592653589793"


def test_seed_numeral_constants(tmp_path):
    """2026-12-22 ruling in dialogue: stoichiometric small integers
    (electron-count factors like the 2 in 2RT/F) are exact
    mathematics, not data — the numeral network carries them as
    floor-seeded constants so equations stay literal-free (R-EQ-1)
    without inventing pseudo-coefficients.  Same ADR-008 pattern as
    pi: deterministic internalID, pre-bound value, latex alias,
    resurrection on re-seed."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    for frag, value in (("const_zero", "0"), ("const_one", "1"),
                        ("const_half", "0.5"), ("const_two", "2")):
        iri = URIRef(f"{PVAR}{frag}")
        assert (iri, RDF.type, PROMO["Variable"]) in ont, frag
        assert str(ont.value(iri, PROMO["internalID"])) == frag
        assert str(ont.value(iri, PROMO["value"])) == value
    two = URIRef(f"{PVAR}const_two")
    ont.remove((two, None, None))
    store._seed_constants(ont, ONTO)
    assert (two, RDF.type, PROMO["Variable"]) in ont


def test_seed_conversion_constants(tmp_path):
    """R-DATA-26 (ruled 2026-12-29): unit-baked closure conversion is
    spelled in ordinary algebra, and the conversion factors are exact
    mathematics — dimensionless SI-prefix ratios seeded once as floor
    constants, never re-authored per closure.  Forward direction only
    (canonical numeric times the factor gives the scaled numeric);
    the inverse is spelled ``inv(conv_*)`` in algebra, so no reverse
    constants exist.  Same ADR-008 floor pattern as the numerals:
    deterministic internalID, pre-bound value, resurrection on
    re-seed."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    for frag, value in (("conv_mol_cm3", "1e-6"),
                        ("conv_g_cm3", "1e-3"),
                        ("conv_S_cm", "1e-2")):
        iri = URIRef(f"{PVAR}{frag}")
        assert (iri, RDF.type, PROMO["Variable"]) in ont, frag
        assert str(ont.value(iri, PROMO["internalID"])) == frag
        assert str(ont.value(iri, PROMO["value"])) == value
        # dimensionless — no unit vector
        assert ont.value(iri, PROMO["unitVector"]) is None
        # the doc carries the exact arithmetic for audit
        doc = str(ont.value(iri, PROMO["doc"]))
        assert "exact" in doc.lower() and "R-DATA-26" in doc
    # No inverse-direction constants — inv() spells them in algebra.
    labels = {str(ont.value(v, PROMO["internalID"]))
              for v in ont.subjects(RDF.type, PROMO["Variable"])}
    assert "conv_cm3_mol" not in labels
    # Deletion resurrects — floor content, not user content.
    cm3 = URIRef(f"{PVAR}conv_mol_cm3")
    ont.remove((cm3, None, None))
    store._seed_constants(ont, ONTO)
    assert (cm3, RDF.type, PROMO["Variable"]) in ont
    assert str(ont.value(cm3, PROMO["value"])) == "1e-6"


def test_seed_unit_compositions(tmp_path):
    """R-DATA-26: unit compositions are the audited join point between
    conversion constants and closure input-unit declarations.  Their
    factor content is exact seed content — QUDT IRIs are references
    only, never conversion machinery — and floor reseeding resurrects
    deleted composition structure."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    cls = URIRef(f"{PVAR}unitcomp_unit_composition")
    assert (cls, RDF.type, RDFS.Class) in ont
    assert str(ont.value(cls, RDFS.label)) == "UnitComposition"

    expected = {
        "unitcomp_mol_cm3": (
            "mol/cm3",
            (("http://qudt.org/vocab/unit/MOL", 1),
             ("http://qudt.org/vocab/unit/CentiM", -3))),
        "unitcomp_g_cm3": (
            "g/cm3",
            (("http://qudt.org/vocab/unit/GM", 1),
             ("http://qudt.org/vocab/unit/CentiM", -3))),
        "unitcomp_S_cm": (
            "S/cm",
            (("http://qudt.org/vocab/unit/S", 1),
             ("http://qudt.org/vocab/unit/CentiM", -1))),
    }
    for frag, (label, factors) in expected.items():
        iri = URIRef(f"{PVAR}{frag}")
        assert (iri, RDF.type, cls) in ont, frag
        assert str(ont.value(iri, RDFS.label)) == label
        entries = sorted(ont.objects(iri, PROMO["hasFactorUnit"]),
                         key=str)
        assert entries == [
            URIRef(f"{PVAR}{frag}_f{n}")
            for n in range(1, len(factors) + 1)]
        for n, (qudt_iri, exponent) in enumerate(factors, 1):
            entry = URIRef(f"{PVAR}{frag}_f{n}")
            assert ont.value(entry, PROMO["factorUnit"]) == URIRef(qudt_iri)
            assert int(ont.value(entry, PROMO["factorExponent"])) == exponent

    for conv_frag, comp_frag in (
            ("conv_mol_cm3", "unitcomp_mol_cm3"),
            ("conv_g_cm3", "unitcomp_g_cm3"),
            ("conv_S_cm", "unitcomp_S_cm")):
        assert ont.value(URIRef(f"{PVAR}{conv_frag}"),
                         PROMO["scaledUnit"]) == URIRef(f"{PVAR}{comp_frag}")

    # Factor links are floor-maintained: deletion resurrects exactly.
    comp = URIRef(f"{PVAR}unitcomp_mol_cm3")
    ont.remove((comp, PROMO["hasFactorUnit"], None))
    store._seed_unit_compositions(ont, ONTO)
    assert sorted(ont.objects(comp, PROMO["hasFactorUnit"]), key=str) == [
        URIRef(f"{PVAR}unitcomp_mol_cm3_f1"),
        URIRef(f"{PVAR}unitcomp_mol_cm3_f2")]


def test_ontology_floor_equations_are_self_contained(tmp_path):
    """2026-12-11 ruling (the E_T_cap migration): equations stored in
    the ontology graph never reference operands outside the floor.
    The ontology pins nothing and everything pins it, so an upward
    reference dangles in every artefact that pins only the floor —
    empirical forms (the constant-Cp caloric inverse was the case)
    are closure content, never floor content.  Equation alternatives
    nest inside variable records in the variable's home graph, so
    the invariant is graph-level: every incidence entry of every
    equation in the ontology graph resolves under the ontology
    namespace."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    base = f"{ONTO}#"
    offenders = []
    for e in ont.subjects(RDF.type, PROMO["Equation"]):
        inc = ont.value(e, PROMO["incidenceList"])
        if inc is None:
            continue
        for ref in json.loads(str(inc)):
            if not str(ref).startswith(base):
                offenders.append((str(e), str(ref)))
    assert offenders == []


def test_binding_cells_resolve_pin_scope(tmp_path):
    """Value cells seeded on a pinned artefact (the ontology floor's
    ``e_i`` basis vectors) reach a binding through the artefact's
    resolution scope; the artefact's own cells win on the same
    coordinate."""
    from backend.instantiate.service import _binding_cells
    store = RdfStore(tmp_path)
    store.load()
    model = "https://example.org/m_scope"
    store.create_artefact_graph(
        model, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    mg = store.dataset.graph(URIRef(model))
    ex = URIRef(f"{PVAR}e_x")
    assert _binding_cells(store, mg, {}, "", str(ex)) == \
        {"x": 1, "y": 0, "z": 0}
    # A local pin overrides the floor table on that coordinate only.
    store.set_value_cells(mg, ex, {"x": 5})
    assert _binding_cells(store, mg, {}, "", str(ex)) == \
        {"x": 5, "y": 0, "z": 0}


def test_seed_incidence_factors(tmp_path):
    """§25: one canonical F_<mech> variable per arc sub-index — fixed
    [A_k, N] shape, constant+parameter, dimensionless.  §4 neutrality:
    incidence matrices are structural operators, not physical
    quantities — they carry no token declarations."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    node = URIRef(f"{ONTO}#idx_node")
    arc = URIRef(f"{ONTO}#idx_arc")
    subs = sorted(ont.subjects(PROMO["subIndexOf"], arc))
    assert len(subs) >= 5
    for sub in subs:
        if ont.value(sub, PROMO["selector"]) is None:
            # §41: the coordinate index is arc-like but not a
            # mechanism partition — no F factor.
            continue
        mech = str(ont.value(sub, PROMO["shortName"]))[2:]
        f = URIRef(f"{PVAR}F_{mech}")
        assert (f, RDF.type, PROMO["Variable"]) in ont, mech
        assert str(ont.value(f, RDFS.label)) == f"F_{mech}"
        assert set(ont.objects(f, PROMO["indexStructure"])) == {sub, node}
        assert str(ont.value(f, PROMO["portVariable"])) == "false"
        assert set(ont.objects(f, PROMO["carriesToken"])) == set(), mech
        assert (f, PROMO["tokenVector"], None) not in ont, mech


def test_seed_incidence_factors_strips_legacy_token_decls(tmp_path):
    """§4 migration: pre-neutrality records carrying token
    declarations are stripped on re-seed (load)."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    f = URIRef(f"{PVAR}F_conv")
    ont.add((f, PROMO["carriesToken"],
             URIRef(f"{ONTO}#token_mass")))
    ont.add((f, PROMO["tokenVector"],
             Literal('{"token_mass": 1}')))
    store._seed_incidence_factors(ont, ONTO)
    assert set(ont.objects(f, PROMO["carriesToken"])) == set()
    assert (f, PROMO["tokenVector"], None) not in ont


def test_seed_incidence_factors_rehomes_legacy_spelling(tmp_path):
    """The port-variable-era ``promo:F_conv`` record is rehomed under
    the artefact namespace and normalised — internalID kept."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    legacy = URIRef("promo:F_conv")
    ont.add((legacy, RDF.type, PROMO["Variable"]))
    ont.add((legacy, PROMO["internalID"], Literal("V_4")))
    ont.add((legacy, PROMO["portVariable"], Literal(True)))
    store._seed_incidence_factors(ont, ONTO)
    f = URIRef(f"{PVAR}F_conv")
    assert (legacy, None, None) not in ont
    # §26: deterministic internal ID — the frag is the identity, so
    # ``{graph}#{internal_id}`` reproduces the canonical IRI.
    assert str(ont.value(f, PROMO["internalID"])) == "F_conv"
    assert str(ont.value(f, PROMO["portVariable"])) == "false"
    assert set(ont.objects(f, PROMO["indexStructure"])) == {
        URIRef(f"{ONTO}#idx_arc_convection"), URIRef(f"{ONTO}#idx_node")}


def test_migrate_incidence_factors_strips_duplicate_records(tmp_path):
    """Hand-authored F_* copies in artefact graphs are removed so the
    seeded ontology record is the single description."""
    store = RdfStore(tmp_path)
    store.load()
    dup = URIRef("promo:F_heat")   # the historical duplicate spelling
    g = store.dataset.get_context(URIRef(ARTEFACT))
    store.add_variable_dict(g, {
        "iri": str(dup), "label": "F_heat", "network": "physical"})
    store._migrate_variable_iris()   # rehomes to {artefact}#F_heat
    store._migrate_incidence_factors()
    assert (URIRef(f"{ARTEFACT}#F_heat"), None, None) not in g
    assert (dup, None, None) not in g
    canonical = URIRef(f"{PVAR}F_heat")
    assert (canonical, RDF.type,
            PROMO["Variable"]) in store.ontology_graph


def test_migrate_incidence_factors_strips_absolute_orphans(tmp_path):
    """The vocabulary-ns ``promo#F_*`` spelling is never canonical —
    duplicates under it are orphans even in the ontology graph."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    orphan = PROMO["F_rad"]
    ont.add((orphan, RDF.type, PROMO["Variable"]))
    ont.add((orphan, RDFS.label, Literal("F_rad")))
    store._migrate_incidence_factors()
    assert (orphan, None, None) not in ont
    # …while the canonical artefact-ns record stays.
    assert (URIRef(f"{PVAR}F_rad"), RDF.type,
            PROMO["Variable"]) in ont


def test_migrate_variable_iris_rehomes_and_rewrites(tmp_path):
    """§26: relative ``promo:X`` subjects move under their artefact's
    namespace; object references and literal tokens follow."""
    store = RdfStore(tmp_path)
    store.load()
    g = store.dataset.get_context(URIRef(ARTEFACT))
    var = URIRef("promo:x")
    store.add_variable_dict(g, {
        "iri": str(var), "label": "x", "network": "physical"})
    eq = URIRef(f"{ARTEFACT}#E_1")
    g.add((eq, RDF.type, PROMO["Equation"]))
    g.add((eq, PROMO["lhs"], var))
    g.add((eq, PROMO["incidenceList"],
           Literal('["promo:x", "promo:ghost"]')))
    g.add((URIRef(f"{ARTEFACT}#node"), PROMO["arcType"],
           URIRef("promo:ArcType/token-flow")))
    store._migrate_variable_iris()
    new = URIRef(f"{ARTEFACT}#x")
    assert (var, None, None) not in g
    assert (new, RDF.type, PROMO["Variable"]) in g
    assert (eq, PROMO["lhs"], new) in g
    assert str(g.value(eq, PROMO["incidenceList"])) == \
        f'["{new}", "{PROMO}ghost"]'
    assert (URIRef(f"{ARTEFACT}#node"), PROMO["arcType"],
            PROMO["ArcType/token-flow"]) in g


def test_migrate_variable_iris_consolidates_split_record(tmp_path):
    """A variable written into two graphs merges into the graph that
    holds an equation naming it — the home record wins literal
    conflicts, the foreign copy uniques are absorbed."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    lib = store.dataset.get_context(URIRef(ARTEFACT))
    var = URIRef("promo:heat")
    eq = URIRef(f"{ONTO}#E_9")
    ont.add((eq, RDF.type, PROMO["Equation"]))
    ont.add((eq, PROMO["lhs"], var))
    for g in (ont, lib):
        store.add_variable_dict(g, {
            "iri": str(var), "label": "heat", "network": "physical"})
    lib.add((var, PROMO["doc"], Literal("library doc")))
    ont.add((var, PROMO["doc"], Literal("ontology doc")))
    store._migrate_variable_iris()
    new = URIRef(f"{ONTO}#heat")
    assert (var, None, None) not in ont
    assert (var, None, None) not in lib
    assert (new, RDF.type, PROMO["Variable"]) in ont
    assert (new, None, None) not in lib
    assert str(ont.value(new, PROMO["doc"])) == "ontology doc"
    assert (eq, PROMO["lhs"], new) in ont


def test_heal_vocab_ns_refs_repoints_and_strips(tmp_path):
    """Assignment/canonical references spelt ``promo#X`` heal on load:
    a unique same-local-name subject wins the ref, dead variable role
    claims are stripped, list members and vocabulary terms stay."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    home = URIRef(f"{PVAR}F_conv")
    assert (home, RDF.type, PROMO["Variable"]) in ont
    g = store.dataset.get_context(URIRef(ARTEFACT))
    rec = URIRef(f"{ARTEFACT}#asg_1")
    g.add((rec, RDF.type, PROMO["BehaviourAssignment"]))
    g.add((rec, PROMO["hasInstantiatedVariable"], PROMO["F_conv"]))
    g.add((rec, PROMO["hasInstantiatedVariable"], PROMO["gone"]))
    g.add((rec, PROMO["arcType"], PROMO["ArcType/token-flow"]))
    node = BNode()   # canonical hasArguments list member
    g.add((node, RDF["first"], PROMO["F_conv"]))
    g.add((node, RDF["first"], PROMO["dead"]))
    eq = URIRef(f"{ARTEFACT}#E_1")
    g.add((eq, PROMO["incidenceList"], Literal(f'["{PROMO}F_conv"]')))
    store._heal_vocab_ns_refs()
    assert (rec, PROMO["hasInstantiatedVariable"], home) in g
    assert (rec, PROMO["hasInstantiatedVariable"], PROMO["F_conv"]) not in g
    assert (rec, PROMO["hasInstantiatedVariable"], PROMO["gone"]) not in g
    assert (rec, PROMO["arcType"], PROMO["ArcType/token-flow"]) in g
    assert (node, RDF["first"], home) in g
    assert (node, RDF["first"], PROMO["dead"]) in g   # list stays intact
    assert str(g.value(eq, PROMO["incidenceList"])) == f'["{home}"]'


def test_migrate_config_space_kernel(tmp_path):
    """§29 (ruled 2026-12-15): the configuration-space kernel — the
    universal quantities and their Legendre-lattice definitions —
    moves from the library into the ontology floor.  Lattice equations
    follow their variables with expression trees and rewritten IRIs;
    application/dynamic alternatives stay behind anchored; references
    everywhere rewrite, and re-running is a no-op."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    lib = store.dataset.get_context(URIRef("https://w3id.org/promo/library"))
    # p_term with its lattice definition and one stay-behind alternative
    v_p = URIRef("https://w3id.org/promo/library#V_10")
    lib.add((v_p, RDF.type, PROMO["Variable"]))
    lib.add((v_p, RDFS.label, Literal("p_term")))
    eq = URIRef("https://w3id.org/promo/library#E_2")
    stay = URIRef("https://w3id.org/promo/library#E_99")
    lib.add((v_p, PROMO["hasEquation"], eq))
    lib.add((v_p, PROMO["hasEquation"], stay))
    lib.add((eq, RDF.type, PROMO["Equation"]))
    lib.add((eq, PROMO["lhs"], v_p))
    lib.add((eq, PROMO["incidenceList"], Literal(
        '["https://w3id.org/promo/library#V_10",'
        ' "https://w3id.org/promo/library#V_23"]')))
    # …with a canonical expression tree referencing operand leaves
    root = URIRef("https://w3id.org/promo/library#E_2/expression")
    cell = BNode()
    lib.add((eq, PROMO["rhsExpression"], root))
    lib.add((root, RDF.type, PROMO["Expression"]))
    lib.add((root, PROMO["hasOperation"], URIRef(f"{PROMO}neg")))
    lib.add((root, PROMO["hasArguments"], cell))
    lib.add((cell, RDF["first"],
             URIRef("https://w3id.org/promo/library#V_23")))
    # the stay-behind alternative
    lib.add((stay, RDF.type, PROMO["Equation"]))
    lib.add((stay, PROMO["lhs"], v_p))
    # V leaf, plus a consumer equation referencing the kernel
    lib.add((URIRef("https://w3id.org/promo/library#V_23"),
             RDF.type, PROMO["Variable"]))
    other = URIRef("https://w3id.org/promo/library#E_other")
    lib.add((other, RDF.type, PROMO["Equation"]))
    lib.add((other, PROMO["incidenceList"], Literal(
        '["https://w3id.org/promo/library#V_10"]')))

    store._migrate_config_space_kernel()

    new_p = URIRef(f"{PVAR}V_10")
    new_v = URIRef(f"{PVAR}V_23")
    new_eq = URIRef(f"{PVAR}E_2")
    # kernel records live in the floor, gone from the library
    assert (new_p, RDF.type, PROMO["Variable"]) in ont
    assert (new_v, RDF.type, PROMO["Variable"]) in ont
    assert (v_p, None, None) not in lib
    assert (URIRef("https://w3id.org/promo/library#V_23"), None, None) not in lib
    # the lattice equation moved with IRI re-home, label/operands intact
    assert (new_eq, RDF.type, PROMO["Equation"]) in ont
    assert (new_eq, PROMO["lhs"], new_p) in ont
    inc = json.loads(str(ont.value(new_eq, PROMO["incidenceList"])))
    assert inc == [str(new_p), str(new_v)]
    # the expression tree moved, leaf references rewritten
    new_root = URIRef(f"{PVAR}E_2/expression")
    assert (new_root, RDF.type, PROMO["Expression"]) in ont
    assert any(o == new_v for o in ont.objects(None, RDF["first"]))
    assert (None, RDF["first"],
            URIRef("https://w3id.org/promo/library#V_23")) not in ont
    # the stay-behind kept its library home, anchored to the new IRI
    assert (stay, RDF.type, PROMO["Equation"]) in lib
    assert (new_p, PROMO["hasEquation"], stay) in lib
    assert (new_p, PROMO["hasEquation"], stay) not in ont
    assert (stay, PROMO["lhs"], new_p) in lib
    # the anchor is a typed sparse variable record (R-DATA-24) —
    # untyped it never surfaces in variable loading and the
    # alternative silently drops out of the merged record
    assert (new_p, RDF.type, PROMO["Variable"]) in lib
    assert (new_p, PROMO["internalID"], None) not in lib
    # consumer literals rewrite in place
    assert str(lib.value(other, PROMO["incidenceList"])) == \
        f'["{new_p}"]'
    # idempotent: a second pass changes nothing
    before = len(ont), len(lib)
    store._migrate_config_space_kernel()
    assert (len(ont), len(lib)) == before


def test_migrate_config_space_kernel_relocates_ontology_ns_equation(tmp_path):
    """``E_2``'s real-world shape: the equation subject is already
    ontology-namespaced but library-hosted — migration relocates the
    triples without rewriting the IRI."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    lib = store.dataset.get_context(URIRef("https://w3id.org/promo/library"))
    v_p = URIRef("https://w3id.org/promo/library#V_10")
    eq = URIRef(f"{PVAR}E_2")   # ontology-namespace, library-hosted
    lib.add((v_p, RDF.type, PROMO["Variable"]))
    lib.add((v_p, PROMO["hasEquation"], eq))
    lib.add((eq, RDF.type, PROMO["Equation"]))
    lib.add((eq, PROMO["lhs"], v_p))
    store._migrate_config_space_kernel()
    assert (eq, RDF.type, PROMO["Equation"]) in ont
    assert (eq, None, None) not in lib
    assert (eq, PROMO["lhs"], URIRef(f"{PVAR}V_10")) in ont


def test_seed_configuration_space(tmp_path):
    """§29: conjugate pairs assert both directions, natural
    coordinates record each potential's home chart, facts re-seed
    after deletion, and nothing seeds while referents are missing."""
    store = RdfStore(tmp_path)
    store.load()
    ont = store.ontology_graph
    # fresh floor: the kernel is absent — no dangling claims
    store._seed_configuration_space()
    assert (None, PROMO["conjugateTo"], None) not in ont
    assert (None, PROMO["naturalCoordinate"], None) not in ont
    # kernel residents arrive
    for frag in ("V_5", "V_6", "V_7", "V_9", "V_10", "V_23",
                 "V_35", "V_45", "V_46", "V_47"):
        ont.add((URIRef(f"{PVAR}{frag}"), RDF.type, PROMO["Variable"]))
    store._seed_configuration_space()
    pairs = set(ont.triples((None, PROMO["conjugateTo"], None)))
    for a, b in (("V_9", "V_7"), ("V_10", "V_23"), ("V_35", "V_6")):
        assert (URIRef(f"{PVAR}{a}"), PROMO["conjugateTo"],
                URIRef(f"{PVAR}{b}")) in pairs
        assert (URIRef(f"{PVAR}{b}"), PROMO["conjugateTo"],
                URIRef(f"{PVAR}{a}")) in pairs
    g_coords = set(ont.objects(URIRef(f"{PVAR}V_47"),
                               PROMO["naturalCoordinate"]))
    assert g_coords == {URIRef(f"{PVAR}V_9"), URIRef(f"{PVAR}V_10"),
                        URIRef(f"{PVAR}V_6")}
    u_coords = set(ont.objects(URIRef(f"{PVAR}V_5"),
                               PROMO["naturalCoordinate"]))
    assert u_coords == {URIRef(f"{PVAR}V_7"), URIRef(f"{PVAR}V_23"),
                        URIRef(f"{PVAR}V_6")}
    # floor facts are not user content — deletion resurrects
    ont.remove((URIRef(f"{PVAR}V_9"), PROMO["conjugateTo"],
                URIRef(f"{PVAR}V_7")))
    store._seed_configuration_space()
    assert (URIRef(f"{PVAR}V_9"), PROMO["conjugateTo"],
            URIRef(f"{PVAR}V_7")) in ont


def test_heal_anchor_typing(tmp_path):
    """R-DATA-24 sparse anchors must be typed promo:Variable —
    untyped they never surface in variable loading and their
    alternatives silently drop out of merged records.  The heal
    types any subject carrying hasEquation links, in every
    editable graph, idempotently."""
    store = RdfStore(tmp_path)
    store.load()
    lib = store.dataset.get_context(URIRef("https://w3id.org/promo/library"))
    # an untyped anchor as written by the pre-fix kernel migration
    foreign = URIRef(f"{PVAR}V_45")
    alt = URIRef("https://w3id.org/promo/library#E_86")
    lib.add((foreign, PROMO["hasEquation"], alt))
    assert (foreign, RDF.type, PROMO["Variable"]) not in lib
    store._heal_anchor_typing()
    assert (foreign, RDF.type, PROMO["Variable"]) in lib
    # nothing else is added — anchors stay sparse
    assert len(list(lib.triples((foreign, None, None)))) == 2
    # idempotent: a second pass adds nothing
    before = len(lib)
    store._heal_anchor_typing()
    assert len(lib) == before


ONT2 = "https://example.org/ont2"
LIB = "https://example.org/lib"
MODEL = "https://example.org/model"


def test_resolution_scope_is_transitive(tmp_path):
    """§27: pins compose — a model pinning a library sees the
    library's ontology pins, and the ontology's own pins too.
    Self first, then pins breadth-first."""
    store = RdfStore(tmp_path)
    store.load()
    ont2 = URIRef(ONT2)
    base = store.dataset.get_context(ont2)
    # ont2 extends the core ontology
    base.add((ont2, PROMO["usesOntology"], store.ONTOLOGY_GRAPH_IRI))
    store.create_artefact_graph(
        LIB, "Library", uses=[ONT2])
    store.create_artefact_graph(
        MODEL, "Model", uses_library=[LIB])

    scope = [str(i) for i in store.resolution_scope(MODEL)]
    assert scope[0] == MODEL
    assert set(scope) == {
        MODEL, LIB, ONT2, str(store.ONTOLOGY_GRAPH_IRI)}

    # And a library scoped to its own pins sees its ontology set.
    lib_scope = {str(i) for i in store.resolution_scope(LIB)}
    assert lib_scope == {
        LIB, ONT2, str(store.ONTOLOGY_GRAPH_IRI)}


def test_resolution_scope_excludes_resource_pins(tmp_path):
    """usesAssignment / usesSpecies are resource pins consumed by
    their services, not vocabulary — they stay out of the scope."""
    store = RdfStore(tmp_path)
    store.load()
    spec = URIRef("https://example.org/species")
    asg = URIRef("https://example.org/asg")
    store.create_artefact_graph(
        MODEL, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    g = store.dataset.get_context(URIRef(MODEL))
    g.add((URIRef(MODEL), PROMO["usesSpecies"], spec))
    g.add((URIRef(MODEL), PROMO["usesAssignment"], asg))
    scope = {str(i) for i in store.resolution_scope(MODEL)}
    assert scope == {MODEL, str(store.ONTOLOGY_GRAPH_IRI)}


def test_resolution_scope_cycle_safe(tmp_path):
    """Mutual pins terminate (each visited once)."""
    store = RdfStore(tmp_path)
    store.load()
    a, b = URIRef(LIB), URIRef(ONT2)
    ga = store.dataset.get_context(a)
    gb = store.dataset.get_context(b)
    ga.add((a, PROMO["usesLibrary"], b))
    gb.add((b, PROMO["usesOntology"], a))
    scope = [str(i) for i in store.resolution_scope(LIB)]
    assert sorted(scope) == sorted([LIB, ONT2])


def test_create_artefact_canonicalises_trailing_slash(tmp_path):
    """Creation writes the canonical slash-free IRI: a stored
    ``…/x/`` graph is unreachable through graph_param/editable_param
    (both strip the slash), leaving the artefact orphaned — observed
    with a hub-created model whose pins silently resolved empty."""
    store = RdfStore(tmp_path)
    store.load()
    ont = str(store.ONTOLOGY_GRAPH_IRI)
    iri = store.create_artefact_graph(
        MODEL + "/", "Model", label="m",
        uses=[ont + "/"], uses_library=[LIB + "/"])

    assert str(iri) == MODEL
    g = store.dataset.get_context(URIRef(MODEL))
    assert len(g)                       # content lives on the canonical graph
    assert not len(store.dataset.get_context(URIRef(MODEL + "/")))
    assert str(g.value(URIRef(MODEL), PROMO["usesOntology"])) == ont
    assert str(g.value(URIRef(MODEL), PROMO["usesLibrary"])) == LIB

    # The pin is honoured by scope resolution — the artefact is not
    # an empty island.
    scope = {str(i) for i in store.resolution_scope(MODEL)}
    assert {MODEL, LIB, ont} <= scope

    # Re-creating the same line under either spelling is one graph.
    try:
        store.create_artefact_graph(MODEL + "/", "Model")
    except ValueError as exc:
        assert "already exists" in str(exc)
    else:                                # pragma: no cover
        raise AssertionError("slash variant created a shadow graph")


def test_fork_canonicalises_iris(tmp_path):
    """fork_graph shares the write boundary: source resolves
    leniently, the new artefact lands slash-free."""
    store = RdfStore(tmp_path)
    store.load()
    store.create_artefact_graph(LIB, "Library")
    new = store.fork_graph(LIB + "/", ONT2 + "/", label="fork")
    assert str(new) == ONT2
    assert len(store.dataset.get_context(URIRef(ONT2)))
    assert not len(store.dataset.get_context(URIRef(ONT2 + "/")))


def test_provenance_vocabulary_and_datasource_pin(tmp_path):
    """R-DATA-5..8 regression: DataSource is an artefact type;
    usesDataSource pins stamp at creation, survive fork, stay out of
    resolution scope (resource pin, not vocabulary); the provenance
    vocabulary declares itself on artefact graphs."""
    store = RdfStore(tmp_path)
    store.load()
    src = "https://example.org/ds/podlaha94"
    # A DataSource artefact is creatable and typed.
    store.create_artefact_graph(src, "DataSource", label="Podlaha 1994")
    gs = store.dataset.get_context(URIRef(src))
    assert (URIRef(src), RDF.type, PROMO["DataSource"]) in gs
    # Source metadata + a location inside it.
    loc = URIRef(f"{src}#tableII")
    gs.add((URIRef(src), PROMO["sourceCitation"],
            Literal("Podlaha & Cheh, JES 141(1) 15 (1994)")))
    gs.add((loc, RDF.type, PROMO["SourceLocation"]))
    gs.add((loc, PROMO["inSource"], URIRef(src)))
    gs.add((loc, PROMO["locator"], Literal("Table II, p. 19")))
    # Provenance link on a model record + the pin.
    store.create_artefact_graph(
        MODEL, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)],
        uses_data_source=[src])
    g = store.dataset.get_context(URIRef(MODEL))
    assert str(g.value(URIRef(MODEL), PROMO["usesDataSource"])) == src
    rec = URIRef(f"{MODEL}#V_1")
    g.add((rec, PROMO["provenance"], loc))
    # Resource pin: stays out of resolution scope (like usesSpecies).
    scope = {str(i) for i in store.resolution_scope(MODEL)}
    assert scope == {MODEL, str(store.ONTOLOGY_GRAPH_IRI)}
    # Fork carries the pin.
    fork = store.fork_graph(MODEL, "https://example.org/model2")
    gf = store.dataset.get_context(fork)
    assert str(gf.value(fork, PROMO["usesDataSource"])) == src
    # Vocabulary self-declares: predicates and classes are typed.
    for term in ("usesDataSource", "provenance", "inSource",
                 "locator", "sourceCitation"):
        assert (PROMO[term], RDF.type, RDF.Property) in g, term
    assert (PROMO["DataSource"], RDF.type, RDFS.Class) in gs
    assert (PROMO["SourceLocation"], RDF.type, RDFS.Class) in g


def test_closure_artefact_and_pin(tmp_path):
    """R-DATA-17 regression: Closure is an artefact type; usesClosure
    pins stamp at creation, survive fork, and — unlike usesDataSource —
    DO join resolution scope (closure lines carry var/expr content);
    the vocabulary self-declares."""
    store = RdfStore(tmp_path)
    store.load()
    clo = "https://example.org/closure/podlaha-tableIV"
    # A Closure artefact is creatable and typed.
    store.create_artefact_graph(
        clo, "Closure", label="Podlaha Table IV electrolyte",
        uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    gc = store.dataset.get_context(URIRef(clo))
    assert (URIRef(clo), RDF.type, PROMO["Closure"]) in gc
    # A model pins the closure line at creation.
    store.create_artefact_graph(
        MODEL, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)],
        uses_closure=[clo])
    g = store.dataset.get_context(URIRef(MODEL))
    assert str(g.value(URIRef(MODEL), PROMO["usesClosure"])) == clo
    # Resolution pin: the closure line joins the scope (var/expr
    # content), breadth-first after the artefact itself.
    scope = [str(i) for i in store.resolution_scope(MODEL)]
    assert clo in scope
    assert scope[0] == MODEL
    # Fork carries the pin.
    fork = store.fork_graph(MODEL, "https://example.org/model2")
    gf = store.dataset.get_context(fork)
    assert str(gf.value(fork, PROMO["usesClosure"])) == clo
    # Vocabulary self-declares.
    assert (PROMO["usesClosure"], RDF.type, RDF.Property) in g
    assert (PROMO["Closure"], RDF.type, RDFS.Class) in gc


def test_seed_provenance_axes(tmp_path):
    """R-DATA-6 regression: the seed floor carries the provenance
    query axes — sourceType / extractionFidelity / fitQuality
    instances typed under their axis classes, idempotent."""
    store = RdfStore(tmp_path)
    store.load()  # seeds the default ontology incl. seed floor
    g = store.ontology_graph
    base = str(store.ONTOLOGY_GRAPH_IRI)
    for cls_frag, _label, instances in (
            ("provclass_source_type", None, (
                "provsrc_journal_article", "provsrc_database_snapshot",
                "provsrc_thesis", "provsrc_experimental_record")),
            ("provclass_extraction_fidelity", None, (
                "provfid_verified", "provfid_ocr_unverified",
                "provfid_manual_transcription")),
            ("provclass_fit_quality", None, (
                "provfit_measured", "provfit_fitted",
                "provfit_fitted_high_uncertainty", "provfit_reviewed",
                "provfit_derived"))):
        cls = store.mint_iri(base, cls_frag)
        assert (cls, RDF.type, RDFS.Class) in g, cls_frag
        for frag in instances:
            iri = store.mint_iri(base, frag)
            assert (iri, RDF.type, cls) in g, frag
            assert g.value(iri, RDFS.label) is not None
    # Idempotent: re-applying the floor changes nothing.
    before = len(g)
    store.apply_seed_floor(g, base)
    assert len(g) == before


def test_seed_interpolation_methods(tmp_path):
    """R-DATA-16 regression: interpolation methods are ontology-seeded
    instances carrying differentiability order + derivative semantics
    — multilinear is C0 with interpolant-exact derivatives; the
    derivative-semantics instances seed under their own class.
    Idempotent re-seed."""
    store = RdfStore(tmp_path)
    store.load()
    g = store.ontology_graph
    base = str(store.ONTOLOGY_GRAPH_IRI)

    ml = store.mint_iri(base, "interp_multilinear")
    cls = store.mint_iri(base, "interpclass_method")
    assert (cls, RDF.type, RDFS.Class) in g
    assert (ml, RDF.type, cls) in g
    assert g.value(ml, PROMO["differentiabilityOrder"]).toPython() == 0
    sem = g.value(ml, PROMO["derivativeSemantics"])
    assert sem == store.mint_iri(base, "interpderiv_interpolant_exact")
    semcls = store.mint_iri(base, "interpclass_derivative_semantics")
    assert (semcls, RDF.type, RDFS.Class) in g
    assert (sem, RDF.type, semcls) in g
    noise = store.mint_iri(base, "interpderiv_estimator_noise_model")
    assert (noise, RDF.type, semcls) in g

    # Vocabulary self-declares on the ontology graph.
    assert (PROMO["TableSurface"], RDF.type, RDFS.Class) in g
    for prop in ("tableSurface", "tableAxes", "tableValues",
                 "interpolationMethod", "differentiabilityOrder",
                 "derivativeSemantics"):
        assert (PROMO[prop], RDF.type, RDF.Property) in g, prop

    # Idempotent: re-applying the floor changes nothing.
    before = len(g)
    store.apply_seed_floor(g, base)
    assert len(g) == before


def test_seed_aggregation_states(tmp_path):
    """R-DATA-9 regression (ruled 2026-12-10): the seed floor carries
    the hierarchical aggregation-state taxonomy — gas/liquid/solid
    plus aqueous parented under liquid — instances of one seeded
    class; the key predicates self-declare; re-seed idempotent."""
    store = RdfStore(tmp_path)
    store.load()
    g = store.ontology_graph
    base = str(store.ONTOLOGY_GRAPH_IRI)

    cls = store.mint_iri(base, "aggclass_aggregation_state")
    assert (cls, RDF.type, RDFS.Class) in g
    for frag in ("aggstate_fluid", "aggstate_gas", "aggstate_liquid",
                 "aggstate_aqueous", "aggstate_solid"):
        iri = store.mint_iri(base, frag)
        assert (iri, RDF.type, cls) in g, frag
        assert g.value(iri, RDFS.label) is not None
    # The hierarchy: gas/liquid is-a fluid (added 2026-12-18 — first
    # consumer: the methane EOS data artefact, valid across the whole
    # fluid region), aqueous is-a liquid.  Key joins never use this —
    # it exists for refinement and selection only.
    for child in ("aggstate_gas", "aggstate_liquid"):
        assert (store.mint_iri(base, child), PROMO["parent"],
                store.mint_iri(base, "aggstate_fluid")) in g, child
    assert (store.mint_iri(base, "aggstate_aqueous"), PROMO["parent"],
            store.mint_iri(base, "aggstate_liquid")) in g
    # fluid/solid are roots (no parent link).
    for frag in ("aggstate_fluid", "aggstate_solid"):
        assert g.value(store.mint_iri(base, frag),
                       PROMO["parent"]) is None, frag

    # Key predicates self-declare with convention docs.
    for prop in ("casNumber", "inChI", "aggregationState"):
        assert (PROMO[prop], RDF.type, RDF.Property) in g, prop
        assert g.value(PROMO[prop], PROMO["doc"]) is not None, prop

    # Parent links resurrect: delete the aqueous→liquid link, re-apply
    # the floor, the seeded structure is restored.
    aq = store.mint_iri(base, "aggstate_aqueous")
    liq = store.mint_iri(base, "aggstate_liquid")
    g.remove((aq, PROMO["parent"], liq))
    store.apply_seed_floor(g, base)
    assert (aq, PROMO["parent"], liq) in g

    # Idempotent: re-applying the floor changes nothing.
    before = len(g)
    store.apply_seed_floor(g, base)
    assert len(g) == before


def test_seed_state_classification_merge(tmp_path):
    """§24/R-ONT-7 regression (ruled 2026-12-14, evening revision):
    primary/secondary live as children of ``function:state`` —
    fundamental/derived is structural (graph leaves), never authored,
    so there is no orthogonal authored distinction and the pair needs
    no dedicated axis.  The merged tree gives is-a-state inheritance:
    a primary-state pick is discoverable as a state transitively.
    Retired: ``function:fundamental-state`` and the same-day
    state-role axis wholesale."""
    store = RdfStore(tmp_path)
    store.load()
    g = store.ontology_graph
    base = str(store.ONTOLOGY_GRAPH_IRI)

    fun_axis = store.mint_iri(base, "axis_function_physical")
    state = store.mint_iri(base, "term_function_state")
    for frag, label in (
        ("term_function_primary_state", "primary-state"),
        ("term_function_secondary_state", "secondary-state"),
    ):
        iri = store.mint_iri(base, frag)
        assert (iri, RDF.type, PROMO["AxisTerm"]) in g, frag
        assert g.value(iri, RDFS.label).toPython() == label
        assert g.value(iri, PROMO["hasAxis"]) == fun_axis
        assert g.value(iri, PROMO["parent"]) == state

    # Retired vocabulary stays out: fundamental-state and the
    # state-role axis with its terms.
    for frag in ("term_function_fundamental_state",
                 "term_staterole_primary_state",
                 "term_staterole_secondary_state",
                 "axis_staterole_physical"):
        iri = store.mint_iri(base, frag)
        assert (iri, None, None) not in g, frag
        assert (None, None, iri) not in g, frag

    # Resurrection: drop the merged primary term, re-apply — it
    # comes back under function:state.
    primary = store.mint_iri(base, "term_function_primary_state")
    g.remove((primary, None, None))
    store.apply_seed_floor(g, base)
    assert (primary, RDF.type, PROMO["AxisTerm"]) in g
    assert g.value(primary, PROMO["parent"]) == state

    # …but resurrecting a RETIRED term by hand is undone again.
    fundamental = store.mint_iri(base, "term_function_fundamental_state")
    g.add((fundamental, RDF.type, PROMO["AxisTerm"]))
    store.apply_seed_floor(g, base)
    assert (fundamental, None, None) not in g

    # Idempotent: re-applying the floor changes nothing.
    before = len(g)
    store.apply_seed_floor(g, base)
    assert len(g) == before


def test_migrate_state_classification_picks(tmp_path):
    """§24/R-ONT-7 load-time migration: legacy picks rewrite onto the
    merged terms — fundamental-state → primary-state (the legacy pick
    was the integrator-carried class), the state-role axis terms onto
    their function-axis counterparts.  Idempotent once rewritten."""
    store = RdfStore(tmp_path)
    store.load()
    base = str(store.ONTOLOGY_GRAPH_IRI)
    ont = store.mint_iri
    primary = ont(base, "term_function_primary_state")
    secondary = ont(base, "term_function_secondary_state")

    g = store.ontology_graph
    var = ont(base, "V_testpick")
    cases = (
        ("term_function_fundamental_state", primary),
        ("term_staterole_primary_state", primary),
        ("term_staterole_secondary_state", secondary),
    )
    for frag, _target in cases:
        g.add((var, PROMO["axisValue"], ont(base, frag)))
    store._migrate_state_classification_picks()
    for frag, target in cases:
        assert (var, PROMO["axisValue"], ont(base, frag)) not in g
        assert (var, PROMO["axisValue"], target) in g

    # Idempotent: second run changes nothing (set-semantics graph).
    before = len(g)
    store._migrate_state_classification_picks()
    assert len(g) == before

    # Cleanup so the fixture graph stays pristine for other uses.
    g.remove((var, PROMO["axisValue"], None))


def test_table_surface_roundtrip(tmp_path):
    """R-DATA-15 storage channel: set_table_surface validates the
    flat length against the axis product, round-trips axes/values/
    method, and re-sets replace (one table per variable)."""
    store = RdfStore(tmp_path)
    store.load()
    g = store.ontology_graph
    var = store.mint_iri(str(store.ONTOLOGY_GRAPH_IRI), "var_surf")
    method = store.mint_iri(str(store.ONTOLOGY_GRAPH_IRI),
                            "interp_multilinear")
    axes = [{"variable": "https://example.org/x",
             "units": [0] * 7, "grid": [0.0, 1.0, 2.0]},
            {"variable": "https://example.org/y",
             "units": [0] * 7, "grid": [0.0, 1.0]}]
    values = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    store.set_table_surface(g, var, axes, values, method)
    tab = store.table_surface(g, var)
    assert tab is not None
    assert [a["grid"] for a in tab["axes"]] == \
        [[0.0, 1.0, 2.0], [0.0, 1.0]]
    assert tab["values"] == values
    assert tab["method"] == str(method)
    assert tab["values"] == values
    # Replace semantics: one table resource per variable.
    store.set_table_surface(g, var, axes, values, method)
    tabs = list(g.objects(var, PROMO["tableSurface"]))
    assert len(tabs) == 1
    # Length mismatch refuses.
    import pytest
    with pytest.raises(Exception):
        store.set_table_surface(g, var, axes, values[:-1], method)


def test_seed_exact_constants(tmp_path):
    """R-DATA-10 regression: the SI-2019 exact foundation seeds with
    literal values; the exact-derived constants (const_F, R) are
    value-free — an initialise-class equation IS the content, and the
    compile-checked units of the derivation match the declared units
    (the write-path units check is the exactness proof).  Re-seed is
    idempotent: the floor must not fight the load migrations (numeric
    E_N ids, canonical label-spelled rhs)."""
    import json as _json
    from backend.ontology.rdf_context import RdfContext
    from backend.equation.compile_space import CompileSpace
    from backend.equation.checker import check
    from backend.equation.parser import parse
    from backend.equation.syntax import Var

    store = RdfStore(tmp_path)
    store.load()
    g = store.ontology_graph
    base = str(store.ONTOLOGY_GRAPH_IRI)

    foundation = {
        "const_e": ("1.602176634e-19", [1, 0, 0, 0, 0, 1, 0, 0]),
        "const_Avo": ("6.02214076e23", [0, 0, -1, 0, 0, 0, 0, 0]),
        "const_Boltz": ("1.380649e-23", [-2, 2, 0, 1, -1, 0, 0, 0]),
    }
    for frag, (value, units) in foundation.items():
        iri = store.mint_iri(base, frag)
        assert g.value(iri, PROMO["value"]).toPython() == value
        assert _json.loads(g.value(iri, PROMO["unitVector"])
                           .toPython()) == units

    iclass = store.mint_iri(base, "eqclass_initialise")
    derived = {
        "const_F": [1, 0, -1, 0, 0, 1, 0, 0],
        "const_R": [-2, 2, -1, 1, -1, 0, 0, 0],
    }
    context = RdfContext(store, graph_iris=store.resolution_scope(
        g.identifier))
    for frag, expected_units in derived.items():
        iri = store.mint_iri(base, frag)
        # Value-free: the number only ever exists as a computed result.
        assert g.value(iri, PROMO["value"]) is None
        eq = g.value(iri, PROMO["hasEquation"])
        assert eq is not None
        assert g.value(eq, PROMO["equationClass"]) == iclass
        # The derivation compile-checks and its inferred units match
        # the declaration exactly.
        var = context.variables()[str(iri)]
        rhs = str(g.value(eq, PROMO["rhs"]))
        space = CompileSpace(
            context.variables(), context.indices(),
            variable_definition_network=var.network,
            expression_definition_network=var.network,
            accessible_networks=context.accessible_networks(
                var.network),
            network_tree=context.tree())
        checked = check(parse(rhs), space, Var(var.label))
        assert checked.units.as_list() == expected_units

    # Idempotent: re-applying the floor changes nothing — no fight
    # with the migration-assigned numeric ids or canonical spelling.
    before = set(g)
    store.apply_seed_floor(g, base)
    assert set(g) == before


def test_data_artefact_and_pin(tmp_path):
    """R-DATA-2/11 regression: Data is an artefact type; usesData pins
    stamp at creation, survive fork, are replaceable via the pins
    endpoint vocabulary, and — like usesDataSource — do NOT join
    resolution scope (data artefacts carry values, never var/expr
    content).  The vocabulary self-declares."""
    store = RdfStore(tmp_path)
    store.load()
    data = "https://example.org/data/zno"
    # A Data artefact is creatable and typed.
    store.create_artefact_graph(
        data, "Data", label="ZnO formation data",
        uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    gd = store.dataset.get_context(URIRef(data))
    assert (URIRef(data), RDF.type, PROMO["Data"]) in gd
    # A model pins the data artefact at creation.
    store.create_artefact_graph(
        MODEL, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)],
        uses_data=[data])
    g = store.dataset.get_context(URIRef(MODEL))
    assert str(g.value(URIRef(MODEL), PROMO["usesData"])) == data
    # NOT a resolution pin: data artefacts carry no var/expr content,
    # so the scope is unchanged by the pin.
    scope = [str(i) for i in store.resolution_scope(MODEL)]
    assert data not in scope
    assert scope[0] == MODEL
    # Fork carries the pin.
    fork = store.fork_graph(MODEL, "https://example.org/model2")
    gf = store.dataset.get_context(fork)
    assert str(gf.value(fork, PROMO["usesData"])) == data
    # Vocabulary self-declares.
    assert (PROMO["usesData"], RDF.type, RDF.Property) in g
    assert (PROMO["Data"], RDF.type, RDFS.Class) in gd


def test_resolve_value_cell_reference_and_snapshot(tmp_path):
    """R-DATA-11 regression: resolution copies the curated data-layer
    value into the instantiation-side cell (the snapshot) and stamps
    valueReference + resolvedVersion; a frozen-then-reversioned source
    flags in the advisory staleness scan; drafts never go stale;
    referencing a valueless hole is a curation error."""
    store = RdfStore(tmp_path)
    store.load()
    data = "https://example.org/data/zno"
    store.create_artefact_graph(
        data, "Data", uses=[str(store.ONTOLOGY_GRAPH_IRI)])
    gd = store.dataset.get_context(URIRef(data))
    src_var = URIRef(f"{data}#molarMass")
    store.set_value_cells(gd, src_var, {"": 81.39})
    src_cell = next(gd.objects(src_var, PROMO["valueCell"]))

    # Freeze v1 — the curated publication.
    store.freeze_version("v1", data)
    frozen = store.dataset.get_context(URIRef(f"{data}/v1"))
    frozen_cell = next(frozen.objects(src_var, PROMO["valueCell"]))

    # Resolve into a model-side variable: snapshot copy + stamps.
    store.create_artefact_graph(
        MODEL, "Model", uses=[str(store.ONTOLOGY_GRAPH_IRI)],
        uses_data=[data])
    gm = store.dataset.get_context(URIRef(MODEL))
    var = URIRef(f"{MODEL}#M_ZnO")
    cell = store.resolve_value_cell(
        gm, var, "", frozen, frozen_cell)
    assert gm.value(cell, PROMO["value"]).toPython() == 81.39
    assert gm.value(cell, PROMO["valueReference"]) == frozen_cell
    assert str(gm.value(cell, PROMO["resolvedVersion"])) == "v1"
    # The copy is independent — the snapshot, not the reference,
    # carries the value into the model.
    assert (cell, RDF.type, PROMO["ValueCell"]) in gm

    # Frozen sources never go stale while the version is current.
    assert store.stale_value_cells(gm) == []

    # Draft sources resolve to the graph IRI as stamp — drafts drift
    # by authoring, not versioning; the scan stays silent.
    cell2 = store.resolve_value_cell(
        gm, URIRef(f"{MODEL}#M_draft"), "", gd, src_cell)
    assert str(gm.value(cell2, PROMO["resolvedVersion"])) == data
    assert store.stale_value_cells(gm) == []

    # Curation moves on: v2 supersedes v1 — the v1-resolved cell
    # flags stale, advisory only, never silently updated.
    store.set_value_cells(gd, src_var, {"": 81.40})
    store.freeze_version("v2", data)
    rows = store.stale_value_cells(gm)
    assert len(rows) == 1
    assert rows[0]["resolved"] == "v1"
    assert rows[0]["current"] == "v2"
    assert rows[0]["cell"] == str(cell)
    # The snapshot is untouched — corrections propagate only through
    # an explicit re-resolve.
    assert gm.value(cell, PROMO["value"]).toPython() == 81.39
    # Re-resolve against the new version: the flag clears.
    frozen2 = store.dataset.get_context(URIRef(f"{data}/v2"))
    cell_v2 = next(frozen2.objects(src_var, PROMO["valueCell"]))
    store.resolve_value_cell(gm, var, "", frozen2, cell_v2)
    assert gm.value(cell, PROMO["value"]).toPython() == 81.40
    assert str(gm.value(cell, PROMO["resolvedVersion"])) == "v2"
    assert store.stale_value_cells(gm) == []

    # A valueless hole is a curation error, not a snapshot.
    hole = URIRef(f"{data}#hole")
    gd.add((hole, RDF.type, PROMO["ValueCell"]))
    try:
        store.resolve_value_cell(gm, var, "", gd, hole)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass

    # Vocabulary self-declares.
    assert (PROMO["valueReference"], RDF.type, RDF.Property) in gm
    assert (PROMO["resolvedVersion"], RDF.type, RDF.Property) in gm


def test_foreign_sparse_anchor_survives_migrations(tmp_path):
    """R-DATA-24: a closure graph hosts a sparse anchor of a canonical
    variable to attach foreign equation alternatives.  The anchor is a
    reference, not a definition — the load-time migrations must leave
    it untouched: no internalID minted onto it, no rehome into the
    closure namespace, no rewrite of the equation's lhs, no inDomain
    stamp.  Regression for the 2026-12-13 round-trip corruption where
    ``library#V_48`` in closure-cp-constant was re-keyed to a local
    ``V_348`` stub and the alternative's lhs followed it."""
    lib_iri = "https://example.org/library"
    clo_iri = "https://example.org/closure"
    store = RdfStore(tmp_path)
    lib = store.dataset.get_context(URIRef(lib_iri))
    clo = store.dataset.get_context(URIRef(clo_iri))
    canon = URIRef(f"{lib_iri}#V_48")
    eq = URIRef(f"{clo_iri}#E_5")
    coeff = URIRef(f"{clo_iri}#V_7")
    dom = URIRef(f"{lib_iri}#domain_physical")

    # Home record in the library graph — full metadata.
    lib.add((canon, RDF.type, PROMO["Variable"]))
    lib.add((canon, PROMO["internalID"], Literal("V_48")))
    lib.add((canon, PROMO["inDomain"], dom))

    # Sparse anchor in the closure graph: type + hasEquation only.
    clo.add((canon, RDF.type, PROMO["Variable"]))
    clo.add((canon, PROMO["hasEquation"], eq))

    # The foreign alternative equation — closure-native content whose
    # lhs is the canonical variable.
    clo.add((eq, RDF.type, PROMO["Equation"]))
    clo.add((eq, PROMO["internalID"], Literal("E_5")))
    clo.add((eq, PROMO["lhs"], canon))
    clo.add((eq, PROMO["network"], Literal("physical")))
    clo.add((eq, PROMO["inDomain"], dom))

    # Closure-native coefficient, already conforming.
    clo.add((coeff, RDF.type, PROMO["Variable"]))
    clo.add((coeff, PROMO["internalID"], Literal("V_7")))

    store._migrate_variable_iris_keyed()
    store._migrate_domain_membership()

    # The anchor is byte-level untouched: same subject, still sparse.
    assert (canon, RDF.type, PROMO["Variable"]) in clo
    assert (canon, PROMO["hasEquation"], eq) in clo
    assert clo.value(canon, PROMO["internalID"]) is None
    assert clo.value(canon, PROMO["inDomain"]) is None
    # The equation still computes the canonical variable — the lhs
    # was not rewritten to a closure-local copy.
    assert clo.value(eq, PROMO["lhs"]) == canon
    # Nothing was minted or rehomed into the closure namespace: the
    # only closure-local variable is the coefficient.
    closure_vars = {
        str(s) for s in clo.subjects(RDF.type, PROMO["Variable"])
        if str(s).rsplit("#", 1)[0] == clo_iri
    }
    assert closure_vars == {str(coeff)}


def test_keyed_migration_still_rekeys_home_variables(tmp_path):
    """The foreign-anchor guard must not weaken the migration's own
    job: a home-graph variable whose IRI does not key on its
    internalID is still re-keyed, references following."""
    lib_iri = "https://example.org/library"
    store = RdfStore(tmp_path)
    lib = store.dataset.get_context(URIRef(lib_iri))
    legacy = URIRef(f"{lib_iri}#heat_capacity")
    ref_eq = URIRef(f"{lib_iri}#E_1")
    lib.add((legacy, RDF.type, PROMO["Variable"]))
    lib.add((legacy, PROMO["internalID"], Literal("V_3")))
    lib.add((ref_eq, RDF.type, PROMO["Equation"]))
    lib.add((ref_eq, PROMO["lhs"], legacy))

    store._migrate_variable_iris_keyed()

    keyed = URIRef(f"{lib_iri}#V_3")
    assert (keyed, RDF.type, PROMO["Variable"]) in lib
    assert (legacy, None, None) not in lib
    assert lib.value(ref_eq, PROMO["lhs"]) == keyed
