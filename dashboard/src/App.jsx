import { useState, useEffect, useCallback, useRef } from 'react'

const fmt = n => n?.toLocaleString() ?? '—'
const pct = n => n != null ? `${(n * 100).toFixed(0)}%` : '—'
const PAGE_SIZE = 8

// ── Scoring ───────────────────────────────────────────────────────────────
function percentileRank(value, allValues) {
  if (!allValues.length) return 0
  const below = allValues.filter(v => v < value).length
  return Math.round((100 * below / allValues.length) * 10) / 10
}

function buildRankings(direct, indirect) {
  const dMap = Object.fromEntries(direct.map(d => [d.username, d]))
  const iMap = Object.fromEntries(indirect.map(d => [d.username, d]))
  const all = [...new Set([...direct.map(d => d.username), ...indirect.map(d => d.username)])]
  const pool = all.filter(u => (dMap[u]?.commits ?? 0) >= 3 || (iMap[u]?.prs_reviewed ?? 0) >= 1)

  const dScores = pool.map(u => (dMap[u]?.surviving_lines ?? 0) * (1 - (dMap[u]?.churn_rate ?? 0)))
  const iScores = pool.map(u => (iMap[u]?.review_comments_on_others ?? 0) + (iMap[u]?.formal_reviews ?? 0) * 2)

  const directRankMap   = Object.fromEntries([...pool].map((u, i) => [u, i]).sort((a, b) => dScores[b[1]] - dScores[a[1]]).map(([u], i) => [u, i + 1]))
  const indirectRankMap = Object.fromEntries([...pool].map((u, i) => [u, i]).sort((a, b) => iScores[b[1]] - iScores[a[1]]).map(([u], i) => [u, i + 1]))

  return pool.map((u, idx) => {
    const d = dMap[u] ?? {}; const i = iMap[u] ?? {}
    const dp = percentileRank(dScores[idx], dScores)
    const ip = percentileRank(iScores[idx], iScores)
    return {
      username: u,
      display_name: d.display_name || i.display_name || u,
      direct_percentile: dp, indirect_percentile: ip,
      combined_score: Math.round((dp + ip) / 2 * 10) / 10,
      direct_rank: directRankMap[u],
      indirect_rank: indirectRankMap[u],
      surviving_lines: d.surviving_lines ?? 0, churn_rate: d.churn_rate ?? 0, commits: d.commits ?? 0,
      total_insertions: d.total_insertions ?? 0,
      review_comments_on_others: i.review_comments_on_others ?? 0,
      formal_reviews: i.formal_reviews ?? 0, prs_reviewed: i.prs_reviewed ?? 0,
    }
  }).sort((a, b) => b.combined_score - a.combined_score).map((e, idx) => ({ ...e, rank: idx + 1 }))
}

// ── Cursor tooltip ────────────────────────────────────────────────────────
function CursorTooltip({ eng, context, mousePos, totalContributors, reviewShareMap }) {
  if (!eng || !mousePos) return null

  let lines = []
  if (context === 'direct') {
    lines = [
      { text: `${eng.display_name}`, bold: true },
      { text: `wrote ${fmt(eng.surviving_lines)} surviving lines`, bold: true },
      { text: `${fmt(eng.total_insertions ?? eng.surviving_lines + eng.churned_lines)} total lines added` },
      { text: `${pct(eng.churn_rate)} churn rate (reworked within window)` },
      { text: `across ${fmt(eng.commits)} commits` },
    ]
  } else if (context === 'combined') {
    const n = totalContributors
    lines = [
      { text: `How the score is calculated`, bold: true },
      { text: `Combined = avg of two percentile ranks` },
      { text: `#${eng.direct_rank} of ${n} in surviving code  →  ${eng.direct_percentile}th pct` },
      { text: `#${eng.indirect_rank} of ${n} in review contributions  →  ${eng.indirect_percentile}th pct` },
      { text: `Score = (${eng.direct_percentile} + ${eng.indirect_percentile}) / 2 = ${eng.combined_score}` },
    ]
  } else {
    const share = reviewShareMap?.[eng.username] ?? 0
    lines = [
      { text: `${eng.display_name}`, bold: true },
      { text: `${(share * 100).toFixed(0)}% of total PR review activity`, bold: true, purple: true },
    ]
  }

  return (
    <div style={{
      position: 'fixed', zIndex: 9999, pointerEvents: 'none',
      left: mousePos.x + 14, top: mousePos.y - 8,
      background: '#111827', borderRadius: 8,
      padding: '10px 14px', maxWidth: 260,
      boxShadow: '0 8px 24px rgba(0,0,0,0.2)',
    }}>
      {lines.map((l, i) => (
        <div key={i} style={{
          fontFamily: 'JetBrains Mono, monospace',
          fontSize: l.bold ? 11 : 10,
          fontWeight: l.bold ? 700 : 400,
          color: l.purple ? '#a78bfa' : l.bold ? '#f9fafb' : '#9ca3af',
          lineHeight: 1.6,
        }}>{l.text}</div>
      ))}
    </div>
  )
}

