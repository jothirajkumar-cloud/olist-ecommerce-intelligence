import {useState} from 'react'
import {ChevronDown, Lightbulb} from 'lucide-react'
import type {S} from './service'
import {count,money,pct,reportDate} from './display'

const colors:Record<string,string>={
 high_value:'#205bba',inactive:'#a85b13',loyal:'#087b67',regular:'#7263bd'
}
const label=(text:string)=>text.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())
const tone=(key:string)=>colors[key]||'#526b82'
const prob=(value?:number|null)=>value==null?'—':pct(100*value)
const score=(value?:number|null)=>value==null?'—':value.toFixed(6)

function Facts({items}:{items:[string,string][]}){
 return <dl className="facts">{items.map(([term,value])=>
   <div key={term}><dt>{term}</dt><dd>{value}</dd></div>
 )}</dl>
}

export function CustomerView({data:d}:{data:S['Customers']}){
 const total=d.segments.reduce((n,s)=>n+s.customers,0)
 const inactive=d.segments.find(s=>s.segment==='inactive')
 if(!total)return <p>No customers with delivered orders were found.</p>
 return <div className="insight">
   <div className="insight-sub">{count(total)} distinct buyers with delivered orders · {reportDate(d.reference_date)}</div>
   <div className="mix-strip" aria-hidden="true">{d.segments.map(s=>
     <i key={s.segment} style={{backgroundColor:tone(s.segment),width:100*s.customers/total+'%'}}/>
   )}</div>
   <div className="mix-grid" role="list" aria-label="Customer segments">
     {d.segments.map(s=><section role="listitem" className="mix-block" key={s.segment}>
       <h3><i style={{backgroundColor:tone(s.segment)}}/>{label(s.segment)}</h3>
       <div className="mix-main"><b>{count(s.customers)}</b><strong style={{color:tone(s.segment)}}>{pct(100*s.customers/total)}</strong></div>
       <dl>
         <div><dt>Spend</dt><dd>{money(s.monetary_brl)}</dd></div>
         <div><dt>Avg. orders</dt><dd>{s.mean_frequency.toFixed(2)}</dd></div>
         <div><dt>Avg. days since last order</dt><dd>{s.mean_recency_days.toFixed(1)}</dd></div>
       </dl>
     </section>)}
   </div>
   {inactive&&inactive.customers>0&&<div className="insight-hint">
     <Lightbulb aria-hidden="true"/><div><h3>Retention opportunity</h3>
     <p>{pct(inactive.customers*100/total)} of buyers were inactive at the cutoff. Compare first-time and repeat buyers in this group before planning a return offer.</p>
     </div></div>}
   <div className="pair"><span>Median spend per buyer</span><strong>{money(d.median_spend_brl)}</strong></div>
   <details><summary>How buyers are grouped</summary><p>{d.rules}</p><p>Each person belongs to one group. Percentages use buyers with delivered orders, so the total may differ from the dashboard.</p></details>
 </div>
}

