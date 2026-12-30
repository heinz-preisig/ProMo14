"""FastAPI service for the equation editor.

Endpoints (mounted under ``/api/equation`` by ``backend.main``):

- ``POST /parse`` — syntax-only parse; returns the AST as JSON.
- ``POST /check`` — parse + semantic check against a caller-supplied
  compile context (variables, indices, networks). Returns inferred units,
  index structures and the variable incidence list.

The check endpoint takes the context in the request body for now; once the
ontology/graph store lands it will resolve the context from a graph IRI
instead.
"""

from __future__ import annotations

import json
import re
from dataclasses import fields, is_dataclass
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator
from rdflib import Graph, URIRef, Literal
from rdflib.namespace import RDF, RDFS

from backend.core.graph_store import PROMO, get_store
from backend.core.iri import (
    canonical_graph_iri,
    equation_iri,
    expression_iri,
    is_absolute,
    variable_iri,
)
from backend.ontology.models import VariableRecord
from backend.core.deps import editable_param, graph_param, resolve_graph
from backend.ontology.rdf_context import (
    RdfContext,
    _domain_membership,
    _network,
    scoped_context,
)

from .canonical import Argument, from_checked
from .canonical_rdf import (
    RHS_EXPRESSION,
    attach_rhs_expression,
    clear_expression,
)
from .checker import check
from .codegen import TARGETS, render
from .compile_space import CompileSpace, Index, Variable, kind_tag
from .consistency import build_report
from .context import DictContext
from .document import (
    PdfCompileError,
    build_document,
    compile_pdf,
    pdf_available,
    validate_latex_alias,
)

from .errors import VarError
from .parser import ParseError, parse
from .syntax import Instantiate, Node, Var
from .units import Units

import copy

router = APIRouter()


# ---------------------------------------------------------------------------
# AST serialisation
# ---------------------------------------------------------------------------

def node_to_dict(node: Node) -> Dict[str, Any]:
    """Serialise a ``syntax.Node`` tree to plain JSON-able dicts."""
    if not is_dataclass(node):
        return {"type": type(node).__name__, "value": node}
    out: Dict[str, Any] = {"type": type(node).__name__}
    for f in fields(node):
        v = getattr(node, f.name)
        if isinstance(v, tuple):
            out[f.name] = [node_to_dict(x) for x in v]
        elif is_dataclass(v):
            out[f.name] = node_to_dict(v)
        elif v is None or isinstance(v, (str, int, float, bool)):
            out[f.name] = v
        else:
            out[f.name] = str(v)
    return out


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class ParseRequest(BaseModel):
    text: str


class ParseResponse(BaseModel):
    ok: bool
    ast: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class EquationIn(BaseModel):
    iri: str = ""
    internal_id: Optional[str] = None
    lhs: str = ""
    rhs: str = ""
    rhs_latex: Optional[str] = None
    equation_class: Optional[str] = None
    # R-EQ-18: ontology-seeded continuity-requirement instance IRI
    # (contreq_*), or null to clear.  Absent key preserves the mark.
    continuity_requirement: Optional[str] = None
    network: Optional[str] = None
    domain_iri: Optional[str] = None
    incidence_list: List[str] = Field(default_factory=list)
    doc: str = ""
    created: Optional[str] = None
    modified: Optional[str] = None


# Variable labels must be valid expression-language identifiers — the
# same rule the lexer applies (parser.py): letters, digits, underscore,
# not starting with a digit.  The ``!`` qualifier is for references,
# never part of a variable's own label.
_VARIABLE_LABEL_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


class VariableIn(BaseModel):
    iri: str
    label: str
    network: str
    domain_iri: Optional[str] = None
    #: §24 derived kind tag; ``None`` = derive from ``classifications``.
    type: Optional[str] = None
    units: List[int] = Field(default_factory=lambda: [0] * 8)
    index_structures: List[str] = Field(default_factory=list)
    internal_id: Optional[str] = None
    aliases: Dict[str, str] = Field(default_factory=dict)
    doc: str = ""
    port_variable: bool = False
    #: Frozen = proven/checked — edits and deletes 409 until unfrozen.
    frozen: bool = False
    tokens: List[str] = Field(default_factory=list)
    token_vector: Optional[Dict[str, int]] = None  # §24 algebraic signature
    value: Optional[str] = None  # pre-bound promo:value (constants)
    equations: Dict[str, EquationIn] = Field(default_factory=dict)
    # Multi-axis classifications: axis IRI -> axis term IRI.
    classifications: Dict[str, str] = Field(default_factory=dict)

    @field_validator("label")
    @classmethod
    def _label_is_identifier(cls, v: str) -> str:
        if not _VARIABLE_LABEL_RE.match(v):
            raise ValueError(
                f"invalid variable label {v!r}: must match "
                "[a-zA-Z_][a-zA-Z0-9_]*"
            )
        return v

    @field_validator("index_structures")
    @classmethod
    def _indices_are_unique(cls, value: List[str]) -> List[str]:
        if len(value) != len(set(value)):
            raise ValueError("index structure must not repeat an index")
        return value

class IndexIn(BaseModel):
    iri: str
    label: str
    network: str = "root"
    domain_iri: Optional[str] = None
    index_class: str = "index"
    aliases: Dict[str, str] = Field(default_factory=dict)
    token: Optional[str] = None
    short_name: Optional[str] = None
    sub_index_of: Optional[str] = None
    selector: Optional[str] = None


class CheckRequest(BaseModel):
    text: str
    variables: List[VariableIn] = Field(default_factory=list)
    indices: List[IndexIn] = Field(default_factory=list)
    variable_definition_network: str = "root"
    variable_definition_domain_iri: Optional[str] = None
    expression_definition_network: str = "root"
    expression_definition_domain_iri: Optional[str] = None
    lhs: Optional[str] = None  # LHS variable label, needed for Root()
    # parent -> children domain tree; used to compute accessible networks
    network_tree: Dict[str, List[str]] = Field(default_factory=dict)


class CheckResponse(BaseModel):
    ok: bool
    units: Optional[List[int]] = None
    units_pretty: Optional[str] = None
    indices: Optional[List[str]] = None
    incidence: Optional[List[str]] = None
    label: Optional[str] = None
    error: Optional[str] = None
    error_kind: Optional[str] = None
    candidates: Optional[List[Dict[str, Any]]] = None  # AmbiguousVariableError


class GenerateRequest(CheckRequest):
    target: str = "python"  # "python" | "matlab" | "latex"


class GenerateResponse(BaseModel):
    ok: bool
    code: Optional[str] = None
    error: Optional[str] = None
    error_kind: Optional[str] = None
    candidates: Optional[List[Dict[str, Any]]] = None


class ContextResponse(BaseModel):
    variables: List[VariableIn] = Field(default_factory=list)
    indices: List[IndexIn] = Field(default_factory=list)
    network_tree: Dict[str, List[str]] = Field(default_factory=dict)
    # Classification axes with their terms — drives the per-axis
    # dropdowns in the variable editors.  Domains are included so the
    # UI can map a variable's network (a domain name) to axis ancestry.
    axes: List[Dict[str, Any]] = Field(default_factory=list)
    domains: List[Dict[str, Any]] = Field(default_factory=dict)
    # promo:EquationClass nodes — drives the class picker in the
    # equation editor; ``promo:equationClass`` links by IRI.
    equation_classes: List[Dict[str, Any]] = Field(default_factory=list)
    # Host capabilities the UI adapts to — e.g. {"pdf": false} when no
    # TeX toolchain is installed (default Docker image).
    capabilities: Dict[str, bool] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/context", response_model=ContextResponse)
def context_endpoint(
    graph_iri: Optional[str] = Depends(graph_param),
) -> ContextResponse:
    """Load the equation context from the RDF graph store.

    ``?graph=<iri>`` scopes resolution to the artefact plus its
    transitive ``usesOntology`` pin set (R4); absent, the legacy
    dataset-wide scope applies.
    """
    ctx = scoped_context(get_store(), graph_iri)

    variables = []
    for v in ctx.variables().values():
        # Stored rhs_latex is a save-time cache — a later alias edit on a
        # *referenced* variable leaves it stale.  Re-render with the
        # current space so the UI always shows the live symbols.
        _refresh_equation_latex(ctx, v)
        variables.append(
            VariableIn(
                iri=v.iri,
                label=v.label,
                network=v.network,
                domain_iri=v.domain_iri,
                type=v.type,
                units=v.units.as_list(),
                index_structures=v.index_structures,
                internal_id=v.internal_id,
                aliases=v.aliases,
                doc=v.doc,
                port_variable=v.port_variable,
                frozen=getattr(v, "frozen", False),
                tokens=v.tokens,
                token_vector=getattr(v, "token_vector", None),
                value=getattr(v, "value", None),
                equations=getattr(v, "equations", {}),
                classifications=getattr(v, "classifications", {}),
            )
        )

    indices = []
    for i in ctx.indices().values():
        short = i.aliases.get("internal_code")
        if not short and i.label:
            short = i.label[0]
        indices.append(
            IndexIn(
                iri=i.iri,
                label=i.label,
                network=i.network,
                domain_iri=i.domain_iri,
                index_class=i.index_class,
                aliases=i.aliases,
                token=i.token,
                short_name=short,
                sub_index_of=i.sub_index_of,
                selector=i.selector,
            )
        )

    return ContextResponse(
        variables=variables,
        indices=indices,
        network_tree=ctx.tree(),
        axes=ctx.axes(),
        domains=ctx.domains(),
        equation_classes=ctx.equation_classes(),
        capabilities={"pdf": pdf_available()},
    )


