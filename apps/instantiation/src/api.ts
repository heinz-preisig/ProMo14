import type {
  AutofillOut,
  CandidateVariable,
  CatalogueLine,
  CodeOut,
  ExportOut,
  InitialOut,
  InstantiationReport,
  Quantity,
  ResolveOut,
  StaleValue,
  ValueCellsOut,
} from './types'
import { createApiFetch, sessionParam, withParams } from '@promo/ui'

export { GRAPH_IRI, getStoreStatus, saveStore } from '@promo/ui'

/** The var/expr artefact supplying variables, equations and the
 *  assignment graph — ?vars= (default: dataset-wide scope). */
export const VARS_IRI = sessionParam('vars')

const apiFetch = createApiFetch('vars')

export async function loadReport(): Promise<InstantiationReport> {
  const res = await apiFetch('/api/instantiate/model')
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<InstantiationReport>
}

export async function generateCode(target: string): Promise<CodeOut> {
  const res = await apiFetch(
    `/api/instantiate/code?target=${encodeURIComponent(target)}`,
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<CodeOut>
}

/** The target's bundle zip — navigate to this URL; the
 *  ``Content-Disposition`` header makes the browser save
 *  ``<artefact>.zip``.  The dispatcher/dir/zip take the artefact's
 *  label (``test_01``) unless ``name`` overrides. */
export function bundleUrl(name?: string, target = 'matlab'): string {
  return withParams('/api/instantiate/code/bundle',
                    { vars: VARS_IRI, name, target })
}

/** The same file set written into the mounted data dir —
 *  ``<PROMO_DATA_DIR>/generated/<name>/``.  The Docker-volume
 *  delivery channel: files land on the user's filesystem, no
 *  download+unzip step. */
export async function exportToDir(
  name?: string,
  target = 'matlab',
): Promise<ExportOut> {
  const res = await apiFetch(
    withParams('/api/instantiate/code/export',
               { vars: VARS_IRI, name, target }),
    { method: 'POST' },
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<ExportOut>
}

/** Replace a variable's §20 value-cell table — ``values`` keys are
 *  "|"-joined index-element IRIs in indexStructure order. */
export async function putValues(
  variable: string,
  values: Record<string, number>,
): Promise<ValueCellsOut> {
  const res = await apiFetch('/api/instantiate/values', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ variable, values }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<ValueCellsOut>
}

/** The reference-aware read of one variable's table — per-key cell
 *  IRI, value, source reference and resolved version (R-DATA-11). */
export async function getValues(variable: string): Promise<ValueCellsOut> {
  const res = await apiFetch(
    `/api/instantiate/values?variable=${encodeURIComponent(variable)}`,
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<ValueCellsOut>
}

/** The standalone staleness scan — instantiation-side cells whose
 *  resolved version no longer matches the source data line's latest
 *  frozen version.  Advisory, never silently repaired. */
export async function getStaleValues(): Promise<StaleValue[]> {
  const res = await apiFetch('/api/instantiate/values/stale')
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<StaleValue[]>
}

/** The R-DATA-11 resolve gesture: adopt curated data-artefact cells
 *  into instantiation-side cells — reference + snapshot, atomic per
 *  batch.  ``resolutions`` names target ``(variable, key)`` pairs and
 *  the source cell IRI each adopts. */
export async function resolveValues(
  sourceGraph: string,
  resolutions: { variable: string; key: string; sourceCell: string }[],
): Promise<ResolveOut> {
  const res = await apiFetch('/api/instantiate/values/resolve', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sourceGraph, resolutions }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<ResolveOut>
}

/** Evidence-carried fill candidates for every editable variable's
 *  concrete cells — the review panel's content.  Read-only: matching
 *  never writes; adoption is the resolve gesture's channel or the
 *  fill-obvious gesture for the ``obvious`` tier. */
export async function getCandidates(): Promise<CandidateVariable[]> {
  const res = await apiFetch('/api/instantiate/candidates')
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<CandidateVariable[]>
}

/** The fill-obvious gesture: adopt every empty cell's unique obvious
 *  candidate through the resolve path — explicit, never silent, and
 *  the response is the audit trail (adopted / skipped / failures). */
export async function autofillValues(): Promise<AutofillOut> {
  const res = await apiFetch('/api/instantiate/values/autofill', {
    method: 'POST',
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<AutofillOut>
}

/** The artefact catalogue — lines with their frozen versions and
 *  pins; the picker reads the model's ``usesData`` set from here. */
export async function loadCatalogue(): Promise<CatalogueLine[]> {
  const res = await apiFetch('/api/catalogue')
  if (!res.ok) throw new Error(await res.text())
  const body = (await res.json()) as { lines: CatalogueLine[] }
  return body.lines
}

/** A data artefact's quantity records — cross-artefact read: the
 *  graph param rides in the path so the session's model graph never
 *  overrides it (withParams respects an explicit ``?graph=``). */
export async function getQuantities(dataGraph: string): Promise<Quantity[]> {
  const res = await apiFetch(
    `/api/data/quantities?graph=${encodeURIComponent(dataGraph)}`,
  )
  if (!res.ok) throw new Error(await res.text())
  const body = (await res.json()) as { quantities: Quantity[] }
  return body.quantities
}

/** The server-side t=0 solve — ``par`` keys are emitted names
 *  (parameter slots + ``ic0_<name>`` for par-pinned ICs), values are
 *  scalars or flat index-ordered lists (C order, last index fastest —
 *  docs/value-cells.md). */
export async function solveInitial(
  par: Record<string, number | number[]>,
  steadyState: boolean,
): Promise<InitialOut> {
  const res = await apiFetch('/api/instantiate/initial', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ par, steady_state: steadyState }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<InitialOut>
}
