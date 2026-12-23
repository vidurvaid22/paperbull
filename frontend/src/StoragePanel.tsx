import { useEffect, useState } from 'react'
import { Bookmark, Database, FolderOpen, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { money, format, percent, tone } from './researchUi'
import { observationLabel } from './paperUi'
import type { Research, RunSummary, StorageStatus, WatchItem, WatchQuote } from './types'

async function request<T>(path: string, method = 'GET', signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { method, signal, headers: { Accept: 'application/json' } })
  if (!response.ok) {
    let detail = ''
    try { const json = await response.json(); if (typeof json.detail === 'string') detail = json.detail } catch { /* ignore non-JSON */ }
    throw new Error(detail || `Storage request failed (HTTP ${response.status}).`)
  }
  return response.json() as Promise<T>
}

type Props = {
  ticker: string
  refreshKey: Research | null
  busy: boolean
  onSelect: (symbol: string) => void
  onOpen: (id: number) => Promise<void>
}

export default function StoragePanel({ ticker, refreshKey, busy, onSelect, onOpen }: Props) {
  const [status, setStatus] = useState<StorageStatus | null>(null)
  const [runs, setRuns] = useState<RunSummary[]>([])
  const [watch, setWatch] = useState<WatchItem[]>([])
  const [error, setError] = useState('')
  const [quotes, setQuotes] = useState<Record<string,WatchQuote>>({})
  const [quotesError, setQuotesError] = useState(false)
  const [quotesLoading, setQuotesLoading] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  const [mutating, setMutating] = useState(false)
  const symbol = ticker.trim().toUpperCase()
  const valid = /^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(symbol)
  const already = watch.some(item => item.symbol === symbol)

  useEffect(() => {
    let canceled = false
    async function load() {
      setLoading(true)
      setError('')
      try {
        const state = await request<StorageStatus>('/api/v1/storage/status')
        if (canceled) return
        setStatus(state)
        if (state.status !== 'ready') {
          setRuns([]); setWatch([])
          return
        }
        const [recent, items] = await Promise.all([
          request<RunSummary[]>('/api/v1/research-history?limit=25'),
          request<WatchItem[]>('/api/v1/watchlist'),
        ])
        if (!canceled) { setRuns(recent); setWatch(items) }
      } catch (err) {
        if (!canceled) { setError(err instanceof Error ? err.message : 'Could not load storage.'); setStatus(null) }
      } finally { if (!canceled) setLoading(false) }
    }
    void load()
    return () => { canceled = true }
  }, [refresh, refreshKey])

  const watchKey = watch.map(item=>item.symbol).join(',')
  useEffect(()=>{
    if(status?.status!=='ready'||!watchKey)return
    const controller=new AbortController()
    let pending=false
    const loadQuotes=async()=>{
      if(pending||controller.signal.aborted)return
      pending=true
      setQuotesLoading(true)
      try{
        const result=await request<WatchQuote[]>('/api/v1/watchlist/quotes','GET',controller.signal)
        if(!controller.signal.aborted){
          setQuotes(Object.fromEntries(result.map(item=>[item.symbol,item])))
          setQuotesError(false)
        }
      } catch {
        if(!controller.signal.aborted)setQuotesError(true)
      } finally {
        pending=false
        if(!controller.signal.aborted)setQuotesLoading(false)
      }
    }
    void loadQuotes()
    const timer=window.setInterval(()=>void loadQuotes(),60000)
    return()=>{controller.abort();window.clearInterval(timer)}
  },[status?.status,watchKey,refresh])

  async function updateWatch(target: string, method: 'PUT' | 'DELETE') {
    setMutating(true); setError('')
    try { setWatch(await request<WatchItem[]>(`/api/v1/watchlist/${encodeURIComponent(target)}`, method)) }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not update watchlist.') }
    finally { setMutating(false) }
  }

  const disabled = busy || loading || mutating

  return <section id="storage" className="panel storage-panel">
    <div className="panel-heading">
      <div><h2>Watchlist & research history</h2><p>Saved stocks and analyses.</p></div>
      <button type="button" className="storage-button" disabled={disabled} onClick={() => setRefresh(v => v + 1)}><RefreshCw size={15}/> Refresh</button>
    </div>
    <div className="db-status"><Database size={17}/><span className={`db-indicator ${status?.status === 'ready' ? 'db-online' : ''}`}/><strong>{loading ? 'Checking storage' : status?.status === 'ready' ? 'Saved data available' : status?.status === 'disabled' ? 'Storage not configured' : 'Storage unavailable'}</strong>{status?.status !== 'ready' && <span>{status?.message}</span>}</div>
    {error && <p className="storage-error" role="alert">{error}</p>}
    {status?.status === 'ready' ? <div className="storage-grid">
      <div className="storage-column">
        <div className="storage-heading"><h3><Bookmark size={17}/> My watchlist</h3><button type="button" className="storage-button add" disabled={disabled || !valid || already} onClick={() => void updateWatch(symbol, 'PUT')}><Plus size={15}/>{already ? 'Added' : valid ? `Add ${symbol}` : 'Add ticker'}</button></div>
        {watch.length === 0 ? <p className="storage-empty">Select a ticker at the top and add it to your watchlist.</p> :
          <>
            <div className="watch-quote-head"><span>Symbol</span><span>Price / change</span><span/></div>
            <div className="watch-list">{watch.map(item => {
              const q=quotes[item.symbol], available=q?.price!=null
              const price=available?(q.currency==='pts'?`${format(q.price)} pts`:q.currency&&/^[A-Z]{3}$/.test(q.currency)?money(q.price,q.currency):`${format(q.price)}${q.currency?' '+q.currency:''}`):'—'
              const detail=q?.status==='deferred'?'Refresh limit':q?.as_of?`${observationLabel(q.as_of)}${q.interval==='1d'?' · Daily':''}${quotesError||q.status==='stale'?' · Stale':''}`:quotesLoading&&!q?'Loading price…':'Price unavailable'
              return <div key={item.symbol} className="watch-row">
                <button type="button" className="watch-symbol" disabled={disabled} onClick={() => onSelect(item.symbol)}><strong>{item.symbol}</strong><small>{detail}</small></button>
                <div className="watch-price"><strong>{price}</strong><span className={tone(q?.change_pct)}>{percent(q?.change_pct)}</span></div>
                <button type="button" className="storage-remove" title={`Remove ${item.symbol}`} aria-label={`Remove ${item.symbol}`} disabled={disabled} onClick={() => void updateWatch(item.symbol, 'DELETE')}><Trash2 size={15}/></button>
              </div>
            })}</div>
            <p className="watch-note">{quotesError?'Could not refresh prices; showing last loaded values.':'Updates every minute while open. Prices may be delayed.'} Change vs. previous available session.</p>
            {watch.length>30&&<p className="watch-note">Price refresh covers the 30 most recently added tickers.</p>}
          </>}
      </div>
      <div className="storage-column">
        <div className="storage-heading"><h3><FolderOpen size={17}/> Recent analyses</h3><small>Latest 25</small></div>
        {runs.length === 0 ? <p className="storage-empty">Run an analysis to start saving research history.</p> :
          <div className="run-list">{runs.map(run => <button key={run.id} type="button" className="run-row" disabled={disabled} onClick={() => void onOpen(run.id)}>
            <span className="run-identity"><strong>{run.symbol}</strong><small>{new Date(run.created_at).toLocaleString()}</small></span>
            <span className={`run-rating ${run.rating.toLowerCase()}`}>{run.rating.replaceAll('_',' ')}</span>
            <strong>{run.score === null ? '—' : run.score.toFixed(2)}<small> /10</small></strong>
          </button>)}</div>}
      </div>
    </div> : <p className="storage-empty">Connect your local PostgreSQL database to save watchlists and analyses.</p>}
  </section>
}
