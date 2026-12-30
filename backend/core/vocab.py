"""ProMo vocabulary constants and literal helpers.

Namespaces, artefact-type markers, seed tables and the shared
``_as_literal`` coercion — pure data, no store behaviour.  Split out
of ``graph_store`` so the persistence/seed mixins and the store share
one definition site.
"""

from __future__ import annotations

import json
import re
from typing import Any

from rdflib import Literal, Namespace

PROMO = Namespace("https://w3id.org/promo#")
PROMOLG = Namespace("https://w3id.org/promo/language#")
QUDT = Namespace("http://qudt.org/schema/qudt/")

# Artefact-type markers (docs/versioning-and-session-design.md): every
# artefact graph carries ``<graphIRI> a promo:<Type>`` so the catalogue
# can classify it.  ``promo:Version`` marks frozen graphs separately.
ARTEFACT_TYPES = ("Ontology", "Library", "Assignment", "Model", "Glass",
                  "Species", "Instantiation", "DataSource", "Closure",
                  "Data")

# Convention docs on self-describing vocabulary terms, applied by
# ``RdfStore.declare_vocabulary`` wherever the term is declared so every
# graph carries the contract inline.  The normative write-up is
# docs/value-cells.md.
VOCAB_DOCS = {
    "ValueCell":
        "One entry of a variable's value table (§20 ν channel).  The "
        "variable links it via promo:valueCell; the cell carries "
        "promo:value (literal scalar), promo:coordinate (JSON list of "
        "index-element IRIs ordered by the variable's indexStructure) "
        "and promo:atIndexElement links.  See docs/value-cells.md.",
    "valueCell":
        "Variable → promo:ValueCell: the variable's value table — ν "
        "parameter tables and initial-condition pins.  See "
        "docs/value-cells.md.",
    "elements":
        "On a promo:Index: JSON list of literal element names for a "
        "fixed index (component axis {x,y,z}).  Topological indices "
        "leave it unset — their elements are resolved per model at "
        "instantiation; fixed indices bind the declared names "
        "directly.",
    "coordinate":
        "On a promo:ValueCell: JSON list of index-element IRIs ordered "
        "by the variable's indexStructure — the authoritative cell "
        "coordinate.  Flat enumerations of a table walk the coordinate "
        "product last-index-fastest (C order).  See docs/value-cells.md.",
    "atIndexElement":
        "promo:ValueCell → index element IRI, for graph navigation.  "
        "Unordered — the authoritative element order is the cell's "
        "promo:coordinate literal.",
    "value":
        "Literal scalar payload — a constant's pre-bound value "
        "(ADR-008) or a promo:ValueCell's value.  Never an expression: "
        "computed values are promo:Expression trees behind "
        "promo:rhsExpression or 'initialise'-class equations.",
    "valueReference":
        "promo:ValueCell → promo:ValueCell: the curated data-layer "
        "cell this instantiation cell was resolved from (R-DATA-11 "
        "reference+snapshot).  The reference gives selection, "
        "provenance and upgrade paths; the copied promo:value is the "
        "reproducibility snapshot — the model artefact stays immutable "
        "and value-free.",
    "resolvedVersion":
        "On a promo:ValueCell carrying a promo:valueReference: the "
        "version stamp of the source data artefact at resolution time "
        "(R-DATA-11).  The staleness diagnostic compares it against "
        "the data artefact's current version — flagged, never "
        "silently updated; corrections propagate only through an "
        "explicit re-resolve.",
    "targetEntityType":
        "Connection rule target entity type, including subtypes reached "
        "through promo:parent. A constrained rule requires the caller to "
        "supply the matching target entity type; swapped bidirectional "
        "matches constrain the original rule target, not drawing order.",
    "drives":
        "Mechanism entity type → token(s) its driving effort carries "
        "(§32 stage-2 coupling signature).  Declared on mechanism "
        "leaf types, set-valued for coupled transports; inherited "
        "through promo:parent (mechanism_drives unions the ancestry).  "
        "Matching test: a peer variable couples as the effort when it "
        "is classified function:effort and carries this token.  The "
        "carried side is promo:token ancestry — effort token ≠ "
        "carried token (convection is momentum-driven, moves mass).",
    "ValueFill":
        "A fill rule covering many cells of a variable's value table "
        "at once — the '*' selector mechanism for mostly-uniform "
        "tables.  The variable links it via promo:valueFill; the fill "
        "carries promo:fillPattern (JSON list of element IRIs and '*' "
        "segments in indexStructure order) and promo:value.  Resolved "
        "to concrete cells at plan() time.  See docs/value-fill.md.",
    "valueFill":
        "Variable → promo:ValueFill: a fill rule covering a region of "
        "the variable's value table.  See docs/value-fill.md.",
    "fillPattern":
        "On a promo:ValueFill: JSON list like promo:coordinate but "
        "with '*' allowed per segment — '*' matches every element on "
        "that axis.  The most specific matching selector wins; equal-"
        "specificity overlaps are fill-conflict problems.  See "
        "docs/value-fill.md.",
    "DataSource":
        "Artefact type: a named graph representing one external data "
        "source — publication, database snapshot, or experimental "
        "record (R-DATA-8).  Carries promo:sourceCitation, "
        "promo:sourceDOI, promo:sourceType, promo:sourceLicense, "
        "promo:retrievalDate.  Sources freeze/version/pin like any "
        "artefact.  See docs/provenance-proposal.md.",
    "SourceLocation":
        "A location inside a promo:DataSource — table, figure, page, "
        "equation.  Carries promo:inSource, promo:locator (string, "
        "R-DATA-7: no subclasses) and promo:extractionFidelity.",
    "provenance":
        "Record → promo:SourceLocation: where this content was "
        "extracted from.  Attaches to variables, equations, networks "
        "AND value cells uniformly (R-DATA-8); network-level is the "
        "default, per-record links override.  Multiple links allowed.",
    "usesDataSource":
        "Artefact pin: the data sources this artefact's provenance "
        "links reference (R-DATA-5) — joins the pin discipline like "
        "usesOntology/usesSpecies for dependency-closure validation.",
    "Closure":
        "Artefact type: a var/expr artefact line carrying empirical "
        "closure content — fitted correlations, regime-indexed forms, "
        "opaque tabled surfaces (R-DATA-12/15).  Contradicting "
        "closures never share one flat namespace: alternative fits "
        "live in separate lines, pinned selectively via "
        "promo:usesClosure.",
    "usesClosure":
        "Artefact pin: the closure lines this artefact draws its "
        "empirical closure content from (R-DATA-17).  Unlike "
        "usesDataSource this IS a resolution pin — closure variables "
        "and equations resolve through it — because closure lines "
        "carry var/expr content.  The behaviour linker draws closure "
        "candidates only from pinned closure lines.",
    "Data":
        "Artefact type: a subject-scoped data artefact — where values "
        "live before they reach a model (R-DATA-2/11, §23).  Ordinary "
        "named graph, frozen, versioned, pinned like everything else; "
        "values carry provenance links per R-DATA-3/5/7/8.  Carries "
        "no var/expr content — hence usesData is NOT a resolution pin.",
    "usesData":
        "Artefact pin: the data artefacts this artefact's value "
        "references resolve into (R-DATA-11 reference+snapshot).  "
        "Like usesDataSource this is NOT a resolution pin — data "
        "artefacts carry values, never var/expr content — but joins "
        "the pin discipline for dependency-closure validation: an "
        "artefact pins every data artefact its references point into.",
    "inSource":
        "promo:SourceLocation → promo:DataSource: the source this "
        "location points into.",
    "locator":
        "On a promo:SourceLocation: human-readable locator string "
        "(e.g. 'Table II, p. 19').  Granularity by minting more "
        "locations, not type structure (R-DATA-7).",
    "sourceCitation": "On a promo:DataSource: full citation string.",
    "sourceDOI":
        "On a promo:DataSource: DOI / PI / URL string — never "
        "resolved at runtime (R-DATA-1).",
    "sourceType":
        "On a promo:DataSource: one of the ontology-seeded type "
        "instances (JournalArticle, DatabaseSnapshot, Thesis, "
        "ExperimentalRecord, …) — extensible only via ontology edits "
        "(R-DATA-6).",
    "sourceLicense":
        "On a promo:DataSource: license/permissions note — citations "
        "and extracted facts only, never reproduced text.",
    "retrievalDate":
        "On a promo:DataSource: ISO date the source was retrieved.",
    "extractionFidelity":
        "On a promo:SourceLocation: ontology-seeded instance "
        "(Verified, OcrUnverified, ManualTranscription) — the honest "
        "uncertainty channel, queryable (R-DATA-6).",
    "fitQuality":
        "On a record or location: ontology-seeded instance "
        "(Measured, Fitted, FittedHighUncertainty, Reviewed, Derived) "
        "qualifying parameter epistemics (R-DATA-6).",
    "TableSurface":
        "A numeric table binding one opaque-surface variable "
        "(R-DATA-15): the grid axes (ordered, JSON) and values "
        "(flat row-major JSON) plus the ontology-seeded interpolation "
        "method.  Interpolation is binding/codegen machinery — the "
        "parser is never extended for data interpolation; equations "
        "reference the surface variable like any other quantity.",
    "tableSurface":
        "Variable → promo:TableSurface: marks the variable as an "
        "opaque tabled surface (R-DATA-15) — it has no defining "
        "equation and none can exist; its value is the interpolant "
        "of its table at the axis arguments.",
    "tableAxes":
        "On a promo:TableSurface: JSON ordered list of axis objects "
        "{variable, units, grid} — the argument variables in "
        "signature order, their units vectors, and the sorted grid "
        "coordinates.  Axis order defines the row-major layout of "
        "promo:tableValues.",
    "tableValues":
        "On a promo:TableSurface: JSON flat row-major array of grid "
        "values, len = product of axis lengths.",
    "interpolationMethod":
        "On a promo:TableSurface: the ontology-seeded interpolation "
        "method instance (R-DATA-16) — per-table curation metadata, "
        "case-dependent by design.",
    "differentiabilityOrder":
        "On an interpolation-method instance: integer — the "
        "continuity class the interpolant guarantees (0 = C0, "
        "2 = C2, …).  Declared from birth (R-DATA-16).",
    "derivativeSemantics":
        "On an interpolation-method instance: ontology-seeded "
        "instance — interpolant-exact (the interpolant's own "
        "derivative, exact-within-the-fit) vs estimator-noise-model "
        "(identification-flavoured, provenance-bearing) (R-DATA-16).",
    "casNumber":
        "On a promo:Component: the species' CAS registry number "
        "(literal) — primary external registry key per R-DATA-9.  "
        "Data artefacts join species schemes on this key.",
    "inChI":
        "On a promo:Component: the species' InChI string (literal) — "
        "secondary external registry key per R-DATA-9, used when no "
        "CAS number is curated.",
    "aggregationState":
        "On a promo:Allocation: the declared ontology-seeded "
        "aggregation-state instance (aggstate_*).  Declared, never "
        "derived — aqueous is a data-organisation fact (standard-"
        "state convention), not a consequence of water presence.  "
        "Mixture keys carry the declared node exactly (R-DATA-9): no "
        "subsumption in joins even though the instances form a "
        "promo:parent tree.",
    "subjectKey":
        "On a promo:Data artefact's graph IRI: the exact species or "
        "mixture key literal (R-DATA-9 derivation) this artefact "
        "curates data about.  Strict single-subject scoping (ruled "
        "2026-12-10): one artefact, one subject — compendium sources "
        "split per subject at import.  Joins are exact-match, never "
        "subsumption.  Amended 2026-12-11: species-independent "
        "artefacts (closure coefficient sets, environment constants) "
        "carry no subjectKey — absence IS the species-independence "
        "declaration, not missing curation.",
    "DataQuantity":
        "A curated quantity record inside a data artefact (ruled "
        "2026-12-10): the local node values hang off — "
        "promo:valueCell scalars/tables or a promo:tableSurface — "
        "carrying rdfs:label browsing metadata.  Self-contained: "
        "data artefacts never reference var/expr variables; the "
        "match to model variables is the curator's selection act "
        "at resolve time, not an identity claim.",
    "unitVector":
        "On a variable or a promo:DataQuantity: JSON list of 8 SI "
        "dimension exponents (time, length, amount, mass, "
        "temperature, current, light, nil — the Units-class field "
        "order).  Storage is coherent-standard-units-only "
        "(R-DATA-4), so the vector is verification and display "
        "metadata: on data records it is the import transformation's "
        "machine-checkable target, and the resolve gesture refuses "
        "positive dimension mismatches (ruled 2026-12-10).",
    "feedsVariable":
        "On a promo:DataQuantity: an optional, multi-valued matching "
        "hint naming the library/ontology variable(s) this record's "
        "quantity can feed (ruled 2026-12-10).  A reference, never "
        "an identity claim — values stay local; the library is the "
        "suite's quantity vocabulary and variable IRIs are "
        "rename-stable keys.  Pin-required per the R-DATA-5 "
        "precedent: the referenced variable must be a promo:Variable "
        "visible in the artefact's resolution scope — pin the owning "
        "line (usesLibrary/usesOntology) before referencing it.",
    "continuityRequirement":
        "On a promo:Equation: an ontology-seeded continuity-"
        "requirement instance (contreq_*) the form must satisfy "
        "(ruled 2026-12-30, R-EQ-18).  Equation-level by design — "
        "the obligation attaches to the form, not the quantity, "
        "so alternatives on one variable differ (sharp provenance "
        "parent vs curated smooth child).  Unmarked equations "
        "carry no obligation; the zero-jump curation diagnostic "
        "still reports their jumps as advisories.",
    "coefficientsFor":
        "On a promo:Data artefact's graph IRI: the closure artefact "
        "this artefact's records are the fitted coefficient set of "
        "(ruled 2026-12-11).  The semantic backlink of the empirical-"
        "model binding — fitted coefficients belong to exactly one "
        "empirical model form, never to the physical property and "
        "never shared across closure families.  Distinct from the "
        "usesClosure pin: the pin is scope plumbing (feedsVariable "
        "validation), this declaration is meaning — what the data "
        "artefact IS.  Absent on subject-free artefacts that are "
        "not coefficient sets (environment constants, measured "
        "species data).",
    "inputUnitConvention":
        "On a closure artefact's graph IRI, multi-valued: the unit-"
        "composition instances naming the scaled units this "
        "artefact's fitted forms read their inputs in (R-DATA-26, "
        "ruled 2026-12-29).  Declaration for verification, never "
        "performance: curation machinery validates the spelled "
        "conversion algebra against it; no binding-time or "
        "codegen-time unit conversion exists anywhere.",
    "scaledUnit":
        "On a conversion constant: the unit-composition instance "
        "naming the scaled unit the constant converts into — "
        "canonical SI numeric times the constant gives the scaled "
        "numeric (R-DATA-26).  The validation join against closure "
        "inputUnitConvention declarations.",
    "hasFactorUnit":
        "On a unit composition: the factor-unit entries the "
        "composition is built from — QUDT's own representation "
        "(composition shape ruled 2026-12-29: QUDT's compound "
        "coverage is incomplete and every referenced IRI must "
        "resolve).",
    "factorUnit":
        "On a factor-unit entry: the QUDT unit IRI — reference and "
        "annotation only, never an import.",
    "factorExponent":
        "On a factor-unit entry: the integer exponent the factor "
        "unit carries in the composition.",
}

