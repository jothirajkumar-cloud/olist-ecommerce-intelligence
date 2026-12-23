import {type Data,areaName,totals,withTotals,share} from './dataModel'
import {brl,num} from './metrics'
export const groups = {
  totals:'Sales totals', months:'Monthly comparison', areas:'Sales by state', segments:'Customers',
  sellers:'Sellers',risk:'Delivery risk',growth:'Forecast',runs:'Model comparison',
  plans:'Scenario assumptions',targets:'Reference totals',capacity:'Order capacity'
}
export type Group=keyof typeof groups
type Field={key:string,title:string,value:number,decimals:number,min:number,max:number}
type Values=Record<string,number>
export type Draft=Record<string,string>
type Spec={fields:Field[],labels?:string[],hint:string,apply:(values:Values)=>Data,preview:(values:Values)=>string}
const limit=10000000,moneyMax=10000000000
const field=(key:string,title:string,value:number,decimals=0,min=0,max=limit):Field=>({key,title,value,decimals,min,max})
const money=(key:string,title:string,cents:number)=>field(key,title+' (R$)',cents/100,2,0,moneyMax)
const percent=(key:string,title:string,value:number)=>field(key,title+' (%)',value,2,0,100)
const asCents=(value:number)=>Math.round(value*100)
const requireValue=(yes:boolean,message:string)=>{if(!yes)throw new Error(message)}
const orders=(n:number)=>field('orders','Orders',n,0,1)
const byState=(k:string)=>areaName(k)
export function spec(d:Data,g:Group,i:number):Spec{
  switch(g){
    case 'totals': {
      const a=totals(d.areas)
      return {fields:[orders(a.orders),money('gross','Gross bookings',a.cents),money('avg','Average order',Math.round(a.cents/a.orders))],
        hint:'Enter orders and either gross bookings or the average order value. State estimates use the current sales mix. Monthly examples are separate.',
        apply:v=>withTotals(d,v.orders,asCents(v.gross)),
        preview:v=>num(v.orders)+' orders · '+brl(asCents(v.gross)/v.orders)+' per order'}
    }
    case 'areas':{
      const r=d.areas[i]
      return {labels:d.areas.map(s=>byState(s.code)),fields:[field('orders','Orders',r.orders),money('gross','Gross bookings',r.revenueCents),field('customers','Customers',r.customers)],
        hint:'Changing a state updates the sales atlas, the national totals and the rankings.',
        apply:v=>{
          requireValue(v.customers<=v.orders,'Enter no more customers than orders.')
          requireValue(v.orders>0||v.gross===0,'A state with no orders must have zero bookings.')
          const areas=d.areas.map((s,j)=>j===i?{...s,orders:v.orders,revenueCents:asCents(v.gross),customers:v.customers}:s)
          const total=totals(areas)
          requireValue(total.orders>=1&&total.orders<=limit&&total.cents<=moneyMax*100,'Keep national orders between 1 and 10 million and gross bookings up to R$ 10 billion.')
          return {...d,areas}
        },
        preview:v=>byState(r.code)+' · '+(v.orders?brl(asCents(v.gross)/v.orders)+' per order':'No orders')}
    }
    case 'months':{
      const m=d.months[i]
      return {labels:d.months.map(m=>m.month+' '+m.year),fields:[orders(m.orders),money('gross','Gross bookings',m.bookingsCents),
        field('measured','Measured deliveries',m.measured,0,1),field('late','Late deliveries',m.late),field('canceled','Cancellations',m.cancellations),
        ...(i===1?[money('delivered','Delivered revenue',d.delivered)]:[])],
        hint:'Order changes scale the delivery and cancellation counts. You can then adjust them. These months feed the reports and forecast.',
        apply:v=>{
          requireValue(v.late<=v.measured,'Late deliveries cannot exceed measured deliveries.')
          requireValue(v.measured+v.canceled<=v.orders,'Measured deliveries plus cancellations cannot exceed orders.')
          requireValue(i!==1||v.delivered<=v.gross,'Delivered revenue cannot exceed gross bookings.')
          const months=d.months.map((a,j)=>i===j?{...a,orders:v.orders,bookingsCents:asCents(v.gross),measured:v.measured,late:v.late,cancellations:v.canceled}:a)
          return {...d,months,delivered:i===1?asCents(v.delivered):d.delivered}
        },
        preview:v=>brl(asCents(v.gross)/v.orders)+' per order · '+share(v.late,v.measured,2)+' late'}
    }
    case 'segments':{
      const s=d.segments[i]
      return {labels:d.segments.map(r=>r.name),fields:[field('count','Buyers',s.count),money('spend','Spend',s.spend),
        field('orders','Average orders',s.orders,2),field('days','Days since last order',s.days,1)],
        hint:'Each buyer belongs to one group. These example segments cover buyers with delivered orders.',
        apply:v=>{
          const segments=d.segments.map((a,j)=>i===j?{...a,count:v.count,spend:asCents(v.spend),orders:v.orders,days:v.days}:a)
          requireValue(segments.some(x=>x.count>0),'Enter at least one buyer across the four groups.')
          return {...d,segments}
        },
        preview:v=>share(v.count,d.segments.reduce((a,b,j)=>a+(i===j?v.count:b.count),0),2)+' of buyers'}
    }
    case 'sellers':{
      const r=d.sellers[i]
      return {labels:d.sellers.map(r=>r.name),fields:[orders(r.orders),money('gross','Revenue',r.cents),percent('canceled','Canceled',r.canceled),percent('late','Late',r.late)],
        hint:'The ranking compares the eight sellers in this report.',
        apply:v=>({...d,sellers:d.sellers.map((a,j)=>i===j?{...a,orders:v.orders,cents:asCents(v.gross),canceled:v.canceled,late:v.late}:a)}),
        preview:v=>brl(asCents(v.gross)/v.orders)+' per order'}
    }
    case 'risk':{
      const r=d.risk
      const score=(key:keyof typeof r,label:string)=>field(key,label,r[key],6,0,1)
      return {fields:[percent('late','Late delivery rate',r.late),field('orders','Validation orders',r.orders,0,1),field('missing','Missing outcomes',r.missing),
        score('baseline','Baseline score'),score('model','Delivery model score'),score('week','State and week score')],
        hint:'Brier scores range from 0 to 1. Lower scores indicate better probability estimates.',
        apply:v=>{
          requireValue(v.missing<=v.orders,'Missing outcomes cannot exceed validation orders.')
          return {...d,risk:{...r,...v}}
        },
        preview:v=>v.model===v.baseline?'The two scores are equal.':(v.model<v.baseline?'Delivery model':'Baseline')+' scored better.'}
    }
    case 'plans':{
      const r=d.plans[i]
      return {labels:['Baseline','Option A','Option B'],
        fields:[field('orders','Orders',+r.orders),field('aov','Average order (R$)',+r.aov,2,0,100000),percent('cancel','Cancellations',+r.cancel)],
        hint:'Simulate compares the baseline with Option A. Optimize also includes Option B.',
        apply:v=>({...d,plans:d.plans.map((x,j)=>i===j?{orders:String(v.orders),aov:v.aov===+r.aov?r.aov:v.aov.toFixed(2),cancel:v.cancel===+r.cancel?r.cancel:String(v.cancel)}:x)}),
        preview:v=>brl(Math.round(v.orders*asCents(v.aov)*(10000-Math.round(v.cancel*100))/10000))+' after cancellations'}
    }
    case 'growth':
      return {fields:[field('growth','Expected change (%)',d.growth,2,-100,1000)],
        hint:'Adjust the forecast after applying the selected baseline. Enter a negative value to model a decline.',
        apply:v=>({...d,growth:v.growth}),preview:v=>num(100+v.growth,2)+'% of the baseline'}
    case 'runs':{
      const r=d.runs[i]
      return {labels:d.runs.map((r,j)=>'Run '+(j+1)+' · GPT-OSS '+r.model),
        fields:[field('ms','Time (ms)',r.ms,2,0,3600000),field('tokens','Tokens',r.tokens),field('match','Exact match',r.match==='exact_match'?1:0,0,0,1)],
        hint:'Try different benchmark results. Enter 1 for a match or 0 for a miss. No model request is sent.',
        apply:v=>({...d,runs:d.runs.map((a,j)=>i===j?{...a,ms:v.ms,tokens:v.tokens,match:v.match?'exact_match':'mismatch'}:a)}),
        preview:v=>num(v.ms/1000,2)+' seconds · '+num(v.tokens)+' tokens'}
    }
    case 'targets':{
      const t=d.targets
      return {fields:[orders(t.orders),money('bookings','Gross bookings',t.bookings),field('delta','Monthly change (R$)',t.delta/100,2,-moneyMax,moneyMax),money('gap','Delivery gap',t.gap)],
        hint:'Set expected values to check your calculations in Verify. Only the reference column changes.',
        apply:v=>({...d,targets:{orders:v.orders,bookings:asCents(v.bookings),delta:asCents(v.delta),gap:asCents(v.gap)}}),
        preview:v=>num(v.orders)+' expected orders'}
    }
    case 'capacity':
      return {fields:[field('capacity','Planned capacity (orders)',d.capacity)],
        hint:'Compare the number of orders you could handle with November demand.',
        apply:v=>({...d,capacity:v.capacity}),preview:v=>num(Math.abs(v.capacity-d.months[1].orders))+(v.capacity<d.months[1].orders?' orders above capacity':' spare slots')}
  }
}
export function initForm(s:Spec):Draft{
  return Object.fromEntries(s.fields.map(f=>[f.key,f.value.toFixed(f.decimals)]))
}
export function parsed(raw:string){
  let v=raw.trim()
  if(/^-?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d*)?$/.test(v))v=v.replaceAll(',','')
  else if(/^-?\d+,\d{1,2}$/.test(v))v=v.replace(',','.')
  return /^-?(?:\d+\.?\d*|\.\d+)$/.test(v)?Number(v):NaN
}
export function check(s:Spec,draft:Draft){
  const values:Values={}
  const errors:Record<string,string>={}
  for(const f of s.fields){
    const n=parsed(draft[f.key])
    if(!Number.isFinite(n))errors[f.key]='Enter a number.'
    else if(n<f.min||n>f.max)errors[f.key]='Use '+num(f.min)+' to '+num(f.max)+'.'
    else if(Number(n.toFixed(f.decimals))!==n)errors[f.key]=f.decimals?'Use up to '+f.decimals+' decimal places.':'Enter a whole number.'
    values[f.key]=n
  }
  let data:Data|undefined,summary='',error=''
  if(!Object.keys(errors).length){
    try{data=s.apply(values);summary=s.preview(values)}catch(e){error=(e as Error).message}
  }
  return {data,errors,error,summary}
}
export function adjust(d:Data,g:Group,i:number,prev:Draft,key:string,raw:string,anchor:string){
  const result={...prev,[key]:raw}
  const v=parsed(raw)
  if(!Number.isFinite(v)||v<0)return result
  if(g==='totals'){
    const orders=parsed(result.orders)
    if(orders>0){
      const mode=key==='orders'?anchor:key
      const n=parsed(result[mode])
      if(Number.isFinite(n)){
        if(mode==='gross')result.avg=(n/orders).toFixed(2)
        if(mode==='avg')result.gross=(asCents(n)*orders/100).toFixed(2)
      }
    }
  }
  if(g==='areas'&&key==='orders'){
    const s=d.areas[i]
    result.customers=String(s.orders?Math.round(v*s.customers/s.orders):v)
    if(!v)result.gross='0.00'
  }
  if(g==='months'){
    const m=d.months[i]
    if(key==='orders'&&Number.isInteger(v)&&v>0){
      let measured=Math.max(1,Math.round(v*m.measured/m.orders))
      result.measured=String(measured)
      result.late=String(Math.round(measured*m.late/m.measured))
      result.canceled=String(Math.min(v-measured,Math.round(v*m.cancellations/m.orders)))
    }
    if(i===1&&key==='gross')result.delivered=(Math.round(asCents(v)*(m.bookingsCents?d.delivered/m.bookingsCents:1))/100).toFixed(2)
  }
  return result
}
