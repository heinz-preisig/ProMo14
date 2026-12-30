"""Ontology seeding — the ``SeedMixin`` half of ``RdfStore``.

Split out of ``core/graph_store.py`` for size: everything here writes
the default ProMo ontology (domain tree, tokens, axes, entity types,
connection rules) plus the migratable seed-floor steps that top up
existing graphs.  Methods use ``self`` like ordinary ``RdfStore``
members — ``RdfStore(SeedMixin, PersistenceMixin)`` composes them
back together.
"""

from __future__ import annotations

import json
from typing import Dict, List, Optional

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS

from .iri import f_factor_iri
from .vocab import (
    CONV_CONSTANT_UNITS, PROMO, QUDT_UNIT_NS,
    SEED_AGGREGATION_STATES, SEED_CONSTANTS,
    SEED_CONTINUITY_REQUIREMENTS, SEED_DERIVATIVE_SEMANTICS,
    SEED_EQUATION_CLASSES, SEED_FLOOR,
    SEED_INTERPOLATION_METHODS, SEED_PROVENANCE_AXES,
    SEED_UNIT_COMPOSITIONS,
)


class SeedMixin:
    """Ontology seeding: the initial two-branch ontology plus the
    migratable seed-floor steps (constants, transport mechanisms, arc
    sub-indices, capabilities, scale regimes)."""
    def seed_default_ontology(self) -> None:
        """Seed the default ProMo14 ontology (two-branch domain tree,
        tokens, classification axes, entity types, connection rules).

        Called when no ``ontology.trig`` exists.
        """
        g = self.ontology_graph
        # Namespace discipline (contract D1): promo# is vocabulary only;
        # instances mint under the owning graph's namespace.
        base = str(self.ONTOLOGY_GRAPH_IRI)

        # --- Domain tree: universe + two branches ---
        # The universe domain is the global scope: tokens and scale
        # dimensions bound to it are inherited by every branch.
        root_iri = self.mint_iri(base, "domain_universe")
        self.add_domain(g, "universe", iri=root_iri)

        phys_iri = self.mint_iri(base, "domain_physical")
        self.add_domain(g, "physical", iri=phys_iri, parent=root_iri,
                        branch="physical")

        info_iri = self.mint_iri(base, "domain_information")
        self.add_domain(g, "information", iri=info_iri, parent=root_iri,
                        branch="information")

        # --- Tokens ---
        # Token kinds (promo:tokenKind):
        #   conserved — accumulate in capacities, transferred by
        #               token-flow arcs, appear in balances (F·fx)
        #   reference — variable access; carried by reference arcs,
        #               reading never depletes, no balance
        physical_tokens = {
            "energy": "Energy",
            "mass": "Mass",
            "momentum": "Momentum",
            "charge": "Charge",
            "entropy": "Entropy",
            "component_mass": "Component Mass",
        }
        for frag, label in physical_tokens.items():
            tok_iri = self.mint_iri(base, f"token_{frag}")
            self.add_token(g, tok_iri, label, kind="conserved")

        # component_mass is a subtoken of mass (mass decomposed by species).
        g.set((self.mint_iri(base, "token_component_mass"), PROMO["parent"],
               self.mint_iri(base, "token_mass")))

        # signal = the reference-kind token: the currency of all
        # reference-carrier arcs (sensor, actuation, access, signal).
        # observation / manipulation are the seeded subtokens — the
        # control-internal taxonomy (controller-state, state-estimate,
        # control-error, …) is deliberately deferred.
        signal_iri = self.mint_iri(base, "token_signal")
        self.add_token(g, signal_iri, "Signal", kind="reference")
        signal_subtokens = {}
        for frag, label in [("observation", "Observation"),
                            ("manipulation", "Manipulation")]:
            sub_iri = self.mint_iri(base, f"token_{frag}")
            self.add_token(g, sub_iri, label, parent=signal_iri,
                           kind="reference")
            signal_subtokens[frag] = sub_iri

        # Bind tokens to domains.  Conserved tokens live on the physical
        # branch; signal lives on the ROOT — any physical node can
        # expose variables (sensor/actuation/access arcs) and the
        # information branch processes them.
        for frag in physical_tokens:
            tok_iri = self.mint_iri(base, f"token_{frag}")
            g.add((phys_iri, PROMO["hasToken"], tok_iri))
        g.add((root_iri, PROMO["hasToken"], signal_iri))

        # --- Classification axes ---
        # Physical branch: two axes, one question each
        # (design discussion 2026-09-24):
        #   determination — is the value fixed or does it vary?
        #     constant|variable (solved-ness itself is structural —
        #     derived = has a defining equation, port = port_variable
        #     flag on the bipartite graph, so neither is an axis term)
        #   function      — what does the variable physically do?
        #     parameter lives here: a parameter is a characteristic
        #     value in a function — part of the function definition,
        #     often embodying a specific assumption — not a
        #     determination mode.  determination=variable +
        #     function=parameter is a rebindable parameter,
        #     constant + parameter a fixed one.
        # Information branch keeps a single "role" axis; differential-state
        # lives there for the control canonical form dx/dt = A.x + B.u —
        # A needs two distinct index objects over the state set (a
        # variable's index structure may not repeat an index).
        def seed_axis(axis_frag, term_prefix, name, domain_iri, terms):
            axis_iri = self.mint_iri(base, f"axis_{axis_frag}")
            self.add_classification_axis(g, axis_iri, domain_iri, name)
            term_iris: Dict[str, URIRef] = {}
            for term, parent_label in terms:
                frag = term.replace("-", "_")
                term_iri = self.mint_iri(base, f"term_{term_prefix}_{frag}")
                parent_iri = (term_iris.get(parent_label)
                              if parent_label else None)
                self.add_axis_term(g, term_iri, axis_iri, term,
                                   parent=parent_iri)
                term_iris[term] = term_iri

        seed_axis("determination_physical", "determination",
                  "determination", phys_iri, [
                      ("constant", None),
                      ("variable", None),
                  ])
        seed_axis("function_physical", "function", "function", phys_iri, [
            ("state", None),
            ("primary-state", "state"),
            ("secondary-state", "state"),
            ("effort", None),
            ("flow", None),
            ("frame", None),
            ("reaction", None),
            ("parameter", None),
        ])
        seed_axis("role_information", "info_role", "role", info_iri, [
            ("state", None),
            ("differential-state", "state"),
            ("input", None),
            ("output", None),
            ("constant", None),
            ("parameter", None),
        ])

        # --- Scale dimensions + values (seed) ---
        # Time scale: 4 levels, each with triple-domain children
        # (constant / dynamic / event-dynamic).
        # Multi-scale stacking: lower level's constant = higher level's
        # event-dynamic.  Entity types reference the fine-grained children.
        # These are seeds — user can rename, restructure, add levels.
        # Time is global (dynamic systems): bound to the root domain so
        # both branches inherit it.  Length stays physical-only.
        time_scale_iri = self.mint_iri(base, "scale_time")
        self.add_scale_dimension(g, time_scale_iri, "time", root_iri,
                                 kind="structural")
        time_val_iris = {}
        time_levels = ["molecular", "nano", "milli", "macro"]
        time_triple = ["constant", "dynamic", "event-dynamic"]
        for level in time_levels:
            level_iri = self.mint_iri(base, f"sval_time_{level}")
            self.add_scale_value(g, level_iri, time_scale_iri, level)
            time_val_iris[f"time_{level}"] = level_iri
            for triple in time_triple:
                tkey = triple.replace("-", "_")
                child_key = f"time_{level}_{tkey}"
                child_iri = self.mint_iri(base, f"sval_{child_key}")
                self.add_scale_value(g, child_iri, time_scale_iri, triple,
                                     parent=level_iri)
                time_val_iris[child_key] = child_iri

        # Length scale: 4 levels, each with spatial sub-values.
        # infinitesimal: point (zero-size), finite (small)
        # microscopic, macroscopic: uniform, distributed
        # infinite: uniform only
        length_scale_iri = self.mint_iri(base, "scale_length")
        self.add_scale_dimension(g, length_scale_iri, "length", phys_iri,
                                 kind="structural")
        length_val_iris = {}
        length_levels = [
            ("infinitesimal", ["point", "finite"]),
            ("microscopic", ["uniform", "distributed"]),
            ("macroscopic", ["uniform", "distributed"]),
            ("infinite", ["uniform"]),
        ]
        for level, sub_labels in length_levels:
            level_iri = self.mint_iri(base, f"sval_length_{level}")
            self.add_scale_value(g, level_iri, length_scale_iri, level)
            length_val_iris[f"length_{level}"] = level_iri
            for sub in sub_labels:
                child_key = f"length_{level}_{sub}"
                child_iri = self.mint_iri(base, f"sval_{child_key}")
                self.add_scale_value(g, child_iri, length_scale_iri, sub,
                                     parent=level_iri)
                length_val_iris[child_key] = child_iri

        # --- Content dimensions ---
        # Phase is a CONTENT dimension (kind="content"): it never
        # composes entity types — it is bound per model-node instance
        # and consumed by the properties domain for constitutive
        # routing.  Pseudo-phases (averaged-mixture models) are just
        # terms whose meaning is defined by the property network
        # implementing them.
        phase_iri = self.mint_iri(base, "scale_phase")
        self.add_scale_dimension(g, phase_iri, "phase", phys_iri,
                                 kind="content")
        phase_vals: Dict[str, URIRef] = {}
        for frag, label, parent_key in [
            ("solid", "solid", None),
            ("fluid", "fluid", None),
            ("fluid_liquid", "liquid", "fluid"),
            ("fluid_gas", "gas", "fluid"),
            ("pseudo", "pseudo", None),
        ]:
            val_iri = self.mint_iri(base, f"sval_phase_{frag}")
            self.add_scale_value(g, val_iri, phase_iri, label,
                                 parent=phase_vals.get(parent_key))
            phase_vals[frag] = val_iri

        # --- Entity types (CWA 17960 seed) ---
        # Entity types are compositions of fine-grained scale values.
        # temporal_type / spatial_type / spatial_size are legacy fields
        # kept for backward compat; the canonical definition is the
        # scale value composition.  Behaviour Linker assigns a specific
        # scale level to a base entity.
        entity_types = [
            ("environment", "constant", "uniform", "infinite", "physical",
             "Constant/uniform/infinite — environment",
             ["time_macro_constant", "length_infinite_uniform"]),
            ("lumped", "dynamic", "uniform", "finite", "physical",
             "Dynamic/uniform/finite — lumped ODE",
             ["time_macro_dynamic", "length_macroscopic_uniform"]),
            ("distributed", "dynamic", "distributed", "finite", "physical",
             "Dynamic/distributed/finite — distributed PDE",
             ["time_macro_dynamic", "length_macroscopic_distributed"]),
            ("point", "event-dynamic", "uniform", "infinitesimal", "physical",
             "Event-dynamic/point/infinitesimal — point (reactions)",
             ["time_molecular_event_dynamic", "length_infinitesimal_point"]),
            ("transport_system", "event-dynamic", "distributed", "finite", "physical",
             "Event-dynamic/distributed/finite — transport system (node, not arc)",
             ["time_molecular_event_dynamic", "length_microscopic_distributed"]),
            # Information entity types carry no scale values: the scale
            # dimensions are bound to the physical domain.  Their
            # classification is the temporal_type triple only.
            ("info_constant", "constant", None, None, "information",
             "Constant information capacity",
             []),
            ("info_dynamic", "dynamic", None, None, "information",
             "Dynamic information capacity",
             []),
            ("info_event", "event-dynamic", None, None, "information",
             "Event-dynamic information capacity (instantaneous I/O)",
             []),
        ]
        all_scale_vals = {**time_val_iris, **length_val_iris}
        for frag, temporal, spatial, size, branch, desc, scale_frags in entity_types:
            et_iri = self.mint_iri(base, f"etype_{frag}")
            self.add_entity_type(g, et_iri, frag.replace("_", " ").title(),
                                 temporal, branch, spatial_type=spatial,
                                 spatial_size=size, description=desc)
            for sf in scale_frags:
                if sf in all_scale_vals:
                    g.add((et_iri, PROMO["hasScaleValue"], all_scale_vals[sf]))

        # --- Connection rules ---
        # Arc semantics live in rule attributes, not in the type name:
        #   direction : unidirectional | bidirectional
        #   carrier   : token-flow | reference
        #   scope     : same | cross | any   (branch constraint:
        #               same = shared ancestor, cross = none)
        # physical-cross was retired (2026-09-15): a token-flow arc with
        # scope=cross can never apply (cross-branch pairs share no
        # tokens); physical-same covers all intra-physical continuity.
        physical_token_iris = [
            self.mint_iri(base, f"token_{f}") for f in physical_tokens
        ]
        rules = [
            ("physical-same", "bidirectional", "token-flow", "same",
             phys_iri, phys_iri, physical_token_iris,
             "Same branch, shared tokens — physical arc (continuity)"),
            ("signal", "unidirectional", "reference", "same",
             info_iri, info_iri, [signal_iri],
             "Signal connection — information arc (unidirectional)"),
        ]
        for rule_type, direction, carrier, scope, src, tgt, shared, desc in rules:
            rule_iri = self.mint_iri(base, f"rule_{rule_type}")
            self.add_connection_rule(g, rule_iri, rule_type,
                                     direction=direction, carrier=carrier,
                                     scope=scope, source_domain=src,
                                     target_domain=tgt, shared_tokens=shared,
                                     description=desc)

        # access: physical→physical reference arcs (service couplings —
        # reactions, properties, geometry reading host state). Domain-
        # constrained to the physical branch, so resolve_connection
        # prefers it over the unconstrained signal rule for those pairs.
        access_iri = self.mint_iri(base, "rule_access")
        self.add_connection_rule(g, access_iri, "access",
                                 direction="unidirectional",
                                 carrier="reference", scope="same",
                                 source_domain=phys_iri,
                                 target_domain=phys_iri,
                                 shared_tokens=[signal_iri],
                                 description="Physical→physical accessibility arc (service coupling)")

        # signal is information-internal; sensor/actuation close the loop
        # across the branch boundary (scope=cross — no shared ancestor).
        # They carry the specialised signal subtokens so token matching
        # can discriminate observation from manipulation.
        for name, src, tgt, shared, desc in [
            ("sensor", phys_iri, info_iri, [signal_subtokens["observation"]],
             "Physical→information accessibility arc (measurement)"),
            ("actuation", info_iri, phys_iri, [signal_subtokens["manipulation"]],
             "Information→physical accessibility arc (control loop closure)"),
        ]:
            self.add_connection_rule(
                g, self.mint_iri(base, f"rule_{name}"), name,
                direction="unidirectional", carrier="reference",
                scope="cross", source_domain=src, target_domain=tgt,
                shared_tokens=shared, description=desc)

        # --- Indices ---
        # species: enumerates chemical components, bound to component mass token.
        # node / arc: index the network graph topology.
        seed_indices = [
            ("idx_species", "species", "S", "physical", "index",
             "token_component_mass"),
            ("idx_node", "node", "N", "physical", "node", None),
            ("idx_arc", "arc", "A", "physical", "arc", None),
        ]
        for frag, label, short, network, iclass, token_frag in seed_indices:
            internal_id = self.next_internal_id("I")
            self.add_index_dict(g, {
                "iri": str(self.mint_iri(base, frag)),
                "label": label,
                "short_name": short,
                "network": network,
                "index_class": iclass,
                "internal_id": internal_id,
                "aliases": {"global_ID": internal_id, "internal_code": short},
                "token": str(self.mint_iri(base, token_frag)) if token_frag else None,
            })

        # --- Seed floor (migratable subset) ---
        # Universal constants (ADR-008), scale regimes, transport
        # mechanisms + arc sub-indices (§16), equation classes, §20
        # capabilities — the same ordered sequence load() and
        # apply-seed-floor run, so a fresh seed and a migrated store
        # carry the same floor.
        self.apply_seed_floor(g, base)

        # --- Artefact-type marker (self-description) ------------------
        g.add((g.identifier, RDF.type, PROMO["Ontology"]))

        # --- Vocabulary declarations (rdfs:Class / rdf:Property) -------
        self.declare_vocabulary(g)

    def apply_seed_floor(self, g: Graph, base: str) -> None:
        """Run the migratable seed sequence against ``g`` and stamp the
        floor revision (``promo:seedFloor``).

        Shared by ``load()`` (core graph, automatic) and
        ``POST /api/ontology/apply-seed-floor`` (draft ontology forks,
        opt-in) so the two can't diverge.  Order matters: scale regimes
        before transport mechanisms (regimes create scale values the
        transport migration binds), capabilities last (they grant onto
        the ``mass_transport`` grouping).  Every step is idempotent by
        deterministic IRI, so re-applying the floor is a no-op plus a
        stamp refresh.
        """
        self._seed_unit_compositions(g, base)
        self._seed_constants(g, base)
        self._seed_exact_constants(g, base)
        self._seed_scale_regimes(g, base)
        self._seed_transport_mechanisms(g, base)
        self._seed_arc_sub_indices(g, base)
        self._seed_incidence_factors(g, base)
        self._seed_equation_classes(g, base)
        self._seed_capabilities(g, base)
        self._seed_rule_mechanism_flags(g, base)
        self._seed_actuation_target(g, base)
        self._seed_coordinate(g, base)
        self._seed_component(g, base)
        self._seed_basis(g, base)
        self._seed_alignment(g, base)
        self._seed_provenance_axes(g, base)
        self._seed_interpolation_methods(g, base)
        self._seed_aggregation_states(g, base)
        self._seed_state_classification_merge(g, base)
        self._seed_continuity_requirements(g, base)
        g.set((g.identifier, PROMO["seedFloor"], Literal(SEED_FLOOR)))

    def _seed_provenance_axes(self, g: Graph, base: str) -> None:
        """R-DATA-6: seed the provenance query axes — sourceType,
        extractionFidelity, fitQuality value instances.

        Idempotent by deterministic IRI.  These are cross-artefact
        query axes: identity must be shared, so new shades enter only
        through ontology edits (here), never ad hoc in data graphs.
        Each axis is a plain class (``provclass_*``) whose instances
        carry labels — RDFS only."""
        for cls_frag, cls_label, instances in SEED_PROVENANCE_AXES:
            cls_iri = self.mint_iri(base, cls_frag)
            if (cls_iri, RDF.type, RDFS.Class) not in g:
                g.add((cls_iri, RDF.type, RDFS.Class))
                g.add((cls_iri, RDFS.label, Literal(cls_label)))
            for frag, label in instances:
                iri = self.mint_iri(base, frag)
                if (iri, RDF.type, cls_iri) in g:
                    continue
                g.add((iri, RDF.type, cls_iri))
                g.add((iri, RDFS.label, Literal(label)))

    def _seed_aggregation_states(self, g: Graph, base: str) -> None:
        """R-DATA-9: seed the aggregation-state taxonomy — gas/liquid/
        solid plus aqueous under liquid, instances of one plain class
        linked into a tree by ``promo:parent``.

        Ruled hierarchical 2026-12-10: the tree serves refinement
        (crystalline/polymorph shades arrive with their consumers)
        and selection, NEVER subsumption in mixture-key joins — the
        key carries the declared node exactly.  Idempotent by
        deterministic IRI; the R-DATA-6 pattern: new states enter
        only through ontology edits here, never ad hoc in species
        graphs.  Parent links are re-asserted unconditionally so a
        deleted link resurrects at the next floor application."""
        cls_iri = self.mint_iri(base, "aggclass_aggregation_state")
        if (cls_iri, RDF.type, RDFS.Class) not in g:
            g.add((cls_iri, RDF.type, RDFS.Class))
            g.add((cls_iri, RDFS.label, Literal("AggregationState")))
        for frag, label, parent_frag in SEED_AGGREGATION_STATES:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, cls_iri) not in g:
                g.add((iri, RDF.type, cls_iri))
                g.add((iri, RDFS.label, Literal(label)))
            if parent_frag is not None:
                g.add((iri, PROMO["parent"],
                       self.mint_iri(base, parent_frag)))

    def _seed_interpolation_methods(self, g: Graph, base: str) -> None:
        """R-DATA-16: seed the interpolation-method taxonomy — the
        derivative-semantics value set plus the method instances,
        each carrying differentiability order + derivative semantics
        from birth.

        Idempotent by deterministic IRI; the R-DATA-6 pattern: new
        methods enter only through ontology edits (here), never ad
        hoc in data graphs, because the method choice is a
        cross-artefact curation axis."""
        sem_cls = self.mint_iri(base, "interpclass_derivative_semantics")
        if (sem_cls, RDF.type, RDFS.Class) not in g:
            g.add((sem_cls, RDF.type, RDFS.Class))
            g.add((sem_cls, RDFS.label, Literal("DerivativeSemantics")))
        for frag, label in SEED_DERIVATIVE_SEMANTICS:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, sem_cls) in g:
                continue
            g.add((iri, RDF.type, sem_cls))
            g.add((iri, RDFS.label, Literal(label)))

        meth_cls = self.mint_iri(base, "interpclass_method")
        if (meth_cls, RDF.type, RDFS.Class) not in g:
            g.add((meth_cls, RDF.type, RDFS.Class))
            g.add((meth_cls, RDFS.label,
                   Literal("InterpolationMethod")))
        for frag, label, order, sem_frag in SEED_INTERPOLATION_METHODS:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, meth_cls) in g:
                continue
            g.add((iri, RDF.type, meth_cls))
            g.add((iri, RDFS.label, Literal(label)))
            g.add((iri, PROMO["differentiabilityOrder"],
                   Literal(order)))
            g.add((iri, PROMO["derivativeSemantics"],
                   self.mint_iri(base, sem_frag)))

    def _seed_continuity_requirements(self, g: Graph, base: str) -> None:
        """R-EQ-18: seed the continuity-requirement value set —
        instances an equation is marked with through
        ``promo:continuityRequirement``.

        Idempotent by deterministic IRI; the R-DATA-6 pattern: new
        requirements enter only through ontology edits (here)."""
        cls_iri = self.mint_iri(base, "contclass_continuity_requirement")
        if (cls_iri, RDF.type, RDFS.Class) not in g:
            g.add((cls_iri, RDF.type, RDFS.Class))
            g.add((cls_iri, RDFS.label,
                   Literal("ContinuityRequirement")))
        for frag, label in SEED_CONTINUITY_REQUIREMENTS:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, cls_iri) in g:
                continue
            g.add((iri, RDF.type, cls_iri))
            g.add((iri, RDFS.label, Literal(label)))

    def _seed_unit_compositions(self, g: Graph, base: str) -> None:
        """R-DATA-26: seed the unit-composition instances — the join
        point between conversion constants (``promo:scaledUnit``) and
        closure artefact input-unit-convention declarations.

        Compound units compose QUDT's own way: factor units with
        exponents, referencing only resolvable QUDT IRIs (no
        ``MOL-PER-CentiM3`` exists — composition is the honest shape,
        ruled 2026-12-29).  Reference and annotation only — nothing
        here performs conversion.  Idempotent by deterministic IRI;
        factor links are re-asserted exactly on re-seed (floor
        semantics — curation never edits these)."""
        cls_iri = self.mint_iri(base, "unitcomp_unit_composition")
        if (cls_iri, RDF.type, RDFS.Class) not in g:
            g.add((cls_iri, RDF.type, RDFS.Class))
            g.add((cls_iri, RDFS.label, Literal("UnitComposition")))
        for frag, label, factors in SEED_UNIT_COMPOSITIONS:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, cls_iri) not in g:
                g.add((iri, RDF.type, cls_iri))
            g.set((iri, RDFS.label, Literal(label)))
            g.remove((iri, PROMO["hasFactorUnit"], None))
            for n, (qudt_frag, exponent) in enumerate(factors, 1):
                firi = self.mint_iri(base, f"{frag}_f{n}")
                g.add((iri, PROMO["hasFactorUnit"], firi))
                g.set((firi, PROMO["factorUnit"],
                       URIRef(QUDT_UNIT_NS + qudt_frag)))
                g.set((firi, PROMO["factorExponent"], Literal(exponent)))

    def _seed_constants(self, g: Graph, base: str) -> None:
        """Add the universal constants (``zero``, ``one``, ``half``).

        Idempotent by deterministic IRI — also called from ``load()`` as
        a migration for stores that predate ADR-008.  Constants carry a
        pre-bound ``promo:value`` (permanent: fixed by mathematics) and a
        latex alias so documents render numerals, not labels.
        """
        for frag, label, value, latex, units, doc in SEED_CONSTANTS:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, PROMO["Variable"]) in g:
                # §26: converge a legacy V_n internalID onto the
                # deterministic frag — ``{graph}#{internal_id}`` then
                # reads the canonical IRI either way.
                if str(g.value(iri, PROMO["internalID"])) != frag:
                    g.set((iri, PROMO["internalID"], Literal(frag)))
                continue
            rec = {
                "iri": str(iri),
                "label": label,
                "network": "root",
                "type": "constant",
                "internal_id": frag,
                "aliases": {"global_ID": frag, "latex": latex},
                "value": value,
                "doc": doc or "Universal constant",
            }
            if units is not None:
                rec["units"] = units
            self.add_variable_dict(g, rec)
        # R-DATA-26: conversion constants carry the scaled-unit
        # composition they convert into — the validation join against
        # closure inputUnitConvention declarations.  Floor re-assert.
        for frag, comp_frag in CONV_CONSTANT_UNITS.items():
            iri = self.mint_iri(base, frag)
            if (iri, None, None) in g:
                g.set((iri, PROMO["scaledUnit"],
                       self.mint_iri(base, comp_frag)))

    def _seed_exact_constants(self, g: Graph, base: str) -> None:
        """R-DATA-10: the SI-2019 exact foundation + exact-derived
        constants.

        Foundation layer (``const_e``/``const_Avo``/``const_Boltz``) —
        exact by BIPM definition, literals citing the defining
        authority.  Derived layer (``const_F``/``const_R``) — value-
        free: the derivation IS the content, an ``initialise``-class
        equation per constant, so the number only ever exists as a
        computed result and the write-path units check is the
        exactness proof.  Minimal foundation set — further base
        constants enter when a derivation needs them.

        Floor semantics: values, units, equations and classifications
        are rewritten exactly on re-seed — definitional content never
        drifts.  Labels carry the legacy curation names
        (``Avo``/``Boltz``/``R``/``const_F``) so expression spelling
        is continuous across the library eviction; internalIDs are the
        deterministic frags.
        """
        domain = self.mint_iri(base, "domain_physical")
        classifications = {}
        for axis, term in (
            ("axis_determination_physical",
             "term_determination_constant"),
            ("axis_function_physical", "term_function_parameter"),
        ):
            term_iri = self.mint_iri(base, term)
            if (term_iri, None, None) in g:
                classifications[str(self.mint_iri(base, axis))] = \
                    str(term_iri)

        si2019 = ("SI-2019 exact defining constant (BIPM, 9th edition "
                  "of the SI) — exact by definition, not measured; "
                  "ontology content per R-DATA-10, never data.")
        foundation = (
            ("const_e", "const_e", "1.602176634e-19",
             [1, 0, 0, 0, 0, 1, 0, 0], "{e}^{0}",
             "elementary charge in C = A·s.  " + si2019),
            ("const_Avo", "Avo", "6.02214076e23",
             [0, 0, -1, 0, 0, 0, 0, 0], "N^A",
             "Avogadro constant in 1/mol.  " + si2019),
            ("const_Boltz", "Boltz", "1.380649e-23",
             [-2, 2, 0, 1, -1, 0, 0, 0], "k_B",
             "Boltzmann constant in J/K.  " + si2019),
        )
        frags = {}
        for frag, label, value, units, latex, doc in foundation:
            iri = self.mint_iri(base, frag)
            frags[frag] = iri
            self.add_variable_dict(g, {
                "iri": str(iri),
                "label": label,
                "network": "physical",
                "domain_iri": str(domain),
                "internal_id": frag,
                "units": units,
                "port_variable": False,
                "classifications": classifications,
                "aliases": {"latex": latex, "global_ID": str(iri)},
                "value": value,
                "doc": doc,
            })
            # Floor enforcement: the definitional content is exact.
            g.set((iri, PROMO["value"], Literal(value)))
            g.set((iri, PROMO["unitVector"],
                   Literal(json.dumps(units))))

        derived_doc = ("exact-derived constant — the derivation is "
                       "the content (R-DATA-10): no stored value, an "
                       "initialise-class equation computes it once "
                       "from the SI-2019 foundation.  The write-path "
                       "units check is the exactness proof.")
        iclass = str(self.mint_iri(base, "eqclass_initialise"))
        derived = (
            # The rhs is spelled in the canonical steady-state form —
            # variable labels, exactly as ``_migrate_canonical_rhs``
            # re-renders it — so the load migration is a no-op and the
            # floor is idempotent.  No equation internalID either:
            # numeric E_N ids are dataset-wide documentation numbers
            # minted once by ``_migrate_equation_ids``; the floor must
            # never fight that migration.
            ("const_F", "const_F", [1, 0, -1, 0, 0, 1, 0, 0], "F",
             "( Avo * const_e )",
             ["const_Avo", "const_e"],
             "Faraday constant F = N_A·e in C/mol.  " + derived_doc),
            ("const_R", "R", [-2, 2, -1, 1, -1, 0, 0, 0], "R",
             "( Avo * Boltz )",
             ["const_Avo", "const_Boltz"],
             "gas constant R = N_A·k_B in J/(mol·K).  " + derived_doc),
        )
        for frag, label, units, latex, rhs, inputs, doc in derived:
            iri = self.mint_iri(base, frag)
            frags[frag] = iri
            eq_iri = self.mint_iri(base, f"eq_{frag}")
            # Sorted like ``_migrate_canonical_rhs``'s rewrite — same
            # convergence argument as the rhs spelling.
            incidence = sorted(str(frags[i]) for i in inputs)
            self.add_variable_dict(g, {
                "iri": str(iri),
                "label": label,
                "network": "physical",
                "domain_iri": str(domain),
                "internal_id": frag,
                "units": units,
                "port_variable": False,
                "classifications": classifications,
                "aliases": {"latex": latex, "global_ID": str(iri)},
                "doc": doc,
                "equations": {"eq": {
                    "iri": str(eq_iri),
                    "rhs": rhs,
                    "equation_class": iclass,
                    "incidence_list": incidence,
                    "network": "physical",
                    "doc": doc,
                }},
            })
            # No value ever — eviction of a hand-typed one is the
            # floor doing its job.
            g.remove((iri, PROMO["value"], None))
            g.set((iri, PROMO["unitVector"],
                   Literal(json.dumps(units))))
            # Floor enforcement of the derivation itself.
            g.set((eq_iri, PROMO["rhs"], Literal(rhs)))
            g.set((eq_iri, PROMO["equationClass"], URIRef(iclass)))
            g.set((eq_iri, PROMO["incidenceList"],
                   Literal(json.dumps(incidence))))

    def _seed_equation_classes(self, g: Graph, base: str) -> None:
        """Add the top-level equation-class hierarchy.

        Idempotent by deterministic IRI — applied via ``load()`` so
        stores predating a class pick it up on reload.  ``initialise``
        (added 2026-09-28) marks t=0-only equations that compute or pin
        initial conditions; the implicit-IC case is solved as a root
        problem at instantiation.
        """
        for ec in SEED_EQUATION_CLASSES:
            iri = self.mint_iri(base, f"eqclass_{ec}")
            if (iri, RDF.type, PROMO["EquationClass"]) in g:
                continue
            self.add_equation_class(g, iri, ec)

    def _seed_transport_mechanisms(self, g: Graph, base: str) -> None:
        """Add transport mechanism entity subtypes, grouped by token.

        Idempotent by deterministic IRI — also called from ``load()`` as
        a migration for stores that predate §16.  Mechanisms are
        per-token: mass transports by diffusion and convection, energy
        by heat (conduction), radiation and work (mechanical/volume).
        The token-level grouping types give the balance equations their
        incidence partition; the leaves give the constitutive-law
        partition.  Arcs derive membership from the transport node they
        touch.
        """
        root = self.mint_iri(base, "etype_transport_system")
        if (root, RDF.type, PROMO["EntityType"]) not in g:
            return
        # Continuum regime bindings — transport is continuum-domain;
        # the molecular time level would misclassify it as particulate.
        scales = [
            self.mint_iri(base, "sval_time_macro_event_dynamic"),
            self.mint_iri(base, "sval_length_microscopic_distributed"),
        ]
        # (frag, label, parent_frag, bind_scales, token_frag,
        #  drive_frag) — parents first.  The groupings bear promo:token
        # = the family they move (mechanism_token() walks leaves up to
        # it); leaves inherit via promo:parent, so their token stays
        # unset.  Leaves bear promo:drives = the token the driving
        # effort carries (§32 stage-2 coupling signature; "carries" is
        # the inherited promo:token — effort token ≠ carried token:
        # convection is momentum-driven but moves mass).
        tree = [
            ("mass_transport", "Mass Transport", "transport_system", False,
             "mass", None),
            ("energy_transport", "Energy Transport", "transport_system", False,
             "energy", None),
            ("diffusion_transport", "Diffusion Transport", "mass_transport", True,
             None, "component_mass"),
            ("convection_transport", "Convection Transport", "mass_transport", True,
             None, "momentum"),
            ("heat_transport", "Heat Transport", "energy_transport", True,
             None, "energy"),
            ("radiation_transport", "Radiation Transport", "energy_transport", True,
             None, "energy"),
            ("work_transport", "Work Transport", "energy_transport", True,
             None, "momentum"),
            # §56 charge transport RETIRED (2026-12-05 purge): the
            # naked-charge conduction frame is non-conforming — charge
            # is species-carried everywhere and crosses interfaces only
            # embedded in reaction stoichiometry (entity-foundation
            # draft).  Whatever the charge-token ruling needs gets
            # authored deliberately; the seed must not plant the
            # superseded frame, or every load resurrects the purge.
        ]
        for (frag, label, parent_frag, bind_scales, token_frag,
             drive_frag) in tree:
            iri = self.mint_iri(base, f"etype_{frag}")
            parent_iri = self.mint_iri(base, f"etype_{parent_frag}")
            token_iri = (self.mint_iri(base, f"token_{token_frag}")
                         if token_frag else None)
            drive_iri = (self.mint_iri(base, f"token_{drive_frag}")
                         if drive_frag else None)
            if (iri, RDF.type, PROMO["EntityType"]) in g:
                # Migration: reparent seeds that predate the token
                # grouping (they sit directly under transport_system).
                # A parent set to anything else is a deliberate user
                # edit — leave it alone.
                cur = g.value(iri, PROMO["parent"])
                if cur is None or cur == root:
                    g.set((iri, PROMO["parent"], parent_iri))
                if token_iri is not None:
                    g.set((iri, PROMO["token"], token_iri))
                if drive_iri is not None:
                    # Additive: preserves user-declared extra drives
                    # (coupled transports) while resurrecting the
                    # seeded floor value.
                    g.add((iri, PROMO["drives"], drive_iri))
                if bind_scales:
                    # Regime migration: drop the molecular time binding
                    # (predates the regime layer) and ensure the
                    # continuum bindings landed — older stores may
                    # lack the length value at original seed time.
                    g.remove((iri, PROMO["hasScaleValue"], self.mint_iri(
                        base, "sval_time_molecular_event_dynamic")))
                    for sv in scales:
                        if (sv, None, None) in g:
                            g.add((iri, PROMO["hasScaleValue"], sv))
                continue
            self.add_entity_type(
                g, iri, label,
                "event-dynamic", "physical",
                spatial_type="distributed", spatial_size="finite",
                description=f"Transport system — {label.lower()} mechanism",
                scale_values=[sv for sv in scales
                              if bind_scales and (sv, None, None) in g],
                parent=parent_iri,
                token=token_iri,
                drives=[drive_iri] if drive_iri is not None else None,
            )

    def _seed_arc_sub_indices(self, g: Graph, base: str) -> None:
        """Add arc sub-indices partitioned by token and mechanism.

        Idempotent by deterministic IRI — migration for stores that
        predate §16.  Each sub-index selects a single mechanism leaf
        entity type.  Instantiation resolves membership, the checker
        sees plain distinct indices.  Short names use
        underscore — ``^`` is the power operator.
        """
        arc_iri = self.mint_iri(base, "idx_arc")
        if (arc_iri, RDF.type, PROMO["Index"]) not in g:
            return
        # §32 follow-up (2026-11-25): the token-level union indices
        # A_mass/A_energy were removed — nothing consumed them, every
        # balance contracts per-mechanism legs, and a union-typed flow
        # var cannot be paired to a mechanism.  Only mechanism-level
        # sub-indices are seeded.
        for frag, label, short, sel_frag in [
            ("idx_arc_diffusion", "diffusion arc", "A_diff",
             "etype_diffusion_transport"),
            ("idx_arc_convection", "convection arc", "A_conv",
             "etype_convection_transport"),
            ("idx_arc_heat", "heat arc", "A_heat",
             "etype_heat_transport"),
            ("idx_arc_radiation", "radiation arc", "A_rad",
             "etype_radiation_transport"),
            ("idx_arc_work", "work arc", "A_work",
             "etype_work_transport"),
            # idx_arc_charge/A_el retired with the conduction frame
            # (2026-12-05 purge) — see the entity-type seed above.
        ]:
            iri = self.mint_iri(base, frag)
            if (iri, RDF.type, PROMO["Index"]) in g:
                continue
            internal_id = self.next_internal_id("I")
            self.add_index_dict(g, {
                "iri": str(iri),
                "label": label,
                "short_name": short,
                "network": "physical",
                "index_class": "arc",
                "internal_id": internal_id,
                "aliases": {"global_ID": internal_id, "internal_code": short},
                "sub_index_of": str(arc_iri),
                "selector": str(self.mint_iri(base, sel_frag)),
            })

    def _seed_incidence_factors(self, g: Graph, base: str) -> None:
        """Materialise one incidence-factor variable per arc sub-index.

        §25: ``F_<mech>`` is the equation layer's symbolic handle on a
        mechanism's slice of the node–arc incidence — fixed
        ``[A_k, N]`` shape, determination ``constant`` + function
        ``parameter``, dimensionless.  Incidence matrices are
        structural operators, not physical quantities — they carry
        **no** token (§4 neutrality ruling, 2026-11-05).
        The record is a pure function of the sub-index, so it is
        derived here rather than authored: every artefact that uses
        this ontology sees literally the same ``F_*`` objects.

        Idempotent — ``add_variable_dict``'s replace semantics fill
        missing triples and correct stale single-valued ones (the
        port-variable-era ``F_conv`` is normalised in place), while
        the exact-set pass below drops extra ``indexStructure``
        members and strips any token declarations (the
        pre-neutrality records are cleaned on next load).
        """
        arc_iri = self.mint_iri(base, "idx_arc")
        node_iri = self.mint_iri(base, "idx_node")
        if (arc_iri, RDF.type, PROMO["Index"]) not in g or \
                (node_iri, RDF.type, PROMO["Index"]) not in g:
            return
        domain = self.mint_iri(base, "domain_physical")

        for sub in sorted(g.subjects(PROMO["subIndexOf"], arc_iri)):
            if g.value(sub, PROMO["selector"]) is None:
                # §41: the coordinate index is sub-indexed for
                # arc-likeness, not a mechanism partition — no
                # incidence factor for it.
                continue
            short = str(g.value(sub, PROMO["shortName"]) or "")
            if short.startswith("A_"):
                mech = short[2:]
            else:
                frag = str(sub).rsplit("#", 1)[-1]
                mech = (frag.removeprefix("idx_arc_")
                        if frag != str(arc_iri).rsplit("#", 1)[-1] else "")
            if not mech:
                continue
            # §26: instance IRIs live under the owning artefact's
            # namespace — the factor is seeded under ``{graph}#``.
            iri = f_factor_iri(base, mech)
            # Rehome the port-variable-era ``promo:F_<mech>`` spelling
            # in place — its record (and internalID) is the one being
            # normalised, not replaced.
            legacy = URIRef(f"promo:F_{mech}")
            if (legacy, None, None) in g:
                for _s, p, o in list(g.triples((legacy, None, None))):
                    g.add((iri, p, o))
                    g.remove((_s, p, o))

            # Classifications only if the seeded terms are present.
            classifications = {}
            for axis, term in (
                ("axis_determination_physical",
                 "term_determination_constant"),
                ("axis_function_physical", "term_function_parameter"),
            ):
                term_iri = self.mint_iri(base, term)
                if (term_iri, None, None) in g:
                    classifications[str(self.mint_iri(base, axis))] = \
                        str(term_iri)

            existed = (iri, RDF.type, PROMO["Variable"]) in g
            label = str(g.value(sub, RDFS.label) or f"{mech} arc")
            self.add_variable_dict(g, {
                "iri": str(iri),
                "label": f"F_{mech}",
                "network": "physical",
                "domain_iri": str(domain),
                # §26: deterministic ID — ``{graph}#{internal_id}``
                # reproduces the canonical ``#F_<mech>`` IRI.
                "internal_id": f"F_{mech}",
                "units": [0, 0, 0, 0, 0, 0, 0, 0],
                "index_structures": [str(sub), str(node_iri)],
                "port_variable": False,
                "classifications": classifications,
                "aliases": {"latex": "F", "global_ID": str(iri)},
                "doc": f"incidence matrix for the {label}",
            })
            # Exact-set enforcement on the multi-valued shape triples,
            # and token neutrality: strip any token declarations
            # (migrates pre-§4 records on load).
            keep_idx = {sub, node_iri}
            for o in set(g.objects(iri, PROMO["indexStructure"])) - keep_idx:
                g.remove((iri, PROMO["indexStructure"], o))
            for o in set(g.objects(iri, PROMO["carriesToken"])):
                g.remove((iri, PROMO["carriesToken"], o))
            for _, _, o in g.triples((iri, PROMO["tokenVector"], None)):
                g.remove((iri, PROMO["tokenVector"], o))

    def _seed_coordinate(self, g: Graph, base: str) -> None:
        """§41 reference coordinate ``X`` and direction factor
        ``sigma``.

        ``idx_x`` enumerates an entity's *contact* arcs — the
        reference coordinate a flow system reads its efforts along.
        ``indexClass`` is ``coordinate`` (the distinguishing
        ``source`` at instantiation); ``subIndexOf`` the base arc
        index makes it arc-*like* so element resolution, bound
        ordering and gathers reuse the arc machinery.  It carries
        **no** ``selector`` — its elements are per-scope contacts,
        not a fixed model-wide membership, so it never enters the
        resolved sub-index set.

        ``sigma`` is the direction vector on ``X``: constant +
        parameter, dimensionless, token-neutral like the incidence
        factors — per-contact orientation signs emitted per entity
        scope at instantiation.
        """
        arc_iri = self.mint_iri(base, "idx_arc")
        if (arc_iri, RDF.type, PROMO["Index"]) not in g:
            return
        x_iri = self.mint_iri(base, "idx_x")
        if (x_iri, RDF.type, PROMO["Index"]) not in g:
            internal_id = self.next_internal_id("I")
            self.add_index_dict(g, {
                "iri": str(x_iri),
                "label": "reference coordinate",
                "short_name": "X",
                "network": "physical",
                "index_class": "coordinate",
                "internal_id": internal_id,
                "aliases": {"global_ID": internal_id,
                            "internal_code": "X"},
                "sub_index_of": str(arc_iri),
                "doc": "§41 reference coordinate — an entity's "
                       "contact arcs in canonical order (the "
                       "through-direction a flow system reads "
                       "efforts along).",
            })

        sigma_iri = self.mint_iri(base, "sigma")
        domain = self.mint_iri(base, "domain_physical")
        classifications = {}
        for axis, term in (
            ("axis_determination_physical",
             "term_determination_constant"),
            ("axis_function_physical", "term_function_parameter"),
        ):
            term_iri = self.mint_iri(base, term)
            if (term_iri, None, None) in g:
                classifications[str(self.mint_iri(base, axis))] = \
                    str(term_iri)
        self.add_variable_dict(g, {
            "iri": str(sigma_iri),
            "label": "sigma",
            "network": "physical",
            "domain_iri": str(domain),
            # §26: deterministic ID — ``{graph}#sigma``.
            "internal_id": "sigma",
            "units": [0, 0, 0, 0, 0, 0, 0, 0],
            "index_structures": [str(x_iri)],
            "port_variable": False,
            "classifications": classifications,
            "aliases": {"latex": "\\sigma", "global_ID": str(sigma_iri)},
            "doc": "§41 — the direction vector on the reference "
                   "coordinate X: one signed entry per contact of "
                   "the entity the law belongs to.  "
                   "Use it wherever a transfer law must know which "
                   "way is 'along' the coordinate — the "
                   "driving-force drop across a transport is "
                   "reduceSum(σ · effort, X), e.g. "
                   "fmc = k·A·reduceSum(σ·p_mech, X).  Each entry "
                   "converts a contact's effort into a "
                   "coordinate-directed contribution, so the sum "
                   "IS the through-drop (p_in − p_out for a "
                   "2-port).  "
                   "σ's values are computed at instantiation from "
                   "the model's arc orientations: +1 where the "
                   "contact's reference direction enters this "
                   "entity, −1 where it leaves — the entity's own "
                   "row of the incidence matrix F, taken in "
                   "contact order.  A 2-port on a through-path "
                   "therefore carries σ = [+1, −1]; an n-port "
                   "carries one sign per contact.  Flipping an "
                   "arc's reference direction flips its σ entry — "
                   "σ is derived, never user-set.  "
                   "Like the incidence factors F_k, σ is a "
                   "structural operator: dimensionless, "
                   "token-neutral, constant+parameter.",
        })
        # Exact-set enforcement + token neutrality (F_k precedent):
        # stale index members and any token declarations are
        # normalised on load.
        for o in set(g.objects(sigma_iri, PROMO["indexStructure"])) \
                - {x_iri}:
            g.remove((sigma_iri, PROMO["indexStructure"], o))
        for o in set(g.objects(sigma_iri, PROMO["carriesToken"])):
            g.remove((sigma_iri, PROMO["carriesToken"], o))
        for _, _, o in g.triples((sigma_iri, PROMO["tokenVector"],
                                  None)):
            g.remove((sigma_iri, PROMO["tokenVector"], o))

    def _seed_component(self, g: Graph, base: str) -> None:
        """§41 component index ``C`` — the spatial basis ``{x,y,z}``.

        ``idx_component`` is a *fixed* index: its element set is
        declared literally via ``promo:elements`` and instantiation
        binds the declared names directly — no topology resolution,
        no ``selector``, no ``subIndexOf``.  ``indexClass``
        ``component`` survives as the ``index_source`` alias so
        instantiation can distinguish it from topological indices;
        the checker sees a plain index.

        Idempotent floor: the element set is fixed by the scheme —
        re-seeding rewrites it exactly (``sigma``/``F_k`` precedent),
        so user edits to the element list do not drift.
        """
        iri = self.mint_iri(base, "idx_component")
        if (iri, RDF.type, PROMO["Index"]) not in g:
            internal_id = self.next_internal_id("I")
            self.add_index_dict(g, {
                "iri": str(iri),
                "label": "component",
                "short_name": "C",
                "network": "physical",
                "index_class": "component",
                "internal_id": internal_id,
                "aliases": {"global_ID": internal_id,
                            "internal_code": "C"},
                "elements": ["x", "y", "z"],
                "doc": "§41 component index — the spatial basis "
                       "{x,y,z} for intrinsically vector variables "
                       "(v[C], r[C], momentum P[C]).  Elements are "
                       "literal, declared on the record "
                       "(promo:elements), not derived from model "
                       "topology.",
            })
        g.set((iri, PROMO["elements"],
               Literal(json.dumps(["x", "y", "z"]))))

    def _seed_basis(self, g: Graph, base: str) -> None:
        """§41 Cartesian basis vectors ``e_x``, ``e_y``, ``e_z`` on
        ``C``.

        Each ``e_i`` is the component selector for the ``C`` fold:
        ``v_i ≡ reduceSum(e_i * v, C)`` extracts component ``i`` of
        a ``C``-indexed variable — the ``sigma``/``F_k``
        scheme-object pattern, no new syntax.  Injection runs the
        other way (``e_x*vx + e_y*vy + e_z*vz``) and cross-component
        products are ``reduceSum(e_x*r,C) * reduceSum(e_z*r,C)``.

        constant+parameter, dimensionless, token-neutral — the
        bound-kind leaf of the §4 ruling gives verified-empty for
        free.  Values are literals fixed by definition — the first
        seeded value cells: ``promo:coordinate`` keys name
        ``idx_component``'s literal elements (``x``/``y``/``z``), not
        element IRIs, so cells carry no ``atIndexElement`` links.
        The tables resolve through the artefact's resolution scope
        at instantiation (``_binding_cells`` scope walk) and are
        rewritten exactly on re-seed — floor semantics like the
        element set itself.
        """
        c_iri = self.mint_iri(base, "idx_component")
        if (c_iri, RDF.type, PROMO["Index"]) not in g:
            return
        domain = self.mint_iri(base, "domain_physical")
        classifications = {}
        for axis, term in (
            ("axis_determination_physical",
             "term_determination_constant"),
            ("axis_function_physical", "term_function_parameter"),
        ):
            term_iri = self.mint_iri(base, term)
            if (term_iri, None, None) in g:
                classifications[str(self.mint_iri(base, axis))] = \
                    str(term_iri)
        for el in ("x", "y", "z"):
            iri = self.mint_iri(base, f"e_{el}")
            self.add_variable_dict(g, {
                "iri": str(iri),
                "label": f"e_{el}",
                "network": "physical",
                "domain_iri": str(domain),
                # §26: deterministic ID — ``{graph}#e_x``.
                "internal_id": f"e_{el}",
                "units": [0, 0, 0, 0, 0, 0, 0, 0],
                "index_structures": [str(c_iri)],
                "port_variable": False,
                "classifications": classifications,
                "aliases": {"latex": f"e_{el}",
                            "global_ID": str(iri)},
                "doc": "§41 Cartesian basis vector on C — the "
                       "component selector: reduceSum(e_i * v, C) "
                       "extracts component i of a C-indexed "
                       "variable; e_i's own values are 1 at its "
                       "element, 0 elsewhere (seeded literal "
                       "cells).  Rebuild a vector from scalars "
                       "with e_x*vx + e_y*vy + e_z*vz; "
                       "cross-component products contract each "
                       "factor against its own e_i.  "
                       "constant+parameter, dimensionless, "
                       "token-neutral like sigma and the F_k "
                       "factors.",
            })
            # Exact-set enforcement + token neutrality (F_k/sigma
            # precedent): index membership and declarations are
            # normalised on load; the cell table is scheme-fixed.
            for o in set(g.objects(iri, PROMO["indexStructure"])) \
                    - {c_iri}:
                g.remove((iri, PROMO["indexStructure"], o))
            for o in set(g.objects(iri, PROMO["carriesToken"])):
                g.remove((iri, PROMO["carriesToken"], o))
            for _, _, o in g.triples((iri, PROMO["tokenVector"],
                                      None)):
                g.remove((iri, PROMO["tokenVector"], o))
            self.set_value_cells(g, iri, {
                ax: (1 if ax == el else 0) for ax in ("x", "y", "z")})

    def _seed_alignment(self, g: Graph, base: str) -> None:
        """§41 X↔C seam — ``e_align`` [X,C]: the per-contact component
        unit vector.

        A transport instance declares which ``C`` element its ``X``
        aligns to via ``promo:alignedComponent`` on the ``ModelNode``
        (literal element name — direction cosines deferrable to a
        richer value).  ``e_align`` binds that declaration per
        contact: ``fP[C] := reduceSum(e_align * (sigma * p_mech), X)``
        lands the pressure-drop force on the right momentum
        component.  Per-contact rows because bindings are per
        entity-type while alignment is per-node.

        constant+parameter, dimensionless, token-neutral — the
        sigma/``e_i`` scheme-object pattern.  Index membership and
        token declarations are normalised on load (exact-set floor)."""
        x_iri = self.mint_iri(base, "idx_x")
        c_iri = self.mint_iri(base, "idx_component")
        for iri in (x_iri, c_iri):
            if (iri, RDF.type, PROMO["Index"]) not in g:
                return
        domain = self.mint_iri(base, "domain_physical")
        classifications = {}
        for axis, term in (
            ("axis_determination_physical",
             "term_determination_constant"),
            ("axis_function_physical", "term_function_parameter"),
        ):
            term_iri = self.mint_iri(base, term)
            if (term_iri, None, None) in g:
                classifications[str(self.mint_iri(base, axis))] = \
                    str(term_iri)
        iri = self.mint_iri(base, "e_align")
        self.add_variable_dict(g, {
            "iri": str(iri),
            "label": "e_align",
            "network": "physical",
            "domain_iri": str(domain),
            # §26: deterministic ID — ``{graph}#e_align``.
            "internal_id": "e_align",
            "units": [0, 0, 0, 0, 0, 0, 0, 0],
            "index_structures": [str(x_iri), str(c_iri)],
            "port_variable": False,
            "classifications": classifications,
            "aliases": {"latex": "e_a", "global_ID": str(iri)},
            "doc": "§41 X↔C alignment vector [X,C] — per contact, "
                   "the unit component of the entity's declared "
                   "promo:alignedComponent; binds instantiation-"
                   "derived like sigma (values filled by plan.py "
                   "from the node's literal, no seeded table).  "
                   "reduceSum(e_align * (sigma * p_mech), X) lands "
                   "a transport's scalar X force on a C component "
                   "of momentum.  constant+parameter, "
                   "dimensionless, token-neutral.",
        })
        for o in set(g.objects(iri, PROMO["indexStructure"])) \
                - {x_iri, c_iri}:
            g.remove((iri, PROMO["indexStructure"], o))
        for o in set(g.objects(iri, PROMO["carriesToken"])):
            g.remove((iri, PROMO["carriesToken"], o))
        for _, _, o in g.triples((iri, PROMO["tokenVector"],
                                  None)):
            g.remove((iri, PROMO["tokenVector"], o))

    def _seed_capabilities(self, g: Graph, base: str) -> None:
        """Seed entity-type capabilities (§20): which types may inject
        species, host reactions, or carry species.

        Idempotent — guarded by the ``cap_species_source`` resource, and
        called from ``load()`` as a migration for stores that predate
        §20.  A capability is a ``promo:Capability`` resource the entity
        type references via ``promo:capability``; subtypes inherit it
        through ``promo:parent`` ancestry (the modeller checks the
        ancestor chain).  ``species_transport`` sits on the
        ``mass_transport`` grouping so diffusion/convection inherit it
        while energy transport does not.  §41 adds
        ``component_alignment`` on ``transport_system``: which types
        may declare ``promo:alignedComponent`` — every transport has
        an ``X`` to place.

        Additive-idempotent: each capability is created only when
        absent and grants are re-asserted unconditionally, so a floor
        bump lands new capabilities on stores that predate them.
        """
        caps = {
            "species_source":
                "Species Source — may inject a species allocation",
            "reaction_host":
                "Reaction Host — may host reactions",
            "species_transport":
                "Species Transport — carries species (permeability)",
            "component_alignment":
                "Component Alignment — may declare the C element its "
                "X aligns to (§41 X↔C placement)",
        }
        cap_iris = {}
        for frag, desc in caps.items():
            iri = self.mint_iri(base, f"cap_{frag}")
            cap_iris[frag] = iri
            if (iri, RDF.type, PROMO["Capability"]) not in g:
                g.add((iri, RDF.type, PROMO["Capability"]))
                g.add((iri, RDFS.label,
                       Literal(frag.replace("_", " "))))
                g.add((iri, PROMO["doc"], Literal(desc)))
        # entity-type frag → capability frags it grants
        grants = {
            "environment": ["species_source"],
            "lumped": ["reaction_host"],
            "distributed": ["reaction_host"],
            "point": ["reaction_host"],
            "mass_transport": ["species_transport"],
            "transport_system": ["component_alignment"],
        }
        for et_frag, cap_frags in grants.items():
            et = self.mint_iri(base, f"etype_{et_frag}")
            if (et, RDF.type, PROMO["EntityType"]) not in g:
                continue
            for cf in cap_frags:
                g.add((et, PROMO["capability"], cap_iris[cf]))

    def _seed_rule_mechanism_flags(self, g: Graph, base: str) -> None:
        """Flag ``physical-same`` as ``promo:requiresMechanism`` (§14
        mediated flow — token flows between capacities need a transport
        mechanism at one endpoint; capacity↔capacity is unphysical).

        Idempotent via ``set()`` — also called from ``load()`` as a
        migration for stores that predate the flag.
        """
        rule = self.mint_iri(base, "rule_physical-same")
        if (rule, RDF.type, PROMO["ConnectionRule"]) not in g:
            return
        g.set((rule, PROMO["requiresMechanism"], Literal(True)))

    def _seed_actuation_target(self, g: Graph, base: str) -> None:
        rule = self.mint_iri(base, "rule_actuation")
        target = self.mint_iri(base, "etype_transport_system")
        if ((rule, RDF.type, PROMO["ConnectionRule"]) in g
                and (target, RDF.type, PROMO["EntityType"]) in g
                and g.value(rule, PROMO["targetEntityType"]) is None):
            g.add((rule, PROMO["targetEntityType"], target))

    def _seed_scale_regimes(self, g: Graph, base: str) -> None:
        """Group scale levels under regime values (particulate|continuum).

        Idempotent — also called from ``load()`` as a migration for
        stores that predate the regime layer.  Regime is a scale
        distinction: particulate = discrete matter (molecular level),
        continuum = continuum assumption (all other levels).  Entity
        types keep binding leaf values; regime is derived by walking
        ``promo:parent`` ancestry — no separate classification that
        could contradict the scale binding.
        """
        length_iri = self.mint_iri(base, "scale_length")
        if (length_iri, RDF.type, PROMO["ScaleDimension"]) not in g:
            return
        time_iri = self.mint_iri(base, "scale_time")

        # Regime grouping values — new top level of each structural tree.
        regimes = {}
        for dim_iri, frag, label in [
            (length_iri, "length_particulate", "particulate"),
            (length_iri, "length_continuum", "continuum"),
            (time_iri, "time_particulate", "particulate"),
            (time_iri, "time_continuum", "continuum"),
        ]:
            if (dim_iri, RDF.type, PROMO["ScaleDimension"]) not in g:
                continue
            iri = self.mint_iri(base, f"sval_{frag}")
            if (iri, RDF.type, PROMO["ScaleValue"]) not in g:
                self.add_scale_value(g, iri, dim_iri, label)
            regimes[frag] = iri

        # Level specs: (level frag, regime frag, [children]).  The
        # particulate length level (molecular) is new — a particle is
        # point/finite, mirroring infinitesimal's spatial children.
        specs = [
            (length_iri, [
                ("length_molecular", "length_particulate",
                 ["point", "finite"]),
                ("length_infinitesimal", "length_continuum",
                 ["point", "finite"]),
                ("length_microscopic", "length_continuum",
                 ["uniform", "distributed"]),
                ("length_macroscopic", "length_continuum",
                 ["uniform", "distributed"]),
                ("length_infinite", "length_continuum", ["uniform"]),
            ]),
            (time_iri, [
                ("time_molecular", "time_particulate",
                 ["constant", "dynamic", "event-dynamic"]),
                ("time_nano", "time_continuum",
                 ["constant", "dynamic", "event-dynamic"]),
                ("time_milli", "time_continuum",
                 ["constant", "dynamic", "event-dynamic"]),
                ("time_macro", "time_continuum",
                 ["constant", "dynamic", "event-dynamic"]),
            ]),
        ]
        for dim_iri, levels in specs:
            if (dim_iri, RDF.type, PROMO["ScaleDimension"]) not in g:
                continue
            for level_frag, regime_frag, children in levels:
                regime_iri = regimes.get(regime_frag)
                if regime_iri is None:
                    continue
                level_iri = self.mint_iri(base, f"sval_{level_frag}")
                if (level_iri, RDF.type, PROMO["ScaleValue"]) not in g:
                    # Missing level (older store) — create under regime.
                    self.add_scale_value(
                        g, level_iri, dim_iri,
                        level_frag.split("_", 1)[1], parent=regime_iri)
                elif g.value(level_iri, PROMO["parent"]) is None:
                    # Existing top level — group it under its regime.
                    # A user-set parent is a deliberate edit: untouched.
                    g.set((level_iri, PROMO["parent"], regime_iri))
                # Ensure children exist — older stores may lack them.
                for sub in children:
                    child_iri = self.mint_iri(
                        base,
                        f"sval_{level_frag}_{sub.replace('-', '_')}")
                    if (child_iri, RDF.type, PROMO["ScaleValue"]) not in g:
                        self.add_scale_value(g, child_iri, dim_iri, sub,
                                             parent=level_iri)

        # Regime migration: nothing seeded is particulate — drop the
        # molecular time binding from continuum entity types (it
        # predates the regime layer and would misclassify them).
        # Mechanism leaves are handled in _seed_transport_mechanisms.
        molecular_time = self.mint_iri(
            base, "sval_time_molecular_event_dynamic")
        for frag in ("etype_point", "etype_transport_system"):
            g.remove((self.mint_iri(base, frag),
                      PROMO["hasScaleValue"], molecular_time))

    def _seed_state_classification_merge(self, g: Graph, base: str) -> None:
        """§24/R-ONT-7 (ruled 2026-12-14, evening revision): the
        primary/secondary dynamic-role pair lives as children of
        ``function:state`` — never on a separate axis.

        The morning's orthogonal-axis ruling did not survive contact
        with the structural facts: fundamental/derived is *computed*
        (graph leaves / equation presence), never authored, so there
        is no second authored distinction for the role pair to be
        orthogonal to.  States never combine with the sibling
        function terms either — the exclusivity objection is empty —
        and the merged tree gives is-a-state inheritance for free:
        a variable classified ``primary-state`` is discoverable as a
        state transitively, where the split axis needed a second
        redundant pick.  This migration therefore

        - seeds ``term_function_primary_state`` as a child of
          ``term_function_state`` on the function axis
          (``term_function_secondary_state`` already is one — the
          legacy term IS the merged term, so existing picks carry
          over untouched);
        - retires ``term_function_fundamental_state`` — fundamental
          is structural, an authored term can only contradict the
          graph;
        - retires the morning's ``state-role`` axis and its two
          terms wholesale.

        Data-graph ``axisValue`` picks pointing at the retired IRIs
        are rewritten onto the merged terms by the load-time
        ``_migrate_state_classification_picks`` migration.  Removal
        is naturally idempotent."""
        phys_iri = self.mint_iri(base, "domain_physical")
        if (phys_iri, RDF.type, PROMO["Domain"]) not in g:
            return
        fun_axis = self.mint_iri(base, "axis_function_physical")
        state_term = self.mint_iri(base, "term_function_state")
        primary = self.mint_iri(base, "term_function_primary_state")
        if (primary, RDF.type, PROMO["AxisTerm"]) not in g:
            self.add_axis_term(g, primary, fun_axis, "primary-state",
                               parent=state_term)
        for frag in ("term_function_fundamental_state",
                     "term_staterole_primary_state",
                     "term_staterole_secondary_state",
                     "axis_staterole_physical"):
            iri = self.mint_iri(base, frag)
            g.remove((iri, None, None))
            g.remove((None, None, iri))