def _refresh_equation_latex(ctx, v) -> None:
    """Re-render a variable's stored equations with the current compile
    space (aliases, indices).  On any failure the stored cache stands
    — the read path must never break on an uncheckable equation."""
    variables = ctx.variables()
    for equation in (getattr(v, "equations", {}) or {}).values():
        equation_network = equation.get("network") or v.network
        space = CompileSpace(
            variables,
            ctx.indices(),
            variable_definition_network=v.network,
            expression_definition_network=equation_network,
            accessible_networks=ctx.accessible_networks(equation_network),
            network_tree=ctx.tree(),
        )
        try:
            checked = check(parse(equation.get("rhs") or ""), space,
                            Var(v.label))
            equation["rhs_latex"] = render(checked, space, "latex")
        except Exception:
            pass


def _consistency_report(store, graph_iri):
    ctx = scoped_context(store, graph_iri)
    scope = store.resolution_scope(graph_iri) if graph_iri else [
        str(g.identifier) for g in store.dataset.graphs()]

    def owners(subject, variable, frozen=False):
        if not subject:
            return []
        result = []
        for iri in scope:
            graph = store.graph(iri)
            node = URIRef(subject)
            present = ((node, RDF.type, PROMO['Variable']) in graph
                       if variable else (node, None, None) in graph)
            # Frozen version graphs are by-design replication — a
            # frozen snapshot copies every record of its line, so
            # ownership confusion is about editable graphs only.
            if store.is_frozen(graph):
                continue
            if present and (not frozen or store.is_frozen(graph) or _is_frozen(graph, node)):
                result.append(str(iri))
        return result

    def anchored(subject):
        """Graphs where the copy is a legal R-DATA-24 sparse anchor —
        type + hasEquation only, no metadata.  Foreign alternatives
        anchor to canonical variables exactly so; the anchoring graph
        is ownership of the *link*, not a shadow copy of the record.
        A copy without a single hasEquation link anchors nothing and
        stays shadow-reportable."""
        result = set()
        node = URIRef(subject)
        for iri in scope:
            graph = store.graph(iri)
            if store.is_frozen(graph):
                continue
            preds = {p for _, p, _ in graph.triples((node, None, None))}
            if (PROMO['hasEquation'] in preds
                    and preds <= {RDF.type, PROMO['hasEquation']}):
                result.add(str(iri))
        return result

    def elsewhere(label):
        """Find variables carrying ``label`` anywhere in the dataset —
        used to diagnose operands that are unresolvable in this artefact's
        scope (misplaced variable or missing pin)."""
        hits = {}
        for g in store.dataset.graphs():
            for s in g.subjects(RDF.type, PROMO['Variable']):
                if str(g.value(s, RDFS.label)) == label:
                    hits.setdefault(str(g.identifier), []).append(str(s))
        return hits

    def id_entries():
        """Every counter-class internalID dataset-wide — the audit's
        uniqueness scope is the whole dataset because ids double as
        codegen names and IRI fragments."""
        rows = []
        for g in store.dataset.graphs():
            for cls in ("Variable", "Equation", "Index"):
                for s in g.subjects(RDF.type, PROMO[cls]):
                    # R-DATA-24 sparse anchors carry type + hasEquation
                    # only — no internalID by design, nothing to audit.
                    preds = {p for _, p, _ in g.triples((s, None, None))}
                    if cls == "Variable" and preds <= {RDF.type, PROMO["hasEquation"]}:
                        continue
                    iid = g.value(s, PROMO["internalID"])
                    rows.append((cls, str(iid) if iid is not None else "",
                                 str(s), str(g.identifier)))
        return rows

    def conversion_units():
        """Conversion-constant variable IRI → scaled-unit composition IRI.

        Conversion constants are ontology-floor content.  Harvest every
        ontology artefact visible in the report scope rather than only the
        core line: draft ontology forks carry the same floor under their own
        namespace, and those are the constants their consumers resolve.
        """
        result = {}
        start = store.ONTOLOGY_GRAPH_IRI if graph_iri is None else graph_iri
        for scope_iri in store.resolution_scope(start):
            scope = store.dataset.graph(scope_iri)
            if (scope.identifier, RDF.type, PROMO["Ontology"]) not in scope:
                continue
            for subject, unit in scope.subject_objects(PROMO["scaledUnit"]):
                if (subject, RDF.type, PROMO["Variable"]) in scope:
                    result[str(subject)] = str(unit)
        return result

    def declared_conventions():
        """The artefact's declared input-unit-composition IRIs."""
        graph = store.ontology_graph if graph_iri is None else store.graph(graph_iri)
        return [str(o) for o in graph.objects(
            graph.identifier, PROMO["inputUnitConvention"])]

    def value_of(var_iri: str):
        """Scalar value resolution for the zero-jump diagnostic
        (R-EQ-18, ruled 2026-12-30): pre-bound ``promo:value`` and
        single scalar value cells first, then data-artefact
        quantities referencing the variable through
        ``promo:feedsVariable`` — the data pins are NOT resolution
        pins, so they are traversed explicitly here (the check is
        the joint data+closure scan the rule calls for)."""
        var = URIRef(var_iri)
        # Resolution scope plus graphs the artefact names through
        # the data pins (usesData pins its lines; usesDataSource the
        # source records — both carry values, neither is a var/expr
        # resolution pin).
        graphs = list(scope)
        artefact = (store.ontology_graph if graph_iri is None
                    else store.graph(graph_iri))
        for pin in (PROMO["usesData"], PROMO["usesDataSource"]):
            for o in artefact.objects(artefact.identifier, pin):
                if str(o) not in graphs:
                    graphs.append(str(o))
        # ``coefficientsFor`` is the semantic backlink — the data
        # artefact declares which closure it feeds, so the closure
        # carries no usesData pin to traverse.  Follow the backlink.
        for g in store.dataset.graphs():
            for o in g.objects(g.identifier, PROMO["coefficientsFor"]):
                if artefact.identifier == URIRef(str(o)) \
                        and str(g.identifier) not in graphs:
                    graphs.append(str(g.identifier))
        scalar = []
        for iri in graphs:
            graph = store.graph(iri)
            lit = graph.value(var, PROMO["value"])
            if lit is not None:
                try:
                    return float(lit.toPython())
                except (TypeError, ValueError):
                    pass
            details = store.value_cell_details(graph, var)
            if len(details) == 1:
                only = next(iter(details.values()))
                try:
                    return float(only["value"])
                except (TypeError, ValueError, KeyError):
                    pass
            for q in graph.subjects(PROMO["feedsVariable"], var):
                details = store.value_cell_details(graph, q)
                if len(details) == 1:
                    only = next(iter(details.values()))
                    try:
                        scalar.append(float(only["value"]))
                    except (TypeError, ValueError, KeyError):
                        pass
        distinct = {v for v in scalar}
        return distinct.pop() if len(distinct) == 1 else None

    def continuity_marked(eq_iri: str) -> bool:
        """Whether the equation carries a
        ``promo:continuityRequirement → contreq_zero_jump`` mark."""
        node = URIRef(eq_iri)
        for iri in scope:
            for req in store.graph(iri).objects(
                    node, PROMO["continuityRequirement"]):
                if str(req).rsplit("#", 1)[-1] == "contreq_zero_jump":
                    return True
        return False

    def zero_jump_rows():
        """Canonical RHS trees of every equation in scope, fed
        through the R-EQ-18 zero-jump audit."""
        from .canonical_rdf import read_rhs_expression
        from .zero_jump import audit_equations
        equations = []
        seen = set()
        for var in ctx.variables().values():
            for eq in (getattr(var, "equations", {}) or {}).values():
                if eq["iri"] in seen:
                    continue
                seen.add(eq["iri"])
                rhs = None
                for iri in scope:
                    tree = read_rhs_expression(
                        store.graph(iri), URIRef(eq["iri"]))
                    if tree is not None:
                        rhs = tree
                        break
                if rhs is not None:
                    equations.append(
                        {"iri": eq["iri"], "lhs": var.iri,
                         "rhs": rhs})
        return audit_equations(equations, value_of,
                               continuity_marked)

    report = build_report(ctx, graph_iri, owners, elsewhere,
                          anchored=anchored, id_entries=id_entries,
                          conversion_units=conversion_units,
                          declared_conventions=declared_conventions)
    report["zero_jump"] = zero_jump_rows()
    return report


