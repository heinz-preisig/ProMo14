"""Evaluation scheduling for the §19 instantiation report.

The builder assembles *what* computes; the scheduler derives *when*.
Nodes of the dependency DAG are ``(entity_type, equation)`` pairs —
the vectorized equation blocks codegen will emit.  An edge
``A → B`` means B consumes a variable A defines:

- **intra-type** — B's input is the lhs of another equation in the
  same entity type (the assignment's lower-triangular structure);
- **cross-type** — B's input is a *bound* port variable; the edge
  goes to the equation defining the peer variable in the peer's
  entity type (the port binding's ``peer_node`` → its type).

**States are sources**: a state variable's value comes from the
integrator, not from its balance equation (which yields the
*derivative*).  So consuming a state creates no edge — this is what
breaks the differential cycle and leaves only *algebraic* loops.

**Constants, parameters, incidence matrices, unbound ports and
unmarked inputs** create no edges — they are bound data or already
reported problems.

Output: ``Schedule.levels`` — blocks grouped by dependency depth
(same level = independent, parallelisable); ``Schedule.loops`` —
SCCs of size > 1 (or self-dependent equations), the algebraic loops
that need iterative solution (``fsolve``) or tearing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from .builder import Instantiation

#: A DAG node: (occurrence path, entity type IRI, equation IRI) —
#: §22 Option A instantiates per use site, so two occurrences of one
#: submodel are two independent blocks.
_Node = Tuple[str, str, str]


@dataclass
class SchedBlock:
    """One equation block in the evaluation plan."""

    entity_type: str
    equation: str
    lhs: str
    loop: int = -1                    # loop id, or -1 if acyclic
    occurrence: str = ""              # §22 owning occurrence path


@dataclass
class Schedule:
    """The evaluation plan for an instantiated model."""

    levels: List[List[SchedBlock]] = field(default_factory=list)
    loops: List[List[_Node]] = field(default_factory=list)


def schedule(report: Instantiation) -> Schedule:
    """Derive the evaluation order from an instantiation report."""
    node_inst: Dict[str, Tuple[str, str]] = {
        n: (e.occurrence, e.entity_type)
        for e in report.entity_types for n in e.nodes}

    # (occ, type, var) → defining equation; the state var is excluded
    # — its value is the integrator's, not the balance equation's.
    defines: Dict[Tuple[str, str, str], str] = {}
    lhs_of: Dict[_Node, str] = {}
    for e in report.entity_types:
        for q in e.equations:
            node = (e.occurrence, e.entity_type, q.equation)
            lhs_of[node] = q.lhs
            if q.inversion_target is not None:
                # §63 inversion: the equation determines its target
                # non-causally — the lhs is a pinned READ, never a
                # definition.
                defines[(e.occurrence, e.entity_type,
                         q.inversion_target)] = q.equation
            elif q.lhs not in e.state_variables and not q.constraint:
                defines[(e.occurrence, e.entity_type, q.lhs)] = q.equation

    # Bound ports: (node, port var) → peer (node, var) pairs.  One
    # port's contacts may bind DIFFERENT peers (the load's two
    # contacts gather the upstream conductor's effort and the
    # environment pin) — a flat dict would keep only the last write,
    # and if that survivor is a data pin the dependency edge to the
    # real producer vanishes and the consumer mis-schedules.
    port_peer: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
    for p in report.ports:
        if p.status == "bound" and p.peer_node and p.peer_var:
            port_peer.setdefault((p.node, p.var), []).append(
                (p.peer_node, p.peer_var))

    # Edges: dep → consumer (dep must evaluate first).
    succ: Dict[_Node, Set[_Node]] = {n: set() for n in lhs_of}
    for e in report.entity_types:
        for q in e.equations:
            consumer = (e.occurrence, e.entity_type, q.equation)
            # §63: an inversion-resolving equation reads its pinned
            # lhs as well as its incidence — closure reachability
            # traverses that edge, and so must the schedule.
            reads = list(q.inputs)
            if q.inversion_target is not None:
                reads.append(q.lhs)
            for v in reads:
                dep_eq = defines.get((e.occurrence, e.entity_type, v))
                if dep_eq is not None:
                    # Self-edges are kept: the inversion target is an
                    # incidence of its own equation, and Tarjan must
                    # see the self-dependency to surface the
                    # degenerate inverse box as a singleton loop.
                    succ[(e.occurrence, e.entity_type,
                          dep_eq)].add(consumer)
                    continue
                # Cross-occurrence only via bound ports — an
                # occurrence's other inputs resolve occurrence-local.
                # Every bound peer contributes its producer edge;
                # repeat edges dedupe in the succ set.
                for n in e.nodes:
                    for peer in port_peer.get((n, v), []):
                        peer_inst = node_inst.get(peer[0])
                        if peer_inst is None:
                            continue
                        dep_eq = defines.get(
                            (peer_inst[0], peer_inst[1], peer[1]))
                        if dep_eq is not None:
                            succ[(peer_inst[0], peer_inst[1],
                                  dep_eq)].add(consumer)

    loops = _sccs(succ)
    loop_id = {n: i for i, scc in enumerate(loops) for n in scc}

    # Condensation DAG: each SCC collapses to one node so its members
    # share a level; level = longest path from a source.
    def rep(n: _Node):
        lid = loop_id.get(n, -1)
        return ("loop", lid) if lid >= 0 else n

    cpreds: Dict[object, Set[object]] = {}
    for dep, consumers in succ.items():
        for c in consumers:
            rd, rc = rep(dep), rep(c)
            if rd != rc:
                cpreds.setdefault(rc, set()).add(rd)
                cpreds.setdefault(rd, set())

    level_cache: Dict[object, int] = {}

    def level(r: object) -> int:
        if r not in level_cache:
            level_cache[r] = 1 + max(
                (level(p) for p in cpreds.get(r, ())), default=-1)
        return level_cache[r]

    by_level: Dict[int, List[_Node]] = {}
    for n in lhs_of:
        by_level.setdefault(level(rep(n)), []).append(n)

    out = Schedule()
    for lvl in sorted(by_level):
        out.levels.append([
            SchedBlock(entity_type=t, equation=q,
                       lhs=lhs_of[(o, t, q)],
                       loop=loop_id.get((o, t, q), -1),
                       occurrence=o)
            for o, t, q in sorted(by_level[lvl])])
    out.loops = [sorted(scc) for scc in loops]
    return out


def _sccs(succ: Dict[_Node, Set[_Node]]) -> List[List[_Node]]:
    """Tarjan SCCs, iterative.  Returns only non-trivial components:
    size > 1, or a singleton with a self-edge."""
    index: Dict[_Node, int] = {}
    low: Dict[_Node, int] = {}
    on_stack: Set[_Node] = set()
    stack: List[_Node] = []
    result: List[List[_Node]] = []
    counter = 0

    for root in succ:
        if root in index:
            continue
        work: List[Tuple[_Node, object]] = [(root, iter(succ[root]))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            node, it = work[-1]
            advanced = False
            for m in it:                    # type: ignore[union-attr]
                if m not in index:
                    index[m] = low[m] = counter
                    counter += 1
                    stack.append(m)
                    on_stack.add(m)
                    work.append((m, iter(succ[m])))
                    advanced = True
                    break
                if m in on_stack:
                    low[node] = min(low[node], index[m])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                scc: List[_Node] = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    scc.append(w)
                    if w == node:
                        break
                if len(scc) > 1 or node in succ[node]:
                    result.append(scc)
    return result
