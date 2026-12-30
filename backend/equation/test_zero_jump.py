"""Regression tests for the R-EQ-18 zero-jump curation diagnostic.

Unit tests build canonical trees directly; the real-data test loads
the committed ``data/*.trig`` read-only and runs the audit over the
closure graphs' piecewise content (Podlaha Table IV sharp parents,
Zhang OCP coefficient selections).
"""

import pytest

from .canonical import (
    ADD, INDEX_PRESERVING_PRODUCT, PIECEWISE, POWER, SUBTRACT,
    Expression, NumericConstant, VariableReference,
)
from .zero_jump import audit_piecewise, audit_equations

X = "http://ex/var/x"
K = "http://ex/var/k"


def _pw(cond, below, above):
    return Expression(PIECEWISE, (cond, below, above))


def _sub(a, b):
    return Expression(SUBTRACT, (a, b))


def _var(iri):
    return VariableReference(iri)


def _num(v):
    return NumericConstant(str(v))


# piecewise(x - 4, k, 2*x): jump = 2*4 - k at x=4.
JUMPY = _pw(_sub(_var(X), _num(4)), _var(K),
            Expression(INDEX_PRESERVING_PRODUCT, (_num(2), _var(X))))
# piecewise(x - 4, x + 4, 2*x): continuous at x=4 (both give 8).
SMOOTH = _pw(_sub(_var(X), _num(4)),
             Expression(ADD, (_var(X), _num(4))),
             Expression(INDEX_PRESERVING_PRODUCT, (_num(2), _var(X))))


def test_unmarked_jump_is_advisory():
    rows = audit_piecewise(JUMPY, lambda iri: 3.0 if iri == K else None,
                           marked=False)
    assert len(rows) == 1
    row = rows[0]
    assert row["status"] == "advisory"
    assert row["root"] == pytest.approx(4.0)
    assert row["jump"] == pytest.approx(5.0)  # 8 - 3


def test_marked_jump_is_error():
    rows = audit_piecewise(JUMPY, lambda iri: 3.0 if iri == K else None,
                           marked=True)
    assert rows[0]["status"] == "error"
    assert rows[0]["requirement"] == "contreq_zero_jump"


def test_marked_continuous_is_consistent():
    rows = audit_piecewise(SMOOTH, lambda iri: None, marked=True)
    assert rows[0]["status"] == "consistent"


def test_missing_values_is_unresolved_never_error():
    rows = audit_piecewise(JUMPY, lambda iri: None, marked=True)
    assert rows[0]["status"] == "unresolved"


def test_non_affine_condition_refuses():
    # cond = x*x - 4: not affine — honest refusal.
    cond = _sub(Expression(POWER, (_var(X), _num(2))), _num(4))
    rows = audit_piecewise(_pw(cond, _num(1), _num(2)),
                           lambda iri: None, marked=True)
    assert rows[0]["status"] == "unresolved"
    assert "affine" in rows[0]["message"]


def test_constant_condition_reports():
    cond = _sub(_var(K), _num(4))
    rows = audit_piecewise(_pw(cond, _num(1), _num(2)),
                           lambda iri: 4.0 if iri == K else None,
                           marked=False)
    assert rows[0]["status"] == "unresolved"
    assert "constant condition" in rows[0]["message"]


def test_nested_piecewise_all_boundaries():
    # piecewise(x-2, 1, piecewise(x-6, 3, 3)) — inner root at 6,
    # jump at outer root evaluated through the inner piecewise.
    inner = _pw(_sub(_var(X), _num(6)), _num(3), _num(3))
    outer = _pw(_sub(_var(X), _num(2)), _num(1), inner)
    rows = audit_piecewise(outer, lambda iri: None, marked=False)
    assert len(rows) == 2
    roots = sorted(r["root"] for r in rows)
    assert roots == [pytest.approx(2.0), pytest.approx(6.0)]
    outer_row = next(r for r in rows if r["root"] == pytest.approx(2.0))
    assert outer_row["jump"] == pytest.approx(2.0)  # 3 - 1