# Universal constants seeded into every ontology (ADR-008): pre-bound
# value slots, class ``constant``, network ``root`` — visible from every
# expression network via ancestor-chain resolution.  ``value`` is the
# code-surface literal; ``latex`` is the document-surface alias.
# Seed carries *machinery* constants only (the numerals the algebra
# needs).  Physical constants (g, k_B …) are authored content — g was
# moved out of the seed to the library as V_126 on 2026-11-25, matching
# the Boltzmann precedent (authored in the equation editor).
#   (fragment, label, value, latex alias, units, doc — None units =
#   dimensionless; None doc falls back to "Universal constant")
SEED_CONSTANTS = (
    ("const_zero", "zero", "0", "0", None, None),
    ("const_one", "one", "1", "1", None, None),
    ("const_half", "half", "0.5", r"\frac{1}{2}", None, None),
    # 2 — ruled 2026-12-22 in dialogue: electron-count factors and
    # stoichiometric small integers are exact mathematics, not data;
    # the numeral network carries them so equations stay literal-free
    # without inventing pseudo-coefficients (first consumer: the 2RT/F
    # Nernst factor of the Zhang OCP closure).
    ("const_two", "two", "2", "2", None, None),
    # π — exact mathematics, not measurement.  Needed wherever a
    # closed form uses trigonometric structure (empirical blending
    # windows, geometric factors); equations are symbolic-only, so
    # the constant must exist as a referenceable variable.
    ("const_pi", "pi", "3.141592653589793", r"\pi", None, None),
    # R-DATA-26 conversion constants (ruled 2026-12-29): exact
    # dimensionless ratios converting the canonical SI numeric of a
    # quantity into its scaled-unit numeric — ``v_scaled := v *
    # conv_*`` in explicit conversion algebra, the inverse direction
    # spelled ``v := v_scaled * inv(conv_*)``.  Exact by SI
    # definition (decimal prefixes), modeller-choice-free under the
    # two-leg test; seeded once, never re-authored per closure.
    # First consumer: the Podlaha mol/cm3 closure family.  Units in
    # curation metadata are named by QUDT IRIs (reference only).
    ("conv_mol_cm3", "conv_mol_cm3", "1e-6", "10^{-6}", None,
     "Exact conversion factor — concentration: canonical mol/m3 "
     "numeric times conv_mol_cm3 gives the mol/cm3 numeric "
     "(1 mol/cm3 = 10^6 mol/m3, SI decimal prefixes, exact by "
     "definition; QUDT unit:CentiM3-PER-M3 family reference).  "
     "R-DATA-26 conversion algebra content."),
    ("conv_g_cm3", "conv_g_cm3", "1e-3", "10^{-3}", None,
     "Exact conversion factor — density: canonical kg/m3 numeric "
     "times conv_g_cm3 gives the g/cm3 numeric "
     "(1 g/cm3 = 10^3 kg/m3, SI decimal prefixes, exact by "
     "definition).  R-DATA-26 conversion algebra content."),
    ("conv_S_cm", "conv_S_cm", "1e-2", "10^{-2}", None,
     "Exact conversion factor — conductivity: canonical S/m "
     "numeric times conv_S_cm gives the S/cm numeric "
     "(1 S/cm = 100 S/m, SI decimal prefixes, exact by "
     "definition).  R-DATA-26 conversion algebra content."),
)