@router.get('/consistency')
def consistency_endpoint(graph_iri: Optional[str] = Depends(graph_param)):
    return _consistency_report(get_store(), graph_iri)


def _build_space(req: CheckRequest) -> CompileSpace:
    """Assemble the ``CompileSpace`` a request's expression runs against."""
    store = get_store()
    variables = {
        v.iri: Variable(
            iri=v.iri,
            label=v.label,
            network=v.network,
            domain_iri=v.domain_iri,
            type=v.type if v.type is not None
                 else _kind_tag(store, v.classifications),
            units=Units.from_list(v.units),
            index_structures=v.index_structures,
            internal_id=v.internal_id,
            aliases=v.aliases,
            doc=v.doc,
            port_variable=v.port_variable,
            tokens=v.tokens,
            token_vector=getattr(v, "token_vector", None),
            value=v.value,
        )
        for v in req.variables
    }
    indices = {
        i.iri: Index(
            iri=i.iri,
            label=i.label,
            network=i.network,
            domain_iri=i.domain_iri,
            index_class=i.index_class,
            aliases=i.aliases,
            token=i.token,
            sub_index_of=i.sub_index_of,
            selector=i.selector,
        )
        for i in req.indices
    }
    ctx = DictContext(variables, indices, tree=req.network_tree)
    return CompileSpace(
        ctx.variables(),
        ctx.indices(),
        variable_definition_network=req.variable_definition_network,
        expression_definition_network=req.expression_definition_network,
        accessible_networks=ctx.accessible_networks(req.expression_definition_network),
        network_tree=ctx.tree(),
    )


@router.post("/parse", response_model=ParseResponse)
def parse_endpoint(req: ParseRequest) -> ParseResponse:
    try:
        node = parse(req.text)
    except ParseError as e:
        return ParseResponse(ok=False, error=str(e))
    return ParseResponse(ok=True, ast=node_to_dict(node))


@router.post("/check", response_model=CheckResponse)
def check_endpoint(req: CheckRequest) -> CheckResponse:
    space = _build_space(req)

    try:
        node = parse(req.text)
        lhs = Var(req.lhs) if req.lhs else None
        checked = check(node, space, lhs)
    except ParseError as e:
        return CheckResponse(ok=False, error=str(e), error_kind="parse")
    except VarError as e:
        resp = CheckResponse(
            ok=False, error=str(e), error_kind=type(e).__name__
        )
        if hasattr(e, "candidates"):
            resp.candidates = e.candidates
        return resp

    return CheckResponse(
        ok=True,
        units=checked.units.as_list(),
        units_pretty=checked.units.pretty(),
        indices=checked.indices,
        incidence=sorted(checked.incidence),
        label=checked.label,
    )


@router.post("/generate", response_model=GenerateResponse)
def generate_endpoint(req: GenerateRequest) -> GenerateResponse:
    """Parse + check + render an expression to a codegen target.

    Same context contract as ``/check``; the target selects the output
    language (``python`` | ``matlab`` | ``latex``).
    """
    if req.target not in TARGETS:
        return GenerateResponse(
            ok=False,
            error="unknown target %r (expected one of %s)" % (req.target, TARGETS),
            error_kind="target",
        )
    space = _build_space(req)

    try:
        node = parse(req.text)
        lhs = Var(req.lhs) if req.lhs else None
        checked = check(node, space, lhs)
        code = render(checked, space, req.target, lhs=req.lhs)
    except ParseError as e:
        return GenerateResponse(ok=False, error=str(e), error_kind="parse")
    except VarError as e:
        resp = GenerateResponse(
            ok=False, error=str(e), error_kind=type(e).__name__
        )
        if hasattr(e, "candidates"):
            resp.candidates = e.candidates
        return resp

    return GenerateResponse(ok=True, code=code)


@router.get("/document")
def document_endpoint(
    format: str = "tex",
    graph_iri: Optional[str] = Depends(graph_param),
) -> Response:
    """Printable LaTeX document of the context's variables and equations.

    Ported from old-ProMo's EquationEditor_v01 Jinja templates: a
    landscape article with hyperlinked variable/equation tables sectioned
    by network.  ``?graph=`` scopes the context as in ``/context``.
    ``?format=pdf`` compiles the source with pdflatex and returns the
    PDF inline (browser tab = viewer); a compile failure returns the
    log tail as plain text.
    """
    ctx = scoped_context(get_store(), graph_iri)
    tex = build_document(ctx)
    if format == "pdf":
        try:
            pdf = compile_pdf(tex)
        except PdfCompileError as exc:
            return PlainTextResponse(
                "LaTeX compile failed:\n\n%s" % exc, status_code=500)
        return Response(
            pdf,
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'inline; filename="document.pdf"'
            },
        )
    return PlainTextResponse(
        tex,
        media_type="application/x-latex",
        # inline keeps the open-in-tab preview; the filename gives the
        # browser's Save-As a compilable .tex name (not .latex).
        headers={
            "Content-Disposition": 'inline; filename="document.tex"'
        },
    )


# ---------------------------------------------------------------------------
# Variable CRUD (variables and their nested equations live in the equation editor)
# ---------------------------------------------------------------------------


def _instantiate_protos(record: VariableRecord) -> List[str]:
    """Auto-classify ``Instantiate`` equations on the record and return the
    prototype labels they reference (ADR-008)."""
    protos: List[str] = []
    for eq in record.equations.values():
        try:
            node = parse(eq.rhs or "")
        except ParseError:
            continue
        if isinstance(node, Instantiate):
            eq.equation_class = "instantiate"
            protos.append(node.var.name)
    return protos


def _proto_iri(graph, label: str, network: Optional[str]) -> Optional[URIRef]:
    """Resolve a prototype label to a variable IRI in ``graph`` —
    same-network match preferred."""
    candidates = [
        s for s in graph.subjects(RDF.type, PROMO["Variable"])
        if str(graph.value(s, RDFS.label) or "") == label
    ]
    if not candidates:
        return None
    for s in candidates:
        if str(graph.value(s, PROMO["network"]) or "") == (network or ""):
            return s
    return candidates[0]


def _link_instances(store, graph, scope_graph, var_iri: URIRef,
                    protos: List[str], network: str) -> None:
    """Write ``promo:instanceOf`` links from the new variable to each
    prototype it instantiates (ADR-008).  Prototypes resolve in the
    write graph first, then the request scope — a proto may live on
    either side when the two differ."""
    for name in protos:
        qnet, _, qlabel = name.partition("!")
        proto = _proto_iri(graph, qlabel or name, qnet or network)
        if (proto is None
                and scope_graph.identifier != graph.identifier):
            proto = _proto_iri(
                scope_graph, qlabel or name, qnet or network)
        if proto is not None:
            graph.add((var_iri, PROMO["instanceOf"], proto))


def _kind_tag(store, classifications) -> str:
    """Derived ``type`` kind tag (§24): bound-value terms win, else the
    function term's label, else ``""`` for unclassified variables.
    Term labels live in the ontology graph, not the artefact graph."""
    if not classifications:
        return ""
    labels = {
        str(t): str(l)
        for t, l in store.ontology_graph.subject_objects(RDFS.label)
    }
    return kind_tag(classifications, labels)


def _resolve_record_domains(store, graph_iri: Optional[str], record: VariableRecord) -> None:
    domains = scoped_context(store, graph_iri).domains()
    by_iri = {domain["iri"]: domain for domain in domains}
    by_name = {domain["name"]: domain for domain in domains}

    def resolve(name: Optional[str], iri: Optional[str]) -> "tuple[str, str]":
        domain = by_iri.get(iri) if iri else by_name.get("universe" if name == "root" else name)
        if domain is None:
            raise HTTPException(
                status_code=422,
                detail={"field": "domain_iri", "message": "Unknown domain"},
            )
        return domain["name"], domain["iri"]

    record.network, record.domain_iri = resolve(record.network, record.domain_iri)
    for equation in record.equations.values():
        equation.network, equation.domain_iri = resolve(
            equation.network or record.network,
            equation.domain_iri or (record.domain_iri if equation.network == record.network else None),
        )


