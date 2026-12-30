"""Shared plan-walker for the code emitters.

Each emitter renders the same ``CodePlan`` walk — incidence matrices,
function signature, state unpack, parameter binds, then per level the
port gathers, equation blocks and algebraic loops — differing only in
surface syntax.  The walk lives here once; a :class:`Dialect` supplies
the per-language lines, so a new target is one dialect class rather
than a 200-line copy of the traversal.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Tuple

from backend.equation.canonical import VariableReference
from backend.equation.checker import check
from backend.equation.codegen import Renderer
from backend.equation.compile_space import CompileSpace
from backend.equation.errors import VarError
from backend.equation.parser import parse
from backend.equation.syntax import Var

from .plan import CodePlan, PlanBlock, StateSlot, name_map
from .scheduler import _sccs


def inst_name(instance: str) -> str:
    """Fallback emitted name — the internal_id part, sanitised."""
    return re.sub(r"\W", "_", instance.split("@")[0])


def block_size(b: PlanBlock) -> int:
    """Flat size of a block's lhs — product of bound index sizes."""
    n = 1
    for els in b.lhs_indices.values():
        n *= max(1, len(els or []))
    return n


def unknown_name(b: PlanBlock) -> str:
    """The emitted name of a loop block's iterated unknown — the
    inversion target for §63 inverse-box blocks, the lhs otherwise."""
    if b.inversion_target:
        return b.target_name or inst_name(b.target_instance or "")
    return b.lhs_name or inst_name(b.lhs_instance)


def unknown_indices(b: PlanBlock):
    """Index element sets of the iterated unknown (see unknown_name)."""
    if b.inversion_target:
        return b.target_indices or {}
    return b.lhs_indices


def residual_subtrahend(b: PlanBlock) -> str:
    """What the residual ``(rhs) − X`` subtracts.  A causal loop
    block's unknown IS its lhs, so X is the unpacked x slice.  An
    inverse-box block's lhs is pinned — a state unpack or an already
    computed local — so X is that value's emitted name, read inside
    the residual while the target varies."""
    return (b.lhs_name or inst_name(b.lhs_instance)) \
        if b.inversion_target else unknown_name(b)


def unknown_size(b: PlanBlock) -> int:
    """Flat size of a loop block's iterated unknown."""
    n = 1
    for els in unknown_indices(b).values():
        n *= max(1, len(els or []))
    return n


def loop_layout(blocks: List[PlanBlock]) -> Tuple[List[str], List[int]]:
    """Names + flat sizes of an algebraic loop's unknowns."""
    names = [unknown_name(b) for b in blocks]
    return names, [unknown_size(b) for b in blocks]


def tear_loop(blocks: List[PlanBlock]
              ) -> Tuple[List[PlanBlock], List[PlanBlock]]:
    """Cone-blocked tearing for one algebraic loop.

    Returns ``(tears, sweep)``: ``tears`` are the blocks whose lhs
    vars become the iterated unknowns of the outer solve; ``sweep``
    is the remaining blocks in evaluation order — they recompute
    forward once the torn vars are bound (Schur-style interior
    elimination).

    Candidate tears are the producers of *boundary-crossing* edges —
    intra-loop dependencies where producer and consumer belong to
    different occurrences — because the shared port variable is the
    smallest honest cut.  They are added one at a time until the
    residual graph is acyclic (a 2-block coupling needs only one);
    any remaining interior cycle is broken by greedy feedback on the
    smallest remaining SCC.
    """
    produced = {(b.inversion_target or b.lhs): i
                for i, b in enumerate(blocks)}
    deps = {i: [produced[v] for v in b.inputs if v in produced]
            for i, b in enumerate(blocks)}

    def acyclic(torn: set) -> bool:
        alive = [i for i in range(len(blocks)) if i not in torn]
        pos = {i: p for p, i in enumerate(alive)}
        succ: Dict[int, set] = {i: set() for i in alive}
        for i in alive:
            for p in deps[i]:
                if p in pos:
                    succ[p].add(i)
        return not _sccs(succ)

    torn: set = set()
    # Boundary producers first — but only as many as needed.
    candidates = [i for i in range(len(blocks))
                  if any(blocks[c].occurrence != blocks[i].occurrence
                         for c in range(len(blocks))
                         if i in deps[c])]
    for i in candidates:
        if acyclic(torn):
            break
        torn.add(i)
    while not acyclic(torn):
        alive = [i for i in range(len(blocks)) if i not in torn]
        pos = {i: p for p, i in enumerate(alive)}
        succ = {i: set() for i in alive}
        for i in alive:
            for p in deps[i]:
                if p in pos:
                    succ[p].add(i)
        scc = min(_sccs(succ), key=len)
        torn.add(sorted(scc)[0])

    # Topological sweep over the non-torn blocks (deps to torn vars
    # are already bound).
    alive = [i for i in range(len(blocks)) if i not in torn]
    rest = set(alive)
    order: List[int] = []
    while rest:
        ready = [i for i in sorted(rest)
                 if not any(p in rest for p in deps[i])]
        if not ready:                       # pragma: no cover
            break                           # acyclic() guarantees
        order.extend(ready)
        rest.difference_update(ready)
    return (_tear_order(blocks, deps, torn),
            [blocks[i] for i in order])


