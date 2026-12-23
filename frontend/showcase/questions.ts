import {derive,share,pct,change} from './dataModel'
import {amounts,currencies,type Currency} from '../src/money'
import {num,lateRate} from './metrics'
import {parsed} from './forms'
const sql=`SELECT strftime('%Y-%m', order_purchase_timestamp) AS month,
       ROUND(SUM(order_items_total), 2) AS revenue_brl
FROM order_summary
WHERE order_status = 'delivered'
GROUP BY month
ORDER BY revenue_brl DESC
LIMIT 1`
const normalized=(text:string)=>text.trim().normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
type Result={name:string,value:string,answer:string,calculation:string,stored?:boolean}
export function answer(question:string,d:ReturnType<typeof derive>,source:Currency='BRL',target:Currency=source):Result{
  const {money,signedMoney}=amounts(target)
  const {money:inputMoney}=amounts(target,source)
  const q=normalized(question)
  const {all,oct,nov,delivered,riskDiff,areasByState,changed}=d
  const calc=(name:string,value:string,answer:string,calculation:string)=>({name,value,answer,calculation})
  const datesRemoved=q.replace(/\b(oct(?:ober)?|nov(?:ember)?)\s+2017\b/g,'$1')
  const orders=datesRemoved.match(/([\d][\d,.]*)\s*orders?\b/)??datesRemoved.match(/\borders?\s*[:=]?\s*([\d][\d,.]*)/)
  const product=q.match(/^([\d][\d,.]*)\s*(?:x|×|\*)\s*(?:r\$|brl|\$)?\s*([\d][\d,.]*)\s*[?]?$/)
  if(product){
    const a=parsed(product[1]),b=parsed(product[2])
    if(Number.isFinite(a*b)&&a*b<=1e12&&[a,b].every(n=>+n.toFixed(2)===n))
      return calc('Product',q.includes('$')?inputMoney(a*b*100):num(a*b,2),num(a,2)+' × '+(q.includes('$')?inputMoney(b*100):num(b,2)),'Multiplies your numbers and rounds to two decimal places.')
  }
  const price=q.match(/(?:\bat\b|\baov\b|\baverage (?:order )?(?:price|value)\b|\beach\b|\bx\b|×|\*)\s*[:=]?\s*(?:r\$|brl|\$)?\s*([\d][\d,.]*)/)??q.match(/(?:r\$|brl)\s*([\d][\d,.]*)/)
  const rate=q.match(/([\d][\d,.]*)\s*%/)??q.match(/cancell?ations?\s*[:=]?\s*([\d][\d,.]*)/)
  const unsupported=calc('Try a different question','', 'I can calculate order totals, average order value, state rankings and October or November 2017 delivery rates. For your own scenario, try “8000 orders at 150 with 2% cancellations”.','')
  if(/[-−]\s*(?:r\$|brl|\$)?\s*\d/.test(q)||/\b(tax|discount|refund|profit|margin)\b/.test(q))return unsupported
  if(orders&&price){
    const n=parsed(orders[1]),a=parsed(price[1]),r=rate?parsed(rate[1]):0
    if(!Number.isSafeInteger(n)||n>1e7||!Number.isFinite(a)||a>1e5*currencies[source].rate/100||!Number.isFinite(r)||r>100||a!==+a.toFixed(2)||r!==+r.toFixed(2)||/(?:^|\s)[-−]\s*\d/.test(q)||(!rate&&q.includes('cancel')))return unsupported
    const total=n*Math.round(a*100)
    return calc('Revenue after cancellations',inputMoney(Math.round(total*(10000-Math.round(r*100))/10000)),num(n)+' orders at '+inputMoney(a*100)+' each give '+inputMoney(total)+' before cancellations.',num(n)+' × '+inputMoney(a*100)+' × '+pct(100-r)+' kept')
  }
  if(/\b(20(?!17|16|18)\d\d|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:tember)?|dec(?:ember)?|profit|margin|tax|discount|refund|categories|products?)\b/.test(q)||/\d+\s*%/.test(q)||orders)return unsupported
  const avg=/\b(avg|average|aov)\b/.test(q)
  const revenue=/\b(revenue|gross|sales|bookings?|amount|money|value)\b/.test(q)
  const demand=/\b(orders?|volume|demand)\b/.test(q)
  const late=/\b(late|delays?|delayed|lateness)\b/.test(q)
  const cancel=q.includes('cancel')
  const month=/\boct(?:ober)?\b/.test(q)?oct:/\bnov(?:ember)?\b/.test(q)?nov:null
  const named=areasByState.find(s=>q.includes(normalized(s.name)))
  const compare=/\b(difference|change|changed|growth|versus|vs|compare|increase|decrease)\b/.test(q)||(/oct/.test(q)&&/nov/.test(q))
  const highest=/\b(highest|most|best|top|leads?|largest|leading|peak)\b/.test(q)
  if(q.includes('state')||named){
    if(month||cancel||late||(/\b(2016|2017|2018)\b/.test(q)))return unsupported
    const key=q.includes('customer')?'customers':avg?'average':demand&&!revenue?'orders':'revenueCents'
    const value=(a:typeof areasByState[number])=>key==='average'?a.revenueCents/(a.orders||1):a[key]
    const sorted=[...areasByState].sort((a,b)=>value(b)-value(a))
    const x=named||sorted[0]
    const title={customers:'Customers',average:'Average order',orders:'Orders',revenueCents:'Gross bookings'}[key]
    const fmt=(v:number)=>key==='revenueCents'||key==='average'?money(v):num(v)
    const count=Math.min(27,Math.max(1,Number(q.match(/top\s+(\d+)/)?.[1]??1)))
    const text=count>1&&!named?sorted.slice(0,count).map(a=>a.name+' · '+fmt(value(a))).join(' / '):num(x.orders)+' orders, '+num(x.customers)+' customers and '+money(x.revenueCents)+' in gross bookings.'
    return calc(title+' · '+(named?x.name:'State rankings'),x.name+' · '+fmt(value(x)),text,'Uses all 27 state rows for 2016–2018. Customers can overlap across states.')
  }
  if(/\b(2016|2018)\b/.test(q)||(/\b2017\b/.test(q)&&!month&&!q.includes('month')))return unsupported
  if(q.includes('month')&&highest&&(revenue||demand||late)){
    if(!changed('months')&&!changed('delivered')&&revenue&&!avg&&!late&&!demand)return {name:'Highest revenue from delivered orders',value:'November 2017',answer:money(delivered)+' from delivered orders purchased that month. Including all statuses gives '+money(nov.bookingsCents)+'.',calculation:sql,stored:true}
    const val=(x:typeof oct)=>late?lateRate(x):avg?x.bookingsCents/x.orders:revenue?x.bookingsCents:x.orders
    const x=val(oct)>val(nov)?oct:nov
    return calc('October vs November 2017',val(oct)===val(nov)?'Tie':x.month+' 2017',(late?pct(val(x)):revenue||avg?money(val(x)):num(val(x)))+' · '+(late?'late deliveries':avg?'average order':revenue?'gross bookings':'orders'),'Compares the two months in the current report.')
  }
  if(late){
    if(month&&!compare)return calc('Late rate · '+month.month,pct(lateRate(month)),num(month.late)+' late out of '+num(month.measured)+' measured deliveries.','Late deliveries ÷ measured deliveries × 100')
    if(q.includes('overall'))return calc('Overall late delivery rate',pct(d.risk.late),'From the Delivery risk report.','This value comes from the overall delivery figures.')
    return calc('Change in the late delivery rate',change(riskDiff,v=>num(v,2))+' percentage points','October '+pct(lateRate(oct))+' · November '+pct(lateRate(nov)),num(nov.late)+' ÷ '+num(nov.measured)+' × 100 minus '+num(oct.late)+' ÷ '+num(oct.measured)+' × 100')
  }
  if(q.includes('delivered')&&revenue&&month===nov)return calc('November delivered revenue',money(delivered),'The difference from gross bookings is '+money(nov.bookingsCents-delivered)+'.','November gross bookings minus the delivered portion gives the gap.')
  if(cancel&&month&&!compare)return calc(month.month+' cancellations',num(month.cancellations),share(month.cancellations,month.orders,2)+' of '+num(month.orders)+' orders.','Cancellations ÷ orders × 100')
  if(cancel||q.includes('delivered'))return unsupported
  if(compare&&(avg||demand||revenue))return calc('October to November 2017',avg?signedMoney(nov.bookingsCents/nov.orders-oct.bookingsCents/oct.orders):revenue?signedMoney(d.delta):change(d.orderDiff,num)+' orders','Gross bookings changed by '+signedMoney(d.delta)+' with '+d.quantity+'.','November minus October using all order statuses.')
  if((avg||revenue||demand)&&!q.includes('customer')){
    const cents=month?.bookingsCents??all.cents,n=month?.orders??all.orders
    return calc((avg?'Average order':revenue?'Gross bookings':'Distinct orders')+(month?' · '+month.month:''),
      avg?money(cents/n):revenue?money(cents):num(n),num(n)+' orders · '+money(cents)+' including freight across all statuses.',avg?'Gross bookings divided by orders.':month?'Uses orders purchased in '+month.month+' 2017.':'Adds orders and gross bookings across 27 destinations.')
  }
  if(!month&&/customers?|buyers?/.test(q)){
    const total=d.segments.reduce((n,s)=>n+s.count,0),segment=d.segments.find(s=>q.includes(s.name.toLowerCase()))
    return calc(segment?segment.name+' buyers':'Buyers with delivered orders',num(segment?.count??total),segment?share(segment.count,total,2)+' of buyers.':'Across all four customer groups.','The customer report assigns each buyer to a single segment.')
  }
  return unsupported
}
