import json

import pytest
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS

from backend.core import graph_store
from backend.core.graph_store import PROMO
from backend.main import app
from backend.testing import GraphClient


BASE = 'https://w3id.org/promo/ontology'


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('PROMO_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(graph_store, '_STORE', None)
    with GraphClient(app, graph_iri=BASE) as client:
        yield client
    monkeypatch.setattr(graph_store, '_STORE', None)


def add(client, tag, rhs=None, **over):
    v = dict(iri=f'{BASE}#{tag}', label=tag, internal_id=tag,
             network='universe', units=[0] * 8, tokens=[f'{BASE}#token_mass'],
             token_vector={'mass': 1})
    if rhs is not None:
        eid = 'E_' + tag
        v['equations'] = {eid: dict(iri=f'{BASE}#{eid}', internal_id=eid,
                                   lhs=v['iri'], rhs=rhs, network='universe')}
    v.update(over)
    r = client.post('/api/equation/variables', json=v)
    assert r.status_code == 200, r.text
    return r.json()


def report(client, graph=BASE):
    r = client.get('/api/equation/consistency', params={'graph': graph})
    assert r.status_code == 200, r.text
    return r.json()


def row(report, label):
    return next(r for r in report['equations'] if r['label'] == label)


def test_report_classifies_structural_errors_and_is_read_only(client):
    add(client, 'a')
    add(client, 'good', 'a')
    add(client, 'different_metadata', 'a', token_vector={'energy': 1})
    add(client, 'unknown', tokens=[], token_vector=None)
    add(client, 'no_signature', 'unknown')
    # Error rows: since 2026-11-30 the write path enforces checkability —
    # uncheckable equations exist only as *carried* records (legacy data,
    # or references broken by a later surface edit).  Seed them valid,
    # then patch the stored triples to simulate that state.
    add(client, 'broken', 'a')
    add(client, 'badunits', 'a')
    add(client, 'badindices', 'a')
    store = graph_store.get_store()
    g = store.graph(BASE)
    g.set((URIRef(f'{BASE}#E_broken'), PROMO['rhs'],
           Literal('does_not_exist')))
    # A never-accepted equation has no canonical tree — the stored
    # rhsExpression is authoritative over the promo:rhs cache.
    g.remove((URIRef(f'{BASE}#E_broken'), PROMO['rhsExpression'], None))
    g.set((URIRef(f'{BASE}#badunits'), PROMO['unitVector'],
           Literal('[1, 0, 0, 0, 0, 0, 0, 0]')))
    g.add((URIRef(f'{BASE}#badindices'), PROMO['indexStructure'],
           URIRef(f'{BASE}#idx_node')))
    before = set(store.dataset.quads())
    store.dirty = False
    out = report(client)
    # consistent 5 = good, different_metadata, no_signature + the two
    # R-DATA-10 seed-floor derivation equations (const_F, R), which are
    # legitimate ontology-graph content of the report scope.
    assert out['summary'] == {'consistent': 5, 'error': 3, 'bound-scope': 0}
    assert row(out, 'different_metadata')['status'] == 'consistent'
    assert row(out, 'no_signature')['status'] == 'consistent'
    assert row(out, 'broken')['status'] == 'error'
    assert row(out, 'badunits')['findings'][0]['code'] == 'units_mismatch'
    assert row(out, 'badindices')['findings'][0]['code'] == 'indices_mismatch'
    assert all('tokens' not in r['declared'] for r in out['equations'])
    assert set(store.dataset.quads()) == before
    assert store.dirty is False
    assert report(client)['revision'] == out['revision']


def test_pinned_scope_report_does_not_shadow_owning_graph(client):
    add(client, 'a')
    add(client, 'output', 'a')
    store = graph_store.get_store()
    library = 'https://example.org/library'
    graph = store.graph(library)
    graph.add((URIRef(library), RDF.type, PROMO['Library']))
    graph.add((URIRef(library), PROMO['usesOntology'], URIRef(BASE)))
    unrelated = store.graph('https://example.org/unrelated')
    unrelated.add((URIRef('https://example.org/unrelated#v'), RDF.type, PROMO['Variable']))
    out = report(client, library)
    # 3 = output + the two R-DATA-10 seed-floor derivation equations
    # (const_F, R), legitimately in scope through the usesOntology pin.
    assert len(out['equations']) == 3
    assert row(out, 'output')['graphs'] == [BASE]
    assert not list(graph.triples((URIRef(f'{BASE}#output'), None, None)))


def test_reordered_indices_not_a_structural_mismatch(client):
    indices = [f'{BASE}#idx_node', f'{BASE}#idx_species']
    add(client, 'a', index_structures=indices)
    add(client, 'permuted', 'a', index_structures=indices[::-1])
    assert row(report(client), 'permuted')['status'] == 'consistent'


def test_coordinate_operand_rows_are_bound_scope(client):
    """§41 σ-laws: expressions over a coordinate-class index (X binds
    the entity's contact arcs at instantiation) cannot reproduce the
    declared LHS signature in declared space — they report
    ``bound-scope``, not error.  Units are still compared."""
    x = f'{BASE}#idx_x'
    add(client, 'dirvec', index_structures=[x])
    add(client, 'peff', index_structures=[f'{BASE}#idx_node'])
    # Derived [N] vs declared [A_conv] — normally indices_mismatch.
    add(client, 'dirflow', 'reduceSum( ( dirvec * peff ), X )',
        index_structures=[f'{BASE}#idx_arc_convection'])
    # Bound-scope rows are still unit-checked.
    add(client, 'dirflow_bad', 'reduceSum( ( dirvec * peff ), X )',
        index_structures=[f'{BASE}#idx_arc_convection'],
        units=[1, 0, 0, 0, 0, 0, 0, 0])
    out = report(client)
    r = row(out, 'dirflow')
    assert r['status'] == 'bound-scope'
    assert [f['code'] for f in r['findings']] == ['bound_scope']
    rb = row(out, 'dirflow_bad')
    assert rb['status'] == 'error'
    assert rb['findings'][0]['code'] == 'units_mismatch'
    assert out['summary']['bound-scope'] == 1


def test_out_of_scope_operand_diagnosis(client):
    """An unresolvable operand may be defined in another artefact — a
    misplaced variable or a missing pin (the 2026-11-30 Axy incident:
    the equation sat in ontology while its extents lived in library).
    The error row should say where the label exists."""
    add(client, 'a')
    add(client, 'misplaced', 'a')
    store = graph_store.get_store()
    other = store.graph('https://example.org/other')
    x = URIRef('https://example.org/other#V_x')
    other.add((x, RDF.type, PROMO['Variable']))
    other.add((x, RDFS.label, Literal('x')))
    g = store.graph(BASE)
    g.set((URIRef(f'{BASE}#E_misplaced'), PROMO['rhs'],
           Literal('physical!x')))
    g.remove((URIRef(f'{BASE}#E_misplaced'), PROMO['rhsExpression'], None))
    r = row(report(client), 'misplaced')
    assert r['status'] == 'error'
    codes = [f['code'] for f in r['findings']]
    assert codes[0] == 'VarError'
    assert 'out_of_scope' in codes
    hint = next(f for f in r['findings'] if f['code'] == 'out_of_scope')
    assert 'https://example.org/other' in hint['message']
    assert 'other#V_x' in hint['message']


def test_scope_label_collisions_reported(client):
    """(network,label) duplicates are forbidden at write time, but a
    collision can still arrive via pin changes or pre-guard data — a
    scope-level report catches it wherever it appears."""
    add(client, 'x')
    store = graph_store.get_store()
    g = store.graph(BASE)
    dup = URIRef(f'{BASE}#V_dup')
    g.add((dup, RDF.type, PROMO['Variable']))
    g.add((dup, RDFS.label, Literal('x')))
    g.add((dup, PROMO['network'], Literal('universe')))
    out = report(client)
    assert out['collisions'] == [{
        'network': 'universe', 'label': 'x',
        'variables': sorted([f'{BASE}#x', f'{BASE}#V_dup']),
        'graphs': {f'{BASE}#x': [BASE], f'{BASE}#V_dup': [BASE]},
    }]


def test_token_signature_fix_endpoint_removed(client):
    assert client.post('/api/equation/consistency/fix', json={}).status_code in (404, 405)


def test_cross_network_label_overlaps_reported(client):
    """Same label in *different* networks is legal — network
    qualification disambiguates — but treacherous: unqualified
    references resolve by tree-distance and label-keyed tooling picks
    one arbitrarily (the r-as-position vs r-as-reaction-rate incident).
    The report flags such overlaps as advisory data; same-network
    duplicates remain in ``collisions`` and do not double-report here
    unless they also span networks."""
    add(client, 'ratepos_a', label='shared', network='universe')
    add(client, 'ratepos_b', label='shared', network='physical')
    add(client, 'uniqueone', label='unshared', network='universe')
    out = report(client)
    overlaps = {o['label']: o for o in out['label_overlaps']}
    assert 'shared' in overlaps
    ov = overlaps['shared']
    assert sorted(ov['networks']) == ['physical', 'universe']
    assert ov['networks']['universe'] == [f'{BASE}#ratepos_a']
    assert ov['networks']['physical'] == [f'{BASE}#ratepos_b']
    assert 'unshared' not in overlaps
    # advisory only — nothing enters collisions and nothing fails
    assert out['collisions'] == []


def test_shadow_copies_reported(client):
    """A record lives in exactly one artefact graph — but migrations
    and pre-guard data can strand copies in several (the E_51 split
    record: ontology carried the new rhs, the library shadow the old).
    The report flags multi-owned variables and equations passively."""
    add(client, 'sh', 'sh')
    store = graph_store.get_store()
    other = store.dataset.graph(URIRef('https://w3id.org/promo/library'))
    other.add((URIRef(f'{BASE}#sh'), RDF.type, PROMO['Variable']))
    other.add((URIRef(f'{BASE}#E_sh'), RDF.type, PROMO['Equation']))
    # unscoped query → scope covers every graph in the dataset
    r = client.get('/api/equation/consistency')
    assert r.status_code == 200, r.text
    out = r.json()
    shadows = {(s['subject'], s['kind']): s for s in out['shadows']}
    assert (f'{BASE}#sh', 'variable') in shadows
    assert (f'{BASE}#E_sh', 'equation') in shadows
    assert shadows[(f'{BASE}#sh', 'variable')]['graphs'] == sorted(
        [BASE, 'https://w3id.org/promo/library'])
    # and a scoped query confined to one graph stays silent
    out = report(client)
    assert out['shadows'] == []


def test_sparse_anchors_are_not_shadows(client):
    """R-DATA-24: a foreign alternative anchors sparse to the canonical
    variable — type + hasEquation only, metadata lives exclusively in
    the home graph.  Such anchors are the ruled attachment mechanism,
    not shadow copies; only copies carrying metadata (or nothing at
    all — dead weight) are reportable."""
    add(client, 'anc', 'anc')
    store = graph_store.get_store()
    other = store.dataset.graph(URIRef('https://w3id.org/promo/library'))
    subj = URIRef(f'{BASE}#anc')
    eq = URIRef(f'{BASE}#E_anc')
    other.add((subj, RDF.type, PROMO['Variable']))
    other.add((subj, PROMO['hasEquation'], eq))
    r = client.get('/api/equation/consistency')
    out = r.json()
    assert (f'{BASE}#anc', 'variable') not in {
        (s['subject'], s['kind']) for s in out['shadows']}
    # a bare type-only copy anchors nothing — still reportable cruft
    other.remove((subj, PROMO['hasEquation'], eq))
    out = client.get('/api/equation/consistency').json()
    assert (f'{BASE}#anc', 'variable') in {
        (s['subject'], s['kind']) for s in out['shadows']}


def test_frozen_version_copies_are_not_shadows(client):
    """A published version graph replicates every record of its line
    by design — frozen copies must not trip shadow detection (the
    const_zero/one/half false positive: seeded in the draft ontology
    and frozen into version 1.0)."""
    add(client, 'fz')
    store = graph_store.get_store()
    ver = store.dataset.graph(URIRef(f'{BASE}/1.0'))
    ver.add((ver.identifier, RDF.type, PROMO['Version']))
    ver.add((URIRef(f'{BASE}#fz'), RDF.type, PROMO['Variable']))
    r = client.get('/api/equation/consistency')
    out = r.json()
    assert out['shadows'] == []


CLO = 'https://example.org/closure-unitconvs'
CONV_MOL_CM3 = f'{BASE}#conv_mol_cm3'
UNIT_MOL_CM3 = f'{BASE}#unitcomp_mol_cm3'


def closure(client):
    store = graph_store.get_store()
    store.create_artefact_graph(CLO, 'Closure', uses=[BASE])
    return CLO


def add_closure_var(client, tag, rhs=None):
    v = dict(iri=f'{CLO}#{tag}', label=tag, internal_id=tag,
             network='physical', units=[0] * 8,
             tokens=[f'{BASE}#token_mass'],
             token_vector={'mass': 1})
    if rhs is not None:
        eid = 'E_' + tag
        v['equations'] = {eid: dict(iri=f'{CLO}#{eid}', internal_id=eid,
                                    lhs=v['iri'], rhs=rhs,
                                    network='physical')}
    r = client.post(f'/api/equation/variables?graph={CLO}', json=v)
    assert r.status_code == 200, r.text
    return r.json()


def declare_mol_cm3(client):
    store = graph_store.get_store()
    store.graph(CLO).add((URIRef(CLO), PROMO['inputUnitConvention'],
                          URIRef(UNIT_MOL_CM3)))


def unit_rows(out):
    return out['unit_conventions']


def test_unit_conventions_clean_silence(client):
    """Artefacts with neither declarations nor conversion constants get
    an empty section — the check never noise-fires on ordinary content."""
    clo = closure(client)
    add_closure_var(client, 'plain')
    add_closure_var(client, 'ordinary', 'plain')
    out = report(client, clo)
    assert unit_rows(out) == []


def test_unit_conventions_accepts_declared_forward_and_inverse(client):
    """The two ruled shapes pass: forward ``scaled := canonical * conv``
    and reverse ``canonical := scaled * inv(conv)``.  Direction is
    curation intent, deliberately outside machinery validation."""
    clo = closure(client)
    declare_mol_cm3(client)
    add_closure_var(client, 'c')
    add_closure_var(client, 'c_cm3', 'c * conv_mol_cm3')
    add_closure_var(client, 'c_back', '( c_cm3 * inv(conv_mol_cm3) )')
    out = report(client, clo)
    assert unit_rows(out) == []


def test_unit_conventions_undeclared_conversion_is_error(client):
    """R-DATA-26's core check: the conversion factor is dimensionless,
    so dimensional analysis cannot police a missing conversion — the
    artefact's inputUnitConvention declaration is the verification
    metadata it is checked against."""
    clo = closure(client)
    add_closure_var(client, 'c')
    add_closure_var(client, 'c_cm3', 'c * conv_mol_cm3')
    rows = unit_rows(report(client, clo))
    assert len(rows) == 1
    assert rows[0]['severity'] == 'error'
    assert rows[0]['code'] == 'undeclared-conversion'
    assert rows[0]['conversion'] == CONV_MOL_CM3
    assert rows[0]['unit'] == UNIT_MOL_CM3


def test_unit_conventions_conversion_shape_is_error(client):
    """A fitted form must consume the scaled variable, never the
    conversion constant directly; anything larger than the binary
    conversion product is malformed conversion algebra."""
    clo = closure(client)
    declare_mol_cm3(client)
    add_closure_var(client, 'c')
    add_closure_var(client, 'contaminated', 'c + conv_mol_cm3')
    rows = unit_rows(report(client, clo))
    shape = [r for r in rows if r['code'] == 'conversion-shape']
    assert [(r['severity'], r['code']) for r in shape] == [
        ('error', 'conversion-shape')]
    assert shape[0]['conversions'] == [CONV_MOL_CM3]
    # Malformed algebra is not a conversion equation, so the declared
    # composition remains unused — the advisory exposes the missing
    # conversion spelling alongside the shape error.
    assert ('advisory', 'declared-unused') in [
        (r['severity'], r['code']) for r in rows]


def test_unit_conventions_declared_unused_is_advisory(client):
    """A declaration no well-formed conversion equation uses is worth
    surfacing — stale declaration or missing conversion algebra — but
    it is advisory, never an error."""
    clo = closure(client)
    declare_mol_cm3(client)
    add_closure_var(client, 'plain')
    rows = unit_rows(report(client, clo))
    assert [(r['severity'], r['code']) for r in rows] == [
        ('advisory', 'declared-unused')]
    assert rows[0]['unit'] == UNIT_MOL_CM3
