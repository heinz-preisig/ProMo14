"""Structural bipartite analysis — the var/expr graph as a
residual×unknown incidence matrix, checked by maximum matching.

ProMo's semantics: each residual block claims to determine its lhs
variable; a bound system is well-posed when the bipartite matching
can assign every residual row a distinct unknown slot.  Surplus rows
(structural overdetermination — declared constraints fighting for the
same degrees of freedom) and unmatched columns (underdetermined
variables) are reported as ``Problem`` records so they surface in the
instantiation/codegen ``problems`` payload, not at runtime.

The incidence is **symbolic, slot-level**: a residual slot is a
coordinate tuple in the lhs's bound index space; an operand slot is
incident when its coordinate tuple agrees on every shared index —
the universal rule for elementwise terms, contractions (reduced
indices disappear from the lhs → free matching) and broadcast
factors (absent indices → all-slot incidence).

Two systems are analysed:

- ``balance`` — the per-step solve: algebraic lhs unknowns plus the
  ``d<state>`` rate slots; state variables are given (in ``y``).
- ``t0`` — the initialisation solve: adds the state slots to the
  unknown set and the IC pin / ``initialise`` rows to the residuals.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import maximum_bipartite_matching

from .builder import Problem
from .emit_common import t0_layout
from .plan import CodePlan, PlanBlock, name_map


@dataclass
class _UnknownSet:
    """Emitted unknown names → their index-space and slot offset."""
    names: Dict[str, int] = field(default_factory=dict)   # name → start col
    indices: Dict[str, Dict[str, List[str]]] = field(default_factory=dict)
    size: int = 0


def _slots(indices: Dict[str, List[str]]) -> List[Tuple[str, ...]]:
    """All coordinate tuples in the dict's index order.  Unresolved
    indices (``None``) contribute one anonymous slot, consistent with
    ``_size`` — exact incidence is unknowable for them, but the
    ``unresolved-index`` problem upstream is the authoritative
    diagnostic."""
    keys = list(indices.keys())
    if not keys:
        return [()]
    return [tuple(t) for t in itertools.product(
        *((indices[k] if indices[k] is not None else [""])
          for k in keys))]


def _edges(res_indices: Dict[str, List[str]],
           op_indices: Dict[str, List[str]],
           res_off: int, op_off: int) -> Tuple[List[int], List[int]]:
    """Slot-level incidence pairs between a residual's row range and
    an operand's column range: incident iff the coordinate tuples
    agree on every shared index."""
    rkeys = list(res_indices.keys())
    okeys = list(op_indices.keys())
    shared = [k for k in rkeys if k in op_indices]
    rp = [rkeys.index(k) for k in shared]
    op = [okeys.index(k) for k in shared]
    # group both sides by the shared-coordinate signature
    rsig: Dict[Tuple[str, ...], List[int]] = {}
    for i, t in enumerate(_slots(res_indices)):
        rsig.setdefault(tuple(t[p] for p in rp), []).append(i)
    osig: Dict[Tuple[str, ...], List[int]] = {}
    for j, t in enumerate(_slots(op_indices)):
        osig.setdefault(tuple(t[p] for p in op), []).append(j)
    rows: List[int] = []
    cols: List[int] = []
    for sig, ridx in rsig.items():
        for j in osig.get(sig, []):
            rows.extend(res_off + i for i in ridx)
            cols.extend(op_off + j for _ in ridx)
    return rows, cols


def _operand_name(cp: CodePlan, block: PlanBlock, iri: str) -> Optional[str]:
    """The emitted identifier for a rhs operand var in the block's
    context — the same resolution render_rhs uses."""
    nm = name_map(cp, block.occurrence, block.entity_type).get(iri)
    if nm is not None:
        return nm
    for et in cp.names.get(block.occurrence, {}).values():
        if iri in et:
            return et[iri]
    return None


def _matrix(cp: CodePlan, include_states: bool,
            include_pins: bool) -> Tuple[sp.csr_matrix, List[str],
                                       List[Tuple[PlanBlock, str]]]:
    """The residual×unknown slot biadjacency for one solve, plus the
    unknown-name list and per-row-range residual metadata."""
    spec = t0_layout(cp)
    n_states = len(cp.states) if not include_states else 0
    unknowns = _UnknownSet()
    for nm, sz, idx in spec.unknowns[n_states:]:
        unknowns.names.setdefault(nm, unknowns.size)
        unknowns.indices.setdefault(nm, idx)
        unknowns.size += sz

    rows: List[int] = []
    cols: List[int] = []
    meta: List[Tuple[PlanBlock, str]] = []
    off = 0
    for block, term in spec.residuals:
        rsize = _size(block)
        meta.append((block, term))
        # term edge: the residual defines ``term`` — diagonal
        # incidence at matching coordinates.
        if term in unknowns.names:
            r, c = _edges(block.lhs_indices, unknowns.indices[term],
                          off, unknowns.names[term])
            rows += r
            cols += c
        # operand edges through the equation's declared incidence.
        for iri in block.inputs:
            nm = _operand_name(cp, block, iri)
            if nm is None or nm == term or nm not in unknowns.names:
                continue
            r, c = _edges(block.lhs_indices, unknowns.indices[nm],
                          off, unknowns.names[nm])
            rows += r
            cols += c
        off += rsize

    if include_pins:
        # IC pins / initialise rows — one diagonal row per state slot.
        states = {s.name or s.instance: s for s in cp.states}
        for st in cp.states:
            nm = st.name or st.instance
            if nm not in unknowns.names:
                continue
            for i in range(st.size):
                rows.append(off + i)
                cols.append(unknowns.names[nm] + i)
            off += st.size

    if off == 0 or unknowns.size == 0:
        return sp.csr_matrix((0, unknowns.size)), [], meta
    B = sp.csr_matrix(
        (np.ones(len(rows)), (rows, cols)),
        shape=(off, unknowns.size), dtype=bool)
    B.sum_duplicates()
    return B, list(unknowns.names), meta


def _size(block: PlanBlock) -> int:
    """Slot count of a residual block.  Unresolved indices (``None``
    element sets — already reported as ``unresolved-index`` problems
    upstream) degrade to size 1, matching plan.py's convention, so the
    structural check completes instead of masking that report."""
    n = 1
    for v in block.lhs_indices.values():
        n *= max(1, len(v or []))
    return n


def _row_block(meta: List[Tuple[PlanBlock, str]],
               row: int) -> Tuple[PlanBlock, str]:
    off = 0
    for block, term in meta:
        sz = _size(block)
        if row < off + sz:
            return block, term
        off += sz
    return meta[-1]


def structural_diagnostics(cp: CodePlan) -> List[Problem]:
    """Maximum-matching report on the emitted solve's bipartite
    incidence — surplus residual rows (overdetermined equations) and
    unmatched unknown slots (underdetermined variables)."""
    problems: List[Problem] = []
    for which, inc_states, inc_pins in (
            ("balance", False, False), ("t0", True, True)):
        B, names, meta = _matrix(cp, inc_states, inc_pins)
        if B.shape[0] == 0 or B.shape[1] == 0:
            continue
        m = maximum_bipartite_matching(B)
        matched_rows = set(m[m >= 0])
        free_cols = {j for j, mj in enumerate(m) if mj < 0}
        over: Dict[str, List[str]] = {}
        for row in range(B.shape[0]):
            if row in matched_rows:
                continue
            block, term = _row_block(meta, row)
            key = "%s|%s|%s" % (block.occurrence, block.entity_type,
                                block.equation)
            over.setdefault(key, []).append(term)
        for key, terms in sorted(over.items()):
            occ, et, eq = key.split("|")
            problems.append(Problem(
                kind="overdetermined-equation",
                message=("%s solve: equation %s contributes %d surplus "
                         "residual row(s) for [%s] — declared constraints "
                         "compete for the same unknown slots"
                         % (which, eq.rsplit("#", 1)[-1] or eq,
                            len(terms), ", ".join(sorted(set(terms))))),
                entity_type=et or None,
                var=eq))
        # unknown columns nobody can determine — free directions
        under: List[str] = []
        starts = {v: k for k, v in enumerate(names)}
        for j in sorted(free_cols):
            nm = None
            for name, start in sorted(starts.items(), key=lambda kv: kv[1]):
                if j < start:
                    break
                nm = name
            under.append(nm or "col%d" % j)
        if under:
            problems.append(Problem(
                kind="underdetermined-variable",
                message=("%s solve: unknown slots with no claiming "
                         "residual — %s"
                         % (which, ", ".join(sorted(set(u for u in under
                                                        if u))))),
                var=under[-1] if under else None))
    return problems
