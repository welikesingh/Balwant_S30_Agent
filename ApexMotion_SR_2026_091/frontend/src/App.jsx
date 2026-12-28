import { useCallback, useEffect, useState } from 'react'
import { api, getToken, setToken } from './api.js'
import StockChart from './StockChart.jsx'

const QUESTION = 'Do we have exposure to NanoCore, how serious is it, when could production be affected, and what are our options?'
const fmt = (n) => n.toLocaleString('en-US')
const words = (s) => s.toLowerCase().replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())
const ICON = { Confirmed: '✓', Declared: '◆', Inferred: '~', Unverified: '?' }

const Tier = ({ value }) => <span className={`tier ${value}`}>{ICON[value]} {value}</span>
const Stat = ({ label, value, note }) => <div className="stat"><span>{label}</span><strong>{value}</strong><small>{note}</small></div>

function SignIn({ onDone, error }) {
  const [value, setValue] = useState('')
  return (
    <form className="card signin" onSubmit={(e) => { e.preventDefault(); setToken(value.trim()); onDone() }}>
      <h1>Supplier risk case SR-2026-091</h1>
      <label htmlFor="token">Access token</label>
      <input id="token" type="password" autoComplete="off" value={value} onChange={(e) => setValue(e.target.value)} />
      <p className="muted">Paste ANALYST_TOKEN or REVIEWER_TOKEN from your .env file.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={!value.trim()}>Sign in</button>
    </form>
  )
}

function Answer({ result }) {
  const n = result.narrative
  const text = n || result.facts
  return (
    <section className="card">
      <h2>{n ? 'Agent answer' : 'Calculated answer'}</h2>
      {result.model_status === 'model_degraded' && (
        <p className="notice">⚠ The AI answer was unavailable or failed its checks. This text is built from the calculations only.</p>
      )}
      {result.question !== QUESTION && <p className="muted">Question: {result.question}</p>}
      {n && <p className="lead">{n.answer}</p>}
      <dl>
        <dt>Exposure</dt><dd>{text.exposure}</dd>
        <dt>Seriousness</dt><dd>{text.seriousness}</dd>
        <dt>Timing</dt><dd>{text.timing}</dd>
      </dl>
      <h3>What is uncertain</h3>
      <ul>
        {result.facts.uncertainties.map((u) => <li key={u}>{u}</li>)}
        {n?.uncertainties.map((u) => <li key={u}>{u} <span className="muted">(agent)</span></li>)}
      </ul>
      {n && <p className="muted">Evidence cited: {n.evidence.join(', ')}</p>}
      <p className="muted">
        Investigation {result.investigation_version}, {new Date(result.created_at || Date.now()).toLocaleString()}.{' '}
        {result.model ? `Model ${result.model}, ${result.usage.calls} calls.` : 'No model used.'}{' '}
        Supplier document: {result.document.status}{result.document.shown_to_model ? ', read by the agent as untrusted data.' : ', not shown to the agent.'}
      </p>
    </section>
  )
}

function Evidence({ exposure }) {
  return (
    <section className="card">
      <h2>Supply paths</h2>
      <p>Each path is only as strong as its weakest link. {exposure.partial && 'The search hit a limit, so there may be more.'}</p>
      {exposure.paths.length === 0 && <p>No evidence-backed path was found. Ask for the supplier relationship to be verified.</p>}
      {exposure.paths.map((p, i) => (
        <details key={i} open={i === 0}>
          <summary>{p.nodes.filter((n) => ['Product', 'Plant', 'CustomerOrder'].includes(n.type)).map((n) => n.name).join(' → ')} <Tier value={p.confidence} /></summary>
          <ol className="path">
            {p.nodes.map((n, j) => (
              <li key={n.id}>
                {j > 0 && <div className="edge"><Tier value={p.edges[j - 1].confidence} /> <b>{p.edges[j - 1].id} {words(p.edges[j - 1].relation)}</b> {p.edges[j - 1].evidence}</div>}
                <div className="node"><small>{n.type}</small> {n.name} {n.synthetic && <span className="demo">demo record</span>}</div>
              </li>
            ))}
          </ol>
        </details>
      ))}
    </section>
  )
}

function Options({ result, proposals, me, act, busy }) {
  const ready = result.status === 'review_ready'
  return (
    <section className="card">
      <h2>Options</h2>
      {!ready && <p className="notice">⚠ {words(result.status)}. Run a new investigation before proposing an action.</p>}
      {result.options.map((o) => {
        const open = proposals.find((p) => p.action === o.id && (['PENDING_APPROVAL', 'APPROVED_FOR_PLANNING'].includes(p.status) || (p.status === 'SIMULATED_EXECUTED' && p.investigation_id === result.run_id)))
        return (
          <article key={o.id} className="option">
            <h3>{o.label}</h3>
            <p>{o.effect}</p>
            {o.rationale && <p>Agent view: {o.rationale}</p>}
            <p className="muted">{o.constraint}</p>
            {me.role === 'analyst' && (
              <button disabled={!ready || open || busy} onClick={() => act(() => api.propose(o.id, result.run_id))}>
                {open ? words(open.status) : 'Propose for approval'}
              </button>
            )}
          </article>
        )
      })}
    </section>
  )
}

