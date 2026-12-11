import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  autofillValues,
  bundleUrl,
  exportToDir,
  generateCode,
  getCandidates,
  getQuantities,
  getStaleValues,
  getValues,
  GRAPH_IRI,
  loadCatalogue,
  loadReport,
  putValues,
  resolveValues,
  saveStore,
  solveInitial,
  VARS_IRI,
} from './api'
import type {
  AutofillOut,
  CandidateProposal,
  CandidateVariable,
  CatalogueLine,
  CodeOut,
  EntityInstantiation,
  ExportOut,
  InitialOut,
  InstantiationReport,
  Quantity,
  StaleValue,
  ValueCellMeta,
  VarBinding,
} from './types'
import { useStoreDirty } from '@promo/ui'

/** All coordinate keys for a binding — the cartesian product of its
 *  index element sets, "|"-joined in indexStructure order, last index
 *  fastest (a scalar yields the single empty key).  Convention:
 *  docs/value-cells.md. */
function coordKeys(indices: Record<string, string[] | null>): string[] {
  let keys = ['']
  for (const els of Object.values(indices))
    keys = keys.flatMap((k) => (els ?? []).map((e) => (k ? `${k}|${e}` : e)))
  return keys
}

/** Sub-index IRI → member element set, from the incidence report —
 *  the client-side mirror of plan()'s ``subsets`` for element-class
 *  fill selectors (docs/value-fill.md). */
function subsetsOf(report: InstantiationReport) {
  const subs = new Map<string, Set<string>>()
  for (const inc of report.incidence.sub_indices)
    subs.set(inc.index, new Set(inc.arcs))
  return subs
}

/** The fill a concrete coordinate resolves to under the draft table
 *  — exact keys are checked by the caller first; here only patterns
 *  ('*' or sub-index segments) match, best per-axis weight wins
 *  (element 2, sub-index 1, '*' 0 — same as plan._value_table). */
function resolveFill(
  tbl: Record<string, string>,
  coord: string,
  subs: Map<string, Set<string>>,
): { val: string; pat: string } | null {
  const coordSegs = coord === '' ? [] : coord.split('|')
  let best = -1
  let hit: { val: string; pat: string } | null = null
  for (const [key, raw] of Object.entries(tbl)) {
    if (raw.trim() === '') continue
    const segs = key.split('|').filter(Boolean)
    if (!segs.includes('*') && !segs.some((s) => subs.has(s))) continue
    if (segs.length !== coordSegs.length) continue
    let score = 0
    let ok = true
    for (let i = 0; i < segs.length; i++) {
      if (segs[i] === coordSegs[i]) score += 2
      else if (segs[i] === '*') { /* wildcard — no weight */ }
      else if (subs.get(segs[i])?.has(coordSegs[i])) score += 1
      else { ok = false; break }
    }
    if (ok && score > best) {
      best = score
      hit = { val: raw, pat: key }
    }
  }
  return hit
}

/** Parse a par input — a lone number or a comma/space-separated flat
 *  list (index order). */
function parsePar(raw: string): number | number[] | undefined {
  const t = raw.trim()
  if (!t) return undefined
  const parts = t.split(/[\s,;]+/).filter(Boolean)
  const nums = parts.map(Number)
  if (nums.some(Number.isNaN)) return undefined
  return nums.length === 1 ? nums[0] : nums
}

const TARGETS = ['python', 'julia', 'matlab', 'data'] as const
type Target = (typeof TARGETS)[number]

