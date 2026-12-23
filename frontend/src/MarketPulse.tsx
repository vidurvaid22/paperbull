import {useEffect,useRef,useState} from 'react'
import {ArrowDownRight,ArrowUpRight,RefreshCw,ChartNoAxesCombined} from 'lucide-react'
import type {History,Price} from './types'
import {dateLabel,format,getJson,money,percent,tone} from './researchUi'

type MarketItem={symbol:string;name:string;description:string;unit:'USD'|'points';status:'available'|'unavailable';last_close:number|null;as_of:string|null;change_pct:number|null;sparkline:Price[];stale:boolean}
type Pulse={retrieved_at:string;items:MarketItem[];note:string}
export const benchmarks=[
  {symbol:'SPY',name:'S&P 500',description:'Large-cap US equities',unit:'USD'},
  {symbol:'RSP',name:'S&P 500 equal weight',description:'Equal-weight large-cap US equities',unit:'USD'},
  {symbol:'QQQ',name:'Nasdaq-100',description:'Nasdaq-100 non-financial companies',unit:'USD'},
  {symbol:'IWM',name:'Russell 2000',description:'Small-cap US equities',unit:'USD'},
  {symbol:'VIX',name:'Volatility index',description:'Options-implied S&P 500 volatility',unit:'points'},
] as const
export const benchmarkOf=(symbol:string)=>benchmarks.find(b=>b.symbol===symbol)
export const historyPath=(symbol:string)=>`/api/v1/${benchmarkOf(symbol)?'market':'stocks'}/${encodeURIComponent(symbol)}/history?period=1y`

function Sparkline({prices,color}:{prices:Price[];color:string}){
  if(prices.length<2)return <div className="spark-empty" aria-hidden="true">—</div>
  const values=prices.map(p=>p.close),min=Math.min(...values),max=Math.max(...values)
  const points=values.map((v,i)=>`${2+i*92/(values.length-1)},${max===min?17:30-(v-min)*26/(max-min)}`).join(' ')
  return <svg viewBox="0 0 96 34" className="pulse-sparkline" aria-hidden="true"><polyline points={points} fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/></svg>
}

export default function MarketPulse({active,busy,onSelect}:{active:string;busy:boolean;onSelect:(s:string)=>void}){
  const [pulse,setPulse]=useState<Pulse|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState('')
  const request=useRef<AbortController|null>(null)
  async function refresh(){
    if(request.current)return
    const controller=new AbortController();request.current=controller;setLoading(true)
    try{const data=await getJson<Pulse>('/api/v1/market/pulse','GET',controller.signal);if(!controller.signal.aborted){setPulse(data);setError('')}}
    catch{if(!controller.signal.aborted)setError('Market feed unavailable.')}
    finally{if(request.current===controller){request.current=null;setLoading(false)}}
  }
  useEffect(()=>{
    void refresh()
    const timer=window.setInterval(()=>{if(document.visibilityState==='visible')void refresh()},180000)
    return()=>{window.clearInterval(timer);request.current?.abort();request.current=null}
  },[])
  return <section className="market-pulse" aria-label="Market overview">
    <header className="pulse-header"><h2>Markets</h2><div><span className="pulse-caption">Daily prices</span><button className="pulse-refresh" onClick={()=>void refresh()} disabled={loading} type="button" aria-label="Refresh market indicators"><RefreshCw size={13} className={loading?'spin':''}/> <span>Refresh</span></button></div></header>
    <div className="pulse-grid">{benchmarks.map(b=>{
      const item=pulse?.items.find(i=>i.symbol===b.symbol)
      const available=item?.status==='available'
      const change=available?item.change_pct:null
      const color=change==null?'#819087':change<0?'#b45448':change>0?'#337b40':'#819087'
      return <button type="button" className={`pulse-card ${active===b.symbol?'active':''}`} key={b.symbol} disabled={busy} onClick={()=>onSelect(b.symbol)} aria-label={`View ${b.symbol} benchmark chart`} aria-pressed={active===b.symbol}>
        <div className="pulse-symbol"><strong>{b.symbol}</strong><span>{b.name}</span></div>
        <div className="pulse-middle"><div><strong className="pulse-price">{available?money(item.last_close,b.unit==='USD'?'USD':undefined):'—'}{available&&b.unit==='points'&&<small> pts</small>}</strong><span className={`pulse-change ${tone(change)}`}>{change!=null&&(change<0?<ArrowDownRight size={13}/>:change>0?<ArrowUpRight size={13}/>:null)}{percent(change)}</span></div><Sparkline prices={item?.sparkline??[]} color={color}/></div>
        <div className="pulse-freshness">{available? `${dateLabel(item.as_of??'',false)}${item.stale||error?' · May be stale':''}`:loading?'Fetching…':'Unavailable'}</div>
      </button>
    })}</div>
    <div className="pulse-footer"><span>{error?(pulse?'Refresh failed; showing previous observations.':error):pulse?`Retrieved ${new Date(pulse.retrieved_at).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})} · Yahoo Finance`:'Fetching market indicators…'}</span><span>Change vs. previous close · not live quotes</span></div>
  </section>
}

export function QuotePanel({symbol,history,onAnalyze}:{symbol:string;history:History|null;onAnalyze:()=>void}){
  const benchmark=benchmarkOf(symbol),rows=history?.prices??[],last=rows.at(-1),previous=rows.at(-2)
  const change=last&&previous?(last.close/previous.close-1)*100:null
  const values=rows.map(p=>p.close),currency=benchmark?.unit==='USD'?'USD':undefined
  return <aside className="terminal-panel quote-panel">
    <h2>{benchmark?'About this benchmark':'Price overview'}</h2>
    {benchmark&&<><h3>{benchmark.name}</h3><p>{benchmark.description}.</p></>}
    <dl className="quote-stats">
      <div><dt>Daily change</dt><dd className={tone(change)}>{percent(change)}</dd></div>
      <div><dt>1-year high</dt><dd>{rows.length?money(Math.max(...values),currency):'—'}{benchmark?.unit==='points'&&rows.length?' pts':''}</dd></div>
      <div><dt>1-year low</dt><dd>{rows.length?money(Math.min(...values),currency):'—'}{benchmark?.unit==='points'&&rows.length?' pts':''}</dd></div>
      <div><dt>Observations</dt><dd>{format(rows.length,0)}</dd></div>
    </dl>
    {benchmark?<p className="quote-note">{symbol==='VIX'?'Index levels and changes are not investment returns.':'ETF price changes do not include distributions.'} Stock ratings are not available for benchmarks.</p>:<><p className="quote-note">Review fundamentals, analyst estimates, news and the research score.</p><button type="button" className="small-primary" onClick={onAnalyze}><ChartNoAxesCombined size={15}/> Research {symbol}</button></>}
  </aside>
}
