import areas from './states.json'
import evidence from './evidence.json'
import {states, type StateCode} from '../src/sales-atlas/brazil'
import {brl,num,lateRate} from './metrics'

export const examples = {
  plans:[{orders:'7500',aov:'156.30',cancel:'2'},{orders:'8200',aov:'150',cancel:'3'},{orders:'7700',aov:'159',cancel:'1.5'}],
  areas, months:evidence.purchaseMonths, delivered:evidence.novemberDeliveredCents,
  segments:[
    {name:'High Value',count:13285,spend:351069595,orders:1,days:116.6,color:'#205bba'},
    {name:'Inactive',count:65963,spend:1077608023,orders:1.03,days:357.4,color:'#a85b13'},
    {name:'Loyal',count:804,spend:28849358,orders:2.17,days:115.5,color:'#087b67'},
    {name:'Regular',count:13306,spend:84450399,orders:1.01,days:114.6,color:'#7263bd'}
  ],
  sellers:[[1132,24964070,0.09,11.57],[982,23953644,0,10.07],[358,23585668,0,4.31],[1806,23553996,0.11,11],
    [585,20408473,0.17,10.21],[1314,18519232,0,7.63],[336,18275405,1.19,5.64],[915,17286069,0,10.11]
  ].map(([orders,cents,canceled,late],i)=>({orders,cents,canceled,late,name:'Seller '+String.fromCharCode(i+65)})),
  risk:{late:8.11,orders:18603,missing:368,baseline:0.052538,model:0.053066,week:0.053675},
  runs:evidence.runs, growth:0, capacity:4631,
  targets:{orders:99441,bookings:1584355324,delta:40983140,gap:2577957}
}
export type Data=typeof examples
export const pct=(x:number)=>num(x,2)+'%'
export const change=(n:number,f:(v:number)=>string=brl)=>(n>0?'+':n<0?'−':'')+f(Math.abs(n))
export const growth=(start:number,end:number)=>start>0?change((end-start)/start*100,pct):end===0?'0.00%':'No baseline'
export const share=(n:number,d:number,places=1)=>d?num(100*n/d,places)+'%':'—'
export function totals(rows:Data['areas']){
  return rows.reduce((t,s)=>({orders:t.orders+s.orders,cents:t.cents+s.revenueCents}),{orders:0,cents:0})
}
export function derive(data:Data){
  const [oct,nov]=data.months
  const all=totals(data.areas)
  const areasByState=data.areas.map(a=>({...a,...states[a.code as StateCode],code:a.code as StateCode}))
  const top=areasByState.reduce((a,b)=>b.revenueCents>a.revenueCents?b:a)
  const atlas=data.areas.map(({code,revenueCents,customers,orders})=>({code,revenue:revenueCents/100,customers,orders}))
  const delta=nov.bookingsCents-oct.bookingsCents
  const orderDiff=nov.orders-oct.orders
  const volume=Math.round(orderDiff*oct.bookingsCents/oct.orders)
  const orderValue=delta-volume
  const riskDiff=lateRate(nov)-lateRate(oct)
  const stats=['20B','120B'].map(model=>{
    const rows=data.runs.filter(r=>r.model===model)
    const average=(k:'ms'|'tokens')=>rows.reduce((s,r)=>s+r[k],0)/rows.length
    const exact=rows.filter(r=>r.match==='exact_match').length
    return {model,count:rows.length,elapsed:average('ms')/1000,tokens:average('tokens'),exact,rate:100*exact/rows.length}
  })
  const changed=(k:keyof Data)=>JSON.stringify(examples[k])!==JSON.stringify(data[k])
  const custom=(Object.keys(examples) as (keyof Data)[]).some(changed)
  const quantity=orderDiff?num(Math.abs(orderDiff))+(orderDiff>0?' more':' fewer')+' orders':'the same order count'
  const story='Orders '+(orderDiff===0?'held steady':orderDiff>0?'rose':'fell')+'. The late rate '+(riskDiff===0?'held steady.':riskDiff>0?'rose.':'fell.')
  return {...data,all,oct,nov,top,areasByState,atlas,delta,volume,orderValue,orderDiff,riskDiff,stats,custom,changed,quantity,story}
}

// Allocate whole orders or centavos and give each leftover unit to the largest remainder.
export function allocate(amount:number,weights:number[]){
  const sum=weights.reduce((a,b)=>a+b,0)
  if(!sum)return weights.map(()=>0)
  const exact=weights.map(w=>amount*(w/sum))
  const result=exact.map(Math.floor)
  const remaining=amount-result.reduce((a,b)=>a+b,0)
  const ranks=exact.map((v,i)=>({i,r:v-result[i]})).sort((a,b)=>b.r-a.r)
  for(const {i} of ranks.slice(0,remaining)) result[i]++
  return result
}
export function withTotals(data:Data,orders:number,cents:number){
  const old=totals(data.areas)
  if(orders===old.orders&&cents===old.cents)return data
  const base=data.areas
  const byOrder=allocate(orders,base.map(s=>s.orders))
  let weights=base.map((s,i)=>byOrder[i]?s.revenueCents:0)
  if(!weights.some(Boolean))weights=byOrder
  const byValue=allocate(cents,weights)
  return {...data,areas:base.map((s,i)=>({...s,orders:byOrder[i],revenueCents:byValue[i],
    customers:Math.min(byOrder[i],Math.round(byOrder[i]*(s.orders?s.customers/s.orders:1)))}))}
}
export const areaName=(code:string)=>states[code as StateCode].name
export const same=(a:unknown,b:unknown)=>JSON.stringify(a)===JSON.stringify(b)
