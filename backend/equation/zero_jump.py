"""R-EQ-18 zero-jump curation diagnostic (ruled 2026-12-30).

A piecewise form feeding conserved-quantity inventory must be
continuous at its branch boundaries — a jump there is inventory
creation the conservation audit cannot see.  The obligation is
EQUATION-level: an equation is marked with
``promo:continuityRequirement → contreq_zero_jump``; alternatives
on the same variable differ by form (sharp provenance parent vs
curated smooth child).  Unmarked equations carry no obligation —
their jumps are reported as advisories, never errors.

The diagnostic is passive and numeric, never a write-path gate.
For each ``Piecewise(cond, below, above)`` in a canonical RHS:

- The *axis* is the single unvalued variable inside ``cond``.
- ``cond`` is required to be affine in the axis — evaluated at
  probe points 0/1/0.5; the root is then the affine solution.
  Non-affine conditions are an honest refusal: locating a
  general root is solver machinery, not a curation scan.
- Both branches are evaluated at the root; the jump is
  ``above(root) − below(root)`` (the ``above`` branch wins at
  zero by the expression semantics).

Operand values come from a caller-supplied resolver — the data+
closure joint check resolves them through the artefact's
``usesData``/``usesClosure`` pins.  Unresolvable values produce an
``unresolved`` finding, never a failure: absence of values is a
curation state, not a defect.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, Iterable, List, Optional

from .canonical import (
    ADD, EXPAND_PRODUCT, INDEX_PRESERVING_PRODUCT, PIECEWISE, POWER,
    SUBTRACT, Argument, Expression, IndexReference, NumericConstant,
    VariableReference,
)

#: Relative tolerance on the branch scale for the jump verdict.
_JUMP_RTOL = 1e-9
#: Linearity tolerance for the affine-condition probe.
_AFFINE_RTOL = 1e-9


class _Unvalued(Exception):
    """An operand has no resolvable scalar value."""
    def __init__(self, iri: str):
        super().__init__(iri)
        self.iri = iri


class _Unsupported(Exception):
    """The tree contains operations outside scalar evaluation."""


_UNARY = {
    "inv": lambda x: 1.0 / x,
    "neg": lambda x: -x,
    "ln": math.log,
    "log": math.log10,
    "exp": math.exp,
    "sqrt": math.sqrt,
    "abs": abs,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
}


def _eval_scalar(node: Argument, env: Dict[str, float]) -> float:
    """Evaluate a canonical tree numerically (scalar only).

    ``env`` maps variable IRIs to values.  ``_Unvalued`` for a
    missing value, ``_Unsupported`` for anything outside the
    scalar algebra (indices, reductions, integrals, differentials).
    """
    if isinstance(node, NumericConstant):
        return float(node.value)
    if isinstance(node, IndexReference):
        raise _Unsupported("index reference")
    if isinstance(node, VariableReference):
        if node.iri not in env:
            raise _Unvalued(node.iri)
        return env[node.iri]
    if not isinstance(node, Expression):
        raise _Unsupported(type(node).__name__)
    op = node.operation_iri
    args = node.arguments
    if op == ADD:
        return _eval_scalar(args[0], env) + _eval_scalar(args[1], env)
    if op == SUBTRACT:
        return _eval_scalar(args[0], env) - _eval_scalar(args[1], env)
    if op in (INDEX_PRESERVING_PRODUCT, EXPAND_PRODUCT):
        return _eval_scalar(args[0], env) * _eval_scalar(args[1], env)
    if op == POWER:
        return _eval_scalar(args[0], env) ** _eval_scalar(args[1], env)
    if op == PIECEWISE:
        cond = _eval_scalar(args[0], env)
        # Zero selects the above branch (R-EQ-18 semantics).
        branch = args[2] if cond >= 0 else args[1]
        return _eval_scalar(branch, env)
    name = op.rsplit("#", 1)[-1]
    if name in _UNARY and len(args) == 1:
        return _UNARY[name](_eval_scalar(args[0], env))
    raise _Unsupported(name)


def _variables(node: Argument, out: Optional[set] = None) -> set:
    if out is None:
        out = set()
    if isinstance(node, VariableReference):
        out.add(node.iri)
    elif isinstance(node, Expression):
        for child in node.arguments:
            _variables(child, out)
    return out


def _piecewise_nodes(node: Argument, out: Optional[list] = None) -> list:
    """All ``Piecewise`` nodes in a canonical tree, outer first."""
    if out is None:
        out = []
    if isinstance(node, Expression):
        if node.operation_iri == PIECEWISE:
            out.append(node)
        for child in node.arguments:
            _piecewise_nodes(child, out)
    return out


def _affine_root(cond: Argument, axis: str,
                 env: Dict[str, float]) -> float:
    """Locate ``cond = 0`` when cond is affine in ``axis``.

    Raises ``_Unvalued`` (missing operands), ``_Unsupported``
    (unevaluable), or ``ValueError`` (non-affine or constant).
    """
    def at(x: float) -> float:
        return _eval_scalar(cond, {**env, axis: x})

    f0, f1 = at(0.0), at(1.0)
    a = f1 - f0
    scale = max(abs(f0), abs(f1), 1e-300)
    if abs(a) <= _AFFINE_RTOL * scale:
        raise ValueError("condition is constant in its axis")
    half = at(0.5)
    if abs(half - (f0 + f1) / 2.0) > _AFFINE_RTOL * scale:
        raise ValueError("condition is not affine in its axis — "
                         "root locating is solver machinery, not a "
                         "curation scan")
    return -f0 / a


def audit_piecewise(
    rhs: Argument,
    value_of: Callable[[str], Optional[float]],
    marked: bool,
    equation_iri: str = "",
    variable_iri: str = "",
) -> List[dict]:
    """Zero-jump findings for every Piecewise in ``rhs``.

    ``value_of`` resolves a variable IRI to a scalar or ``None``.
    ``marked`` is whether the equation carries
    ``promo:continuityRequirement → contreq_zero_jump``.
    """
    rows = []

    def base() -> dict:
        return {
            "code": "zero-jump",
            "equation": equation_iri,
            "variable": variable_iri,
            "requirement": "contreq_zero_jump" if marked else None,
        }

    for node in _piecewise_nodes(rhs):
        cond, below, above = node.arguments
        row = base()
        try:
            free = [v for v in _variables(cond) if value_of(v) is None]
            if len(free) > 1:
                raise ValueError(
                    "%d unvalued operands in the condition — axis "
                    "is ambiguous" % len(free))
            axis = free[0] if free else None
            env = {}
            for v in _variables(node):
                if v == axis:
                    continue
                val = value_of(v)
                if val is None:
                    raise _Unvalued(v)
                env[v] = val
            if axis is None:
                level = _eval_scalar(cond, env)
                raise ValueError(
                    "constant condition (level %.6g) — no branch "
                    "boundary exists" % level)
            root = _affine_root(cond, axis, env)
            lo = _eval_scalar(below, {**env, axis: root})
            hi = _eval_scalar(above, {**env, axis: root})
            jump = hi - lo
            scale = max(abs(lo), abs(hi), 1e-300)
            rel = abs(jump) / scale
            row.update({
                "axis": axis, "root": root,
                "below": lo, "above": hi,
                "jump": jump, "rel_jump": rel,
            })
            if rel <= _JUMP_RTOL:
                row["status"] = "consistent"
                row["message"] = "continuous at the branch boundary"
            elif marked:
                row["status"] = "error"
                row["message"] = (
                    "jump %.6g at the branch boundary — this form "
                    "carries the zero-jump requirement" % jump)
            else:
                row["status"] = "advisory"
                row["message"] = (
                    "jump %.6g at the branch boundary — unmarked "
                    "form, reported for curation" % jump)
        except _Unvalued as exc:
            row["status"] = "unresolved"
            row["message"] = ("operand %s has no resolvable value — "
                              "the check needs values through the "
                              "data pins" % exc.iri)
        except (_Unsupported, ValueError) as exc:
            row["status"] = "unresolved"
            row["message"] = str(exc)
        rows.append(row)
    return rows


def audit_equations(
    equations: Iterable[dict],
    value_of: Callable[[str], Optional[float]],
    marked: Callable[[str], bool],
) -> List[dict]:
    """Batch entry: ``equations`` yields dicts with ``iri``,
    ``lhs`` and ``rhs`` (canonical tree)."""
    rows = []
    for eq in equations:
        rhs = eq.get("rhs")
        if rhs is None:
            continue
        rows.extend(audit_piecewise(
            rhs, value_of, marked(eq["iri"]),
            equation_iri=eq["iri"],
            variable_iri=eq.get("lhs", "")))
    return rows
