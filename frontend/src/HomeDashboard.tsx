import {useEffect,useState} from 'react'
import {ArrowRight,ChevronRight,Wallet,RefreshCw} from 'lucide-react'
import {Area,AreaChart,ResponsiveContainer,Tooltip,XAxis,YAxis,CartesianGrid} from 'recharts'
import {getJson,money,percent,tone} from './researchUi'
import {observationLabel} from './paperUi'

type Position={symbol:string;quantity:number;market_value_cents:number;unrealized_cents:number;as_of:string;stale:boolean}
type Account={starting_cash_cents:number;cash_cents:number;equity_cents:number;total_pnl_cents:number;positions:Position[];history:{id:number;recorded_at:string;equity_cents:number;reason:string}[]}
const stocks=[
  {symbol:'AAPL',name:'Apple',sector:'Technology'},
  {symbol:'MSFT',name:'Microsoft',sector:'Technology'},
  {symbol:'NVDA',name:'NVIDIA',sector:'Semiconductors'},
  {symbol:'AMZN',name:'Amazon',sector:'Consumer discretionary'},
  {symbol:'TSLA',name:'Tesla',sector:'Automotive'},
] as const
const usd=(v:number|undefined)=>money(v==null?null:v/100,'USD')
const signed=(v:number|undefined)=>v==null?'—':(v>0?'+':'')+usd(v)
const timestamp=(value:unknown)=>new Date(String(value)).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})