def test_audit_equations_batch():
    eqs = [{"iri": "eq/1", "lhs": "var/y", "rhs": JUMPY}]
    rows = audit_equations(
        eqs, lambda iri: 3.0 if iri == K else None,
        lambda iri: True)
    assert rows[0]["equation"] == "eq/1"
    assert rows[0]["variable"] == "var/y"
    assert rows[0]["status"] == "error"


# ---------------------------------------------------------------------
# Real-data regression: the committed closure content.
# ---------------------------------------------------------------------

from pathlib import Path

from backend.core.graph_store import RdfStore
from backend.equation.canonical_rdf import read_rhs_expression
from backend.core.vocab import PROMO
from rdflib import URIRef

REPO_DATA = Path(__file__).resolve().parents[2] / "data"
PODLAHA = "https://w3id.org/promo/closure-podlaha-tableIV"
OCP = "https://w3id.org/promo/closure-ocp-zhang"


@pytest.fixture(scope="module")
def store():
    s = RdfStore(REPO_DATA)
    s.load()
    return s


def _piecewise_eq_rows(store, graph_iri):
    """Run audit_piecewise over every canonical RHS in one graph,
    values resolved dataset-wide (variables' pre-bound promo:value
    or single scalar cell, then feedsVariable quantities)."""
    g = store.dataset.graph(graph_iri)
    graphs = [gg.identifier for gg in store.dataset.graphs()]

    def value_of(var_iri):
        var = URIRef(var_iri)
        found = []
        for gi in graphs:
            gg = store.dataset.graph(gi)
            lit = gg.value(var, PROMO["value"])
            if lit is not None:
                try:
                    return float(lit.toPython())
                except (TypeError, ValueError):
                    pass
            details = store.value_cell_details(gg, var)
            if len(details) == 1:
                only = next(iter(details.values()))
                try:
                    return float(only["value"])
                except (TypeError, ValueError, KeyError):
                    pass
            for q in gg.subjects(PROMO["feedsVariable"], var):
                d = store.value_cell_details(gg, q)
                if len(d) == 1:
                    try:
                        found.append(float(
                            next(iter(d.values()))["value"]))
                    except (TypeError, ValueError, KeyError):
                        pass
        distinct = {v for v in found}
        return distinct.pop() if len(distinct) == 1 else None

    rows = []
    for eq in set(g.subjects(predicate=PROMO["rhsExpression"])):
        tree = read_rhs_expression(g, eq)
        lhs = g.value(eq, PROMO["lhs"])
        rows.extend(audit_piecewise(
            tree, value_of, marked=False,
            equation_iri=str(eq),
            variable_iri=str(lhs) if lhs else ""))
    return rows


def test_podlaha_sharp_jumps_surface(store):
    rows = _piecewise_eq_rows(store, PODLAHA)
    assert rows, "expected piecewise equations in the Podlaha closure"
    resolved = [r for r in rows if r["status"] != "unresolved"]
    unresolved = [r for r in rows if r["status"] == "unresolved"]
    for r in rows:
        print(r["status"], r["equation"].rsplit("#", 1)[-1],
              r.get("jump"), r.get("message", "")[:80])
    # The sharp transcriptions carry documented jumps — they must
    # surface as advisories (unmarked), not silently pass.
    jumps = [r for r in resolved if r["status"] == "advisory"]
    assert jumps, "expected at least one jump advisory"


def test_ocp_selection_jumps_surface(store):
    rows = _piecewise_eq_rows(store, OCP)
    assert rows, "expected piecewise equations in the OCP closure"
    for r in rows:
        print(r["status"], r["equation"].rsplit("#", 1)[-1],
              r.get("jump"), r.get("message", "")[:80])
    # Coefficient-selection piecewises: lo/hi jumps are real.
    assert any(r["status"] == "advisory" for r in rows)
