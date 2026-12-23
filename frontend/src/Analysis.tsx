import {CustomerView,SellerView,DeliveryView} from './Insights'
import {ForecastRange,RevenueBridge} from './Visuals'
import {Answer,AnswerChart,Suggestions} from './AnalystTools'
import {useState,useRef} from 'react'
import {type AskAccess} from './askAccess'
import {Link,useSearchParams} from 'react-router-dom'
import {api,useLoad,type S} from './service'
import {Data,fields,Plot,Status,title} from './ui'
import {Evaluation} from './Evaluation'
import type {EvaluationAccess} from './benchmarkData'
import {ResultMetrics} from './ResultMetrics'

export type Report=S['Investigation']|S['AgentResult']
function Context({tab}:{tab:string}){
 const load=useLoad<S['Customers']|S['Sellers']|S['Delivery']>(()=>tab==='Customers'?api('/intelligence/customers'):tab==='Sellers'?api('/intelligence/sellers',undefined,'?limit=20'):api('/intelligence/delivery-risk'),tab)
 const d=load.data
 return <section className="panel"><h2>{tab}</h2><Status state={load}/>
 {d&&('segments' in d?<CustomerView data={d}/>:'sellers' in d?<SellerView data={d}/>:<DeliveryView data={d}/>)}</section>
}
function Checks({d}:{d:S['Investigation']}){
 return <><h2>Numerical reconciliation</h2><h3>{d.checks.filter(c=>c.matched).length} of {d.checks.length} matched</h3><Data value={d.checks}/><h3>Provenance</h3><Data value={d.provenance}/></>
}
export function Investigate({report,update,enabled,agentSafe,memoryEnabled=enabled}:{memoryEnabled?:boolean,report?:Report,update:(r?:Report)=>void,enabled:boolean,agentSafe:boolean}){
 const [params]=useSearchParams()
 const [tab,set]=useState('Investigation')
 const [agent,toggle]=useState(false)
 const [byQuestion,setByQuestion]=useState(false)
 const [question,setQuestion]=useState('')
 const [focus,setFocus]=useState<'revenue'|'late_pct'|'cancellation_pct'>('revenue')
 const needsQuestion=agent||byQuestion
 const request=useLoad<Report>()
 const [saved,notice]=useState('')
 const a=report&&'investigation' in report?report:undefined
 const d=report&&('investigation' in report?report.investigation:report)
 return <><h1>Investigate</h1><div className="tabs">{['Investigation','Customers','Sellers','Delivery risk'].map(v=><button key={v} aria-pressed={tab===v} onClick={()=>set(v)}>{v}</button>)}</div>
 {tab!=='Investigation'?<Context key={tab} tab={tab}/>:<>
 <form className="panel" onSubmit={async e=>{
   e.preventDefault()
   const f=fields(e.currentTarget)
   const text=question.trim()
   if(request.busy||(agent&&!agentSafe)||(needsQuestion&&text.length<3))return
   notice('')
   update()
   const r=await request.run(()=>agent
     ?api('/intelligence/agent',{question:text})
     :api('/intelligence/investigate',{
       ...(byQuestion?{question:text}:{anomaly:focus}),
       month:f.month||null,save:memoryEnabled&&!!f.save
     }))
   if(r){
     update(r)
     if(!agent&&memoryEnabled&&f.save)notice('memory_id' in r&&r.memory_id?'Investigation saved.':'Save unconfirmed. Check decision memory before retrying.')
   }
 }}>
 <div className="row">
 {!agent&&<div className="switch" role="group" aria-label="Investigate by">
   <button type="button" disabled={request.busy} aria-pressed={!byQuestion} onClick={()=>{setByQuestion(false);request.clear()}}>By metric</button>
   <button type="button" disabled={request.busy} aria-pressed={byQuestion} onClick={()=>{setByQuestion(true);request.clear()}}>By question</button>
 </div>}
 {agentSafe&&<label>Execution<select disabled={request.busy} onChange={e=>{toggle(e.target.value==='agent');request.clear()}} value={agent?'agent':'direct'}><option value="direct">Deterministic</option><option value="agent">Agent planner{enabled?' · may use live inference':''}</option></select></label>}
 </div>
 <p className="claim">{agent?'Enter one question for the agent planner.':byQuestion?'Ask about revenue, late deliveries or cancellations. Choose a month below to narrow the investigation.':'Choose one metric to investigate. You can also select a month.'}</p>
 <div className="row">
 {!needsQuestion&&<label>Focus<select name="focus" disabled={request.busy} value={focus} onChange={e=>setFocus(e.target.value as typeof focus)}>
 <option value="revenue">Revenue</option><option value="late_pct">Late delivery rate</option><option value="cancellation_pct">Cancellation rate</option></select></label>}
 {!agent&&<label>Month (optional)<input type="month" name="month" disabled={request.busy} defaultValue={params.get('month')||''} min="2016-09" max="2018-10"/></label>}
 </div>
 {needsQuestion&&<label>Business question<input name="question" required minLength={3} maxLength={500} disabled={request.busy} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="How did revenue change?"/></label>}
 <div className="row"><button disabled={request.busy||(needsQuestion&&question.trim().length<3)}>Run investigation</button>{!agent&&memoryEnabled&&<label className="inline"><input type="checkbox" name="save" disabled={request.busy}/>Save to decision memory</label>}</div><Status state={request}/>{saved&&<p role="status">{saved} <Link to="/remember">Open decision memory</Link></p>}</form>
 {d&&<div className="split"><section className="panel"><h2>{a?.mode??'Deterministic'} · {d.month}</h2>
 {a&&<Data value={{fallback_reason:a.fallback_reason,execution:a.execution,stop_reason:a.stop_reason,model:a.model,reported_tokens:a.reported_tokens,plan:a.plan,context:a.context,note:a.note}}/>}
 <p className="claim">{d.summary}</p><RevenueBridge changes={d.changes}/><h3 className="verified">Verified findings</h3><Data value={d.verified_findings}/>
 <h3 className="hyp">Hypotheses</h3><Data value={d.hypotheses}/><h3>Recommendations · Human approval required</h3><Data value={d.recommendations}/>
 <Data value={{observations:d.observations,changes:d.changes,regional_rates:d.regional_rates,booking_bridge:d.booking_bridge,limitations:d.limitations,unsupported:d.unsupported,plan:d.plan,memory_id:d.memory_id}}/>
 <Checks d={d}/></section><aside><h2>Execution timeline</h2>{d.steps.map((s,i)=><article key={i}><h3>{title(s.tool)}</h3>{s.elapsed_ms} ms · {new Date(s.completed_at).toLocaleTimeString()}</article>)}<Link className="action" to="/verify">Verify findings</Link></aside></div>}
 </>}</>
}