// ── Engineer Row ──────────────────────────────────────────────────────────
function EngineerRow({ eng, isHovered, onHover, onLeave, onMouseMove }) {
  const isTop3 = eng.rank <= 3
  return (
    <div
      onMouseEnter={() => onHover(eng.username)}
      onMouseLeave={onLeave}
      onMouseMove={onMouseMove}
      style={{
        position: 'relative', display: 'flex', alignItems: 'center', gap: 8,
        padding: '7px 8px', borderRadius: 7,
        background: isHovered ? '#eff6ff' : 'transparent',
        border: `1px solid ${isHovered ? '#bfdbfe' : 'transparent'}`,
        transition: 'all 0.12s ease', cursor: 'default',
      }}
    >
      <div style={{
        width: 26, height: 26, borderRadius: '50%', flexShrink: 0,
        background: `hsl(${eng.username.charCodeAt(0) * 17 % 360}, 50%, 88%)`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontFamily: 'Syne, sans-serif', fontWeight: 700, fontSize: 9,
        color: `hsl(${eng.username.charCodeAt(0) * 17 % 360}, 50%, 30%)`,
      }}>
        {eng.display_name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase()}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontWeight: 800, fontSize: 11, color: '#111827', marginBottom: 1 }}>
          #{eng.rank} average rank
        </div>
        <div style={{ fontFamily: 'DM Sans, sans-serif', fontWeight: 600, fontSize: 12, color: '#111827', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', marginBottom: 3 }}>
          {eng.display_name}
        </div>
        <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 10, color: '#16a34a', lineHeight: 1.6 }}>
          #{eng.direct_rank} in surviving code
        </div>
        <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 10, color: '#4f46e5', lineHeight: 1.6 }}>
          #{eng.indirect_rank} in review contributions
        </div>
      </div>
    </div>
  )
}

function MiniBar({ value, color, width = 60 }) {
  return (
    <div style={{ width, height: 4, background: '#f3f4f6', borderRadius: 2, overflow: 'hidden' }}>
      <div style={{ width: `${value}%`, height: '100%', background: color, borderRadius: 2 }} />
    </div>
  )
}

function LabeledBar({ label, value, color }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 5, marginBottom: 2 }}>
      <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#9ca3af', width: 38, flexShrink: 0 }}>{label}</span>
      <div style={{ width: 72, height: 4, background: '#f3f4f6', borderRadius: 2, overflow: 'hidden', flexShrink: 0 }}>
        <div style={{ width: `${value}%`, height: '100%', background: color, borderRadius: 2 }} />
      </div>
      <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color, width: 20, textAlign: 'right', flexShrink: 0 }}>{value.toFixed(0)}</span>
    </div>
  )
}

