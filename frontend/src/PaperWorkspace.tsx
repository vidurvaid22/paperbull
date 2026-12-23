import {useEffect,useState} from 'react'
import type {FormEvent} from 'react'
import {Area,AreaChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts'
import {ArrowDownLeft,ArrowUpRight,CheckCircle2,ChevronRight,Clock3,RefreshCw,Wallet,TriangleAlert} from 'lucide-react'
import {format,getJson,money,percent,tone,validTicker} from './researchUi'
import {periods,performanceData,observationLabel} from './paperUi'
import type {PaperPeriod,Snapshot} from './paperUi'

type Position={symbol:string;quantity:number;basis_cents:number;mark_cents:number;as_of:string;marked_at:string;market_value_cents:number;unrealized_cents:number;stale:boolean}
type Order={id:number;quote_id:string;symbol:string;side:'buy'|'sell';quantity:number;price_cents:number;notional_cents:number;realized_cents:number;as_of:string;filled_at:string}
type Account={starting_cash_cents:number;cash_cents:number;equity_cents:number;total_pnl_cents:number;realized_cents:number;unrealized_cents:number;positions:Position[];orders:Order[];history:Snapshot[];source:string;simulation:boolean;day_pnl_cents:number|null;last_snapshot_at:string|null}
type Quote={id:string;symbol:string;price_cents:number;as_of:string;created_at:string;expires_at:string}
const usd=(cents:number|undefined)=>money(cents==null?null:cents/100,'USD')
const signed=(cents:number|undefined)=>cents==null?'—':(cents>0?'+':'')+usd(cents)
const timestamp=(s:string)=>new Date(s).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})
const message=(e:unknown)=>e instanceof Error?e.message:'Request failed.'
class UncertainOrderError extends Error {}
async function orderRequest(quoteId:string, side:'buy'|'sell', quantity:number){
  const response=await fetch('/api/v1/paper/orders',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({quote_id:quoteId,side,quantity})})
  if(response.status>=500)throw new UncertainOrderError('Server outcome unknown.')
  if(!response.ok){let detail='';try{const body=await response.json();if(typeof body.detail==='string')detail=body.detail}catch{/* no JSON */}throw new Error(detail||`Order request failed (HTTP ${response.status}).`)}
  try{return await response.json() as {order:Order;portfolio:Account;replayed:boolean}}catch{throw new UncertainOrderError('Response unreadable.')}
}

