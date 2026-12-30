"""Model instantiation (design doc §19).

Pure-Python mechanics, no rdflib/FastAPI deps — the service layer
adapts store graphs into the plain structures this module consumes.

Instantiation binds a model artefact (topology) to behaviour
assignments (per entity type) and produces the assembled equation-set
report:

- **Index element sets** — ``N`` = model nodes, ``A`` = token-flow
  arcs, each arc sub-index = its member arcs, and per entity type the
  node subset ``N_T``.
- **Variable bindings** — every variable referenced by an entity
  type's assignment gets a binding kind:

  - ``incidence`` — a ``constant``-class variable indexed ``[node,
    arc]`` binds to the numeric ``F`` matrix for its arc index (base
    ``A`` or sub-index).  The class guard keeps the structural rule
    honest: graphs map into incidence matrices, and a ``[N,A]``-shaped
    *data* variable (should one ever appear) binds as ``local``
    instead of silently taking the ``F`` matrix;
  - ``constant``  — pre-bound ``promo:value`` (universal constants),
    one global instance;
  - ``parameter`` — marked to-be-instantiated or a bound-value class;
  - ``port``      — external input, resolved per contact across an
    arc to a peer variable.  Candidates are the peer's defined vars
    carrying a comparable token, minus the unflagged state (the
    accumulation stays internal — §14); ``port_variable`` marks the
    state as exportable and disambiguates among several candidates
    (flag = override, not gate);
  - ``local``     — state/defined vars, index structures mapped to
    element sets (node index → the type's nodes, arc index → member
    arcs incident on the type's nodes; non-topological indices such
    as species stay symbolic).

- **Port resolution** — a port variable carrying token τ binds
  through an incident arc to the peer node's *defined* variable
  (sequence lhs ∪ state) with a comparable token (shared
  ``promo:parent`` ancestry).  ``tokenKind`` pre-filters carriers
  (conserved → token-flow arcs, reference → reference arcs).
  Arc-indexed peer vars bind at the arc element; node-indexed at the
  peer node.  One candidate → ``bound``; zero → ``unbound``; several
  → ``ambiguous``.

Unresolved indices and unbound/ambiguous ports are reported as
problems, never silently dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.equation.compile_space import BOUND_KINDS

from backend.behaviour.closure import (
    EquationInfo as ClosureEqInfo,
    Selection,
    resolve_definitions)

from .distribute import SpeciesDistribution
from .resolver import (
    ArcInfo,
    ArcMembership,
    NodeInfo,
    SubIndexInfo,
    ancestors,
)

#: Carriers that participate in conservation (mirrors resolver/fbuilder).
_TOKEN_FLOW = (None, "token-flow")

#: tokenKind → arc carrier it may ride on.
_TOKEN_KIND_CARRIER = {"conserved": "token-flow", "reference": "reference"}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass
class VarInfo:
    """The slice of a variable the builder needs."""

    iri: str
    label: str = ""
    internal_id: Optional[str] = None
    index_structures: List[str] = field(default_factory=list)
    tokens: List[str] = field(default_factory=list)
    value: Optional[str] = None
    var_class: str = ""                    # derived kind tag (§24)
    port_variable: bool = False
    #: classified ``function:effort`` (§32 drives pairing) — an effort
    #: port reads the conjugate potential from the contact's peer.
    effort: bool = False
    #: classified ``function:flow`` (§43) — a through-flow lives on
    #: the arc by nature and is exportable across the contact without
    #: an explicit flag; ``port_variable`` remains the override for
    #: non-flow exports.
    flow: bool = False
    #: R-DATA-15 opaque tabled surface: ``{"axes": [...], "values":
    #: [...], "method": <iri>}`` or None.  A tabled variable has no
    #: defining equation; its value is the interpolant at the axis
    #: arguments, evaluated inside derivative() at the use site.
    table: Optional[Dict[str, Any]] = None

    @property
    def exportable(self) -> bool:
        """Peer-readable across a contact: flagged or ``function:flow``."""
        return self.port_variable or self.flow


@dataclass
class EqInfo:
    """The slice of an equation the builder needs."""

    iri: str
    lhs: str
    inputs: List[str] = field(default_factory=list)  # incidence_list
    internal_id: Optional[str] = None
    rhs: str = ""                         # expression text (codegen)
    equation_class: Optional[str] = None  # promo:equationClass IRI/label
    #: The network the equation was authored in — bare labels in the
    #: stored ``rhs`` text are scope-relative to it, so the emit-time
    #: re-parse must run with it as the expression network.
    network: str = ""


@dataclass
class AssignmentInfo:
    """A behaviour assignment for one entity type (§13 artefact)."""

    entity_type: str
    sequence: List[str] = field(default_factory=list)   # equation IRIs
    base_equation: Optional[str] = None
    #: state vars — one per conserved content on the entity
    #: (mass, momentum, energy…); multi-valued since a lumped
    #: entity conserves several at once
    state_variables: List[str] = field(default_factory=list)
    instantiated: List[str] = field(default_factory=list)
    ports: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)    # §21 sinks
    closed: bool = False


@dataclass
class IndexInfo:
    """An index with its source kind (raw ``promo:indexClass``)."""

    iri: str
    source: str = ""                    # "node" | "arc" | "token" | …
    sub_index_of: Optional[str] = None
    short_name: str = ""
    #: ``promo:elements`` — literal element set on fixed indices
    #: (component axis ``{x,y,z}``); topological indices leave empty.
    elements: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


@dataclass
class VarBinding:
    """One variable's binding within an entity-type instantiation."""

    var: str
    role: str                           # state|defined|port|parameter|input
    binding: str                        # local|port|parameter|constant|incidence
    instance: str
    indices: Dict[str, Optional[List[str]]] = field(default_factory=dict)
    matrix: Optional[str] = None        # incidence: arc index IRI
    value: Optional[str] = None         # constant: pre-bound value
    #: §22 Option A — the occurrence path this binding lives in
    #: (``""`` = host artefact).  Two occurrences of one submodel
    #: yield two bindings of the same var IRI.
    occurrence: str = ""
    #: R-DATA-15 surface bindings: the table payload (axes/values/
    #: method) the emitter splices into the export bundle.
    table: Optional[Dict[str, Any]] = None