def _tear_order(blocks: List[PlanBlock], deps: Dict[int, List[int]],
                torn: set) -> List[PlanBlock]:
    """Ordinal-aware tear ordering (§22): the iterated unknowns
    sequenced by their intra-torn dependency DAG — a tear consumed
    by another tear's residual comes first, so the solver's Jacobian
    is block-triangular wherever the torn structure allows.

    Deps restricted to the torn set may still cycle (a genuine
    minimum feedback inside the boundary), so the sequence is over
    the SCC *condensation*: mutually dependent tears stay adjacent
    as one dense diagonal block, acyclic links triangulate.
    """
    tsucc: Dict[int, set] = {i: set() for i in torn}
    for i in torn:
        for p in deps[i]:
            if p in torn and p != i:
                tsucc[p].add(i)          # producer → consumer
    comps = [list(c) for c in _sccs(tsucc)]
    grouped = {i for comp in comps for i in comp}
    comps += [[i] for i in sorted(torn) if i not in grouped]
    comp_of = {i: c for c, comp in enumerate(comps) for i in comp}
    csucc: Dict[int, set] = {c: set() for c in range(len(comps))}
    for i in torn:
        for j in tsucc[i]:
            a, b = comp_of[i], comp_of[j]
            if a != b:
                csucc[a].add(b)
    # Kahn over the condensation; singletons/sccs keep index order.
    indeg = {c: 0 for c in csucc}
    for c in csucc:
        for d in csucc[c]:
            indeg[d] += 1
    ready = sorted(c for c in csucc if not indeg[c])
    out: List[int] = []
    while ready:
        c = ready.pop(0)
        out.extend(sorted(comps[c]))
        for d in sorted(csucc[c]):
            indeg[d] -= 1
            if not indeg[d]:
                ready.append(d)
        ready.sort()
    return [blocks[i] for i in out]


def bound_dims(indices: Dict[str, List[str]]) -> List[int]:
    """Bound index map → per-axis sizes (min 1) for array literals."""
    return [max(1, len(els or [])) for els in indices.values()]


def f_order_positions(positions: List[int],
                      dims: List[int]) -> List[int]:
    """C-order flat positions → 1-based F-order linear indices.

    ``Gather.map``/``Gather.scatter`` carry C-order flat positions
    of the bound product.  Matlab and Julia index linear storage
    column-major, so the same coordinate needs its F-order position."""
    out = []
    for p in positions:
        coord = []
        for d in reversed(dims):
            coord.append(p % d)
            p //= d
        coord.reverse()
        f = 0
        for i in range(len(dims) - 1, -1, -1):
            f = f * dims[i] + coord[i]
        out.append(f + 1)
    return out


def gather_groups(cp: CodePlan) -> List[List]:
    """``cp.gathers`` deduplicated into sibling groups — all pieces
    sharing one ``instance`` (one port binding) travel together."""
    seen: set = set()
    groups: List[List] = []
    for g in cp.gathers:
        if g.instance in seen:
            continue
        seen.add(g.instance)
        groups.append([s for s in cp.gathers
                       if s.instance == g.instance])
    return groups


def split_gathers(cp: CodePlan, inner_names: set
                  ) -> Tuple[List[List], List[List]]:
    """Partition the gather groups into ``(invariant, dependent)`` for
    a nested residual solve: a group is invariant when none of its
    pieces references a name bound by the residual's unknown unpack —
    it is then emitted once, outside the iterated function body, which
    is where the §31 shared-variable coupling lands most boundary
    gathers (their peers are parameters).  A peer naming another
    gather's port keeps the group inside as well (relative ordering
    of the two groups could not be checked)."""
    gather_names = {g.name or inst_name(g.instance)
                    for g in cp.gathers}

    def invariant(pieces) -> bool:
        own = pieces[0].name or inst_name(pieces[0].instance)
        bound_inside = inner_names | (gather_names - {own})
        return all(
            (s.peer_name or inst_name(s.peer_instance))
            not in bound_inside for s in pieces)

    groups = gather_groups(cp)
    return ([p for p in groups if invariant(p)],
            [p for p in groups if not invariant(p)])


