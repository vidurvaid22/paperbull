import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Activity, ArrowRight, BarChart3, Bookmark, BookOpen, ChartNoAxesCombined, CircleHelp, Database, Download, FileText, LoaderCircle, Search, TriangleAlert, Wallet } from 'lucide-react'
import type { History, Research, SavedRun } from './types'
import type { Tab } from './researchUi'
import { currencyOf, dateLabel, getJson, money, percent, tone, validTicker } from './researchUi'
import MarketChart from './MarketChart'
import { Analysts, EvidenceDesk, Financials, ScoreInspector, SignalSummary, Thesis } from './ResearchPanels'
import StoragePanel from './StoragePanel'
import PaperWorkspace from './PaperWorkspace'
import HomeDashboard from './HomeDashboard'
import MarketPulse, {benchmarkOf, historyPath, QuotePanel} from './MarketPulse'

const globalTabs = [['paper','Paper trading',Wallet],['history','Watchlist',Bookmark],['methodology','Methodology',BookOpen]] as const
const detailTabs = [['overview','Overview',Activity],['financials','Financials',BarChart3],['evidence','News & sources',FileText]] as const

export default function App() {
  const [ticker,setTicker]=useState('')
  const [active,setActive]=useState('')
  const [tab,setTab]=useState<Tab>('overview')
  const [sourceId,setSourceId]=useState('')
  const [history,setHistory]=useState<History|null>(null)
  const [result,setResult]=useState<Research|null>(null)
  const [historyLoading,setHistoryLoading]=useState(false)
  const [researchLoading,setResearchLoading]=useState(false)
  const [historyError,setHistoryError]=useState('')
  const [researchError,setResearchError]=useState('')
  const [openingSaved,setOpeningSaved]=useState(false)
  const [viewingSaved,setViewingSaved]=useState(false)
  const [connection,setConnection]=useState<'checking'|'online'|'offline'>('checking')
  const searchRef=useRef<HTMLInputElement>(null)
  const busy=historyLoading||researchLoading||openingSaved
  const technical=result?.technical
  const benchmark=benchmarkOf(active)
  const currency=benchmark?.unit==='USD'?'USD':currencyOf(result)
  const latest=technical?.last_close??history?.prices.at(-1)?.close
  const periodReturn=technical?.period_return_pct??(history&&history.prices.length>1?(history.prices.at(-1)!.close/history.prices[0].close-1)*100:null)
  const asOf=technical?.as_of??history?.prices.at(-1)?.date
  const chartEnd=history?.prices.at(-1)
  const differentWindow=technical&&chartEnd&&(chartEnd.date!==technical.as_of||Math.abs(chartEnd.close-technical.last_close)>.005)
  const name=active
  const detailView=Boolean(active&&['overview','financials','evidence'].includes(tab))

  useEffect(()=>{
    let ignore=false
    const check=()=>getJson<{status:string}>('/health').then(v=>!ignore&&setConnection(v.status==='ok'?'online':'offline')).catch(()=>!ignore&&setConnection('offline'))
    void check()
    const timer=window.setInterval(check,30000)
    return()=>{ignore=true;window.clearInterval(timer)}
  },[])
  useEffect(()=>{
    const onKey=(e:KeyboardEvent)=>{
      if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!['INPUT','TEXTAREA','SELECT'].includes((e.target as HTMLElement)?.tagName??'')){
        if(!busy){e.preventDefault();searchRef.current?.focus()}
      }
    }
    window.addEventListener('keydown',onKey)
    return()=>window.removeEventListener('keydown',onKey)
  },[busy])
  function changeTab(t:Tab){setTab(t);window.scrollTo({top:0,behavior:'smooth'})}
  function onEvidence(id?:string){setSourceId(id??'');changeTab('evidence')}
  function goHome(){
    if(busy)return
    setTicker('');setActive('');setResult(null);setHistory(null);setSourceId('');setHistoryError('');setResearchError('');setViewingSaved(false);changeTab('overview')
  }
  function search(event:FormEvent){event.preventDefault();void previewTicker(ticker)}
  async function runAnalysis(input:string){
    if(busy)return
    const symbol=input.trim().toUpperCase()
    if(benchmarkOf(symbol)){void previewTicker(symbol);return}
    if(!validTicker(symbol)){setResearchError('Enter a valid ticker such as AAPL.');return}
    setTicker(symbol);setActive(symbol);setHistory(null);setResult(null);setViewingSaved(false);setSourceId('');changeTab('overview')
    setHistoryError('');setResearchError('');setHistoryLoading(true);setResearchLoading(true)
    try{setHistory(await getJson<History>(`/api/v1/stocks/${encodeURIComponent(symbol)}/history?period=1y`))}
    catch(e){setHistoryError(e instanceof Error?e.message:'Historical prices unavailable.')}
    finally{setHistoryLoading(false)}
    try{setResult(await getJson<Research>(`/api/v1/stocks/${encodeURIComponent(symbol)}/research`,'POST'))}
    catch(e){setResearchError(e instanceof Error?e.message:'Research request failed.')}
    finally{setResearchLoading(false)}
  }
  async function previewTicker(input:string){
    if(busy)return
    const symbol=input.trim().toUpperCase()
    if(!validTicker(symbol)){setResearchError('Enter a valid ticker such as AAPL.');return}
    setTicker(symbol);setActive(symbol);setHistory(null);setResult(null);setViewingSaved(false);setSourceId('');changeTab('overview')
    setHistoryError('');setResearchError('');setHistoryLoading(true)
    try{setHistory(await getJson<History>(historyPath(symbol)))}
    catch(e){setHistoryError(e instanceof Error?e.message:'Historical prices unavailable.')}
    finally{setHistoryLoading(false)}
  }
  async function openSaved(id:number){
    if(busy)return
    setOpeningSaved(true);setResearchError('')
    try{
      const saved=await getJson<SavedRun>(`/api/v1/research-history/${id}`)
      setTicker(saved.symbol);setActive(saved.symbol);setHistory(saved.history);setResult(saved.research)
      setViewingSaved(true);setHistoryError('');setSourceId('');changeTab('overview')
    }catch(e){setResearchError(e instanceof Error?e.message:'Saved research unavailable.')}
    finally{setOpeningSaved(false)}
  }
  function exportSnapshot(){
    if(!result)return
    const snapshot={exported_at:new Date().toISOString(),research:result,displayed_price_history:history}
    const url=URL.createObjectURL(new Blob([JSON.stringify(snapshot,null,2)],{type:'application/json'}))
    const a=document.createElement('a');a.href=url;a.download=`paperbull-${result.symbol}-${result.research_date}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <div className="workspace">
    <header className="masthead">
      <button type="button" className="wordmark" aria-label="PaperBull home" disabled={busy} onClick={goHome}><span className="brand-icon"><ChartNoAxesCombined size={22}/></span><span>PaperBull</span></button>
      <form className="global-search" onSubmit={search}>
        <label className="ticker-input"><Search size={18}/><input ref={searchRef} aria-label="Search stocks or ETFs" value={ticker} maxLength={15} placeholder="Search stocks or ETFs" onChange={e=>setTicker(e.target.value.toUpperCase())} disabled={busy}/><kbd>/</kbd></label>
        {ticker.trim()&&!benchmarkOf(ticker.trim().toUpperCase())&&<button className="preview-button" type="button" disabled={busy} onClick={()=>void runAnalysis(ticker)}>Research</button>}
        <button className="run-button" type="submit" disabled={busy||!ticker.trim()}>{busy?<LoaderCircle size={16} className="spin"/>:<>View <ArrowRight size={16}/></>}</button>
      </form>
      <div className="masthead-right"><span className="connection"><i className={connection}/>{connection==='online'?'Connected':connection==='checking'?'Connecting':'Offline'}</span></div>
    </header>

    <div id="top" className="workspace-body">
      <MarketPulse active={detailView?active:''} busy={busy} onSelect={s=>void previewTicker(s)}/>
      <nav className="workspace-tabs global-tabs" aria-label="Main navigation">
        <button type="button" className={['overview','financials','evidence'].includes(tab)?'active':''} onClick={goHome} disabled={busy}><Activity size={16}/> Markets</button>
        {globalTabs.map(([key,label,Icon])=><button key={key} className={tab===key?'active':''} type="button" aria-current={tab===key?'page':undefined} onClick={()=>changeTab(key)}><Icon size={16}/>{label}</button>)}
      </nav>
      {detailView&&<>
      <section className="instrument-header">
        <div className="instrument-identity"><div><div className="instrument-title"><h1>{name}</h1>{benchmark&&<span className="instrument-tag">{benchmark.name}</span>}</div><div className="instrument-sub">{viewingSaved?'Saved analysis':asOf?`Price as of ${dateLabel(asOf)}`:'Loading price history'}</div></div></div>
        <div className="instrument-price"><span>Last reported close</span><div><strong>{money(latest,currency)}{benchmark?.unit==='points'&&latest!=null?' pts':''}</strong><span className={`change-tag ${tone(periodReturn)}`}>{percent(periodReturn)} <small>1Y change</small></span></div></div>
        <div className="instrument-actions">{active!=='VIX'&&<button type="button" className="paper-launch" disabled={busy} onClick={()=>changeTab('paper')}><Wallet size={15}/> Paper trade</button>}{result&&<button type="button" className="outline-button" onClick={exportSnapshot}><Download size={15}/> Export</button>}<button type="button" className="outline-button" onClick={()=>changeTab('history')}><Bookmark size={15}/> Watchlist</button></div>
      </section>
      {!benchmark&&(result||researchLoading)&&<nav className="workspace-tabs detail-tabs" aria-label="Stock research sections">{detailTabs.map(([key,label,Icon])=><button key={key} className={tab===key?'active':''} type="button" aria-current={tab===key?'page':undefined} onClick={()=>changeTab(key)}><Icon size={15}/>{label}</button>)}</nav>}
      </>}
      <div className="workspace-content">
        {tab!=='paper'&&busy&&<div className="status-banner" role="status"><LoaderCircle size={18} className="spin"/><div><strong>{openingSaved?'Opening saved research':historyLoading?'Loading prices':'Running analysis'}</strong></div></div>}
        {tab!=='paper'&&researchError&&<div className="status-banner error" role="alert"><TriangleAlert size={18}/><div><strong>Request failed</strong><span>{researchError}</span></div></div>}
        {tab!=='paper'&&viewingSaved&&<div className="status-banner" role="status"><Database size={18}/><div><strong>Saved analysis</strong><span>{result?.storage?.saved_at?new Date(result.storage.saved_at).toLocaleString():'Previously saved'} · Not a fresh analysis.</span></div></div>}
        {tab!=='paper'&&differentWindow&&!viewingSaved&&<div className="data-notice"><CircleHelp size={14}/> Chart and analysis use different price snapshots.</div>}
        {tab!=='paper'&&result?.rating==='INSUFFICIENT_DATA'&&<div className="status-banner caution" role="status"><TriangleAlert size={18}/><div><strong>Rating unavailable</strong><span>{result.rating_reasons.join(' ')}</span></div></div>}
        {tab==='overview'&&active&&!result&&!researchLoading&&<div className="research-grid"><div className="main-column"><MarketChart key={active} history={history} loading={historyLoading} error={historyError} currency={currency} symbol={active} quickView/></div><QuotePanel symbol={active} history={history} onAnalyze={()=>void runAnalysis(active)}/></div>}
        {tab==='overview'&&!active&&<HomeDashboard connection={connection} busy={busy} onOpenPaper={()=>changeTab('paper')} onSelect={s=>void previewTicker(s)}/>}
        {tab==='overview'&&(result||researchLoading)&&<><SignalSummary technical={technical} currency={currency} periodReturn={periodReturn}/><div className="research-grid"><div className="main-column"><MarketChart key={active} history={history} loading={historyLoading} error={historyError} currency={currency} symbol={active}/><Thesis result={result} onEvidence={onEvidence}/><Analysts result={result} currency={currency}/></div><ScoreInspector key={active} result={result} loading={researchLoading} onEvidence={onEvidence}/></div></>}
        {tab==='financials'&&<Financials result={result} onEvidence={onEvidence}/>}
        {tab==='evidence'&&<EvidenceDesk result={result} selectedId={sourceId} onSelect={setSourceId}/>}
        {tab==='paper'&&<PaperWorkspace initialSymbol={active}/>}
        {tab==='history'&&<StoragePanel ticker={ticker} refreshKey={result} busy={busy} onSelect={s=>void previewTicker(s)} onOpen={openSaved}/>}
        {tab==='methodology'&&<section className="terminal-panel method-page"><div className="panel-head"><h2>Methodology & limitations</h2><CircleHelp size={18}/></div><div className="method-item"><h3>Score construction</h3><p>Technical analysis and fundamentals each account for 30% of the experimental total. Analyst consensus and sentiment each account for 20%. Missing required evidence withholds rather than imputes a rating. The 7.5 threshold and high-risk veto are experimental.</p></div><div className="method-item"><h3>Chart and comparison</h3><p>Daily provider closes, not dividends or total returns. Moving averages use only observations within the retrieved one-year window. Drawdown is calculated from the running peak within the chosen range. Comparisons use matching trading dates and are rebased to the first common close in the selected period.</p></div><div className="method-item"><h3>News sentiment</h3><p>Qwen (through Ollama) classifies headlines and summaries locally. Numerical scores are calculated separately. News coverage is incomplete and sentiment labels can be incorrect.</p></div><div className="method-item"><h3>Research only</h3><p>{result?.disclaimer??'The scoring rules have not been backtested and are not calibrated probabilities or predictions. No real trades are executed.'} Market data may be delayed or incomplete. Public redistribution requires appropriate data rights.</p></div></section>}
        <footer className="workspace-footer"><span>PaperBull · v0.8.2</span><span>Market data may be delayed · Paper trading only</span><button type="button" className="home-text-link" onClick={()=>changeTab('methodology')}>About the data</button></footer>
      </div>
    </div>
  </div>
}
