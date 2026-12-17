from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Callable, Optional

from .checker import check
from .compile_space import CompileSpace
from .errors import AmbiguousVariableError, VarError
from .parser import ParseError, parse
from .syntax import Var


def _var_symbols(node, out=None) -> list:
    """Collect every ``Var`` name in a parsed expression tree."""
    if out is None:
        out = []
    if isinstance(node, Var):
        out.append(node.name)
    elif dataclasses.is_dataclass(node) and not isinstance(node, type):
        for field in dataclasses.fields(node):
            _var_symbols(getattr(node, field.name), out)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _var_symbols(item, out)
    elif isinstance(node, dict):
        for item in node.values():
            _var_symbols(item, out)
    return out


def build_report(ctx, graph_iri: str | None, owners: Callable,
                 elsewhere: Optional[Callable] = None,
                 anchored: Optional[Callable] = None) -> dict:
    variables = ctx.variables()
    # §41: indices whose element space only exists in binding scope —
    # the reference coordinate X binds the entity's contact arcs at
    # instantiation.  Declared-space typing of expressions using
    # X-indexed operands (σ laws) cannot reproduce their declared LHS
    # signature by construction; the instantiation check covers them.
    bound_scope_indices = {
        i.iri for i in ctx.indices().values()
        if i.aliases.get("index_source") == "coordinate"}
    rows = []
    for v in sorted(variables.values(), key=lambda v: v.iri):
        for key, eq in sorted(getattr(v, "equations", {}).items()):
            row = {
                "variable": v.iri, "label": v.label, "equation": eq["iri"],
                "equation_id": key, "network": v.network,
                "graphs": owners(eq["iri"], False),
                "rhs": eq.get("rhs", ""), "status": "consistent",
                "declared": {"units": v.units.as_list(), "indices": v.index_structures},
                "derived": None, "operands": [], "findings": [],
            }
            space = CompileSpace(
                variables, ctx.indices(), v.network, eq.get("network") or v.network,
                accessible_networks=ctx.accessible_networks(eq.get("network") or v.network),
                network_tree=ctx.tree(),
            )
            expr = None
            try:
                expr = parse(row["rhs"])
                checked = check(expr, space, Var(v.iri))
            except (ParseError, VarError) as exc:
                row["status"] = "error"
                row["findings"].append({"code": type(exc).__name__, "message": str(exc)})
                # An unresolvable operand may exist outside this artefact's
                # scope — a misplaced variable or a missing pin.  Surface
                # where the label lives so the diagnosis is immediate.
                if isinstance(exc, VarError) and expr is not None and elsewhere:
                    for symbol in _var_symbols(expr):
                        try:
                            space.resolve(symbol)
                            continue
                        except AmbiguousVariableError:
                            continue  # resolves, just ambiguously
                        except VarError:
                            pass
                        found = elsewhere(symbol.rsplit("!", 1)[-1]) or {}
                        where = "; ".join(
                            "%s at %s" % (g, ", ".join(sorted(iris)))
                            for g, iris in sorted(found.items()))
                        if where:
                            row["findings"].append({
                                "code": "out_of_scope",
                                "message": (
                                    "operand %r is not resolvable here but "
                                    "label %r is declared %s — misplaced "
                                    "variable or missing pin"
                                    % (symbol, symbol.rsplit("!", 1)[-1],
                                       where)),
                            })
                rows.append(row)
                continue
            row["derived"] = {"units": checked.units.as_list(), "indices": checked.indices}
            bound_scope = False
            for iri in sorted(checked.incidence):
                operand = variables.get(iri)
                if operand is not None:
                    row["operands"].append({
                        "iri": iri, "label": operand.label,
                        "units": operand.units.as_list(), "indices": operand.index_structures,
                        "graphs": owners(iri, True),
                    })
                    if bound_scope_indices.intersection(
                            operand.index_structures):
                        bound_scope = True
            fields = ("units",) if bound_scope else ("units", "indices")
            for field in fields:
                declared, derived = row["declared"][field], row["derived"][field]
                differs = declared != derived if field == "units" else set(declared) != set(derived)
                if differs:
                    row["findings"].append({
                        "code": field + "_mismatch",
                        "message": "Declared %s differ from the expression result" % field,
                    })
            if row["findings"]:
                row["status"] = "error"
            elif bound_scope:
                row["status"] = "bound-scope"
                row["findings"].append({
                    "code": "bound_scope",
                    "message": ("Uses a coordinate-indexed operand "
                                "(σ[X]) — index typing resolves in "
                                "binding scope at instantiation; "
                                "only units are compared here."),
                })
            rows.append(row)
    # (network, label) is the reference-resolution key — duplicates in
    # the same domain silently bind network!label to whichever subject
    # iterates first.  Writes are guarded; collisions can still arrive
    # via pin changes or pre-guard data, so the report flags them
    # passively wherever they appear in the artefact's scope.
    by_name: dict = {}
    for iri, var in variables.items():
        if var.label:
            by_name.setdefault((var.network, var.label), []).append(iri)
    collisions = [
        {"network": network, "label": label,
         "variables": sorted(iris),
         "graphs": {iri: owners(iri, True) for iri in sorted(iris)}}
        for (network, label), iris in sorted(by_name.items())
        if len(iris) > 1
    ]
    # Cross-network label overlaps — legal by design (network
    # qualification disambiguates) but treacherous: unqualified
    # references resolve by network-tree distance, and label-keyed
    # tooling outside the resolver picks one arbitrarily (the
    # r-as-position vs r-as-reaction-rate incident).  Advisory only —
    # distinct from ``collisions``, which are forbidden duplicates in
    # the same domain.
    by_label: dict = {}
    for iri, var in variables.items():
        if var.label:
            by_label.setdefault(var.label, {}).setdefault(
                var.network, []).append(iri)
    label_overlaps = [
        {"label": label,
         "networks": {net: sorted(iris)
                      for net, iris in sorted(nets.items())},
         "graphs": {iri: owners(iri, True)
                    for iris in nets.values() for iri in sorted(iris)}}
        for label, nets in sorted(by_label.items())
        if len(nets) > 1
    ]
    # Shadow copies — the one-graph-one-record invariant.  Writes are
    # routed to the owning graph, but nothing cleans copies stranded
    # by migrations or pre-guard data, so a subject can carry triples
    # in several graphs at once (the E_51 split-record incident: the
    # ontology copy carried the new rhs while the library shadow kept
    # the old one — silent split-brain).  Equation rows already expose
    # per-row ``graphs``; here the same check runs for the variables
    # themselves, since a shadowed variable record corrupts every
    # resolution that merges the two copies.  Passive like collisions:
    # detection, not enforcement — cleanup is a curation gesture.
    # R-DATA-24 sparse anchors (type + hasEquation only) are the ruled
    # foreign-alternative mechanism, not shadows — the ``anchored``
    # exemption removes them before the multi-ownership test.
    shadows = []
    for iri, var in sorted(variables.items()):
        gs = set(owners(iri, True))
        if anchored:
            gs -= set(anchored(iri))
        if len(gs) > 1:
            shadows.append({"subject": iri, "kind": "variable",
                            "label": var.label, "graphs": sorted(gs)})
    seen_eq = set()
    for var in variables.values():
        for eq in (getattr(var, "equations", {}) or {}).values():
            if eq["iri"] in seen_eq:
                continue
            seen_eq.add(eq["iri"])
            gs = owners(eq["iri"], False)
            if len(gs) > 1:
                shadows.append({"subject": eq["iri"], "kind": "equation",
                                "label": eq.get("internal_id") or "",
                                "graphs": sorted(gs)})
    report = {"graph": graph_iri, "equations": rows,
              "collisions": collisions,
              "label_overlaps": label_overlaps,
              "shadows": shadows,
              "summary": {s: sum(r["status"] == s for r in rows)
                          for s in ("error", "bound-scope", "consistent")}}
    report["revision"] = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
    return report
