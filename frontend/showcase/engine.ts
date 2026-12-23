import type {Page} from './navigation'
import type {StateCode,Metric} from '../src/sales-atlas/SalesAtlas'
import {amounts,currencies,type Currency} from '../src/money'
import {normalizeMarkers,questionUnit} from './inputs'
import {num} from './metrics'
import {answer} from './questions'
import {parsed} from './forms'
import {data} from './Data'
import {pct,change,growth} from './dataModel'

export type V=Record<string,string>
export type Card={name:string,value:string,answer:string,calculation?:string,stored?:boolean,details?:[string,string][]}
export type Result={card?:Card,view?:'detect'|'investigate'|'verify'|'check'|'atlas'|'list',tab?:number,metric?:number,state?:StateCode,measure?:Metric}
type Field=[string,string]
type Config={title:string,help:string,prompt:string,action:string,examples:string[],fields?:[string,Field[]][],direct?:boolean}
const plan=(id:string):Field[]=>[['n'+id,'Orders'],['a'+id,'Average order'],['r'+id,'Cancellations (%)']]
export const config:Record<Page,Config>={
  detect:{title:'Review sales',help:'Compare orders, bookings, delivery trends or state rankings.',prompt:'What would you like to check?',action:'Show results',
    fields:[['Compare two periods',[['start','Previous value'],['end','Current value']]]],
    examples:['How did orders change from October to November 2017?','What were total orders and gross bookings?','How much did the late delivery rate change?','Which states had the most orders?','What problems should I check before the next sale?']},
  ask:{title:'Ask your AI Analyst',help:'Ask about sales, orders, states or late deliveries. This demo uses saved answers and browser calculations.',prompt:'What would you like to know about your business?',action:'Ask',
    examples:['Which month generated the highest revenue?','How many orders were placed across all dates and statuses?','Which five states had the highest gross bookings?','What was the late delivery rate in November 2017?','What is the revenue for 8,000 orders at R$ 150 with 2% cancellations?']},
  investigate:{title:'Investigate a change',help:'Explore sales changes, customer groups, sellers or delivery risk.',prompt:'What would you like to investigate?',action:'Investigate',
    fields:[['Previous period',[['start','Orders'],['old','Average order']]],['Current period',[['end','Orders'],['new','Average order']]]],
    examples:['What drove the change in November bookings?','How many customers are inactive?','Which sellers generated the most revenue?','Which sellers had the highest late delivery rate?','How well did the delivery risk model perform?']},
  predict:{title:'Forecast next month',help:'Estimate orders or bookings from one or two months of data.',prompt:'What would you like to forecast?',action:'Forecast',direct:true,
    fields:[['Forecast inputs',[['latest','Latest month'],['prior','Earlier month'],['growth','Growth (%)']]]],
    examples:['What if 7,500 orders grow by 5%?','What if 9,000 orders fall by 10%?','What would R$ 120,000 in bookings become with 8% growth?','What is the December order forecast using November alone?','What is the December forecast for bookings using the two-month average?']},
  simulate:{title:'Simulate a scenario',help:'Estimate how much revenue remains after cancellations.',prompt:'What scenario would you like to try?',action:'Calculate',direct:true,
    fields:[['Your scenario',plan('')]],
    examples:['What remains from 8,000 orders at R$ 150 with 2% cancellations?','How much will 500 orders at R$ 90 earn with no cancellations?','What if 1,200 orders average R$ 120 with 5% cancellations?','How much is lost on 3,000 orders at R$ 75 if 4% cancel?','What remains from 7,500 orders at R$ 156.30 with 2% cancellations?']},
  optimize:{title:'Compare two plans',help:'Compare expected revenue or cancellation rates. You can set a cancellation limit.',prompt:'Which plans would you like to compare?',action:'Compare',direct:true,
    fields:[['Plan A',plan('A')],['Plan B',plan('B')]],
    examples:['Which earns more, 8200 orders at 150 with 3% cancellations or 7700 orders at 159 with 1.5%?','Which fits a 2% limit, 8200 orders at 150 with 3% cancellations or 7700 orders at 159 with 1.5%?','Which has a lower cancellation rate, 1200 orders at 75 with 5% or 900 orders at 90 with 2%?','Does either fit a 1% limit, 1000 orders at 100 with 3% or 800 orders at 120 with 2%?','Is 100 orders at 50 with 0% better than 200 orders at 25 with 0%?']},
  verify:{title:'Verify a result',help:'Review the saved model tests or compare a calculation with a reference.',prompt:'What would you like to verify?',action:'Verify',
    fields:[['Check two values',[['expected','Expected value'],['actual','Actual value']]]],
    examples:['Which AI model answered faster?','Did both models match the reference answer?','Which model used fewer tokens?','What SQL did the model use for the top categories?','Do order and booking totals match the reference figures?']},
  remember:{title:'Remember a decision',help:'Save a note in this tab or check your planned capacity against November demand.',prompt:'What would you like to review?',action:'Check',
    fields:[['Replay November 2017',[['capacity','Planned order capacity']]]],
    examples:['Would capacity for 6,000 orders cover November 2017?','What if we planned for 8,000 orders in November?','How many orders would exceed October capacity in November?','How much spare capacity would 9,000 slots leave?','What decisions have I saved in this tab?']},
  atlas:{title:'Sales atlas',help:'Explore a Brazilian state or find the leaders in orders, revenue and customers.',prompt:'Which part of Brazil would you like to explore?',action:'Open atlas',
    examples:['Which state leads by revenue?','How many orders came from São Paulo?','Where are the most customers?','Show revenue for Rio de Janeiro','Show orders in Minas Gerais']}
}
const fail=(s:string):never=>{throw new Error(s)}
function read(v:V,k:string,title:string,whole=false,min=0,max=whole?1e7:1e10){
  const s=(v[k]||'').trim(), n=parsed(s)
  if(!s)return fail('Enter '+title+'.')
  if(!Number.isFinite(n)||n<min||n>max||(whole?!Number.isInteger(n):Number(n.toFixed(2))!==n))return fail('For '+title+', use '+(whole?'a whole number':'a number with up to two decimal places')+' from '+num(min)+' to '+num(max)+'.')
  return n
}
const cents=(n:number)=>Math.round(n*100)
function offer(v:V,source:Currency,id=''){
  const s=id?' for plan '+id:''
  const n=read(v,'n'+id,'orders'+s,true),a=cents(read(v,'a'+id,'average order value'+s,false,0,1e5*currencies[source].rate/100)),r=read(v,'r'+id,'cancellations (%)'+s,false,0,100)
  const gross=n*a
  const kept=Number((BigInt(gross)*BigInt(10000-cents(r))+5000n)/10000n)
  return {n,a,r,id,gross,kept}
}
export function calculate(page:Page,v:V,source:Currency='BRL',target:Currency=source):Result{
  const {money:price,signedMoney}=amounts(target,source)
  const quantity=(n:number)=>v.kind==='money'?price(n*100):num(n,2)
  const maxAmount=1e10*currencies[source].rate/100
  switch(page){
    case 'detect':{
      const a=read(v,'start','the previous value'),b=read(v,'end','the current value')
      return {card:{name:b>a?'Increase':b<a?'Decrease':'No change',value:a===0?change(b,quantity):growth(a,b),answer:'From '+quantity(a)+' to '+quantity(b)+'. The difference is '+change(b-a,quantity)+'.',calculation:a?'(Current − previous) ÷ previous × 100.':'Percentage growth is undefined when the previous value is zero.'}}
    }
    case 'investigate':{
      const n=read(v,'start','previous orders',true),m=read(v,'end','current orders',true),a=cents(read(v,'old','previous order value',false,0,1e5*currencies[source].rate/100)),b=cents(read(v,'new','current order value',false,0,1e5*currencies[source].rate/100))
      const x=(m-n)*a,y=m*(b-a)
      return {card:{name:'Change in bookings',value:signedMoney(x+y),answer:'Bookings went from '+price(n*a)+' to '+price(m*b)+'.',details:[['Order volume effect',signedMoney(x)],['Order value effect',signedMoney(y)]],calculation:'Value the extra orders at the earlier average, then apply the change in average value to the current order count.'}}
    }
    case 'predict':{
      const money=v.metric==='bookings',both=v.method==='both'
      const a=read(v,'latest','the latest month',!money,0,money?maxAmount:1e7),b=both?read(v,'prior','the earlier month',!money,0,money?maxAmount:1e7):a
      const rate=read(v,'growth','growth (%)',false,-100,1000),base=(a+b)/2
      const total=Number((BigInt(money?cents(a)+cents(b):a+b)*BigInt(10000+cents(rate))+10000n)/20000n)
      return {card:{name:'Next month’s estimated '+(money?'bookings':'orders'),value:money?price(total):num(total)+' orders',answer:(both?'Two-month average':'Latest month')+' of '+(money?price(cents(base)):num(base,1))+' with '+pct(rate)+' growth. This estimate does not account for seasonality.',calculation:(both?'(Earlier + latest) ÷ 2':'Latest month')+' × (1 + growth ÷ 100).'}}
    }
    case 'simulate':{
      const s=offer(v,source)
      return {card:{name:'Revenue after cancellations',value:price(s.kept),answer:num(s.n)+' × '+price(s.a)+' × '+pct(100-s.r)+'. This assumes canceled orders have the same average value as other orders.',details:[['Before cancellations',price(s.gross)],['Lost to cancellations',price(s.gross-s.kept)]],calculation:'Orders × average order value × share of orders kept.'}}
    }
    case 'optimize':{
      const plans=[offer(v,source,'A'),offer(v,source,'B')],cap=v.limit?.trim()?read(v,'limit','maximum cancellations',false,0,100):100,rate=v.goal==='rate'
      const [a,b]=plans.filter(s=>s.r<=cap).sort((x,y)=>rate?x.r-y.r:y.kept-x.kept)
      const tie=b&&(rate?a.r===b.r:a.kept===b.kept)
      return {card:{name:rate?'Lowest cancellation rate':'Highest expected revenue',value:!a?'Neither plan qualifies':tie?'The plans tie':'Plan '+a.id,
        answer:!a?'Both rates exceed your '+pct(cap)+' limit.':!b?'Only plan '+a.id+' meets the '+pct(cap)+' cancellation limit.':tie?'Both plans have the same result for this goal.':rate?'The rate is lower by '+num(b.r-a.r,2)+' percentage points.':'Expected revenue is higher by '+price(a.kept-b.kept)+'.',
        details:plans.map(r=>['Plan '+r.id+' · '+pct(r.r)+' canceled',price(r.kept)+(r.r>cap?' · Over limit':'')]),calculation:'Expected revenue equals orders × average order value × share kept. Both plans assume equal average values for kept and canceled orders.'}}
    }
    case 'verify':{
      const a=cents(read(v,'expected','the expected value',false,-1e10)),b=cents(read(v,'actual','the actual value',false,-1e10))
      return {card:{name:'Value check',value:a===b?'Exact match':'Difference of '+quantity(Math.abs(b-a)/100),answer:'Expected '+quantity(a/100)+' · Actual '+quantity(b/100)+'.',calculation:'Compare both values to two decimal places.'}}
    }
    case 'remember':{
      const n=read(v,'capacity','planned capacity',true),diff=n-data.nov.orders
      return {card:{name:'November 2017 capacity check',value:diff===0?'Exact fit':num(Math.abs(diff))+(diff<0?' orders over capacity':' spare slots'),answer:'You planned for '+num(n)+' orders. November demand was '+num(data.nov.orders)+' orders.',calculation:'Planned capacity minus November orders.'}}
    }
    default:return fail('Type a question to continue.')
  }
}
const normalize=(t:string)=>t.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/−/g,'-')
function offerText(q:string,id=''):V{
  const n=q.match(/(-?\d[\d,.]*)\s*orders?\b/)?.[1]??q.match(/\borders?\s*[:=]\s*(-?\d[\d,.]*)/)?.[1]
  const a=q.match(/(?:\bat\b|average(?: order)?(?: value| price)?|aov|\beach\b|×|\bx\b)\s*(?:of|is|=|:)?\s*(?:r\$|brl|\$)?\s*(-?\d[\d,.]*)/)?.[1]??q.match(/(?:r\$|\$)\s*(-?\d[\d,.]*)/)?.[1]
  const r=q.match(/(-?[\d,.]+)\s*%/)?.[1]??(/no cancel/.test(q)?'0':undefined)
  return {['n'+id]:n||'',['a'+id]:a?.replace(/,$/,'')||'',['r'+id]:r||''}
}
export function interpret(page:Page,raw:string,unit:Currency='BRL',target:Currency=unit):Result{
  const source=questionUnit(raw,unit)
  const run=(workspace:Page,v:V)=>calculate(workspace,v,source,target)
  const kind=/revenue|sales|bookings?|amount|price|money|r\$|₹|\$|\b(?:brl|inr|usd)\b/i.test(raw)?'money':'number'
  const q=normalize(normalizeMarkers(raw)).replace(/[?.!]+$/g,'').replace(/(\d)\s*(?:percentage|percent|per cent)\b/g,'$1%')
  if(!q)return fail('Type a question or choose one of the examples.')
  const values=(q.replace(/\b20(?:16|17|18)\b(?!\s*orders?)/g,'').match(/-?\d[\d,.]*/g)??[]).map(n=>n.replace(/[.,]+$/,''))
  if(page==='atlas'){
    const state=data.areasByState.find(a=>q===a.code.toLowerCase()||q.includes(normalize(a.name)))
    if(!state&&!/(state|brazil|^map$|most customers|^orders$|^revenue$|^customers$|^sales$|ranking)/.test(q))return fail('Enter a Brazilian state name or abbreviation, or choose a ranking from Examples.')
    return {view:'atlas',state:state?.code,measure:/order/.test(q)?'orders':/customer|buyer/.test(q)?'customers':'revenue'}
  }
  if(page==='remember'){
    if(/saved|decisions|notes/.test(q))return {view:'list'}
    if(/capacity|slots|planned|orders?/.test(q)&&values.length)return run(page,{capacity:values[0]})
    if(/october/.test(q)&&/capacity/.test(q))return run(page,{capacity:String(data.oct.orders)})
    return fail('Include a number of orders for a capacity check. Use Write a note to record another decision.')
  }
  if(page==='predict'){
    const money=/bookings?|sales|revenue|r\$/.test(q),rate=q.match(/(-?[\d,.]+)\s*%/)?.[1]
    const growth=rate?((/fall|drop|decline|decrease|shrink|lower|down/.test(q)&&!rate.startsWith('-')?'-':'')+rate):'0'
    const metric=money?'bookings':'orders'
    const figures=(q.replace(/-?[\d,.]+\s*%|\b20(?:16|17|18)\b(?!\s*orders?)/g,'').match(/-?\d[\d,.]*/g)??[]).map(n=>n.replace(/[.,]+$/,''))
    if(figures.length&&(/orders?|bookings?|sales|revenue|growth|forecast|r\$/.test(q)||rate)){
      if(!rate&&!/flat|unchanged|no growth/.test(q))return fail('Include a growth percentage or use Enter numbers.')
      return run(page,{latest:figures.at(-1)!,prior:figures[0],growth,metric,method:figures.length===2?'both':'last'})
    }
    if(/november|december|next month|two.month|average|last month/.test(q)&&/orders?|sales|bookings?|forecast|revenue/.test(q)){
      const r=calculate(page,{latest:String(money?data.nov.bookingsCents/100:data.nov.orders),prior:String(money?data.oct.bookingsCents/100:data.oct.orders),growth,metric,method:/average|two.month/.test(q)?'both':'last'},'BRL',target)
      r.card!.name='December 2017 estimate · '+metric
      return r
    }
    return fail('Include orders or bookings and a growth rate, or choose Enter numbers.')
  }
  if(page==='optimize'){
    const limit=q.match(/([\d,.]+)\s*%\s*(?:limit|cap|maximum)/)?.[1]??q.match(/(?:limit|cap|maximum)\s*(?:of|is|:|=)?\s*([\d,.]+)\s*%/)?.[1]??''
    const [a,b]=q.replace(/(?:limit|cap|maximum)\s*(?:of|is|:|=)?\s*[\d,.]+\s*%|[\d,.]+\s*%\s*(?:limit|cap|maximum)/,'').split(/\b(?:vs|versus|or|better than|and plan b|compared (?:with|to))\b/)
    if(!a||!b)return fail('Describe two plans separated by “or”. Include orders, average value and cancellation percentage for each.')
    return run(page,{...offerText(a,'A'),...offerText(b,'B'),limit,goal:/fewer cancel|lower cancel|lowest cancel/.test(q)?'rate':'revenue'})
  }
  if(page==='verify'){
    if(values.length===2&&!/model|benchmark|token|gpt|question/.test(q))return run(page,{kind,expected:values[0],actual:values[1]})
    if(/reference figures|booking|order total|numbers|reconcile|numerical|sales totals/.test(q))return {view:'check'}
    if(/sql|categor|ai model|benchmark|models?|token|speed|accurac|match rate|runs|20b|120b|latency/.test(q))return {view:'verify',metric:/token/.test(q)?1:/accurac|match|correct/.test(q)?2:0,tab:/sql/.test(q)?1:0}
    return fail('Ask about model results, compare two numbers or check the Olist totals.')
  }
  if(/profit|margin|tax|discount|refund|currency|exchange rate/.test(q))return fail('This demo covers orders, gross bookings and delivery rates. It lacks that cost or pricing data.')
  if(page==='simulate'||(/orders?/.test(q)&&/cancel|%/.test(q)&&values.length>=2)){
    const p=offerText(q)
    if(!p.n||!p.a||!p.r)return fail('Include orders, average order value and a cancellation percentage. Type 0% for no cancellations.')
    return run('simulate',p)
  }
  if((page==='detect'||page==='investigate')&&values.length===2&&/from|vs|versus|compare| to |change|difference/.test(q)&&!/%|cancel| at |r\$.*orders/.test(q))return run('detect',{kind,start:values[0],end:values[1]})
  if(page==='investigate'){
    if(values.length===4&&/orders/.test(q))return run(page,{start:values[0],old:values[1],end:values[2],new:values[3]})
    if(/seller/.test(q))return {view:'investigate',tab:2,metric:/late|delay/.test(q)?2:/order/.test(q)?1:0}
    if(/customer|buyer|inactive|loyal/.test(q))return {view:'investigate',tab:1}
    if(/risk|brier|delivery model/.test(q))return {view:'investigate',tab:3}
    if(/drove|drivers?|why|explain|change|shift|effect|increase|decrease|compare|growth/.test(q)&&/bookings?|sales|orders?|november|october|delivery|late/.test(q))return {view:'investigate',tab:0}
  }
  if(page==='detect'&&values.length===0){
    if(/alerts?|problems?|pressure|warning/.test(q))return {view:'detect',tab:2}
    if(/(state|region)/.test(q)&&/most|rank|compare|lead|highest|breakdown/.test(q))return {view:'detect',tab:1,metric:/average/.test(q)?2:/orders/.test(q)?1:0}
    if(/overview|summary|sales review|dashboard|total orders and gross|all sales/.test(q))return {view:'detect',tab:0}
    if(/change|growth|compare|trend|versus|increase|decrease|difference/.test(q)&&/orders?|delivery|late|bookings?|sales|revenue/.test(q))return {view:'detect',tab:0,metric:/late|delivery/.test(q)?2:/orders?/.test(q)?1:0}
  }
  if(/lowest|least|fewest|bottom/.test(q)&&/state/.test(q))return fail('Open Sales atlas to see the complete state rankings.')
  const item=answer(q.replace(/which five states/,'top 5 states').replace(/which three states/,'top 3 states'),data,source,target)
  if(item.name==='Try a different question')return fail('Try an order total, a state ranking or a delivery question for October or November 2017. Open Examples for supported formats.')
  return {card:item}
}