@dataclass
class T0Layout:
    """The t=0 solve layout shared by the dialects.

    ``unknowns`` — (emitted name, flat size, bound index map) slices of
    the solver vector ``u``: *every* state first, then the algebraic
    (non-state, non-pin) lhs vars in schedule order, then one
    ``d<state>`` derivative slot per state.  All states are unknowns
    unconditionally so the ``u`` layout is identical in both modes —
    only the residual set switches.

    ``residuals`` — (block, lhs-term) pairs for every runtime block
    (state lhs → its ``d`` slot, parameter/port lhs skipped, rhs-less
    blocks skipped); emitted in both modes.

    ``initials`` — the ``initialise`` blocks as (block, lhs-term) pairs;
    emitted only when ``not steady_state`` (steady state replaces the
    pin with ``der = 0``).

    ``dx`` — the ``d<state>`` names in ``cp.states`` order; a
    steady-state solve appends them as ``der = 0`` residuals.

    ``pins`` — states whose x0 is fixed, not solved: ``cells`` (literal)
    or ``par`` (``par["ic0_<name>"]``).  Emitted as ``pin - <state>``
    residuals when ``not steady_state``; under ``steady_state`` the pin
    is *released* — the state is solved for — which is what keeps the
    system square.

    ``guesses`` — blocks whose ``SolveRoot`` body seeds the nested
    solve's ``x0`` from the outer iterate."""

    unknowns: List[Tuple[str, int, Dict[str, List[str]]]] = \
        field(default_factory=list)
    residuals: List[Tuple[PlanBlock, str]] = field(default_factory=list)
    initials: List[Tuple[PlanBlock, str]] = field(default_factory=list)
    dx: List[str] = field(default_factory=list)
    pins: List[StateSlot] = field(default_factory=list)
    guesses: List[PlanBlock] = field(default_factory=list)


def t0_layout(cp: CodePlan) -> T0Layout:
    """Compute the emitted ``initial`` solve's unknowns and residuals.

    Every state is a ``u`` unknown; ``StateSlot.ic_source`` decides
    which residual pins it in a non-steady solve — an ``initialise``
    block, a value-cell literal or ``par["ic0_<name>"]``.  Every other
    bound lhs becomes an algebraic unknown.  Non-steady the system is
    square by construction (one pin/init residual per state, one
    runtime residual per block); ``steady_state`` drops the pin/init
    residuals and appends ``der = 0`` instead — again one per state."""
    spec = T0Layout()
    state_lhs = {(s.occurrence, s.entity_type, s.var): s for s in cp.states}
    pinned = {p.name or inst_name(p.instance)
              for p in cp.params + cp.inputs}
    pinned |= {g.name or inst_name(g.instance) for g in cp.gathers}

    seen = set()
    for st in cp.states:
        nm = st.name or inst_name(st.instance)
        spec.unknowns.append((nm, st.size, st.indices))
        seen.add(nm)
        if st.ic_source != "initialise":
            spec.pins.append(st)
    for lvl in cp.levels:
        for b in lvl:
            if not b.rhs or (b.occurrence, b.entity_type, b.lhs) in state_lhs:
                # §63 inverse box: the block determines its inversion
                # TARGET, not its pinned lhs — even when the lhs is a
                # state, the target enters the t0 system as the
                # algebraic unknown the residual iterates.
                if not (b.inversion_target and b.rhs):
                    continue
            if b.inversion_target:
                nm = (b.target_name
                      or inst_name(b.target_instance or ""))
                if nm in pinned or nm in seen:
                    continue
                seen.add(nm)
                spec.unknowns.append((nm, unknown_size(b),
                                      unknown_indices(b)))
                continue
            nm = b.lhs_name or inst_name(b.lhs_instance)
            if nm in pinned or nm in seen:
                continue
            seen.add(nm)
            spec.unknowns.append((nm, block_size(b), b.lhs_indices))
            if b.guess:
                spec.guesses.append(b)
    for st in cp.states:
        nm = "d%s" % (st.name or inst_name(st.instance))
        spec.dx.append(nm)
        spec.unknowns.append((nm, st.size, st.indices))

    for b in cp.initials:
        spec.initials.append(
            (b, b.lhs_name or inst_name(b.lhs_instance)))
    for lvl in cp.levels:
        for b in lvl:
            if not b.rhs:
                continue
            nm = b.lhs_name or inst_name(b.lhs_instance)
            st = state_lhs.get((b.occurrence, b.entity_type, b.lhs))
            if b.inversion_target:
                # §63 inverse box: the residual reads the pinned lhs
                # VALUE — a state is itself a t0 unknown (IC-pinned),
                # a causal lhs is bound by its producer's residual —
                # never the derivative slot.  The iterated unknown is
                # the inversion target registered above.
                term = nm
            elif st is not None:
                term = "d%s" % (st.name or inst_name(st.instance))
            elif nm in pinned:
                continue
            else:
                term = nm
            spec.residuals.append((b, term))
    spec.residuals.extend((b, b.lhs_name or inst_name(b.lhs_instance))
                          for b in cp.constraints)
    return spec


