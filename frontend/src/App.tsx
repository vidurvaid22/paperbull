import { useEffect, useMemo, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import {
  Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BarChart3, BookOpen, BrainCircuit,
  ChartNoAxesCombined, ChevronDown, CircleHelp, Clock3, ExternalLink, FileText, Globe2,
  LayoutDashboard, LoaderCircle, Search, ShieldCheck, TrendingUp, TriangleAlert, Wallet,
} from 'lucide-react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Assessment, Evidence, History, Price, Research } from './types'

const categories = [
  ['technical', 'Technical analysis', Activity],
  ['fundamentals', 'Fundamentals', Wallet],
  ['analysts', 'Analyst consensus', BarChart3],
  ['sentiment', 'Market sentiment', Globe2],
] as const
const ranges = ['1M', '3M', '6M', '1Y'] as const
type Range = typeof ranges[number]
const fmt = (v: number | null | undefined, decimals = 2) => v == null || !Number.isFinite(v) ? '—' :
  v.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
const pct = (v: number | null | undefined) => v == null ? '—' : `${v > 0 ? '+' : ''}${fmt(v)}%`
const tone = (v: number | null | undefined) => v == null ? '' : v >= 0 ? 'positive' : 'negative'
const label = (v: string) => v.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase())
function dateLabel(value: string) {
  if (!value) return '—'
  return new Date(value + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}
function safeUrl(url: string) {
  try { const parsed = new URL(url); return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : undefined }
  catch { return undefined }
}
async function getJson<T>(path: string, method = 'GET'): Promise<T> {
  const response = await fetch(path, { method, headers: { Accept: 'application/json' } })
  if (!response.ok) {
    let detail = ''
    try { const body = await response.json(); if (typeof body.detail === 'string') detail = body.detail } catch { /* non-JSON response */ }
    throw new Error(detail || `Request failed (HTTP ${response.status}). Check FastAPI and Ollama.`)
  }
  return response.json() as Promise<T>
}
function Section({ title, subtitle, children, action, className = '' }: {
  title: string; subtitle?: string; children: ReactNode; action?: ReactNode; className?: string
}) {
  return <section className={`panel ${className}`}>
    <div className="panel-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>
    {children}
  </section>
}
function Money({ value, currency }: { value?: number | null; currency?: string }) {
  return <>{value == null ? '—' : currency && /^[A-Z]{3}$/.test(currency)
    ? value.toLocaleString('en-US', { style: 'currency', currency, maximumFractionDigits: 2 }) : fmt(value)}</>
}
function Metric({ name, value, caption, icon, className = '' }: { name: string; value: ReactNode; caption: string; icon: ReactNode; className?: string }) {
  return <div className="metric"><div className="metric-top"><span>{name}</span><span className="metric-icon">{icon}</span></div>
    <div className={`metric-value ${className}`}>{value}</div><p>{caption}</p></div>
}
function ScoreCard({ result, loading }: { result: Research | null; loading: boolean }) {
  const value = result?.score ?? null
  const rating = result?.rating
  const color = rating === 'BUY' ? 'green' : rating === 'NO_BUY' ? 'rose' : 'muted'
  return <section className="panel score-panel">
    <div className="panel-heading"><div><h2>Research rating</h2><p>{result ? result.horizon : '6–12 month research horizon'}</p></div><div className="panel-icon"><ShieldCheck size={20}/></div></div>
    <div className="score-gauge" style={{ '--progress': value == null ? '0%' : `${value * 10}%` } as React.CSSProperties}>
      <div className="gauge-inner"><span className="gauge-value">{value == null ? '—' : value.toFixed(2)}</span><span>OUT OF 10</span></div>
    </div>
    <div className={`rating-pill ${color}`}>{loading ? <><LoaderCircle size={15} className="spin"/> Evaluating</> : rating ? label(rating) : 'Awaiting research'}</div>
    <p className="rating-explanation">{result?.rating_reasons.join(' ') || 'Analyze a ticker to generate an evidence-grounded rating.'}</p>
    <div className="threshold"><span>Buy threshold</span><strong>{fmt(result?.buy_threshold ?? 7.5, 1)}/10</strong></div>
    <div className="threshold"><span>Risk assessment</span><strong className={result?.assessment?.risk === 'high' ? 'negative' : ''}>{result?.assessment ? label(result.assessment.risk) : '—'}</strong></div>
    <div className="score-foot"><CircleHelp size={15}/> Experimental signal, not investment advice.</div>
  </section>
}
function PriceChart({ history, range, setRange, loading, error, currency }: {
  history: History | null; range: Range; setRange: (r: Range) => void; loading: boolean; error: string; currency?: string
}) {
  const data = useMemo(() => {
    const rows = history?.prices || []
    if (range === '1Y' || !rows.length) return rows
    const cutoff = new Date(rows[rows.length - 1].date + 'T12:00:00')
    cutoff.setMonth(cutoff.getMonth() - Number(range[0]))
    return rows.filter(row => new Date(row.date + 'T12:00:00') >= cutoff)
  }, [history, range])
  const first = data[0]?.close, last = data.at(-1)?.close
  const change = first && last != null ? (last / first - 1) * 100 : null
  const chartColor = change != null && change < 0 ? '#d45b68' : '#0d9b78'
  return <Section title="Price history" subtitle="Daily historical closes" className="chart-panel" action={<div className="range-tabs">{ranges.map(r =>
    <button key={r} type="button" onClick={() => setRange(r)} className={r === range ? 'active' : ''} aria-pressed={r === range}>{r}</button>)}</div>}>
    {data.length > 0 ? <>
      <div className="chart-summary"><strong><Money value={last} currency={currency}/></strong><span className={tone(change)}>{pct(change)} <small>displayed period</small></span></div>
      <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 15, left: 5, bottom: 0 }}>
          <defs><linearGradient id="price-gradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={chartColor} stopOpacity={0.22}/><stop offset="100%" stopColor={chartColor} stopOpacity={0.01}/></linearGradient></defs>
          <CartesianGrid stroke="#e6ebf0" vertical={false} strokeDasharray="3 4"/>
          <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#748094' }} axisLine={false} tickLine={false} minTickGap={28}
            tickFormatter={d => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: range === '1M' ? 'numeric' : undefined })}/>
          <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11, fill: '#748094' }} axisLine={false} tickLine={false} width={48} tickFormatter={v => fmt(v, 0)}/>
          <Tooltip content={({ active, payload }) => {
            const point = payload?.[0]?.payload as Price | undefined
            return active && point ? <div className="chart-tooltip"><span>{dateLabel(point.date)}</span><strong><Money value={point.close} currency={currency}/></strong></div> : null
          }}/>
          <Area type="monotone" dataKey="close" stroke={chartColor} strokeWidth={2.2} fill="url(#price-gradient)" isAnimationActive={false}/>
        </AreaChart>
      </ResponsiveContainer></div>
      <div className="chart-caption"><span>{dateLabel(data[0].date)} – {dateLabel(data.at(-1)!.date)}</span><span>{data.length} observations · Yahoo Finance via yfinance</span></div>
    </> : <div className="chart-empty">
      <div className="empty-grid" aria-hidden="true"/>
      {loading ? <LoaderCircle className="spin" size={32}/> : <ChartNoAxesCombined size={40}/>}
      <strong>{loading ? 'Retrieving price history' : error ? 'Price history unavailable' : 'No price history loaded'}</strong>
      <p>{error || (loading ? 'Connecting to the market data provider…' : 'Enter a stock ticker and run a research analysis.')}</p>
    </div>}
  </Section>
}
function Breakdown({ result }: { result: Research | null }) {
  return <Section title="Score breakdown" subtitle={result?.rating === "INSUFFICIENT_DATA" ? "Available category results; overall rating withheld" : "Four evidence-based categories"}>
    <div className="breakdown-list">{categories.map(([key, name, Icon]) => {
      const component = result?.assessment?.[key] ?? result?.partial_assessments?.[key]
      const score = component?.score
      const weight = result?.weights?.[key] ?? (key === 'technical' || key === 'fundamentals' ? .3 : .2)
      return <div className="breakdown-item" key={key}>
        <div className="breakdown-top"><span className="category-icon"><Icon size={16}/></span><div><strong>{name}</strong><span>{Math.round(weight * 100)}% weight</span></div><b>{score == null ? '—' : score.toFixed(2)}<small>/10</small></b></div>
        <div className="bar"><div style={{ width: `${score == null ? 0 : score * 10}%`, background: score != null && score < 5 ? '#d39842' : '#0d9479' }}/></div>
        {component && <details><summary>View reasoning <ChevronDown size={13}/></summary><p>{component.rationale}</p><span className="evidence-ids">{component.evidence_ids.join(' · ')}</span></details>}
      </div>
    })}</div>
  </Section>
}
function AnalystPanel({ result, currency }: { result: Research | null; currency?: string }) {
  const analyst = result?.quantitative_facts?.analysts
  const values = [
    ['Strong buy', 'strongBuy', '#0b7a5e'], ['Buy', 'buy', '#31b393'], ['Hold', 'hold', '#aeb7c5'],
    ['Sell', 'sell', '#e88b8f'], ['Strong sell', 'strongSell', '#c84b5c'],
  ]
  return <Section title="Analyst consensus" subtitle="Reported recommendations and targets">
    <div className="analyst-main"><div><span>Positive recommendations</span><strong>{analyst?.positive_share_pct == null ? '—' : `${fmt(analyst.positive_share_pct, 1)}%`}</strong></div><div><span>Total ratings</span><strong>{analyst?.total ?? '—'}</strong></div></div>
    <div className="consensus-bar">{analyst?.total ? values.map(([name, key, color]) =>
      <span key={key} title={`${name}: ${analyst.counts?.[key] ?? 0}`} style={{ backgroundColor: color, width: `${(analyst.counts?.[key] ?? 0) / analyst.total! * 100}%` }}/>) : null}</div>
    <div className="analyst-legend">{values.map(([name, key, color]) => <div key={key}><i style={{ backgroundColor: color }}/><span>{name}</span><b>{analyst?.counts?.[key] ?? '—'}</b></div>)}</div>
    <div className="targets"><div><span>Mean target</span><strong><Money value={analyst?.mean_target} currency={currency}/></strong></div><div><span>Implied upside</span><strong className={tone(analyst?.mean_target_upside_pct)}>{pct(analyst?.mean_target_upside_pct)}</strong></div></div>
    <p className="muted-text">Analyst targets are forecasts, not guaranteed returns.</p>
  </Section>
}
function Cases({ assessment }: { assessment?: Assessment | null }) {
  return <Section title="Bull & bear cases" subtitle="Traceable conditions from the research evidence" className="cases-panel">
    <div className="cases-grid"><div className="case bull"><h3><ArrowUpRight size={18}/> Favorable conditions</h3><p>{assessment?.bull_case ?? 'Research not yet available.'}</p></div>
      <div className="case bear"><h3><ArrowDownRight size={18}/> Adverse conditions</h3><p>{assessment?.bear_case ?? 'Research not yet available.'}</p></div></div>
    {assessment && <><div className="risk-summary"><TriangleAlert size={17}/><p>{assessment.risk_summary}</p></div>
      <details className="more-detail"><summary>Uncertainties and research limitations <ChevronDown size={15}/></summary><ul>{assessment.uncertainties.map((v, i) => <li key={i}>{v}</li>)}</ul></details></>}
  </Section>
}
function News({ result }: { result: Research | null }) {
  const news = result?.evidence.filter(item => item.id.startsWith('NEWS')) || []
  const labels = new Map(result?.quantitative_facts?.sentiment?.news_labels?.map(item => [item.id, item.sentiment]))
  return <Section title="News & sentiment" subtitle="Matched headlines with local AI classification" action={<span className="subtle-badge">{news.length} articles</span>}>
    {!news.length ? <div className="small-empty"><FileText size={24}/><span>Relevant news will appear after research.</span></div> :
      <div className="news-list">{news.map(item => {
        const sentiment = labels.get(item.id)
        return <article className="news-item" key={item.id}><div className="news-meta"><span>{String(item.data.publisher || 'Unknown publisher').trim()} · {dateLabel(String(item.data.published ?? ''))}</span>
          <span className={`sentiment-label ${sentiment || 'uncertain'}`}>{sentiment ? label(sentiment) : 'Not classified'}</span></div>
          <a href={safeUrl(item.url)} target="_blank" rel="noreferrer">{item.title}<ExternalLink size={14}/></a>
          {typeof item.data.summary === 'string' && item.data.summary && <p>{item.data.summary}</p>}
        </article>
      })}</div>}
  </Section>
}
function EvidencePanel({ evidence }: { evidence: Evidence[] }) {
  return <Section title="Evidence sources" subtitle="Review the inputs behind the score">
    {evidence.length ? <div className="source-list">{evidence.map(item => <a key={item.id} href={safeUrl(item.url)} target="_blank" rel="noreferrer">
      <span className="source-id">{item.id}</span><div><strong>{item.title}</strong><span>{label(item.category)} · {dateLabel(item.retrieved_on)}</span></div><ExternalLink size={15}/></a>)}</div>
      : <div className="small-empty"><BookOpen size={24}/><span>No external evidence loaded.</span></div>}
  </Section>
}

