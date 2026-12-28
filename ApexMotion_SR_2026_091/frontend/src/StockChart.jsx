import { useState } from 'react'

const W = 720, H = 240, L = 48, R = 12, T = 28, B = 28
const fmt = (n) => n.toLocaleString('en-US')

/** Daily demand met vs unmet, straight from the coverage tool's ledger. */
export default function StockChart({ coverage }) {
  const [hover, setHover] = useState(null)
  const days = coverage.timeline
  const max = Math.ceil(coverage.daily_use / 5000) * 5000
  const band = (W - L - R) / days.length
  const bar = Math.min(18, band - 2)
  const y = (v) => T + (H - T - B) * (1 - v / max)
  const x = (i) => L + band * i + (band - bar) / 2
  const marks = [
    [coverage.first_shortage_day, 'First shortage'],
    [coverage.usable_from_day, 'Shipment usable'],
    [coverage.post_receipt_shortage_day, 'Short again'],
  ].filter(([d]) => d)
  const top = (from, to) => {
    const h = from - to
    const r = Math.min(4, h)
    return (px) => `M${px},${from}V${to + r}q0,${-r} ${r},${-r}H${px + bar - r}q${r},0 ${r},${r}V${from}Z`
  }
  const row = hover === null ? null : days[hover]

  return (
    <figure>
      <div className="legend">
        <span><i className="met" /> Demand met</span>
        <span><i className="unmet" /> Demand not met</span>
      </div>
      <div className="plot"><div>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Units of daily demand met and not met, by day">
          {[0, max / 2, max].map((v) => (
            <g key={v}>
              <line className="grid" x1={L} x2={W - R} y1={y(v)} y2={y(v)} />
              <text className="axis" x={L - 6} y={y(v) + 4} textAnchor="end">{fmt(v)}</text>
            </g>
          ))}
          {days.map((d, i) => {
            const split = y(d.served)
            const both = d.served > 0 && d.unmet_demand > 0
            return (
              <g key={d.day} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
                <rect x={L + band * i} y={T} width={band} height={H - T - B} className={hover === i ? 'hit on' : 'hit'} />
                {both && <rect className="met" x={x(i)} y={split} width={bar} height={y(0) - split} />}
                {!both && d.served > 0 && <path className="met" d={top(y(0), split)(x(i))} />}
                {d.unmet_demand > 0 && <path className="unmet" d={top(split - (both ? 2 : 0), y(d.demand))(x(i))} />}
                {(d.day === 1 || d.day % 5 === 0) && (
                  <text className="axis" x={x(i) + bar / 2} y={H - 10} textAnchor="middle">{d.day}</text>
                )}
              </g>
            )
          })}
          {marks.map(([d, label]) => (
            <text key={label} className="mark" x={x(d - 1) + bar / 2} y={label === 'Shipment usable' ? 10 : 22} textAnchor={label === 'First shortage' ? 'end' : 'start'}>
              {label}: day {d}
            </text>
          ))}
        </svg>
        {row && (
          <div className="tip" style={{ left: `${Math.min(88, Math.max(12, ((L + band * (hover + 0.5)) / W) * 100))}%` }}>
            <b>Day {row.day}</b><br />Met {fmt(row.served)}<br />Not met {fmt(row.unmet_demand)}<br />Closing stock {fmt(row.closing_stock)}
          </div>
        )}
      </div></div>
      <figcaption>Units per day, days 1–{coverage.horizon_days} from {coverage.as_of}. Unmet demand is treated as lost, and no further orders are assumed.</figcaption>
      <details>
        <summary>Show as table</summary>
        <div className="scroll">
          <table>
            <thead><tr><th>Day</th><th>Receipt</th><th>Demand</th><th>Met</th><th>Not met</th><th>Closing stock</th></tr></thead>
            <tbody>{days.map((d) => (
              <tr key={d.day}><td>{d.day}</td><td>{fmt(d.usable_receipt)}</td><td>{fmt(d.demand)}</td><td>{fmt(d.served)}</td><td>{fmt(d.unmet_demand)}</td><td>{fmt(d.closing_stock)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}