class Dialect:
    """Per-language surface syntax for :func:`emit_plan`.

    Class attributes: ``target`` (the renderer's target name),
    ``index_base`` (0 for C-style NumPy indexing, 1 for Julia/Matlab),
    ``indent``/``comment``/``stmt_end`` dress emitted lines, and
    ``no_rhs`` is the literal emitted when a block has no RHS.
    """

    target: str = "python"
    index_base: int = 0
    indent: str = "    "
    comment: str = "#"
    stmt_end: str = ""
    no_rhs: str = "None"
    #: Emitted identifiers bound to scipy.sparse literals — set by
    #: :func:`emit_plan` from ``cp.matrices``; the renderer uses it
    #: to pick sparse-safe op forms (python only).
    sparse_names = frozenset()
    #: §22 call-style: emit same-occurrence block runs as helper
    #: functions + call sites.
    occ_fns = False
    #: Matlab: local functions must follow the main function, so
    #: extracted helpers splice after the body instead of before it.
    occ_fns_at_end = False
    #: §22 level-parallel: emit a level's independent units as
    #: spawned tasks with a fetch barrier before loop emission.
    #: Only meaningful where tasks actually parallelise (Julia).
    level_tasks = False

    def surface_table(self, t: Dict[str, Any],
                      space: CompileSpace) -> str:
        """Module-level assignment binding a surface table constant —
        the grid ships in ``model_data.json``; the emitted identifier
        loads it through the dialect's ``_surftab`` helper."""
        raise VarError(
            "surface tables are not yet implemented for " + self.target)

    def render_rhs(self, block: PlanBlock, space: CompileSpace,
                   names: Dict[str, str]) -> str:
        """Parse → check → render one block's RHS, with the entity
        type's instance-name map as the override."""
        if not block.rhs:
            return self.no_rhs
        if block.integrated_rate:
            rate = space.variables.get(block.integrated_rate)
            if rate is None:
                raise VarError("integrator slot references an unknown accumulation rate")
            return self.render_rhs(
                replace(block, lhs=rate.iri, lhs_instance=rate.internal_id,
                        integrated_rate=None, alias_of=None,
                        evaluated=VariableReference(rate.iri)), space, names)
        if block.alias_of:
            # §48 content-of-state alias: the ODE slot already
            # carries Integral(state :: t in [to, t]) — bind it
            # instead of emitting a quadrature.
            name = names.get(block.alias_of)
            if name is None:
                v = space.variables.get(block.alias_of)
                name = v.internal_id if v is not None \
                    else block.alias_of
            return name
        lhs = Var(inst_name(block.lhs_instance))
        # The stored rhs text is scope-relative to the equation's
        # authoring network (bare labels stay local, cross-network
        # refs carry ``net!``): re-parse under it or a same-label var
        # in another in-scope network shadows/ambiguities the ref —
        # same convention as the persistence regen + consistency
        # checks, which build per-equation spaces the same way.
        eq_network = (block.equation_network
                      or space.expression_definition_network)
        variables = space.variables
        if block.var_bound:
            # §32 bound-typing: vars whose bound index set differs
            # from the declared one (a node-declared port var on an
            # event-dynamic entity types by its contact arcs) —
            # re-check the rhs against the BOUND structure, not the
            # declaration.  ``p_mech * F_conv`` must contract over
            # the shared arc sub-index here; checked against the
            # declared [N] it would green-light the wrong math.
            variables = dict(space.variables)
            for v_iri, idxs in block.var_bound.items():
                v = variables.get(v_iri)
                if v is not None:
                    variables[v_iri] = replace(
                        v, index_structures=list(idxs))
        check_space = CompileSpace(
            variables, space.indices,
            space.variable_definition_network,
            eq_network,
            space.table, space.accessible_networks,
            space.network_tree)
        if block.evaluated is not None:
            # §19 evaluated canonical tree — the ParDiff nodes were
            # differentiated away at plan time.  Derived trees carry
            # NumericConstant nodes, which the parser cannot express,
            # so they re-enter the pipeline as syntax directly.
            from backend.equation.canonical import to_syntax
            checked = check(
                to_syntax(block.evaluated, check_space), check_space,
                lhs)
        else:
            checked = check(parse(block.rhs), check_space, lhs)
        rnd = Renderer(check_space, self.target, lhs=lhs.name,
                       names=names, sparse=self.sparse_names)
        src = rnd.render(checked)
        if rnd._is_sparse(checked):
            # A local bound to a sparse result is itself sparse —
            # downstream blocks may need the sparse-safe op forms.
            self.sparse_names = self.sparse_names | {
                block.lhs_name or inst_name(block.lhs_instance)}
        want = list((block.lhs_indices or {}).keys())
        if checked.indices != want:
            if set(checked.indices) == set(want):
                src = self.permute(
                    src, [checked.indices.index(i) for i in want],
                    block.lhs_indices, space)
            elif (block.bound
                    and set(checked.indices) < set(want)
                    and all((block.bound.get(i) or None)
                            == (block.lhs_indices or {}).get(i)
                            for i in checked.indices)):
                # §31 broadcast: the rhs index set is a strict subset
                # of the lhs's and their shared extents match — the
                # per-(subset) value spreads over the lhs's extra
                # (contact) axes.  E.g. a transport's per-node drop
                # repeats onto each of its boundary arcs.
                shared_in_want = [i for i in want
                                  if i in checked.indices]
                if list(checked.indices) != shared_in_want:
                    src = self.permute(
                        src, [checked.indices.index(i)
                              for i in shared_in_want],
                        {i: block.lhs_indices[i]
                         for i in shared_in_want}, space)
                mapped = [len(block.lhs_indices[i])
                          if i in checked.indices else 1
                          for i in want]
                dims = [len(els or []) or 1
                        for els in (block.lhs_indices or {}).values()]
                src = self.broadcast(src, mapped, dims,
                                     block.lhs_indices, space)
            else:
                # Different index sets bind positionally (loop
                # residuals rely on it) — only a flat-size gap is
                # genuinely unemittable.  Unknown extents (plans
                # built without a bound map) can't be checked and
                # keep the legacy positional behaviour.
                size = 1
                known = bool(block.bound)
                for iri in checked.indices:
                    els = (block.bound or {}).get(iri)
                    if els is None:
                        known = False
                    size *= max(1, len(els or []))
                want_size = 1
                for els in (block.lhs_indices or {}).values():
                    want_size *= max(1, len(els or []))
                if known and size != want_size:
                    raise VarError(
                        "index mismatch in %s: the rhs produces %s "
                        "(%d elements) but %s is bound over %s "
                        "(%d elements)"
                        % (block.equation.split("#")[-1].split("/")[-1],
                           space.pretty_index_list(checked.indices),
                           size,
                           block.lhs_name or inst_name(block.lhs_instance),
                           space.pretty_index_list(want), want_size))
        return src

    def permute(self, src: str, perm: List[int],
                indices=None, space=None) -> str:
        """Re-order a rendered expression's axes into the lhs
        variable's declared index order — ``perm`` gives each
        wanted axis's position inside the expression (0-based);
        ``indices`` is the resulting bound index map (dialects whose
        values carry axis labels need it to re-wrap the result)."""
        raise VarError("index-order transpose is not supported for "
                       + self.target)

    def broadcast(self, src: str, mapped: List[int],
                  dims: List[int], lhs_indices=None,
                  space=None) -> str:
        """§31 broadcast: ``mapped`` gives the shape to reshape the
        rhs into — its own extents at their positions in the lhs's
        axis order, ``1`` at the lhs-only (contact) positions;
        ``dims`` is the lhs's full bound shape to broadcast onto."""
        raise VarError("rhs-to-lhs broadcast is not supported for "
                       + self.target)

    # -- whole-function shape -----------------------------------------

    def header(self, cp: CodePlan) -> List[str]:
        """Module prelude (imports etc.) emitted before the matrices."""
        return []

    def matrix(self, mx, space: CompileSpace) -> str:
        """One incidence-matrix literal line."""
        raise NotImplementedError

    def fn_open(self, cp: CodePlan) -> List[str]:
        """Function signature plus any prologue (``dy = zeros``)."""
        raise NotImplementedError

    def fn_close(self) -> List[str]:
        """Return statement and ``end`` equivalents."""
        raise NotImplementedError

    # -- body lines ----------------------------------------------------

    def level_comment(self, level: int) -> str:
        return "%s%s level %d" % (self.indent, self.comment, level)

    def occ_comment(self, label: str) -> str:
        """§22 call-style grouping marker — labels the contiguous run
        of blocks belonging to one referenced occurrence (or the
        host's own content) in the emitted source."""
        return "%s%s --- %s ---" % (self.indent, self.comment, label)

    def occ_fn_open(self, name: str, params: List[str],
                    returns: List[str]) -> List[str]:
        """Header lines of an extracted occurrence helper function.
        ``returns`` is needed up front for signature-style languages
        (Matlab ``function [a, b] = f(x)``)."""
        raise NotImplementedError

    def occ_fn_close(self, returns: List[str]) -> List[str]:
        """Return line of an occurrence helper (its produced locals)."""
        raise NotImplementedError

    def occ_fn_call(self, name: str, args: List[str],
                    returns: List[str]) -> str:
        """The call site inside the main function — binds the
        helper's produced locals."""
        raise NotImplementedError

    def state_unpack(self, st, space: CompileSpace) -> str:
        """Slice a state variable out of the packed state vector."""
        raise NotImplementedError

    def param(self, p, space: CompileSpace) -> str:
        """Bind a parameter — a ``par`` lookup or a value-cell literal."""
        raise NotImplementedError

    def gather(self, g, space: CompileSpace) -> str:
        """One port gather (the peer indexed by the gather map)."""
        raise NotImplementedError

    def gather_multi(self, pieces, space: CompileSpace) -> str:
        """Sibling gather pieces (one per contact, possibly different
        peers) concatenated in contact order."""
        raise NotImplementedError

    def assign(self, b: PlanBlock, rhs: str) -> List[str]:
        """A non-state block: ``name = rhs``."""
        return ["%s%s = %s%s" % (self.indent,
                                 b.lhs_name or inst_name(b.lhs_instance),
                                 rhs, self.stmt_end)]

    def state_assign(self, st, b: PlanBlock, rhs: str,
                     space: CompileSpace) -> List[str]:
        """A balance block writing into the derivative vector."""
        return ["%sdy[%d:%d] = %s%s" % (self.indent,
                                      st.offset + self.index_base,
                                      st.offset + st.size, rhs,
                                      self.stmt_end)]

    def loop(self, out: List[str], loop_id: int,
             blocks: List[PlanBlock], space: CompileSpace,
             cp: CodePlan) -> None:
        """Emit one algebraic loop (solver-specific)."""
        raise NotImplementedError

    def output_tap(self, out: List[str], cp: CodePlan,
                   space: CompileSpace) -> None:
        """In-body lines recording each §21 ``cp.outputs`` slot into
        the dialect's observation channel — emitted just before the
        function's ``return``, so every local is already bound.
        No-op when the dialect exposes outputs differently (e.g. a
        second return value initialised in ``fn_open``)."""

    def outputs_fn(self, out: List[str], cp: CodePlan,
                   space: CompileSpace) -> None:
        """Optional observation wrapper after ``fn_close`` — calls
        the derivative once with the channel open and returns the
        recorded outputs (``outputs(t, y, par)``)."""
        return

    def footer(self, out: List[str], cp: CodePlan,
               space: CompileSpace) -> None:
        """Anything appended after the emitted functions — e.g. helper
        functions the rendered expressions reference."""
        return

    def initial(self, out: List[str], cp: CodePlan, spec: T0Layout,
                space: CompileSpace) -> None:
        """Emit the ``initial(par, steady_state)`` t=0 solve —
        Modelica-style: pinned ICs, then one nonlinear solve over
        x0 (init-covered), the algebraic lhs vars and the ``d<state>``
        derivative slots, with every runtime + initialise block as a
        residual.  ``steady_state`` zeroes ``total_diff`` and appends
        ``der = 0`` residuals."""
        raise NotImplementedError

    def constrained(self, out: List[str], cp: CodePlan,
                    space: CompileSpace) -> None:
        raise VarError("prescribed-balance execution is not supported for " + self.target)