export default function App() {
  const [ticker, setTicker] = useState('AAPL')
  const [active, setActive] = useState('')
  const [range, setRange] = useState<Range>('1Y')
  const [history, setHistory] = useState<History | null>(null)
  const [result, setResult] = useState<Research | null>(null)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [researchLoading, setResearchLoading] = useState(false)
  const [historyError, setHistoryError] = useState('')
  const [researchError, setResearchError] = useState('')
  const [connection, setConnection] = useState<'checking' | 'online' | 'offline'>('checking')
  const busy = historyLoading || researchLoading
  const technical = result?.technical
  const fund = result?.evidence.find(item => item.id === 'FUND')
  const currency = typeof fund?.data.currency === 'string' ? fund.data.currency : undefined
  useEffect(() => {
    let ignore = false
    const check = () => getJson<{status: string}>('/health').then(v => !ignore && setConnection(v.status === 'ok' ? 'online' : 'offline')).catch(() => !ignore && setConnection('offline'))
    check()
    const timer = window.setInterval(check, 30000)
    return () => { ignore = true; window.clearInterval(timer) }
  }, [])
  async function analyze(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    const symbol = ticker.trim().toUpperCase()
    if (!/^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(symbol)) { setResearchError('Enter a valid stock ticker (for example AAPL).'); return }
    setTicker(symbol); setActive(symbol); setRange('1Y'); setHistory(null); setResult(null)
    setResearchError(''); setHistoryError(''); setHistoryLoading(true); setResearchLoading(true)
    // Load price history first so the chart can be displayed while local inference runs.
    try { setHistory(await getJson<History>(`/api/v1/stocks/${encodeURIComponent(symbol)}/history?period=1y`)) }
    catch (err) { setHistoryError(err instanceof Error ? err.message : 'Unable to load price history.') }
    finally { setHistoryLoading(false) }
    try { setResult(await getJson<Research>(`/api/v1/stocks/${encodeURIComponent(symbol)}/research`, 'POST')) }
    catch (err) { setResearchError(err instanceof Error ? err.message : 'Research request failed.') }
    finally { setResearchLoading(false) }
  }
  const latest = technical?.last_close ?? history?.prices.at(-1)?.close
  const periodReturn = technical?.period_return_pct ?? (history && history.prices.length > 1 ? (history.prices.at(-1)!.close / history.prices[0].close - 1) * 100 : null)
  return <div className="app">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><ChartNoAxesCombined size={24}/></div><div>StockLens<span>AI</span><small>Stock intelligence</small></div></div>
      <div className="nav-group"><span className="nav-caption">WORKSPACE</span><a className="nav-link selected" href="#overview"><LayoutDashboard size={18}/> Research overview</a><a className="nav-link" href="#analysis"><BarChart3 size={18}/> Analysis</a><a className="nav-link" href="#evidence"><FileText size={18}/> News & evidence</a><a className="nav-link" href="#methodology"><BookOpen size={18}/> Methodology</a></div>
      <div className="sidebar-bottom"><div className="local-icon"><BrainCircuit size={22}/></div><strong>Local inference</strong><p>Powered by Qwen and Ollama on your machine.</p><div className="connection"><span className={`status-dot ${connection}`}/>{connection === 'online' ? 'Backend connected' : connection === 'checking' ? 'Checking connection' : 'Backend offline'}</div><a href="http://127.0.0.1:8001/docs" target="_blank" rel="noreferrer" className="api-link">API documentation <ExternalLink size={13}/></a></div>
    </aside>
    <main id="overview">
      <header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <b>Stock research</b></div><div className="topbar-local"><span className={`status-dot ${connection}`}/> Local workspace</div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow"><TrendingUp size={15}/> EQUITY RESEARCH</div><h1>Stock intelligence</h1><p>Explore price trends, financial evidence and local AI sentiment.</p></div>
          <form className="search-form" onSubmit={analyze}>
            <label className="search-input"><Search size={19}/><input aria-label="Stock ticker" placeholder="Ticker (e.g. AAPL)" value={ticker} onChange={e => setTicker(e.target.value.toUpperCase())} disabled={busy} maxLength={15}/></label>
            <button type="submit" className="primary-button" disabled={busy}>{busy ? <><LoaderCircle size={17} className="spin"/> Analyzing</> : <>Analyze <ArrowRight size={17}/></>}</button>
          </form>
        </div>
        <div className="quick-row"><span>Try a ticker:</span>{['AAPL','MSFT','NVDA','TSLA','AMZN'].map(symbol => <button type="button" key={symbol} disabled={busy} className={ticker === symbol ? 'ticker-active' : ''} onClick={() => setTicker(symbol)}>{symbol}</button>)}
          {active && <span className="as-of"><Clock3 size={14}/> {result ? `Research as of ${dateLabel(result.research_date)}` : `Researching ${active}`}</span>}
        </div>
        {busy && <div className="progress-strip" role="status"><LoaderCircle className="spin" size={17}/><div><strong>{historyLoading ? 'Fetching historical prices' : 'Collecting evidence and running local AI'}</strong><span>{historyLoading ? 'Loading the chart first.' : 'This can take several minutes on your Mac. Keep Ollama running.'}</span></div></div>}
        {researchError && <div className="error-strip" role="alert"><TriangleAlert size={19}/><div><strong>Research could not complete</strong><p>{researchError}</p></div></div>}
        {result?.rating === 'INSUFFICIENT_DATA' && <div className="error-strip warning" role="status"><TriangleAlert size={19}/><div><strong>Rating withheld: insufficient evidence</strong><p>{result.rating_reasons.join(' ')}</p></div></div>}
        <div className="section-title"><h2>{active ? `${active} overview` : 'Market overview'}</h2><span>{technical ? `${technical.observations} price observations` : 'Historical research data'}</span></div>
        <div className="metrics-grid">
          <Metric name="Last reported close" value={<Money value={latest} currency={currency}/>} caption={technical?.as_of ? `As of ${dateLabel(technical.as_of)}` : history?.prices.at(-1)?.date ? dateLabel(history.prices.at(-1)!.date) : 'Daily close'} icon={<Activity size={17}/>}/>
          <Metric name="One-year price return" value={pct(periodReturn)} caption="Price change, not total return" icon={<TrendingUp size={17}/>} className={tone(periodReturn)}/>
          <Metric name="RSI (14)" value={fmt(technical?.rsi_14, 1)} caption="Momentum indicator" icon={<BarChart3 size={17}/>}/>
          <Metric name="Annualized volatility" value={technical?.annualized_volatility_pct == null ? '—' : `${fmt(technical.annualized_volatility_pct, 1)}%`} caption="Historical daily-return volatility" icon={<ShieldCheck size={17}/>}/>
        </div>
        <div className="main-grid"><PriceChart history={history} loading={historyLoading} error={historyError} range={range} setRange={setRange} currency={currency}/><ScoreCard result={result} loading={researchLoading}/></div>
        <div id="analysis" className="detail-grid"><Breakdown result={result}/><AnalystPanel result={result} currency={currency}/></div>
        <Cases assessment={result?.assessment}/>
        <div id="evidence" className="evidence-grid"><News result={result}/><EvidencePanel evidence={result?.evidence ?? []}/></div>
        <Section title="Methodology & limitations" className="method-panel">
          <div id="methodology" className="method-grid"><div><h3><BarChart3 size={18}/> Quantitative scoring</h3><p>Python calculates technical, fundamentals and analyst scores using fixed transparent rules, with alternate valuation ratios and a separate bank/lender profile. The total score combines those categories with news and benchmark sentiment.</p></div><div><h3><BrainCircuit size={18}/> Local AI</h3><p>Qwen classifies individual relevant news items through Ollama. No paid hosted model or cloud API fallback is used.</p></div><div><h3><ShieldCheck size={18}/> Research only</h3><p>{result?.disclaimer || 'Experimental rubric; thresholds have not been backtested. Data may be delayed or incomplete. No trades are executed.'}</p></div></div>
          <p className="muted-text">Local personal-research prototype. Public market-data redistribution requires an appropriate data license.</p>
        </Section>
        <footer><span>StockLens AI · v0.5.1</span><span>Local research prototype</span></footer>
      </div>
    </main>
  </div>
}