@dataclass
class EqBinding:
    """One equation in the instantiated computation sequence."""

    equation: str
    lhs: str                            # variable IRI
    inputs: List[str] = field(default_factory=list)
    constraint: bool = False
    #: §63 inversion resolution: when the equation cannot claim its
    #: lhs (integrator-owned or already defined) and exactly one
    #: incidence variable is otherwise undetermined, it determines
    #: THAT variable non-causally — the degenerate inverse box.  The
    #: residual reads the pinned lhs; the unknown is this target.
    inversion_target: Optional[str] = None


@dataclass
class EntityInstantiation:
    """The instantiated equation set for one entity type *in one
    occurrence* — the use site is the unit of instantiation (§22
    Option A): two occurrences of one submodel yield two
    ``EntityInstantiation``s of the same entity type with disjoint
    node sets and variable instances."""

    entity_type: str
    nodes: List[str] = field(default_factory=list)
    #: §22 occurrence path owning this instance — ``""`` = the host
    #: artefact's own content, else ``{graph}/Composite_k/…``.
    occurrence: str = ""
    has_assignment: bool = False
    closed: bool = False
    state_variables: List[str] = field(default_factory=list)
    #: §21 output sinks — defined vars computed for observation;
    #: codegen exposes them on the output channel.
    outputs: List[str] = field(default_factory=list)
    variables: List[VarBinding] = field(default_factory=list)
    equations: List[EqBinding] = field(default_factory=list)
    #: ``initialise``-class equations on this type's bound variables —
    #: the t=0 layer, gathered by class (never via the assignment
    #: sequence, which is the runtime layer only).
    initial_equations: List[EqBinding] = field(default_factory=list)


@dataclass
class PortBinding:
    """Resolution of one port variable on one model node."""

    node: str
    var: str
    status: str                         # bound|unbound|ambiguous
    arc: Optional[str] = None
    peer_node: Optional[str] = None
    peer_var: Optional[str] = None
    element: Optional[str] = None       # arc or node IRI the peer var binds at
    candidates: List[Tuple[str, str, str]] = field(default_factory=list)


@dataclass
class Problem:
    kind: str
    message: str
    node: Optional[str] = None
    var: Optional[str] = None
    entity_type: Optional[str] = None


@dataclass
class Instantiation:
    """The assembled model equation-set report."""

    indices: Dict[str, List[str]] = field(default_factory=dict)
    entity_types: List[EntityInstantiation] = field(default_factory=list)
    ports: List[PortBinding] = field(default_factory=list)
    problems: List[Problem] = field(default_factory=list)
    #: §41 X↔C — node IRI → declared ``promo:alignedComponent`` (a
    #: component-axis element name).  plan.py reads it when filling
    #: ``e_align`` tables; empty when nothing declares placement.
    node_alignments: Dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def is_initialise_class(cls: Optional[str]) -> bool:
    """Equation-class check tolerant of IRI and legacy label forms."""
    return bool(cls) and (
        cls == "initialise" or cls.endswith("#eqclass_initialise"))


def _frag(iri: str) -> str:
    return iri.split("#")[-1].split("/")[-1]


def _arc_like(idx: Optional[IndexInfo],
              indices: Dict[str, IndexInfo],
              seen: Optional[Set[str]] = None) -> bool:
    """True iff the index enumerates arcs (source ``arc`` or a
    sub-index chain that bottoms out at an arc index)."""
    seen = seen or set()
    while idx is not None and idx.iri not in seen:
        if idx.source == "arc":
            return True
        seen.add(idx.iri)
        idx = indices.get(idx.sub_index_of or "")
    return False


def _node_like(idx: Optional[IndexInfo],
               indices: Dict[str, IndexInfo],
               seen: Optional[Set[str]] = None) -> bool:
    seen = seen or set()
    while idx is not None and idx.iri not in seen:
        if idx.source == "node":
            return True
        seen.add(idx.iri)
        idx = indices.get(idx.sub_index_of or "")
    return False


def readable_vars(asg: AssignmentInfo,
                  equations: Dict[str, EqInfo]) -> Set[str]:
    """An entity type's readable/exportable variables: equation-defined
    lhs, the state variable, and instantiated vars — a port reads a
    value, and an instantiated var has one (it is bound data, not a
    hidden internal).  Shared by the builder's peer resolution and the
    connect-time port-satisfaction adjudicator."""
    out: Set[str] = set()
    if asg.state_variables:
        out.update(asg.state_variables)
    out.update(asg.instantiated)
    for eq_iri in asg.sequence:
        eq = equations.get(eq_iri)
        if eq is not None:
            out.add(eq.lhs)
    return out


def _comparable(t1: str, t2: str, token_parents: Dict[str, str]) -> bool:
    """Token comparability: shared ``promo:parent`` ancestry (either
    direction — a plain ``signal`` var matches ``observation`` and
    ``manipulation`` arcs, §14)."""
    return (t2 in ancestors(t1, token_parents)
            or t1 in ancestors(t2, token_parents))


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------