# R-DATA-26 unit compositions (composition shape ruled 2026-12-29):
# scaled units are ontology-seeded shared instances — the R-DATA-6
# pattern — because they are the join point between the conversion
# constants (``promo:scaledUnit``) and closure artefact declarations
# (``promo:inputUnitConvention``).  Compound units compose QUDT's own
# way — factor units with exponents — because QUDT's compound coverage
# is incomplete (no MOL-PER-CentiM3 exists) and every referenced IRI
# must resolve.  Reference and annotation only: nothing here performs
# conversion.  New compositions enter through ontology edits here as
# consumers arrive.
#   (frag, label, ((qudt unit frag, exponent), ...))
QUDT_UNIT_NS = "http://qudt.org/vocab/unit/"
SEED_UNIT_COMPOSITIONS = (
    ("unitcomp_mol_cm3", "mol/cm3",
     (("MOL", 1), ("CentiM", -3))),
    ("unitcomp_g_cm3", "g/cm3",
     (("GM", 1), ("CentiM", -3))),
    ("unitcomp_S_cm", "S/cm",
     (("S", 1), ("CentiM", -1))),
)

# Conversion-constant frag -> unit-composition frag: the scaled unit
# the constant converts INTO (canonical SI numeric times the constant
# gives the scaled-unit numeric).
CONV_CONSTANT_UNITS = {
    "conv_mol_cm3": "unitcomp_mol_cm3",
    "conv_g_cm3": "unitcomp_g_cm3",
    "conv_S_cm": "unitcomp_S_cm",
}

