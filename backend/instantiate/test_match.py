"""Pure-unit tests for the candidate-matching algebra (match.py).

Ruled semantics under test (user, 2026-12-10 — evidential ranking
over hard structural filters, explicit adoption):

- exclusions: dimension mismatch, species mismatch on component
  cells, mixture records on component cells, multi-position keys
- evidence vectors are transparent — species/dimension/hint, never
  weighted scores; labels never rank
- ranking is lexicographic: exact species, hint, declared dimension,
  frozen
- obviousness: exact-species filter, then hint filter, then unique
  survivor with DECLARED dimension compatibility — unverifiable is
  never obvious
"""

from backend.instantiate.match import (
    SourceRecord,
    SpeciesContext,
    TargetVariable,
    candidates_for_cell,
    cell_kind,
    match_variable,
    obvious,
    rank,
)

WATER = "http://ex.org/sp#Component_water"
ETHANOL = "http://ex.org/sp#Component_ethanol"
WATER_KEY = "7732-18-5"
ETHANOL_KEY = "64-17-5"
MIX_KEY = "http://w3id.org/promo/ontology#aggstate_liquid|7732-18-5"

CP = (0, 2, -1, 0, -1, 0, 0, 0)       # molar heat capacity-ish vector
DENSITY = (-3, 0, 0, 1, 0, 0, 0, 0)   # mass per volume

CTX = SpeciesContext(comp_keys={WATER: WATER_KEY, ETHANOL: ETHANOL_KEY})

VAR = "http://ex.org/lib#cp"


def record(record_iri, subject, vector=CP, feeds=(), frozen=True,
           version="v1", cell=None, label=""):
    return SourceRecord(
        record=record_iri, line="http://ex.org/data", graph="g",
        version=version, frozen=frozen, subject=subject,
        label=label or record_iri.rsplit("#", 1)[-1],
        unit_vector=vector, feeds=frozenset(feeds),
        scalar_cell=cell or record_iri + "/cell",
        scalar_value=1.0)


def target(keys=("",), vector=CP, mixture=()):
    return TargetVariable(
        var=VAR, entity_type="et", keys=tuple(keys),
        unit_vector=vector, mixture_keys=frozenset(mixture))


# ---------------------------------------------------------------------------
# cell classification
# ---------------------------------------------------------------------------

def test_cell_kind_scalar():
    assert cell_kind("", CTX) == "scalar"


def test_cell_kind_species():
    assert cell_kind(WATER, CTX) == "species"


def test_cell_kind_indexed_non_component():
    assert cell_kind("http://ex.org/pos/1", CTX) == "indexed"


def test_cell_kind_multi():
    assert cell_kind(f"{WATER}|http://ex.org/pos/1", CTX) == "multi"


# ---------------------------------------------------------------------------
# hard filters
# ---------------------------------------------------------------------------

def test_dimension_mismatch_excluded():
    rec = record("r1", WATER_KEY, vector=DENSITY)
    var = target(keys=(WATER,))
    assert candidates_for_cell(var, WATER, [rec], CTX) == []


def test_species_mismatch_excluded_on_component_cells():
    rec = record("r1", ETHANOL_KEY)
    var = target(keys=(WATER,))
    assert candidates_for_cell(var, WATER, [rec], CTX) == []


def test_species_match_survives():
    rec = record("r1", WATER_KEY)
    var = target(keys=(WATER,))
    out = candidates_for_cell(var, WATER, [rec], CTX)
    assert len(out) == 1 and out[0].species == "exact"


def test_mixture_record_excluded_from_component_cells():
    rec = record("r1", MIX_KEY)
    var = target(keys=(WATER,))
    assert candidates_for_cell(var, WATER, [rec], CTX) == []


def test_multi_position_key_carries_no_candidates():
    rec = record("r1", WATER_KEY)
    var = target(keys=(f"{WATER}|x",))
    assert candidates_for_cell(var, f"{WATER}|x", [rec], CTX) == []


def test_record_without_scalar_cell_never_proposes():
    rec = record("r1", WATER_KEY)
    rec = SourceRecord(**{**rec.__dict__, "scalar_cell": None})
    var = target(keys=(WATER,))
    assert candidates_for_cell(var, WATER, [rec], CTX) == []


# ---------------------------------------------------------------------------
# evidence vectors
# ---------------------------------------------------------------------------

def test_scalar_cell_mixture_exact():
    rec = record("r1", MIX_KEY)
    var = target(keys=("",), mixture=(MIX_KEY,))
    out = candidates_for_cell(var, "", [rec], CTX)
    assert len(out) == 1 and out[0].species == "exact"


