import {useMemo,useState,useEffect,useRef} from 'react'
import type {FormEvent} from 'react'
import {Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis,YAxis} from 'recharts'
import {ChartNoAxesCombined, LoaderCircle, Plus, X, Search, Info} from 'lucide-react'
import type {History,Price} from './types'
import {dateLabel,format,money,percent,tone,getJson,validTicker} from './researchUi'

import {historyPath} from './MarketPulse'

const ranges=['1W','1M','3M','6M','1Y'] as const
type Range=typeof ranges[number]
const averages=[{key:'sma20',period:20,color:'#ba7843'},{key:'sma50',period:50,color:'#7182c1'},{key:'sma200',period:200,color:'#8b7b97'}] as const
type Average=typeof averages[number]['key']
type Point=Price&Record<Average,number|null>&{relative?:number;comparison?:number;compareClose?:number;drawdown?:number}

export function withMovingAverages(rows:Price[]):Point[]{
  return rows.map((p,i)=>{
    const average=(period:number)=>i+1<period?null:rows.slice(i-period+1,i+1).reduce((total,item)=>total+item.close,0)/period
    return {...p,sma20:average(20),sma50:average(50),sma200:average(200)}
  })
}

export default function MarketChart({history,loading,error,currency,symbol,quickView=false}:{history:History|null;loading:boolean;error:string;currency?:string;symbol:string;quickView?:boolean}){
  const [range,setRange]=useState<Range>('1Y')
  const [mode,setMode]=useState<'price'|'return'|'drawdown'>('price')
  const [overlays,setOverlays]=useState<Average[]>(quickView?[]:['sma50'])
  const [compareOpen,setCompareOpen]=useState(false)
  const [compareTicker,setCompareTicker]=useState('SPY')
  const [comp,setComp]=useState<History|null>(null)
  const [compareLoading,setCompareLoading]=useState(false)
  const [compareError,setCompareError]=useState('')
  const abort=useRef<AbortController|null>(null)
  useEffect(()=>()=>abort.current?.abort(),[])
  const full=useMemo(()=>withMovingAverages(history?.prices??[]),[history])
  const rows=useMemo(()=>{
    if(!full.length||range==='1Y')return full
    const cutoff=new Date(full[full.length-1].date+'T12:00:00')
    if(range==='1W')cutoff.setDate(cutoff.getDate()-7)
    else cutoff.setMonth(cutoff.getMonth()-Number(range[0]))
    return full.filter(row=>new Date(row.date+'T12:00:00')>=cutoff)
  },[full,range])
  const points=useMemo<Point[]>(()=>{
    if(!rows.length)return []
    if(comp&&mode==='return'){
      const other=new Map(comp.prices.map(p=>[p.date,p.close]))
      const common=rows.filter(p=>other.has(p.date))
      if(!common.length)return []
      const base=common[0].close, baseOther=other.get(common[0].date)!
      return common.map(p=>({...p,relative:(p.close/base-1)*100,comparison:(other.get(p.date)!/baseOther-1)*100,compareClose:other.get(p.date)}))
    }
    let peak=rows[0].close
    return rows.map(p=>{peak=Math.max(peak,p.close);return {...p,relative:(p.close/rows[0].close-1)*100,drawdown:(p.close/peak-1)*100}})
  },[rows,comp,mode])
  const first=points[0],last=points.at(-1)
  const change=first&&last?(last.close/first.close-1)*100:null
  const color=change!=null&&change<0?'#b45448':'#337b40'
  const compareColor='#b6783d'
  const hasCompare=Boolean(comp&&mode==='return')
  async function compare(e:FormEvent){
    e.preventDefault()
    if(compareLoading)return
    const target=compareTicker.trim().toUpperCase()
    if(!validTicker(target)||target===symbol){setCompareError('Choose a different valid ticker.');return}
    if(target==='VIX'||symbol==='VIX'){setCompareError('VIX is a volatility index, not an investment return comparison.');return}
    const controller=new AbortController();abort.current=controller
    setCompareLoading(true);setCompareError('')
    try{
      const value=await getJson<History>(historyPath(target),'GET',controller.signal)
      if(!controller.signal.aborted){setComp(value);setMode('return');setCompareOpen(false)}
    }catch(e){if(!controller.signal.aborted)setCompareError(e instanceof Error?e.message:'Comparison unavailable.')}
    finally{if(!controller.signal.aborted)setCompareLoading(false)}
  }
  function clearCompare(){abort.current?.abort();setCompareLoading(false);setComp(null);setCompareError('');setCompareOpen(false);setMode('price')}
  const metricKey=mode==='price'?'close':mode==='return'?'relative':'drawdown'
  return <section className="terminal-panel chart-panel" aria-label="Historical chart">
    <div className="chart-header">
      <div><h2>{symbol==='VIX'?'Volatility index history':'Price & performance'}</h2><p>{symbol==='VIX'?'Daily index observations · points':'Daily provider closes · not total returns'}</p></div>
      <div className="segmented" aria-label="Chart date range">{ranges.map(r=><button type="button" key={r} aria-pressed={range===r} className={range===r?'on':''} onClick={()=>setRange(r)}>{r}</button>)}</div>
    </div>
    <div className="chart-toolbar">
      <div className="screen-switch" aria-label="Chart measure">
        {(['price','return','drawdown'] as const).map(m=><button key={m} type="button" className={mode===m?'on':''} aria-pressed={mode===m} onClick={()=>setMode(m)}>{m==='return'?(symbol==='VIX'?'Change %':'Return %'):m==='drawdown'?'Drawdown':'Price'}</button>)}
      </div>
      <button className="outline-button" type="button" disabled={!rows.length||compareLoading||symbol==='VIX'} onClick={()=>setCompareOpen(v=>!v)}><Plus size={15}/> Compare</button>
    </div>
    {compareOpen&&<form className="compare-form" onSubmit={compare}><label><Search size={15}/><input aria-label="Comparison ticker" value={compareTicker} onChange={e=>setCompareTicker(e.target.value.toUpperCase())} maxLength={15} placeholder="SPY"/></label><button className="small-primary" type="submit" disabled={compareLoading}>{compareLoading?'Loading…':'Compare'}</button><button className="icon-button" aria-label="Close comparison" type="button" onClick={()=>setCompareOpen(false)}><X size={16}/></button></form>}
    {compareError&&<p className="inline-error" role="alert">{compareError}</p>}
    {comp&&<div className="comparison-chip"><i style={{background:compareColor}}/>{comp.symbol} comparison {mode!=='return'&&<small>shown in Return % mode</small>}<button type="button" className="icon-button" aria-label="Remove comparison" onClick={clearCompare}><X size={14}/></button></div>}
    {mode==='price'&&<div className="overlay-toolbar"><span>Moving averages</span>{averages.map(a=><button type="button" key={a.key} className={overlays.includes(a.key)?'overlay-selected':''} aria-pressed={overlays.includes(a.key)} onClick={()=>setOverlays(prev=>prev.includes(a.key)?prev.filter(k=>k!==a.key):[...prev,a.key])}><i style={{background:a.color}}/>SMA {a.period}</button>)}</div>}
    {points.length&&first&&last?<div className="chart-data">
      <div className="price-summary"><div><span>{mode==='price'?'Latest close':mode==='drawdown'?'Drawdown from range high':symbol==='VIX'?'Displayed change':'Displayed return'}</span><strong>{mode==='price'?money(last.close,currency):percent(last[metricKey])}</strong></div><div className="price-changes">{mode!=='return'&&<span className={tone(change)}>{percent(change)} <small>{range} {symbol==='VIX'?'change':'return'}</small></span>}{hasCompare&&<span style={{color:compareColor}}>{comp?.symbol} {percent(last.comparison)}</span>}</div></div>
      <div className="chart-canvas"><ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={points} margin={{top:8,right:7,left:0,bottom:0}}>
          <defs><linearGradient id="terminal-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={color} stopOpacity={.14}/><stop offset="100%" stopColor={color} stopOpacity={.015}/></linearGradient></defs>
          <CartesianGrid stroke="#e9e9e3" vertical={false} strokeDasharray="3 4"/>
          <XAxis dataKey="date" tick={{fontSize:11,fill:'#838981'}} tickLine={false} axisLine={false} minTickGap={34} tickFormatter={d=>dateLabel(d,false)}/>
          <YAxis orientation="right" domain={['auto','auto']} width={53} axisLine={false} tickLine={false} tick={{fontSize:11,fill:'#838981'}} tickFormatter={v=>mode==='price'?format(v,0):`${format(v,0)}%`}/>
          <Tooltip cursor={{stroke:'#929e96',strokeDasharray:'4 3'}} content={({active,payload})=>{
            const point=payload?.[0]?.payload as Point|undefined
            if(!active||!point)return null
            return <div className="chart-tooltip"><span>{dateLabel(point.date)}</span><strong>{symbol} · {mode==='price'?money(point.close,currency):percent(point[metricKey])}</strong>{hasCompare&&<span style={{color:compareColor}}>{comp?.symbol} · {percent(point.comparison)}</span>}{mode==='price'&&averages.filter(a=>overlays.includes(a.key)).map(a=><span key={a.key} style={{color:a.color}}>SMA {a.period} · {money(point[a.key],currency)}</span>)}</div>
          }}/>
          <Area type="linear" dataKey={metricKey} name={symbol} stroke={mode==='drawdown'?'#bc6155':color} strokeWidth={2} fill="url(#terminal-fill)" isAnimationActive={false} dot={false} activeDot={{r:4}}/>
          {mode==='price'&&averages.filter(a=>overlays.includes(a.key)).map(a=><Line key={a.key} dataKey={a.key} stroke={a.color} strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls={false}/>)}
          {hasCompare&&<Line dataKey="comparison" name={comp?.symbol} stroke={compareColor} strokeWidth={2} dot={false} isAnimationActive={false}/>}
        </ComposedChart>
      </ResponsiveContainer></div>
      <div className="chart-footer"><span>{dateLabel(first.date)} – {dateLabel(last.date)}</span><span>{points.length} {hasCompare?'common trading dates':'observations'} · {hasCompare?'Rebased to first common close':mode==='drawdown'?'Peak since selected range start':'Yahoo Finance via yfinance'}</span></div>
    </div>:<div className="chart-placeholder">{loading?<LoaderCircle className="spin" size={29}/>:<ChartNoAxesCombined size={32}/>}<h3>{loading?'Retrieving daily prices':rows.length?'No overlapping comparison dates':'No chart yet'}</h3><p>{error|| (rows.length?'Change the range or remove the comparison.':'Choose a benchmark or view a ticker chart.')}</p></div>}
    {mode==='price'&&overlays.length>0&&rows.length>0&&<div className="chart-note"><Info size={13}/> Averages use trading observations in the downloaded one-year history; unavailable windows are left blank.</div>}
  </section>
}
