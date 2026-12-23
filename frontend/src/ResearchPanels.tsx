import {useMemo,useState} from 'react'
import {ArrowRight,ArrowUpRight,ArrowDownRight,AlertTriangle,Check,ExternalLink,Search,BookOpen,ChevronRight} from 'lucide-react'
import type {Evidence,Research,Technical} from './types'
import {categories,component,format,percent,compact,money,tone,titleCase,dateLabel,safeUrl} from './researchUi'
import type {Category} from './researchUi'

const categoryLabels:Record<Category,string>={technical:'Technical analysis',fundamentals:'Fundamental analysis',analysts:'Analyst consensus',sentiment:'Market sentiment'}
export function ScoreInspector({result,loading,onEvidence}:{result:Research|null;loading:boolean;onEvidence:(id?:string)=>void}){
  const [selected,setSelected]=useState<Category>('technical')
  const current=component(result,selected)
  const ready=categories.filter(([k])=>component(result,k)?.score!=null).length
  const coverage=categories.reduce((n,[k,_,w])=>n+(component(result,k)?.score!=null?(result?.weights[k]??w):0),0)
  const score=result?.score
  const threshold=result?.buy_threshold??7.5
  return <aside className="terminal-panel inspector">
    <div className="inspector-heading"><h2>Research rating</h2><span>{result?.horizon??'6–12 months'}</span></div>
    <div className="verdict-line"><strong>{score==null?'—':format(score)}</strong><span>/10</span><span className={`verdict-tag ${result?.rating==='BUY'?'good':result?.rating==='NO_BUY'?'bad':'neutral'}`}>{loading?'Analyzing':result?.rating==='NO_BUY'?'NO BUY':result?.rating==='BUY'?'BUY':result?'WITHHELD':'PENDING'}</span></div>
    <div className="score-track" role="img" aria-label={`Research score ${score??'unavailable'} out of 10. Threshold ${threshold}.`}>
      <div className="score-fill" style={{width:`${score==null?0:score*10}%`,background:result?.rating==='NO_BUY'?'#ba6f52':'#337b40'}}/><span className="score-marker" style={{left:`${threshold*10}%`}}/>
    </div>
    <div className="score-track-label"><span>0</span><span style={{left:`${threshold*10}%`}}>BUY threshold {threshold}</span><span>10</span></div>
    <p className="verdict-reason">{result?.rating_reasons[0]??(loading?'Calculating the research categories…':'Run research to calculate the experimental rating.')}</p>
    <div className="inspector-details"><span>Evidence coverage <b>{result?`${ready}/4 categories`:'—'}</b></span><span>Score coverage <b>{result?`${Math.round(coverage*100)}%`:'—'}</b></span><span>Risk assessment <b className={result?.assessment?.risk==='high'?'negative':''}>{result?.assessment?.risk?titleCase(result.assessment.risk):'—'}</b></span></div>
    <div className="score-rows" aria-label="Inspect scoring categories">
      <div className="score-rows-header"><span>Score contribution</span><span>Score / 10</span></div>
      {categories.map(([key,name,w])=>{
        const item=component(result,key),weight=result?.weights[key]??w
        return <button key={key} type="button" onClick={()=>setSelected(key)} className={`score-row ${selected===key?'active':''}`} aria-pressed={selected===key}>
          <div><strong>{name}</strong><small>{Math.round(weight*100)}% weight {item?.score==null?'· not scored':`· +${format(item.score*weight)} pts`}</small><div className="mini-meter"><span style={{width:`${(item?.score??0)*10}%`,background:item?.score!=null&&item.score<5?'#ba7843':'#337b40'}}/></div></div><b>{format(item?.score)}</b><ChevronRight size={15}/>
        </button>
      })}
    </div>
    <div className="rationale-box"><h3>{categoryLabels[selected]}</h3><p>{current?.rationale??'No category assessment available yet.'}</p>{current&&current.evidence_ids.length>0&&<div className="citation-buttons">{current.evidence_ids.map(id=><button type="button" key={id} onClick={()=>onEvidence(id)}>{id} <ArrowUpRight size={12}/></button>)}</div>}</div>
    <button type="button" className="text-button inspect-link" onClick={()=>onEvidence()}>View sources <ArrowRight size={15}/></button>
    <div className="disclaimer-line">Experimental score, not a probability of return.</div>
  </aside>
}