export default function PaperWorkspace({initialSymbol}:{initialSymbol:string}){
  const [account,setAccount]=useState<Account|null>(null)
  const [symbol,setSymbol]=useState(initialSymbol==='VIX'?'':initialSymbol)
  const [side,setSide]=useState<'buy'|'sell'>('buy')
  const [shares,setShares]=useState('1')
  const [quote,setQuote]=useState<Quote|null>(null)
  const [now,setNow]=useState(Date.now())
  const [operation,setOperation]=useState<'load'|'quote'|'order'|'refresh'|null>('load')
  const [error,setError]=useState('')
  const [period,setPeriod]=useState<PaperPeriod>('ALL')
  const [pollError,setPollError]=useState(false)
  const [notice,setNotice]=useState('')
  const [review,setReview]=useState(false)
  const [retryOrder,setRetryOrder]=useState<{quoteId:string;side:'buy'|'sell';qty:number}|null>(null)
  const busy=operation!==null
  useEffect(()=>{
    let alive=true
    getJson<Account>('/api/v1/paper/portfolio').then(v=>{if(alive)setAccount(v)}).catch(e=>{if(alive)setError(message(e))}).finally(()=>{if(alive)setOperation(null)})
    return ()=>{alive=false}
  },[])
  useEffect(()=>{const t=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(t)},[])
  // Backend records marks whether this tab is open or not. Fetch the saved
  // latest values without overlapping order/quote actions.
  useEffect(()=>{
    if(operation!==null||retryOrder)return
    const controller=new AbortController()
    let pending=false
    const read=async()=>{
      if(pending||controller.signal.aborted)return
      pending=true
      try{
        const data=await getJson<Account>('/api/v1/paper/portfolio','GET',controller.signal)
        if(!controller.signal.aborted){setAccount(data);setPollError(false)}
      }catch{if(!controller.signal.aborted)setPollError(true)}
      finally{pending=false}
    }
    const timer=window.setInterval(()=>void read(),10000)
    return()=>{controller.abort();window.clearInterval(timer)}
  },[operation,retryOrder])
  const qty=Number(shares)
  const validQty=Number.isInteger(qty)&&qty>=1&&qty<=1000000
  const remaining=quote?Math.max(0,Math.ceil((new Date(quote.expires_at).getTime()-now)/1000)):0
  const matched=quote?.symbol===symbol.trim().toUpperCase()
  const cost=quote&&validQty&&matched?quote.price_cents*qty:null
  const position=account?.positions.find(p=>p.symbol===symbol.trim().toUpperCase())
  const availableShares=position?.quantity??0
  const canOrder=Boolean(account&&quote&&matched&&remaining>0&&cost!==null&&(side==='buy'?cost<=account.cash_cents:qty<=availableShares))
  const valueReturn=account?account.total_pnl_cents/account.starting_cash_cents*100:null
  const invested=account?account.equity_cents-account.cash_cents:0

  function choose(s:string,newSide:'buy'|'sell'='buy'){
    if(busy||retryOrder)return
    setSymbol(s);setSide(newSide);setQuote(null);setReview(false);setError('');setNotice('')
  }
  async function fetchQuote(event:FormEvent){
    event.preventDefault()
    if(busy||retryOrder)return
    const target=symbol.trim().toUpperCase()
    if(!validTicker(target)||target==='VIX'){setError('Enter a USD stock or ETF ticker. VIX is an index.');return}
    setSymbol(target);setOperation('quote');setQuote(null);setReview(false);setError('');setNotice('')
    try{const result=await getJson<Quote>(`/api/v1/paper/quotes/${encodeURIComponent(target)}`,'POST');setQuote(result);setNow(Date.now())}
    catch(e){setError(message(e))}
    finally{setOperation(null)}
  }
  async function submit(){
    if(busy||(!retryOrder&&(!canOrder||!review||!quote)))return
    const submitted=retryOrder??{quoteId:quote!.id,side,qty}
    setOperation('order');setError('');setNotice('')
    try{
      const r=await orderRequest(submitted.quoteId,submitted.side,submitted.qty)
      setAccount(r.portfolio);setNotice(`Simulated ${r.order.side} filled: ${r.order.quantity} ${r.order.symbol} at ${usd(r.order.price_cents)} per share.`);setReview(false);setQuote(null);setRetryOrder(null)
    }catch(e){
      // Preserve exact request for safe idempotent replay if transport failed.
      // A definitive server rejection can be corrected normally.
      if(e instanceof TypeError||e instanceof UncertainOrderError){setRetryOrder(submitted);setError('Connection interrupted. Retry the same order to check its outcome without duplicating it.')}
      else{setError(message(e));setRetryOrder(null);setReview(false)}
    }finally{setOperation(null)}
  }
  async function refresh(){
    if(busy||retryOrder)return
    setOperation('refresh');setError('');setNotice('')
    try{
      const r=await getJson<{portfolio:Account;unavailable:string[];already_refreshing?:boolean}>('/api/v1/paper/refresh','POST')
      setAccount(r.portfolio);setNotice(r.already_refreshing?'A price refresh is already running.':r.unavailable.length?`Could not update ${r.unavailable.join(', ')}. Showing their last stored prices.`:'Portfolio updated from available intraday observations.')
    }catch(e){setError(message(e))}
    finally{setOperation(null)}
  }
  const chart=performanceData(account?.history??[],period)
  const locked=busy||Boolean(retryOrder)
  return <section className="paper-workspace" aria-label="Paper trading workspace">
    <header className="paper-heading">
      <div className="paper-heading-title"><div><h1>Paper trading</h1><p>Virtual funds · Auto-refresh during market hours</p></div></div>
      <button type="button" className="outline-button" disabled={locked} onClick={()=>void refresh()}><RefreshCw size={15} className={operation==='refresh'?'spin':''}/> Refresh prices</button>
    </header>
    {error&&<div className="status-banner error" role="alert"><TriangleAlert size={17}/><div><strong>Paper account notice</strong><span>{error}</span></div></div>}
    {pollError&&<div className="status-banner caution" role="status">Could not retrieve latest portfolio. Showing saved prices.</div>}
    {notice&&<div className="status-banner" role="status"><CheckCircle2 size={17}/><div><span>{notice}</span></div></div>}
    <div className="paper-summary">
      <div className="paper-value"><span>Account value</span><strong>{usd(account?.equity_cents)}</strong><div className={tone(account?.total_pnl_cents)}>{signed(account?.total_pnl_cents)} <span>{valueReturn==null?'':`(${percent(valueReturn)})`}</span><small> all-time P&L</small></div><div className={tone(account?.day_pnl_cents)}>{signed(account?.day_pnl_cents??undefined)}<small> today vs. last recorded prior-day value</small></div></div>
      <div className="paper-stat"><span>Buying power</span><strong>{usd(account?.cash_cents)}</strong><small>Available virtual cash</small></div>
      <div className="paper-stat"><span>Realized P&L</span><strong className={tone(account?.realized_cents)}>{signed(account?.realized_cents)}</strong><small>Closed portions of positions</small></div>
      <div className="paper-stat"><span>Unrealized P&L</span><strong className={tone(account?.unrealized_cents)}>{signed(account?.unrealized_cents)}</strong><small>Based on stored price marks</small></div>
    </div>
    <div className="paper-grid">
      <div className="paper-main">
        <section className="terminal-panel paper-performance">
          <div className="panel-head"><h2>Account performance</h2><div className="paper-ranges" role="group" aria-label="Account performance period">{periods.map(p=><button key={p} type="button" aria-pressed={period===p} className={period===p?'selected':''} onClick={()=>setPeriod(p)}>{p}</button>)}</div></div>
          {chart.length>1?<div className="paper-chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chart} margin={{top:12,right:8,bottom:0,left:4}}><defs><linearGradient id="paper-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#337b40" stopOpacity={.22}/><stop offset="100%" stopColor="#337b40" stopOpacity={.01}/></linearGradient></defs><CartesianGrid stroke="#e5eae3" vertical={false} strokeDasharray="3 4"/><XAxis dataKey="time" type="number" domain={['dataMin','dataMax']} tickFormatter={v=>timestamp(new Date(v).toISOString())} tick={{fontSize:10}} minTickGap={50} axisLine={false} tickLine={false}/><YAxis orientation="right" width={78} tickFormatter={v=>money(v,'USD')} tick={{fontSize:10}} domain={['auto','auto']} axisLine={false} tickLine={false}/><Tooltip formatter={v=>[money(v,'USD'),'Account value']} labelFormatter={v=>timestamp(new Date(Number(v)).toISOString())}/><Area type="linear" dataKey="equity" stroke="#337b40" strokeWidth={2} fill="url(#paper-fill)" dot={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer></div>:<div className="paper-chart-empty"><Wallet size={28}/><h3>{account?'No performance history':'Loading virtual account'}</h3><p>{account?'Not enough recorded values for this period yet.':'Retrieving the saved ledger.'}</p></div>}
          <p className="paper-muted">Prices can be delayed. Last recorded update: {account?.last_snapshot_at?observationLabel(account.last_snapshot_at):'—'}. History records observations while the backend is running.</p>
          {account&&<div className="allocation"><div className="allocation-label"><span>Cash {percent(account.cash_cents/account.equity_cents*100,1).replace('+','')}</span><span>Invested {usd(invested)}</span></div><div className="allocation-bar" aria-label="Cash and invested allocation"><div style={{width:`${account.equity_cents?100*account.cash_cents/account.equity_cents:0}%`}}/></div></div>}
        </section>
        <section className="terminal-panel paper-holdings">
          <div className="panel-head"><h2>Holdings</h2><span className="paper-muted">{account?.positions.length??0} open positions</span></div>
          {account?.positions.length?<div className="paper-table-wrap"><table className="paper-table"><thead><tr><th>Symbol</th><th>Shares</th><th>Avg. cost</th><th>Last price</th><th>Market value</th><th>Open P&L</th><th>Trade</th></tr></thead><tbody>{account.positions.map(p=><tr key={p.symbol}><td><strong>{p.symbol}</strong><small>{observationLabel(p.as_of)}{p.stale?' · stale':''}</small></td><td>{format(p.quantity,0)}</td><td>{usd(p.basis_cents/p.quantity)}</td><td>{usd(p.mark_cents)}</td><td>{usd(p.market_value_cents)}</td><td className={tone(p.unrealized_cents)}>{signed(p.unrealized_cents)}</td><td><button className="outline-button" type="button" onClick={()=>choose(p.symbol,'sell')} disabled={locked} aria-label={`Sell ${p.symbol}`}>Sell <ChevronRight size={12}/></button></td></tr>)}</tbody></table></div>:<div className="paper-empty">No open positions.</div>}
        </section>
      </div>
      <aside className="terminal-panel paper-ticket">
        <div className="panel-head"><h2>Order ticket</h2><span className="simulation-label"><span/> SIMULATION</span></div>
        <div className="paper-side" role="group" aria-label="Order side"><button className={side==='buy'?'selected buy':''} aria-pressed={side==='buy'} type="button" disabled={locked} onClick={()=>{setSide('buy');setReview(false)}}><ArrowUpRight size={16}/> Buy</button><button className={side==='sell'?'selected sell':''} aria-pressed={side==='sell'} type="button" disabled={locked} onClick={()=>{setSide('sell');setReview(false)}}><ArrowDownLeft size={16}/> Sell</button></div>
        <form className="paper-quote-form" onSubmit={fetchQuote}><label>Stock or ETF ticker<input aria-label="Paper ticker" placeholder="Ticker" value={symbol} maxLength={15} disabled={locked} onChange={e=>{setSymbol(e.target.value.toUpperCase());setQuote(null);setReview(false)}}/></label><button type="submit" className="outline-button" disabled={locked||!symbol.trim()}>{operation==='quote'?'Loading…':'Get price'}</button></form>
        <div className="paper-quote"><div><span>Quoted price</span><strong>{quote&&matched?usd(quote.price_cents):'—'}</strong></div>{quote&&matched&&<div className="quote-expiry"><Clock3 size={13}/>{remaining? `${remaining}s left`:'Expired'}<small>Observation: {observationLabel(quote.as_of)}</small></div>}</div>
        <label className="paper-shares">Quantity (whole shares)<input aria-label="Share quantity" type="number" min="1" max="1000000" step="1" value={shares} onChange={e=>{setShares(e.target.value);setReview(false)}} disabled={locked}/></label>
        <dl className="paper-ticket-totals"><div><dt>{side==='buy'?'Estimated cost':'Estimated proceeds'}</dt><dd>{cost!==null?usd(cost):'—'}</dd></div><div><dt>Available {side==='buy'?'cash':'shares'}</dt><dd>{side==='buy'?usd(account?.cash_cents):format(availableShares,0)}</dd></div></dl>
        {quote&&matched&&cost!==null&&account&&(side==='buy'?cost>account.cash_cents:qty>availableShares)&&<p className="inline-error">{side==='buy'?'Not enough virtual cash.':'Not enough shares to sell.'}</p>}
        {retryOrder?<button type="button" className="paper-submit" disabled={busy} onClick={()=>void submit()}>Retry same order safely</button>:review?<div className="paper-review"><h3>Confirm simulated {side}</h3><p>{qty} {symbol} · {usd(cost??undefined)} at the displayed reported price.</p><button className="paper-submit" type="button" disabled={locked||!canOrder} onClick={()=>void submit()}>{operation==='order'?'Submitting…':`Confirm simulated ${side}`}</button><button className="paper-cancel" type="button" disabled={busy} onClick={()=>setReview(false)}>Back to order</button></div>:<button className="paper-submit" type="button" disabled={locked||!canOrder} onClick={()=>setReview(true)}>Review simulated {side}</button>}
        <p className="paper-muted paper-ticket-note">Simulated fills use reported intraday prices, which may be delayed or incomplete.</p>
      </aside>
    </div>
    <section className="terminal-panel paper-holdings paper-orders"><div className="panel-head"><h2>Order history</h2><span className="paper-muted">Most recent 100 fills</span></div>
      {account?.orders.length?<div className="paper-table-wrap"><table className="paper-table"><thead><tr><th>Time</th><th>Symbol</th><th>Side</th><th>Shares</th><th>Fill price</th><th>Notional</th><th>Realized P&L</th></tr></thead><tbody>{account.orders.map(o=><tr key={o.id}><td>{timestamp(o.filled_at)}<small>Price: {observationLabel(o.as_of)}</small></td><td><strong>{o.symbol}</strong></td><td><span className={`paper-order-side ${o.side}`}>{o.side==='buy'?'Buy':'Sell'}</span></td><td>{format(o.quantity,0)}</td><td>{usd(o.price_cents)}</td><td>{usd(o.notional_cents)}</td><td className={tone(o.realized_cents)}>{o.side==='sell'?signed(o.realized_cents):'—'}</td></tr>)}</tbody></table></div>:<div className="paper-empty">No simulated orders yet.</div>}
    </section>
    <div className="paper-footnote">Starting balance {usd(account?.starting_cash_cents)} · USD stocks and ETFs only · No fees, dividends, splits, interest, shorting or margin modeled. Prices may be stale; no real trades are placed.</div>
  </section>
}
