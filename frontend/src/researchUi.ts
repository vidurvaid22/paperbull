import type { Research } from './types'
export const categories = [
  ['technical', 'Technical', .30],
  ['fundamentals', 'Fundamentals', .30],
  ['analysts', 'Analysts', .20],
  ['sentiment', 'Sentiment', .20],
] as const
export type Category = typeof categories[number][0]
export type Tab = 'overview' | 'financials' | 'evidence' | 'history' | 'methodology' | 'paper'
export const validTicker = (v:string) => /^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(v)
export const format = (v:unknown, n=2) => typeof v === 'number' && Number.isFinite(v)
  ? v.toLocaleString('en-US',{minimumFractionDigits:n,maximumFractionDigits:n}) : '—'
export const percent = (v:unknown,n=2) => typeof v === 'number' && Number.isFinite(v) ? `${v>0?'+':''}${format(v,n)}%` : '—'
export const money = (v:unknown, currency?:string) => typeof v==='number' && Number.isFinite(v)
  ? currency && /^[A-Z]{3}$/.test(currency) ? v.toLocaleString('en-US',{style:'currency',currency,maximumFractionDigits:2}) : format(v)
  : '—'
export function compact(v:unknown, currency?:string) {
  if(typeof v!=='number'||!Number.isFinite(v))return '—'
  return v.toLocaleString('en-US',{notation:'compact',maximumFractionDigits:2,...(currency&&/^[A-Z]{3}$/.test(currency)?{style:'currency',currency}:{})})
}
export const tone = (v:unknown) => typeof v === 'number' && Number.isFinite(v) ? v>0?'positive':v<0?'negative':'' : ''
export const titleCase = (v:string) => v.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())
export const dateLabel = (value:string, year=true) => {
  if(!value)return '—'
  const d=new Date(/^\d{4}-\d{2}-\d{2}$/.test(value)?value+'T12:00:00':value)
  return Number.isFinite(d.getTime())?d.toLocaleDateString('en-US',{month:'short',day:'numeric',...(year?{year:'numeric'}:{})}):'—'
}
export const component = (r:Research|null,key:Category) => r?.assessment?.[key] ?? r?.partial_assessments?.[key]
export const currencyOf = (r:Research|null) => {
  const d=r?.evidence.find(e=>e.id==='FUND')?.data
  // Market quote and reporting currencies can differ.
  return typeof d?.market_currency==='string'?d.market_currency:typeof d?.currency==='string'?d.currency:undefined
}
export const safeUrl = (url:string) => {try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:undefined}catch{return undefined}}
export async function getJson<T>(path:string,method='GET',signal?:AbortSignal):Promise<T>{
  const r=await fetch(path,{method,signal,headers:{Accept:'application/json'}})
  if(!r.ok){let msg='';try{const b=await r.json();if(typeof b.detail==='string')msg=b.detail}catch{/* non-JSON */}throw new Error(msg||`Request failed (HTTP ${r.status}).`)}
  return r.json() as Promise<T>
}
