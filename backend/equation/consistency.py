from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Callable, Optional

from .checker import check
from .compile_space import CompileSpace
from .errors import AmbiguousVariableError, VarError
from .parser import ParseError, parse
from .syntax import Group, IndexPreservingProduct, UFunc, Var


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


def _ungrouped(node):
    """Ignore parentheses — grouping is surface syntax, never algebra."""
    while isinstance(node, Group):
        node = node.body
    return node


def _resolve_symbol(symbol: str, space) -> str | None:
    try:
        return space.resolve(symbol).variable.iri
    except VarError:
        return None


def _conversion_shape(expr, space, conversion_units) -> tuple[bool, list]:
    """Analyse the conversion-equation shape ruled for R-DATA-26.

    Returns ``(valid, conversion_iris)``.  A valid conversion equation is
    exactly a binary index-preserving product of one conversion constant
    (optionally wrapped in ``inv(...)`` for the reverse direction) and one
    other variable.  Detection deliberately checks the parsed tree, not
    just incidence: a fitted form that consumes a conversion constant
    directly has the wrong algebra even when its units happen to match
    (the constants are dimensionless, so dimensional analysis is blind).
    """
    conversion_iris = []
    for symbol in _var_symbols(expr):
        iri = _resolve_symbol(symbol, space)
        if iri in conversion_units and iri not in conversion_iris:
            conversion_iris.append(iri)
    if not conversion_iris:
        return True, []

    node = _ungrouped(expr)
    if not isinstance(node, IndexPreservingProduct):
        return False, conversion_iris
    factors = []
    for side in (node.left, node.right):
        side = _ungrouped(side)
        inverse = False
        if isinstance(side, UFunc) and side.name == "inv":
            inverse = True
            side = _ungrouped(side.arg)
        if not isinstance(side, Var):
            return False, conversion_iris
        iri = _resolve_symbol(side.name, space)
        if iri is None:
            return False, conversion_iris
        factors.append((iri, inverse))
    constants = [(iri, inv) for iri, inv in factors if iri in conversion_units]
    others = [(iri, inv) for iri, inv in factors if iri not in conversion_units]
    valid = (
        len(constants) == 1
        and len(others) == 1
        and not others[0][1]  # inv() licenses the constant, never the quantity
    )
    return valid, conversion_iris


def audit_conversion_shape(expr, space, conversion_units, declared_units,
                           variable_iri, equation_iri) -> tuple[list, set]:
    """Passive R-DATA-26 conversion-validation rows for one parsed rhs.

    Returns ``(rows, used_unit_compositions)``.  The analysis needs only
    the parse tree plus symbol resolution, deliberately not a successful
    semantic check: a contaminated fitted form may fail ordinary unit
    algebra first, but the curation diagnostic must still say why the
    conversion spelling is malformed.
    """
    rows = []
    used_units = set()
    valid_shape, conversion_iris = _conversion_shape(
        expr, space, conversion_units)
    if not conversion_iris:
        return rows, used_units
    if valid_shape:
        for conversion in conversion_iris:
            used_units.add(conversion_units[conversion])
    else:
        rows.append({
            "severity": "error",
            "code": "conversion-shape",
            "variable": variable_iri,
            "equation": equation_iri,
            "conversions": conversion_iris,
            "message": (
                "an equation referencing a conversion constant must be "
                "exactly the constant (optionally inside inv(...)) "
                "multiplied by one other variable — forms consume scaled "
                "variables, never constants"),
        })
    for conversion in conversion_iris:
        unit = conversion_units[conversion]
        if unit not in declared_units:
            rows.append({
                "severity": "error",
                "code": "undeclared-conversion",
                "variable": variable_iri,
                "equation": equation_iri,
                "conversion": conversion,
                "unit": unit,
                "message": (
                    "conversion uses a scaled unit composition the artefact "
                    "does not declare in its inputUnitConvention metadata"),
            })
    return rows, used_units


def audit_internal_ids(entries) -> list:
    """Passive ID-conformance audit (ruled 2026-12-24).

    ``entries`` is an iterable of ``(type_frag, internal_id, subject,
    graph)`` rows for every counter-class subject dataset-wide —
    Variable (``V``), Equation (``E``), Index (``I``).  Species and
    modeller records are exempt by design: their internalID is the
    IRI fragment, derived not minted.  Two checks: format
    (``<prefix>_<digits>``) and dataset-wide uniqueness — a collision
    means two subjects share a codegen name and emitted ``par[...]``
    keys collide silently.  Detection, not enforcement: rows surface
    in the report, cleanup is a curation gesture.
    """
    import re
    findings = []
    shape = re.compile(r"^E_(\d+)$")
    by_id = {}
    for type_frag, internal_id, subject, graph in entries:
        if type_frag not in ("Variable", "Equation", "Index"):
            continue
        if not internal_id:
            findings.append({"kind": "id-missing", "subject": subject,
                             "graph": graph})
            continue
        # The numeric-format invariant is equations-only: the printed
        # document hyperlinks by number.  Variables and indices may
        # carry deterministic seed frags (const_F, idx_arc_mass) —
        # server-generated by the floor machinery, reproducible by
        # construction; uniqueness below is their only invariant.
        if type_frag == "Equation" and not shape.match(internal_id):
            findings.append({"kind": "id-format", "subject": subject,
                             "internal_id": internal_id, "graph": graph})
            continue
        by_id.setdefault(internal_id, []).append((subject, graph))
    for internal_id, uses in sorted(by_id.items()):
        subjects = {s for s, _ in uses}
        if len(subjects) > 1:
            findings.append({"kind": "id-collision", "internal_id": internal_id,
                             "subjects": sorted(subjects),
                             "graphs": sorted({g for _, g in uses})})
    return findings


def build_report(ctx, graph_iri: str | None, owners: Callable,
                 elsewhere: Optional[Callable] = None,
                 anchored: Optional[Callable] = None,
                 id_entries: Optional[Callable] = None,
                 conversion_units: Optional[Callable] = None,
                 declared_conventions: Optional[Callable] = None) -> dict:
    variables = ctx.variables()
    conv_units = conversion_units() if conversion_units else {}
    declared_units = set(declared_conventions() if declared_conventions else [])
    unit_convention_rows = []
    used_units = set()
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
                conv_rows, conv_used = audit_conversion_shape(
                    expr, space, conv_units, declared_units, v.iri, eq["iri"])
                unit_convention_rows.extend(conv_rows)
                used_units.update(conv_used)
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
    for unit in sorted(declared_units - used_units):
        unit_convention_rows.append({
            "severity": "advisory",
            "code": "declared-unused",
            "unit": unit,
            "message": (
                "the artefact declares this input-unit convention but no "
                "well-formed conversion equation uses it — stale declaration "
                "or missing conversion algebra"),
        })
    report = {"graph": graph_iri, "equations": rows,
              "collisions": collisions,
              "label_overlaps": label_overlaps,
              "shadows": shadows,
              "id_audit": audit_internal_ids(id_entries()) if id_entries else [],
              "unit_conventions": unit_convention_rows,
              "summary": {s: sum(r["status"] == s for r in rows)
                          for s in ("error", "bound-scope", "consistent")}}
    report["revision"] = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
    return report
