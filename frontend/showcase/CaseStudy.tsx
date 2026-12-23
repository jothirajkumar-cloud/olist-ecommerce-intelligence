import {ArrowRight, ArrowUpRight, ChartNoAxesCombined, MapPin, ShoppingBag, Users} from 'lucide-react'
import {Flag} from '../src/sales-atlas/Symbols'
import {useCurrency} from './Currency'
import {useData} from './Data'
import {Bars} from './Reports'
import {pct, share} from './dataModel'
import {num, lateRate} from './metrics'
import type {Page} from './navigation'
import './case-study.css'

const workspaces: [Page,string,string][] = [
  ['detect','Detect','Compare bookings, orders and delays.'],
  ['atlas','Sales Atlas','Rank states on a map.'],
  ['ask','Ask','Ask in English and inspect generated SQL.'],
  ['investigate','Investigate','Explain growth and assess delivery risk.'],
  ['predict','Predict','Forecast orders or bookings.'],
  ['simulate','Simulate','Estimate revenue after cancellations.'],
  ['optimize','Optimize','Compare plans under a cancellation limit.'],
  ['verify','Verify','Compare GPT-OSS 20B and 120B on one question.'],
  ['remember','Remember','Save decisions and replay demand.']
]

export function CaseStudy(){
  const {money}=useCurrency()
  const {all,oct,nov,areasByState,segments,risk}=useData()
  const buyers=segments.reduce((n,s)=>n+s.count,0)
  const leaders=[...areasByState].sort((a,b)=>b.revenueCents-a.revenueCents).slice(0,3)
  const leadingShare=share(leaders.reduce((n,s)=>n+s.revenueCents,0),all.cents)
  const increase=(a:number,b:number)=>num((b/a-1)*100,1)+'%'
  const fall=num(100*(1-(nov.bookingsCents/nov.orders)/(oct.bookingsCents/oct.orders)),1)+'%'
  return <article className="w-main cs" aria-label="Olist case study">
    <div className="cs-intro">
      <div className="p-intro">
        <div className="p-kicker"><Flag/> Olist Brazil <i/> 2016–2018</div>
        <h1>Can deliveries keep up with sales?</h1>
        <h2>The problem</h2>
        <p>A marketplace manager needs to trace revenue, explain sales changes and spot deliveries at risk before the next promotion.</p>
        <a className="p-open" href="#detect">Open dashboard <ArrowRight aria-hidden="true"/></a>
      </div>
      <section className="p-card cs-chart">
        <h2>Late delivery rate</h2>
        <Bars rows={[oct,nov].map(m=>({label:m.month+' '+m.year,value:lateRate(m),text:pct(lateRate(m))}))}/>
        <p className="p-caption">The late rate more than doubled as gross bookings grew <strong>{increase(oct.bookingsCents,nov.bookingsCents)}</strong>. I’d check delivery capacity first.</p>
      </section>
    </div>

    <section className="cs-data">
      <h2>The data</h2>
      <p className="d-lead">Olist Brazil, 2016–2018. My separate analysis covers <strong>3,095 sellers</strong>.</p>
      <div className="d-kpis">
        <div><span><ChartNoAxesCombined/>Gross bookings</span><strong>{money(all.cents)}</strong></div>
        <div><span><ShoppingBag/>Orders</span><strong>{num(all.orders)}</strong></div>
        <div><span><Users/>Buyers with deliveries</span><strong>{num(buyers)}</strong></div>
        <div><span><MapPin/>States and districts</span><strong>{areasByState.length}</strong></div>
      </div>
      <div className="cs-clean"><h3>Data cleaning</h3>
        <p>Distinct order IDs prevent duplicates. Late rates exclude missing dates. Gross bookings sum item prices and freight across all statuses, including cancelled and unavailable orders. Payment totals are excluded.</p>
      </div>
    </section>

    <div className="d-pair cs-findings">
      <section className="p-card">
        <h2>Key findings</h2>
        <p>São Paulo, Rio de Janeiro and Minas Gerais generated <strong>{leadingShare}</strong> of bookings. São Paulo contributed <strong>{money(leaders[0].revenueCents)}</strong> ({share(leaders[0].revenueCents,all.cents)}).</p>
        <p>Delivered revenue peaked in November 2017. Order volume rose <strong>{increase(oct.orders,nov.orders)}</strong> from October while average order value fell <strong>{fall}</strong>.</p>
        <p><strong>{pct(risk.late)}</strong> of measured deliveries were late overall.</p>
      </section>
      {/* These findings are from Jothi’s separate analysis, outside the demo aggregates. */}
      <section className="p-card">
        <h2>My separate analysis</h2>
        <p><strong>98.7%</strong> of buyers ordered once. The top 100 sellers generated <strong>42.8%</strong> of revenue.</p>
        <p>Alagoas had the highest late rate (<strong>23.93%</strong>). Deliveries took longest in Roraima, averaging <strong>29.3 days</strong>.</p>
      </section>
    </div>

    <section className="p-card cs-built">
      <h2>What I built</h2>
      <p>My React and TypeScript dashboard groups buyers by recency, frequency and monetary value (RFM).</p>
      <div className="cs-links">{workspaces.map(([id,title,description])=>
        <a key={id} href={'#'+id}><strong>{title}<ArrowUpRight aria-hidden="true"/></strong>{description}</a>)}</div>
    </section>
    <div className="d-pair">
      <section className="p-card">
        <h2>Honest limitations</h2>
        <p>This 2016–2018 demo uses saved answers and browser calculations. No live model runs here. The naive forecast ignores seasonality.</p>
        <p>The baseline beat my delivery-risk model on Brier score (<strong>{num(risk.baseline,6)}</strong> vs <strong>{num(risk.model,6)}</strong>). Lower is better.</p>
      </section>
      <section className="p-card">
        <h2>What I would do next</h2>
        <p>I’d connect a live SQL and LLM backend, test dispatch history for delivery risk, add seasonal forecasts and analyse Portuguese review sentiment.</p>
      </section>
    </div>
  </article>
}