def _canonicalise_equations(
    store,
    graph,
    graph_iri: Optional[str],
    record: VariableRecord,
    effective_type: Optional[str],
) -> Dict[str, Argument]:
    """Return canonical RHS forms keyed by equation IRI.

    Legacy or otherwise uncheckable RHS text remains literal-only for now; a
    checked RHS is persisted as the authoritative semantic tree and also gets
    refreshed incidence/LaTeX caches.
    """
    context = scoped_context(store, graph_iri)
    variables = dict(context.variables())
    variables[record.iri] = Variable(
        iri=record.iri,
        label=record.label,
        network=record.network,
        domain_iri=record.domain_iri,
        type=effective_type or "",
        units=Units.from_list(record.units),
        index_structures=list(record.index_structures),
        doc=record.doc,
        port_variable=record.port_variable,
        internal_id=record.internal_id,
        aliases=dict(record.aliases),
        tokens=list(record.tokens),
        value=record.value,
    )

    # Lower-triangular enforcement, scoped to what the write touches: an
    # unchanged rhs is *carried* — it keeps its stored state and can never be
    # the reason a save fails.  A new or edited rhs that does not check is a
    # protocol violation (unresolved operand) or a defect: the save is
    # rejected before any mutation rather than stored silently literal-only.
    stored_rhs = {
        str(eq): str(graph.value(eq, PROMO["rhs"]) or "")
        for eq in graph.objects(URIRef(record.iri), PROMO["hasEquation"])
    }
    canonical: Dict[str, Argument] = {}
    failures: List[Dict[str, str]] = []
    for key, equation in record.equations.items():
        # Single mint authority (ruled 2026-12-24): an existing
        # equation keeps its stored internalID, a new one mints from
        # the store counter — the only generation site.  Client-
        # supplied ids are never honoured.  Runs pre-mutation so the
        # stored id is still visible; a client-supplied *IRI* is a
        # durable identity key and stays, only the numeric id is
        # server-owned.  Without a client IRI the fragment derives
        # from the minted id, keeping fragment and id in step.
        if equation.iri:
            stored_id = graph.value(URIRef(equation.iri), PROMO["internalID"])
            equation.internal_id = (str(stored_id) if stored_id is not None
                                    else store.next_internal_id("E"))
        else:
            equation.internal_id = store.next_internal_id("E")
            equation.iri = str(equation_iri(graph.identifier,
                                            equation.internal_id))
        equation_network = equation.network or record.network
        space = CompileSpace(
            variables,
            context.indices(),
            variable_definition_network=record.network,
            expression_definition_network=equation_network,
            accessible_networks=context.accessible_networks(equation_network),
            network_tree=context.tree(),
        )
        try:
            checked = check(parse(equation.rhs), space, Var(record.label))
            expression = from_checked(checked, space)
            latex = render(checked, space, "latex")
        except (ParseError, VarError) as exc:
            if stored_rhs.get(equation.iri) == (equation.rhs or ""):
                continue
            failures.append({
                "equation": equation.iri,
                "error": f"{type(exc).__name__}: {exc}",
            })
            continue
        equation.incidence_list = sorted(checked.incidence)
        equation.rhs_latex = latex
        # §24 advisories travel with the equation record so the editor sees
        # them on save, not only via /check.
        equation.warnings = []
        canonical[equation.iri] = expression
    if failures:
        raise HTTPException(status_code=422,
                            detail={"uncheckable_equations": failures})
    return canonical


def _attach_canonical_equations(graph, canonical: Dict[str, Argument]) -> None:
    for equation_iri, expression in canonical.items():
        equation = URIRef(equation_iri)
        attach_rhs_expression(
            graph,
            equation,
            expression,
            expression_iri(equation_iri),
        )


@router.post("/variables", response_model=VariableRecord)
def create_variable(
    record: VariableRecord,
    response: Response,
    graph_iri: Optional[str] = Depends(editable_param),
) -> VariableRecord:
    """Create a new variable (with nested equations) in the selected
    artefact graph (default: the working ontology)."""
    _validate_variable_latex(record)
    store = get_store()
    _resolve_record_domains(store, graph_iri, record)
    _guard_token_consistency(record)
    overlaps = _guard_label_collision(store, graph_iri, record, record.iri)
    if overlaps:
        response.headers["X-Label-Overlap"] = json.dumps(overlaps)
    scope_graph = resolve_graph(store, graph_iri)

    # §26: the store owns minting — a new variable gets
    # ``{graph}#{internal_id}`` so identity survives renames (labels
    # are data, not keys).  The internal ID comes from the store's own
    # counter — a client-supplied one could collide with a live
    # ``#V_n`` subject and overwrite it under replace-semantics.
    client_iri = bool(record.iri)
    if not client_iri:
        record.internal_id = store.next_internal_id("V")
        record.iri = str(variable_iri(scope_graph.identifier,
                                      record.internal_id))
    _assert_absolute_iri(record.iri)

    # A record lives in exactly one artefact graph — the ``{graph}#``
    # prefix of its IRI names home.  Reads resolve across the artefact's
    # pin scope, so a save scoped to another artefact must still reach
    # the owning graph; writing into scope instead shadow-copied the
    # record (the V_10/V_23 duplicate incident).
    graph = _write_graph(store, URIRef(record.iri), scope_graph)
    _assert_editable_graph(store, graph)

    if client_iri:
        # Single mint authority (ruled 2026-12-24): an existing record
        # keeps its stored internalID — a client-supplied one is never
        # honoured.  A new record derives the id from its IRI fragment:
        # the keyed migration enforces ``{graph}#{internalID}`` so the
        # fragment IS the id — derivation, not generation.  Generation
        # happens in exactly one place, the store counter, and only
        # for client-supplied-IRI-less creates.  The fragment must not
        # collide with another subject's id dataset-wide: ids double
        # as codegen names, so a collision would merge two variables'
        # emitted ``par[...]`` keys silently.
        stored_id = graph.value(URIRef(record.iri), PROMO["internalID"])
        if stored_id is not None:
            record.internal_id = str(stored_id)
        else:
            frag = record.iri.rsplit("#", 1)[-1]
            holder = _id_collision(store, frag, record.iri)
            if holder is not None:
                raise HTTPException(status_code=409, detail={
                    "field": "iri",
                    "message": f"IRI fragment {frag!r} collides with "
                               f"the internalID of {holder} — ids are "
                               "dataset-wide codegen names",
                    "collision": holder})
            record.internal_id = frag

    # POST doubles as the editor's update path (the frontend never PUTs):
    # enforce the mutability guard and replace — not merge — when the
    # variable already exists.
    move_plan = _plan_domain_move(store, graph, record.iri, record, graph_iri)
    _guard_structural_edit(store, graph, record.iri, record, graph_iri,
                           domain_move_planned=bool(move_plan))

    protos = _instantiate_protos(record)
    # §24: the flat ``type`` kind is derived from classifications —
    # nothing class-like is stored beyond promo:axisValue.
    canonical = _canonicalise_equations(
        store, graph, graph_iri, record,
        _kind_tag(store, record.classifications),
    )
    _remove_variable(graph, URIRef(record.iri))
    var_iri = store.add_variable_dict(graph, record.model_dump())
    _attach_canonical_equations(graph, canonical)
    _link_instances(store, graph, scope_graph, var_iri, protos,
                    record.network)
    _apply_domain_move(graph, move_plan)
    return record


def _foreign_echo_unchanged(store, owner: Graph, equation) -> bool:
    """Whether a merged foreign echo round-trips unchanged.

    The comparison mirrors the scoped merge exactly — not the raw
    triples: the echo *regenerates* the rhs source from the canonical
    tree (qualifiers dropped where the variable's own network makes
    them redundant), so a literal comparison against ``promo:rhs``
    false-positives on every real editor round-trip.  Only fields the
    client actually sent evidence anything (pydantic field tracking —
    partial payloads compare what they carry).  Derived caches
    (``rhs_latex``, ``incidence_list``, timestamps) are server-owned
    and never compared.  An equation absent from its owning graph —
    or one the merge cannot surface — is unverifiable: treated as
    edited, never silently dropped.
    """
    eq = URIRef(equation.iri)
    if (eq, None, None) not in owner:
        return False
    context = scoped_context(store, str(owner.identifier))
    echo = None
    for var in context.variables().values():
        for candidate in getattr(var, "equations", {}).values():
            if candidate["iri"] == equation.iri:
                echo = candidate
                break
        if echo is not None:
            break
    if echo is None:
        return False
    sent = equation.model_fields_set
    if "rhs" in sent:
        # Both spellings are server-generated representations of the
        # same canonical tree: the regenerated echo text and the
        # authoring-time stored literal.  Either one round-tripped
        # verbatim is unchanged content; a third text is an edit.
        stored = owner.value(eq, PROMO["rhs"])
        verbatim = {echo.get("rhs") or ""}
        if stored is not None:
            verbatim.add(str(stored))
        if (equation.rhs or "") not in verbatim:
            return False
    if "doc" in sent and (echo.get("doc") or "") != (equation.doc or ""):
        return False
    if "equation_class" in sent:
        # ``generic`` is the schema-wide default class — an absent
        # class and the default payload value are the same content.
        echo_class = echo.get("equation_class") or "generic"
        if echo_class != (equation.equation_class or "generic"):
            return False
    if "network" in sent and _network(echo.get("network") or "") != \
            _network(equation.network or ""):
        return False
    if "domain_iri" in sent and echo.get("domain_iri") != equation.domain_iri:
        return False
    return True


