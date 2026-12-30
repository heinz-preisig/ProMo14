"""Pydantic models for the ontology editor API.

VariableRecord and EquationRecord extend the existing data model from
``docs/ontology-data-model.md`` — ``classifications`` is the only
 genuinely new field, replacing ``variable_class`` with a multi-axis map
 (§24: the flat class is a derived display, never stored).
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Domain tree
# ---------------------------------------------------------------------------


class NetworkRecord(BaseModel):
    """Legacy network record — kept for backward compat."""

    iri: str
    name: str
    label: Optional[str] = None
    parent: Optional[str] = None
    children: List[str] = Field(default_factory=list)


class DomainRecord(BaseModel):
    """Domain in the two-branch tree (physical / information)."""

    iri: str
    name: str
    label: Optional[str] = None
    parent: Optional[str] = None
    branch: Optional[str] = None  # "physical" or "information" (top-level only)
    children: List[str] = Field(default_factory=list)
    tokens: List[str] = Field(default_factory=list)  # token IRIs explicitly assigned to this domain
    inherited_tokens: List[str] = Field(default_factory=list)  # token IRIs inherited from ancestors (read-only)


# ---------------------------------------------------------------------------
# Classification axes
# ---------------------------------------------------------------------------


class ClassificationAxisRecord(BaseModel):
    iri: str
    domain: str  # domain IRI where this axis is defined
    name: str  # e.g. "role", "extensivity", "origin"
    parent: Optional[str] = None  # inherited from parent domain
    terms: List["AxisTermRecord"] = Field(default_factory=list)


class AxisTermRecord(BaseModel):
    iri: str
    axis: str  # axis IRI
    label: str
    parent: Optional[str] = None  # hierarchical (tree)


# ---------------------------------------------------------------------------
# Variables and equations (aligned with docs/ontology-data-model.md)
# ---------------------------------------------------------------------------


class EquationRecord(BaseModel):
    """Nested inside a variable, one per expression network."""

    iri: str
    internal_id: Optional[str] = None  # E_N code name
    lhs: str = ""  # variable IRI being defined
    rhs: str = ""  # token stream (global_ID form)
    rhs_latex: Optional[str] = None  # generated LaTeX, cached (nullable)
    equation_class: str = "generic"  # IRI of EquationClass node (hierarchical)
    #: R-EQ-18 (ruled 2026-12-30): ontology-seeded continuity-
    #: requirement instance IRI (``contreq_*``).  ``None`` = no
    #: obligation; explicit empty clears.  Absent key in the write
    #: payload preserves any stored mark.
    continuity_requirement: Optional[str] = None
    network: str = "universe"  # legacy/display domain name
    domain_iri: Optional[str] = None  # authoritative promo:inDomain target
    incidence_list: List[str] = Field(default_factory=list)  # derived, cached
    #: Non-fatal §24 advisories from the token algebra, refreshed at
    #: canonicalisation time alongside ``incidence_list``.
    warnings: List[str] = Field(default_factory=list)
    doc: str = ""
    created: Optional[str] = None
    modified: Optional[str] = None


class VariableRecord(BaseModel):
    # Identity & naming (three-name pattern)
    iri: str
    label: str
    internal_id: Optional[str] = None
    aliases: Dict[str, str] = Field(default_factory=dict)
    # extensible: internal_code, latex, matlab, python, modelica, ...

    # Domain / location
    network: str = "universe"  # legacy/display domain name
    domain_iri: Optional[str] = None  # authoritative promo:inDomain target
    #: Map of axis IRI -> axis term IRI (promo:axisValue) — §24: the
    #: single classification truth; the flat ``type`` kind is derived.
    classifications: Dict[str, str] = Field(default_factory=dict)
    port_variable: bool = False
    imported: bool = False  # ontology-editor metadata
    #: Frozen variables are proven/checked — edits and deletes 409 until
    #: unfrozen.  Distinct from graph-level version freezing.
    frozen: bool = False

    # Semantics
    doc: str = ""
    units: List[int] = Field(default_factory=lambda: [0] * 8)
    tokens: List[str] = Field(default_factory=list)
    # Algebraic token signature (§24): sparse exponent map over token IRIs;
    # absent/{} means untracked by the token algebra.
    token_vector: Optional[Dict[str, int]] = None
    # Pre-bound value slot — universal constants carry it permanently;
    # parameters get it at the instantiation stage (ADR-008).
    value: Optional[str] = None

    # Index structure
    index_structures: List[str] = Field(default_factory=list)

    @field_validator("index_structures")
    @classmethod
    def _indices_are_unique(cls, value: List[str]) -> List[str]:
        if len(value) != len(set(value)):
            raise ValueError("index structure must not repeat an index")
        return value

    # Equations (nested, one per expression network)
    equations: Dict[str, EquationRecord] = Field(default_factory=dict)

    # Codegen metadata (not consumed by equation editor)
    compiled_lhs: Optional[Dict] = None
    memory: Optional[Dict] = None

    # Audit
    created: Optional[str] = None
    modified: Optional[str] = None


# ---------------------------------------------------------------------------
# Indices
# ---------------------------------------------------------------------------


class IndexRecord(BaseModel):
    iri: str
    label: str
    short_name: Optional[str] = None
    network: str = "universe"
    domain_iri: Optional[str] = None
    index_class: str = "index"
    internal_id: Optional[str] = None
    aliases: Dict[str, str] = Field(default_factory=dict)
    token: Optional[str] = None
    #: Literal element set (``promo:elements``) for fixed indices —
    #: e.g. the component axis ``["x", "y", "z"]``.
    elements: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------


class TokenRecord(BaseModel):
    iri: str
    label: str
    parent: Optional[str] = None
    kind: Optional[Literal["conserved", "reference", "basis"]] = None


# ---------------------------------------------------------------------------
# Scales (first-class concept: time scale, length scale, user-defined)
# ---------------------------------------------------------------------------


class ScaleDimensionRecord(BaseModel):
    iri: str
    name: str  # e.g. "time", "length"
    domain: str  # domain IRI where this scale is defined
    parent: Optional[str] = None  # inherited from parent domain
    kind: Optional[Literal["structural", "content"]] = None
    values: List["ScaleValueRecord"] = Field(default_factory=list)


class ScaleValueRecord(BaseModel):
    iri: str
    dimension: str  # scale dimension IRI
    label: str  # e.g. "microscopic", "macroscopic"
    parent: Optional[str] = None  # hierarchical (tree)


# ---------------------------------------------------------------------------
# Entity types (CWA 17960 — seed/default, not hardcoded schema)
# ---------------------------------------------------------------------------


class EntityTypeRecord(BaseModel):
    iri: str
    label: str
    temporal_type: Literal["constant", "dynamic", "event-dynamic"]
    spatial_type: Optional[Literal["uniform", "distributed"]] = None  # physical only
    spatial_size: Optional[Literal["infinite", "finite", "infinitesimal"]] = None
    branch: str  # must match a top-level domain's branch label
    scale_values: List[str] = Field(default_factory=list)  # scale value IRIs
    description: str = ""
    parent: Optional[str] = None  # promo:parent — entity-type taxonomy
    capabilities: List[str] = Field(default_factory=list)  # §20, via ancestry
    #: promo:token — declared on mechanism *grouping* types
    #: (mass/energy transport): the token family the mechanism moves.
    #: Granularity within the family (e.g. mass vs component_mass) is
    #: a model-objective choice resolved via token ancestry.
    token: Optional[str] = None
    #: promo:drives — §32 stage-2, declared on mechanism *leaf* types:
    #: the token(s) the driving effort carries (e.g. convection →
    #: momentum, diffusion → component_mass).  Set-valued: a coupled
    #: transport declares one per effort kind it couples through.
    drives: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Connection rules
# ---------------------------------------------------------------------------


class ConnectionRuleRecord(BaseModel):
    iri: str
    rule_type: str  # label, e.g. "physical-same" | "signal" | "access" | "sensor" | "actuation"
    source_domain: Optional[str] = None  # optional domain constraint
    target_domain: Optional[str] = None
    shared_tokens: List[str] = Field(default_factory=list)  # token IRIs
    direction: Optional[Literal["bidirectional", "unidirectional"]] = None
    carrier: Optional[Literal["token-flow", "reference"]] = None
    scope: Optional[Literal["same", "cross", "any"]] = None
    #: §14 mediated flow — at least one endpoint *entity type* must
    #: descend from a token-bearing mechanism grouping (a transport).
    #: Enforcement needs the caller's etypes (`source_etype`/`target_etype`
    #: on resolve-connection); without them the check is skipped.
    requires_mechanism: bool = False
    target_entity_type: Optional[str] = None
    description: str = ""
    #: Synthesised ``promo#ArcType/<carrier>`` — server-side on reads;
    #: clients never synthesise arc-type IRIs themselves (§26).
    arc_type_iri: Optional[str] = None


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


class SaveRequest(BaseModel):
    # None → per-artefact-line fan-out (hub ticket #4); an explicit
    # filename selects the legacy whole-dataset single-file export.
    filename: Optional[str] = None


class PublishRequest(BaseModel):
    version: str