/** Short display form of an IRI — the label map, else the fragment. */
function useLabel(report: InstantiationReport | null) {
  return useCallback(
    (iri: string | null | undefined): string => {
      if (!iri) return '—'
      const lab = report?.labels?.[iri]
      if (lab) return lab
      const frag = iri.split(/[/#]/).pop()
      return frag || iri
    },
    [report],
  )
}

const S = {
  app: {
    display: 'flex', flexDirection: 'column' as const,
    height: '100%', color: '#1a1a1a',
  },
  header: {
    display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' as const,
    padding: '10px 16px', background: '#fff',
    borderBottom: '1px solid #ddd', minHeight: 48,
  },
  title: { fontSize: 16, fontWeight: 600 },
  meta: { fontSize: 14, color: '#666', fontFamily: 'monospace' },
  main: {
    flex: 1, overflow: 'auto', padding: 16,
    display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16,
    alignContent: 'start',
  },
  card: {
    background: '#fff', border: '1px solid #ddd', borderRadius: 6,
    padding: 12, marginBottom: 12,
  },
  h3: { margin: '0 0 8px', fontSize: 15, fontWeight: 600, color: '#333' },
  table: { width: '100%', borderCollapse: 'collapse' as const, fontSize: 14 },
  th: {
    textAlign: 'left' as const, padding: '4px 8px', color: '#666',
    borderBottom: '1px solid #eee', fontWeight: 600, fontSize: 13,
  },
  td: { padding: '4px 8px', borderBottom: '1px solid #f3f3f3' },
  badge: (bg: string) => ({
    display: 'inline-block', padding: '1px 7px', borderRadius: 10,
    fontSize: 13, fontWeight: 600, background: bg, color: '#fff',
  }),
  pre: {
    margin: 0, padding: 12, background: '#0f172a', color: '#e2e8f0',
    borderRadius: 6, fontSize: 14, lineHeight: 1.5, overflow: 'auto',
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
    maxHeight: '60vh',
  },
  btn: (primary: boolean) => ({
    padding: '6px 14px', fontSize: 15, fontWeight: 600, cursor: 'pointer',
    border: '1px solid ' + (primary ? '#2563eb' : '#ccc'),
    borderRadius: 6, background: primary ? '#2563eb' : '#fff',
    color: primary ? '#fff' : '#333',
  }),
  select: {
    padding: '6px 8px', fontSize: 15, borderRadius: 6,
    border: '1px solid #ccc', background: '#fff',
  },
}

function Problems({ report }: { report: InstantiationReport }) {
  if (!report.problems.length) return null
  return (
    <div style={{ ...S.card, borderColor: '#f59e0b', background: '#fffbeb' }}>
      <h3 style={{ ...S.h3, color: '#b45309' }}>
        {report.problems.length} problem{report.problems.length > 1 ? 's' : ''}
      </h3>
      {report.problems.map((p, i) => (
        <div key={i} style={{ fontSize: 14, padding: '2px 0' }}>
          {p.doc
            ? <a href={p.doc} target="_blank" rel="noreferrer"
                 style={{ textDecoration: 'none' }}>
                <span style={S.badge('#f59e0b')}>{p.kind}</span>
              </a>
            : <span style={S.badge('#f59e0b')}>{p.kind}</span>}{' '}
          {p.message}
        </div>
      ))}
    </div>
  )
}

function EntityCard({
  e, lab,
}: { e: EntityInstantiation; lab: (i: string | null | undefined) => string }) {
  return (
    <div style={S.card}>
      <h3 style={S.h3}>
        {lab(e.entity_type)}{' '}
        <span style={{ fontWeight: 400, color: '#888', fontSize: 13 }}>
          {e.nodes.length} node{e.nodes.length !== 1 ? 's' : ''}
          {e.closed ? ' · closed' : ' · open'}
        </span>
      </h3>
      <table style={S.table}>
        <thead>
          <tr>
            <th style={S.th}>variable</th>
            <th style={S.th}>binding</th>
            <th style={S.th}>instance</th>
            <th style={S.th}>indices</th>
          </tr>
        </thead>
        <tbody>
          {e.variables.map((v) => (
            <tr key={v.instance}>
              <td style={S.td}>{lab(v.var)}</td>
              <td style={S.td}>
                <span style={S.badge(
                  v.binding === 'incidence' ? '#7c3aed'
                  : v.binding === 'port' ? '#0891b2'
                  : v.binding === 'parameter' ? '#059669'
                  : v.binding === 'constant' ? '#65a30d'
                  : '#64748b',
                )}>
                  {v.binding}
                </span>
                {v.role === 'state' && (
                  <span style={{ ...S.badge('#dc2626'), marginLeft: 4 }}>
                    state
                  </span>
                )}
              </td>
              <td style={{ ...S.td, fontFamily: 'monospace' }}>{v.instance}</td>
              <td style={{ ...S.td, color: '#888', fontSize: 13 }}>
                {Object.entries(v.indices)
                  .map(([i, els]) => els == null
                    ? `${lab(i)}[·]` : `${lab(i)}[${els.length}]`)
                  .join(' ')}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {e.equations.length > 0 && (
        <div style={{ marginTop: 8, fontSize: 14, color: '#555' }}>
          {e.equations.map((q) => (
            <div key={q.equation} style={{ fontFamily: 'monospace' }}>
              {lab(q.lhs)} := {q.equation.split(/[/#]/).pop()}
            </div>
          ))}
        </div>
      )}
      {e.initial_equations.length > 0 && (
        <div style={{ marginTop: 8, fontSize: 14, color: '#555' }}>
          {e.initial_equations.map((q) => (
            <div key={q.equation} style={{ fontFamily: 'monospace' }}>
              {lab(q.lhs)} := {q.equation.split(/[/#]/).pop()}{' '}
              <span style={S.badge('#0d9488')}>init</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

/** Short display form of a coordinate key — fragment per element,
 *  "|"-positions joined by ' · '; the empty key is the scalar cell. */
function keyLabel(key: string): string {
  if (key === '') return 'scalar'
  return key.split('|')
    .map((e) => e.split(/[/#]/).pop() || e)
    .join(' · ')
}

/** One selectable adoption source: a frozen version of a pinned data
 *  line or its live draft.  Frozen-first ordering — reproducibility
 *  is the default, the draft is the early-curation-loop exception. */
interface SourceOption {
  key: string
  graphIri: string
  label: string
  draft: boolean
}

function sourceOptions(lines: CatalogueLine[]): SourceOption[] {
  return lines.flatMap((line) => {
    // Latest-first by publication date — the same ordering the
    // staleness scan uses for "current" (unstamped versions sink).
    const vers = [...line.versions].sort((a, b) =>
      (b.published_on ?? '').localeCompare(a.published_on ?? ''))
    const opts: SourceOption[] = vers.map((v) => ({
      key: v.iri,
      graphIri: v.iri,
      label: `${line.label} — ${v.version}`,
      draft: false,
    }))
    opts.push({
      key: line.iri,
      graphIri: line.iri,
      label: `${line.label} — draft (live)`,
      draft: true,
    })
    return opts
  })
}

/** The resolve picker: adopt curated data-artefact cells into one
 *  variable's instantiation-side table — reference + snapshot
 *  (R-DATA-11).  Keys adopt VERBATIM: a coordinate key is meaningful
 *  identity when the axes agree (species rows keyed by component
 *  IRI), and the schema records no axis semantics that could verify
 *  a mapping — hence the multi-position caution instead of a false
 *  promise. */
function ResolvePicker({
  variable, lines, onResolved, onClose,
}: {
  variable: string
  lines: CatalogueLine[]
  onResolved: () => void
  onClose: () => void
}) {
  const options = useMemo(() => sourceOptions(lines), [lines])
  const [sourceKey, setSourceKey] = useState<string>(options[0]?.key ?? '')
  const [quantities, setQuantities] = useState<Quantity[] | null>(null)
  const [quantityIri, setQuantityIri] = useState<string>('')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const source = options.find((o) => o.key === sourceKey)

  // Quantity records of the chosen source, ranked: records that
  // declare feeding THIS variable first (R-DATA-21 evidential hint),
  // then alphabetically.  The default selection follows the ranking.
  useEffect(() => {
    if (!source) return
    let cancelled = false
    setQuantities(null)
    setErr(null)
    getQuantities(source.graphIri)
      .then((qs) => {
        if (cancelled) return
        const ranked = [...qs].sort((a, b) => {
          const am = a.feedsVariable.includes(variable) ? 0 : 1
          const bm = b.feedsVariable.includes(variable) ? 0 : 1
          if (am !== bm) return am - bm
          return a.label.localeCompare(b.label)
        })
        setQuantities(ranked)
        if (ranked.length) setQuantityIri((prev) =>
          ranked.some((q) => q.iri === prev) ? prev : ranked[0].iri)
      })
      .catch((e) => { if (!cancelled) setErr(String(e)) })
    return () => { cancelled = true }
  }, [source?.graphIri, variable])

  const quantity = quantities?.find((q) => q.iri === quantityIri)

  // Row selection resets to all-rows when the quantity changes —
  // partial adoption is the deliberate exception, not the default.
  useEffect(() => {
    if (quantity) setSelected(new Set(Object.keys(quantity.cells)))
    else setSelected(new Set())
  }, [quantityIri, quantities])

  const keys = quantity ? Object.keys(quantity.cells).sort() : []
  const multiPosition = keys.some((k) => k.includes('|'))

  const adopt = async () => {
    if (!source || !quantity) return
    setBusy(true)
    setErr(null)
    try {
      const resolutions = keys
        .filter((k) => selected.has(k))
        .map((k) => ({
          variable,
          key: k,               // verbatim — see the caution above
          sourceCell: quantity.cells[k].cell,
        }))
      if (!resolutions.length) {
        setErr('no rows selected')
        return
      }
      await resolveValues(source.graphIri, resolutions)
      onResolved()
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={{
      border: '1px solid #2563eb', borderRadius: 6, padding: 10,
      marginTop: 6, background: '#f8faff',
    }}>
      <div style={{ fontSize: 14, marginBottom: 6 }}>
        <b>resolve from data</b>{' '}
        <span style={{ color: '#888', fontSize: 13 }}>
          reference + snapshot — re-resolution is the update gesture
        </span>
        <button
          style={{ border: 'none', background: 'none', float: 'right',
                   color: '#666', cursor: 'pointer', fontSize: 14 }}
          onClick={onClose}
        >✕</button>
      </div>
      {!lines.length && (
        <div style={{ fontSize: 13, color: '#b45309' }}>
          this artefact pins no data lines in its usesData set — pin
          one through the catalogue before resolving (same discipline
          as provenance linking)
        </div>
      )}
      {lines.length > 0 && (
        <>
          <div style={{ display: 'flex', gap: 6, marginBottom: 6,
                        flexWrap: 'wrap', alignItems: 'center' }}>
            <select
              style={{ ...S.select, fontSize: 13 }}
              value={sourceKey}
              onChange={(e) => setSourceKey(e.target.value)}
              title='data source — frozen versions are reproducible; the live draft is the early-curation loop'
            >
              {options.map((o) => (
                <option key={o.key} value={o.key}>{o.label}</option>
              ))}
            </select>
            <select
              style={{ ...S.select, fontSize: 13 }}
              value={quantityIri}
              onChange={(e) => setQuantityIri(e.target.value)}
              disabled={!quantities?.length}
              title='quantity record — records declaring this variable in feedsVariable rank first'
            >
              {(quantities ?? []).map((q) => (
                <option key={q.iri} value={q.iri}>
                  {q.label || q.iri.split(/[/#]/).pop()}
                  {q.feedsVariable.includes(variable) ? ' ✓ feeds' : ''}
                </option>
              ))}
            </select>
            {quantities !== null && !quantities.length && (
              <span style={{ fontSize: 13, color: '#888' }}>
                no quantity records in this source
              </span>
            )}
          </div>
          {multiPosition && (
            <div style={{
              fontSize: 13, color: '#b45309', background: '#fffbeb',
              border: '1px solid #f59e0b', borderRadius: 4,
              padding: '4px 8px', marginBottom: 6,
            }}>
              caution: multi-position keys — the record schema does not
              verify axis meanings; keys adopt verbatim and positions
              must agree by curation, not by check
            </div>
          )}
          {quantity && (
            <table style={{ ...S.table, marginBottom: 6 }}>
              <tbody>
                {keys.map((k) => (
                  <tr key={k}>
                    <td style={{ ...S.td, width: 24 }}>
                      <input
                        type='checkbox'
                        checked={selected.has(k)}
                        onChange={(e) => setSelected((prev) => {
                          const next = new Set(prev)
                          if (e.target.checked) next.add(k)
                          else next.delete(k)
                          return next
                        })}
                      />
                    </td>
                    <td style={{ ...S.td, fontSize: 13, color: '#666' }}>
                      {keyLabel(k)}
                    </td>
                    <td style={{ ...S.td, textAlign: 'right',
                                 fontFamily: 'monospace', fontSize: 13 }}>
                      {quantity.cells[k].value}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {err && (
            <div style={{ color: '#dc2626', fontSize: 13,
                          marginBottom: 6, whiteSpace: 'pre-wrap' }}>
              {err}
            </div>
          )}
          <button
            style={{ ...S.btn(true), padding: '4px 12px', fontSize: 13 }}
            disabled={busy || !quantity || !selected.size}
            title='adopt the selected rows — destination keys are the source keys verbatim; existing cells at those keys are overwritten'
            onClick={adopt}
          >
            {busy ? '…' : `adopt ${selected.size} row${selected.size !== 1 ? 's' : ''}`}
          </button>
        </>
      )}
    </div>
  )
}

/** Bindings that take §20 value cells: parameter slots (ν) and state
 *  IC pins, plus anything that already carries a table. */
function editableBindings(report: InstantiationReport) {
  return report.entity_types.flatMap((e) =>
    e.variables
      .filter((v) =>
        v.binding === 'parameter' || v.role === 'state'
        || Object.keys(v.values ?? {}).length > 0)
      .map((v) => ({ entityType: e.entity_type, v })),
  )
}

/** Seed the cell-editor drafts from a freshly loaded report. */
function seedCells(report: InstantiationReport) {
  const out: Record<string, Record<string, string>> = {}
  for (const e of report.entity_types)
    for (const v of e.variables)
      for (const [k, val] of Object.entries(v.values ?? {}))
        (out[v.var] ??= {})[k] = String(val)
  return out
}

/** Display form of a resolved-version stamp — frozen stamps are
 *  short tags; a draft-resolved cell carries the source graph IRI
 *  (R-DATA-11: draft drift is authoring, never staleness). */
function stampLabel(stamp: string | null | undefined): string {
  if (!stamp) return ''
  return stamp.includes('://') ? 'draft' : stamp
}

/** Evidence badges for one proposal — the transparent vector, never
 *  a score: species exact/unverified/na, dimension compatible/
 *  unverified (mismatches never survive the structural filter), the
 *  curator's feedsVariable hint, frozen-version preference. */
function EvidenceBadges({ p }: { p: CandidateProposal }) {
  return (
    <span style={{ display: 'inline-flex', gap: 3, marginLeft: 6 }}>
      <span
        style={S.badge(
          p.species === 'exact' ? '#059669'
          : p.species === 'unverified' ? '#f59e0b' : '#94a3b8')}
        title={p.species === 'exact'
          ? 'species identity exact — R-DATA-9 subjectKey join'
          : p.species === 'unverified'
            ? 'species applicability unverified — the variable may be species-free content; review'
            : 'no species context applies to this cell'}
      >
        {p.species === 'exact' ? 'species ✓'
          : p.species === 'unverified' ? 'species ?' : 'species —'}
      </span>
      <span
        style={S.badge(
          p.dimension === 'compatible' ? '#059669' : '#94a3b8')}
        title={p.dimension === 'compatible'
          ? 'unit vectors declared and agreeing'
          : 'dimension unverified — undeclared on one side is unverifiable, never dimensionless'}
      >
        {p.dimension === 'compatible' ? 'dim ✓' : 'dim ?'}
      </span>
      {p.hint && (
        <span style={S.badge('#2563eb')}
              title="the record declares this variable in feedsVariable — the curator's hint">
          ✓ feeds
        </span>
      )}
      <span
        style={S.badge(p.frozen ? '#0d9488' : '#94a3b8')}
        title={p.frozen
          ? `frozen version ${p.version} — reproducible snapshot`
          : 'live draft — the early-curation loop; drift is authoring'}
      >
        {p.frozen ? p.version : 'draft'}
      </span>
    </span>
  )
}

/** The fill-assistance card: coverage overview across every editable
 *  variable, the explicit fill-obvious gesture with its audit trail,
 *  and the review panel — every cell's surviving proposals with
 *  transparent evidence, adoptable row by row through the same
 *  resolve channel.  Matching never writes; every write here is a
 *  deliberate click. */
function FillCard({
  report, lab, onSaved,
}: {
  report: InstantiationReport
  lab: (i: string | null | undefined) => string
  onSaved: () => void
}) {
  const [cands, setCands] = useState<CandidateVariable[] | null>(null)
  const [candsErr, setCandsErr] = useState<string | null>(null)
  const [audit, setAudit] = useState<AutofillOut | null>(null)
  const [busy, setBusy] = useState(false)
  const [adopting, setAdopting] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [showReview, setShowReview] = useState(false)

  // Candidates derive from the same assembly as the report — reload
  // together so adoptions, saves and data-curation all refresh the
  // evidence the user acts on.
  useEffect(() => {
    let cancelled = false
    getCandidates()
      .then((c) => { if (!cancelled) { setCands(c); setCandsErr(null) } })
      .catch((e) => {
        if (!cancelled) { setCands(null); setCandsErr(String(e)) }
      })
    return () => { cancelled = true }
  }, [report])

  const subs = subsetsOf(report)
  const byVar = useMemo(
    () => new Map((cands ?? []).map((c) => [c.variable, c])), [cands])

  /** Per-variable coverage + match tiers.  A filled cell is curation
   *  (or fill-pattern coverage) — assistance never revises it.  Of
   *  the holes: ``obvious`` is what the gesture would fill, ``review``
   *  has surviving proposals short of obviousness, ``none`` has no
   *  candidate at all — the honest gap list. */
  const rows = useMemo(() => editableBindings(report).map(({ entityType, v }) => {
    const keys = coordKeys(v.indices)
    const tbl = Object.fromEntries(
      Object.entries(v.values ?? {}).map(([k, x]) => [k, String(x)]))
    const filled = keys.filter(
      (k) => (tbl[k] ?? '').trim() !== ''
        || resolveFill(tbl, k, subs) !== null).length
    const cv = byVar.get(v.var)
    let obvious = 0
    let review = 0
    let none = 0
    for (const cell of cv?.cells ?? []) {
      const isFilled = (tbl[cell.key] ?? '').trim() !== ''
        || resolveFill(tbl, cell.key, subs) !== null
      if (isFilled) continue
      if (cell.proposals.some((p) => p.obvious)) obvious++
      else if (cell.proposals.length) review++
      else none++
    }
    return { entityType, v, total: keys.length, filled, obvious, review, none }
  }), [report, byVar, subs])

  const totals = rows.reduce(
    (acc, r) => ({
      total: acc.total + r.total, filled: acc.filled + r.filled,
      obvious: acc.obvious + r.obvious, review: acc.review + r.review,
      none: acc.none + r.none,
    }),
    { total: 0, filled: 0, obvious: 0, review: 0, none: 0 })

  const fillObvious = async () => {
    setBusy(true)
    setErr(null)
    try {
      const out = await autofillValues()
      setAudit(out)
      onSaved()
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  /** Row-level adoption — the same resolve channel as the picker,
   *  one (variable, key) at a time, exactly as proposed: no key
   *  transformation, no reinterpretation. */
  const adopt = async (variable: string, key: string, p: CandidateProposal) => {
    const id = `${variable}|${key}|${p.record}`
    setAdopting(id)
    setErr(null)
    try {
      await resolveValues(p.sourceGraph, [
        { variable, key, sourceCell: p.sourceCell }])
      onSaved()
    } catch (e) {
      setErr(String(e))
    } finally {
      setAdopting(null)
    }
  }

  const reviewVars = (cands ?? [])
    .map((cv) => ({
      cv,
      cells: cv.cells.filter((c) => c.proposals.length > 0),
    }))
    .filter(({ cells }) => cells.length > 0)

  return (
    <div style={S.card}>
      <h3 style={S.h3}>
        Fill assistance{' '}
        <span style={{ float: 'right', display: 'flex', gap: 6 }}>
          <button
            style={{ ...S.btn(false), padding: '2px 10px', fontSize: 13 }}
            onClick={() => setShowReview((s) => !s)}
          >
            {showReview ? 'hide review' : 'review…'}
          </button>
          <button
            style={{ ...S.btn(true), padding: '2px 10px', fontSize: 13 }}
            disabled={busy || totals.obvious === 0}
            title="adopt every empty cell's unique obvious candidate — reference + snapshot, exactly like manual resolution; filled cells are never overwritten"
            onClick={fillObvious}
          >
            {busy ? '…' : `fill ${totals.obvious} obvious`}
          </button>
        </span>
      </h3>
      <div style={{ fontSize: 13, color: '#888', marginBottom: 8 }}>
        coverage overview and data-backed fill proposals — evidence
        transparent, adoption always explicit
      </div>
      {err && (
        <div style={{ color: '#dc2626', fontSize: 13, marginBottom: 8,
                      whiteSpace: 'pre-wrap' }}>
          {err}
        </div>
      )}
      {candsErr && (
        <div style={{ fontSize: 13, color: '#b45309', marginBottom: 8 }}>
          candidates unavailable: {candsErr}
        </div>
      )}
      {audit && (
        <div style={{
          fontSize: 13, border: '1px solid #0d9488', borderRadius: 4,
          background: '#f0fdfa', padding: '4px 8px', marginBottom: 8,
        }}>
          fill-obvious adopted <b>{audit.adopted.length}</b> cell
          {audit.adopted.length !== 1 ? 's' : ''}
          {audit.skippedFilled > 0 &&
            ` · ${audit.skippedFilled} already filled — left untouched`}
          {audit.failures.length > 0 && (
            <div style={{ color: '#dc2626', whiteSpace: 'pre-wrap' }}>
              {audit.failures.join('\n')}
            </div>
          )}
          <button
            style={{ border: 'none', background: 'none', float: 'right',
                     color: '#666', cursor: 'pointer' }}
            onClick={() => setAudit(null)}
          >✕</button>
        </div>
      )}
      <table style={{ ...S.table, marginBottom: showReview ? 8 : 0 }}>
        <thead>
          <tr>
            <th style={S.th}>variable</th>
            <th style={{ ...S.th, textAlign: 'right' }}>covered</th>
            <th style={{ ...S.th, textAlign: 'right' }}>obvious</th>
            <th style={{ ...S.th, textAlign: 'right' }}>review</th>
            <th style={{ ...S.th, textAlign: 'right' }}>no candidate</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ entityType, v, total, filled, obvious, review, none }) => (
            <tr key={v.instance}>
              <td style={S.td}>
                <b>{lab(v.var)}</b>{' '}
                <span style={{ color: '#888', fontSize: 12 }}>
                  {lab(entityType)}
                </span>
              </td>
              <td style={{ ...S.td, textAlign: 'right' }}>
                <span style={S.badge(
                  filled === total && total > 0 ? '#059669'
                  : filled > 0 ? '#f59e0b' : '#94a3b8')}>
                  {filled}/{total}
                </span>
              </td>
              <td style={{ ...S.td, textAlign: 'right',
                           color: obvious ? '#059669' : '#bbb',
                           fontFamily: 'monospace', fontSize: 13 }}>
                {obvious || '—'}
              </td>
              <td style={{ ...S.td, textAlign: 'right',
                           color: review ? '#b45309' : '#bbb',
                           fontFamily: 'monospace', fontSize: 13 }}>
                {review || '—'}
              </td>
              <td style={{ ...S.td, textAlign: 'right',
                           color: none ? '#64748b' : '#bbb',
                           fontFamily: 'monospace', fontSize: 13 }}>
                {none || '—'}
              </td>
            </tr>
          ))}
          {rows.length > 1 && (
            <tr style={{ fontWeight: 600 }}>
              <td style={S.td}>total</td>
              <td style={{ ...S.td, textAlign: 'right' }}>
                {totals.filled}/{totals.total}
              </td>
              <td style={{ ...S.td, textAlign: 'right' }}>{totals.obvious}</td>
              <td style={{ ...S.td, textAlign: 'right' }}>{totals.review}</td>
              <td style={{ ...S.td, textAlign: 'right' }}>{totals.none}</td>
            </tr>
          )}
        </tbody>
      </table>
      {showReview && (
        <div style={{ borderTop: '1px solid #eee', paddingTop: 6 }}>
          {reviewVars.length === 0 && (
            <div style={{ fontSize: 13, color: '#888' }}>
              no proposals — pin data artefacts in usesData and curate
              scalar quantity records to make cells fillable
            </div>
          )}
          {reviewVars.map(({ cv, cells }) => (
            <div key={cv.variable} style={{ marginBottom: 8 }}>
              <div style={{ fontSize: 14, marginBottom: 2 }}>
                <b>{lab(cv.variable)}</b>
              </div>
              {cells.map((cell) => (
                <div key={cell.key || '∅'} style={{ marginLeft: 10,
                                                    marginBottom: 4 }}>
                  <div style={{ fontSize: 13, color: '#666' }}>
                    {keyLabel(cell.key)}
                    {cell.proposals.some((p) => p.obvious) && (
                      <span style={{ ...S.badge('#059669'), marginLeft: 6 }}>
                        obvious
                      </span>
                    )}
                  </div>
                  {cell.proposals.map((p) => {
                    const id = `${cv.variable}|${cell.key}|${p.record}`
                    return (
                      <div key={p.record}
                           style={{ display: 'flex', alignItems: 'center',
                                    gap: 6, marginLeft: 12, fontSize: 13,
                                    padding: '1px 0',
                                    opacity: p.obvious ? 1 : 0.92 }}>
                        <span style={{ fontFamily: 'monospace' }}>
                          {p.value ?? '—'}
                        </span>
                        <span style={{ color: '#555' }}>{p.label}</span>
                        <EvidenceBadges p={p} />
                        <button
                          style={{ ...S.btn(false), padding: '0 8px',
                                   fontSize: 12, marginLeft: 'auto' }}
                          disabled={adopting !== null}
                          title={`adopt into ${lab(cv.variable)} at ${keyLabel(cell.key)} — reference + snapshot (R-DATA-11)`}
                          onClick={() => adopt(cv.variable, cell.key, p)}
                        >
                          {adopting === id ? '…' : 'adopt'}
                        </button>
                      </div>
                    )
                  })}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function ValuesCard({
  report, lab, onSaved,
}: {
  report: InstantiationReport
  lab: (i: string | null | undefined) => string
  onSaved: () => void
}) {
  const [edits, setEdits] = useState<Record<string, Record<string, string>>>(
    () => seedCells(report))
  const [saving, setSaving] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [meta, setMeta] = useState<
    Record<string, Record<string, ValueCellMeta>>>({})
  const [staleRows, setStaleRows] = useState<StaleValue[]>([])
  const [catalogue, setCatalogue] = useState<CatalogueLine[] | null>(null)
  const [pickerFor, setPickerFor] = useState<string | null>(null)
  const [resolving, setResolving] = useState(false)

  // Report reloads surface freshly stored cells; keep in-flight edits
  // on other variables untouched.
  useEffect(() => {
    setEdits((prev) => {
      const seeded = seedCells(report)
      const merged = { ...seeded }
      for (const [varIri, tbl] of Object.entries(prev))
        merged[varIri] = { ...seeded[varIri], ...tbl }
      return merged
    })
  }, [report])

  // R-DATA-11 surface: per-key reference metadata and the staleness
  // scan, refetched with every report reload (saves, adoptions and
  // re-resolutions all funnel through onSaved → report reload).
  useEffect(() => {
    let cancelled = false
    const vars = Array.from(new Set(
      editableBindings(report).map(({ v }) => v.var)))
    Promise.all(vars.map((v) =>
      getValues(v)
        .then((out) => [v, out.cells ?? {}] as const)
        .catch(() => null),
    )).then((entries) => {
      if (cancelled) return
      const m: Record<string, Record<string, ValueCellMeta>> = {}
      for (const e of entries) if (e) m[e[0]] = e[1]
      setMeta(m)
    })
    getStaleValues()
      .then((r) => { if (!cancelled) setStaleRows(r) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [report])

  const staleByCell = useMemo(
    () => new Map(staleRows.map((r) => [r.cell, r])), [staleRows])

  const loadLines = async (): Promise<CatalogueLine[]> => {
    if (catalogue) return catalogue
    const lines = await loadCatalogue()
    setCatalogue(lines)
    return lines
  }

  /** The pinned data lines of THIS artefact — the picker's source
   *  set.  Pins name line IRIs (the draft); a version-graph pin also
   *  admits its line. */
  const dataLines = (lines: CatalogueLine[]): CatalogueLine[] => {
    const me = lines.find((l) => l.iri === GRAPH_IRI)
    const pins = new Set(me?.usesData ?? [])
    return lines.filter((l) => l.type === 'data'
      && (pins.has(l.iri) || l.versions.some((v) => pins.has(v.iri))))
  }

  /** The explicit update gesture: re-resolve each stale cell against
   *  the CURRENT frozen version of its source line — one atomic
   *  batch per source.  Never silently repaired: this button is the
   *  only channel. */
  const reresolve = async (rows: StaleValue[]) => {
    setResolving(true)
    setErr(null)
    try {
      const lines = await loadLines()
      const byGraph = new Map<string, StaleValue[]>()
      for (const row of rows) {
        const lineIri = row.reference.split('#')[0]
        const line = lines.find((l) => l.iri === lineIri)
        const ver = line?.versions.find((v) => v.version === row.current)
        if (!ver) {
          throw new Error(
            `cannot re-resolve: version '${row.current}' of `
            + `${line?.label ?? lineIri} is not in the catalogue`)
        }
        byGraph.set(ver.iri, [...(byGraph.get(ver.iri) ?? []), row])
      }
      for (const [sourceGraph, group] of byGraph) {
        await resolveValues(sourceGraph, group.map((r) => ({
          variable: r.variable, key: r.key, sourceCell: r.reference,
        })))
      }
      onSaved()
    } catch (e) {
      setErr(String(e))
    } finally {
      setResolving(false)
    }
  }

  const rows = editableBindings(report)
  const subs = subsetsOf(report)

  const save = async (v: VarBinding) => {
    setSaving(v.var)
    setErr(null)
    try {
      // concrete cells AND fill patterns travel in the same map —
      // PUT is replace-semantics, so every non-empty entry goes.
      const values: Record<string, number> = {}
      for (const [key, raw0] of Object.entries(edits[v.var] ?? {})) {
        const raw = raw0.trim()
        if (raw === '') continue
        const num = Number(raw)
        if (Number.isNaN(num)) {
          setErr(`not a number: '${raw}' (key ${key || 'scalar'})`)
          setSaving(null)
          return
        }
        values[key] = num
      }
      const res = await putValues(v.var, values)
      // skeleton of concrete coords + whatever the store kept
      // (cells and fills come back verbatim).
      setEdits((prev) => ({
        ...prev,
        [v.var]: {
          ...Object.fromEntries(
            coordKeys(v.indices).map((k) => [k, ''])),
          ...Object.fromEntries(Object.entries(res.values)
            .map(([k, val]) => [k, String(val)])),
        },
      }))
      // provenance after the rewrite — unchanged values keep their
      // resolution stamps, edited cells deliberately drop them.
      if (res.cells) setMeta((prev) => ({ ...prev, [v.var]: res.cells ?? {} }))
      onSaved()
    } catch (e) {
      setErr(String(e))
    } finally {
      setSaving(null)
    }
  }

  return (
    <div style={S.card}>
      <h3 style={S.h3}>Values</h3>
      <div style={{ fontSize: 13, color: '#888', marginBottom: 8 }}>
        value cells — ν parameter tables and IC pins, keyed by
        index-element coordinates
      </div>
      {err && (
        <div style={{ color: '#dc2626', fontSize: 14, marginBottom: 8 }}>
          {err}
        </div>
      )}
      {rows.length === 0 && (
        <div style={{ fontSize: 14, color: '#888' }}>
          no parameter or state bindings to value
        </div>
      )}
      {rows.map(({ entityType, v }) => {
        const keys = coordKeys(v.indices)
        const coordSet = new Set(keys)
        const tbl = edits[v.var] ?? {}
        // stored/drafted keys that aren't concrete coordinates are
        // fill patterns — '*'/sub-index selectors (docs/value-fill.md).
        const fillKeys = Object.keys(tbl).filter(
          (k) => !coordSet.has(k) && k !== '' && tbl[k].trim() !== '')
        const stored = Object.keys(v.values ?? {}).length
        // fill problems mention this var? — flag the row, detail lives
        // in the global Problems card.
        const varProblems = report.problems.filter(
          (p) => p.var === v.var
            && (p.kind === 'bad-fill' || p.kind === 'fill-conflict'))
        // coverage: cells with a concrete entry or a matching fill —
        // provable now that fills exist (docs/value-fill.md).
        const covered = keys.filter(
          (k) => (tbl[k] ?? '').trim() !== ''
            || resolveFill(tbl, k, subs) !== null).length
        const editInput = (k: string) => (
          <input
            style={{
              width: 110, padding: '2px 6px', fontSize: 14,
              border: '1px solid #ccc', borderRadius: 4,
              textAlign: 'right', fontFamily: 'monospace',
            }}
            value={tbl[k] ?? ''}
            placeholder='—'
            onChange={(e) => setEdits((prev) => ({
              ...prev,
              [v.var]: { ...prev[v.var], [k]: e.target.value },
            }))}
          />
        )
        // staleness surface for this variable — the report's
        // stale-value-reference problem rows mirror these.
        const varStale = staleRows.filter((r) => r.variable === v.var)
        return (
          <div key={v.instance} style={{ marginBottom: 10 }}>
            <div style={{ fontSize: 14, marginBottom: 4 }}>
              <b>{lab(v.var)}</b>{' '}
              <span style={{ color: '#888', fontSize: 13 }}>
                {lab(entityType)}{v.role === 'state' ? ' · IC pin' : ''}
                {stored ? ` · ${stored} entr${stored > 1 ? 'ies' : 'y'}` : ''}
                {' '}
                <span style={S.badge(
                  covered === keys.length ? '#059669'
                  : covered > 0 ? '#f59e0b' : '#94a3b8')}>
                  {covered}/{keys.length}
                </span>
                {varProblems.map((p, i) => (
                  <span key={i}
                        title={p.message}
                        style={{ ...S.badge('#dc2626'), marginLeft: 4 }}>
                    {p.kind}
                  </span>
                ))}
              </span>
              <span style={{ float: 'right', display: 'flex', gap: 4 }}>
                <button
                  style={{ ...S.btn(false), padding: '2px 10px', fontSize: 13 }}
                  disabled={saving === v.var}
                  onClick={() => save(v)}
                >
                  {saving === v.var ? '…' : 'save cells'}
                </button>
                {varStale.length > 0 && (
                  <button
                    style={{ ...S.btn(false), padding: '2px 10px',
                             fontSize: 13, borderColor: '#dc2626',
                             color: '#dc2626' }}
                    disabled={resolving}
                    title={`re-resolve ${varStale.length} stale cell${varStale.length > 1 ? 's' : ''} against the current frozen version — the explicit update gesture (R-DATA-11)`}
                    onClick={() => reresolve(varStale)}
                  >
                    {resolving ? '…' : `re-resolve ${varStale.length}`}
                  </button>
                )}
                <button
                  style={{ ...S.btn(false), padding: '2px 10px', fontSize: 13 }}
                  title='adopt curated values from a pinned data artefact — reference + snapshot'
                  onClick={async () => {
                    if (pickerFor === v.var) { setPickerFor(null); return }
                    try { await loadLines() } catch (e) {
                      setErr(String(e))
                      return
                    }
                    setPickerFor(v.var)
                  }}
                >
                  resolve…
                </button>
              </span>
            </div>
            <table style={S.table}>
              <tbody>
                {fillKeys.map((k) => (
                  <tr key={k}>
                    <td style={{ ...S.td, fontSize: 13, color: '#7c3aed' }}>
                      {k.split('|').map((s) => s === '*' ? '*' : lab(s))
                        .join(' · ')}
                      <span style={{ ...S.badge('#7c3aed'),
                                     marginLeft: 6 }}>fill</span>
                    </td>
                    <td style={{ ...S.td, textAlign: 'right' }}>
                      {editInput(k)}{' '}
                      <button
                        title='remove fill'
                        style={{ border: 'none', background: 'none',
                                 color: '#dc2626', cursor: 'pointer',
                                 fontSize: 14 }}
                        onClick={() => setEdits((prev) => ({
                          ...prev,
                          [v.var]: { ...prev[v.var], [k]: '' },
                        }))}
                      >✕</button>
                    </td>
                  </tr>
                ))}
                {keys.map((k) => {
                  const filled = (tbl[k] ?? '').trim() === ''
                    ? resolveFill(tbl, k, subs) : null
                  // R-DATA-11 provenance: a resolved cell shows its
                  // version stamp; the staleness scan flips it red
                  // when curation moved on.  Absent reference = direct
                  // local curation — no badge.
                  const m = meta[v.var]?.[k]
                  const stale = m?.cell ? staleByCell.get(m.cell) : undefined
                  return (
                    <tr key={k}>
                      <td style={{ ...S.td, fontSize: 13, color: '#666' }}>
                        {k ? k.split('|').map(lab).join(' · ') : 'scalar'}
                        {filled && (
                          <span style={{ fontSize: 12, color: '#7c3aed',
                                         marginLeft: 6 }}>
                            ← {filled.val} via{' '}
                            {filled.pat.split('|')
                              .map((s) => s === '*' ? '*' : lab(s))
                              .join('·')}
                          </span>
                        )}
                      </td>
                      <td style={{ ...S.td, textAlign: 'right' }}>
                        {editInput(k)}
                        {m?.reference && (
                          <span
                            title={`resolved from ${m.reference}\nversion ${m.resolvedVersion}${stale ? `\ncurrent is ${stale.current} — re-resolve to update` : ''}`}
                            style={{ ...S.badge(stale ? '#dc2626' : '#0d9488'),
                                     marginLeft: 4, cursor: 'default' }}
                          >
                            {stale
                              ? `stale ${stampLabel(m.resolvedVersion)}→${stampLabel(stale.current)}`
                              : `⇄ ${stampLabel(m.resolvedVersion)}`}
                          </span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <FillAdder onAdd={(k, val) => setEdits((prev) => ({
              ...prev,
              [v.var]: { ...prev[v.var], [k]: val },
            }))} />
            {pickerFor === v.var && (
              <ResolvePicker
                variable={v.var}
                lines={catalogue ? dataLines(catalogue) : []}
                onResolved={() => {
                  setPickerFor(null)
                  onSaved()
                }}
                onClose={() => setPickerFor(null)}
              />
            )}
          </div>
        )
      })}
    </div>
  )
}

/** New fill pattern: raw ``|``-joined key ('*' or sub-index segments)
 *  + value — lands in the same edits map the cells live in. */
function FillAdder({ onAdd }: { onAdd: (key: string, val: string) => void }) {
  const [key, setKey] = useState('')
  const [val, setVal] = useState('')
  const add = () => {
    if (!key.trim() || !val.trim()) return
    onAdd(key.trim(), val.trim())
    setKey('')
    setVal('')
  }
  return (
    <div style={{ marginTop: 4, display: 'flex', gap: 6,
                  alignItems: 'center' }}>
      <input
        style={{ width: 150, padding: '2px 6px', fontSize: 13,
                 border: '1px dashed #aaa', borderRadius: 4,
                 fontFamily: 'monospace' }}
        value={key}
        placeholder='fill key: *|B or sub-idx'
        title='optional pattern — which cells this fill covers (* = all)'
        onChange={(e) => setKey(e.target.value)}
      />
      <input
        style={{ width: 80, padding: '2px 6px', fontSize: 13,
                 border: '1px dashed #aaa', borderRadius: 4,
                 textAlign: 'right', fontFamily: 'monospace' }}
        value={val}
        placeholder='value for key'
        title='disabled until a fill key is set — single values go in the cell input above'
        disabled={!key.trim()}
        onChange={(e) => setVal(e.target.value)}
      />
      <button
        style={{ border: 'none', background: 'none', color: '#2563eb',
                 cursor: 'pointer', fontSize: 14, fontWeight: 600 }}
        onClick={add}
      >+ fill</button>
    </div>
  )
}

/** The emitted identifier for a binding — mirrors ``plan.emit_name``:
 *  the sanitised instance base, suffixed with the entity-type fragment
 *  when several types share the variable's base id. */
function emitName(v: VarBinding, counts: Map<string, number>): string {
  const i = v.instance.indexOf('@')
  const base = i < 0 ? v.instance : v.instance.slice(0, i)
  const frag = i < 0 ? '' : v.instance.slice(i + 1)
  const n = base.replace(/\W/g, '_')
  return (counts.get(base) ?? 0) > 1
    ? `${n}_${frag.replace(/\W/g, '_').replace(/^etype_/, '')}`
    : n
}

/** The par keys the t=0 solve reads, derived client-side — parameter
 *  slots without cells or literal values, plus ``ic0_<name>`` for
 *  states whose IC is covered by neither an ``initialise`` equation
 *  nor cells.  Keys are the emitted names (``par["V_5"]``), not the
 *  display labels; the server echoes its own list in ``par_needed``. */
function deriveParKeys(report: InstantiationReport) {
  const all = report.entity_types.flatMap((e) => e.variables)
  const counts = new Map<string, number>()
  for (const v of all) {
    const base = v.instance.split('@')[0]
    counts.set(base, (counts.get(base) ?? 0) + 1)
  }
  const subs = subsetsOf(report)
  /** Server semantics (plan._filled_table): a table covers the var
   *  only when *every* bound coordinate resolves to a non-empty
   *  value — exact key or fill.  Partial tables fall back to par. */
  const cellCovered = (v: VarBinding): boolean => {
    const raw = v.values ?? {}
    if (!Object.keys(raw).length) return false
    const tbl = Object.fromEntries(
      Object.entries(raw).map(([k, x]) => [k, x == null ? '' : String(x)]))
    return coordKeys(v.indices).every(
      (k) => (tbl[k] ?? '').trim() !== ''
        || resolveFill(tbl, k, subs) !== null)
  }
  const keys: string[] = []
  for (const e of report.entity_types) {
    const initLhs = new Set(e.initial_equations.map((q) => q.lhs))
    for (const v of e.variables) {
      const name = emitName(v, counts)
      const covered = cellCovered(v)
      if ((v.binding === 'parameter' || v.binding === 'input'
          || (v.binding === 'constant' && v.value == null))
          && !covered)
        keys.push(name)
      if (v.role === 'state' && !initLhs.has(v.var) && !covered)
        keys.push(`ic0_${name}`)
    }
  }
  return keys
}

function SolveCard({
  report, lab,
}: {
  report: InstantiationReport
  lab: (i: string | null | undefined) => string
}) {
  const [parText, setParText] = useState<Record<string, string>>({})
  const [steady, setSteady] = useState(false)
  const [out, setOut] = useState<InitialOut | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const keys = Array.from(new Set([
    ...deriveParKeys(report),
    ...(out?.par_needed ?? []),
  ]))

  const solve = async () => {
    setBusy(true)
    setErr(null)
    try {
      const par: Record<string, number | number[]> = {}
      const missing: string[] = []
      for (const k of keys) {
        const p = parsePar(parText[k] ?? '')
        if (p === undefined) { missing.push(k); continue }
        par[k] = p
      }
      if (missing.length) {
        setErr(`no value for par: ${missing.join(', ')}`)
        return
      }
      setOut(await solveInitial(par, steady))
    } catch (e) {
      setErr(String(e))
      setOut(null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={S.card}>
      <h3 style={S.h3}>
        t = 0 solve{' '}
        <label style={{ fontSize: 13, fontWeight: 400, color: '#666' }}>
          <input
            type='checkbox'
            checked={steady}
            onChange={(e) => setSteady(e.target.checked)}
          />{' '}
          steady state
        </label>
        <button
          style={{ ...S.btn(true), float: 'right', padding: '4px 12px', fontSize: 14 }}
          disabled={busy}
          onClick={solve}
        >
          {busy ? '…' : 'solve'}
        </button>
      </h3>

      {report.ic_needs.length > 0 && (
        <table style={{ ...S.table, marginBottom: 8 }}>
          <thead>
            <tr>
              <th style={S.th}>need</th>
              <th style={S.th}>kind</th>
              <th style={S.th}>status</th>
            </tr>
          </thead>
          <tbody>
            {report.ic_needs.map((n, i) => (
              <tr key={i}>
                <td style={S.td}>{lab(n.var)}</td>
                <td style={S.td}>{n.kind}</td>
                <td style={S.td}>
                  <span style={S.badge(
                    n.status === 'supplied' ? '#059669' : '#dc2626')}>
                    {n.status}
                  </span>
                  {n.supplied_by && (
                    <span style={{ fontSize: 13, color: '#888' }}>
                      {' '}{n.supplied_by}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {keys.length > 0 && (
        <table style={{ ...S.table, marginBottom: 8 }}>
          <tbody>
            {keys.map((k) => (
              <tr key={k}>
                <td style={{ ...S.td, fontFamily: 'monospace', fontSize: 13 }}>
                  {k}
                </td>
                <td style={{ ...S.td, textAlign: 'right' }}>
                  <input
                    style={{
                      width: 140, padding: '2px 6px', fontSize: 14,
                      border: '1px solid #ccc', borderRadius: 4,
                      textAlign: 'right', fontFamily: 'monospace',
                    }}
                    value={parText[k] ?? ''}
                    placeholder='scalar or list'
                    onChange={(e) => setParText((prev) => ({
                      ...prev, [k]: e.target.value,
                    }))}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {err && (
        <pre style={{ ...S.pre, background: '#7f1d1d', maxHeight: 160 }}>
          {err}
        </pre>
      )}
      {out && !out.ok && (
        <pre style={{ ...S.pre, background: '#7f1d1d', maxHeight: 160 }}>
          {out.error}
        </pre>
      )}
      {out?.ok && (
        <div style={{ fontSize: 14 }}>
          {out.states.map((s) => (
            <div key={s.name} style={{ padding: '2px 0' }}>
              <b>{lab(s.var)}</b>{' '}
              <span style={{ fontFamily: 'monospace', color: '#333' }}>
                = [{s.values.map((x) => +x.toPrecision(6)).join(', ')}]
              </span>
            </div>
          ))}
          <div style={{ color: '#888', fontSize: 13, marginTop: 4 }}>
            y0 = [{out.y0.map((x) => +x.toPrecision(6)).join(', ')}]
            {out.steady_state ? ' · steady state' : ''}
          </div>
        </div>
      )}
    </div>
  )
}

export default function App() {
  const { dirty } = useStoreDirty()
  const [report, setReport] = useState<InstantiationReport | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [target, setTarget] = useState<Target>('julia')
  const [code, setCode] = useState<CodeOut | null>(null)
  const [exported, setExported] = useState<ExportOut | null>(null)
  const [busy, setBusy] = useState(false)
  const lab = useLabel(report)

  useEffect(() => {
    loadReport().then(setReport).catch((e) => setErr(String(e)))
  }, [])

  const generate = useCallback(async () => {
    setBusy(true)
    try {
      setCode(await generateCode(target))
    } catch (e) {
      setCode({ ok: false, target, source: '', error: String(e), problems: [] })
    } finally {
      setBusy(false)
    }
  }, [target])

  const exportDir = useCallback(async () => {
    setBusy(true)
    try {
      setExported(await exportToDir(undefined, target))
    } catch (e) {
      setExported({ ok: false, target, dir: '', files: [],
                    error: String(e), problems: [] })
    } finally {
      setBusy(false)
    }
  }, [target])

  const copy = useCallback(() => {
    if (code?.source) navigator.clipboard.writeText(code.source)
  }, [code])

  const download = useCallback(() => {
    if (!code?.source) return
    const ext = { python: 'py', julia: 'jl', matlab: 'm', data: 'json' }[code.target] || 'txt'
    const a = document.createElement('a')
    a.href = URL.createObjectURL(
      new Blob([code.source], { type: 'text/plain' }))
    a.download = code.target === 'data'
      ? 'model_data.json' : `derivative.${ext}`
    a.click()
    URL.revokeObjectURL(a.href)
  }, [code])

  return (
    <div style={S.app}>
      <header style={S.header}>
        <span style={S.title}>Instantiation</span>
        <span style={S.meta}>
          {GRAPH_IRI || 'default model'}
          {VARS_IRI ? ` · vars ${VARS_IRI}` : ''}
        </span>
        {dirty && <span style={S.badge('#f59e0b')}>● unsaved</span>}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 8 }}>
          <select
            style={S.select}
            value={target}
            onChange={(e) => setTarget(e.target.value as Target)}
          >
            {TARGETS.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <button style={S.btn(true)} onClick={generate} disabled={busy}>
            {busy ? '…' : 'Generate code'}
          </button>
          <button
            style={S.btn(false)}
            onClick={() => { window.location.href = bundleUrl(undefined, target) }}
            title="zip for the selected target — matlab is ready-to-run (<name>.m + model_data.json + run.m + @MultiDimVar); others carry source + model_data.json"
          >
            {target} bundle
          </button>
          <button
            style={S.btn(false)}
            onClick={exportDir}
            disabled={busy}
            title="write the same file set into <data>/generated/<name>/ — the Docker-volume delivery channel"
          >
            export to project dir
          </button>
          <button
            style={S.btn(false)}
            onClick={() => saveStore()}
            disabled={!dirty}
            title={dirty ? 'Persist the store to data/*.trig' : 'No unsaved changes'}
          >
            Save
          </button>
        </div>
      </header>

      <div style={S.main}>
        <div>
          {err && (
            <div style={{ ...S.card, borderColor: '#dc2626' }}>
              <h3 style={{ ...S.h3, color: '#dc2626' }}>Report failed</h3>
              <pre style={{ fontSize: 13, whiteSpace: 'pre-wrap' }}>{err}</pre>
            </div>
          )}
          {exported && (
            <div style={{
              ...S.card,
              borderColor: exported.ok ? '#16a34a' : '#dc2626',
            }}>
              <h3 style={{
                ...S.h3,
                color: exported.ok ? '#16a34a' : '#dc2626',
              }}>
                {exported.ok
                  ? `Exported ${exported.files.length} files`
                  : 'Export failed'}
              </h3>
              <pre style={{ fontSize: 13, whiteSpace: 'pre-wrap' }}>
                {exported.ok
                  ? `${exported.dir}\n${exported.files.join('\n')}`
                  : exported.error}
              </pre>
            </div>
          )}
          {report && <Problems report={report} />}
          {report?.entity_types.map((e) => (
            <EntityCard key={e.entity_type} e={e} lab={lab} />
          ))}
        </div>

        <div>
          {report && (
            <SolveCard report={report} lab={lab} />
          )}
          {report && (
            <FillCard
              report={report}
              lab={lab}
              onSaved={() => {
                loadReport().then(setReport).catch(() => {})
              }}
            />
          )}
          {report && (
            <ValuesCard
              report={report}
              lab={lab}
              onSaved={() => {
                loadReport().then(setReport).catch(() => {})
              }}
            />
          )}
          {report && report.ports.length > 0 && (
            <div style={S.card}>
              <h3 style={S.h3}>Ports</h3>
              <table style={S.table}>
                <thead>
                  <tr>
                    <th style={S.th}>port</th>
                    <th style={S.th}>status</th>
                    <th style={S.th}>peer</th>
                  </tr>
                </thead>
                <tbody>
                  {report.ports.map((p, i) => (
                    <tr key={i}>
                      <td style={S.td}>{lab(p.var)} @ {lab(p.node)}</td>
                      <td style={S.td}>
                        <span style={S.badge(
                          p.status === 'bound' ? '#059669' : '#dc2626')}>
                          {p.status}
                        </span>
                      </td>
                      <td style={S.td}>{lab(p.peer_var)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {report && report.schedule.levels.length > 0 && (
            <div style={S.card}>
              <h3 style={S.h3}>Schedule</h3>
              {report.schedule.levels.map((lvl, i) => (
                <div key={i} style={{ fontSize: 14, padding: '3px 0' }}>
                  <span style={{ color: '#888' }}>level {i}:</span>{' '}
                  {lvl.map((b) => (
                    <span key={b.equation} style={{ fontFamily: 'monospace' }}>
                      {lab(b.lhs)}
                      {b.loop >= 0 && (
                        <span style={S.badge('#dc2626')}> loop{b.loop}</span>
                      )}{' '}
                    </span>
                  ))}
                </div>
              ))}
            </div>
          )}

          {code && (
            <div style={S.card}>
              <h3 style={S.h3}>
                {code.target}
                {code.ok && (
                  <span style={{ float: 'right', display: 'flex', gap: 6 }}>
                    <button style={S.btn(false)} onClick={copy}>copy</button>
                    <button style={S.btn(false)} onClick={download}>
                      download
                    </button>
                  </span>
                )}
              </h3>
              {code.ok
                ? <pre style={S.pre}>{code.source}</pre>
                : (
                  <pre style={{ ...S.pre, background: '#7f1d1d' }}>
                    {code.error}
                  </pre>
                )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