export function Predict(){
 const load=useLoad(()=>api('/intelligence/forecast'),'forecast')
 const d=load.data
 return <><h1>Historical forecast</h1><Status state={load}/>{d&&<><section className="panel"><h2>Rolling validation · BRL</h2><Plot rows={d.replay} x="month" series={['actual_brl','predicted_brl']}/><Data value={{replay:d.replay,validation_months:d.validation_months}}/></section>
 <section className="panel"><h2>Forecast for {d.target_month||'unavailable period'}</h2><p className="claim">{d.method}</p><p>{d.limitation}</p>
 <div className="twins"><div><h3>Sales · BRL</h3><ForecastRange estimate={d.sales_brl} money/><Data value={d.sales_brl}/></div><div><h3>Demand · orders</h3><ForecastRange estimate={d.demand_orders}/><Data value={d.demand_orders}/></div></div><p>MAE measures mean absolute error. Compare with the previous month baseline.</p></section></>}</>
}
export function Ask(props:AskAccess){
 const request=useLoad<S['AnalystQueryResponse']>()
 const [question,setQuestion]=useState('')
 const d=request.data
 const input=useRef<HTMLTextAreaElement>(null)
 const rows=d?.rows?.map(row=>Object.fromEntries((d.columns??[]).map((k,i)=>[k,row[i]])))||[]
 const choices=props.enabled?props.choices:[]
 const selected=props.enabled?props.preferredId:''
 const ready=props.enabled && choices.length>0
 function draft(value:string){
   setQuestion(value)
   if(request.data||request.error)request.clear()
 }
 return <><h1>Ask your AI Analyst</h1>
 <form className="panel ask-panel" onSubmit={e=>{
   e.preventDefault()
   if(!ready||request.busy||question.trim().length<3)return
   const {model}=fields(e.currentTarget)
   if(!choices.some(m=>m.account_verified&&m.id===model))return
   void request.run(()=>api('/analyst/query',{question:question.trim(),model}))
 }}>
 <label className="ask-label">What would you like to know about your business?
   <textarea ref={input} required name="question" minLength={3} maxLength={500}
    disabled={request.busy} value={question} onChange={e=>draft(e.target.value)}
    placeholder="Type your own question or choose a suggestion below…"/></label>
 <div className="between ask-actions">
   <details><summary>Model settings</summary><label>Model<select name="model" key={selected} defaultValue={selected} disabled={!ready||request.busy}>
   {ready?choices.map(m=><option key={m.id} value={m.id}>{m.label||m.id}</option>):<option value="">Unavailable</option>}
   </select></label></details>
   <button type="submit" disabled={!ready||request.busy||question.trim().length<3}>Run live query</button>
 </div>
 {props.enabled?<p className="ask-note">Running a question sends it and relevant data to Groq. One question can use multiple requests. Check your <a href="https://console.groq.com/settings/billing/plans" target="_blank" rel="noreferrer">plan</a> and <a href="https://console.groq.com/settings/limits" target="_blank" rel="noreferrer">limits</a> first.</p>
 :<p role="status">{props.reason||'Live Text-to-SQL is disabled.'} <Link to="/investigate">Explore the data without AI</Link></p>}
 <Status state={request}/></form>
 {d&&<section className="panel ask-panel" aria-label="Analyst result">
 <div className="between"><h2>{d.status==='ok'?'Answer':d.status==='empty'?'No matching records':'Question needs review'}</h2>
 {d.model_used&&<small>{d.model_used}{Number.isFinite(d.total_latency_ms)?' · '+(d.total_latency_ms/1000).toFixed(1)+' s':''}</small>}</div>
 <Answer text={d.answer}/>
 <AnswerChart data={d} rows={rows}/>
 {d.sql&&<details className="sql-block"><summary>Generated SQL</summary><pre className="sql-result"><code>{d.sql}</code></pre></details>}
 {rows.length>0&&<ResultMetrics data={d} rows={rows}/>}
 <details><summary>Query details</summary><Data value={{...d,answer:undefined,sql:undefined,rows:undefined}}/></details></section>}
 {props.enabled&&<Suggestions busy={!!request.busy} value={question} pick={text=>{
   draft(text)
   input.current?.focus()
   input.current?.scrollIntoView?.({block:'center'})
 }}/> }</>
}
export function Verify({report,...props}:EvaluationAccess&{report?:Report}){
 const d=report&&('investigation' in report?report.investigation:report)
 return <><h1>Verify</h1>
  {d&&<section className="panel"><p>{d.summary}</p><Checks d={d}/><Link to="/investigate">Back to investigation</Link></section>}
  <Evaluation {...props}/>
  {!d&&<section className="panel"><h2>Numerical reconciliation</h2><p><Link to="/investigate">Run an investigation</Link> to compare dashboard figures with independently calculated values.</p></section>}
 </>
}