function Approvals({ proposals, me, act, busy }) {
  const reviewer = me.role === 'reviewer'
  return (
    <section className="card">
      <h2>Approvals</h2>
      <p>Nothing runs until a reviewer approves it and then runs it. Running is simulated; no real system is changed.</p>
      {proposals.length === 0 && <p className="muted">No actions proposed yet.</p>}
      {[...proposals].reverse().map((p) => (
        <article key={p.id} className="option">
          <h3>{words(p.action)} <span className="status">{words(p.status)}</span></h3>
          <p className="muted">By {p.requester}, {new Date(p.created_at).toLocaleString()}, from investigation {p.investigation_version ?? 'unknown'}{p.reviewer && `. Reviewed by ${p.reviewer}`}</p>
          {reviewer && p.status === 'PENDING_APPROVAL' && (
            <div className="row">
              <button className="primary" disabled={busy} onClick={() => act(() => api.decide(p, 'approve'))}>Approve</button>
              <button disabled={busy} onClick={() => act(() => api.decide(p, 'reject'))}>Reject</button>
              <button disabled={busy} onClick={() => act(() => api.decide(p, 'reanalyse'))}>Request reanalysis</button>
            </div>
          )}
          {reviewer && p.status === 'APPROVED_FOR_PLANNING' && (
            <button className="primary" disabled={busy} onClick={() => act(() => api.execute(p))}>Run (simulated)</button>
          )}
          {!reviewer && p.status === 'PENDING_APPROVAL' && <p className="muted">Waiting for a reviewer.</p>}
        </article>
      ))}
    </section>
  )
}

function Audit({ events }) {
  return (
    <section className="card wide">
      <h2>Audit log</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Tool version</th><th>Inputs and outputs</th></tr></thead>
          <tbody>{[...events].reverse().map((e) => (
            <tr key={e.seq}><td>{new Date(e.at).toLocaleString()}</td><td>{e.actor}</td><td>{e.event}</td><td>{e.version}</td>
              <td><details><summary>View</summary><pre>{JSON.stringify(e.details, null, 2)}</pre></details></td></tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  )
}

export default function App() {
  const [me, setMe] = useState(null)
  const [result, setResult] = useState(null)
  const [proposals, setProposals] = useState([])
  const [events, setEvents] = useState([])
  const [question, setQuestion] = useState(QUESTION)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    if (!getToken()) return
    try {
      const user = await api.me()
      const [r, p, e] = await Promise.all([api.latest(), api.proposals(), user.role === 'reviewer' ? api.audit() : []])
      setResult(r); setProposals(p); setEvents(e); setMe(user)
    } catch (e) {
      if (e.status === 401) { setToken(null); setMe(null); setError('That token was not recognised.') } else setError(e.message)
    }
  }, [])
  useEffect(() => { load() }, [load])

  const act = async (fn, label = 'Saving…') => {
    setBusy(label); setError('')
    try { await fn() } catch (e) { setError(e.message) }
    await load()
    setBusy(null)
  }

  if (!me) return <main><SignIn error={error} onDone={() => { setError(''); load() }} /></main>
  const c = result?.coverage
  return (
    <main>
      <header>
        <div>
          <h1>NanoCore facility fire: MCU-X91 supply</h1>
          <p className="muted">Case SR-2026-091. Reported fire, not yet verified.</p>
        </div>
        <div className="row">
          <span>{me.actor}</span>
          <button onClick={() => { setToken(null); setMe(null); setError('') }}>Sign out</button>
        </div>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="card ask" onSubmit={(e) => { e.preventDefault(); act(() => api.investigate(question), 'Investigating…') }}>
        <label htmlFor="q">Question</label>
        <textarea id="q" rows="2" maxLength="500" value={question} onChange={(e) => setQuestion(e.target.value)} disabled={me.agent_mode !== 'euri'} />
        <div className="row">
          <button className="primary" disabled={!!busy || question.trim().length < 3}>{busy || (result ? 'Investigate again' : 'Investigate')}</button>
          {me.agent_mode !== 'euri' && <span className="muted">Offline mode: calculations only. Set AGENT_MODE=euri to ask the agent.</span>}
        </div>
      </form>
      {!result && <p>No investigation yet.</p>}
      {result && (
        <>
          {result.freshness.stale && <p className="notice">⚠ Stock data is from {result.freshness.as_of} ({result.freshness.age_days} days old). Day numbers count from that date, so refresh it before acting.</p>}
          <div className="stats">
            <Stat label="Days of cover" value={c.days_of_cover.toFixed(2)} note={`${fmt(c.units_on_hand)} units, ${fmt(c.daily_use)} used a day`} />
            <Stat label="First shortage" value={c.first_shortage_day ? `Day ${c.first_shortage_day}` : 'None'} note={`Shipment of ${fmt(c.shipment_units)} usable day ${c.usable_from_day}`} />
            <Stat label="Short before shipment" value={fmt(c.pre_receipt_shortage)} note="units" />
            <Stat label="Short again" value={c.post_receipt_shortage_day ? `Day ${c.post_receipt_shortage_day}` : 'No'} note={c.post_receipt_shortage_day_if_backlog ? `Day ${c.post_receipt_shortage_day_if_backlog} if the backlog is carried` : `Within ${c.horizon_days} days`} />
            <Stat label="Path confidence" value={result.exposure.confidence || 'No path'} note="Weakest link" />
          </div>
          <div className="grid2">
            <div className="col">
              <Answer result={result} />
              <Evidence exposure={result.exposure} />
            </div>
            <div className="col">
              <section className="card"><h2>Can we meet daily demand?</h2><StockChart coverage={c} /></section>
              <Options result={result} proposals={proposals} me={me} act={act} busy={!!busy} />
              <Approvals proposals={proposals} me={me} act={act} busy={!!busy} />
            </div>
          </div>
        </>
      )}
      {me.role === 'reviewer' && <Audit events={events} />}
    </main>
  )
}