export function SignalSummary({technical,currency,periodReturn}:{technical?:Technical;currency?:string;periodReturn?:number|null}){
  const change=technical?.period_return_pct??periodReturn
  const rsi=technical?.rsi_14
  const items=[
    {title:'1Y return',value:percent(change),hint:'Price change',className:tone(change)},
    {title:'RSI 14',value:format(rsi,1),hint:rsi==null?'Momentum':rsi>70?'Above 70':rsi<30?'Below 30':'30–70 range'},
    {title:'MACD histogram',value:format(technical?.macd_histogram,2),hint:technical?.macd_histogram==null?'Momentum':technical.macd_histogram>0?'Positive':technical.macd_histogram<0?'Negative':'Flat',className:tone(technical?.macd_histogram)},
    {title:'Annualized volatility',value:technical?.annualized_volatility_pct==null?'—':`${format(technical.annualized_volatility_pct,1)}%`,hint:'Historical daily returns'},
  ]
  return <div className="signal-summary">{items.map(item=><div key={item.title}><span>{item.title}</span><strong className={item.className||''}>{item.value}</strong><small>{item.hint}</small></div>)}<div><span>SMA 200</span><strong>{money(technical?.sma_200,currency)}</strong><small>Long-term trend</small></div></div>
}

function CitationText({text,onEvidence}:{text:string;onEvidence:(id?:string)=>void}){
  return <>{text.split(/(\[(?:TECH|FUND|ANALYST|MARKET|NEWS\d+)\])/g).map((s,i)=>/^\[/.test(s)&&/^\[(?:TECH|FUND|ANALYST|MARKET|NEWS\d+)\]$/.test(s)?<button key={i} type="button" className="inline-cite" onClick={()=>onEvidence(s.slice(1,-1))}>{s.slice(1,-1)}</button>:<span key={i}>{s}</span>)}</>
}

export function Thesis({result,onEvidence}:{result:Research|null;onEvidence:(id?:string)=>void}){
  const a=result?.assessment
  const sections=[{name:'Favorable evidence',text:a?.bull_case,color:'positive',Icon:ArrowUpRight},{name:'Adverse evidence',text:a?.bear_case,color:'negative',Icon:ArrowDownRight}]
  return <section className="terminal-panel thesis"><div className="panel-head"><h2>Bull & bear case</h2></div>
    {a?<><div className="thesis-columns">{sections.map(s=><div key={s.name}><h3 className={s.color}><s.Icon size={16}/>{s.name}</h3><p><CitationText text={s.text??''} onEvidence={onEvidence}/></p></div>)}</div><div className="risk-line"><AlertTriangle size={16}/><span><CitationText text={a.risk_summary} onEvidence={onEvidence}/></span></div>
    <details className="limitations"><summary>Uncertainties & limitations</summary><ul>{a.uncertainties.map((v,i)=><li key={i}>{v}</li>)}</ul></details></>:<div className="panel-empty">{result?'A complete bull and bear case requires all research categories. Available category reasoning is still visible.':'Research findings will appear here after analysis.'}</div>}
  </section>
}
const analystKinds=[['strongBuy','Strong buy','#337b40'],['buy','Buy','#83b45f'],['hold','Hold','#b8b9ac'],['sell','Sell','#cf966b'],['strongSell','Strong sell','#b85e50']] as const
export function Analysts({result,currency}:{result:Research|null;currency?:string}){
  const a=result?.quantitative_facts?.analysts
  const counts=a?.counts
  const current=(a as {current?:number}|undefined)?.current
  const targets=result?.evidence.find(e=>e.id==='ANALYST')?.data.targets as Record<string,unknown>|undefined
  const low=typeof targets?.low==='number'?targets.low:null,high=typeof targets?.high==='number'?targets.high:null,mean=a?.mean_target
  const validRange=low!=null&&high!=null&&high>low
  const domainLow=validRange?Math.min(low!,typeof current==='number'?current:low!,typeof mean==='number'?mean:low!):0
  const domainHigh=validRange?Math.max(high!,typeof current==='number'?current:high!,typeof mean==='number'?mean:high!):1
  const scale=(v:number)=>validRange?100*(v-domainLow)/(domainHigh-domainLow):0
  return <section className="terminal-panel analysts"><div className="panel-head"><h2>Analyst consensus</h2><span>{a?.total==null?'No ratings':`${a.total} ratings`}</span></div>
    <div className="analyst-stats"><div><span>Positive recommendations</span><strong>{a?.positive_share_pct==null?'—':`${format(a.positive_share_pct,1)}%`}</strong></div><div><span>Mean target</span><strong>{money(mean,currency)}</strong></div><div><span>Implied target gap</span><strong className={tone(a?.mean_target_upside_pct)}>{percent(a?.mean_target_upside_pct)}</strong></div></div>
    <div className="analyst-distribution" aria-label="Analyst recommendation distribution">{a?.total?analystKinds.map(([key,name,color])=><span key={key} style={{background:color,width:`${(counts?.[key]??0)/a.total!*100}%`}} title={`${name}: ${counts?.[key]??0}`}/>):null}</div>
    <div className="analyst-key">{analystKinds.map(([key,name,color])=><span key={key}><i style={{background:color}}/>{name} <b>{counts?.[key]??'—'}</b></span>)}</div>
    {validRange&&<div className="target-range"><div><b>Reported analyst target range</b><span>{money(low,currency)} – {money(high,currency)}</span></div><div className="target-track"><span className="target-band" style={{left:`${scale(low!)}%`,width:`${scale(high!)-scale(low!)}%`}}/>{typeof mean==='number'&&<i className="target-mean" style={{left:`${scale(mean)}%`}} title={`Mean target ${money(mean,currency)}`}/>} {typeof current==='number'&&<i className="target-current" style={{left:`${scale(current)}%`}} title={`Provider current price ${money(current,currency)}`}/>}</div><div className="target-key"><span><i className="target-band-key"/>Target range</span><span><i className="target-mean"/>Mean target</span><span><i className="target-current"/>Reported price {money(current,currency)}</span></div></div>}
    <p className="disclaimer-line">Provider targets are forecasts; target dates may be unavailable.</p>
  </section>
}
const financialFields=[
  ['marketCap','Market capitalization','compact'],['totalRevenue','Revenue','compact'],
  ['revenueGrowth','Revenue growth','percent'],['profitMargins','Profit margin','percent'],
  ['operatingMargins','Operating margin','percent'],['freeCashflow','Free cash flow','compact'],
  ['totalCash','Total cash','compact'],['totalDebt','Total debt','compact'],
  ['trailingPE','Trailing P/E','ratio'],['forwardPE','Forward P/E','ratio'],
  ['priceToSalesTrailing12Months','Price / sales','ratio'],['priceToBook','Price / book','ratio'],
  ['returnOnEquity','Return on equity','percent'],['earningsGrowth','Earnings growth','percent']
] as const
export function Financials({result,onEvidence}:{result:Research|null;onEvidence:(id?:string)=>void}){
  const fund=result?.evidence.find(e=>e.id==='FUND')
  const raw=fund?.data.metrics as Record<string,unknown>|undefined
  const facts=(result?.quantitative_facts as {fundamentals?:Record<string,unknown>}|undefined)?.fundamentals
  const calculated=facts?.reported_metrics as Record<string,unknown>|undefined
  const components=facts?.component_scores as Record<string,number>|undefined
  const weights=facts?.component_weights as Record<string,number>|undefined
  const currency=typeof fund?.data.currency==='string'?fund.data.currency:undefined
  const marketCurrency=typeof fund?.data.market_currency==='string'?fund.data.market_currency:currency
  return <div className="financial-layout"><section className="terminal-panel financial-table"><div className="panel-head"><div><h2>Reported financial metrics</h2><p>Provider snapshot · {fund?dateLabel(fund.retrieved_on):'Not retrieved'}</p></div><button type="button" className="outline-button" onClick={()=>onEvidence('FUND')}>Source <ArrowUpRight size={14}/></button></div>
    <div className="table-wrap"><table><thead><tr><th>Financial metric</th><th>Reported value</th><th>Availability</th></tr></thead><tbody>{financialFields.map(([key,name,kind])=>{
      const v=calculated?.[key]??raw?.[key],available=typeof v==='number'&&Number.isFinite(v)
      const displayed=kind==='compact'?compact(v,key==='marketCap'?marketCurrency:currency):kind==='percent'?typeof v==='number'?percent(v*100,2):'—':available?`${format(v)}×`:'—'
      return <tr key={key}><td>{name}</td><td className="numeric">{displayed}</td><td><span className={available?'status-text positive':'status-text muted'}>{available?<Check size={13}/>:null}{available?'Reported':'Unavailable'}</span></td></tr>
    })}</tbody></table></div><p className="disclaimer-line">Reporting currency {currency??'not supplied'}. Missing values are not treated as zero.</p>
    </section><div className="financial-aside"><section className="terminal-panel"><div className="panel-head"><h2>Fundamental scoring</h2><span>{format(component(result,'fundamentals')?.score)}/10</span></div>
    <div className="financial-basis"><span>Model profile</span><strong>{typeof facts?.fundamental_profile==='string'?titleCase(facts.fundamental_profile):'—'}</strong><span>Valuation metric</span><strong>{typeof facts?.valuation_basis==='string'?facts.valuation_basis:'—'}</strong></div>
    {components&&<div className="score-components">{Object.entries(components).map(([key,value])=><div key={key}><span>{titleCase(key)} <small>{weights?.[key]!=null?`${Math.round(weights[key]*100)}% weight`:''}</small></span><b>{format(value)}/10</b></div>)}</div>}
    <p className="rationale-box">{component(result,'fundamentals')?.rationale??'Fundamental assessment unavailable.'}</p></section><Analysts result={result} currency={marketCurrency}/></div></div>
}

type Filter='all'|'positive'|'negative'|'neutral'|'mixed'|'uncertain'|'unclassified'|'fundamentals'|'analysts'|'benchmark'|'technical'
export function EvidenceDesk({result,selectedId,onSelect}:{result:Research|null;selectedId:string;onSelect:(id:string)=>void}){
  const [filter,setFilter]=useState<Filter>('all')
  const [query,setQuery]=useState('')
  const all=result?.evidence??[]
  const labels=useMemo(()=>new Map(result?.quantitative_facts?.sentiment?.news_labels?.map(v=>[v.id,v.sentiment])),[result])
  const news=all.filter(e=>e.id.startsWith('NEWS'))
  const matches=(e:Evidence)=>!query.trim()||`${e.title} ${e.id} ${String(e.data.publisher??'')} ${String(e.data.summary??'')}`.toLowerCase().includes(query.trim().toLowerCase())
  const visible=all.filter(e=>matches(e)&&(filter==='all'||filter==='fundamentals'&&e.id==='FUND'||filter==='analysts'&&e.id==='ANALYST'||filter==='benchmark'&&e.id==='MARKET'||e.id.startsWith('NEWS')&&(labels.get(e.id)??'unclassified')===filter))
  const selected=all.find(e=>e.id===selectedId)
  const newsFilters=['positive','negative','neutral','mixed','uncertain','unclassified'] as const
  return <div className="evidence-desk"><section className="terminal-panel evidence-list">
      <div className="panel-head"><div><h2>Sources</h2><p>{news.length} headlines · {all.length} total external sources</p></div><label className="evidence-search"><Search size={15}/><input aria-label="Search evidence" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search sources"/></label></div>
      <div className="filter-row"><button type="button" onClick={()=>setFilter('all')} className={filter==='all'?'on':''}>All</button>{newsFilters.map(k=><button type="button" key={k} className={filter===k?'on':''} onClick={()=>setFilter(k)}>{titleCase(k)} <b>{news.filter(e=>(labels.get(e.id)??'unclassified')===k).length}</b></button>)}</div>
      <div className="filter-row secondary-filters">{(['fundamentals','analysts','benchmark','technical'] as const).map(k=><button type="button" key={k} className={filter===k?'on':''} onClick={()=>{setFilter(k);if(k==='technical')onSelect('TECH')}}>{titleCase(k)}</button>)}</div>
      {filter==='technical'?<button className="source-row" type="button" onClick={()=>onSelect('TECH')}><div><strong>Technical calculation</strong><span>TECH · historical closes</span></div><ChevronRight size={17}/></button>:visible.length?visible.map(e=><button className={`source-row ${selectedId===e.id?'selected':''}`} key={e.id} type="button" onClick={()=>onSelect(e.id)}><div><span>{e.id} · {e.id.startsWith('NEWS')?String(e.data.publisher??'Publisher unavailable'):titleCase(e.category)} · {dateLabel(String(e.data.published??e.retrieved_on))}</span><strong>{e.title}</strong></div>{e.id.startsWith('NEWS')&&<span className={`sentiment-tag ${labels.get(e.id)??'unclassified'}`}>{titleCase(labels.get(e.id)??'Unclassified')}</span>}<ChevronRight size={16}/></button>):<div className="panel-empty">No matching evidence.</div>}
    </section><section className="terminal-panel evidence-inspector"><div className="panel-head"><h2>Source details</h2><span>{selectedId||'Select a source'}</span></div>
      {selectedId==='TECH'?<><h3>Historical technical calculation</h3><p>Derived from the reported price window. Moving averages and other indicators are computed in the backend.</p><dl className="source-facts">{Object.entries(result?.technical??{}).filter(([k,v])=>k!=='note'&&typeof v==='number').map(([k,v])=><div key={k}><dt>{titleCase(k)}</dt><dd>{format(v)}</dd></div>)}</dl></>:selected?<><h3>{selected.title}</h3><p className="source-meta">Retrieved {dateLabel(selected.retrieved_on)} · {titleCase(selected.category)}</p>{selected.id.startsWith('NEWS')&&<span className={`sentiment-tag ${labels.get(selected.id)??'unclassified'}`}>{titleCase(labels.get(selected.id)??'Unclassified')}</span>}<p>{typeof selected.data.summary==='string'&&selected.data.summary?selected.data.summary:typeof selected.data.note==='string'?selected.data.note:'Review the original source and the recorded fields below.'}</p>
      {selected.id.startsWith('NEWS')&&<p className="disclaimer-line">Headline-level sentiment only. Source accuracy has not been independently verified.</p>}
      {safeUrl(selected.url)&&<a className="outline-button source-link" href={safeUrl(selected.url)} target="_blank" rel="noreferrer">Open original source <ExternalLink size={14}/></a>}
      <details className="raw-record"><summary>View recorded source data</summary><pre>{JSON.stringify(selected.data,null,2)}</pre></details></>:<div className="panel-empty"><BookOpen size={23}/> Choose a source to inspect the original evidence and its recorded fields.</div>}
    </section></div>
}