# Seed-floor revision stamped as ``promo:seedFloor`` on every graph the
# migratable seed sequence (``apply_seed_floor``) has run against.
# Bump when any ``_seed_*`` step's content changes so the catalogue can
# flag draft ontology forks that predate the current floor.
SEED_FLOOR = "2026-12-30"


# R-DATA-16 interpolation-method taxonomy: ontology-seeded instances
# carrying differentiability order + derivative semantics from birth.
# The derivative-semantics axis is a plain value set; method instances
# annotate onto it.  (method frag, label, diff order, semantics frag)
SEED_DERIVATIVE_SEMANTICS = (
    ("interpderiv_interpolant_exact", "interpolant exact"),
    ("interpderiv_estimator_noise_model", "estimator with noise model"),
)
SEED_INTERPOLATION_METHODS = (
    # multilinear: C0 continuous on rectangular grids; piecewise-
    # constant interpolant-exact partials (discontinuous at cell
    # boundaries — the honest floor, curated smoothness is a
    # higher-order method's job).
    ("interp_multilinear", "multilinear", 0,
     "interpderiv_interpolant_exact"),
)

# R-DATA-6 provenance query axes: ontology-seeded instances, extension
# only through ontology edits.  (axis class fragment, class label,
# [(instance frag, label), ...])
SEED_PROVENANCE_AXES = (
    ("provclass_source_type", "SourceType", (
        ("provsrc_journal_article", "journal article"),
        ("provsrc_database_snapshot", "database snapshot"),
        ("provsrc_thesis", "thesis"),
        ("provsrc_experimental_record", "experimental record"),
    )),
    ("provclass_extraction_fidelity", "ExtractionFidelity", (
        ("provfid_verified", "verified"),
        ("provfid_ocr_unverified", "OCR unverified"),
        ("provfid_manual_transcription", "manual transcription"),
    )),
    ("provclass_fit_quality", "FitQuality", (
        ("provfit_measured", "measured"),
        ("provfit_fitted", "fitted"),
        ("provfit_fitted_high_uncertainty", "fitted high uncertainty"),
        ("provfit_reviewed", "reviewed"),
        ("provfit_derived", "derived"),
    )),
)