def emit_plan(cp: CodePlan, space: CompileSpace, d: Dialect) -> str:
    """Walk a ``CodePlan`` once, asking ``d`` for each emitted line."""
    out: List[str] = list(d.header(cp))
    d.sparse_names = {mx.name or inst_name(mx.instance)
                      for mx in cp.matrices}

    for mx in cp.matrices:
        out.append(d.matrix(mx, space))
    if cp.matrices:
        out.append("")

    for t in cp.tables:
        out.append(d.surface_table(t, space))
    if cp.tables:
        out.append("")

    # §22: the referenced-model registry the plan was built from —
    # per-occurrence segment markers inside the body refer to these.
    for occ in cp.occurrences:
        frag = occ.get("comp", "").rsplit("/", 1)[-1] or occ["path"]
        out.append("%s occurrence %s -> %s" % (
            d.comment, frag, occ.get("refersTo") or occ["path"]))
    if cp.occurrences:
        out.append("")

    # main function prologue goes into ``body`` — extracted
    # occurrence helpers splice between the registry and the def.
    body: List[str] = list(d.fn_open(cp))
    for st in cp.states:
        body.append(d.state_unpack(st, space))
    for p in cp.params + cp.inputs:
        if p.kind == "constant" and p.value is not None:
            continue                      # inlined by the renderer
        body.append(d.param(p, space))

    state_lhs = {(s.occurrence, s.entity_type, s.var): s for s in cp.states}
    emitted_gathers = set()
    gather_grps = gather_groups(cp)
    # names bound so far — a gather may only emit once every piece's
    # peer is in scope; starts with the prologue's binds and grows
    # with each level's produced lhs names.
    bound = {st.name or inst_name(st.instance) for st in cp.states}
    bound.update(p.name or inst_name(p.instance)
                 for p in cp.params + cp.inputs)

    # §22 call-style markers: contiguous block runs labelled by the
    # occurrence that owns them — the artefact boundary shows up in
    # the emitted source without constraining the global schedule.
    occ_label = {"": "host model"}
    for occ in cp.occurrences:
        frag = occ.get("comp", "").rsplit("/", 1)[-1] or occ["path"]
        occ_label[occ["path"]] = "occurrence %s (%s)" % (
            frag, occ.get("refersTo") or occ["path"])
    occ_paths = set(occ_label) - {""}
    current_occ: Any = None    # sentinel: no segment labelled yet
    occ_fns: List[str] = []    # extracted helpers, spliced pre-main

    # var IRI → emitted local name, so an occurrence helper's
    # signature can name the locals it consumes.
    var_name: Dict[str, str] = {}
    for slot in list(cp.params) + list(cp.inputs) + list(cp.gathers):
        var_name[slot.var] = slot.name or inst_name(slot.instance)
    for st in cp.states:
        var_name[st.var] = st.name or inst_name(st.instance)
    for lvl_ in cp.levels:
        for b_ in lvl_:
            var_name[b_.lhs] = b_.lhs_name or inst_name(b_.lhs_instance)

    def _name_of(b: PlanBlock, var: str) -> str:
        return (var_name.get(var)
                or name_map(cp, b.occurrence, b.entity_type).get(var)
                or inst_name(var))

    def _mark(path: str) -> None:
        nonlocal current_occ
        if path != current_occ:
            current_occ = path
            body.append(d.occ_comment(occ_label.get(path, path)))

    def _extract_def(level: int, occ: str,
                     members: List[PlanBlock]):
        """Emit one occurrence's same-level blocks as a helper
        function into ``occ_fns``; returns ``(fn, ext, defined)``
        for the call site (sequential or spawned)."""
        frag = re.sub(r"\W", "_",
                      occ.rsplit("/Composite_", 1)[-1] or occ)
        fn = "_occ_%s_L%d" % (frag, level)
        defined = [b.lhs_name or inst_name(b.lhs_instance)
                   for b in members]
        ext: List[str] = []
        for b in members:
            for v in b.inputs:
                nm = _name_of(b, v)
                if nm not in defined and nm not in ext:
                    ext.append(nm)
        occ_fns.append(d.comment + " " + occ_label.get(occ, occ))
        occ_fns.extend(d.occ_fn_open(fn, ext, defined))
        for b in members:
            rhs = d.render_rhs(b, space, name_map(cp, b.occurrence, b.entity_type))
            occ_fns.extend(d.assign(b, rhs))
        occ_fns.extend(d.occ_fn_close(defined))
        occ_fns.append("")
        return fn, ext, defined

    def _call_expr(fn: str, ext: List[str]) -> str:
        """Bare call expression — used both by the sequential call
        site hook and as a task body when a level is parallel."""
        return "%s(%s)" % (fn, ", ".join(ext))

    if cp.constraints:
        d.constrained(body, cp, space)
    extractable = d.occ_fns and bool(occ_paths)
    for level, lvl in enumerate([] if cp.constraints else cp.levels):
        body.append(d.level_comment(level))
        # gather consumption is by EMITTED NAME, not var IRI — a var
        # instanced on several entity types shares the IRI, and an
        # early level consuming one instance must not drag siblings'
        # gathers ahead of their peers (charge_03: fe on dl_metal vs
        # on conduction_transport, produced at a later level).
        consumed = set()
        for b in lvl:
            nm_ = name_map(cp, b.occurrence, b.entity_type)
            consumed.update(nm_.get(v) or _name_of(b, v)
                            for v in b.inputs)
        for sibs in gather_grps:
            g = sibs[0]
            gn = g.name or inst_name(g.instance)
            if g.instance in emitted_gathers or gn not in consumed:
                continue
            # peer readiness — pieces with mapped positions read the
            # peer; empty (zero-contact) gathers read nothing.
            if any(s.map and (s.peer_name or inst_name(s.peer_instance))
                   not in bound for s in sibs):
                continue
            emitted_gathers.add(g.instance)
            body.append(d.gather(g, space)
                        if len(sibs) == 1
                        else d.gather_multi(sibs, space))
            bound.add(gn)
        loops_here: Dict[int, List[PlanBlock]] = {}
        groups: Dict[str, List[PlanBlock]] = {}
        inlines: List[PlanBlock] = []
        for b in lvl:
            if b.loop >= 0:
                loops_here.setdefault(b.loop, []).append(b)
                continue
            # loop-free non-state blocks of a referenced occurrence
            # lift into a helper function; state/loop blocks stay
            # inline (dy writes and global solves are not cones).
            if (extractable and b.occurrence
                    and (b.occurrence, b.entity_type, b.lhs) not in state_lhs):
                groups.setdefault(b.occurrence, []).append(b)
            else:
                inlines.append(b)
        # §22 level-parallel: >=2 independent units in a level spawn
        # as tasks; the fetch barrier binds every produced name
        # before any loop (a global solve) runs.  dy writes happen at
        # the barrier so tasks share no mutable state.
        parallel = d.level_tasks and (
            len(inlines) + len(groups)) > 1
        if parallel:
            spawns: List[str] = []
            fetches: List[Tuple[int, List[str], Any]] = []
            tid = 0
            for b in inlines:
                if occ_paths:
                    _mark(b.occurrence)
                rhs = d.render_rhs(b, space,
                                   name_map(cp, b.occurrence, b.entity_type))
                st = state_lhs.get((b.occurrence, b.entity_type, b.lhs))
                if st is not None:
                    spawns.append(d.task_spawn(tid, rhs))
                    fetches.append((tid, [], st))
                else:
                    spawns.append(d.task_spawn(tid, rhs))
                    nm = b.lhs_name or inst_name(b.lhs_instance)
                    fetches.append((tid, [nm], None))
                tid += 1
            for occ, members in groups.items():
                fn, ext, defined = _extract_def(level, occ, members)
                _mark(occ)
                spawns.append(d.task_spawn(tid, _call_expr(fn, ext)))
                fetches.append((tid, defined, None))
                tid += 1
            body.extend(spawns)
            for tid_, binds, st_ in fetches:
                body.append(d.task_fetch(tid_, binds, st_))
        else:
            for b in inlines:
                if occ_paths:
                    _mark(b.occurrence)
                rhs = d.render_rhs(b, space,
                                   name_map(cp, b.occurrence, b.entity_type))
                st = state_lhs.get((b.occurrence, b.entity_type, b.lhs))
                if st is not None:
                    body.extend(d.state_assign(st, b, rhs, space))
                else:
                    body.extend(d.assign(b, rhs))
            for occ, members in groups.items():
                fn, ext, defined = _extract_def(level, occ, members)
                _mark(occ)
                body.append(d.occ_fn_call(fn, ext, defined))
        for loop_id, blocks in sorted(loops_here.items()):
            if occ_paths:
                span = sorted({b.occurrence for b in blocks})
                if len(span) == 1:
                    _mark(span[0])
                else:
                    body.append(d.occ_comment(
                        "coupling loop across " + " + ".join(
                            occ_label.get(p, p) for p in span)))
                    current_occ = None
            d.loop(body, loop_id, blocks, space, cp)
        for b in lvl:
            bound.add(b.lhs_name or inst_name(b.lhs_instance))
    if cp.outputs:
        d.output_tap(body, cp, space)
    body.extend(d.fn_close())
    if d.occ_fns_at_end:
        out.extend(body)
        out.extend(occ_fns)
    else:
        out.extend(occ_fns)
        out.extend(body)
    if cp.outputs:
        d.outputs_fn(out, cp, space)
    if cp.states:
        d.initial(out, cp, t0_layout(cp), space)
    d.footer(out, cp, space)
    return "\n".join(out)