def _partition_foreign_equations(store, graph, record: VariableRecord) -> None:
    """R-DATA-24 ownership partitioning — foreign equations are never
    written home.

    The scoped merge echoes foreign-owned alternatives (closure forms,
    library kernel equations) into the variable's equation list, so an
    editor round-trip carries them in the payload.  Writing them here
    would duplicate their triples into the home graph — the ownership
    split that corrupted E_51.  An unchanged echo is dropped silently:
    the foreign anchor owns the ``hasEquation`` link, and the merge
    keeps surfacing the equation without any home copy.  Edited
    foreign content is a 422 — alternatives are authored through
    ``POST /api/equation/alternatives`` in their owning graph.
    """
    own_graph = str(graph.identifier)
    foreign_edits: List[str] = []
    for key in list(record.equations.keys()):
        equation = record.equations[key]
        if not equation.iri:
            continue  # new equation — minted in the write graph
        prefix = equation.iri.rsplit("#", 1)[0]
        if prefix == own_graph:
            continue
        owner = store.dataset.graph(URIRef(prefix))
        if _foreign_echo_unchanged(store, owner, equation):
            del record.equations[key]
        else:
            foreign_edits.append(equation.iri)
    if foreign_edits:
        raise HTTPException(status_code=422, detail={
            "field": "equations",
            "message": "Foreign-owned equations are authored in their "
                       "owning graph via POST /api/equation/alternatives",
            "foreign_equations": foreign_edits})


@router.put("/variables/{iri:path}", response_model=VariableRecord)
def update_variable(
    iri: str,
    record: VariableRecord,
    response: Response,
    graph_iri: Optional[str] = Depends(editable_param),
) -> VariableRecord:
    """Replace a variable in the selected artefact graph.

    Structural fields are locked while the variable is referenced by an
    equation — changing them then returns 409 with the referencers.
    """
    _validate_variable_latex(record)
    _assert_absolute_iri(iri)
    store = get_store()
    # Existence precedes content guards: a request against a subject
    # that is not there is a 404 whatever the payload — running the
    # label collision guard first reported a misleading 409.
    scope_graph = resolve_graph(store, graph_iri)
    subject = URIRef(iri)
    graph = _write_graph(store, subject, scope_graph)
    if (subject, None, None) not in graph:
        raise HTTPException(status_code=404, detail="Variable not found")
    _assert_editable_graph(store, graph)
    # Foreign echoes are dropped before any home-graph processing —
    # domain resolution below rewrites network/domain_iri in place
    # and must never touch foreign content (it would also corrupt the
    # unchanged-echo comparison, which reads the payload verbatim).
    _partition_foreign_equations(store, graph, record)
    _resolve_record_domains(store, graph_iri, record)
    _guard_token_consistency(record)
    overlaps = _guard_label_collision(store, graph_iri, record, iri)
    if overlaps:
        response.headers["X-Label-Overlap"] = json.dumps(overlaps)

    move_plan = _plan_domain_move(store, graph, iri, record, graph_iri)
    _guard_structural_edit(store, graph, iri, record, graph_iri,
                           domain_move_planned=bool(move_plan))
    record.iri = iri
    # Single mint authority (ruled 2026-12-24): the record exists (404
    # above), so its stored internalID is preserved verbatim — a
    # client-supplied one is never honoured.
    stored_id = graph.value(subject, PROMO["internalID"])
    record.internal_id = (str(stored_id) if stored_id is not None
                          else store.next_internal_id("V"))
    protos = _instantiate_protos(record)
    canonical = _canonicalise_equations(
        store,
        graph,
        graph_iri,
        record,
        _kind_tag(store, record.classifications),
    )
    _remove_variable(graph, subject)
    var_iri = store.add_variable_dict(graph, record.model_dump())
    _attach_canonical_equations(graph, canonical)
    _link_instances(store, graph, scope_graph, var_iri, protos,
                    record.network)
    _apply_domain_move(graph, move_plan)
    return record


# ---------------------------------------------------------------------------
# Foreign equation alternatives — the closure consumption write path
# ---------------------------------------------------------------------------
# Ruled 2026-12-11 (the caloric root-formulation ruling): empirical
# closures supply form equations as *alternatives on canonical
# variables* — Cp := c0 on library#V_48, never copies on closure-local
# formals.  The equation triples are hosted in the closure graph
# itself, anchored to the canonical variable IRI: home graphs stay
# clean (R-ONT-6), nothing resolves the alternative without the
# usesClosure pin (R-DATA-17), and ``_load_variables`` merges it for
# pinned consumers (home metadata wins — the anchor is deliberately
# sparse).  The normal variable write path cannot author this:
# ``_write_graph`` routes records home by IRI prefix, so it needs its
# own endpoint.

class AlternativeRequest(BaseModel):
    """One closure-hosted equation alternative on a foreign variable."""
    variable: str
    rhs: str
    internal_id: Optional[str] = None
    network: Optional[str] = None
    doc: Optional[str] = ""
    equation_class: Optional[str] = None


@router.post("/alternatives")
def create_alternative(
    body: AlternativeRequest,
    graph_iri: Optional[str] = Depends(editable_param),
) -> Dict[str, Any]:
    """Author an equation alternative on a foreign variable, hosted in
    the selected artefact graph.

    Validation: the variable must resolve in the requested graph's
    scope (pin discipline — a closure can only attach to variables its
    pins make visible), the requested graph must not be the variable's
    home (the normal write path owns home content), and the rhs must
    check in the requested scope.  Replace semantics apply per
    ``internal_id``: re-posting the same id on the same variable in the
    same graph replaces that equation.  The anchor is sparse by
    contract — type + hasEquation only; metadata stays home.
    """
    _assert_absolute_iri(body.variable)
    store = get_store()
    if graph_iri is None:
        raise HTTPException(
            status_code=422,
            detail="foreign alternatives need an explicit ?graph= target")
    graph = resolve_graph(store, graph_iri)
    _assert_editable_graph(store, graph)

    subject = URIRef(body.variable)
    home = _home_graph(store, body.variable)
    if home is not None and home.identifier == graph.identifier:
        raise HTTPException(status_code=422, detail=(
            "the requested graph is the variable's home — author "
            "alternatives there through the normal variable write path"))

    context = scoped_context(store, graph_iri)
    variables = context.variables()
    var = variables.get(body.variable)
    if var is None:
        raise HTTPException(status_code=422, detail=(
            f"{body.variable} does not resolve in the requested "
            "graph's scope — foreign attachment requires pin visibility"))

    # Single mint authority (ruled 2026-12-24): a client-supplied id
    # is honoured only as an *echo* — it matches the stored internalID
    # of an equation already anchored on this variable in this graph,
    # which makes the post a replace.  Matching scans stored ids
    # rather than deriving the IRI so equations with client-authored
    # semantic IRI fragments stay replaceable.  Anything else mints
    # fresh from the store counter, the only generation site.
    internal_id = None
    eq_iri = None
    if body.internal_id:
        for anchored_eq in graph.objects(subject, PROMO["hasEquation"]):
            if str(graph.value(anchored_eq, PROMO["internalID"])
                   ) == body.internal_id:
                internal_id = body.internal_id
                eq_iri = str(anchored_eq)
                break
    if internal_id is None:
        internal_id = store.next_internal_id("E")
        eq_iri = str(equation_iri(graph.identifier, internal_id))

    # Replace semantics: an equation with the same internal id already
    # anchored on this variable in this graph goes first.
    eq_subject = URIRef(eq_iri)
    if (subject, PROMO["hasEquation"], eq_subject) in graph:
        _remove_equation(graph, eq_subject)
        graph.remove((subject, PROMO["hasEquation"], eq_subject))

    # Validate the rhs in the requested graph's scope — unresolved
    # operands or unit violations reject the write before any mutation.
    equation_network = body.network or var.network
    space = CompileSpace(
        variables,
        context.indices(),
        variable_definition_network=var.network,
        expression_definition_network=equation_network,
        accessible_networks=context.accessible_networks(equation_network),
        network_tree=context.tree(),
    )
    try:
        checked = check(parse(body.rhs), space, Var(var.label))
        expression = from_checked(checked, space)
        latex = render(checked, space, "latex")
    except (ParseError, VarError) as exc:
        raise HTTPException(status_code=422, detail={
            "uncheckable_equations": [
                {"equation": eq_iri,
                 "error": f"{type(exc).__name__}: {exc}"}]})

    # The equation's domain follows the equation's network — resolved
    # in the target graph's scope like the normal write path, before
    # any mutation (R-EQ-4 write-path discipline).
    domains = scoped_context(store, graph_iri).domains()
    by_name = {d["name"]: d["iri"] for d in domains}
    domain_iri = by_name.get(
        "universe" if equation_network == "root" else equation_network)
    if domain_iri is None:
        raise HTTPException(
            status_code=422,
            detail={"field": "domain_iri", "message": "Unknown domain"})

    eq = eq_subject
    graph.add((subject, RDF.type, PROMO["Variable"]))
    graph.add((subject, PROMO["hasEquation"], eq))
    graph.add((eq, RDF.type, PROMO["Equation"]))
    graph.add((eq, PROMO["internalID"], Literal(internal_id)))
    graph.add((eq, PROMO["lhs"], subject))
    graph.add((eq, PROMO["rhs"], Literal(body.rhs)))
    graph.add((eq, PROMO["rhsLatex"], Literal(latex)))
    graph.add((eq, PROMO["incidenceList"],
               Literal(json.dumps(sorted(checked.incidence)))))
    if equation_network:
        graph.add((eq, PROMO["network"], Literal(equation_network)))
    graph.add((eq, PROMO["inDomain"], URIRef(domain_iri)))
    if body.equation_class:
        graph.add((eq, PROMO["equationClass"], Literal(body.equation_class)))
    if body.doc:
        graph.add((eq, PROMO["doc"], Literal(body.doc)))
    attach_rhs_expression(graph, eq, expression, expression_iri(eq_iri))
    return {
        "iri": eq_iri,
        "internal_id": internal_id,
        "variable": body.variable,
        "rhs": body.rhs,
        "incidence_list": sorted(checked.incidence),
        "graph": str(graph.identifier),
    }