type Sort='revenue_brl'|'orders'|'late_pct'|'cancellation_pct'
const options:[Sort,string][]=[['revenue_brl','Revenue'],['orders','Orders'],['late_pct','Late delivery rate'],['cancellation_pct','Cancellation rate']]
function sellerID(id:string){
 return id.length>15?id.slice(0,7)+'…'+id.slice(-5):id
}
export function SellerView({data:d}:{data:S['Sellers']}){
 const [sort,setSort]=useState<Sort>('revenue_brl')
 if(!d.sellers.length)return <p>No sellers were returned.</p>
 const list=[...d.sellers].sort((a,b)=>(b[sort]??-1)-(a[sort]??-1))
 const top=list[0][sort]??0
 return <div className="insight">
   <div className="between seller-head">
    <p>{count(list.length)} sellers in this report. Expand a row for its full ID and delivery details.</p>
    <label className="compact">Rank by<select value={sort} onChange={e=>setSort(e.target.value as Sort)}>
     {options.map(([key,name])=><option key={key} value={key}>{name}</option>)}
    </select></label>
   </div>
   <div className="seller-grid seller-labels" aria-hidden="true">
     <span>Seller ID</span><span>Orders</span><span>Revenue</span><span>Canceled</span><span>Late</span><span/>
   </div>
   {list.map((s,i)=>{
     const value=s[sort]
     const bar=value!=null&&top>0?Math.max(0,100*value/top):0
     return <details className="seller-row" key={s.seller}>
       <summary className="seller-grid">
        <span className="seller-key"><b>{i+1}</b><span title={s.seller}>{sellerID(s.seller)}</span></span>
        <span><small>Orders</small>{count(s.orders)}</span>
        <span><small>Revenue</small>{money(s.revenue_brl)}</span>
        <span><small>Canceled</small>{pct(s.cancellation_pct)}</span>
        <span><small>Late</small>{pct(s.late_pct)}</span>
        <ChevronDown aria-hidden="true"/>
        <i aria-hidden="true" className="seller-meter"><i style={{width:bar+'%'}}/></i>
       </summary>
       <div className="seller-body">
        <p>Seller ID <code>{s.seller}</code></p>
        <div>Measured deliveries <b>{count(s.measured_deliveries)}</b></div>
        <div>Elevated risk <b>{s.elevated_risk==null?'Unavailable':s.elevated_risk?'Yes':'No'}</b></div>
       </div></details>
   })}
   <details><summary>How to read this ranking</summary><p>Each bar compares the selected metric with the highest value among the sellers shown. Higher cancellation and late delivery rates indicate more problems. A dash means no measurement is available.</p><p>{d.rules}</p></details>
 </div>
}

function Comparison({data:d}:{data:S['Delivery']}){
 const base=d.baseline_brier,model=d.brier_score
 const comparable=base!=null&&model!=null&&d.validation_orders>0
 const diff=comparable?model-base:null
 const status=diff===null?'Comparison unavailable':diff>0?'Baseline scored better':diff<0?'Model scored better':'Scores are tied'
 const relative=diff!=null&&base!=null&&base>0&&diff!==0?Math.abs(diff)*100/base:null
 return <section className="score-box">
  <h3>{status}</h3>
  <p>{relative!=null&&diff!=null?'The model’s Brier score was '+pct(relative)+(diff>0?' higher':' lower')+' than the baseline. ':''}Lower Brier scores indicate better probability estimates.</p>
  <Facts items={[['Baseline',score(base)],['Delivery model',score(model)],['State and promised week',score(d.state_promise_brier)]]}/>
 </section>
}
export function DeliveryView({data:d}:{data:S['Delivery']}){
 const regions=[...d.regions].sort((a,b)=>b.probability-a.probability)
 return <div className="insight">
   <div className="insight-sub">Validation began {reportDate(d.validation_start)} · Data as of <span title={d.as_of||undefined}>{reportDate(d.as_of)}</span></div>
   <Facts items={[['Overall late delivery rate',prob(d.overall_probability)],['Validation orders',count(d.validation_orders)],['Missing outcomes',count(d.validation_missing_outcomes)]]}/>
   <Comparison data={d}/>
   <h3>Late deliveries by region</h3>
   {regions.length?<><p>Observed rates among measured deliveries. Each range shows the 95% confidence interval.</p>
     <div className="region-list">{regions.map(r=>
      <div key={r.region}>
       <div><strong>{label(r.region)}</strong><small>{count(r.observations)} observations</small></div>
       <span className="region-rate">{prob(r.probability)}</span>
       <span className="region-range">{prob(r.lower_95)} – {prob(r.upper_95)}</span>
       <span className="region-bar" aria-hidden="true"><i style={{width:Math.min(100,Math.max(0,r.probability*100))+'%'}}/></span>
      </div>)}</div></>:<p>No regional estimates available.</p>}
   <details><summary>Method and limitations</summary>
    <p>{d.notes}</p>
    <div className="pair"><span>Model beats baseline</span><strong>{d.beats_baseline==null?'Unavailable':d.beats_baseline?'Yes':'No'}</strong></div>
    {d.as_of&&<div className="pair"><span>Data timestamp</span><strong>{d.as_of}</strong></div>}
   </details>
 </div>
}
