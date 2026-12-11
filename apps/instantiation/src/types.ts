/** Types mirroring backend/instantiate/service.py models. */

export interface VarBinding {
  var: string
  role: string
  binding: string
  instance: string
  /** index IRI → bound element set (null: unbound/symbolic extent). */
  indices: Record<string, string[] | null>
  matrix: string | null
  value: string | null
  /** §20 value-cell table: "|"-joined element-IRI keys → scalar. */
  values: Record<string, number>
}

export interface EqBinding {
  equation: string
  lhs: string
  inputs: string[]
}

export interface EntityInstantiation {
  entity_type: string
  nodes: string[]
  has_assignment: boolean
  closed: boolean
  state_variables: string[]
  variables: VarBinding[]
  equations: EqBinding[]
  initial_equations: EqBinding[]
}

export interface PortBinding {
  node: string
  var: string
  status: string
  arc: string | null
  peer_node: string | null
  peer_var: string | null
  element: string | null
  candidates: string[][]
}

export interface Problem {
  kind: string
  message: string
  node: string | null
  var?: string | null
  doc?: string | null
  entity_type: string | null
}

export interface SchedBlock {
  entity_type: string
  equation: string
  lhs: string
  loop: number
}

export interface Schedule {
  levels: SchedBlock[][]
  loops: string[][]
}

export interface IncidenceMatrix {
  index: string
  nodes: string[]
  arcs: string[]
  entries: [number, number, number][]
}

export interface IncidenceReport {
  base: IncidenceMatrix
  sub_indices: IncidenceMatrix[]
}

/** One t=0 requirement — an ``ic`` on a differentiated/accumulated
 *  state or a ``guess`` for a SolveRoot lhs.  ``status`` stays
 *  ``needed`` until ``supplied_by`` names coverage (``initialise``
 *  equation or value ``cells``). */
export interface IcNeed {
  var: string
  entity_type: string
  kind: string
  equation: string
  instance: string
  supplied_by: string | null
  status: string
}

/** GET /api/instantiate/model response. */
export interface InstantiationReport {
  model: string
  vars_graph: string | null
  indices: Record<string, string[]>
  entity_types: EntityInstantiation[]
  ports: PortBinding[]
  incidence: IncidenceReport
  schedule: Schedule
  problems: Problem[]
  ic_needs: IcNeed[]
  labels: Record<string, string>
}

/** GET /api/instantiate/code response. */
export interface CodeOut {
  ok: boolean
  target: string
  source: string
  error: string | null
  problems: string[]
}

/** POST /api/instantiate/code/export response — the bundle file set
 *  written under ``<PROMO_DATA_DIR>/generated/`` (Docker-volume
 *  delivery channel; the zip needs no writable mount). */
export interface ExportOut {
  ok: boolean
  target: string
  dir: string
  files: string[]
  error: string | null
  problems: string[]
}

/** One cell's value plus its R-DATA-11 stamps when resolution-
 *  adopted — null reference/version mean direct local curation. */
export interface ValueCellMeta {
  cell: string | null
  value: number
  reference: string | null
  resolvedVersion: string | null
}

/** GET/PUT /api/instantiate/values response. */
export interface ValueCellsOut {
  variable: string
  values: Record<string, number>
  /** Reference-aware per-key detail — cell coordinates only; fill
   *  patterns carry no references. */
  cells?: Record<string, ValueCellMeta>
}

/** GET /api/instantiate/values/stale row — one instantiation-side
 *  cell whose resolved version no longer matches the source data
 *  line's latest frozen version (R-DATA-11 advisory). */
export interface StaleValue {
  cell: string
  variable: string
  key: string
  reference: string
  resolved: string
  current: string
}

/** POST /api/instantiate/values/resolve response row. */
export interface ResolvedCell {
  variable: string
  key: string
  cell: string
  value: number
  valueReference: string
  resolvedVersion: string
}

export interface ResolveOut {
  resolved: ResolvedCell[]
}

/** One record proposing to fill one cell — evidence transparent,
 *  never weighted (ruled shape 2026-12-10: evidential ranking over
 *  hard structural filters, explicit adoption).  ``obvious`` marks
 *  the auto-fill tier's unique survivor. */
export interface CandidateProposal {
  record: string
  line: string
  sourceGraph: string
  version: string
  frozen: boolean
  sourceCell: string
  value: number | null
  label: string
  species: string       // exact | unverified | na
  dimension: string     // compatible | unverified
  hint: boolean
  obvious: boolean
}

export interface CandidateCell {
  key: string
  kind: string          // scalar | species | indexed | multi
  proposals: CandidateProposal[]
}

/** GET /api/instantiate/candidates row — one editable variable with
 *  the evidence-carried proposals of every concrete cell. */
export interface CandidateVariable {
  variable: string
  entityType: string
  cells: CandidateCell[]
}

/** POST /api/instantiate/values/autofill response — the fill-obvious
 *  gesture's audit trail, shown verbatim: what was adopted, what was
 *  left because a cell already carries a value, what failed. */
export interface AutofillOut {
  adopted: ResolvedCell[]
  skippedFilled: number
  failures: string[]
}

/** Data-artefact quantity record (GET /api/data/quantities) — the
 *  picker's adoption source.  ``cells`` carries the source cell IRIs
 *  the resolve gesture names. */
export interface QuantityCell {
  cell: string
  value: number
}

export interface Quantity {
  iri: string
  label: string
  unitVector: number[] | null
  feedsVariable: string[]
  values: Record<string, number>
  cells: Record<string, QuantityCell>
}

/** Catalogue artefact line (GET /api/catalogue) — versions sorted
 *  ascending by version string; ``usesData`` pins are line IRIs. */
export interface CatalogueVersion {
  version: string
  iri: string
  published_on: string | null
}

export interface CatalogueLine {
  iri: string
  type: string
  label: string
  status: string
  versions: CatalogueVersion[]
  usesData: string[]
}

/** POST /api/instantiate/initial response — the in-service t=0
 *  solve: flat ``y0`` plus per-state slices, ``par_needed`` echoing
 *  the parameter keys the emitted module reads. */
export interface InitialOut {
  ok: boolean
  y0: number[]
  states: {
    name: string
    var: string
    entity_type: string
    values: number[]
  }[]
  par_needed: string[]
  steady_state: boolean
  error: string | null
  problems: string[]
}