# ---------------------------------------------------------------------------
# Variable mutability — usage guard
# ---------------------------------------------------------------------------
# Policy (design doc §18): while a variable is referenced by an equation its
# structural fields are locked — units, index structures, tokens,
# classifications, port_variable, network and the reference-key names
# (internal_id, global_ID, internal_code).  Surface names (label, latex,
# doc, codegen aliases) and the value slot stay free.  Usage is scanned
# dataset-wide: ``usesOntology`` pins make references cross-artefact.

_STRUCTURAL_ALIASES = ("global_ID", "internal_code")


def _reference_tokens(var) -> List[str]:
    """Surface forms by which an rhs token stream can denote ``var``."""
    toks = {var.iri, var.internal_id}
    toks.update(var.aliases.get(k) for k in _STRUCTURAL_ALIASES)
    return sorted(t for t in toks if t)


def _token_in_rhs(rhs: str, token: str) -> bool:
    """Whole-token match — ``V_1`` must not match inside ``V_12``."""
    return re.search(
        r"(?<![A-Za-z0-9_])" + re.escape(token) + r"(?![A-Za-z0-9_])",
        rhs,
    ) is not None


def _variable_references(store, iri: str) -> List[Dict[str, str]]:
    """Equations referencing variable ``iri``, scanned over all graphs.

    ``via`` is ``lhs`` for the variable's own defining equation(s) and
    ``incidence``/``rhs`` for foreign references.
    """
    subject = URIRef(iri)
    var = RdfContext(store).variables().get(iri)
    tokens = _reference_tokens(var) if var is not None else [iri]
    refs: List[Dict[str, str]] = []
    for g in store.dataset.graphs():
        for eq in g.subjects(RDF.type, PROMO["Equation"]):
            via = None
            if g.value(eq, PROMO["lhs"]) == subject:
                via = "lhs"
            else:
                inc = g.value(eq, PROMO["incidenceList"])
                if inc is not None:
                    try:
                        if iri in json.loads(str(inc)):
                            via = "incidence"
                    except (TypeError, ValueError):
                        pass
                if via is None:
                    rhs = g.value(eq, PROMO["rhs"])
                    if rhs is not None and any(
                        _token_in_rhs(str(rhs), t) for t in tokens
                    ):
                        via = "rhs"
            if via is not None:
                refs.append({
                    "equation": str(eq),
                    "graph": str(g.identifier),
                    "via": via,
                })
    return refs


def _rewrite_reference(rhs: str, old, destination: str) -> str:
    """Qualify occurrences that can denote ``old`` with its destination."""
    qualified = f"{destination}!{old.label}"
    candidates = [f"{old.network}!{old.label}", old.label]
    candidates.extend(_reference_tokens(old))
    rewritten = rhs
    for token in sorted(set(candidates), key=len, reverse=True):
        if token and token != qualified:
            rewritten = re.sub(
                r"(?<![A-Za-z0-9_!])" + re.escape(token)
                + r"(?![A-Za-z0-9_])",
                qualified,
                rewritten,
            )
    return rewritten


def _domain_iri_for_name(store, graph_iri: Optional[str],
                         name: Optional[str]) -> Optional[str]:
    """Domain IRI the write path derives for a network name (None for
    unknown names).  Records saved before IRI-backed domains store
    ``domain_iri=None`` — the guards compare the resolved value, not the
    absent literal, so a backfill is not mistaken for a move."""
    for domain in scoped_context(store, graph_iri).domains():
        if domain["name"] == ("universe" if name == "root" else name):
            return domain["iri"]
    return None


def _plan_domain_move(store, graph, iri: str, record: VariableRecord,
                      graph_iri: Optional[str]) -> List["tuple[URIRef, str, List[str], str, Argument]"]:
    """Return validated equation rewrites needed to preserve a moved variable."""
    if (URIRef(iri), None, None) not in graph:
        return []
    old = scoped_context(store, graph_iri).variables().get(iri)
    if old is None:
        return []
    old_domain = old.domain_iri or _domain_iri_for_name(
        store, graph_iri, old.network)
    if old_domain == record.domain_iri and old.network == record.network:
        return []

    context = scoped_context(store, graph_iri)
    variables = dict(context.variables())
    moved = copy.copy(old)
    moved.network = record.network
    moved.domain_iri = record.domain_iri
    variables[iri] = moved
    blocked: List[Dict[str, str]] = []
    for equation in record.equations.values():
        if equation.network == old.network:
            equation.network = record.network
            equation.domain_iri = record.domain_iri
        equation_network = equation.network or record.network
        space = CompileSpace(
            variables,
            context.indices(),
            variable_definition_network=record.network,
            expression_definition_network=equation_network,
            accessible_networks=context.accessible_networks(equation_network),
            network_tree=context.tree(),
        )
        try:
            checked = check(parse(equation.rhs), space, Var(record.label))
        except (ParseError, VarError) as exc:
            blocked.append({
                "equation": equation.iri,
                "graph": str(graph.identifier),
                "via": "lhs",
                "error": str(exc),
            })
            continue
        before = set(equation.incidence_list)
        if before and before != set(checked.incidence):
            blocked.append({
                "equation": equation.iri,
                "graph": str(graph.identifier),
                "via": "lhs",
                "error": "moving the defining equation would change an input binding",
            })
            continue
        equation.incidence_list = sorted(checked.incidence)
        equation.rhs_latex = render(checked, space, "latex")

    plan: List["tuple[URIRef, str, List[str], str]"] = []
    for ref in _variable_references(store, iri):
        if ref["via"] == "lhs":
            continue
        if ref["graph"] != str(graph.identifier):
            blocked.append(ref)
            continue
        equation = URIRef(ref["equation"])
        rhs = str(graph.value(equation, PROMO["rhs"]) or "")
        rewritten = _rewrite_reference(rhs, old, record.network)
        if rewritten == rhs:
            blocked.append(ref)
        else:
            equation_network = str(graph.value(equation, PROMO["network"])
                                   or "universe")
            space = CompileSpace(
                variables,
                context.indices(),
                variable_definition_network=equation_network,
                expression_definition_network=equation_network,
                accessible_networks=context.accessible_networks(equation_network),
                network_tree=context.tree(),
            )
            try:
                checked = check(parse(rewritten), space)
            except (ParseError, VarError) as exc:
                blocked.append({**ref, "error": str(exc)})
                continue
            if iri not in checked.incidence:
                blocked.append({**ref, "error": "rewritten reference changed binding"})
                continue
            stored_incidence = graph.value(equation, PROMO["incidenceList"])
            if stored_incidence is not None:
                try:
                    before = set(json.loads(str(stored_incidence)))
                except (TypeError, ValueError):
                    before = set()
                if before and before != set(checked.incidence):
                    blocked.append({**ref, "error": "other variable bindings would change"})
                    continue
            latex = render(checked, space, "latex")
            plan.append((
                equation,
                rewritten,
                sorted(checked.incidence),
                latex,
                from_checked(checked, space),
            ))
    if blocked:
        raise HTTPException(status_code=409, detail={
            "message": (
                "Domain move cannot preserve %d reference(s); they are "
                "outside the editable graph or cannot be qualified"
                % len(blocked)
            ),
            "locked_fields": ["network", "domain_iri"],
            "references": blocked,
        })
    return plan