// ── Direct Chart ──────────────────────────────────────────────────────────
function DirectChart({ rankMap, data, hoveredUser, onHover, onLeave, onMouseMove }) {
  if (!data.length) return null
  const top8base = [...data].sort((a, b) => b.surviving_lines - a.surviving_lines).slice(0, 8)
  const inChart = top8base.some(e => e.username === hoveredUser)
  const hovEng = !inChart && hoveredUser ? data.find(e => e.username === hoveredUser) : null
  const rows = hovEng ? [...top8base.slice(0, 7), { ...hovEng, _injected: true }] : top8base
  const maxTotal = Math.max(...rows.map(d => d.total_insertions || (d.surviving_lines + (d.churned_lines ?? 0))))

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ display: 'flex', gap: 4, paddingLeft: 82, marginBottom: 2 }}>
        <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#111827' }}>ordered by</span>
        <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#16a34a' }}>surviving lines</span>
      </div>
      {rows.map(eng => {
        const total = eng.total_insertions || (eng.surviving_lines + (eng.churned_lines ?? 0))
        const survPct = (eng.surviving_lines / maxTotal) * 100
        const churnPct = Math.max(0, (total - eng.surviving_lines) / maxTotal * 100)
        const isHov = eng.username === hoveredUser
        const rank = rankMap[eng.username]
        return (
          <div key={eng.username} onMouseEnter={e => { onHover(eng.username); onMouseMove(e) }} onMouseLeave={onLeave} onMouseMove={onMouseMove}
            style={{ display: 'flex', alignItems: 'center', gap: 10, opacity: hoveredUser && !isHov ? 0.3 : 1, transition: 'opacity 0.15s', cursor: 'default' }}
          >
            <div style={{ width: 72, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 5, justifyContent: 'flex-end' }}>
              {rank && <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#d1d5db' }}>#{rank}</span>}
              <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 10, color: isHov ? '#111827' : '#6b7280', fontWeight: isHov ? 700 : 400, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {eng.display_name.split(' ')[0]}{eng._injected ? ' ·' : ''}
              </span>
            </div>
            <div style={{ flex: 1, display: 'flex', height: isHov ? 18 : 13, borderRadius: 4, overflow: 'hidden', background: '#f3f4f6', gap: 1, transition: 'height 0.12s', outline: isHov ? '2px solid #bfdbfe' : 'none', outlineOffset: 1 }}>
              <div style={{ width: `${survPct}%`, background: '#22c55e', borderRadius: '4px 0 0 4px' }} />
              <div style={{ width: `${churnPct}%`, background: '#fca5a5' }} />
            </div>
            <div style={{ width: 52, flexShrink: 0, fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#16a34a', textAlign: 'right' }}>
              {eng.surviving_lines.toLocaleString()}
            </div>
          </div>
        )
      })}
      <div style={{ display: 'flex', gap: 14, marginTop: 2, paddingLeft: 82 }}>
        <Legend color="#22c55e" label="Surviving lines" />
        <Legend color="#fca5a5" label="Churned lines" />
      </div>
    </div>
  )
}

// ── Pie Chart (all engineers) ─────────────────────────────────────────────
function PieChart({ rankMap, data, hoveredUser, onHover, onLeave, onMouseMove }) {
  if (!data.length) return null

  const sorted = [...data].sort((a, b) =>
    (b.review_comments_on_others + b.formal_reviews * 2) - (a.review_comments_on_others + a.formal_reviews * 2)
  )
  const scores = sorted.map(d => Math.max(1, d.review_comments_on_others + d.formal_reviews * 2))
  const total = scores.reduce((a, b) => a + b, 0)

  const COLORS = ['#4f46e5','#7c3aed','#0891b2','#2563eb','#6366f1','#8b5cf6','#06b6d4','#0e7490','#3730a3','#5b21b6','#1d4ed8','#0369a1','#9333ea','#7e22ce']
  const getColor = (i) => COLORS[i % COLORS.length]

  let cumAngle = -Math.PI / 2
  const cx = 80, cy = 80, r = 72, ri = 36
  const slices = sorted.map((eng, i) => {
    const fraction = scores[i] / total
    const startAngle = cumAngle
    const endAngle = cumAngle + fraction * 2 * Math.PI
    cumAngle = endAngle
    const x1 = cx + r * Math.cos(startAngle), y1 = cy + r * Math.sin(startAngle)
    const x2 = cx + r * Math.cos(endAngle),   y2 = cy + r * Math.sin(endAngle)
    const ix1 = cx + ri * Math.cos(startAngle), iy1 = cy + ri * Math.sin(startAngle)
    const ix2 = cx + ri * Math.cos(endAngle),   iy2 = cy + ri * Math.sin(endAngle)
    const largeArc = fraction > 0.5 ? 1 : 0
    const d = `M ${ix1} ${iy1} L ${x1} ${y1} A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2} L ${ix2} ${iy2} A ${ri} ${ri} 0 ${largeArc} 0 ${ix1} ${iy1} Z`
    return { d, color: getColor(i), eng, fraction, score: scores[i] }
  })

  const top8 = slices.slice(0, 8)

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 20, width: '100%' }}>
      <svg width={160} height={160} style={{ flexShrink: 0 }}>
        {slices.map((s, i) => {
          const isHov = s.eng.username === hoveredUser
          const dimmed = hoveredUser && !isHov
          return (
            <path key={i} d={s.d} fill={s.color} stroke="#fff" strokeWidth={1.5}
              opacity={dimmed ? 0.15 : isHov ? 1 : 0.82}
              style={{ transition: 'opacity 0.15s', cursor: 'default' }}
              onMouseEnter={e => { onHover(s.eng.username); onMouseMove(e) }}
              onMouseLeave={onLeave}
              onMouseMove={onMouseMove}
            />
          )
        })}
        <text x={80} y={76} textAnchor="middle" style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, fill: '#9ca3af' }}>review</text>
        <text x={80} y={88} textAnchor="middle" style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, fill: '#9ca3af' }}>share</text>
      </svg>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5, flex: 1 }}>
        <div style={{ display: 'flex', gap: 4, marginBottom: 2 }}>
          <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#111827' }}>ordered by</span>
          <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#7c3aed' }}>% of total PR review activity (inline comments + formal reviews ×2)</span>
        </div>
        {top8.map((s, i) => {
          const isHov = s.eng.username === hoveredUser
          const dimmed = hoveredUser && !isHov
          const rank = rankMap[s.eng.username]
          return (
            <div key={i}
              onMouseEnter={e => { onHover(s.eng.username); onMouseMove(e) }}
              onMouseLeave={onLeave} onMouseMove={onMouseMove}
              style={{ display: 'flex', alignItems: 'center', gap: 7, opacity: dimmed ? 0.25 : 1, transition: 'opacity 0.15s', cursor: 'default' }}
            >
              <div style={{ width: 8, height: 8, borderRadius: 2, background: s.color, flexShrink: 0, transform: isHov ? 'scale(1.4)' : 'scale(1)', transition: 'transform 0.12s' }} />
              <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 8, color: '#d1d5db', flexShrink: 0, width: 20 }}>
                {rank ? `#${rank}` : ''}
              </span>
              <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 10, color: isHov ? '#111827' : '#374151', fontWeight: isHov ? 700 : 400, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {s.eng.display_name?.split(' ')[0] || s.eng.username}
              </span>
              <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#7c3aed', flexShrink: 0, width: 28 }}>
                {(s.fraction * 100).toFixed(0)}%
              </span>
            </div>
          )
        })}
        {slices.length > 8 && (
          <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#d1d5db', paddingLeft: 15 }}>
            + {slices.length - 8} more engineers
          </div>
        )}
      </div>
    </div>
  )
}

