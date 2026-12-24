"""Dataset persistence — the ``PersistenceMixin`` half of ``RdfStore``.

Split out of ``core/graph_store.py`` for size: TriG load/save (one
file per artefact line), the legacy id/IRI migrations, and the dirty
flag.  Composed back onto ``RdfStore`` via multiple inheritance.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from rdflib import BNode, Dataset, Graph, Literal, URIRef
from rdflib.namespace import RDF

from .iri import (
    canonical_graph_iri,
    child_iri,
    equation_iri,
    f_factor_iri,
    local_name,
    variable_iri,
    vocab_iri,
    vocab_ns_iri,
)
from .vocab import PROMO, SEED_CONSTANTS, _EQUATION_ID_RE

# §26: relative ``promo:X`` URIs — pseudo-prefixed names stored
# verbatim.  Matches whole tokens inside literals too (path-shaped
# ones like ``promo:Model/Node_1`` as well as bare ``promo:d``).
_PROMO_REL_RE = re.compile(r"promo:[A-Za-z_][\w.-]*(?:/[A-Za-z_][\w.-]*)*")


class PersistenceMixin:
    """TriG load/save, legacy migrations and the dirty flag."""
    # ------------------------------------------------------------------
    # Load / save
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load the ontology from ``PROMO_DATA_DIR``.

        If ``ontology.trig`` exists it is loaded first.  If the editable
        ontology graph is still empty, the default ontology is seeded.
        """
        ontology_path = self.data_dir / "ontology.trig"
        legacy_layout = False
        if ontology_path.exists():
            try:
                self.dataset.parse(str(ontology_path), format="trig")
            except Exception:
                pass
            else:
                # Legacy single-file layout: ontology.trig held the
                # whole dataset.  At this point the dataset contains
                # only that file's graphs — any non-empty graph outside
                # the ontology line (the ontology plus its versionOf
                # children) means a split is needed.
                line = {self.ONTOLOGY_GRAPH_IRI} | {
                    g.identifier for g in self.dataset.graphs()
                    if (g.identifier, PROMO["versionOf"],
                        self.ONTOLOGY_GRAPH_IRI) in g}
                legacy_layout = any(
                    len(g) and g.identifier not in line
                    for g in self.dataset.graphs())

        if not len(self.ontology_graph):
            self.seed_default_ontology()
        else:
            # Idempotent marker migration: existing ontology.trig files
            # predate artefact-type markers.
            g = self.ontology_graph
            marker = (g.identifier, RDF.type, PROMO["Ontology"])
            if marker not in g:
                g.add(marker)
            # Idempotent seed-floor migration: constants (ADR-008),
            # scale regimes, transport mechanisms + arc sub-indices
            # (§16) and §20 capabilities postdate existing
            # ontology.trig files.  The core graph is suite-owned, so
            # the floor is applied automatically; forks opt in via
            # POST /api/ontology/apply-seed-floor (hub ticket #7).
            self.apply_seed_floor(g, str(self.ONTOLOGY_GRAPH_IRI))

        # Load any additional var/expr named graphs that are already in the
        # data directory, but do not replace the editable ontology graph.
        for path in sorted(self.data_dir.glob("*.trig")):
            if path.name == "ontology.trig":
                continue
            try:
                self.dataset.parse(str(path), format="trig")
            except Exception:
                continue

        # §26: artefact graph IRIs are slash-free names — rename
        # trailing-slash identifiers first so every later migration
        # (and every mint) sees the canonical spelling.
        self._normalize_graph_iris()
        # Idempotent data migration: legacy ``E_<epoch-ms>`` equation
        # ids → sequential ``E_n`` (readable in the printed document).
        self._migrate_equation_ids()
        # …and equation IRIs minted under the promo# vocabulary
        # namespace are rehomed into their graph's own namespace.
        self._migrate_equation_iris()
        self._migrate_domain_membership()
        # §26: instance IRIs belong to their artefact — rehome the
        # relative ``promo:X`` spellings before anything else reasons
        # about them.
        self._migrate_variable_iris()
        # …and label-keyed variable IRIs converge onto their internal
        # ID — identity must be rename-stable (§26).
        self._migrate_variable_iris_keyed()
        # §25: incidence factors are seeded scheme objects in the
        # ontology graph — drop hand-authored copies elsewhere so the
        # union read sees one description.
        self._migrate_incidence_factors()
        self._heal_vocab_ns_refs()
        # §40: retire ``.`` and the implicit-reduction ``*`` — rewrite
        # stored canonical trees and literal spellings first so the
        # canonical migration below sees current operations only.
        self._migrate_product_operators()
        self._migrate_canonical_rhs()
        # §24/R-ONT-7 (evening revision): legacy fundamental-state and
        # state-role axis picks converge onto the merged function-axis
        # terms before anything reads classifications.
        self._migrate_state_classification_picks()
        # §29 (ruled 2026-12-15): the configuration-space kernel — the
        # universal quantities of the fundamental relation and their
        # Legendre-lattice definitions — lives in the ontology floor,
        # not the library.  The migration runs after every IRI
        # normalisation so the canonical ``V_n`` keys are in place.
        self._migrate_config_space_kernel()
        # Sparse alternative anchors must be typed promo:Variable to
        # surface in variable loading — heal pre-existing data.
        self._heal_anchor_typing()
        # …and the relational facts (conjugate pairs, natural
        # coordinates) seed once the kernel is resident.
        self._seed_configuration_space()

        # Idempotent vocabulary migration: every artefact graph is
        # self-describing (ADR-006).  Besides the declarations,
        # ``declare_vocabulary`` stamps the ``promo:doc`` convention
        # notes (VOCAB_DOCS — docs/value-cells.md) wherever the terms
        # are declared, so artefacts authored before a term existed
        # pick its doc up on load.  Frozen version graphs are skipped —
        # their content is fixed at publish time.
        for g in self.dataset.contexts():
            if (len(g) and (g.identifier, RDF.type,
                            PROMO["Version"]) not in g):
                self.declare_vocabulary(g)

        if legacy_layout:
            # Split the legacy single-file store into per-line files
            # now — before any edit lands — so the tracked files match
            # the per-artefact layout (hub ticket #4).
            self.save()

    def _normalize_graph_iris(self) -> None:
        """§26: artefact graph IRIs are slash-free names.

        A trailing-slash identifier (``…/library/``, ``…/model/``)
        renames to the slash-free form: the named graph's triples move
        to the new context, references to the identifier follow
        (``usesOntology``/``usesLibrary``/``usesAssignment`` pins,
        ``versionOf``, ``refersTo``), and ``{old}#x`` vocabulary
        members rehome to ``{new}#x`` with their references.  Members
        spelled ``{old}/x`` (model Node/Arc, composites, species
        records) keep their IRI — ``child_iri`` yields that same form
        under the new identifier.

        Frozen version graphs never rename — a published snapshot
        keeps its name — but references *to* a renamed graph are
        rewritten inside frozen graphs too: a ``versionOf`` link must
        keep pointing at its draft line.  Idempotent; marks the store
        dirty when anything moved.
        """
        renames: Dict[str, str] = {}
        for g in list(self.dataset.contexts()):
            if not len(g) or self.is_frozen(g):
                continue
            old = str(g.identifier)
            new = canonical_graph_iri(old)
            if new and new != old:
                renames[old] = new
        if not renames:
            return

        def translate(text: str) -> Optional[str]:
            """``old`` → ``new``; ``{old}#x`` → ``{new}#x``."""
            if text in renames:
                return renames[text]
            for old, new in renames.items():
                if text.startswith(old + "#"):
                    return str(vocab_iri(new, text[len(old) + 1:]))
            return None

        token_re = re.compile(
            "|".join(re.escape(o) + r"#[\w.-]+" for o in renames))

        for g in list(self.dataset.contexts()):
            if not len(g):
                continue
            old_id = str(g.identifier)
            dest = (self.dataset.graph(URIRef(renames[old_id]))
                    if old_id in renames else g)
            frozen = self.is_frozen(g)
            for s0, p0, o0 in list(g):
                s, o = s0, o0
                # Subjects keep their spelling in frozen graphs;
                # everywhere else a renamed identifier or {old}#
                # member moves with its whole record.
                if not frozen and isinstance(s0, URIRef):
                    ns = translate(str(s0))
                    if ns is not None:
                        s = URIRef(ns)
                # Objects follow the rename everywhere — a versionOf
                # or pin must keep pointing at the live artefact.
                if isinstance(o0, URIRef):
                    no = translate(str(o0))
                    if no is not None:
                        o = URIRef(no)
                elif not frozen and isinstance(o0, Literal) \
                        and "#" in str(o0):
                    text = token_re.sub(
                        lambda m: m.group(0).replace(
                            m.group(0).split("#", 1)[0],
                            renames[m.group(0).split("#", 1)[0]], 1),
                        str(o0))
                    if text != str(o0):
                        o = Literal(text)
                if dest is not g or s is not s0 or o is not o0:
                    g.remove((s0, p0, o0))
                    dest.add((s, p0, o))
        self.mark_dirty()

    def _migrate_equation_ids(self) -> None:
        """Renumber non-conforming equation ``internalID`` literals.

        Only the literal changes — equation IRIs stay stable.  Ids are
        unique dataset-wide (the printed document hyperlinks by number),
        so the scan covers every named graph.
        """
        used: set = set()
        legacy: List[Any] = []
        rewritten = []
        for g in self.dataset.contexts():
            for s in g.subjects(RDF.type, PROMO["Equation"]):
                raw = g.value(s, PROMO["internalID"])
                m = _EQUATION_ID_RE.match(str(raw) if raw is not None else "")
                if m:
                    used.add(int(m.group(1)))
                else:
                    legacy.append((g, s))
                    # Minting a *missing* id is the designed seed path
                    # (the floor carries no equation ids; numeric E_N
                    # documentation numbers are minted once here).
                    # Rewriting a present-but-non-conforming id is the
                    # defect signal — a write path accepted a client-
                    # generated id (ruled 2026-12-24: never honoured).
                    if raw is not None:
                        rewritten.append(str(s))
        next_free = 1
        for g, s in sorted(legacy, key=lambda t: str(t[1])):
            while next_free in used:
                next_free += 1
            g.set((s, PROMO["internalID"], Literal(f"E_{next_free}")))
            used.add(next_free)
        if rewritten:
            # Loud by design (ruled 2026-12-24): the write-path guard
            # should make this a no-op, so a firing rewrite is a defect
            # signal, not routine healing.
            logging.getLogger(__name__).warning(
                "equation internalID migration rewrote %d non-conforming "
                "ids — a write path accepted client-generated ids: %s",
                len(rewritten), rewritten[:5])
        if legacy:
            self.mark_dirty()

    def _migrate_equation_iris(self) -> None:
        """Rehome equation IRIs minted under ``promo#`` into their
        graph's own namespace (``{graphIRI}#``).

        ``promo#`` is the vocabulary namespace — instance IRIs belong
        to the artefact graph.  Besides the discipline violation, a
        ``promo#E_x`` subject in two graphs is the *same* resource, so
        rehoming also fixes cross-artefact identity collisions.  The
        fragment prefers the (already renumbered) ``internalID``;
        object references (``promo:hasEquation``, assignment
        sequences) are rewritten dataset-wide."""
        promo_ns = str(PROMO)
        # old IRI -> {owning graph identifier: new IRI}
        moves: Dict[str, Dict[URIRef, URIRef]] = {}
        for g in self.dataset.contexts():
            base = str(g.identifier)
            for s in list(g.subjects(RDF.type, PROMO["Equation"])):
                if not str(s).startswith(promo_ns):
                    continue
                frag = str(s)[len(promo_ns):]
                iid = g.value(s, PROMO["internalID"])
                if iid is not None and _EQUATION_ID_RE.match(str(iid)):
                    frag = str(iid)
                new = equation_iri(base, frag)
                n = 1
                while (new, None, None) in g and new != s:
                    new = equation_iri(base, f"{frag}_{n}")
                    n += 1
                moves.setdefault(str(s), {})[g.identifier] = new
                for _s, p, o in list(g.triples((s, None, None))):
                    g.remove((_s, p, o))
                    g.add((new, p, o))
        if not moves:
            return
        # Rewrite object references dataset-wide: prefer the rehome in
        # the referencing graph itself, else the unique/first target.
        for g in self.dataset.contexts():
            for s, p, o in list(g.triples((None, None, None))):
                if isinstance(o, URIRef) and str(o) in moves:
                    targets = moves[str(o)]
                    new = targets.get(g.identifier)
                    if new is None:
                        new = targets[sorted(targets, key=str)[0]]
                    g.remove((s, p, o))
                    g.add((s, p, new))
        self.mark_dirty()

    def _migrate_domain_membership(self) -> None:
        """Use domain IRIs as identity while retaining legacy network labels."""
        old_root = self.mint_iri(self.ONTOLOGY_GRAPH_IRI, "domain_root")
        universe = self.mint_iri(self.ONTOLOGY_GRAPH_IRI, "domain_universe")
        changed = False

        for graph in self.dataset.graphs():
            if (old_root, RDF.type, PROMO["Domain"]) in graph:
                for _s, predicate, obj in list(graph.triples((old_root, None, None))):
                    graph.remove((old_root, predicate, obj))
                    graph.add((universe, predicate, obj))
                changed = True
            for subject, predicate, obj in list(graph.triples((None, None, old_root))):
                graph.remove((subject, predicate, obj))
                graph.add((subject, predicate, universe))
                changed = True
            if (universe, RDF.type, PROMO["Domain"]) in graph \
                    and str(graph.value(universe, PROMO["name"]) or "") != "universe":
                graph.set((universe, PROMO["name"], Literal("universe")))
                changed = True
            for subject in graph.subjects(PROMO["network"], Literal("root")):
                graph.set((subject, PROMO["network"], Literal("universe")))
                changed = True

        ontology = self.ontology_graph
        if (universe, RDF.type, PROMO["Domain"]) not in ontology:
            ontology.add((universe, RDF.type, PROMO["Domain"]))
            changed = True
        if str(ontology.value(universe, PROMO["name"]) or "") != "universe":
            ontology.set((universe, PROMO["name"], Literal("universe")))
            changed = True

        domains_by_name: Dict[str, URIRef] = {}
        for graph in self.dataset.graphs():
            for domain in graph.subjects(RDF.type, PROMO["Domain"]):
                name = graph.value(domain, PROMO["name"])
                if name is not None:
                    domains_by_name[str(name)] = domain
        domains_by_name["root"] = universe
        domains_by_name["universe"] = universe

        for graph in self.dataset.graphs():
            for rdf_type in (PROMO["Variable"], PROMO["Equation"], PROMO["Index"]):
                for subject in graph.subjects(RDF.type, rdf_type):
                    if str(subject).rsplit("#", 1)[0] != str(graph.identifier):
                        # Foreign reference hosted in this graph
                        # (R-DATA-24 sparse anchor), not content —
                        # stays sparse, no domain stamp.
                        continue
                    if graph.value(subject, PROMO["inDomain"]) is not None:
                        continue
                    name = graph.value(subject, PROMO["network"])
                    domain = domains_by_name.get(str(name or "universe"))
                    if domain is not None:
                        graph.set((subject, PROMO["inDomain"], domain))
                        changed = True
        if changed:
            self.mark_dirty()

    def _migrate_variable_iris(self) -> None:
        """§26: instance IRIs live under the owning artefact's
        namespace.

        Relative ``promo:X`` URIs — pseudo-prefixed names stored
        verbatim — are consolidated and rehomed: variables to
        ``{home}#<name>``, model records to ``{graph}<name>`` (the
        ``model/Composite_0`` convention).  When a variable's record
        is split across graphs the copies merge into one home: the
        graph holding an equation whose ``lhs`` is the variable, else
        the richest record, ontology winning ties.  References —
        URIRef objects and ``promo:`` tokens inside literals —
        rewrite to the canonical IRI; tokens with no subject anywhere
        expand to ``promo#`` (arc types, dangling refs).  Frozen
        version graphs keep their published spellings.
        """
        graphs = [g for g in self.dataset.contexts()
                  if len(g) and not self.is_frozen(g)]
        rel: Dict[str, List[Graph]] = {}
        for g in graphs:
            for s in g.subjects():
                if isinstance(s, URIRef) and str(s).startswith("promo:"):
                    rel.setdefault(str(s), []).append(g)
        if not rel:
            return
        ont_id = self.ONTOLOGY_GRAPH_IRI

        def home_for(iri: URIRef, holders: List[Graph]) -> Graph:
            # A record already in the ontology artefact is
            # scheme-owned — scopes that pin the ontology but not the
            # var/expr graph must still see it.
            ont = next((g for g in holders
                        if g.identifier == ont_id), None)
            if ont is not None:
                return ont
            for g in holders:
                if (None, PROMO["lhs"], iri) in g:
                    return g
            return max(
                holders,
                key=lambda g: len(list(g.predicate_objects(iri))))

        moves: Dict[str, str] = {}
        for iri_str in sorted(rel):
            s = URIRef(iri_str)
            tail = iri_str[len("promo:"):]
            local = tail.rsplit("/", 1)[-1]
            holders = sorted(rel[iri_str], key=lambda g: str(g.identifier))
            home = home_for(s, holders)
            is_var = any((s, RDF.type, PROMO["Variable"]) in g
                         for g in holders)
            new = (variable_iri(home.identifier, local) if is_var
                   else child_iri(home.identifier, local))
            moves[iri_str] = str(new)
            # Richest record first, the home record winning ties — its
            # literals become canonical; poorer copies contribute only
            # non-conflicting extras (their stubs lose).
            ordered = sorted(
                holders,
                key=lambda g: (-len(list(g.predicate_objects(s))),
                               g.identifier != home.identifier))
            for g in ordered:
                for _s, p, o in list(g.triples((s, None, None))):
                    if self._absorbable(home, new, p, o):
                        home.add((new, p, o))
                    g.remove((s, p, o))

        def remap(token: str) -> str:
            return moves.get(token) or vocab_ns_iri(token[len('promo:'):])

        # Reference rewrite: URIRef objects and literal tokens.
        for g in graphs:
            for s, p, o in list(g.triples((None, None, None))):
                if p == PROMO["doc"]:
                    continue   # VOCAB_DOCS prose — re-stamped each load
                if isinstance(o, URIRef) and str(o).startswith("promo:"):
                    g.remove((s, p, o))
                    g.add((s, p, URIRef(remap(str(o)))))
                elif isinstance(o, Literal) and "promo:" in str(o):
                    text = _PROMO_REL_RE.sub(
                        lambda m: remap(m.group(0)), str(o))
                    if text != str(o):
                        g.remove((s, p, o))
                        g.add((s, p, Literal(text)))
        self.mark_dirty()

    @staticmethod
    def _absorbable(g: Graph, new: URIRef, p, o) -> bool:
        """Whether ``(new, p, o)`` may be added during a rehome merge:
        exact duplicates are skipped and for literal-valued
        predicates the existing (canonical) value wins."""
        if (new, p, o) in g:
            return False
        if isinstance(o, Literal):
            for ex in g.objects(new, p):
                if isinstance(ex, Literal) and ex != o:
                    return False
        return True

    def _migrate_variable_iris_keyed(self) -> None:
        """§26: a variable IRI keys on its internal ID — ``{graph}#{iid}``.

        Label-keyed IRIs made a rename a search-and-rewrite of every
        reference; internal-ID keys make labels plain data.  Records
        with no ``internalID`` mint one from the ``V`` counter first.

        Seed-floor records are the same rule with deterministic IDs:
        seeded constants and ``F_<mech>`` incidence factors keep their
        canonical IRIs because their ``internal_id`` *is* the frag —
        the migration only rewrites a legacy ``V_n`` ``internalID``
        literal onto it (the seeds do the same on the write path).
        Restricted to the ontology graph: ``F_`` names are scheme
        objects, user variables elsewhere keep their own IDs.

        References follow everywhere outside frozen graphs: object
        position (``promo:lhs``, ``instanceOf``, role predicates,
        ``rdf:first``) and literal tokens (``incidenceList``, ``rhs``
        streams, ``aliases.global_ID``).  Idempotent.
        """
        seed_frags = {frag for frag, *_ in SEED_CONSTANTS}
        ont = str(self.ONTOLOGY_GRAPH_IRI)
        moves: Dict[str, str] = {}
        for g in list(self.dataset.contexts()):
            if not len(g) or self.is_frozen(g):
                continue
            in_ont = str(g.identifier) == ont
            for s in list(g.subjects(RDF.type, PROMO["Variable"])):
                if str(s).rsplit("#", 1)[0] != str(g.identifier):
                    # R-DATA-24 foreign sparse anchor: the subject is
                    # a reference hosted to attach equation
                    # alternatives, not a definition.  Keying/rehoming
                    # applies to a variable in its home graph only —
                    # never mint an internalID onto an anchor, never
                    # rewrite it into a local copy.
                    continue
                iid = g.value(s, PROMO["internalID"])
                iid_str = str(iid).strip() if iid is not None else ""
                local = local_name(s)
                if in_ont and (local in seed_frags
                               or local.startswith("F_")):
                    # Seed-floor: the deterministic ID is the frag.
                    if iid_str != local:
                        g.set((s, PROMO["internalID"], Literal(local)))
                    iid_str = local
                elif not iid_str:
                    iid_str = self.next_internal_id("V")
                    g.set((s, PROMO["internalID"], Literal(iid_str)))
                canonical = str(variable_iri(g.identifier, iid_str))
                if str(s) != canonical:
                    moves[str(s)] = canonical
        if not moves:
            return

        token_re = re.compile(
            "(" + "|".join(
                re.escape(o) for o in sorted(moves, key=len,
                                             reverse=True)) + ")"
            + r"(?![\w./-])")

        for g in list(self.dataset.contexts()):
            if not len(g) or self.is_frozen(g):
                continue
            for s0, p0, o0 in list(g):
                s, o = s0, o0
                ns = moves.get(str(s0))
                if ns is not None:
                    s = URIRef(ns)
                if isinstance(o0, URIRef):
                    no = moves.get(str(o0))
                    if no is not None:
                        o = URIRef(no)
                elif isinstance(o0, Literal):
                    text = token_re.sub(lambda m: moves[m.group(1)],
                                        str(o0))
                    if text != str(o0):
                        o = Literal(text)
                if s is not s0 or o is not o0:
                    g.remove((s0, p0, o0))
                    g.add((s, p0, o))
        self.mark_dirty()

    def _migrate_incidence_factors(self) -> None:
        """§25/§26: ``{ontology}#F_<mech>`` incidence factors are seeded
        scheme objects — the ontology graph's copy is the single
        description.
        Older stores may carry hand-authored duplicates (the
        port-variable-era ``F_conv``, API-made ``F_heat``) in var/expr
        artefact graphs; under the union read those would merge with —
        or shadow — the seeded record.  Remove their *subject* triples
        from every graph except the ontology.  References *to* the IRI
        (equations, incidence lists) are untouched — shared references
        are the point.
        """
        ont = self.ontology_graph
        base = str(self.ONTOLOGY_GRAPH_IRI)
        arc_iri = vocab_iri(base, "idx_arc")
        mechs = set()
        for sub in ont.subjects(PROMO["subIndexOf"], arc_iri):
            if ont.value(sub, PROMO["selector"]) is None:
                # §41: coordinate index — arc-like sub-index, not a
                # mechanism; no F_<mech> factor corresponds.
                continue
            short = str(ont.value(sub, PROMO["shortName"]) or "")
            if short.startswith("A_"):
                mech = short[2:]
            else:
                mech = str(sub).rsplit("#", 1)[-1].removeprefix("idx_arc_")
            if mech:
                mechs.add(mech)
        if not mechs:
            return
        # §26 canonical form: ``{ontology}#F_<mech>`` — and only in
        # the ontology graph.  Any other subject whose local name is
        # ``F_<mech>`` (relative, vocabulary-ns or artefact-ns
        # spelling) is a duplicate and goes.
        canonical = {f_factor_iri(base, m) for m in mechs}
        changed = False
        for g in self.dataset.contexts():
            if self.is_frozen(g):
                continue
            home = g.identifier == self.ONTOLOGY_GRAPH_IRI
            for s in list(g.subjects()):
                local = re.split(r"[#/:]", str(s))[-1]
                if not local.startswith("F_") or local[2:] not in mechs:
                    continue
                if home and s in canonical:
                    continue
                g.remove((s, None, None))
                changed = True
        if changed:
            self.mark_dirty()

    def _heal_vocab_ns_refs(self) -> None:
        """§26: references spelt ``promo#X`` that have no subject.

        A ``promo#X`` object in a variable slot is either mis-pointed
        — the variable lives at ``{artefact}#X`` — or dead: the
        variable is gone and the claim is stale.  Repoint to the
        unique same-local-name subject; drop the triple when no such
        subject exists.  Only variable-reference predicates are
        touched, so vocabulary terms (``promo#ArcType/*``, classes,
        properties) are never in scope.  ``rdf:first`` members
        repoint but are never dropped — list structure must not
        break.  ``promo#`` tokens inside literals repoint on the same
        unique-subject rule but are never removed: a stale literal
        token is a harmless cache refreshed on the next save.  Frozen
        version graphs keep their published spellings.
        """
        role_preds = {
            PROMO["lhs"],
            PROMO["instanceOf"],
            PROMO["hasStateVariable"],
            PROMO["hasPortVariable"],
            PROMO["hasInstantiatedVariable"],
            PROMO["hasOutputVariable"],
            RDF["first"],
        }
        graphs = [g for g in self.dataset.contexts()
                  if len(g) and not self.is_frozen(g)]
        # local name → artefact subjects carrying it
        locals_: Dict[str, List[URIRef]] = {}
        for g in graphs:
            for s in g.subjects():
                if isinstance(s, URIRef):
                    local = str(s).rsplit("#", 1)[-1]
                    locals_.setdefault(local, []).append(s)

        def home_of(iri: str) -> Optional[str]:
            homes = {str(s) for s in locals_.get(iri.rsplit("#", 1)[-1], [])
                     if str(s) != iri}
            return next(iter(homes)) if len(homes) == 1 else None

        abs_re = re.compile(re.escape(str(PROMO)) + r"[A-Za-z_][\w.-]*")
        changed = False
        for g in graphs:
            for s, p, o in list(g.triples((None, None, None))):
                if p == PROMO["doc"]:
                    continue   # VOCAB_DOCS prose — re-stamped each load
                if isinstance(o, URIRef):
                    iri = str(o)
                    if not iri.startswith(str(PROMO)) or p not in role_preds:
                        continue
                    home = home_of(iri)
                    if home is not None:
                        g.remove((s, p, o))
                        g.add((s, p, URIRef(home)))
                        changed = True
                    elif p != RDF["first"]:
                        # Dead role claim — the variable is gone.
                        g.remove((s, p, o))
                        changed = True
                elif isinstance(o, Literal) and str(PROMO) in str(o):
                    text = abs_re.sub(
                        lambda m: home_of(m.group(0)) or m.group(0),
                        str(o))
                    if text != str(o):
                        g.remove((s, p, o))
                        g.add((s, p, Literal(text)))
                        changed = True
        if changed:
            self.mark_dirty()

    def _migrate_state_classification_picks(self) -> None:
        """§24/R-ONT-7 (ruled 2026-12-14, evening revision): legacy
        state-classification picks converge onto the merged
        function-axis terms.

        The primary/secondary pair lives as children of
        ``function:state``; fundamental is structural (graph leaves),
        never authored.  Rewrites: ``function:fundamental-state`` →
        ``function:primary-state`` — the legacy pick *was* the
        integrator-carried class in practice (``n`` the witness) —
        and the same-day state-role axis terms onto their
        function-axis counterparts.  Idempotent: once rewritten, no
        retired references remain."""
        ont = str(self.ONTOLOGY_GRAPH_IRI)
        primary = self.mint_iri(ont, "term_function_primary_state")
        secondary = self.mint_iri(ont, "term_function_secondary_state")
        rewrites = {
            self.mint_iri(ont, "term_function_fundamental_state"): primary,
            self.mint_iri(ont, "term_staterole_primary_state"): primary,
            self.mint_iri(ont, "term_staterole_secondary_state"): secondary,
        }
        changed = False
        for graph in self.dataset.graphs():
            for old, new in rewrites.items():
                for s, p, _o in list(
                        graph.triples((None, PROMO["axisValue"], old))):
                    graph.remove((s, p, old))
                    graph.add((s, p, new))
                    changed = True
        if changed:
            self.mark_dirty()

    # §29 configuration-space kernel: variable frag → local names of
    # the lattice equations migrating with it.  Everything else linked
    # from the record — application closures (``E_mu_ideal``, the
    # caloric ``E_86``) and the dynamic determination forms
    # (``E_51``/``E_H`` integrators over the rate variables) — stays
    # behind in the library, anchored to the migrated IRIs.
    CONFIG_SPACE_KERNEL = (
        ("V_6",  ()),          # n — fundamental leaf
        ("V_23", ()),          # V — fundamental leaf
        ("V_10", ("E_2",)),    # p_term := −ParDiff(U, V)
        ("V_35", ("E_5",)),    # chemPot := ParDiff(U, n)
        ("V_45", ("E_18",)),   # H := U + p_term·V
        ("V_46", ("E_19",)),   # A := U − T·S
        ("V_47", ("E_20",)),   # G := U + p_term·V − T·S
    )

    def _migrate_config_space_kernel(self) -> None:
        """§29 (ruled 2026-12-15): move the configuration-space kernel
        into the ontology floor.

        The quantities of the fundamental relation and their
        Legendre-lattice definitions are universal theory structure,
        not application content — their home is the floor beside
        ``U``/``S``/``T``.  Variable records and lattice equations
        (with their canonical expression trees) relocate from the
        library graph to the ontology graph; IRIs re-home
        ``library#X`` → ``ontology#X`` preserving digits (``E_2`` is
        already ontology-namespaced — a pure relocation).

        Alternatives that are not universal theory stay behind in the
        library anchored to the migrated IRIs (R-DATA-24): application
        closures referencing material properties or fitted constants,
        and the dynamic determination forms referencing rate
        variables.  Their ``hasEquation`` links re-attach as sparse
        anchor triples on the new IRIs in the library graph.

        References follow everywhere outside frozen graphs — object
        position, subject position in foreign graphs (sparse anchors),
        and literal tokens (``incidenceList``, ``aliases.global_ID``)
        — the ``_migrate_variable_iris_keyed`` pattern.  Idempotent:
        once the library carries no kernel variable records, there is
        nothing to move."""
        lib_iri = "https://w3id.org/promo/library"
        ont_iri = str(self.ONTOLOGY_GRAPH_IRI)
        lib = self.dataset.graph(URIRef(lib_iri))
        ont = self.ontology_graph
        if not len(lib) or self.is_frozen(lib):
            return

        moves: Dict[str, str] = {}
        relocating: List[URIRef] = []     # subjects moving to the floor
        migrating_eqs: set = set()        # lattice equation IRIs (str)
        for vfrag, eq_locals in self.CONFIG_SPACE_KERNEL:
            old_v = URIRef(f"{lib_iri}#{vfrag}")
            if (old_v, RDF.type, PROMO["Variable"]) not in lib:
                continue   # migrated already, or never existed
            moves[str(old_v)] = f"{ont_iri}#{vfrag}"
            relocating.append(old_v)
            for eq in list(lib.objects(old_v, PROMO["hasEquation"])):
                if str(eq).rsplit("#", 1)[-1] not in eq_locals:
                    continue
                relocating.append(eq)
                migrating_eqs.add(str(eq))
                if str(eq).startswith(lib_iri + "#"):
                    moves[str(eq)] = f"{ont_iri}#{str(eq).rsplit('#', 1)[-1]}"
        if not moves:
            return

        def rewire(iri: str) -> Optional[str]:
            """Exact re-home, plus slash-subresources (``<eq>/expression``)."""
            if iri in moves:
                return moves[iri]
            for old, new in moves.items():
                if iri.startswith(old + "/"):
                    return new + iri[len(old):]
            return None

        def closure(host: Graph, root: URIRef) -> List:
            """The subject plus its structural descendants: blank nodes
            and ``promo:Expression``-typed subresources.  Variable and
            index leaf IRIs are references, never structure."""
            seen: List = []
            frontier = [root]
            while frontier:
                node = frontier.pop()
                if node in seen:
                    continue
                seen.append(node)
                for _s, _p, o in host.triples((node, None, None)):
                    if isinstance(o, BNode):
                        frontier.append(o)
                    elif (isinstance(o, URIRef)
                          and (o, RDF.type, PROMO["Expression"]) in host):
                        frontier.append(o)
            return seen

        anchors: List = []   # (new variable IRI, stay-behind equation)
        for subject in relocating:
            for node in closure(lib, subject):
                for s, p, o in list(lib.triples((node, None, None))):
                    lib.remove((s, p, o))
                    if (p == PROMO["hasEquation"]
                            and isinstance(o, URIRef)
                            and str(o) not in migrating_eqs
                            and node == subject):
                        # Stay-behind alternative: the link re-attaches
                        # as an anchor triple in the library, never as
                        # a floor reference to library content.
                        anchors.append((URIRef(moves[str(subject)]), o))
                        continue
                    ns = s
                    if isinstance(s, URIRef):
                        rewired = rewire(str(s))
                        if rewired is not None:
                            ns = URIRef(rewired)
                    no = o
                    if isinstance(o, URIRef):
                        rewired = rewire(str(o))
                        if rewired is not None:
                            no = URIRef(rewired)
                    ont.add((ns, p, no))
        for new_v, eq in anchors:
            # R-DATA-24 sparse anchor shape: typed Variable, nothing
            # else — untyped subjects never surface in variable
            # loading, silently dropping the alternatives.
            lib.add((new_v, RDF.type, PROMO["Variable"]))
            lib.add((new_v, PROMO["hasEquation"], eq))

        # References follow everywhere: subject/object positions in any
        # graph (sparse anchors, assignment port links, expression
        # leaves) and IRI tokens inside literals (incidenceList,
        # aliases.global_ID).
        token_re = re.compile(
            "(" + "|".join(
                re.escape(o) for o in sorted(moves, key=len,
                                             reverse=True)) + ")"
            + r"(?![\w./-])")
        for g in list(self.dataset.contexts()):
            if not len(g) or self.is_frozen(g):
                continue
            for s0, p0, o0 in list(g):
                s, o = s0, o0
                if isinstance(s0, URIRef):
                    rewired = rewire(str(s0))
                    if rewired is not None:
                        s = URIRef(rewired)
                if isinstance(o0, URIRef):
                    rewired = rewire(str(o0))
                    if rewired is not None:
                        o = URIRef(rewired)
                elif isinstance(o0, Literal):
                    text = token_re.sub(lambda m: moves[m.group(1)],
                                        str(o0))
                    if text != str(o0):
                        o = Literal(text)
                if s is not s0 or o is not o0:
                    g.remove((s0, p0, o0))
                    g.add((s, p0, o))
        self.mark_dirty()

    def _heal_anchor_typing(self) -> None:
        """Sparse alternative anchors (R-DATA-24) must be typed
        ``promo:Variable``: untyped subjects never surface in variable
        loading, so their equation alternatives silently drop out of
        every merged record.  Type any subject that carries
        ``promo:hasEquation`` links — the predicate is the
        variable-to-equation link, so its subject is a variable by
        meaning.  Idempotent; repairs data written before the
        migration typed its own anchors."""
        changed = False
        for g in list(self.dataset.contexts()):
            if not len(g) or self.is_frozen(g):
                continue
            for s in set(g.subjects(PROMO["hasEquation"], None)):
                if (s, RDF.type, PROMO["Variable"]) not in g:
                    g.add((s, RDF.type, PROMO["Variable"]))
                    changed = True
        if changed:
            self.mark_dirty()

    def _seed_configuration_space(self) -> None:
        """§29: seed the relational configuration-space facts —
        conjugate pairs and natural coordinates — as floor content.

        The pairs are the theory's intrinsic inventory structure:
        ``(T,S)``, ``(p,V)``, per-species ``(μ,n)`` — asserted both
        directions (RDFS has no inverse).  Natural coordinates record
        each potential's home chart: ``U(S,V,n)``, ``H(S,p,n)``,
        ``A(T,V,n)``, ``G(T,p,n)``.  Membership is derivable, never a
        type claim — no marker classes.

        Facts seed only when every referent is present in the floor —
        a fresh store without the kernel carries no dangling claims —
        and re-seed after deletion (floor facts are not user content).
        Idempotent."""
        ont = self.ontology_graph
        base = str(self.ONTOLOGY_GRAPH_IRI)

        def v(frag: str) -> URIRef:
            return URIRef(f"{base}#{frag}")

        def present(node: URIRef) -> bool:
            return (node, RDF.type, PROMO["Variable"]) in ont

        changed = False
        for a, b in (("V_9", "V_7"),    # T ↔ S
                     ("V_10", "V_23"),  # p ↔ V
                     ("V_35", "V_6")):  # μ ↔ n (species-diagonal)
            va, vb = v(a), v(b)
            if not (present(va) and present(vb)):
                continue
            for x, y in ((va, vb), (vb, va)):
                if (x, PROMO["conjugateTo"], y) not in ont:
                    ont.add((x, PROMO["conjugateTo"], y))
                    changed = True
        coordinates = {
            "V_5":  ("V_7", "V_23", "V_6"),   # U: S, V, n
            "V_45": ("V_7", "V_10", "V_6"),   # H: S, p, n
            "V_46": ("V_9", "V_23", "V_6"),   # A: T, V, n
            "V_47": ("V_9", "V_10", "V_6"),   # G: T, p, n
        }
        for pot, coords in coordinates.items():
            vp = v(pot)
            if not present(vp):
                continue
            for c in coords:
                vc = v(c)
                if not present(vc):
                    continue
                if (vp, PROMO["naturalCoordinate"], vc) not in ont:
                    ont.add((vp, PROMO["naturalCoordinate"], vc))
                    changed = True
        if changed:
            self.mark_dirty()

    def _migrate_product_operators(self) -> None:
        """§40: rewrite stored product-operator spellings.

        ``a . b`` (elementwise) → ``a * b`` and ``a * b`` (legacy
        contraction) → ``reduceSum(a * b, i)`` where ``i`` is the
        operands' shared index, recomputed from the declared index
        structures.  Canonical ``rhsExpression`` trees are authoritative
        and rewritten semantically (``ReduceProduct`` → ``SumOverIndex``
        wrapping an ``IndexPreservingProduct``); their ``promo:rhs``
        cache is regenerated.  Literal-only equations are re-parsed
        under the legacy table, transformed, and re-printed.

        Equations that cannot be mapped mechanically — a legacy ``*``
        whose operands do not share exactly one index, or text that
        fails the legacy parse — are left untouched and logged; they
        were never checkable anyway.  Idempotent: post-migration data
        contains neither the ``.`` infix nor ``ReduceProduct`` ops.
        """
        import logging

        from backend.equation.canonical import to_source
        from backend.equation.canonical_rdf import (
            RHS_EXPRESSION,
            attach_rhs_expression,
            read_rhs_expression,
        )
        from backend.equation.checker import check
        from backend.equation.codegen import render
        from backend.equation.compile_space import CompileSpace
        from backend.equation.errors import VarError
        from backend.equation.migrate_products import (
            MigrationAnomaly,
            rewrite_canonical,
            rewrite_literal,
        )
        from backend.equation.parser import ParseError, parse
        from backend.equation.syntax import Var
        from backend.ontology.rdf_context import RdfContext

        log = logging.getLogger(__name__)
        changed = False
        for graph in self.dataset.graphs():
            equations = [
                e for e in graph.subjects(RDF.type, PROMO["Equation"])
                if graph.value(e, PROMO["rhs"]) is not None
                or graph.value(e, RHS_EXPRESSION) is not None
            ]
            if not equations:
                continue
            context = RdfContext(
                self, graph_iris=self.resolution_scope(graph.identifier))
            for equation in equations:
                owner = graph.value(None, PROMO["hasEquation"], equation)
                variable = (
                    context.variables().get(str(owner))
                    if owner is not None else None)
                if variable is None:
                    continue
                network = str(
                    graph.value(equation, PROMO["network"])
                    or variable.network)
                space = CompileSpace(
                    context.variables(),
                    context.indices(),
                    variable_definition_network=variable.network,
                    expression_definition_network=network,
                    accessible_networks=context.accessible_networks(network),
                    network_tree=context.tree(),
                )
                try:
                    canonical = read_rhs_expression(graph, equation)
                except Exception:
                    canonical = None
                literal = graph.value(equation, PROMO["rhs"])

                if canonical is not None:
                    try:
                        new_canonical, touched = rewrite_canonical(
                            canonical, space)
                        source = to_source(new_canonical, space)
                    except (MigrationAnomaly, VarError) as exc:
                        log.warning(
                            "§40 migration skipped %s: %s", equation, exc)
                        continue
                    if touched:
                        attach_rhs_expression(
                            graph, equation, new_canonical,
                            URIRef("%s/expression" % equation))
                    if touched or source != str(literal or ""):
                        graph.set(
                            (equation, PROMO["rhs"], Literal(source)))
                        try:
                            checked = check(
                                parse(source), space, Var(variable.label))
                            graph.set((
                                equation, PROMO["rhsLatex"],
                                Literal(render(checked, space, "latex"))))
                        except (ParseError, VarError):
                            pass
                        changed = True
                elif literal is not None:
                    try:
                        source, touched = rewrite_literal(
                            str(literal), space)
                    except (ParseError, MigrationAnomaly) as exc:
                        log.warning(
                            "§40 migration skipped %s: %s", equation, exc)
                        continue
                    if touched:
                        graph.set(
                            (equation, PROMO["rhs"], Literal(source)))
                        changed = True
        if changed:
            self.mark_dirty()

    def _migrate_canonical_rhs(self) -> None:
        """Persist semantic RHS trees for equations that only have source text.

        Migration is deliberately best-effort: an equation that cannot be
        checked in its graph's resolution scope keeps its literal ``promo:rhs``
        untouched and can be migrated later once its context is valid.
        """
        from backend.equation.canonical import from_checked, to_source
        from backend.equation.canonical_rdf import (
            RHS_EXPRESSION,
            attach_rhs_expression,
        )
        from backend.equation.checker import check
        from backend.equation.codegen import render
        from backend.equation.compile_space import CompileSpace
        from backend.equation.errors import VarError
        from backend.equation.parser import ParseError, parse
        from backend.equation.syntax import Var
        from backend.ontology.rdf_context import RdfContext

        changed = False
        for graph in self.dataset.graphs():
            equations = [
                equation
                for equation in graph.subjects(RDF.type, PROMO["Equation"])
                if graph.value(equation, PROMO["rhs"]) is not None
                and graph.value(equation, RHS_EXPRESSION) is None
            ]
            if not equations:
                continue

            context = RdfContext(
                self,
                graph_iris=self.resolution_scope(graph.identifier),
            )
            for equation in equations:
                owner = graph.value(None, PROMO["hasEquation"], equation)
                variable = (
                    context.variables().get(str(owner))
                    if owner is not None else None
                )
                if variable is None:
                    continue
                network = str(
                    graph.value(equation, PROMO["network"])
                    or variable.network
                )
                space = CompileSpace(
                    context.variables(),
                    context.indices(),
                    variable_definition_network=variable.network,
                    expression_definition_network=network,
                    accessible_networks=context.accessible_networks(network),
                    network_tree=context.tree(),
                )
                try:
                    checked = check(
                        parse(str(graph.value(equation, PROMO["rhs"]))),
                        space,
                        Var(variable.label),
                    )
                    canonical = from_checked(checked, space)
                    latex = render(checked, space, "latex")
                    source = to_source(canonical, space)
                except (ParseError, VarError):
                    continue

                attach_rhs_expression(
                    graph,
                    equation,
                    canonical,
                    URIRef("%s/expression" % equation),
                )
                graph.set((equation, PROMO["rhs"], Literal(source)))
                graph.set((
                    equation,
                    PROMO["incidenceList"],
                    Literal(json.dumps(sorted(checked.incidence))),
                ))
                graph.set((equation, PROMO["rhsLatex"], Literal(latex)))
                changed = True
        if changed:
            self.mark_dirty()

    def _line_key(self, g: Graph) -> URIRef:
        """The artefact line a graph belongs to: itself, or its
        ``versionOf`` target for frozen version graphs."""
        base = g.value(g.identifier, PROMO["versionOf"])
        return URIRef(str(base)) if base is not None else g.identifier

    @staticmethod
    def _line_filename(line_iri: URIRef, taken: set) -> str:
        """Filesystem name for a line: the IRI's last segment, with a
        deterministic hash suffix when two lines slug alike."""
        text = str(line_iri)
        seg = text.rstrip("/").rsplit("#", 1)[-1].rsplit("/", 1)[-1]
        slug = re.sub(r"[^A-Za-z0-9._-]+", "_", seg).strip("_") \
            or "graph"
        name = f"{slug}.trig"
        if name in taken:
            digest = hashlib.sha1(text.encode()).hexdigest()[:6]
            name = f"{slug}-{digest}.trig"
        taken.add(name)
        return name

    def save(self, filename: Optional[str] = None) -> Path:
        """Serialise the dataset — one ``.trig`` per artefact line.

        A line file holds the draft graph plus its frozen version
        graphs ("the file is the history"); the core ontology line
        keeps the tracked ``ontology.trig`` name.  ``filename``
        selects the legacy whole-dataset single-file form (explicit
        export only).  Returns the data directory (fan-out) or the
        written file (single-file).
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if filename:
            path = self.data_dir / filename
            self.dataset.serialize(str(path), format="trig")
            self.dirty = False
            self.last_saved = datetime.datetime.now(datetime.timezone.utc)
            return path

        default_id = self.dataset.default_graph.identifier
        lines: Dict[URIRef, List[Graph]] = {}
        for g in self.dataset.graphs():
            if not len(g) or g.identifier == default_id:
                continue
            lines.setdefault(self._line_key(g), []).append(g)

        # Default-graph triples (e.g. a hand-edited file's unnamed
        # block) ride along in the ontology line file so they
        # round-trip back into the default graph.
        default = self.dataset.default_graph
        default_home = (
            self.ONTOLOGY_GRAPH_IRI if self.ONTOLOGY_GRAPH_IRI in lines
            else (sorted(lines, key=str)[0] if lines else None))

        written: set = set()
        for line_iri in sorted(lines, key=str):
            out = Dataset()
            for pfx, ns in self.dataset.namespaces():
                out.bind(pfx, ns)
            for g in lines[line_iri]:
                og = out.graph(g.identifier)
                for t in g:
                    og.add(t)
            if len(default) and line_iri == default_home:
                for t in default:
                    out.default_graph.add(t)
            name = self._line_filename(line_iri, written)
            out.serialize(str(self.data_dir / name), format="trig")
            written.add(name)

        # Remove files whose line no longer exists (renamed IRIs).
        if written:
            for stale in self.data_dir.glob("*.trig"):
                if stale.name not in written:
                    stale.unlink()

        self.dirty = False
        self.last_saved = datetime.datetime.now(datetime.timezone.utc)
        return self.data_dir

    def mark_dirty(self) -> None:
        """Flag the dataset as having unsaved changes."""
        self.dirty = True