def _apply_domain_move(
    graph,
    plan: List["tuple[URIRef, str, List[str], str, Argument]"],
) -> None:
    for equation, rhs, incidence, latex, canonical in plan:
        graph.set((equation, PROMO["rhs"], Literal(rhs)))
        graph.set((equation, PROMO["incidenceList"], Literal(json.dumps(incidence))))
        graph.set((equation, PROMO["rhsLatex"], Literal(latex)))
        attach_rhs_expression(
            graph,
            equation,
            canonical,
            URIRef("%s/expression" % equation),
        )


def _is_frozen(graph, subject: URIRef) -> bool:
    """Stored ``promo:frozen`` flag on a variable or equation."""
    value = graph.value(subject, PROMO["frozen"])
    return value is not None and str(value).lower() in (
        "true", "1", "yes")


def _remove_equation(graph, eq) -> None:
    """Remove one equation node and its rhs expression tree."""
    rhs_expression = graph.value(eq, RHS_EXPRESSION)
    if rhs_expression is not None:
        clear_expression(graph, rhs_expression)
    graph.remove((eq, None, None))


def _remove_variable(graph, subject: URIRef) -> None:
    """Remove a variable *and* its equation nodes — equations are nested
    records; dropping only the variable's triples would orphan rhs
    references that still mention other variables."""
    for eq in list(graph.objects(subject, PROMO["hasEquation"])):
        _remove_equation(graph, eq)
    graph.remove((subject, None, None))


def _owning_graphs(store, subject: URIRef) -> List[Graph]:
    """Graphs currently holding triples on ``subject``."""
    return [g for g in store.dataset.graphs()
            if (subject, None, None) in g]


def _home_graph(store, iri: str) -> Optional[Graph]:
    """The artefact graph an IRI's ``{graph}#`` prefix names as home —
    ``None`` when the prefix names no existing graph."""
    base = iri.split("#", 1)[0] if "#" in iri else iri.rsplit("/", 1)[0]
    ident = URIRef(canonical_graph_iri(base))
    return next((g for g in store.dataset.graphs()
                 if g.identifier == ident), None)


def _write_graph(store, subject: URIRef, scope_graph: Graph) -> Graph:
    """The graph a write to ``subject`` must land in.

    A variable/equation record lives in exactly one artefact graph —
    reads resolve across the artefact's pin scope, so a save scoped to
    another artefact must still reach the owning graph; writing into
    the scope graph instead silently shadow-copies the record (the
    V_10/V_23 duplicate incident).  The IRI-home graph wins among
    editable owners; for a record that exists nowhere yet, the
    IRI-home graph or ``scope_graph``.
    """
    owners = _owning_graphs(store, subject)
    home = _home_graph(store, str(subject))
    if owners:
        editable = [g for g in owners if not store.is_frozen(g)]
        if home is not None and any(
                g.identifier == home.identifier for g in editable):
            return home
        if editable:
            return editable[0]
        return owners[0]  # all frozen — the editable guard rejects
    return home if home is not None else scope_graph


def _assert_editable_graph(store, graph: Graph) -> None:
    """403 when the resolved write graph is a frozen version —
    ``editable_param`` guards the scope graph; the owning graph needs
    the same check when the two differ."""
    try:
        store.assert_editable(graph)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


def _id_collision(store, internal_id, own_iri):
    """The first counter-class subject (Variable/Equation/Index)
    dataset-wide carrying ``internal_id`` on a subject other than
    ``own_iri`` — or None.  Ids double as codegen names and emitted
    ``par[...]`` keys, so the uniqueness scope is the whole dataset,
    mirroring the consistency audit.  Frozen version graphs replicate
    their line's ids by design and are excluded."""
    for g in store.dataset.graphs():
        if store.is_frozen(g):
            continue
        for cls in ("Variable", "Equation", "Index"):
            for s in g.subjects(RDF.type, PROMO[cls]):
                if str(s) == own_iri:
                    continue
                if str(g.value(s, PROMO["internalID"])) == internal_id:
                    return str(s)
    return None


def _guard_structural_edit(store, graph, iri: str,
                           record: VariableRecord,
                           graph_iri: Optional[str] = None,
                           domain_move_planned: bool = False) -> None:
    """409 when ``record`` changes structural fields of a variable that
    equations reference.  No-op when the variable does not exist in
    ``graph`` (plain create).

    ``old`` is resolved in the write-graph's own scope — the same view
    the editor fetched and submitted — not dataset-wide: a shadow copy
    in an artefact graph would otherwise diff against the ontology
    copy and produce phantom locked-field 409s."""
    subject = URIRef(iri)
    if (subject, None, None) not in graph:
        return
    # Frozen variables are proven — the only legal write is unfreezing
    # (record.frozen=False), which then falls through to the normal
    # structural checks on whatever else changed in the same save.
    if _is_frozen(graph, subject) and record.frozen:
        raise HTTPException(status_code=409, detail={
            "message": "Variable is frozen (proven) — unfreeze it first",
            "frozen": True,
        })
    old = scoped_context(store, graph_iri).variables().get(iri)
    if old is not None and not old.domain_iri:
        # Legacy record without domain_iri — normalise to what the write
        # path derives, else the fill-in reports as a locked field.
        old = copy.copy(old)
        old.domain_iri = _domain_iri_for_name(store, graph_iri, old.network)
    changed = _structural_changes(old, record) if old is not None else []
    refs = _variable_references(store, iri)
    foreign_refs = [ref for ref in refs if ref["via"] != "lhs"]
    allowed = {"classifications"}
    if not foreign_refs or domain_move_planned:
        allowed.add("network")
        allowed.add("domain_iri")
    blocked = [field for field in changed if field not in allowed]
    # Only *foreign* references lock (another equation's rhs).  A
    # variable's own defining equations (via="lhs") are the definition
    # itself — rewriting them is exactly how an otherwise-unused
    # variable's signature gets redefined (ruled 2026-11-11).
    if foreign_refs and blocked:
        raise HTTPException(status_code=409, detail={
            "message": (
                "Variable is referenced by %d equation(s); "
                "structural field(s) locked: %s"
                % (len(foreign_refs), ", ".join(blocked))
            ),
            "locked_fields": blocked,
            "references": foreign_refs,
        })


def _structural_changes(old, record: VariableRecord) -> List[str]:
    """Structural fields differing between the stored variable and the
    incoming record.  ``global_ID`` falls back to the IRI fragment (the
    reader's convention), so an absent alias is not a change."""
    fragment = record.iri.split("#")[-1].split("/")[-1]
    # Additive token declarations are exempt: declaring carriesToken
    # adds metadata — it changes no equation semantics.  Removing or
    # *replacing* existing membership remains a locked structural
    # change (port licensing is a real consumer).
    old_tokens = sorted(getattr(old, "tokens", []))
    new_tokens = sorted(record.tokens)
    # additive: adding memberships is exempt (new ⊇ old — the
    # previously-untracked case falls out, old being trivially
    # contained).  A *pure* addition removes nothing — it can only
    # widen port candidacy, which surfaces as a Problem if it
    # ambiguates a binding, never silently.  Removing or replacing
    # membership remains a locked structural change.
    if set(new_tokens) >= set(old_tokens):
        tokens_pair = (old_tokens, old_tokens)
    else:
        tokens_pair = (old_tokens, new_tokens)
    # ``token_vector`` is absent from the lock set (ruled 2026-11-11):
    # it feeds only advisory signatures — nothing gates on it — so a
    # signature-only edit is the sanctioned fix path for token
    # advisories, the same argument as the additive exemption.
    pairs = [
        ("units",
         old.units.as_list() if getattr(old, "units", None) else [0] * 8,
         list(record.units)),
        ("index_structures",
         sorted(getattr(old, "index_structures", [])),
         sorted(record.index_structures)),
        ("tokens", tokens_pair[0], tokens_pair[1]),
        ("classifications",
         dict(getattr(old, "classifications", {})),
         dict(record.classifications)),
        ("port_variable", bool(getattr(old, "port_variable", False)),
         bool(record.port_variable)),
        ("network", getattr(old, "network", None), record.network),
        ("domain_iri", getattr(old, "domain_iri", None), record.domain_iri),
        ("internal_id", getattr(old, "internal_id", None),
         record.internal_id),
        ("alias:global_ID",
         getattr(old, "aliases", {}).get("global_ID") or record.iri,
         record.aliases.get("global_ID") or record.iri),
        ("alias:internal_code",
         getattr(old, "aliases", {}).get("internal_code"),
         record.aliases.get("internal_code")),
    ]
    return [name for name, before, after in pairs if before != after]


