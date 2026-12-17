import { EqLine } from '../EqLine'
import { btn, card } from '../../styles'
import type { Equation, EvaluateReport, Variable } from '../../types'

interface RolesPanelProps {
  report: EvaluateReport | null
  eqs: Map<string, Equation>
  instantiated: string[]
  ports: string[]
  outputs: string[]
  /** Declared state vars — derived primary plus any extras (a
   *  lumped entity conserves several contents at once). */
  stateVariables: string[]
  variables: Variable[]
  lab: (iri: string | null | undefined) => string
  onUnmark: (varIri: string) => void
  onMark: (
    varIri: string,
    role: 'instantiated' | 'ports' | 'outputs' | 'states',
  ) => void
  onResolve: (varIri: string, eqIri: string) => void
}

export function RolesPanel({
  report,
  eqs,
  instantiated,
  ports,
  outputs,
  stateVariables,
  variables,
  lab,
  onUnmark,
  onMark,
  onResolve,
}: RolesPanelProps) {
  const derived = report?.state_variable
  const shown = stateVariables.length
    ? stateVariables
    : derived
      ? [derived]
      : []
  const stateTyped = variables.filter((v) =>
    v.type?.toLowerCase().includes('state'),
  )
  const otherVars = variables.filter(
    (v) => !v.type?.toLowerCase().includes('state'),
  )
  return (
    <div style={card}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>
        Roles
      </div>
      <div style={{ fontSize: 13 }}>
        <div>
          <b>states:</b>{' '}
          {shown.length
            ? shown.map((v) => (
                <span key={v} style={{ marginRight: 8 }}>
                  <code>{lab(v)}</code>{' '}
                  {stateVariables.includes(v) && (
                    <a
                      style={{ cursor: 'pointer', color: '#c00' }}
                      title="undeclare state"
                      onClick={() => onUnmark(v)}
                    >
                      ✕
                    </a>
                  )}
                </span>
              ))
            : lab(derived)}
        </div>
        <div>
          <b>ports:</b>{' '}
          {ports.map((v) => (
            <span key={v} style={{ marginRight: 8 }}>
              <code>{lab(v)}</code>{' '}
              <a
                style={{ cursor: 'pointer', color: '#c00' }}
                onClick={() => onUnmark(v)}
              >
                ✕
              </a>
            </span>
          ))}
          {ports.length === 0 && '—'}
        </div>
        <div>
          <b>instantiated:</b>{' '}
          {instantiated.map((v) => (
            <span key={v} style={{ marginRight: 8 }}>
              <code>{lab(v)}</code>{' '}
              <a
                style={{ cursor: 'pointer', color: '#c00' }}
                onClick={() => onUnmark(v)}
              >
                ✕
              </a>
            </span>
          ))}
          {instantiated.length === 0 && '—'}
        </div>
        <div>
          <b>outputs:</b>{' '}
          {outputs.map((v) => (
            <span key={v} style={{ marginRight: 8 }}>
              <code>{lab(v)}</code>{' '}
              <a
                style={{ cursor: 'pointer', color: '#c00' }}
                onClick={() => onUnmark(v)}
              >
                ✕
              </a>
            </span>
          ))}
          {outputs.length === 0 && '—'}
        </div>
        {(report?.coupling_requirements?.length ?? 0) > 0 && (
          <div
            style={{
              marginTop: 6,
              padding: '4px 6px',
              background: '#eef4ff',
              borderRadius: 4,
            }}
          >
            <b>neighbours require</b>
            <span style={{ color: '#557', fontSize: 12 }}>
              {' '}
              — the transport systems computing your port flows need
              these efforts FROM this entity:
            </span>
            {report!.coupling_requirements!.map((c) => (
              <div key={c.variable} style={{ marginTop: 3 }}>
                <code>{lab(c.variable)}</code>
                <span style={{ color: '#778', fontSize: 12 }}>
                  {' '}
                  (for {c.required_by.map((f) => lab(f)).join(', ')})
                </span>
                <button
                  style={{ ...btn, marginLeft: 6 }}
                  title="declare output — pulls the chain computing this effort from your states"
                  onClick={() => onMark(c.variable, 'outputs')}
                >
                  output
                </button>
              </div>
            ))}
          </div>
        )}
        {(report?.unconsumed.length ?? 0) > 0 && (
          <div style={{ color: '#c80' }}>
            <b>unconsumed:</b>{' '}
            {report!.unconsumed.map((v) => (
              <span key={v} style={{ marginRight: 8 }}>
                <code>{lab(v)}</code>
                <button
                  style={{ ...btn, marginLeft: 4 }}
                  title="declare output"
                  onClick={() => onMark(v, 'outputs')}
                >
                  output
                </button>
                <button
                  style={{ ...btn, marginLeft: 4 }}
                  title="declare state — the variable a time integral accumulates into"
                  onClick={() => onMark(v, 'states')}
                >
                  state
                </button>
              </span>
            ))}
          </div>
        )}
        {(report?.auto_instantiated.length ?? 0) > 0 && (
          <div>
            <b>constants/parameters:</b>{' '}
            {report!.auto_instantiated.map((u) => (
              <span key={u.variable} style={{ marginRight: 8 }}>
                <code>{lab(u.variable)}</code>
                {u.candidates.map((c) => {
                  const cand = eqs.get(c)
                  return (
                    <button
                      key={c}
                      style={{ ...btn, marginLeft: 4 }}
                      title={`override: define via ${cand?.rhs ?? ''}`}
                      onClick={() => onResolve(u.variable, c)}
                    >
                      +{' '}
                      {cand ? (
                        <EqLine eq={cand} lhsLabel={lab(cand.lhs)} />
                      ) : (
                        lab(c)
                      )}
                    </button>
                  )
                })}
              </span>
            ))}
          </div>
        )}
        <div style={{ marginTop: 4 }}>
          <b>mark variable:</b>{' '}
          <select
            style={{ fontSize: 13 }}
            value=""
            onChange={(e) => {
              if (e.target.value) onMark(e.target.value, 'instantiated')
            }}
          >
            <option value="">instantiate…</option>
            {variables.map((v) => (
              <option key={v.iri} value={v.iri}>
                {v.label}
              </option>
            ))}
          </select>{' '}
          <select
            style={{ fontSize: 13 }}
            value=""
            onChange={(e) => {
              if (e.target.value) onMark(e.target.value, 'ports')
            }}
          >
            <option value="">port…</option>
            {variables.map((v) => (
              <option key={v.iri} value={v.iri}>
                {v.label}
              </option>
            ))}
          </select>{' '}
          <select
            style={{ fontSize: 13 }}
            value=""
            onChange={(e) => {
              if (e.target.value) onMark(e.target.value, 'outputs')
            }}
          >
            <option value="">output…</option>
            {variables.map((v) => (
              <option key={v.iri} value={v.iri}>
                {v.label}
              </option>
            ))}
          </select>{' '}
          <select
            style={{ fontSize: 13 }}
            value=""
            title="declare a state — its time-integral slot and balance chain pull in automatically"
            onChange={(e) => {
              if (e.target.value) onMark(e.target.value, 'states')
            }}
          >
            <option value="">state…</option>
            {stateTyped.length > 0 && (
              <optgroup label="state-classified">
                {stateTyped.map((v) => (
                  <option key={v.iri} value={v.iri}>
                    {v.label}
                  </option>
                ))}
              </optgroup>
            )}
            <optgroup label={stateTyped.length > 0 ? 'other variables' : 'variables'}>
              {otherVars.map((v) => (
                <option key={v.iri} value={v.iri}>
                  {v.label}
                </option>
              ))}
            </optgroup>
          </select>
        </div>
      </div>
    </div>
  )
}