export default function HomeDashboard({connection,busy,onOpenPaper,onSelect}:{connection:'checking'|'online'|'offline';busy:boolean;onOpenPaper:()=>void;onSelect:(s:string)=>void}){
  const [account,setAccount]=useState<Account|null>(null)
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState(false)
  const [reload,setReload]=useState(0)
  useEffect(()=>{
    if(connection!=='online'){setLoading(connection==='checking');return}
    const controller=new AbortController()
    setLoading(true);setError(false)
    let pending=false
    const read=async()=>{
      if(pending||controller.signal.aborted)return
      pending=true
      try{
        const a=await getJson<Account>('/api/v1/paper/portfolio','GET',controller.signal)
        if(!controller.signal.aborted){setAccount(a);setError(false)}
      }catch{if(!controller.signal.aborted)setError(true)}
      finally{pending=false;if(!controller.signal.aborted)setLoading(false)}
    }
    void read()
    const timer=window.setInterval(()=>void read(),10000)
    return()=>{controller.abort();window.clearInterval(timer)}
  },[connection,reload])
  const history=account?.history.map(s=>({...s,time:Date.parse(s.recorded_at),value:s.equity_cents/100}))??[]
  const pnl=account?account.total_pnl_cents/account.starting_cash_cents*100:undefined
  const cashShare=account&&account.equity_cents>0?100*account.cash_cents/account.equity_cents:0
  const holdings=account?.positions.slice().sort((a,b)=>b.market_value_cents-a.market_value_cents).slice(0,4)??[]
  const unavailable=connection==='offline'||error
  return <div className="home-layout">
    <div className="home-main">
      <div className="home-title"><h1>Portfolio</h1><span className="paper-indicator"><span/> Paper account</span></div>
      <section className="home-account" aria-label="Virtual portfolio summary">
        <div className="home-account-head"><div><span>Account value</span><strong>{usd(account?.equity_cents)}</strong><div className={`home-pnl ${tone(account?.total_pnl_cents)}`}>{signed(account?.total_pnl_cents)}{pnl!=null&&<span> ({percent(pnl)})</span>}<small> all time</small></div></div><button type="button" className="home-trade" onClick={onOpenPaper}><Wallet size={16}/> Trade <ArrowRight size={15}/></button></div>
        {unavailable?<div className="home-account-message"><span>{account?'Showing last loaded account values.':'Portfolio unavailable.'}</span><button className="home-retry" type="button" disabled={connection==='offline'||loading} onClick={()=>setReload(v=>v+1)}><RefreshCw size={14}/> Retry</button></div>:loading?<div className="home-account-message" role="status">Loading account…</div>:history.length>1?<div className="home-account-chart" aria-label="Recorded portfolio value history"><ResponsiveContainer width="100%" height="100%"><AreaChart data={history} margin={{top:8,right:7,bottom:3,left:0}}><defs><linearGradient id="home-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#a7f34c" stopOpacity={.32}/><stop offset="100%" stopColor="#a7f34c" stopOpacity={.02}/></linearGradient></defs><CartesianGrid stroke="#3a4038" vertical={false} strokeDasharray="3 5"/><XAxis dataKey="time" type="number" domain={['dataMin','dataMax']} tickFormatter={v=>timestamp(new Date(v).toISOString())} tick={{fontSize:10,fill:'#b5bdb2'}} minTickGap={60} axisLine={false} tickLine={false}/><YAxis orientation="right" domain={['auto','auto']} width={74} tickFormatter={v=>money(v,'USD')} tick={{fontSize:10,fill:'#b5bdb2'}} axisLine={false} tickLine={false}/><Tooltip labelFormatter={v=>timestamp(new Date(Number(v)).toISOString())} formatter={v=>[money(v,'USD'),'Account value']}/><Area type="linear" dataKey="value" stroke="#a7f34c" fill="url(#home-fill)" strokeWidth={2} dot={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer></div>:<div className="home-account-message">Account history begins with your first simulated order.</div>}
        <div className="home-account-stats"><div><span>Buying power</span><strong>{usd(account?.cash_cents)}</strong></div><div><span>Invested</span><strong>{account?usd(account.equity_cents-account.cash_cents):'—'}</strong></div><div><span>Open positions</span><strong>{account?.positions.length??'—'}</strong></div></div>
        {account&&<div className="home-allocation" aria-label={`Cash allocation ${cashShare.toFixed(1)} percent`}><div><span>Cash {cashShare.toFixed(1)}%</span><span>Invested {(100-cashShare).toFixed(1)}%</span></div><div className="home-allocation-bar"><span style={{width:`${cashShare}%`}}/></div></div>}
      </section>
      <section className="home-holdings terminal-panel"><div className="home-card-head"><h2>Holdings</h2><button className="home-text-link" type="button" onClick={onOpenPaper}>Portfolio <ArrowRight size={14}/></button></div>
        {holdings.length?<div className="home-holdings-list">{holdings.map(p=><button type="button" className="home-holding-row" key={p.symbol} disabled={busy} onClick={()=>onSelect(p.symbol)}><div><strong>{p.symbol}</strong><small>{p.quantity} shares · {observationLabel(p.as_of)}{p.stale?' · Stale':''}</small></div><div><strong>{usd(p.market_value_cents)}</strong><small className={tone(p.unrealized_cents)}>{signed(p.unrealized_cents)}</small></div><ChevronRight size={16}/></button>)}</div>:<p className="home-empty">{account?'No open positions.':'Holdings unavailable.'}</p>}
      </section>
      <p className="home-note">Virtual funds only. Auto-refresh during market hours; prices may be delayed.</p>
    </div>
    <aside className="home-aside">
      <div className="home-title"><h2>Explore</h2></div>
      <section className="home-stock-list terminal-panel" aria-label="Explore stocks">
        <div className="home-card-head"><h2>Stocks</h2></div>
        {stocks.map(s=><button type="button" className="home-stock-row" key={s.symbol} disabled={busy} onClick={()=>onSelect(s.symbol)} aria-label={`View ${s.symbol} chart`}><span className="stock-initial">{s.symbol.slice(0,1)}</span><span><strong>{s.symbol}</strong><small>{s.name}</small></span><ChevronRight size={17}/></button>)}
      </section>
      <div className="home-shortcut"><span>Search any ticker</span><kbd>/</kbd></div>
    </aside>
  </div>
}