@router.get("/variables/{iri:path}/references")
def variable_references(iri: str) -> Dict[str, Any]:
    """Equations referencing the variable — lets the editor lock
    structural fields proactively (``used``) and explain 409s."""
    store = get_store()
    refs = _variable_references(store, iri)
    return {"iri": iri, "used": bool(refs), "references": refs}


@router.delete("/equations/{iri:path}")
def delete_equation(
    iri: str,
    graph_iri: Optional[str] = Depends(editable_param),
) -> Dict[str, Any]:
    """Delete a standalone equation node in the selected graph — the
    node plus its rhs expression tree plus any ``promo:hasEquation``
    ownership links in that graph.

    Needed for detached equation resources (e.g. migrated shadow copies
    in artefact graphs) that no variable owns and so can never be
    reached through the variable write path.  Frozen equations 409.
    """
    subject = URIRef(iri)
    _assert_absolute_iri(iri)
    store = get_store()
    graph = resolve_graph(store, graph_iri)
    if (subject, None, None) not in graph:
        raise HTTPException(status_code=404, detail="Equation not found")
    if _is_frozen(graph, subject):
        raise HTTPException(status_code=409, detail={
            "message": "Equation is frozen (proven) — unfreeze it first",
            "frozen": True,
        })
    _remove_equation(graph, subject)
    graph.remove((None, PROMO["hasEquation"], subject))
    return {"deleted": iri}


@router.delete("/variables/{iri:path}")
def delete_variable(
    iri: str,
    graph_iri: Optional[str] = Depends(editable_param),
    cascade: bool = Query(False),
) -> Dict[str, Any]:
    """Delete a variable from the selected artefact graph.

    Blocked (409) while *other* variables' equations reference it —
    unless ``cascade=true``, which performs the brutal delete the
    impact dialog already advertises: the variable, its own equations,
    every equation anywhere referencing it, and recursively the
    variables those equations define (their references expand the
    cone).  The cascade halts at frozen walls — a frozen variable or
    equation inside the cone 409s the whole operation; references in
    frozen *version* graphs are listed as unremovable blockers too.
    A frozen target always 409s.
    """
    store = get_store()
    # Resolve the graph that actually owns the subject — the editor
    # shows variables from the whole resolution scope (library +
    # ontology pins), so a delete request may name a variable that
    # lives outside the graph selected in the UI.
    subject = URIRef(iri)
    owners = [g for g in store.dataset.graphs()
              if (subject, None, None) in g]
    # ``?graph=`` targets one copy when a subject is duplicated across
    # graphs (the repair path); otherwise the first editable owner
    # keeps the lenient-scope behaviour.
    requested = store.graph(URIRef(graph_iri))
    graph = (requested if (subject, None, None) in requested
             else next((g for g in owners if not store.is_frozen(g)), None))
    if graph is None:
        if owners:
            raise HTTPException(status_code=409, detail={
                "message": "Variable is frozen (proven) — unfreeze it first",
                "frozen": True,
            })
        raise HTTPException(status_code=404, detail="Variable not found")
    if _is_frozen(graph, subject):
        raise HTTPException(status_code=409, detail={
            "message": "Variable is frozen (proven) — unfreeze it first",
            "frozen": True,
        })
    # Removing one copy while another editable graph still owns the
    # subject cannot dangle references — the variable survives there.
    other_live = [g for g in owners
                  if g.identifier != graph.identifier
                  and not store.is_frozen(g)]
    refs = [r for r in _variable_references(store, iri)
            if r["via"] != "lhs"]
    if refs and not cascade and not other_live:
        raise HTTPException(status_code=409, detail={
            "message": (
                "Variable is referenced by %d equation(s) — remove the "
                "referencing equations first" % len(refs)
            ),
            "references": refs,
        })

    if not cascade:
        _remove_variable(graph, subject)
        return {"deleted": iri}

    # Expand the deletion cone: variables + foreign equations, over all
    # artefact graphs (a library equation may reference an ontology
    # variable — leaving it would dangle the reference).
    cone_vars: Dict[str, Graph] = {iri: graph}
    cone_eqs: List[tuple] = []          # (graph, eq_subject)
    blockers: List[Dict[str, str]] = []
    queue = [iri]
    while queue:
        var_iri = queue.pop(0)
        for ref in _variable_references(store, var_iri):
            g = store.dataset.graph(URIRef(ref["graph"]))
            eq = URIRef(ref["equation"])
            if ref["via"] == "lhs":
                cone_eqs.append((g, eq))
                continue
            if store.is_frozen(g):
                # Published snapshots are immutable copies — deleting the
                # live variable leaves them self-consistent, so they are
                # neither removed nor blockers.
                continue
            if _is_frozen(g, eq):
                blockers.append({**ref, "reason": "frozen"})
                continue
            cone_eqs.append((g, eq))
            owner = next(iter(g.subjects(PROMO["hasEquation"], eq)), None)
            if owner is not None:
                o = str(owner)
                if o not in cone_vars:
                    if _is_frozen(g, owner):
                        blockers.append({
                            "equation": ref["equation"],
                            "graph": ref["graph"],
                            "via": "frozen-owner",
                            "reason": "frozen",
                            "variable": o,
                        })
                        continue
                    cone_vars[o] = g
                    queue.append(o)
    if blockers:
        raise HTTPException(status_code=409, detail={
            "message": (
                "Cascade blocked by %d frozen item(s) — unfreeze them "
                "first" % len(blockers)
            ),
            "frozen": True,
            "blockers": blockers,
        })
    for g, eq in cone_eqs:
        _remove_equation(g, eq)
    for var_iri, g in cone_vars.items():
        g.remove((URIRef(var_iri), None, None))
    return {"deleted": iri,
            "cascade": sorted(v for v in cone_vars if v != iri),
            "equations": sorted(str(e) for _, e in cone_eqs)}


def _validate_variable_latex(record: VariableRecord) -> None:
    alias = (record.aliases or {}).get("latex", "").strip()
    if not alias:
        return
    error = validate_latex_alias(alias)
    if error:
        raise HTTPException(
            status_code=422,
            detail={"field": "aliases.latex", "message": error},
        )


def _guard_label_collision(store, graph_iri: Optional[str],
                           record: VariableRecord,
                           exclude_iri: str) -> List[Dict[str, str]]:
    """409 when ``(network, label)`` collides with another variable in
    the artefact's resolution scope.

    The pair is the reference-resolution key: duplicate names in the
    same domain are not allowed (different domains are fine).  A domain
    move — or any rename — can manufacture a collision, so the guard
    applies to creates and updates alike.  Left unguarded, a duplicate
    silently binds ``network!label`` references to whichever subject
    iterates first and leaves unqualified references ambiguous.

    Returns the list of *cross-network* same-label variables — legal
    by design but treacherous (unqualified references resolve by
    network-tree distance, and label-keyed tooling outside the
    resolver picks one arbitrarily).  Callers surface the list as a
    non-blocking warning.
    """
    if not record.label:
        return []
    scope_vars = scoped_context(store, graph_iri).variables()
    conflicts = [
        v.iri for iri, v in scope_vars.items()
        if iri != exclude_iri
        and v.label == record.label
        and v.network == record.network
    ]
    if conflicts:
        raise HTTPException(status_code=409, detail={
            "message": (
                "Label %r already exists in domain %r — variable labels "
                "must be unique within a domain"
                % (record.label, record.network)),
            "conflicts": sorted(conflicts),
        })
    return [
        {"iri": v.iri, "network": v.network}
        for iri, v in scope_vars.items()
        if iri != exclude_iri
        and v.label == record.label
        and v.network != record.network
    ]


def _guard_token_consistency(record: VariableRecord) -> None:
    """Write-path token enforcement — exactly one rule (R-TOK-3).

    ``portVariable`` requires a ``carriesToken``: a tokenless port can
    license no connection, so the write 400s.

    Nothing else is enforced here.  Since the 2026-11-12 amendment
    (BL §38, principles §3) token declarations license connectivity
    only — the exponent-vector algebra and its write-path machinery
    (containment checks, ``{member: 1}`` defaulting, signature
    advisories) were removed.  Legacy ``tokenVector`` literals are
    inert metadata, roundtripped for data continuity but never
    interpreted; equation checking uses units and indices.
    """
    if record.port_variable and not record.tokens:
        raise HTTPException(
            status_code=400,
            detail=f"portVariable '{record.label}' requires carriesToken")


def _assert_absolute_iri(iri: str) -> None:
    """§26: instance IRIs are absolute — the pseudo-prefixed relative
    spellings (``promo:X``) that predated the artefact-namespace
    convention are rejected at the write boundary."""
    if not is_absolute(iri):
        raise HTTPException(
            status_code=400,
            detail=(
                "variable IRI must be absolute, under the owning "
                f"artefact's namespace (e.g. "
                "https://w3id.org/promo/library/#name) — got "
                f"{iri!r}"
            ),
        )
