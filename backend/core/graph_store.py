"""Shared RDF graph store for the ProMo suite.

``RdfStore`` wraps an ``rdflib.Dataset`` and provides the low-level storage
that the ontology editor, equation editor, and modeller share.  It is
intentionally thin: it loads/saves named graphs from ``PROMO_DATA_DIR`` and
offers a few helpers for minting IRIs.

The store uses the ProMo vocabulary (``https://w3id.org/promo#``).  When no
``ontology.trig`` exists, a default two-branch ontology is seeded.

Split for size (2026-09-25): vocabulary constants live in
``core/vocab.py`` (re-exported here), TriG persistence in
``core/persistence.py`` (``PersistenceMixin``) and ontology seeding in
``core/seed.py`` (``SeedMixin``).  The public surface is unchanged —
``from backend.core.graph_store import PROMO, get_store`` keeps
working.
"""

from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from rdflib import Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS

from .config import get_data_dir
from .iri import canonical_graph_iri, equation_iri, vocab_iri
from .persistence import PersistenceMixin
from .seed import SeedMixin
from backend.equation.errors import VarError

from .vocab import (
    ARTEFACT_TYPES,
    PROMO,
    PROMOLG,
    QUDT,
    SEED_CONSTANTS,
    SEED_FLOOR,
    VOCAB_DOCS,
    XSD,
    _EQUATION_ID_RE,
    _as_literal,
)

# Module-level singleton so that all backend modules see the same store
# within one process.  The store is loaded on first access.
_STORE: Optional["RdfStore"] = None


def get_store() -> "RdfStore":
    """Return the shared ``RdfStore`` for this process."""
    global _STORE
    if _STORE is None:
        _STORE = RdfStore()
        _STORE.load()
    return _STORE