function Legend({ color, label }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
      <div style={{ width: 10, height: 10, borderRadius: 2, background: color }} />
      <span style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#9ca3af' }}>{label}</span>
    </div>
  )
}

const NOTION_LINK = 'https://lake-bar-877.notion.site/Weave-Take-Home-342d81dbbe83804fa0aec33852fd911e?source=copy_link'

function SectionLabel({ children }) {
  return (
    <div style={{ fontFamily: 'JetBrains Mono, monospace', fontWeight: 700, fontSize: 10, letterSpacing: '0.08em', textTransform: 'uppercase', color: '#9ca3af', marginBottom: 10 }}>
      {children}
    </div>
  )
}

function SectionHeader({ label, description }) {
  return (
    <div style={{ marginBottom: 12 }}>
      <div style={{ fontFamily: 'JetBrains Mono, monospace', fontWeight: 700, fontSize: 10, letterSpacing: '0.08em', textTransform: 'uppercase', color: '#9ca3af' }}>
        {label}
      </div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 6, marginTop: 4 }}>
        <span style={{ fontSize: 11, color: '#6b7280', lineHeight: 1.5 }}>{description}</span>
        <a href={NOTION_LINK} target="_blank" rel="noreferrer"
          style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#4f46e5', textDecoration: 'none', flexShrink: 0, borderBottom: '1px solid #c7d2fe' }}>
          methodology ↗
        </a>
      </div>
    </div>
  )
}

