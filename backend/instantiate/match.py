"""Candidate matching for instantiation fill assistance.

Ruled shape (user, 2026-12-10): **evidential ranking over hard
structural filters, explicit adoption** — never scalar confidence
scores, never silent writes.  The module is deliberately pure:
functions operate on plain strings and dataclasses extracted by the
service layer, so the matching algebra is testable without a store
— the same discipline as ``backend.species.keys``.

Semantics, in order of application:

**Hard filters (exclusions).**
- Positive dimension mismatch (both sides declare ``unitVector`` and
  differ) — the resolve gesture would refuse the adoption, so the
  candidate never surfaces.
- Non-scalar source records — v1 scope: only a record's scalar cell
  (key ``""``) participates in matching.  Coordinate-keyed source
  rows stay manual-picker content, their axis semantics unverified.
- Multi-position target keys — no candidates at all: a scalar source
  cannot honestly fix several index positions at once.
- Species-mismatch on single-component cells — a record about species
  B never fills species A's cell; mixture-scoped records never fill
  component cells either (the mixture property is not the species
  property — the pure-substance overlap is deferred design space).

**Evidence vectors — transparent, never weighted.**
- species: ``exact`` | ``unverified`` | ``na``
- dimension: ``compatible`` | ``unverified`` (mismatches excluded)
- hint: the record declares the variable in ``feedsVariable``
- frozen: read from a frozen version rather than the live draft

**Lexicographic ranking** (no arithmetic): species-exact first, then
hinted, then dimension-compatible, frozen preferred.  Labels never
rank — they are display-only (rename-stability discipline).

**Obviousness** — the auto-fill tier.  After dropping species-
unverified/na when exact matches exist, then dropping unhinted when
hints exist, exactly one survivor with *declared* dimension
compatibility is obvious.  Unverified dimensions are never obvious:
unverifiable is not agreement.  Everything else is review-tier —
proposed transparently, adopted explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Optional


@dataclass(frozen=True)
class SourceRecord:
    """A scalar-carrying quantity record in a pinned data artefact,
    extracted at one source version (latest frozen, else draft)."""
    record: str                       # quantity record IRI
    line: str                         # data artefact line IRI
    graph: str                        # version/draft graph read from
    version: str                      # versionInfo stamp ("" = draft)
    frozen: bool
    subject: str                      # the artefact's subjectKey
    label: str
    unit_vector: Optional[tuple]      # 8-exponent SI vector or None
    feeds: FrozenSet[str]             # feedsVariable variable IRIs
    scalar_cell: Optional[str]        # cell IRI of the record's "" key
    scalar_value: Any = None


@dataclass(frozen=True)
class SpeciesContext:
    """The species scheme's join surface: component IRI → R-DATA-9
    identity key (CAS → InChI → ProMo IRI fallback chain)."""
    comp_keys: Dict[str, str] = field(default_factory=dict)

    def key_of(self, component: str) -> Optional[str]:
        return self.comp_keys.get(component)

    def is_component(self, iri: str) -> bool:
        return iri in self.comp_keys


@dataclass(frozen=True)
class TargetVariable:
    """An editable instantiation variable with its key space and the
    species context of the entity type carrying it."""
    var: str
    entity_type: str
    keys: tuple                       # concrete coordinate keys
    unit_vector: Optional[tuple]
    mixture_keys: FrozenSet[str]      # distinct allocation mixture
                                      # keys across the type's nodes


@dataclass(frozen=True)
class Proposal:
    """One record proposing to fill one cell, with its evidence."""
    record: SourceRecord
    species: str                      # exact | unverified | na
    dimension: str                    # compatible | unverified
    hint: bool

    def as_entry(self, var: str, key: str) -> Dict[str, str]:
        """The resolve-gesture entry this proposal would adopt as."""
        return {"variable": var, "key": key,
                "sourceCell": self.record.scalar_cell}


# ---------------------------------------------------------------------------
# Cell classification
# ---------------------------------------------------------------------------

def cell_kind(key: str, ctx: SpeciesContext) -> str:
    """``scalar`` | ``species`` | ``indexed`` | ``multi`` — the
    structural shape deciding which evidence applies.  ``species``
    is a single-position key whose element is a scheme component;
    ``indexed`` a single non-component element; ``multi`` keys carry
    no candidates at all (v1 scope)."""
    if key == "":
        return "scalar"
    elements = key.split("|")
    if len(elements) > 1:
        return "multi"
    if ctx.is_component(elements[0]):
        return "species"
    return "indexed"


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------

def _species_evidence(kind: str, key: str, var: TargetVariable,
                      rec: SourceRecord, ctx: SpeciesContext) -> str:
    """``exact`` | ``unverified`` | ``na`` | ``excluded``."""
    if kind == "species":
        # Single-component cell: exact subject match or exclusion —
        # definitional, never heuristic.  Mixture records are subject-
        # scoped to their mixture key and can never equal a bare
        # component identity key, so they exclude here by the same
        # comparison.
        return ("exact" if rec.subject == ctx.key_of(key)
                else "excluded")
    if kind == "scalar":
        if not var.mixture_keys:
            return "na"
        if len(var.mixture_keys) == 1 and rec.subject in var.mixture_keys:
            return "exact"
        # Scalar cells on species-carrying entities are honestly
        # ambiguous — mixture quantities or species-free content the
        # variable does not declare.  Evidence, never exclusion.
        return "unverified"
    if kind == "indexed":
        return "na"
    return "excluded"                 # multi — unreachable, defensive


def _dimension_evidence(var_vec: Optional[tuple],
                        rec_vec: Optional[tuple]) -> str:
    """``compatible`` | ``unverified`` | ``excluded`` — mirroring the
    resolve gesture: positive mismatch refuses, undeclared on either
    side is unverifiable, never dimensionless."""
    if var_vec is not None and rec_vec is not None:
        return "compatible" if var_vec == rec_vec else "excluded"
    return "unverified"


def candidates_for_cell(var: TargetVariable, key: str,
                        records: List[SourceRecord],
                        ctx: SpeciesContext) -> List[Proposal]:
    """All surviving proposals for one cell, unordered.  Exclusions
    are the hard structural filters; everything surviving carries a
    transparent evidence vector."""
    kind = cell_kind(key, ctx)
    if kind == "multi":
        return []
    out: List[Proposal] = []
    for rec in records:
        if rec.scalar_cell is None:
            continue                  # no scalar cell to adopt
        dim = _dimension_evidence(var.unit_vector, rec.unit_vector)
        if dim == "excluded":
            continue
        spec = _species_evidence(kind, key, var, rec, ctx)
        if spec == "excluded":
            continue
        out.append(Proposal(
            record=rec, species=spec, dimension=dim,
            hint=var.var in rec.feeds))
    return out


# ---------------------------------------------------------------------------
# Ranking and obviousness
# ---------------------------------------------------------------------------

def rank(proposals: List[Proposal]) -> List[Proposal]:
    """Lexicographic evidence order — never arithmetic: species-exact,
    hinted, dimension-compatible, frozen; ties stable by label for a
    deterministic display."""
    def key(p: Proposal):
        return (
            0 if p.species == "exact" else 1,
            0 if p.hint else 1,
            0 if p.dimension == "compatible" else 1,
            0 if p.record.frozen else 1,
            p.record.label.lower(),
        )
    return sorted(proposals, key=key)


def obvious(proposals: List[Proposal]) -> Optional[Proposal]:
    """The auto-fill tier.  Species-exact beats unverified/na when
    present; curator hints beat structural silence when present;
    exactly one survivor with declared dimension compatibility is
    obvious — unverifiable is not agreement."""
    exact = [p for p in proposals if p.species == "exact"]
    pool = exact if exact else list(proposals)
    hinted = [p for p in pool if p.hint]
    if hinted:
        pool = hinted
    if len(pool) == 1 and pool[0].dimension == "compatible":
        return pool[0]
    return None


# ---------------------------------------------------------------------------
# Variable-level driver
# ---------------------------------------------------------------------------

@dataclass
class CellMatch:
    """The per-cell match readout: surviving proposals ranked, plus
    the obvious winner when the auto-fill tier fires."""
    key: str
    kind: str
    proposals: List[Proposal] = field(default_factory=list)
    fill: Optional[Proposal] = None


def match_variable(var: TargetVariable, records: List[SourceRecord],
                   ctx: SpeciesContext) -> List[CellMatch]:
    """Ranked, evidence-carried proposals for every concrete key of
    one variable."""
    out = []
    for key in var.keys:
        kind = cell_kind(key, ctx)
        props = rank(candidates_for_cell(var, key, records, ctx))
        out.append(CellMatch(key=key, kind=kind, proposals=props,
                             fill=obvious(props)))
    return out