def build(nodes: Dict[str, NodeInfo],
          arcs: Dict[str, ArcInfo],
          memberships: List[ArcMembership],
          sub_indices: Dict[str, SubIndexInfo],
          indices: Dict[str, IndexInfo],
          assignments: Dict[str, AssignmentInfo],
          variables: Dict[str, VarInfo],
          equations: Dict[str, EqInfo],
          token_parents: Dict[str, str],
          token_kinds: Dict[str, str],
          species: Optional[SpeciesDistribution] = None,
          species_index: Optional[str] = None,
          reaction_index: Optional[str] = None,
          temporal_types: Optional[Dict[str, str]] = None,
          parents: Optional[Dict[str, str]] = None,
          occurrence_paths: Optional[List[str]] = None,
          drives: Optional[Dict[str, Set[str]]] = None,
          time_integrals: Optional[Set[str]] = None,
          ) -> Instantiation:
    """Assemble the instantiated equation set for a model.

    ``memberships``/``sub_indices`` are the §16 resolver output;
    ``assignments`` maps entity-type IRI → §13 assignment artefact;
    ``variables``/``equations`` come from the var/expr scope;
    ``token_parents``/``token_kinds`` describe the token taxonomy.
    ``temporal_types`` maps entity-type IRI → ``temporalType``
    literal — an ``event-dynamic`` entity is distributed over its
    boundary, so its port-connected vars bind the contact arcs
    under the covering mechanism sub-index (§32).
    ``parents`` is the entity-type ``promo:parent`` chain, used to
    pick the covering sub-index nearest the entity's own type.
    ``species``/``species_index`` are the §20 distribution output and
    the species index IRI — when present, a species index binds to the
    union of species over the variable's topological extent.
    ``reaction_index`` is the ``Q`` index IRI — it binds to the union
    of *active* reactions (reactants present at the fixpoint) over the
    type's nodes; reactions are node-hosted, so the extent is always
    the node set.
    ``occurrence_paths`` — the §22 referenced-composite path prefixes;
    each node belongs to the longest path prefixing its IRI (``""``
    = host).  Entity types split per occurrence: bindings, fix marks
    and bound element sets stay occurrence-local, so two uses of one
    submodel are two physical instances.
    """
    report = Instantiation()
    problems = report.problems

    # -- topology -----------------------------------------------------------
    node_set = sorted(nodes)
    token_flow_arcs = sorted(
        m.arc for m in memberships if m.carrier in _TOKEN_FLOW)
    members: Dict[str, List[str]] = {}
    for m in memberships:
        for si in m.sub_indices:
            members.setdefault(si, []).append(m.arc)
    for v in members.values():
        v.sort()

    # Incident arcs per node (contact = either end, direction-free).
    incident: Dict[str, List[str]] = {n: [] for n in node_set}
    for a in arcs.values():
        for end in (a.source, a.target):
            if end in incident:
                incident[end].append(a.iri)
    for v in incident.values():
        v.sort()

    # Index element sets: node index, base arc index, sub-indices.
    node_index = next((i.iri for i in indices.values()
                       if i.source == "node" and not i.sub_index_of), None)
    base_arc_index = next((i.iri for i in indices.values()
                           if i.source == "arc" and not i.sub_index_of),
                          None)
    # §41: the reference coordinate — arc-*like* (sub_index_of the
    # base arc index) but distinguished by its ``coordinate``
    # source.  Port vars in an event-dynamic scope bind their
    # node-like declared index to it rather than to a mechanism
    # sub-index: the contacts ARE the coordinate elements.
    coordinate_index = next((i.iri for i in indices.values()
                             if i.source == "coordinate"), None)
    # §41: the component axis — a *fixed* index whose literal element
    # set (promo:elements) names the spatial basis {x,y,z}.
    component_index = next((i.iri for i in indices.values()
                            if i.source == "component"), None)
    if node_index:
        report.indices[node_index] = node_set
    if base_arc_index:
        report.indices[base_arc_index] = token_flow_arcs
    for si in sorted(sub_indices.values(), key=lambda s: s.iri):
        report.indices[si.iri] = members.get(si.iri, [])
    # Fixed indices declare their element set on the record
    # (``promo:elements``) — e.g. the component axis {x,y,z}.
    for i in indices.values():
        if i.elements:
            report.indices[i.iri] = list(i.elements)

    # §41 X↔C placement: pass through declared alignments for the
    # e_align binding (demand-driven — an absent declaration is inert
    # until a constant [X,C] var binds in the entity's set).
    report.node_alignments = {
        n: nodes[n].alignment for n in node_set if nodes[n].alignment}

    # -- group nodes by (entity type, occurrence) ---------------------------
    # §22 Option A: a node's owning occurrence is the longest path
    # prefixing its IRI; the host's own nodes own "".  Each
    # (occurrence, entity type) pair instantiates independently.
    occ_paths = sorted((p for p in (occurrence_paths or []) if p),
                       key=len, reverse=True)

    def node_occurrence(n: str) -> str:
        for p in occ_paths:
            if n.startswith(p):
                return p
        return ""

    type_nodes: Dict[Tuple[str, str], List[str]] = {}
    for n in node_set:
        et = nodes[n].entity_type
        if not et:
            problems.append(Problem(
                kind="untyped-node",
                message=f"model node {_frag(n)} has no entity type",
                node=n))
            continue
        type_nodes.setdefault((node_occurrence(n), et), []).append(n)

    def arc_elements(idx_iri: str, type_node_set: Set[str],
                     ) -> Optional[List[str]]:
        """Element set for an arc-like symbolic index on entity type T:
        member arcs incident on T's nodes."""
        if idx_iri in sub_indices:
            pool = members.get(idx_iri, [])
        elif idx_iri == base_arc_index:
            pool = token_flow_arcs
        elif _arc_like(indices.get(idx_iri), indices):
            pool = token_flow_arcs
        else:
            return None
        return sorted(a for a in pool
                      if arcs[a].source in type_node_set
                      or arcs[a].target in type_node_set)

    def index_elements(idx_iri: str, type_node_set: Set[str],
                       t_nodes: List[str]) -> Optional[List[str]]:
        idx = indices.get(idx_iri)
        if idx is not None and idx.elements:
            # Literal element set (``promo:elements``) — fixed axes
            # bind their declared elements regardless of topology.
            return list(idx.elements)
        if _node_like(idx, indices):
            return list(t_nodes)
        return arc_elements(idx_iri, type_node_set)

    def contact_arc_domain(et: str, t_set: Set[str],
                           ) -> Tuple[Optional[str], List[str], bool]:
        """§32 B' port domain for an event-dynamic entity: the
        contact slots of a node-declared port var are the incident
        token-flow ARCS (the contact IS the arc — the peer-node
        extent was the §31 interim).  Returns the covering
        mechanism sub-index IRI, the bound arc list, and an
        ``ambiguous`` flag.

        The covering sub-index is the one whose ``selector`` is
        NEAREST the entity's own type along the ``promo:parent``
        chain — a convection transport's contacts bind under
        ``A_conv``.  Several
        sub-indices covering at equal selector distance means the
        entity hosts several mechanisms and no var↔mechanism
        pairing exists yet (§32 stage-2) — reported upstream.
        ``None`` index = no mechanism sub-index covers the
        contacts (also reported upstream)."""
        contact = sorted(
            {a for n in t_set for a in incident.get(n, [])}
            & set(token_flow_arcs))
        if not contact:
            return None, [], False
        covers = [si for si in sub_indices.values()
                  if set(contact) <= set(members.get(si.iri, []))]
        if not covers:
            return None, contact, False

        def _dist(si: SubIndexInfo) -> int:
            """Steps from ``et`` to ``si.selector`` up the parent
            chain — 0 when the sub-index is defined by this very
            mechanism type."""
            d, cur = 0, et
            seen: Set[str] = set()
            while cur is not None and cur not in seen:
                if cur == si.selector:
                    return d
                seen.add(cur)
                cur = (parents or {}).get(cur)
                d += 1
            return len(sub_indices) + 1

        covers.sort(key=lambda si: (
            _dist(si), len(members.get(si.iri, [])), si.iri))
        best = covers[0]
        ambiguous = (len(covers) > 1
                     and _dist(covers[1]) == _dist(best))
        return best.iri, contact, ambiguous

    def species_elements(arc_idx: Optional[str], node_idx: Optional[str],
                         type_node_set: Set[str], t_nodes: List[str]
                         ) -> Optional[List[str]]:
        """§20 species binding: the union of species over the
        variable's topological extent — its nodes if node-indexed, its
        bound arcs if arc-indexed, both if both.  A pure ``[S]`` var
        (no topological index) takes the type's whole species set."""
        if species is None:
            return None
        pool: Set[str] = set()
        if arc_idx is not None:
            for a in (arc_elements(arc_idx, type_node_set) or []):
                pool |= species.arcs.get(a, set())
        if node_idx is not None or arc_idx is None:
            for n in t_nodes:
                pool |= species.nodes.get(n, set())
        return sorted(pool) if pool else None

    def reaction_elements(t_nodes: List[str]) -> Optional[List[str]]:
        """§20 ``Q`` binding: the union of active reactions over the
        type's nodes.  Reactions are node-hosted (``hostsReaction``),
        so the topological extent is always the node set — an
        arc-indexed kinetic variable still draws ``Q`` from nodes."""
        if species is None:
            return None
        pool: Set[str] = set()
        for n in t_nodes:
            pool |= species.reactions.get(n, set())
        return sorted(pool) if pool else None

    # -- per (occurrence, entity type) ------------------------------------------
    for occ, et in sorted(type_nodes):
        t_nodes = sorted(type_nodes[(occ, et)])
        t_set = set(t_nodes)
        inst = EntityInstantiation(entity_type=et, nodes=t_nodes,
                                   occurrence=occ)
        report.entity_types.append(inst)

        asg = assignments.get(et)
        if asg is None:
            problems.append(Problem(
                kind="no-assignment",
                message=f"no behaviour assignment for {_frag(et)}",
                entity_type=et))
            continue
        inst.has_assignment = True
        inst.closed = asg.closed
        inst.state_variables = list(asg.state_variables)
        inst.outputs = list(asg.outputs)
        if not asg.closed:
            problems.append(Problem(
                kind="assignment-open",
                message=f"assignment for {_frag(et)} is not closed",
                entity_type=et))

        # §32 B': an event-dynamic entity's domain is its
        # boundary — a node-declared port var's contact slots are
        # the incident ARCS, bound under the covering mechanism
        # sub-index (A_conv for a convection transport).  The
        # bound index IRI differs from the declared one — the RHS
        # check must run in this binding context (plan.py carries
        # it to the emit-time check).
        port_arc_index: Optional[str] = None
        port_arcs: List[str] = []
        if (temporal_types or {}).get(et) == "event-dynamic":
            port_arc_index, port_arcs, ambiguous = \
                contact_arc_domain(et, t_set)
            if port_arcs and port_arc_index is None:
                problems.append(Problem(
                    kind="port-domain-unresolved",
                    message=f"no arc sub-index covers "
                            f"{_frag(et)}'s contacts — port vars "
                            f"can't be bound-typed (§32)",
                    entity_type=et))
            elif ambiguous:
                problems.append(Problem(
                    kind="port-domain-ambiguous",
                    message=f"{_frag(et)}'s contacts are covered "
                            f"by several mechanism sub-indices at "
                            f"equal depth — port vars need "
                            f"var↔mechanism pairing (§32)",
                    entity_type=et))

        # ADR-008 layer 2 — promo:fix marks on this type's nodes.
        # Bindings are per-entity-type, so a mark only binds cleanly
        # when every node of the type carries it; a partial mark is
        # applied anyway but reported (the unmarked nodes read values
        # too — the report flags the intent gap).
        fix_counts: Dict[str, int] = {}
        for n in t_nodes:
            for v in nodes[n].fixes:
                fix_counts[v] = fix_counts.get(v, 0) + 1
        fixed_vars: Set[str] = set(fix_counts)
        for v_iri, cnt in sorted(fix_counts.items()):
            if cnt < len(t_nodes):
                problems.append(Problem(
                    kind="fix-partial",
                    message=f"{v_iri.rsplit('/', 1)[-1]} is fixed on "
                            f"{cnt} of {len(t_nodes)} {_frag(et)} "
                            f"nodes — the fix applies to the whole "
                            f"type's binding",
                    var=v_iri, entity_type=et))

        defined: Set[str] = set()
        if asg.state_variables:
            defined.update(asg.state_variables)
        eq_seq: List[EqInfo] = []
        # LHSs of equations dropped by a fix — the var is bound, not
        # computed, but must still enter discovery (its only link to
        # the assignment may be that equation).
        fixed_lhs: List[str] = []
        for eq_iri in asg.sequence:
            eq = equations.get(eq_iri)
            if eq is None:
                problems.append(Problem(
                    kind="missing-equation",
                    message=f"assignment references unknown equation "
                            f"{_frag(eq_iri)}",
                    entity_type=et))
                continue
            if eq.lhs in fixed_vars:
                # Fix wins: the variable is bound, not computed — the
                # defining equation drops out of this entity's set.
                problems.append(Problem(
                    kind="fix-conflict",
                    message=f"{eq.lhs.rsplit('/', 1)[-1]} is marked "
                            f"fixed on {_frag(et)} but is defined by "
                            f"{_frag(eq_iri)} — the equation is "
                            f"dropped",
                    var=eq.lhs, entity_type=et))
                fixed_lhs.append(eq.lhs)
                continue
            eq_seq.append(eq)
            defined.add(eq.lhs)
            inst.equations.append(EqBinding(
                equation=eq.iri, lhs=eq.lhs, inputs=list(eq.inputs),
                constraint=(eq.iri == asg.base_equation
                            and eq.lhs in asg.instantiated)))

        # §30 continuity completeness (advisory): the balance's cone
        # must touch every incident token-flow arc — a flow that never
        # enters the state equation is silently unconserved.  Coverage
        # is element-level: any cone input bound over the arc counts
        # (per-mechanism F·f terms, union-index flows, coordinate
        # ports), so alternative balance forms are not flagged.
        base_eq = equations.get(asg.base_equation or "")
        if base_eq is not None \
                and any(q.iri == base_eq.iri for q in eq_seq):
            lhs_of = {q.lhs: q for q in eq_seq}
            cone: Set[str] = {base_eq.iri}
            frontier = list(base_eq.inputs)
            while frontier:
                q = lhs_of.get(frontier.pop())
                if q is not None and q.iri not in cone:
                    cone.add(q.iri)
                    frontier.extend(q.inputs)
            covered: Set[str] = set()
            for qi in cone:
                for v in equations[qi].inputs:
                    var = variables.get(v)
                    if var is None:
                        continue
                    for i in var.index_structures:
                        els = arc_elements(i, t_set)
                        if els:
                            covered.update(els)
            contact = ({a for n in t_nodes for a in incident.get(n, [])}
                       & set(token_flow_arcs))
            for a in sorted(contact - covered):
                problems.append(Problem(
                    kind="flow-uncovered",
                    message=f"{_frag(a)}'s flow never reaches "
                            f"{_frag(et)}'s state equation — "
                            f"unconserved (§30)",
                    node=a, entity_type=et))

        # Variable discovery order: sequence lhs/inputs, then role lists.
        seen: Set[str] = set()
        ordered_vars: List[str] = []
        for eq in eq_seq:
            for v in [eq.lhs] + list(eq.inputs):
                if v not in seen:
                    seen.add(v)
                    ordered_vars.append(v)
        for v in list(asg.state_variables) \
                + list(asg.instantiated) + list(asg.ports) \
                + fixed_lhs:
            if v not in seen:
                seen.add(v)
                ordered_vars.append(v)

        for v_iri in ordered_vars:
            var = variables.get(v_iri)
            if var is None:
                problems.append(Problem(
                    kind="missing-variable",
                    message=f"assignment references unknown variable "
                            f"{_frag(v_iri)}",
                    entity_type=et))
                continue

            # Role within this entity type's assignment.  The
            # sequence is the entity's explicit computation plan: a
            # variable surviving as an equation lhs is COMPUTED here
            # (fixed vars already drop their defining equation — the
            # fix-conflict path — so anything still in ``defined``
            # is meant to be produced, never data).  The class-level
            # BOUND_KINDS fallback only classifies vars the sequence
            # does not define; it must not override the plan — a
            # parameter-classed equation lhs (H, ahq) would otherwise
            # collapse to a data binding, emitting dead par reads in
            # derivative() and stale closure captures in the t0 solve.
            if v_iri in asg.state_variables:
                role = "state"
            elif v_iri in asg.ports:
                role = "port"
            elif v_iri in asg.instantiated:
                role = "parameter"
            elif v_iri in defined:
                role = "defined"
            elif var.table is not None:
                # R-DATA-15 opaque tabled surface — no defining
                # equation can exist; the value is the interpolant,
                # computed inside derivative() at the use site.
                role = "surface"
            elif var.var_class in BOUND_KINDS:
                role = "parameter"
            else:
                role = "input"

            # Binding kind.  A fix mark overrides the class-derived
            # regime: the variable is bound data at this occurrence.
            idx_iris = list(var.index_structures)
            arc_idx = next((i for i in idx_iris
                            if _arc_like(indices.get(i), indices)), None)
            node_idx = next((i for i in idx_iris
                             if _node_like(indices.get(i), indices)), None)
            coord_idx = next((i for i in idx_iris
                              if i == coordinate_index), None)
            if v_iri in fixed_vars:
                binding = "fixed"
                role = "fixed"
            elif arc_idx and node_idx and var.var_class == "constant":
                binding = "incidence"
            elif idx_iris == [coordinate_index] \
                    and var.var_class == "constant":
                # §41 σ[X]: a constant var whose sole index is the
                # reference coordinate binds the direction literal —
                # per-contact signs of the entity's F row (plan.py
                # computes them from the incidence report).
                binding = "direction"
            elif coord_idx is not None and component_index is not None \
                    and component_index in idx_iris \
                    and var.var_class == "constant":
                # §41 X↔C seam: a constant var indexed [X,C] is the
                # alignment vector — per-contact unit component of the
                # entity's declared promo:alignedComponent (plan.py
                # reads the node's literal via node_alignments).
                binding = "alignment"
            elif var.value is not None:
                binding = "constant"
            elif var.table is not None and role == "surface":
                binding = "surface"
            elif role == "parameter":
                binding = "parameter"
            elif role == "port":
                binding = "port"
            elif role == "input":
                binding = "input"
            else:
                binding = "local"

            if binding == "fixed" and var.value is None:
                problems.append(Problem(
                    kind="fixed-unbound",
                    message=f"{var.label or _frag(v_iri)} is marked "
                            f"fixed on {_frag(et)} but has no bound "
                            f"value (set promo:value or a value cell)",
                    var=v_iri, entity_type=et))

            if binding == "input":
                problems.append(Problem(
                    kind="unmarked-input",
                    message=f"{var.label or _frag(v_iri)} is an external "
                            f"input of {_frag(et)} but is neither marked "
                            f"port nor instantiated",
                    entity_type=et))

            bound_indices: Dict[str, Optional[List[str]]] = {}
            for i in idx_iris:
                if species_index is not None and i == species_index:
                    bound_indices[i] = species_elements(
                        arc_idx, node_idx, t_set, t_nodes)
                elif reaction_index is not None and i == reaction_index:
                    bound_indices[i] = reaction_elements(t_nodes)
                elif (port_arcs
                      and v_iri in asg.ports
                      and _node_like(indices.get(i), indices)):
                    # §32 B': the shared var stays itself — it is
                    # bound-typed by the contact arcs.  §41: the
                    # bound index is the reference coordinate X
                    # (the contacts ARE the coordinate elements);
                    # the mechanism sub-index / base arc index is
                    # only the fallback when no X exists.
                    idx_key = (coordinate_index or port_arc_index
                               or base_arc_index)
                    if idx_key is not None:
                        bound_indices[idx_key] = list(port_arcs)
                    else:
                        bound_indices[i] = index_elements(
                            i, t_set, t_nodes)
                else:
                    bound_indices[i] = index_elements(i, t_set, t_nodes)

            for i, els in bound_indices.items():
                if els is None:
                    problems.append(Problem(
                        kind="unresolved-index",
                        message=f"{var.label or _frag(v_iri)}: index "
                                f"{_frag(i)} resolved to no element set "
                                f"on {_frag(et)} — check species "
                                f"distribution, topology coverage or "
                                f"fixed elements",
                        var=v_iri, entity_type=et))

            inst.variables.append(VarBinding(
                var=v_iri,
                role=role,
                binding=binding,
                # §22 instance path — the occurrence prefix qualifies
                # the var's identity like it qualifies node IRIs.
                instance=occ + (var.internal_id or _frag(v_iri))
                         + "@" + _frag(et),
                indices=bound_indices,
                matrix=arc_idx if binding == "incidence" else None,
                value=var.value if binding == "constant" else None,
                occurrence=occ,
                table=(var.table if binding == "surface" else None),
            ))

        # -- inversion resolution (§63) -----------------------------------------
        # The same analysis the closure engine runs at authoring
        # time, recomputed over the instantiated sequence: equations
        # that cannot claim their lhs inversion-resolve exactly one
        # open incidence variable.  Scheduler/codegen consume this —
        # one analysis, two consumers.
        closure_eqs = {
            q.equation: ClosureEqInfo(
                iri=q.equation, lhs=q.lhs, incidence=list(q.inputs),
                time_integral=q.equation in (time_integrals or set()))
            for q in inst.equations}
        selection = Selection(
            sequence=[q.equation for q in inst.equations],
            base_equation=asg.base_equation,
            instantiated=set(asg.instantiated),
            ports=set(asg.ports),
            outputs=set(asg.outputs),
            state_variables=set(asg.state_variables))
        # Instantiation knows more than authoring-time closure:
        # binding-derived data pins — incidence matrices, constants,
        # parameters, fixed/surface/direction/alignment bindings —
        # are values, never inversion unknowns.  They enter through
        # the resolution's auto-instantiated endpoint channel so the
        # fixpoint cannot, say, resolve an incidence matrix.
        data_bound = {v.var for v in inst.variables
                      if v.binding in ("fixed", "incidence", "direction",
                                       "alignment", "constant", "surface",
                                       "parameter")}
        # Class natures pin too: a constant/fixed-class variable is
        # data by declaration; a state-class variable is integrator-
        # owned whether or not the assignment lists it.  Neither can
        # ever be the inverse box's iterated unknown.
        data_bound |= {v.var for v in inst.variables
                       if (variables.get(v.var) is not None
                           and variables[v.var].var_class
                           in ("constant", "fixed", "state"))}
        resolution = resolve_definitions(closure_eqs, selection,
                                          auto_instantiated=data_bound)
        inv_targets = set(resolution.inv_target.values())
        for q in inst.equations:
            q.inversion_target = resolution.inv_target.get(q.equation)
        for v in inst.variables:
            if v.var in inv_targets and v.binding == "input":
                # An inversion-resolved variable is COMPUTED — the
                # inverse box determines it.  Binding classification
                # ran before this analysis saw the resolution, so a
                # target with no causal producer looked like an
                # unbound input; reclassify or it would emit as a
                # runtime parameter read.
                v.binding = "local"
                v.role = "local"

        # -- t0 layer ----------------------------------------------------------
        # ``initialise``-class equations on the bound variables, in
        # internal-id order — they pin values that hold only at t=0.
        bound_vars = {v.var for v in inst.variables}
        inst.initial_equations = [
            EqBinding(equation=q.iri, lhs=q.lhs, inputs=list(q.inputs))
            for q in sorted(
                (q for q in equations.values()
                 if is_initialise_class(q.equation_class)
                 and q.lhs in bound_vars),
                key=lambda q: q.internal_id or q.iri)]

        # -- port resolution --------------------------------------------------
        # Arc-indexed ports bind per contact (one PortBinding per
        # incident carrier-matching arc); scalar ports aggregate all
        # candidates into a single binding.
        def peer_of(a_iri: str, n: str) -> Optional[str]:
            arc = arcs[a_iri]
            for end in (arc.source, arc.target):
                if end is not None and end != n:
                    return end
            return None

        def peer_defined(peer: str) -> Set[str]:
            """The peer's readable (exportable) variables — see
            :func:`readable_vars`."""
            peer_asg = assignments.get(nodes[peer].entity_type or "")
            if peer_asg is None:
                return set()
            return readable_vars(peer_asg, equations)

        def _carried(var: VarInfo) -> bool:
            """A carried-through (convected) quantity: token-indexed
            (e.g. species concentration riding the mass flow).  Only
            carried vars donate upstream per §15 — flows and efforts
            are contact quantities, direction-blind."""
            return any(
                (idx := indices.get(i)) is not None
                and idx.source == "token"
                for i in var.index_structures)

        def emit_port(pb: PortBinding, var: VarInfo,
                      state_hidden: bool = False) -> None:
            report.ports.append(pb)
            if pb.status != "bound":
                msg = (f"port {var.label or _frag(pb.var)} on "
                       f"{_frag(pb.node)} is {pb.status}")
                if state_hidden:
                    msg += (" — peer state is comparable but not "
                            "exported (set port_variable or add a "
                            "measurement variable)")
                if pb.status == "effort-unavailable":
                    msg += (" — peer exports no function:effort var "
                            "carrying the mechanism's drive token")
                problems.append(Problem(
                    kind=f"{pb.status}-port", message=msg,
                    node=pb.node, entity_type=et))

        for n in t_nodes:
            # §32/§38: the demand node's mechanism drives — the effort
            # tokens its effort-role ports must find on the peer.
            drive_tokens = (drives or {}).get(
                nodes[n].entity_type or "", set())
            for v_iri in asg.ports:
                var = variables.get(v_iri)
                if var is None:
                    continue
                kinds = {token_kinds.get(t) for t in var.tokens} - {None}
                want = {_TOKEN_KIND_CARRIER.get(k) for k in kinds}
                carrier_ok = [
                    a for a in incident.get(n, [])
                    if not kinds or arcs[a].carrier in want]
                arc_indexed = any(
                    _arc_like(indices.get(i), indices)
                    for i in var.index_structures)
                if arc_indexed:
                    # §32 pair-by-declaration: the port's declared arc
                    # index names the mechanism it rides — a flow lives
                    # only on arcs that index covers (fnc never sees
                    # diffusion contacts; fnd never sees convection).
                    # Without it every token-flow arc is a candidate.
                    covered: Set[str] = set()
                    for i in var.index_structures:
                        if _arc_like(indices.get(i), indices):
                            covered.update(
                                arc_elements(i, t_set) or [])
                    carrier_ok = [a for a in carrier_ok if a in covered]

                def candidates_at(
                        a_iri: str) -> Tuple[List[Tuple[str, str]], bool]:
                    """Comparable exports at the arc's peer, plus whether
                    the peer's unflagged state was comparable (drives the
                    unbound hint).  R3: candidates = defined ∩ comparable
                    − unflagged state; flagged candidates preferred."""
                    peer = peer_of(a_iri, n)
                    if peer is None or peer not in nodes:
                        return [], False
                    peer_asg = assignments.get(
                        nodes[peer].entity_type or "")
                    state = (peer_asg.state_variables
                             if peer_asg else [])
                    upstream = (arcs[a_iri].reference_from
                                or arcs[a_iri].source)
                    raw: List[Tuple[str, str]] = []
                    hidden = False
                    for w_iri in sorted(peer_defined(peer)):
                        w = variables.get(w_iri)
                        if w is None:
                            continue
                        # Identity is comparable: a boundary entity that
                        # instantiates the same variable exports its value.
                        if w_iri != v_iri and not any(
                                _comparable(t, wt, token_parents)
                                for t in var.tokens
                                for wt in w.tokens):
                            continue
                        # §15: an identical CARRIED variable (a species
                        # riding the flow) donates only from the
                        # upstream (reference_from) end of the arc.
                        # Other candidates — efforts, flows — are
                        # contact quantities and stay direction-blind.
                        if (w_iri == v_iri and _carried(var)
                                and upstream != peer):
                            continue
                        if w_iri in state and not w.exportable:
                            hidden = True   # accumulation stays internal
                            continue
                        # §38 effort coupling: an effort port reads a
                        # function:effort peer var carrying a token
                        # comparable to the mechanism's promo:drives.
                        if (var.effort and w_iri != v_iri
                                and not w.effort):
                            continue
                        if (var.effort and w_iri != v_iri
                                and drive_tokens and not any(
                                _comparable(d, wt, token_parents)
                                for d in drive_tokens
                                for wt in w.tokens)):
                            continue
                        raw.append((peer, w_iri))
                    flagged = [c for c in raw
                               if variables[c[1]].exportable]
                    chosen = flagged or raw
                    # identity pairing — a port var takes its own kind
                    # from the peer when the peer supplies it; mere
                    # token-comparable substitutes must not render an
                    # identity match ambiguous.
                    identity = [c for c in chosen if c[1] == v_iri]
                    return (identity or chosen), hidden

                if arc_indexed:
                    # §44: a declared flow port touching no arc of its
                    # mechanism is absent — the balance simply has no
                    # term for it; the var binds the empty member list.
                    # Non-flow demands still report.
                    if not carrier_ok and not var.flow:
                        emit_port(PortBinding(node=n, var=v_iri,
                                              status="unbound"), var)
                    for a_iri in carrier_ok:
                        cands, hidden = candidates_at(a_iri)
                        pb = PortBinding(
                            node=n, var=v_iri, arc=a_iri,
                            status="unbound",
                            candidates=[(a_iri, p, w) for p, w in cands])
                        if len(cands) == 1:
                            peer, w_iri = cands[0]
                            w = variables[w_iri]
                            pb.status = "bound"
                            pb.peer_node = peer
                            pb.peer_var = w_iri
                            pb.element = (
                                a_iri if any(
                                    _arc_like(indices.get(i), indices)
                                    for i in w.index_structures)
                                else peer)
                        elif len(cands) > 1:
                            pb.status = "ambiguous"
                        elif var.effort:
                            pb.status = "effort-unavailable"
                        # §44: a flow port binding nothing at this
                        # contact is absent, not unbound.
                        if pb.status == "unbound" and var.flow:
                            continue
                        emit_port(pb, var, state_hidden=hidden)
                else:
                    per_contact = [candidates_at(a_iri)
                                   for a_iri in carrier_ok]
                    node_indexed = any(
                        _node_like(indices.get(i), indices)
                        for i in var.index_structures)
                    access_only = bool(carrier_ok) and all(
                        arcs[a].carrier == "reference" for a in carrier_ok)
                    if access_only:
                        # Access-carrier read (§57): the variable is
                        # shared by continuity — the arcs are plumbing,
                        # not transport contacts.  Bind ONCE across all
                        # reference contacts; identity candidates hoist
                        # above token-comparable substitutes globally,
                        # not per contact.  Per-contact emission would
                        # spuriously demand every port at every contact
                        # of a multi-access node (the electrode
                        # surface's metal+elyte pair of access arcs).
                        allc = [(a_iri, peer, w_iri)
                                for a_iri, (contact, _h) in zip(
                                    carrier_ok, per_contact)
                                for peer, w_iri in contact]
                        hidden = any(h for _c, h in per_contact)
                        ident = [c for c in allc if c[2] == v_iri]
                        pool = ident or allc
                        pb = PortBinding(node=n, var=v_iri,
                                         status="unbound",
                                         candidates=pool)
                        unique = {(c[1], c[2]) for c in pool}
                        if len(unique) == 1:
                            a_iri, peer, w_iri = pool[0]
                            w = variables[w_iri]
                            pb.status = "bound"
                            pb.arc = a_iri
                            pb.peer_node = peer
                            pb.peer_var = w_iri
                            pb.element = peer
                        elif len(unique) > 1:
                            pb.status = "ambiguous"
                        elif var.effort:
                            pb.status = "effort-unavailable"
                        if pb.status == "unbound" and var.flow:
                            continue
                        emit_port(pb, var, state_hidden=hidden)
                        continue
                    if node_indexed:
                        # A node-indexed port reads a value at EACH
                        # contact — emit one binding per arc, like the
                        # arc-indexed case above.  §44: flow ports
                        # absent silently like the arc-indexed case.
                        if not carrier_ok and not var.flow:
                            emit_port(PortBinding(
                                node=n, var=v_iri, status="unbound"), var)
                        for a_iri, (contact, hidden) in zip(
                                carrier_ok, per_contact):
                            pb = PortBinding(
                                node=n, var=v_iri, arc=a_iri,
                                status="unbound",
                                candidates=[(a_iri, p, w)
                                            for p, w in contact])
                            if len(contact) == 1:
                                peer, w_iri = contact[0]
                                pb.status = "bound"
                                pb.peer_node = peer
                                pb.peer_var = w_iri
                                pb.element = (
                                    a_iri if any(
                                        _arc_like(indices.get(i), indices)
                                        for i in
                                        variables[w_iri].index_structures)
                                    else peer)
                            elif len(contact) > 1:
                                pb.status = "ambiguous"
                            elif var.effort:
                                pb.status = "effort-unavailable"
                            # §44: a flow port binding nothing at this
                            # contact is absent, not unbound.
                            if pb.status == "unbound" and var.flow:
                                continue
                            emit_port(pb, var, state_hidden=hidden)
                        continue
                    cands = [
                        (a_iri, peer, w_iri)
                        for a_iri, (contact, _hidden) in zip(
                            carrier_ok, per_contact)
                        for peer, w_iri in contact]
                    hidden = any(h for _c, h in per_contact)
                    # §44: a scalar flow port binding nothing — no
                    # contacts or no comparable candidates — is absent
                    # rather than unbound.
                    if var.flow and not cands:
                        continue
                    pb = PortBinding(node=n, var=v_iri,
                                     status="unbound", candidates=cands)
                    if len(cands) == 1:
                        a_iri, peer, w_iri = cands[0]
                        w = variables[w_iri]
                        pb.status = "bound"
                        pb.arc = a_iri
                        pb.peer_node = peer
                        pb.peer_var = w_iri
                        pb.element = (
                            a_iri if any(
                                _arc_like(indices.get(i), indices)
                                for i in w.index_structures)
                            else peer)
                    elif len(cands) > 1:
                        pb.status = "ambiguous"
                    elif var.effort:
                        pb.status = "effort-unavailable"
                    emit_port(pb, var, state_hidden=hidden)

    # -- port chaining ---------------------------------------------------
    # A port may read through a mediating entity (e.g. transport): when
    # the peer defines nothing comparable but itself binds the same
    # variable as a port, the value is whatever that port resolved to.
    # Boundary values (e.g. an environment's instantiated p/c) thus
    # propagate through the chain to downstream capacities.
    #
    # §15 direction-aware donor selection: the donor lies UPSTREAM of
    # the contact — the ``reference_from`` end of the arc (draw order
    # when no orientation is stored).  When the port's own node is
    # upstream, the chained donor is the node's own resolved export of
    # the same variable (transit through its other contacts, or its
    # own readable variable).  Direct per-contact reads
    # (``candidates_at``) stay direction-blind: an effort variable is
    # equal at the contact whichever way the flow convention points.

    def _upstream_of(a_iri: str) -> Optional[str]:
        arc = arcs[a_iri]
        return arc.reference_from or arc.source

    def _is_upstream(pb: PortBinding) -> bool:
        """True when the port's own node is the upstream end of its
        contact(s) — the donor then lives on the node's own side."""
        if pb.arc is not None:
            return _upstream_of(pb.arc) == pb.node
        inc = incident.get(pb.node, [])
        return bool(inc) and all(
            _upstream_of(a) == pb.node for a in inc)

    def _self_supply(pb: PortBinding) -> Optional[str]:
        """The node's own instance of the port variable — an upstream
        node donates its own exported value (a capacity's own ``c``).
        Identity only: a merely-comparable var (a flow, an effort) is
        not a donor for a carried-through quantity, and the unflagged
        state stays internal as on the peer side."""
        asg = assignments.get(nodes[pb.node].entity_type or "")
        if asg is None:
            return None
        w = pb.var
        if (w not in readable_vars(asg, equations) or w not in variables
                or (w in asg.state_variables
                    and not variables[w].exportable)):
            return None
        return w

    def _drop_unbound(pb: PortBinding) -> None:
        report.problems = [
            p for p in report.problems
            if not (p.kind == "unbound-port" and p.node == pb.node
                    and p.message.startswith(
                        f"port {variables[pb.var].label or _frag(pb.var)} "))]

    changed = True
    while changed:
        changed = False
        bound = [pb for pb in report.ports if pb.status == "bound"]
        for pb in report.ports:
            if pb.status != "unbound":
                continue
            carried = _carried(variables[pb.var])
            if pb.arc is not None:
                if carried and _is_upstream(pb):
                    # Transit: the donor is the node's other resolved
                    # contact carrying the same variable.
                    chained = [b for b in bound
                               if b.node == pb.node
                               and b.arc != pb.arc
                               and b.peer_var == pb.var]
                else:
                    chained = [b for b in bound
                               if b.node == peer_of(pb.arc, pb.node)
                               and b.peer_var == pb.var]
            else:
                if carried and _is_upstream(pb):
                    # n is a pure source: upstream peers plus its own
                    # resolved ports (transit) donate.
                    ups = {_upstream_of(a)
                           for a in incident.get(pb.node, [])}
                    donors = {pb.node} | ups
                else:
                    donors = {peer_of(a, pb.node)
                              for a in incident.get(pb.node, [])}
                chained = [b for b in bound
                           if b.node in donors and b.peer_var == pb.var]
            if len(chained) == 1:
                src = chained[0]
                pb.status = "bound"
                pb.peer_node = src.peer_node
                pb.peer_var = src.peer_var
                pb.element = src.element
                changed = True
                _drop_unbound(pb)
            elif carried and _is_upstream(pb):
                own = _self_supply(pb)
                if own is not None:
                    w = variables[own]
                    pb.status = "bound"
                    pb.peer_node = pb.node
                    pb.peer_var = own
                    pb.element = (
                        pb.arc if pb.arc is not None and any(
                            _arc_like(indices.get(i), indices)
                            for i in w.index_structures)
                        else pb.node)
                    changed = True
                    _drop_unbound(pb)

    return report
