import {useState} from 'react'
import {go} from './navigation'
import {shade} from '../src/sales-atlas/Parcel'
import {Flag} from '../src/sales-atlas/Symbols'
import {Locator} from '../src/sales-atlas/MapView'

import snapshot from './evidence.json'
import {useData} from './Data'
import {pct,share,change,growth} from './dataModel'
import {useCurrency} from './Currency'
import {num,lateRate} from './metrics'


export function Switch({names,index,select,label}:{names:string[],index:number,select:(i:number)=>void,label:string}) {
  return <div role="group" aria-label={label} className="p-switch">
    {names.map((name,i)=><button key={name} type="button" onClick={()=>select(i)} aria-pressed={i===index}>{name}</button>)}
  </div>
}
export function Bars({rows}:{rows:{label:string,value:number,text:string}[]}) {
  const max=Math.max(...rows.map(r=>r.value))
  return <div aria-live="polite" className="p-compare">
    {rows.map(row=><div key={row.label}>
      <p><span>{row.label}</span><b>{row.text}</b></p>
      <div className="p-track" aria-hidden="true"><div style={{width:(max?100*row.value/max:0)+'%'}}/></div>
    </div>)}
  </div>
}
export function Monthly({initial=0}:{initial?:number}){
  const {money}=useCurrency()
  const [view,select]=useState(initial)
  const names=['Bookings','Orders','Late rate']
  const display=[(x:number)=>money(x),(x:number)=>num(x),(x:number)=>num(x,2)+'%']
  const {oct,nov,riskDiff,quantity,changed}=useData()
  const changes=[growth(oct.bookingsCents,nov.bookingsCents),growth(oct.orders,nov.orders),change(riskDiff,v=>num(v,2)+' pp')]
  return <section className="p-card">
    <div className="p-row"><h2>Monthly comparison</h2>
      <Switch names={names} index={view} select={select} label="Business metric"/></div>
    <div className="p-bignum" data-risk={view===2?riskDiff>0:changes[view].startsWith('−')}>{changes[view]} <small>{['gross bookings','orders placed','percentage points'][view]}</small></div>
    <Bars rows={[oct,nov].map(m=>{
      const value=[m.bookingsCents,m.orders,lateRate(m)][view]
      return {label:m.month+' '+m.year,value,text:display[view](value)}
    })}/>
    <p className="p-caption">{[
      'Gross bookings include item prices and freight across all order statuses, including cancellations.',
      'November saw '+quantity+'. Average order values were '+money(oct.bookingsCents/oct.orders)+' in October and '+money(nov.bookingsCents/nov.orders)+' in November.',
      'Late deliveries accounted for '+num(oct.late)+' of '+num(oct.measured)+' measured deliveries in October and '+num(nov.late)+' of '+num(nov.measured)+' in November.'
    ][view]}</p>
  </section>
}
export function Business({metric=0}:{metric?:number}){
  const {money,signedMoney}=useCurrency()
  const [scope,setScope]=useState(0)
  const {all,top,oct,nov,delta,volume,orderValue,story,delivered,changed}=useData()
  return <>
    <div className="p-intro focus-story"><div className="p-kicker"><Flag/> Brazil <i/> October to November 2017{changed('months')?' · Edited':''}</div>
    <h2>{changed('months')?story:'Orders surged. More deliveries ran late.'}</h2>
    <p>Gross bookings {delta===0?'held steady':delta>0?'grew by ':'fell by '}<strong>{delta!==0&&money(Math.abs(delta))}</strong> in November. The late delivery rate was <strong>{pct(lateRate(oct))}</strong> in October and <strong>{pct(lateRate(nov))}</strong> in November.</p></div>
    <div className="p-columns">
      <Monthly initial={metric}/>
      <section className="p-atlas" style={shade(top.code)}>
        <div><div className="p-kicker">Sales atlas <i/> 2016–2018</div><h2>{all.cents?top.name:'Brazil'}</h2>
        <p>{all.cents?<>{top.name} accounted for <strong>{share(top.revenueCents,all.cents)}</strong> of gross bookings across all dates, with {num(top.orders)} orders.</>:'Explore orders and customers across all 27 destinations.'}</p></div>
        {all.cents>0&&<Locator code={top.code}/>}
        <button className="p-open" onClick={()=>go('atlas')}>Explore sales atlas</button>
      </section>
    </div>
    <div className="p-columns more">
      <section className="p-card">
        <h2>What changed the total?</h2>
        <dl>
          <div><dt>Volume at October’s average</dt><dd className={volume<0?"negative":"positive"}>{signedMoney(volume)}</dd></div>
          <div><dt>Order value effect</dt><dd className={orderValue<0?"negative":"positive"}>{signedMoney(orderValue)}</dd></div>
          <div><dt>Change in gross bookings</dt><dd>{signedMoney(delta)}</dd></div>
        </dl>
        <p className="p-caption">The calculation uses the unrounded October average. It separates the two effects without assigning a cause.</p>
      </section>
      <section className="p-card">
        <h2>Which orders count?</h2>
        <Switch names={['All statuses','Delivered only']} label="November order status" index={scope} select={setScope}/>
        <div className="p-amount" aria-live="polite">{money(scope?delivered:nov.bookingsCents)}</div>
        <p className="p-caption">{scope?'Delivered orders account for '+money(delivered)+'. The gap to gross bookings is '+money(nov.bookingsCents-delivered)+'.':'The November investigation includes every status. Switch to delivered orders to see the difference.'}</p>
      </section>
    </div>
    <aside className="p-action"><div><h2>Where to investigate next</h2><p>Check delivery volume, customer groups and seller performance for signs of pressure.</p></div>
      <button className="p-open" onClick={()=>go('investigate')}>Investigate changes</button></aside>
  </>
}
const sql=`SELECT COALESCE(ct.product_category_name_english,
                p.product_category_name, 'uncategorized') AS category,
       ROUND(SUM(oi.price + oi.freight_value), 2) AS total_revenue_brl
FROM order_items oi
JOIN products p ON oi.product_id = p.product_id
LEFT JOIN category_translation ct
  ON p.product_category_name = ct.product_category_name
GROUP BY category
ORDER BY total_revenue_brl DESC
LIMIT 5`
export function Evaluation({initial=0,showSQL=false}:{initial?:number,showSQL?:boolean}){
  const [view,select]=useState(initial)
  const {stats,runs,changed}=useData()
  const diff=[stats[0].elapsed-stats[1].elapsed,stats[0].tokens-stats[1].tokens]
  const match=stats.reduce((n,r)=>n+r.exact,0)
  const edited=changed('runs')
  const first=diff[0]>0?'120B':'20B'
  const faster=diff[0]===0?'Both models took the same time on average.':'The '+first+' model averaged '+num(100*Math.abs(diff[0])/Math.max(stats[0].elapsed,stats[1].elapsed),1)+'% less time in these runs.'
  return <>
    <div className="p-intro"><div className="p-kicker">Text to SQL <i/>{edited?'Hypothetical results':'Saved results'}</div>
      <h2>Model evaluation</h2><p>{snapshot.question}</p>
    </div>
    <div className="p-columns">
      <section className="p-card">
        <div className="p-row"><h2>Model comparison</h2>
          <Switch label="Comparison metric" names={['Time','Tokens','Match rate']} index={view} select={select}/></div>
        <div className="p-bignum">{[num(Math.abs(diff[0]),2)+' s',num(Math.abs(diff[1]),1),match+' of '+runs.length][view]} <small>{[
          diff[0]?'less time with '+first:'difference',diff[1]?'fewer tokens with '+(diff[1]>0?'120B':'20B'):'difference','exact matches'][view]}</small></div>
        <Bars rows={stats.map(s=>{
          const value=[s.elapsed,s.tokens,s.rate][view]
          return {label:'GPT-OSS '+s.model+' · '+s.count+' runs',value,text:[num(value,2)+' s',num(value,1),pct(value)][view]}
        })}/>
        <p className="p-caption">{['Time is the mean end-to-end latency per run. Lower is faster.','Tokens are the average reported per run. The totals do not establish cost.','The match rate counts how often the answer agreed with the reference.'][view]}</p>
      </section>
      <section className="p-card p-note">
        <div className="p-kicker">{edited?'Your comparison':'What this shows'}</div>
        <h2>{match===runs.length?'Both models matched the reference.':match+' of '+runs.length+' answers matched.'}</h2>
        <p>{faster} One question and unequal trial counts leave overall accuracy and speed open.</p>
        <p>{edited?'These numbers reflect your inputs. The original benchmark stays unchanged.':'A wider test would repeat different questions an equal number of times.'}</p>
      </section>
    </div>
    <section className="p-card p-history"><h2>{edited?'Five example runs':'Five saved runs'}</h2>
      <div className="p-scroll"><table><thead><tr>{['Run','Model','Time','Tokens','Result'].map(k=><th key={k}>{k}</th>)}</tr></thead>
        <tbody>{runs.map((r,i)=><tr key={i}>
          <td>Run {i+1}</td><td>GPT-OSS {r.model}</td><td>{num(r.ms/1000,2)} s</td>
          <td>{num(r.tokens)}</td><td>{r.match==='exact_match'?'Exact match':'Review'}</td>
        </tr>)}</tbody></table></div>
      <details open={showSQL}><summary>Inspect the saved SQL from GPT-OSS 120B</summary><pre><code>{sql}</code></pre>
      <p className="p-caption">The query groups line items by category and adds freight once per item. Five rows came back. The two models used different column names for the same calculation.</p></details>
    </section>
  </>
}

// Replace both URL placeholders here before publishing.
export function AuthorCredit(){
  return <span className="fx-author">Built by Jothi Rajkumar · <a href="https://github.com/jothirajkumar-cloud" target="_blank" rel="noopener noreferrer">GitHub</a> · <a href="https://www.linkedin.com/in/jothi-rajkumar-a2352b348" target="_blank" rel="noopener noreferrer">LinkedIn</a></span>
}

export function Credit(){
  return <footer className="p-credit"><div className="p-wrap">
    <span>Saved decisions stay in this tab until you refresh.</span>
    <AuthorCredit/>
    <span><a href="https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce" target="_blank" rel="noreferrer">Olist dataset</a> · <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" target="_blank" rel="noreferrer">CC BY-NC-SA 4.0</a></span>
  </div></footer>
}
