import {useState} from 'react'
import {Bookmark} from 'lucide-react'
import {useCurrency} from './Currency'
import {num,lateRate} from './metrics'
import {Monthly,Switch} from './Reports'
import {useData} from './Data'
import {pct,share,change,growth} from './dataModel'
type Save=(title:string,detail:string)=>void
function Customers(){
  const {money}=useCurrency()
  const {segments}=useData()
  const total=segments.reduce((sum,r)=>sum+r.count,0)
  return <section className="p-card"><h2>Customer segments</h2>
    <p className="d-lead">{num(total)} distinct buyers with delivered orders</p>
    <div className="d-parts" aria-hidden="true">{segments.map(s=><div key={s.name} style={{backgroundColor:s.color,flex:s.count}}/>)}</div>
    <div className="d-pair">{segments.map((s,i)=><article className="d-summary" key={s.name}>
      <h3><i style={{background:s.color}}/>{s.name}</h3>
      <div className="p-row"><b className="d-value">{num(s.count)}</b><b style={{color:s.color}}>{share(s.count,total,2)}</b></div>
      <dl><div><dt>Spend</dt><dd>{money(s.spend)}</dd></div><div><dt>Avg. orders</dt><dd>{num(s.orders,2)}</dd></div><div><dt>Avg. days since last order</dt><dd>{num(s.days,1)}</dd></div></dl>
    </article>)}</div>
    <aside className="p-action"><div><h2>Retention opportunity</h2><p>{share(segments[1].count,total,2)} of buyers are in the inactive group. Compare first-time and repeat buyers in this group before planning a return offer.</p></div></aside>
  </section>
}
function Sellers({initial=0}:{initial?:number}){
  const {money}=useCurrency()
  const {sellers}=useData()
  const [metric,set]=useState(initial)
  const key=metric===0?'cents':metric===1?'orders':'late'
  const ranked=[...sellers].sort((a,b)=>b[key]-a[key])
  return <section className="p-card"><div className="p-row"><h2>Sellers</h2><Switch names={['Revenue','Orders','Late rate']} index={metric} select={set} label="Rank sellers by"/></div>
    <p className="d-lead">Rankings compare these eight anonymized sellers.</p>
    <div className="p-scroll"><table className="d-rank"><thead><tr><th>Seller</th><th>Orders</th><th>Revenue</th><th>Canceled</th><th>Late</th></tr></thead>
    <tbody>{ranked.map(s=><tr key={s.name}><td>{s.name}<div className="p-track"><div style={{width:100*s[key]/(ranked[0][key]||1)+'%'}}/></div></td><td>{num(s.orders)}</td><td>{money(s.cents)}</td><td>{pct(s.canceled)}</td><td>{pct(s.late)}</td></tr>)}</tbody></table></div>
  </section>
}
function Delivery(){
  const {risk:r,changed}=useData()
  return <section className="p-card"><h2>Delivery risk</h2>
    <p className="d-lead">{changed('risk')?'Your delivery estimates':'Validation began 1 June 2018 · Data as of 17 October 2018'}</p>
    <div className="d-pair d-calm">
      <article><h3>Overall late delivery rate</h3><b className="d-value">{pct(r.late)}</b><p className="d-lead">{num(r.orders)} validation orders · {num(r.missing)} missing outcomes</p></article>
      <article><h3>{r.baseline===r.model?'Scores are equal':r.baseline<r.model?'Baseline scored better':'Delivery model scored better'}</h3><p className="d-lead">The delivery model’s Brier score differs from the baseline by {num(Math.abs(r.model-r.baseline),6)}. A lower score indicates better probability estimates.</p></article>
    </div>
    <dl className="d-neutral"><div><dt>Baseline</dt><dd>{num(r.baseline,6)}</dd></div><div><dt>Delivery model</dt><dd>{num(r.model,6)}</dd></div><div><dt>State and promised week</dt><dd>{num(r.week,6)}</dd></div></dl>
  </section>
}
export function Investigate({save,tab,select,metric}:{metric?:number,save:Save,tab:number,select:(tab:number)=>void}){
  const {signedMoney}=useCurrency()
  const {oct,nov,volume,orderValue,delta,riskDiff,custom}=useData()
  return <><div className="d-tabs" role="group" aria-label="Investigation views">{['Investigation','Customers','Sellers','Delivery risk'].map((t,i)=><button key={t} aria-pressed={i===tab} onClick={()=>select(i)}>{t}</button>)}</div>
    {tab===1?<Customers/>:tab===2?<Sellers initial={metric}/>:tab===3?<Delivery/>:<>
      <div className="p-columns"><Monthly/><section className="p-card">
        <div className="p-kicker">November 2017</div><h2 className="d-spaced">What changed bookings?</h2>
        <dl className="d-neutral"><div><dt>Order volume effect</dt><dd>{signedMoney(volume)}</dd></div><div><dt>Order value effect</dt><dd>{signedMoney(orderValue)}</dd></div><div><dt>Net change</dt><dd>{signedMoney(delta)}</dd></div></dl>
        <p className="p-caption">The volume effect uses October’s average order value. The remaining difference comes from the change in value per order.</p>
        <p className="p-caption">Cancellations went from {num(oct.cancellations)} of {num(oct.orders)} orders to {num(nov.cancellations)} of {num(nov.orders)}.</p>
      </section></div>
      <aside className="p-action"><div><h2>Check delivery capacity</h2><p>The late delivery rate changed by {change(riskDiff,x=>num(x,2))} percentage points. Compare promised and actual delivery dates by destination.</p></div>
        <button className="p-open" onClick={()=>save('Review delivery capacity',(custom?'Custom scenario · ':'')+'October to November 2017 · Bookings '+growth(oct.bookingsCents,nov.bookingsCents)+'. Late rates were '+pct(lateRate(oct))+' and '+pct(lateRate(nov))+'.')}><Bookmark/>Save to Remember</button></aside>
    </>}
  </>
}
export function Checks(){
  const {money}=useCurrency()
  const {all,nov,delivered,volume,orderValue,targets}=useData()
  const values=[
    ['Orders across all destinations',all.orders,targets.orders,num],
    ['Gross bookings across all destinations',all.cents,targets.bookings,money],
    ['November change from volume and order value',volume+orderValue,targets.delta,money],
    ['November gross less delivered bookings',nov.bookingsCents-delivered,targets.gap,money]
  ] as const
  return <section className="p-card p-history"><div className="p-row"><h2>Numerical reconciliation</h2></div><p className="d-lead">{values.filter(v=>v[1]===v[2]).length} of {values.length} calculations matched the reference values.</p>
    <dl className="d-neutral">{values.map(([name,actual,reference,fmt])=><div key={name}><dt>{name}</dt><dd>{fmt(actual)} · {actual===reference?'Match':'Expected '+fmt(reference)}</dd></div>)}</dl></section>
}