def data_kinds(cp: CodePlan) -> set:
    """Which ``model_data.json`` sections are populated — dialects
    emit only the matching loader helpers."""
    kinds = set()
    if cp.matrices:
        kinds.add("matrices")
    if any(p.values is not None for p in cp.params + cp.inputs):
        kinds.add("values")
    if any(s.ic_source == "cells" and s.ic_values is not None
           for s in cp.states):
        kinds.add("ics")
    if cp.tables:
        kinds.add("tables")
    return kinds


def emit_data(cp: CodePlan, space: CompileSpace) -> str:
    """The shared ``model_data.json`` — the language-neutral half of
    the data/code split: incidence matrices plus the value and IC
    tables, keyed by the emitted identifiers the generated code
    references (``_mx``/``_tab``/``_ictab``)."""
    out: Dict[str, Any] = {"matrices": {}, "values": {}, "ics": {},
                           "tables": {}}
    for t in cp.tables:
        # R-DATA-15 opaque surface grids — axes in signature order,
        # values flat row-major; the runtime helper reshapes.
        out["tables"][t["name"]] = {
            "axes": t["axes"], "values": t["values"],
            "method": t.get("method", "").rsplit("#", 1)[-1],
        }
    for mx in cp.matrices:
        nm = mx.name or inst_name(mx.instance)
        i = [r for r, _, _ in mx.entries]
        j = [c for _, c, _ in mx.entries]
        m, n = len(mx.rows), len(mx.cols)
        if mx.indices:
            # The literal must follow the variable's *declared* index
            # order — the checker computes tensor axes from it.  The
            # plan builds rows=nodes/cols=arcs; when the declared
            # order puts the arc index first the COO transposes.
            first = next(iter(mx.indices.values()))
            if first != mx.rows and first == mx.cols:
                i, j, m, n = j, i, n, m
        out["matrices"][nm] = {"m": m, "n": n, "i": i, "j": j,
                               "v": [s for _, _, s in mx.entries]}
    for p in cp.params + cp.inputs:
        if p.values is None:
            continue
        nm = p.name or inst_name(p.instance)
        out["values"][nm] = {"flat": p.values,
                             "dims": bound_dims(p.indices)}
    for st in cp.states:
        if st.ic_source != "cells" or st.ic_values is None:
            continue
        nm = st.name or inst_name(st.instance)
        out["ics"][nm] = {"flat": st.ic_values,
                          "dims": bound_dims(st.indices)}
    return json.dumps(out, indent=1)