class RdfStore(PersistenceMixin, SeedMixin):
    """In-memory RDF store backed by an ``rdflib.Dataset``.

    The store is the single source of truth for ontology data in ProMo14.
    It is loaded from ``PROMO_DATA_DIR`` on construction and can be saved back
    as a TriG file.  Named graphs are used to separate the ontology vocabulary
    from var/expr graphs and version snapshots.
    """

    # Default named graph for the editable ontology vocabulary.
    ONTOLOGY_GRAPH_IRI = URIRef("https://w3id.org/promo/ontology")

    def __init__(self, data_dir: Optional[Union[str, Path]] = None):
        if data_dir is None:
            self.data_dir = get_data_dir()
        else:
            self.data_dir = Path(data_dir)
        self.dataset = Dataset()
        self._id_counters: Dict[str, int] = {}
        # Persistence state: True when in-memory triples diverge from the
        # last saved TriG file.  Set by the mutation middleware in main.py
        # (and directly by store-level writes); cleared by save().
        self.dirty: bool = False
        self.last_saved: Optional[datetime.datetime] = None
        # Store construction time — resets on every uvicorn reload, so it
        # marks the moment un-saved in-memory work was last discarded.
        self.built_at: datetime.datetime = datetime.datetime.now(
            datetime.timezone.utc)

        # Bind common prefixes so serialised TriG is readable.
        self.dataset.bind("promo", PROMO)
        self.dataset.bind("promolg", PROMOLG)
        self.dataset.bind("qudt", QUDT)
        self.dataset.bind("rdf", RDF)
        self.dataset.bind("rdfs", RDFS)
        self.dataset.bind("xsd", XSD)

    # ------------------------------------------------------------------
    # Named graph helpers
    # ------------------------------------------------------------------

    @property
    def ontology_graph(self) -> Graph:
        """Return the default editable ontology named graph."""
        return self.dataset.graph(self.ONTOLOGY_GRAPH_IRI)

    # ------------------------------------------------------------------
    # Ancestor chains and effective tokens (shared read helpers)
    # ------------------------------------------------------------------

    def ancestor_chain(self, graph: Graph, iri: URIRef) -> List[URIRef]:
        """Return ``[iri, parent, grandparent, ...]`` walking ``promo:parent``.

        Terminates on a missing parent or a cycle (silently truncated).
        """
        chain: List[URIRef] = []
        seen: set = set()
        current = iri
        while current is not None and current not in seen:
            seen.add(current)
            chain.append(current)
            current = graph.value(current, PROMO["parent"])
        return chain

    def effective_tokens(self, graph: Graph, domain_iri: URIRef) -> List[URIRef]:
        """Tokens active in a domain: own ``hasToken`` plus all ancestors'.

        Order preserved, deduplicated (own tokens first, then inherited
        nearest-ancestor-first).
        """
        tokens: List[URIRef] = []
        for d in self.ancestor_chain(graph, domain_iri):
            for t in graph.objects(d, PROMO["hasToken"]):
                if t not in tokens:
                    tokens.append(t)
        return tokens

    def tokens_comparable(self, graph: Graph, a: URIRef, b: URIRef) -> bool:
        """True iff ``a`` and ``b`` lie on the same root-to-leaf token path.

        Comparability = one is ancestor-or-self of the other (contract:
        binding a parent activates its refinements; a subtoken alone
        activates only that refinement).
        """
        return (a == b
                or a in self.ancestor_chain(graph, b)
                or b in self.ancestor_chain(graph, a))

    def declare_vocabulary(self, graph: Graph) -> int:
        """Declare every ``promo#`` term used in ``graph``.

        Predicates become ``rdf:Property``, ``rdf:type`` objects become
        ``rdfs:Class`` — RDF/RDFS level only, no OWL.  Self-maintaining:
        the vocabulary is whatever the data uses.  Returns the number of
        declarations added (idempotent).
        """
        added = 0
        for p in list(graph.predicates()):
            if (str(p).startswith(str(PROMO))
                    and (p, RDF.type, RDF.Property) not in graph):
                graph.add((p, RDF.type, RDF.Property))
                added += 1
        for c in list(graph.objects(None, RDF.type)):
            if (isinstance(c, URIRef) and str(c).startswith(str(PROMO))
                    and (c, RDF.type, RDFS.Class) not in graph):
                graph.add((c, RDF.type, RDFS.Class))
                added += 1
        # usesOntology / generatedFrom are declared unconditionally:
        # they are consumed by artefact graphs (var/expr, models,
        # assignments, generated code) pointing at a frozen version, so
        # they never appear inside the ontology itself.  The artefact
        # type classes are declared likewise — they mark graph IRIs,
        # which live outside the ontology's own instance data.
        unconditional_props = (
            PROMO["usesOntology"], PROMO["usesLibrary"],
            PROMO["usesAssignment"], PROMO["usesSpecies"],
            PROMO["usesDataSource"], PROMO["usesClosure"],
            PROMO["usesData"],
            PROMO["provenance"], PROMO["inSource"],
            PROMO["locator"], PROMO["sourceCitation"],
            PROMO["sourceDOI"], PROMO["sourceType"],
            PROMO["sourceLicense"], PROMO["retrievalDate"],
            PROMO["extractionFidelity"], PROMO["fitQuality"],
            PROMO["generatedFrom"],
            PROMO["versionOf"], PROMO["versionInfo"],
            PROMO["publishedOn"], PROMO["seedFloor"],
            PROMO["valueCell"], PROMO["atIndexElement"],
            PROMO["coordinate"], PROMO["valueFill"],
            PROMO["fillPattern"],
            PROMO["valueReference"], PROMO["resolvedVersion"],
            PROMO["hasSubPlan"], PROMO["occurrencePath"],
            PROMO["instantiates"], PROMO["overrides"],
            PROMO["usesValues"],
            PROMO["tableSurface"], PROMO["tableAxes"],
            PROMO["tableValues"], PROMO["interpolationMethod"],
            PROMO["differentiabilityOrder"],
            PROMO["derivativeSemantics"],
            PROMO["casNumber"], PROMO["inChI"],
            PROMO["aggregationState"], PROMO["subjectKey"],
            PROMO["unitVector"], PROMO["feedsVariable"])
        for term in unconditional_props:
            if (term, RDF.type, RDF.Property) not in graph:
                graph.add((term, RDF.type, RDF.Property))
                added += 1
        unconditional_classes = (
            [PROMO["Version"], PROMO["ValueCell"],
             PROMO["ValueFill"], PROMO["SourceLocation"],
             PROMO["TableSurface"], PROMO["DataQuantity"]]
            + [PROMO[t] for t in ARTEFACT_TYPES])
        for term in unconditional_classes:
            if (term, RDF.type, RDFS.Class) not in graph:
                graph.add((term, RDF.type, RDFS.Class))
                added += 1
        # Self-maintaining both ways — the vocabulary is whatever the
        # data uses: a declaration for a term never used in this graph
        # (and not in the unconditional cross-graph set) is stale
        # noise that would otherwise self-perpetuate through every
        # load/save round trip.  Its convention doc goes with it.
        for term in list(graph.subjects(RDF.type, RDF.Property)):
            if (isinstance(term, URIRef)
                    and str(term).startswith(str(PROMO))
                    and term not in unconditional_props
                    and (None, term, None) not in graph):
                graph.remove((term, RDF.type, RDF.Property))
                graph.remove((term, PROMO["doc"], None))
        for term in list(graph.subjects(RDF.type, RDFS.Class)):
            if (isinstance(term, URIRef)
                    and str(term).startswith(str(PROMO))
                    and term not in unconditional_classes
                    and (None, RDF.type, term) not in graph):
                graph.remove((term, RDF.type, RDFS.Class))
                graph.remove((term, PROMO["doc"], None))
        # Convention docs on declared terms (docs/value-cells.md) —
        # ``set`` keeps re-declaration idempotent.
        for name, doc in VOCAB_DOCS.items():
            term = PROMO[name]
            if ((term, RDF.type, RDF.Property) in graph
                    or (term, RDF.type, RDFS.Class) in graph):
                graph.set((term, PROMO["doc"], Literal(doc)))
        return added

    def freeze_version(
        self,
        version: str,
        graph_iri: Optional[Union[str, URIRef]] = None,
    ) -> URIRef:
        """Freeze a named graph as an immutable version.

        Copies every triple of the source graph (default: the working
        ontology) into a new named graph ``{source}/{version}`` and
        stamps version metadata on the version IRI.  Applies to any
        artefact graph — the var/expr library is a vocabulary artefact
        under the same ADR-006 discipline as the ontology.  Raises
        ``ValueError`` if the source is empty or the version graph
        already exists — published versions are immutable.
        Returns the version graph IRI.
        """
        source = (URIRef(graph_iri) if graph_iri is not None
                  else URIRef(self.ONTOLOGY_GRAPH_IRI))
        src_graph = self.dataset.graph(source)
        if not len(src_graph):
            raise ValueError(f"nothing to freeze: {source} is empty")
        version_iri = URIRef(f"{source}/{version}")
        vg = self.dataset.graph(version_iri)
        if len(vg):
            raise ValueError(f"version already published: {version_iri}")
        for triple in src_graph:
            vg.add(triple)
        vg.add((version_iri, RDF.type, PROMO["Version"]))
        # The version graph carries the source's artefact-type marker(s)
        # on its own IRI so the catalogue can classify frozen graphs.
        for t in src_graph.objects(source, RDF.type):
            if isinstance(t, URIRef) and str(t).startswith(str(PROMO)):
                vg.add((version_iri, RDF.type, t))
        vg.add((version_iri, PROMO["versionOf"], source))
        vg.add((version_iri, PROMO["versionInfo"], Literal(version)))
        vg.add((version_iri, PROMO["publishedOn"], Literal(
            datetime.date.today().isoformat(), datatype=XSD.date)))
        # The frozen artefact is self-describing.
        self.declare_vocabulary(vg)
        return version_iri

    def graph(self, iri: Union[str, URIRef]) -> Graph:
        """Return or create a named graph."""
        if isinstance(iri, str):
            iri = URIRef(iri)
        return self.dataset.graph(iri)

    def create_artefact_graph(
        self,
        iri: Union[str, URIRef],
        artefact_type: str,
        label: Optional[str] = None,
        uses: Optional[List[Union[str, URIRef]]] = None,
        uses_library: Optional[List[Union[str, URIRef]]] = None,
        uses_assignment: Optional[List[Union[str, URIRef]]] = None,
        uses_species: Optional[List[Union[str, URIRef]]] = None,
        uses_data_source: Optional[List[Union[str, URIRef]]] = None,
        uses_closure: Optional[List[Union[str, URIRef]]] = None,
        uses_data: Optional[List[Union[str, URIRef]]] = None,
    ) -> URIRef:
        """Create an empty artefact graph with type marker and pins.

        ``artefact_type`` is one of ``ARTEFACT_TYPES`` (case-insensitive).
        ``uses`` stamps ``promo:usesOntology`` pins — the ontology set the
        artefact is checked against (R2).  ``uses_library`` stamps
        ``promo:usesLibrary`` pins — the library artefacts the artefact
        depends on.  ``uses_assignment`` stamps ``promo:usesAssignment``
        pins — the assignment artefacts the artefact depends on.
        ``uses_species`` stamps ``promo:usesSpecies`` pins — the §20 reaction
        scheme the artefact draws its species vocabulary from.
        ``uses_data_source`` stamps ``promo:usesDataSource`` pins — the
        external data sources the artefact's provenance links reference
        (R-DATA-5).  ``uses_closure`` stamps ``promo:usesClosure`` pins —
        the closure lines the artefact draws empirical closure content
        from (R-DATA-17); unlike data sources this IS a resolution pin.
        ``uses_data`` stamps ``promo:usesData`` pins — the data
        artefacts the artefact's value references resolve into
        (R-DATA-11); like data sources this is NOT a resolution pin.
        Raises ``ValueError`` if the graph already exists
        or the type is unknown.
        """
        canonical_type = {t.lower(): t for t in ARTEFACT_TYPES}.get(
            artefact_type.lower())
        if canonical_type is None:
            raise ValueError(
                f"unknown artefact type: {artefact_type} "
                f"(expected one of {ARTEFACT_TYPES})")
        # Canonical form at the write boundary: graph_param/
        # editable_param strip trailing slashes on every other path,
        # so a stored ``…/x/`` would be unreachable as ``…/x``.
        iri = URIRef(canonical_graph_iri(iri))
        g = self.dataset.graph(iri)
        if len(g):
            raise ValueError(f"graph already exists: {iri}")
        g.add((iri, RDF.type, PROMO[canonical_type]))
        if label:
            g.add((iri, RDFS.label, Literal(label)))
        for pin in uses or []:
            g.add((iri, PROMO["usesOntology"],
                   URIRef(canonical_graph_iri(pin))))
        for pin in uses_library or []:
            g.add((iri, PROMO["usesLibrary"],
                   URIRef(canonical_graph_iri(pin))))
        for pin in uses_assignment or []:
            g.add((iri, PROMO["usesAssignment"],
                   URIRef(canonical_graph_iri(pin))))
        for pin in uses_species or []:
            g.add((iri, PROMO["usesSpecies"],
                   URIRef(canonical_graph_iri(pin))))
        for pin in uses_data_source or []:
            g.add((iri, PROMO["usesDataSource"],
                   URIRef(canonical_graph_iri(pin))))
        for pin in uses_closure or []:
            g.add((iri, PROMO["usesClosure"],
                   URIRef(canonical_graph_iri(pin))))
        for pin in uses_data or []:
            g.add((iri, PROMO["usesData"],
                   URIRef(canonical_graph_iri(pin))))
        self.declare_vocabulary(g)
        return iri

    def fork_graph(
        self,
        source_iri: Union[str, URIRef],
        new_iri: Union[str, URIRef],
        label: Optional[str] = None,
    ) -> URIRef:
        """Fork a graph into a new artefact line.

        Copies every triple, re-homing instance IRIs minted under the
        source graph's namespace (``{source}#…``) to the new graph's
        namespace (``{new}#…``) — required by D1: shared IRIs would merge
        under union semantics.  The source's self-description triples
        (artefact type, version stamps, pins) are not copied; the fork is
        stamped fresh with the source's artefact type, its pins, a
        ``promo:versionOf`` provenance link, and an optional label.
        Raises ``ValueError`` if the source is empty or the target
        exists.
        """
        source = URIRef(canonical_graph_iri(source_iri))
        new = URIRef(canonical_graph_iri(new_iri))
        src = self.dataset.graph(source)
        if not len(src):
            raise ValueError(f"nothing to fork: {source} is empty")
        dst = self.dataset.graph(new)
        if len(dst):
            raise ValueError(f"graph already exists: {new}")

        old_ns = f"{source}#"
        new_ns = f"{new}#"

        def rehome(term):
            if not isinstance(term, URIRef):
                return term
            if term == source:
                return new
            if str(term).startswith(old_ns):
                return URIRef(new_ns + str(term)[len(old_ns):])
            return term

        for s, p, o in src:
            if s == source:
                continue  # source self-description: re-stamped below
            dst.add((rehome(s), p, rehome(o)))

        # Fresh self-description: artefact type(s) minus Version, pins,
        # provenance, label.
        for t in src.objects(source, RDF.type):
            if (isinstance(t, URIRef) and str(t).startswith(str(PROMO))
                    and t != PROMO["Version"]):
                dst.add((new, RDF.type, t))
        for predicate in ("usesOntology", "usesLibrary", "usesAssignment",
                          "usesSpecies", "usesDataSource", "usesClosure",
                          "usesData"):
            for pin in src.objects(source, PROMO[predicate]):
                dst.add((new, PROMO[predicate], pin))
        # The seed-floor stamp is content-accurate on a fork: the copy
        # carries the same floor content as its source (re-homed), so
        # it inherits the source's staleness state — a fork of a stale
        # ontology stays stale, a fork of a current one stays current.
        floor = src.value(source, PROMO["seedFloor"])
        if floor is not None:
            dst.add((new, PROMO["seedFloor"], floor))
        dst.add((new, PROMO["versionOf"], source))
        if label:
            dst.add((new, RDFS.label, Literal(label)))
        self.declare_vocabulary(dst)
        return new

    def resolution_scope(
        self, graph_iri: Union[str, URIRef]
    ) -> List[URIRef]:
        """An artefact's resolution context: itself plus the transitive
        ``promo:usesOntology`` and ``promo:usesLibrary`` closure (R2/R4).
        Cycle-safe; order is the artefact first, then pins breadth-first."""
        start = URIRef(str(graph_iri))
        scope: List[URIRef] = []
        seen: set = set()
        stack = [start]
        while stack:
            iri = stack.pop()
            if iri in seen:
                continue
            seen.add(iri)
            scope.append(iri)
            g = self.dataset.graph(iri)
            # usesClosure IS a resolution pin (R-DATA-17): closure lines
            # carry var/expr content equations reference.  usesSpecies/
            # usesDataSource/usesAssignment stay out — resource pins.
            for predicate in (PROMO["usesOntology"], PROMO["usesLibrary"],
                              PROMO["usesClosure"]):
                for pin in g.objects(iri, predicate):
                    if isinstance(pin, URIRef):
                        stack.append(pin)
        return scope

    # ------------------------------------------------------------------
    # Frozen-graph guard (R5: published versions are read-only)
    # ------------------------------------------------------------------

    @staticmethod
    def is_frozen(graph: Graph) -> bool:
        """True iff ``graph`` is a published version (immutable)."""
        return (graph.identifier, RDF.type, PROMO["Version"]) in graph

    def assert_editable(self, graph: Graph) -> None:
        """Raise ``ValueError`` if ``graph`` is a frozen version.

        Enforcement point for R5 — call before any mutation once graph
        selection (``?graph=``) lets requests reach arbitrary graphs.
        """
        if self.is_frozen(graph):
            raise ValueError(
                f"frozen graph is read-only: {graph.identifier}")

    # ------------------------------------------------------------------
    # IRI minting
    # ------------------------------------------------------------------

    def mint_iri(self, base: Union[str, URIRef], fragment: str) -> URIRef:
        """``{base}#{fragment}`` — delegates to ``iri.vocab_iri``, the
        single definition site for all §26 instance-IRI shapes."""
        return vocab_iri(base, fragment)

    def _high_water(self) -> dict:
        """The persisted id high-water marks — ``{"V": 139, ...}``.

        Lives on the ontology graph identifier subject as one JSON
        literal.  Monotonicity must survive deletion + restart: the
        dataset scan alone re-opens a deleted top id's number, and an
        equation number once printed in a document must never land on
        a different equation (ruled 2026-12-24).
        """
        raw = self.ontology_graph.value(
            self.ONTOLOGY_GRAPH_IRI, PROMO["idHighWater"])
        if raw is None:
            return {}
        try:
            return {k: int(v) for k, v in json.loads(str(raw)).items()}
        except (ValueError, TypeError, AttributeError):
            return {}

    def _raise_high_water(self, prefix: str, n: int) -> None:
        """Persist ``n`` as the high-water floor for ``prefix`` — a
        no-op when the stored floor already covers it.  Internal
        bookkeeping: writes through even a frozen ontology graph."""
        marks = self._high_water()
        if marks.get(prefix, 0) >= n:
            return
        marks[prefix] = n
        self.ontology_graph.set((
            self.ONTOLOGY_GRAPH_IRI, PROMO["idHighWater"],
            Literal(json.dumps(marks, sort_keys=True))))

    def next_internal_id(self, prefix: str) -> str:
        """Return the next internal ID for a prefix, e.g. ``V_1``.

        Counters start at the highest existing ID + 1 for the prefix,
        floored at the persisted high-water mark so a deleted top id's
        number is never re-minted after a restart (ruled 2026-12-24).
        """
        if prefix not in self._id_counters:
            self._id_counters[prefix] = 0
        floor = self._high_water().get(prefix, 0)
        if self._id_counters[prefix] < floor:
            self._id_counters[prefix] = floor

        # Look for existing IDs across the WHOLE dataset, not just the
        # ontology graph: internal IDs double as IRI fragments
        # ({graph}#V_n) and expression surface symbols, so an ID that
        # exists in the library/model graph must never be re-minted —
        # the fresh subject would silently overwrite a live variable
        # record under replace-semantics (§18 only catches it when the
        # victim is already referenced by equations).
        for graph in self.dataset.graphs():
            for s, o in graph.subject_objects(PROMO["internalID"]):
                if isinstance(o, Literal):
                    value = str(o)
                    if value.startswith(prefix):
                        try:
                            num = int(value[len(prefix) :].lstrip("_"))
                            self._id_counters[prefix] = max(
                                self._id_counters[prefix], num
                            )
                        except ValueError:
                            pass

        self._id_counters[prefix] += 1
        self._raise_high_water(prefix, self._id_counters[prefix])
        # Old IDs were like "V_1", "I_3".  Keep that shape.
        return f"{prefix}_{self._id_counters[prefix]}"

    # ------------------------------------------------------------------
    # Add / update resources (dictionary-friendly)
    # ------------------------------------------------------------------

    def _set_literal(self, graph: Graph, subject: URIRef, predicate, value) -> None:
        if value is None:
            return
        graph.set((subject, predicate, _as_literal(value)))

    def _add_aliases(self, graph: Graph, subject: URIRef, aliases: dict) -> None:
        for key, value in aliases.items():
            if not value:
                continue
            pred = PROMO[key] if key in ("internal_code", "latex", "matlab") else PROMO["alias"]
            if pred == PROMO["alias"]:
                # Store arbitrary aliases as a single JSON literal for now.
                graph.set((subject, PROMO["aliases"], _as_literal(aliases)))
                break
            graph.set((subject, pred, _as_literal(value)))

    def add_network(
        self,
        graph: Graph,
        name: str,
        iri: Optional[URIRef] = None,
        parent: Optional[Union[str, URIRef]] = None,
        children: Optional[List[str]] = None,
    ) -> URIRef:
        """Add a network/domain to the ontology graph."""
        if iri is None:
            iri = self.mint_iri(graph.identifier, f"network_{name}")
        graph.add((iri, RDF.type, PROMO["Network"]))
        graph.set((iri, PROMO["name"], _as_literal(name)))
        if parent is not None:
            if isinstance(parent, str):
                parent = self.mint_iri(graph.identifier, f"network_{parent}")
            graph.set((iri, PROMO["parent"], parent))
        if children:
            for child in children:
                child_iri = self.mint_iri(graph.identifier, f"network_{child}")
                graph.add((iri, PROMO["child"], child_iri))
                # Also make sure the child resource exists.
                self.add_network(graph, child, iri=child_iri)
        return iri

    def add_domain(
        self,
        graph: Graph,
        name: str,
        iri: Optional[URIRef] = None,
        parent: Optional[Union[str, URIRef]] = None,
        branch: Optional[str] = None,
        tokens: Optional[List[Union[str, URIRef]]] = None,
    ) -> URIRef:
        """Add a domain to the ontology graph with branch and token bindings."""
        if iri is None:
            iri = self.mint_iri(graph.identifier, f"domain_{name}")
        graph.add((iri, RDF.type, PROMO["Domain"]))
        graph.set((iri, PROMO["name"], _as_literal(name)))
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        if branch is not None:
            graph.set((iri, PROMO["branch"], _as_literal(branch)))
        if tokens is not None:
            graph.remove((iri, PROMO["hasToken"], None))
            for token in tokens:
                if isinstance(token, str):
                    token = URIRef(token)
                graph.add((iri, PROMO["hasToken"], token))
        return iri

    def add_variable_dict(self, graph: Graph, var: dict) -> URIRef:
        """Add a variable record to the graph using the ProMo14 schema.

        ``classifications`` (map of axis IRI → axis term IRI) is stored
        as ``promo:axisValue`` triples — §24: the single classification
        truth; the flat ``type`` kind is derived, never stored.
        """
        iri = URIRef(var["iri"])
        graph.add((iri, RDF.type, PROMO["Variable"]))
        self._set_literal(graph, iri, RDFS.label, var.get("label"))
        self._set_literal(graph, iri, PROMO["internalID"], var.get("internal_id"))
        self._set_literal(graph, iri, PROMO["network"], var.get("network"))
        if var.get("domain_iri"):
            graph.set((iri, PROMO["inDomain"], URIRef(var["domain_iri"])))
        self._set_literal(graph, iri, PROMO["doc"], var.get("doc"))
        self._set_literal(
            graph, iri, PROMO["portVariable"], var.get("port_variable", False)
        )
        self._set_literal(
            graph, iri, PROMO["imported"], var.get("imported", False)
        )
        self._set_literal(
            graph, iri, PROMO["frozen"], var.get("frozen", False)
        )

        # Pre-bound value slot (universal constants; ADR-008).
        self._set_literal(graph, iri, PROMO["value"], var.get("value"))

        # New multi-axis classifications (map of axis IRI → axis term IRI).
        classifications = var.get("classifications")
        if classifications:
            for axis_iri, term_iri in classifications.items():
                graph.add((iri, PROMO["axisValue"], URIRef(term_iri)))

        # Units as an 8-element vector literal.
        units = var.get("units")
        if units:
            graph.set((iri, PROMO["unitVector"], _as_literal(units)))

        index_structures = var.get("index_structures", [])
        if len(index_structures) != len(set(index_structures)):
            raise ValueError("index structure must not repeat an index")
        for idx_iri in index_structures:
            graph.add((iri, PROMO["indexStructure"], URIRef(idx_iri)))

        for token in var.get("tokens", []):
            graph.add((iri, PROMO["carriesToken"], URIRef(token)))

        # Algebraic token signature (§24): JSON sparse exponent map.
        # ``{}`` is meaningful — a verified-empty signature (token-
        # neutral by declaration) vs absent = untracked.
        tv = var.get("token_vector")
        if tv is not None:
            graph.set((iri, PROMO["tokenVector"], _as_literal(tv)))

        # Aliases use replace semantics: the direct predicates are cleared
        # first so an alias removed by the caller does not linger.
        if var.get("aliases") is not None:
            for key in ("internal_code", "latex", "matlab"):
                graph.remove((iri, PROMO[key], None))
            self._add_aliases(graph, iri, var["aliases"])

        # Nested equations (dict of E_N -> equation record)
        equations = var.get("equations")
        if equations:
            for eq_id, eq in equations.items():
                eq_iri = eq.get("iri") or str(equation_iri(graph.identifier, eq_id))
                self.add_equation(graph, URIRef(eq_iri), iri, eq)

        return iri

    def add_index_dict(self, graph: Graph, idx: dict) -> URIRef:
        """Add an index record to the graph using the ProMo14 schema."""
        iri = URIRef(idx["iri"])
        graph.add((iri, RDF.type, PROMO["Index"]))
        self._set_literal(graph, iri, RDFS.label, idx.get("label"))
        self._set_literal(graph, iri, PROMO["internalID"], idx.get("internal_id"))
        self._set_literal(graph, iri, PROMO["shortName"], idx.get("short_name"))
        self._set_literal(graph, iri, PROMO["network"], idx.get("network"))
        if idx.get("domain_iri"):
            graph.set((iri, PROMO["inDomain"], URIRef(idx["domain_iri"])))
        self._set_literal(graph, iri, PROMO["indexClass"], idx.get("index_class"))
        self._set_literal(graph, iri, PROMO["doc"], idx.get("doc"))

        if idx.get("token"):
            graph.set((iri, PROMO["token"], URIRef(idx["token"])))

        # Sub-index partitioning (§16): promo:subIndexOf points at the
        # base index, promo:selector at the entity type/classification
        # term defining membership.  Instantiation resolves the element
        # set; the checker treats a sub-index as a plain distinct index.
        if idx.get("sub_index_of"):
            graph.set((iri, PROMO["subIndexOf"], URIRef(idx["sub_index_of"])))
        if idx.get("selector"):
            graph.set((iri, PROMO["selector"], URIRef(idx["selector"])))

        # ``promo:elements`` — JSON list of literal element names for
        # fixed indices (component axis ``{x,y,z}``); topological
        # indices leave it unset and derive elements per model.
        if idx.get("elements"):
            graph.set((iri, PROMO["elements"],
                       Literal(json.dumps(idx["elements"]))))

        if idx.get("aliases"):
            self._add_aliases(graph, iri, idx["aliases"])

        return iri

    # ------------------------------------------------------------------
    # Value cells — the (reaction, species)-keyed value channel (§20 ν)
    # ------------------------------------------------------------------

    @staticmethod
    def _coord_key(elements: List[str]) -> str:
        """Serialise one cell coordinate: element IRIs in index order,
        ``|``-joined (IRIs never contain ``|``)."""
        return "|".join(elements)

    def set_value_cells(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
        cells: Dict[str, Any],
    ) -> None:
        """Replace a variable's value-cell table in ``graph``.

        Convention: docs/value-cells.md.  ``cells`` maps a coordinate
        key — ``|``-joined index-element IRIs in the variable's
        ``indexStructure`` order — to a scalar value.  Each entry
        becomes a ``promo:ValueCell`` resource under the artefact's IRI
        space: the variable links to it via ``promo:valueCell``; the
        cell carries ``promo:value``, ``promo:coordinate`` (the ordered
        element list as a JSON literal — the authoritative axis order)
        and one ``promo:atIndexElement`` per element for graph
        navigation.  A key containing a ``*`` segment is a fill rule
        instead (``promo:ValueFill`` + ``promo:fillPattern`` —
        docs/value-fill.md).  Existing cells and fills of the variable
        are wiped first (replace semantics, like ``add_variable_dict``
        aliases).

        R-DATA-11 provenance survives the wipe selectively: cell IRIs
        are deterministic (``sha1(variable|key)``), so a rewrite of an
        unchanged value lands on the same cell — its
        ``valueReference``/``resolvedVersion`` stamps are restored,
        since the snapshot still reflects the source.  A rewritten
        cell whose value CHANGED keeps no stamps: hand-curation breaks
        provenance deliberately, and erasing it wholesale on an
        innocent save would silently destroy the resolution record.
        """
        var = URIRef(str(variable))
        # Capture provenance before the wipe — keyed by cell IRI
        # (deterministic), so the rewrite can match value-unchanged
        # cells to their resolution record.
        prior: Dict[str, tuple] = {}
        for old_cell in list(graph.objects(var, PROMO["valueCell"])):
            old_ref = graph.value(old_cell, PROMO["valueReference"])
            if old_ref is not None:
                prior[str(old_cell)] = (
                    graph.value(old_cell, PROMO["value"]),
                    old_ref,
                    graph.value(old_cell, PROMO["resolvedVersion"]))
        for obj, link in ((PROMO["ValueCell"], PROMO["valueCell"]),
                          (PROMO["ValueFill"], PROMO["valueFill"])):
            for cell in list(graph.objects(var, link)):
                graph.remove((cell, None, None))
            graph.remove((var, link, None))
        for key, value in cells.items():
            elements = [e for e in str(key).split("|") if e]
            digest = hashlib.sha1(
                f"{var}|{key}".encode()).hexdigest()[:12]
            if "*" in elements:
                # a fill rule — '*' segments match every element on
                # that axis (docs/value-fill.md); the pattern keeps
                # '*' placeholders instead of concrete elements.
                fill = self.mint_iri(graph.identifier,
                                     f"fill_{digest}")
                graph.add((fill, RDF.type, PROMO["ValueFill"]))
                graph.add((var, PROMO["valueFill"], fill))
                graph.set((fill, PROMO["fillPattern"],
                           Literal(json.dumps(elements))))
                for el in elements:
                    if el != "*" and (":" in el or "/" in el):
                        graph.add((fill, PROMO["atIndexElement"],
                                   URIRef(el)))
                graph.set((fill, PROMO["value"], _as_literal(value)))
                continue
            cell = self.mint_iri(graph.identifier, f"cell_{digest}")
            graph.add((cell, RDF.type, PROMO["ValueCell"]))
            graph.add((var, PROMO["valueCell"], cell))
            graph.set((cell, PROMO["coordinate"],
                       Literal(json.dumps(elements))))
            for el in elements:
                # Literal element names (fixed indices like C's
                # "x"/"y"/"z") are not resources — a relative URIRef
                # would corrupt on TriG round-trip.  The coordinate
                # literal stays the authoritative key.
                if ":" in el or "/" in el:
                    graph.add((cell, PROMO["atIndexElement"],
                               URIRef(el)))
            graph.set((cell, PROMO["value"], _as_literal(value)))
            # Provenance restore: same cell IRI + unchanged value →
            # the snapshot still reflects the source, so the
            # resolution record is accurate as it stands.  A changed
            # value is deliberate hand-curation — the stamps stay
            # dropped.
            old = prior.get(str(cell))
            if (old is not None and old[0] is not None
                    and old[0] == _as_literal(value)):
                graph.set((cell, PROMO["valueReference"], old[1]))
                if old[2] is not None:
                    graph.set((cell, PROMO["resolvedVersion"], old[2]))

    def value_cells(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
    ) -> Dict[str, Any]:
        """Read a variable's value-cell table back as
        ``{coordinate_key: value}`` — the inverse of
        ``set_value_cells``.  The key is rebuilt from the cell's
        ``promo:coordinate`` literal (ordered); cells without one fall
        back to their sorted ``atIndexElement`` set."""
        var = URIRef(str(variable))
        out: Dict[str, Any] = {}
        for cell in graph.objects(var, PROMO["valueCell"]):
            coord = graph.value(cell, PROMO["coordinate"])
            if coord is not None:
                try:
                    elements = json.loads(str(coord))
                except ValueError:
                    elements = []
            else:
                elements = sorted(
                    str(e) for e in
                    graph.objects(cell, PROMO["atIndexElement"]))
            val = graph.value(cell, PROMO["value"])
            if val is not None:
                out[self._coord_key(elements)] = val.toPython()
        # fill rules — '*' selectors keyed by their fillPattern
        # (docs/value-fill.md).  Same dict surface; '*' in a segment
        # is what marks a key as a fill on the way back in.
        for fill in graph.objects(var, PROMO["valueFill"]):
            pattern = graph.value(fill, PROMO["fillPattern"])
            if pattern is None:
                continue
            try:
                elements = json.loads(str(pattern))
            except ValueError:
                continue
            val = graph.value(fill, PROMO["value"])
            if val is not None:
                out[self._coord_key(elements)] = val.toPython()
        return out

    def value_cell_details(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
    ) -> Dict[str, Dict[str, Any]]:
        """Reference-aware companion of ``value_cells``: per key the
        cell IRI, the value, plus the R-DATA-11 stamps when the cell
        was adopted by resolution — ``reference`` (source cell IRI)
        and ``resolvedVersion``.  Keys are cell coordinates only —
        fill patterns never carry references (they are local
        curation, not snapshots)."""
        var = URIRef(str(variable))
        out: Dict[str, Dict[str, Any]] = {}
        for cell in graph.objects(var, PROMO["valueCell"]):
            coord = graph.value(cell, PROMO["coordinate"])
            if coord is not None:
                try:
                    elements = json.loads(str(coord))
                except ValueError:
                    elements = []
            else:
                elements = sorted(
                    str(e) for e in
                    graph.objects(cell, PROMO["atIndexElement"]))
            val = graph.value(cell, PROMO["value"])
            if val is None:
                continue
            ref = graph.value(cell, PROMO["valueReference"])
            stamp = graph.value(cell, PROMO["resolvedVersion"])
            out[self._coord_key(elements)] = {
                "cell": str(cell),
                "value": val.toPython(),
                "reference": str(ref) if ref is not None else None,
                "resolvedVersion": (str(stamp) if stamp is not None
                                    else None),
            }
        return out

    def resolve_value_cell(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
        key: str,
        source_graph: Graph,
        source_cell: Union[str, URIRef],
    ) -> URIRef:
        """Resolve one instantiation-side value cell from the data
        layer — the R-DATA-11 reference+snapshot copy.

        ``source_cell`` is the curated ``promo:ValueCell`` in a data
        artefact (``source_graph``).  The copy — value, never a
        reference-only placeholder — lands on the instantiation-side
        cell for ``variable`` at coordinate ``key`` in ``graph``,
        created empty first if absent; the cell stamps
        ``promo:valueReference`` back to the source cell and
        ``promo:resolvedVersion`` with the source artefact's version
        stamp (its ``promo:versionInfo``, or the graph IRI when the
        source is a draft).  The staleness diagnostic compares
        resolved-version against the data artefact's current version —
        flag, never silently update; corrections propagate only
        through an explicit re-resolve, i.e. calling this again.

        Raises ``ValueError`` when the source cell carries no value —
        a reference to a hole is a curation error, not a snapshot.
        """
        var = URIRef(str(variable))
        src = URIRef(str(source_cell))
        value = source_graph.value(src, PROMO["value"])
        if value is None:
            raise ValueError(f"source cell carries no value: {src}")
        elements = [e for e in str(key).split("|") if e]
        digest = hashlib.sha1(f"{var}|{key}".encode()).hexdigest()[:12]
        cell = self.mint_iri(graph.identifier, f"cell_{digest}")
        if (cell, RDF.type, PROMO["ValueCell"]) not in graph:
            graph.add((cell, RDF.type, PROMO["ValueCell"]))
            graph.add((var, PROMO["valueCell"], cell))
            graph.set((cell, PROMO["coordinate"],
                       Literal(json.dumps(elements))))
            for el in elements:
                if ":" in el or "/" in el:
                    graph.add((cell, PROMO["atIndexElement"],
                               URIRef(el)))
        # The snapshot copy — reproducibility lives here, not in the
        # reference.
        graph.set((cell, PROMO["value"], _as_literal(value.toPython())))
        graph.set((cell, PROMO["valueReference"], src))
        version = source_graph.value(
            source_graph.identifier, PROMO["versionInfo"])
        stamp = str(version) if version is not None else str(
            source_graph.identifier)
        graph.set((cell, PROMO["resolvedVersion"], Literal(stamp)))
        self.dirty = True
        return cell

    def resolve_surface(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
        axis_variables: List[str],
        source_graph: Graph,
        source_surface: Union[str, URIRef],
    ) -> URIRef:
        """Bind one tabled-surface variable to a data artefact's
        table — the interpolated-closure materialization (ruled
        2026-12-30): reference + snapshot, the R-DATA-11 pattern
        lifted from cells to surfaces.

        ``source_surface`` is the ``promo:TableSurface`` inside a
        data artefact (``source_graph``).  The grid coordinates,
        row-major values and ontology-seeded interpolation method
        copy verbatim onto the variable's surface in ``graph``
        (``set_table_surface`` — deterministic IRI, replace
        semantics).  ``axis_variables`` is the closure-side
        signature: the ordered argument VARIABLE IRIs the
        interpolant is called with at reference sites.  The
        source's axis objects name in-artefact quantity nodes —
        axis identity is the open quantity question (Q3), so the
        bind request supplies the variable signature explicitly;
        grid order and axis count must still match the source.

        Stamps land on the materialized surface node:
        ``promo:valueReference`` back to the source surface and
        ``promo:resolvedVersion`` with the source artefact's
        version stamp — flag-on-drift like cells, corrections
        propagate only through an explicit re-resolve.
        """
        src = URIRef(str(source_surface))
        axes_lit = source_graph.value(src, PROMO["tableAxes"])
        values_lit = source_graph.value(src, PROMO["tableValues"])
        method = source_graph.value(src, PROMO["interpolationMethod"])
        if axes_lit is None or values_lit is None or method is None:
            raise ValueError(
                f"source is not a complete table surface: {src}")
        source_axes = json.loads(str(axes_lit))
        if len(axis_variables) != len(source_axes):
            raise ValueError(
                f"axis signature length {len(axis_variables)} != "
                f"source table axes {len(source_axes)}")
        # Closure-side signature, source-side grid + units.
        axes = [
            {**ax, "variable": av}
            for ax, av in zip(source_axes, axis_variables)]
        tab = self.set_table_surface(
            graph, URIRef(str(variable)), axes,
            json.loads(str(values_lit)), URIRef(str(method)))
        graph.set((tab, PROMO["valueReference"], src))
        version = source_graph.value(
            source_graph.identifier, PROMO["versionInfo"])
        stamp = str(version) if version is not None else str(
            source_graph.identifier)
        graph.set((tab, PROMO["resolvedVersion"], Literal(stamp)))
        self.dirty = True
        return tab

    def stale_value_cells(
        self,
        graph: Graph,
    ) -> List[Dict[str, Any]]:
        """Advisory staleness scan (R-DATA-11): instantiation-side
        cells whose ``promo:resolvedVersion`` no longer matches the
        source data artefact's current version stamp.

        "Current" is the latest frozen version of the source artefact
        LINE — frozen graphs share cell IRIs with their draft
        (verbatim copy), so the comparison is line-level: a mismatch
        means curation moved on since resolution.  Draft-resolved
        cells never go stale — drift in drafts is authoring, not
        versioning.  Read-only diagnostic rows: cell, variable,
        coordinate key, reference, resolved and current stamps.  The
        key rides along because re-resolution — the rows' only
        consumer gesture — names cells by ``(variable, key)``.
        """
        rows: List[Dict[str, Any]] = []
        for var in graph.subjects(PROMO["valueCell"], None):
            for cell in graph.objects(var, PROMO["valueCell"]):
                ref = graph.value(cell, PROMO["valueReference"])
                resolved = graph.value(cell, PROMO["resolvedVersion"])
                if ref is None or resolved is None:
                    continue
                # Cells mint under the artefact's IRI space and
                # freeze_version copies triples verbatim — the same
                # cell IRI lives in the draft AND every frozen
                # version.  Staleness is therefore a LINE-level
                # comparison: the resolved version stamp against the
                # latest frozen version of the source artefact line.
                # Draft-resolved cells (stamp = the line IRI) never
                # go stale — draft drift is authoring, not versioning.
                if str(resolved) == str(ref).rsplit("#", 1)[0]:
                    continue
                line = str(ref).rsplit("#", 1)[0]
                for cand in self.dataset.graphs():
                    if str(cand.identifier) == line:
                        target = cand.value(
                            cand.identifier, PROMO["versionOf"])
                        if target is not None:
                            line = str(target)
                        break
                versions = []
                for cand in self.dataset.graphs():
                    if str(cand.value(
                            cand.identifier,
                            PROMO["versionOf"]) or "") == line:
                        info = cand.value(
                            cand.identifier, PROMO["versionInfo"])
                        date = cand.value(
                            cand.identifier, PROMO["publishedOn"])
                        if info is not None:
                            versions.append(
                                (str(date or ""), str(info)))
                if not versions:
                    continue
                stamp = sorted(versions)[-1][1]
                if stamp != str(resolved):
                    coord = graph.value(cell, PROMO["coordinate"])
                    if coord is not None:
                        try:
                            elements = json.loads(str(coord))
                        except ValueError:
                            elements = []
                    else:
                        elements = sorted(
                            str(e) for e in graph.objects(
                                cell, PROMO["atIndexElement"]))
                    rows.append({
                        "cell": str(cell),
                        "variable": str(var),
                        "key": self._coord_key(elements),
                        "reference": str(ref),
                        "resolved": str(resolved),
                        "current": stamp,
                    })
        return rows

    # ------------------------------------------------------------------
    # Table surfaces — numeric-table closure content (R-DATA-15/16)
    # ------------------------------------------------------------------

    def set_table_surface(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
        axes: List[Dict[str, Any]],
        values: List[float],
        method: Union[str, URIRef],
    ) -> URIRef:
        """Replace a variable's table surface in ``graph``.

        R-DATA-15: the variable becomes an opaque tabled surface — no
        defining equation can exist; interpolation is binding/codegen
        machinery.  ``axes`` is the ordered signature: one dict per
        axis ``{"variable": <iri>, "units": [8 ints], "grid":
        [sorted floats]}``; ``values`` is the flat row-major array
        (len = product of grid lengths); ``method`` is the ontology-
        seeded interpolation-method instance (R-DATA-16).  One table
        per variable — the resource is deterministic (sha1 of the
        variable IRI) and replace semantics apply, like value cells.
        """
        var = URIRef(str(variable))
        sizes = [len(a["grid"]) for a in axes]
        total = 1
        for n in sizes:
            total *= n
        if len(values) != total:
            raise VarError(
                f"table values length {len(values)} != product of "
                f"axis lengths {total}")
        for old in list(graph.objects(var, PROMO["tableSurface"])):
            graph.remove((old, None, None))
        graph.remove((var, PROMO["tableSurface"], None))
        digest = hashlib.sha1(f"table|{var}".encode()).hexdigest()[:12]
        tab = self.mint_iri(graph.identifier, f"table_{digest}")
        graph.add((tab, RDF.type, PROMO["TableSurface"]))
        graph.add((var, PROMO["tableSurface"], tab))
        graph.set((tab, PROMO["tableAxes"], Literal(json.dumps(axes))))
        graph.set((tab, PROMO["tableValues"],
                   Literal(json.dumps(list(values)))))
        graph.set((tab, PROMO["interpolationMethod"],
                   URIRef(str(method))))
        return tab

    def table_surface(
        self,
        graph: Graph,
        variable: Union[str, URIRef],
    ) -> Optional[Dict[str, Any]]:
        """Read a variable's table surface back as ``{"axes": [...],
        "values": [...], "method": <iri>}`` — the inverse of
        ``set_table_surface`` — or ``None`` when the variable is not
        a tabled surface."""
        var = URIRef(str(variable))
        tab = graph.value(var, PROMO["tableSurface"])
        if tab is None:
            return None
        axes = graph.value(tab, PROMO["tableAxes"])
        values = graph.value(tab, PROMO["tableValues"])
        method = graph.value(tab, PROMO["interpolationMethod"])
        return {
            "iri": str(tab),
            "axes": json.loads(str(axes)) if axes is not None else [],
            "values": (json.loads(str(values))
                       if values is not None else []),
            "method": str(method) if method is not None else "",
        }

    def stale_table_surfaces(
        self,
        graph: Graph,
    ) -> List[Dict[str, Any]]:
        """Advisory staleness scan for materialized surfaces
        (interpolated-closure binding, ruled 2026-12-30): tabled
        surfaces whose ``promo:resolvedVersion`` no longer matches
        the source data artefact line's latest frozen version —
        same line-level comparison as ``stale_value_cells``, same
        flag-never-update rule (re-resolution is the gesture).

        Draft-resolved surfaces never go stale.  Read-only rows:
        surface, variable, reference, resolved and current stamps.
        """
        rows: List[Dict[str, Any]] = []
        for var in graph.subjects(PROMO["tableSurface"], None):
            tab = graph.value(var, PROMO["tableSurface"])
            if tab is None:
                continue
            ref = graph.value(tab, PROMO["valueReference"])
            resolved = graph.value(tab, PROMO["resolvedVersion"])
            if ref is None or resolved is None:
                continue
            if str(resolved) == str(ref).rsplit("#", 1)[0]:
                continue  # draft-resolved: drift is authoring
            line = str(ref).rsplit("#", 1)[0]
            for cand in self.dataset.graphs():
                if str(cand.identifier) == line:
                    target = cand.value(
                        cand.identifier, PROMO["versionOf"])
                    if target is not None:
                        line = str(target)
                    break
            versions = []
            for cand in self.dataset.graphs():
                if str(cand.value(
                        cand.identifier,
                        PROMO["versionOf"]) or "") == line:
                    info = cand.value(
                        cand.identifier, PROMO["versionInfo"])
                    date = cand.value(
                        cand.identifier, PROMO["publishedOn"])
                    if info is not None:
                        versions.append(
                            (str(date or ""), str(info)))
            if not versions:
                continue
            stamp = sorted(versions)[-1][1]
            if stamp != str(resolved):
                rows.append({
                    "surface": str(tab),
                    "variable": str(var),
                    "reference": str(ref),
                    "resolved": str(resolved),
                    "current": stamp,
                })
        return rows

    def add_token(self, graph: Graph, iri: URIRef, label: str, parent: Optional[URIRef] = None, kind: Optional[str] = None) -> URIRef:
        """Add a token type to the graph.

        ``kind`` is ``"conserved"`` or ``"reference"`` — conserved tokens
        accumulate in capacities and ride token-flow arcs; reference
        tokens expose variable access on reference arcs.
        """
        graph.add((iri, RDF.type, PROMO["Token"]))
        self._set_literal(graph, iri, RDFS.label, label)
        if kind is not None:
            self._set_literal(graph, iri, PROMO["tokenKind"], kind)
        if parent is not None:
            graph.set((iri, PROMO["parent"], parent))
        return iri

    # ------------------------------------------------------------------
    # Classification axes, entity types, connection rules, equation classes
    # ------------------------------------------------------------------

    def add_classification_axis(
        self,
        graph: Graph,
        iri: URIRef,
        domain: Union[str, URIRef],
        name: str,
        parent: Optional[Union[str, URIRef]] = None,
    ) -> URIRef:
        """Add a classification axis definition to the graph."""
        graph.add((iri, RDF.type, PROMO["ClassificationAxis"]))
        self._set_literal(graph, iri, PROMO["name"], name)
        if isinstance(domain, str):
            domain = URIRef(domain)
        graph.set((iri, PROMO["hasDomain"], domain))
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        return iri

    def add_axis_term(
        self,
        graph: Graph,
        iri: URIRef,
        axis: Union[str, URIRef],
        label: str,
        parent: Optional[Union[str, URIRef]] = None,
    ) -> URIRef:
        """Add a term to a classification axis hierarchy."""
        graph.add((iri, RDF.type, PROMO["AxisTerm"]))
        self._set_literal(graph, iri, RDFS.label, label)
        if isinstance(axis, str):
            axis = URIRef(axis)
        graph.set((iri, PROMO["hasAxis"], axis))
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        return iri

    def add_scale_dimension(
        self,
        graph: Graph,
        iri: URIRef,
        name: str,
        domain: Union[str, URIRef],
        parent: Optional[Union[str, URIRef]] = None,
        kind: Optional[str] = None,
    ) -> URIRef:
        """Add a scale dimension (time scale, length scale, user-defined).

        ``kind`` is ``"structural"`` or ``"content"`` — structural
        dimensions compose entity types; content dimensions (e.g. phase)
        bind per model-node instance and never compose entity types.
        """
        graph.add((iri, RDF.type, PROMO["ScaleDimension"]))
        self._set_literal(graph, iri, PROMO["name"], name)
        if kind is not None:
            self._set_literal(graph, iri, PROMO["dimensionKind"], kind)
        if isinstance(domain, str):
            domain = URIRef(domain)
        graph.set((iri, PROMO["hasDomain"], domain))
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        return iri

    def add_scale_value(
        self,
        graph: Graph,
        iri: URIRef,
        dimension: Union[str, URIRef],
        label: str,
        parent: Optional[Union[str, URIRef]] = None,
    ) -> URIRef:
        """Add a value to a scale dimension's hierarchical tree."""
        graph.add((iri, RDF.type, PROMO["ScaleValue"]))
        self._set_literal(graph, iri, RDFS.label, label)
        if isinstance(dimension, str):
            dimension = URIRef(dimension)
        graph.set((iri, PROMO["hasScale"], dimension))
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        return iri

    def add_entity_type(
        self,
        graph: Graph,
        iri: URIRef,
        label: str,
        temporal_type: str,
        branch: str,
        spatial_type: Optional[str] = None,
        spatial_size: Optional[str] = None,
        description: str = "",
        scale_values: Optional[List[Union[str, URIRef]]] = None,
        parent: Optional[Union[str, URIRef]] = None,
        token: Optional[Union[str, URIRef]] = None,
        drives: Optional[List[Union[str, URIRef]]] = None,
    ) -> URIRef:
        """Add an entity type (CWA 17960 taxonomy) to the graph."""
        graph.add((iri, RDF.type, PROMO["EntityType"]))
        self._set_literal(graph, iri, RDFS.label, label)
        self._set_literal(graph, iri, PROMO["temporalType"], temporal_type)
        self._set_literal(graph, iri, PROMO["branch"], branch)
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        if token is not None:
            if isinstance(token, str):
                token = URIRef(token)
            graph.set((iri, PROMO["token"], token))
        if drives is not None:
            # §32 stage-2: set-valued — a coupled transport declares one
            # drive per effort kind it couples through.
            for d in drives:
                if isinstance(d, str):
                    d = URIRef(d)
                graph.add((iri, PROMO["drives"], d))
        if spatial_type is not None:
            self._set_literal(graph, iri, PROMO["spatialType"], spatial_type)
        if spatial_size is not None:
            self._set_literal(graph, iri, PROMO["spatialSize"], spatial_size)
        if description:
            self._set_literal(graph, iri, PROMO["doc"], description)
        if scale_values is not None:
            graph.remove((iri, PROMO["hasScaleValue"], None))
            for sv in scale_values:
                if isinstance(sv, str):
                    sv = URIRef(sv)
                graph.add((iri, PROMO["hasScaleValue"], sv))
        return iri

    def add_connection_rule(
        self,
        graph: Graph,
        iri: URIRef,
        rule_type: str,
        direction: Optional[str] = None,
        source_domain: Optional[Union[str, URIRef]] = None,
        target_domain: Optional[Union[str, URIRef]] = None,
        shared_tokens: Optional[List[Union[str, URIRef]]] = None,
        carrier: Optional[str] = None,
        scope: Optional[str] = None,
        requires_mechanism: bool = False,
        target_entity_type: Optional[Union[str, URIRef]] = None,
        description: str = "",
    ) -> URIRef:
        """Add a connection rule definition to the graph."""
        graph.add((iri, RDF.type, PROMO["ConnectionRule"]))
        self._set_literal(graph, iri, PROMO["ruleType"], rule_type)
        if direction is not None:
            self._set_literal(graph, iri, PROMO["direction"], direction)
        if carrier is not None:
            self._set_literal(graph, iri, PROMO["carrier"], carrier)
        if scope is not None:
            self._set_literal(graph, iri, PROMO["scope"], scope)
        self._set_literal(graph, iri, PROMO["requiresMechanism"],
                          requires_mechanism)
        graph.remove((iri, PROMO["targetEntityType"], None))
        if target_entity_type is not None:
            graph.add((iri, PROMO["targetEntityType"], URIRef(target_entity_type)))
        if source_domain is not None:
            if isinstance(source_domain, str):
                source_domain = URIRef(source_domain)
            graph.set((iri, PROMO["sourceDomain"], source_domain))
        if target_domain is not None:
            if isinstance(target_domain, str):
                target_domain = URIRef(target_domain)
            graph.set((iri, PROMO["targetDomain"], target_domain))
        if shared_tokens is not None:
            graph.remove((iri, PROMO["sharedTokens"], None))
            for token in shared_tokens:
                if isinstance(token, str):
                    token = URIRef(token)
                graph.add((iri, PROMO["sharedTokens"], token))
        if description:
            self._set_literal(graph, iri, PROMO["doc"], description)
        return iri

    def add_equation_class(
        self,
        graph: Graph,
        iri: URIRef,
        label: str,
        parent: Optional[Union[str, URIRef]] = None,
    ) -> URIRef:
        """Add an equation class node to the hierarchy."""
        graph.add((iri, RDF.type, PROMO["EquationClass"]))
        self._set_literal(graph, iri, RDFS.label, label)
        if parent is not None:
            if isinstance(parent, str):
                parent = URIRef(parent)
            graph.set((iri, PROMO["parent"], parent))
        return iri

    def add_equation(
        self,
        graph: Graph,
        eq_iri: URIRef,
        lhs_var: URIRef,
        eq: dict,
    ) -> URIRef:
        """Add an equation (LHS variable + RHS expression) to the graph.

        Links the equation to its parent variable via ``promo:hasEquation``.
        """
        graph.add((eq_iri, RDF.type, PROMO["Equation"]))
        graph.add((lhs_var, PROMO["hasEquation"], eq_iri))
        graph.set((eq_iri, PROMO["lhs"], lhs_var))
        self._set_literal(graph, eq_iri, PROMO["internalID"], eq.get("internal_id"))
        self._set_literal(graph, eq_iri, PROMO["rhs"], eq.get("rhs"))
        self._set_literal(graph, eq_iri, PROMO["rhsLatex"], eq.get("rhs_latex"))
        eq_class = self._equation_class_ref(eq.get("equation_class"))
        if eq_class is None:
            graph.remove((eq_iri, PROMO["equationClass"], None))
        else:
            graph.set((eq_iri, PROMO["equationClass"], eq_class))
        if "continuity_requirement" in eq:
            req = eq["continuity_requirement"]
            if req:
                graph.set((eq_iri, PROMO["continuityRequirement"],
                           URIRef(req)))
            else:
                graph.remove(
                    (eq_iri, PROMO["continuityRequirement"], None))
        self._set_literal(graph, eq_iri, PROMO["network"], eq.get("network"))
        if eq.get("domain_iri"):
            graph.set((eq_iri, PROMO["inDomain"], URIRef(eq["domain_iri"])))
        self._set_literal(graph, eq_iri, PROMO["doc"], eq.get("doc"))
        if eq.get("incidence_list"):
            graph.set((eq_iri, PROMO["incidenceList"], _as_literal(eq["incidence_list"])))
        if eq.get("created"):
            self._set_literal(graph, eq_iri, PROMO["created"], eq["created"])
        if eq.get("modified"):
            self._set_literal(graph, eq_iri, PROMO["modified"], eq["modified"])
        return eq_iri

    def _equation_class_ref(self, value: Optional[str]):
        """Resolve an ``equation_class`` field to a node reference.

        ``promo:equationClass`` links an equation to a ``promo:EquationClass``
        node (IRI, not string).  Accepts the class IRI directly or a bare
        label (``"generic"``, ``"initialise"`` — legacy data and the
        ``Instantiate`` auto-set write labels); an unknown label is kept as
        a literal rather than dropped.
        """
        if not value:
            return None
        if value.startswith("promo:"):
            return URIRef(str(PROMO[value.removeprefix("promo:")]))
        if value.startswith("http://") or value.startswith("https://"):
            return URIRef(value)
        # Dataset() has no default_union — subjects()/value() see only
        # the default graph; scan quads so named graphs are covered.
        # (quads' fourth element is the graph identifier, not a Graph.)
        seen = set()
        for s, _, _, ctx in self.dataset.quads(
                (None, RDF.type, PROMO["EquationClass"])):
            if s in seen:
                continue
            seen.add(s)
            label = self.dataset.graph(ctx).value(s, RDFS.label)
            if str(label or "") == value:
                return URIRef(s)
        return Literal(value)
