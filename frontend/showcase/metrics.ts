import regions from './states.json'
import data from './evidence.json'

export const [oct,nov] = data.purchaseMonths
export const all = regions.reduce((total,x)=>({
  orders:total.orders+x.orders, cents:total.cents+x.revenueCents
}),{orders:0,cents:0})
export const atlas = regions.map(({code,orders,customers,revenueCents})=>({
  code,orders,customers,revenue:revenueCents/100
}))
export const lateRate = (month:typeof oct)=>month.late/month.measured*100
export const delta = nov.bookingsCents-oct.bookingsCents
// Value the change in order count at the unrounded October average, then round to cents.
export const volume = Math.round((nov.orders-oct.orders)*oct.bookingsCents/oct.orders)
export const orderValue = delta-volume
export const stats = ['20B','120B'].map(model=>{
  const rows=data.runs.filter(r=>r.model===model)
  const average = (metric:'ms'|'tokens') => rows.reduce((sum,r)=>sum+r[metric],0)/rows.length
  return {model,count:rows.length,elapsed:average('ms')/1000,tokens:average('tokens'),
    exact:rows.filter(r=>r.match==='exact_match').length, executed:rows.filter(r=>r.executed).length}
})
export const num = (x:number,digits=0)=>x.toLocaleString('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits})
export const brl = (cents:number)=>'R$ '+num(cents/100,2)