function HeaderPill({ color, label, sub }) {
  return (
    <div style={{ textAlign: 'right' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 5, justifyContent: 'flex-end' }}>
        <div style={{ width: 6, height: 6, borderRadius: '50%', background: color }} />
        <span style={{ fontFamily: 'JetBrains Mono, monospace', fontWeight: 700, fontSize: 10, color }}>{label}</span>
      </div>
      <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#9ca3af', marginTop: 1 }}>{sub}</div>
    </div>
  )
}

// ── App ───────────────────────────────────────────────────────────────────
export default function App() {
  const [rankings, setRankings] = useState([])
  const [direct, setDirect]     = useState([])
  const [indirect, setIndirect] = useState([])
  const [hoveredUser, setHoveredUser] = useState(null)
  const [showAll, setShowAll] = useState(false)
  const [tooltipCtx, setTooltipCtx]   = useState(null)   // 'direct' | 'indirect'
  const [mousePos, setMousePos]       = useState(null)
  const [page, setPage] = useState(0)

  const onHover    = useCallback((u, ctx) => { setHoveredUser(u); if (ctx) setTooltipCtx(ctx) }, [])
  const onLeave    = useCallback(() => { setHoveredUser(null); setTooltipCtx(null); setMousePos(null) }, [])
  const onMouseMove= useCallback(e => setMousePos({ x: e.clientX, y: e.clientY }), [])

  const onHoverDirect   = useCallback((u) => onHover(u, 'direct'), [onHover])
  const onHoverIndirect = useCallback((u) => onHover(u, 'indirect'), [onHover])

  useEffect(() => {
    const base = import.meta.env.BASE_URL.replace(/\/$/, '')
    Promise.all([
      fetch(`${base}/data/direct_impact.json`).then(r => r.json()),
      fetch(`${base}/data/indirect_impact.json`).then(r => r.json()),
    ]).then(([di, ii]) => { setDirect(di); setIndirect(ii); setRankings(buildRankings(di, ii)) })
  }, [])

  const rankMap = Object.fromEntries(rankings.map(r => [r.username, r.rank]))

  const reviewShareMap = (() => {
    const scores = indirect.map(i => (i.review_comments_on_others ?? 0) + (i.formal_reviews ?? 0) * 2)
    const totalScore = scores.reduce((a, b) => a + b, 0)
    if (!totalScore) return {}
    return Object.fromEntries(indirect.map((i, idx) => [i.username, scores[idx] / totalScore]))
  })()

  const totalPages = Math.ceil(rankings.length / PAGE_SIZE)
  const pageItems  = rankings.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  // Merge ranking data for tooltip (has all fields)
  const hoveredEngData = hoveredUser ? rankings.find(r => r.username === hoveredUser) : null

  useEffect(() => {
    if (!hoveredUser) return
    const idx = rankings.findIndex(r => r.username === hoveredUser)
    if (idx === -1) return
    setPage(Math.floor(idx / PAGE_SIZE))
  }, [hoveredUser, rankings])

  return (
    <>
      <style>{`
        @keyframes fadeUp { from { opacity:0; transform:translateY(5px) } to { opacity:1; transform:translateY(0) } }
        button:hover:not(:disabled) { opacity: 0.7; }
      `}</style>

      <CursorTooltip eng={hoveredEngData} context={tooltipCtx} mousePos={mousePos} totalContributors={rankings.length} reviewShareMap={reviewShareMap} />

      <div style={{
        height: '100dvh', display: 'grid', gridTemplateRows: 'auto 1fr auto',
        padding: '14px 22px', gap: 12,
        maxWidth: 1200, margin: '0 auto', width: '100%', background: '#f8f8f6',
      }}>

        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', paddingBottom: 12, borderBottom: '1.5px solid #e5e7eb' }}>
          <div>
            <div style={{ fontFamily: 'Syne, sans-serif', fontWeight: 800, fontSize: 21, letterSpacing: '-0.02em', color: '#111827' }}>
              PostHog Engineer Impact
            </div>
            <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 10, color: '#9ca3af', marginTop: 3 }}>
              Jan 14 – Apr 14 2026 · 6,850 commits · 1,061 merged PRs · {rankings.length} contributors
            </div>
          </div>
        </div>

        {/* Body */}
        <div style={{ display: 'grid', gridTemplateColumns: '290px 1fr', gap: 14, minHeight: 0 }}>

          {/* Left column: top 5 + rest paginated */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0, justifyContent: 'center' }}>

            {/* Top 5 */}
            <div style={{ background: '#fff', border: '1.5px solid #fde68a', borderRadius: 12, overflow: 'hidden', flexShrink: 0 }}>
              <div style={{ padding: '10px 12px 6px', borderBottom: '1px solid #fef3c7', background: '#fffbeb' }}>
                <div style={{ fontFamily: 'Syne, sans-serif', fontWeight: 800, fontSize: 11, letterSpacing: '0.04em', textTransform: 'uppercase', color: '#d97706' }}>
                  Most Impactful Engineers
                </div>
              </div>
              <div style={{ padding: '4px 6px' }}>
                {rankings.slice(0, 5).map(eng => (
                  <EngineerRow key={eng.username} eng={eng} isHovered={eng.username === hoveredUser}
                    onHover={u => onHover(u, 'combined')} onLeave={onLeave} onMouseMove={onMouseMove} />
                ))}
              </div>
              <div style={{ padding: '4px 12px 8px', display: 'flex', justifyContent: 'center' }}>
                <button onClick={() => setShowAll(s => !s)} style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#d97706', background: 'none', border: '1px solid #fde68a', borderRadius: 4, padding: '2px 7px', cursor: 'pointer' }}>
                  {showAll ? 'hide' : 'show more'}
                </button>
              </div>
            </div>

            {/* All engineers scrollable */}
            {showAll && <div style={{ display: 'flex', flexDirection: 'column', background: '#fff', border: '1px solid #e5e7eb', borderRadius: 12, overflow: 'hidden', flex: 1, minHeight: 0 }}>
              <div style={{ padding: '10px 12px 8px', borderBottom: '1px solid #f3f4f6', flexShrink: 0 }}>
                <SectionLabel>All {rankings.length} Engineers · Ranked</SectionLabel>
              </div>
              <div style={{ flex: 1, padding: '4px 6px', overflowY: 'auto' }}>
                {rankings.map(eng => (
                  <EngineerRow key={eng.username} eng={eng} isHovered={eng.username === hoveredUser}
                    onHover={u => onHover(u, null)} onLeave={onLeave} />
                ))}
              </div>
            </div>}

          </div>

          {/* Charts */}
          <div style={{ display: 'grid', gridTemplateRows: '1fr 1fr', gap: 12, minHeight: 0 }}>
            <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 12, padding: '14px 18px', display: 'flex', flexDirection: 'column', minHeight: 0 }}>
              <SectionHeader label="Direct Impact" description="Lines of code written that survived — not reworked within the 21-day window. Measures lasting contribution, not raw output." />
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
                <DirectChart rankMap={rankMap} data={direct} hoveredUser={hoveredUser} onHover={onHoverDirect} onLeave={onLeave} onMouseMove={onMouseMove} />
              </div>
            </div>
            <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 12, padding: '14px 18px', display: 'flex', flexDirection: 'column', minHeight: 0 }}>
              <SectionHeader label={`Indirect Impact · all ${indirect.length} reviewers`} description="Share of review activity on others' merged PRs — formal reviews weighted 2× inline comments. Captures knowledge transfer and quality gatekeeping." />
              <div style={{ flex: 1, display: 'flex', alignItems: 'center' }}>
                <PieChart rankMap={rankMap} data={indirect} hoveredUser={hoveredUser} onHover={onHoverIndirect} onLeave={onLeave} onMouseMove={onMouseMove} />
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div style={{ paddingTop: 8, borderTop: '1px solid #e5e7eb', display: 'flex', justifyContent: 'space-between' }}>
          <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#d1d5db' }}>
            Score = avg(direct_pct, indirect_pct) · Churn = same file touched again within the 21-day window · Reviews weighted 2× inline comments
          </div>
          <div style={{ fontFamily: 'JetBrains Mono, monospace', fontSize: 9, color: '#d1d5db' }}>github.com/PostHog/posthog</div>
        </div>

      </div>
    </>
  )
}