# R-DATA-9 aggregation-state taxonomy (ruled hierarchical 2026-12-10):
# ontology-seeded instances forming a promo:parent tree.  Mixtures key
# on the DECLARED node exactly — the hierarchy serves refinement and
# selection, never subsumption in key joins.  New states enter only
# through ontology edits here (the R-DATA-6 pattern); refinements
# (crystalline/amorphous, polymorph qualification) arrive with their
# first consumer.  (instance frag, label, parent frag or None)
SEED_AGGREGATION_STATES = (
    ("aggstate_fluid", "fluid", None),
    ("aggstate_gas", "gas", "aggstate_fluid"),
    ("aggstate_liquid", "liquid", "aggstate_fluid"),
    ("aggstate_aqueous", "aqueous", "aggstate_liquid"),
    ("aggstate_solid", "solid", None),
)

# R-EQ-18 continuity requirements (ruled 2026-12-30): ontology-
# seeded instances an equation may be marked with through
# ``promo:continuityRequirement``.  ``zero_jump`` — the mandatory
# curation check for piecewise forms feeding conserved-quantity
# inventory relations: both branches must evaluate equal at every
# condition root.  Instance-set extension only through ontology
# edits (the R-DATA-6 pattern) — a C1/differentiability
# requirement arrives with its first consumer.
# (instance frag, label)
SEED_CONTINUITY_REQUIREMENTS = (
    ("contreq_zero_jump", "zero jump"),
)

