export const periods = ['1D','1W','1M','ALL'] as const
export type PaperPeriod = typeof periods[number]
export type Snapshot = {id:number;recorded_at:string;equity_cents:number;reason:string}
export function performanceData(history:Snapshot[], period:PaperPeriod) {
  const days = period==='1D'?1:period==='1W'?7:period==='1M'?30:null
  const from=days===null?0:Date.now()-days*86400000
  return history.filter(p=>Date.parse(p.recorded_at)>=from).map(p=>({...p,time:Date.parse(p.recorded_at),equity:p.equity_cents/100}))
}
export const observationLabel=(value:string)=> /^\d{4}-\d{2}-\d{2}$/.test(value)?value:new Date(value).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})