def test_scalar_cell_species_record_unverified_not_excluded():
    rec = record("r1", WATER_KEY)
    var = target(keys=("",), mixture=(MIX_KEY,))
    out = candidates_for_cell(var, "", [rec], CTX)
    assert len(out) == 1 and out[0].species == "unverified"


def test_scalar_cell_without_mixture_context_is_na():
    rec = record("r1", WATER_KEY)
    var = target(keys=("",), mixture=())
    out = candidates_for_cell(var, "", [rec], CTX)
    assert len(out) == 1 and out[0].species == "na"


def test_dimension_unverified_when_undeclared_either_side():
    rec = SourceRecord(**{**record("r1", WATER_KEY).__dict__,
                          "unit_vector": None})
    var = target(keys=(WATER,))
    out = candidates_for_cell(var, WATER, [rec], CTX)
    assert len(out) == 1 and out[0].dimension == "unverified"


def test_hint_evidence():
    rec = record("r1", WATER_KEY, feeds=(VAR,))
    var = target(keys=(WATER,))
    out = candidates_for_cell(var, WATER, [rec], CTX)
    assert out[0].hint is True


# ---------------------------------------------------------------------------
# ranking — lexicographic, labels never evidence
# ---------------------------------------------------------------------------

def test_exact_species_outranks_unverified():
    exact = record("r1", WATER_KEY)
    unver = record("r2", ETHANOL_KEY, feeds=(VAR,))
    var = target(keys=("",), mixture=(MIX_KEY,))
    # r1 is species-record unverified on a scalar cell; r2 too — use
    # mixture-exact for the contrast instead:
    mixexact = record("r3", MIX_KEY)
    props = candidates_for_cell(var, "", [unver, mixexact], CTX)
    ranked = rank(props)
    assert ranked[0].record.record == "r3"


def test_hint_outranks_unhinted_within_same_species_evidence():
    plain = record("r1", WATER_KEY)
    hinted = record("r2", WATER_KEY, feeds=(VAR,))
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [plain, hinted], CTX)
    assert rank(props)[0].record.record == "r2"


def test_frozen_preferred_within_equal_evidence():
    draft = record("r1", WATER_KEY, frozen=False, version="")
    frozen = record("r2", WATER_KEY, frozen=True, label="aaa")
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [draft, frozen], CTX)
    assert rank(props)[0].record.record == "r2"


# ---------------------------------------------------------------------------
# obviousness — the auto-fill tier
# ---------------------------------------------------------------------------

def test_unique_exact_compatible_is_obvious():
    rec = record("r1", WATER_KEY)
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [rec], CTX)
    assert obvious(props) is not None


def test_two_equal_candidates_never_obvious():
    r1 = record("r1", WATER_KEY)
    r2 = record("r2", WATER_KEY)
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [r1, r2], CTX)
    assert obvious(props) is None


def test_unverified_dimension_never_obvious():
    rec = SourceRecord(**{**record("r1", WATER_KEY).__dict__,
                          "unit_vector": None})
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [rec], CTX)
    assert obvious(props) is None


def test_hint_breaks_species_tie():
    plain = record("r1", WATER_KEY)
    hinted = record("r2", WATER_KEY, feeds=(VAR,))
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [plain, hinted], CTX)
    win = obvious(props)
    assert win is not None and win.record.record == "r2"


def test_two_hints_still_ambiguous():
    h1 = record("r1", WATER_KEY, feeds=(VAR,))
    h2 = record("r2", WATER_KEY, feeds=(VAR,))
    var = target(keys=(WATER,))
    props = candidates_for_cell(var, WATER, [h1, h2], CTX)
    assert obvious(props) is None


def test_exact_species_shadows_unverified_unique_hint():
    # A hinted but species-unverified record must not win when an
    # exact species match exists — the hint filter runs inside the
    # exact pool, never across species evidence.
    exact = record("r1", MIX_KEY)
    hinted_unverified = record("r2", WATER_KEY, feeds=(VAR,))
    var = target(keys=("",), mixture=(MIX_KEY,))
    props = candidates_for_cell(var, "", [exact, hinted_unverified],
                                CTX)
    win = obvious(props)
    assert win is not None and win.record.record == "r1"


# ---------------------------------------------------------------------------
# variable-level driver
# ---------------------------------------------------------------------------

def test_match_variable_covers_every_key():
    rec = record("r1", WATER_KEY)
    var = target(keys=(WATER, ETHANOL))
    out = match_variable(var, [rec], CTX)
    assert [m.key for m in out] == [WATER, ETHANOL]
    water = out[0]
    ethanol = out[1]
    assert water.fill is not None            # exact, unique, declared
    assert ethanol.proposals == []           # species mismatch