# Top-level equation-class hierarchy, seeded by
# ``seed._seed_equation_classes``.  ``instantiate`` is auto-set for
# ``Instantiate`` RHS; the rest are modeller-chosen.  ``initialise``
# (added 2026-09-28): equations that hold only at t=0 — computed or
# pinned initial conditions for integration/root problems.
SEED_EQUATION_CLASSES = (
    "generic", "instantiate", "balance", "empirical", "user_function",
    "initialise",
)

# Legacy prefixes used in old TriG files.
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")

# Conforming equation ids: ``E_1`` … ``E_999999``.  Anything else
# (notably legacy ``E_<epoch-ms>`` ids minted by the equation editor)
# is renumbered by ``_migrate_equation_ids``.
_EQUATION_ID_RE = re.compile(r"^E_(\d{1,6})$")

# ProMo14 ontology vocabulary extensions (see docs/ontology-editor-v1-ticket.md)
#
# Domain tree
#   promo:Domain            — a domain in the tree (replaces promo:Network)
#   promo:branch            — "physical" or "information" (top-level only)
#   promo:hasToken          — links a domain to tokens that live in it
#
# Classification axes
#   promo:ClassificationAxis — an axis definition
#   promo:axisName          — axis label (e.g. "role", "extensivity")
#   promo:AxisTerm          — a term in an axis hierarchy
#   promo:axisValue         — links a variable to an axis term
#   promo:hasAxis           — links a domain to an axis it defines
#
# Scale dimensions and values (first-class concept)
#   promo:ScaleDimension   — a scale dimension (time scale, length scale, user-defined)
#   promo:scaleName        — dimension name (e.g. "time", "length")
#   promo:dimensionKind    — "structural" | "content"  (structural dims compose
#                          entity types; content dims bind per model-node
#                          instance, e.g. phase as constitutive selector)
#   promo:hasDomain        — links a scale dimension to the domain where it is defined
#   promo:ScaleValue       — a value in a scale dimension's hierarchical tree
#   promo:hasScale         — links a scale value to its dimension
#   promo:scaleValueLabel  — label for a scale value (e.g. "microscopic", "macroscopic")
#
# Tokens
#   promo:Token            — a token type (what lives in a domain)
#   promo:tokenKind        — "conserved" | "reference"  (conserved tokens
#                          accumulate and ride token-flow arcs; reference
#                          tokens expose variable access on reference arcs)
#
# Entity type taxonomy (CWA 17960 — seed/default, not hardcoded schema)
#   promo:EntityType        — an entity type
#   promo:temporalType     — "constant" | "dynamic" | "event-dynamic"
#   promo:spatialType      — "uniform" | "distributed" (physical only)
#   promo:spatialSize      — "infinite" | "finite" | "infinitesimal" (physical only)
#   promo:hasScaleValue    — links an entity type to its scale value(s)
#
# Connection rules
#   promo:ConnectionRule    — a connection rule definition
#   promo:ruleType          — "physical-same" | "physical-cross" | "signal"
#   promo:sharedTokens      — tokens that must be shared for physical rules
#
# Equation classes (hierarchical)
#   promo:EquationClass     — an equation class node
#   promo:equationClass     — links an equation to its class (IRI, not string)
#
# Equations (nested in variable's named graph)
#   promo:Equation         — one equation (LHS variable + RHS expression)
#   promo:hasEquation      — links a variable to its equation(s)
#   promo:lhs              — the variable IRI being defined
#   promo:rhs              — the expression token stream (string)
#   promo:rhsLatex         — generated LaTeX of the RHS (cached)
#   promo:incidenceList     — list of variable IRIs in the RHS (JSON array)


def _as_literal(value: Any) -> Literal:
    if isinstance(value, bool):
        return Literal(value, datatype=XSD.boolean)
    if isinstance(value, int):
        return Literal(value, datatype=XSD.integer)
    if isinstance(value, float):
        return Literal(value, datatype=XSD.double)
    if isinstance(value, (list, dict)):
        return Literal(json.dumps(value))
    return Literal(str(value))
