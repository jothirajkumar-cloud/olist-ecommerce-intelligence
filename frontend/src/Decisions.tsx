import {ScenarioChange} from './Visuals'
import {useState} from 'react'
import {api,useLoad,type S} from './service'
import {Data,Field,fields,Plot,Status} from './ui'

function brl(amount:string|number){
 const [whole,fraction='']=String(amount).split('.')
 return (whole.startsWith('-')?'−':'')+'R$ '+whole.replace(/^[-+]/,'').replace(/\B(?=(\d{3})+(?!\d))/g,',')+'.'+fraction.padEnd(2,'0')
}

function Outcome({name,value,option}:{name:string,value:S['Projection'],option?:S['Option']}){
 const {orders,aov_brl,cancellation_pct}=value.inputs
 return <section className="outcome-card">
   <h3>{name}</h3>
   <dl>
     <div><dt>Revenue after cancellations</dt><dd>{brl(value.revenue_brl_exact)}</dd></div>
     <div><dt>Orders</dt><dd>{orders.toLocaleString('en-US')}</dd></div>
     <div><dt>Average order</dt><dd>{brl(aov_brl.toFixed(2))}</dd></div>
     <div><dt>Cancellations</dt><dd>{cancellation_pct}%</dd></div>
     {option&&<div><dt>Change vs baseline</dt><dd>{brl(option.delta_brl_exact)}{option.change_pct!=null?' ('+option.change_pct.toFixed(2)+'%)':''}</dd></div>}
   </dl>
   {!!option?.violations.length&&<Data value={option.violations}/>}
 </section>
}

export function Scenario({opt=false}:{opt?:boolean}){
 const [count,set]=useState(opt?2:1)
 const task=useLoad<S['Comparison']|S['Ranking']>()
 const d=task.data
 return <><h1>{opt?'Optimize a decision':'Simulate a scenario'}</h1>
 <form className="panel" onChange={task.clear} onSubmit={e=>{
 e.preventDefault()
 const f=fields(e.currentTarget)
 const inputs=(i:number)=>({orders:+f['orders'+i],aov_brl:+f['aov'+i],cancellation_pct:+f['cancel'+i]})
 const baseline=inputs(0)
 const alternatives=Array.from({length:count},(_,i)=>({name:f['name'+(i+1)],inputs:inputs(i+1)}))
 task.run(()=>opt?api('/intelligence/optimize',{objective:f.objective as S['Optimize']['objective'],baseline,alternatives,constraints:{max_orders:f.orders?+f.orders:null,max_cancellation_pct:f.cancel?+f.cancel:null,min_revenue_brl:f.revenue||null}}):api('/intelligence/simulate',{baseline,alternative:inputs(1)}))
 }}>
 <p>Hypothetical inputs · Enter your own assumptions in Brazilian reais.</p>
 {opt&&<><h2>Objective and optional constraints</h2><div className="row"><label>Objective<select name="objective"><option value="maximize_revenue">Maximize revenue</option><option value="minimize_cancellation_pct">Minimize cancellations</option></select></label>
 <Field name="orders" label="Order limit" optional step="1"/><Field name="cancel" label="Max cancellations %" max={100} optional/><Field name="revenue" label="Min revenue BRL" optional/></div></>}
 {Array.from({length:count+1},(_,i)=><fieldset key={i} className="row"><legend>{i?'Alternative '+i:'Baseline'}</legend>
 {opt&&i>0&&<Field type="text" name={'name'+i} label="Strategy" value={'Option '+i}/>}
 <Field name={'orders'+i} label="Orders" step="1" max={1e9}/><Field name={'aov'+i} label="Average order BRL" max={1e6}/><Field name={'cancel'+i} label="Cancellations %" max={100}/></fieldset>)}
 <div className="row"><button disabled={task.busy}>{opt?'Rank strategies':'Compare scenarios'}</button>
 {opt&&[1,-1].map(n=><button className="secondary" type="button" key={n} disabled={n===1?count>=20:count<=1} onClick={()=>{set(count+n);task.clear()}}>{n===1?'Add':'Remove'} strategy</button>)}</div><Status state={task}/></form>
 {d&&<section className="panel"><h2>Hypothetical outcomes · BRL</h2>
 {'options' in d?<><h3>Ranked strategies · Approval required</h3><Plot rows={d.options.map(o=>({name:o.name,revenue_brl:o.revenue_brl}))} x="name" series={['revenue_brl']} bars/><div className="outcome-grid">{d.options.map((o,i)=><Outcome key={i} name={o.name} value={o} option={o}/>)}</div><Data value={{recommended:d.recommended,objective:d.objective,constraints:d.constraints}}/></>:<>
 <ScenarioChange amount={d.delta_brl} delta={d.change_pct}/><Plot rows={[{name:'Baseline',...d.baseline},{name:'Alternative',...d.alternative}]} x="name" series={['revenue_brl']} bars/><div className="outcome-grid"><Outcome name="Baseline" value={d.baseline}/><Outcome name="Alternative" value={d.alternative}/></div></>}
 <h3>Assumptions</h3><Data value={d.assumptions}/></section>}</>
}

function calendar(value:string){
 const month=value.length===7
 const date=new Date(value+(month?'-01':'')+'T00:00:00Z')
 return Number.isFinite(+date)?date.toLocaleDateString('en-GB',{day:month?undefined:'numeric',month:'long',year:'numeric',timeZone:'UTC'}):value
}
function Compare({label,forecast,actual,money=false}:{label:string,forecast?:string|null,actual?:number|string|null,money?:boolean}){
 const amount=(n:unknown)=>n==null||n===''||!Number.isFinite(Number(n))?null:Number(n)
 const f=amount(forecast),a=amount(actual)
 const max=Math.max(1,f??0,a??0)
 const format=(n:number)=>money?brl(n.toFixed(2)):n.toLocaleString('en-US',{maximumFractionDigits:2})
 const error=f!=null&&a!=null?Math.abs(f-a):null
 return <section className="replay-metric"><h4>{label}</h4>
 {([['Predicted',f],['Actual',a]] as const).map(([name,n])=><div key={name}>
 <div className="between"><span>{name}</span><strong>{n==null?'Unavailable':format(n)}</strong></div>
 {n!=null&&<div aria-hidden="true" className="replay-bar"><div style={{width:Math.max(0,n/max*100)+'%',background:name==='Actual'?'#11745b':'#2456b9'}}/></div>}</div>)}
 <p>Absolute error · {error===null?'Unavailable':format(error)}</p>
 <strong>Percentage error · {error!==null&&a!==null&&a!==0?(100*error/Math.abs(a)).toFixed(2)+'%':'Unavailable'}</strong>
 </section>
}
export function ReplaySummary({data:d}:{data:S['ReplayResult']}){
 const actual=d.actual?.month===d.target_month?d.actual:null
 return <div className="replay-summary"><h3>{calendar(d.target_month)} forecast</h3>
 <p>Using data through {calendar(d.cutoff)}</p>
 {d.status!=='scored'&&<p role="status">{d.status.replaceAll('_',' ')}</p>}
 <div className="outcome-grid"><Compare label="Gross bookings" forecast={d.predicted_brl} actual={actual?.bookings_brl} money/>
 <Compare label="Orders" forecast={d.predicted_orders} actual={actual?.orders}/></div>
 <p>Percentage error compares the absolute difference with the actual value. It is unavailable when the actual value is zero or either value is missing.</p>
 <details><summary>Training months</summary>{d.training.map(t=><p key={t.month}>{calendar(t.month)} · {brl(t.bookings_brl)} · {t.orders.toLocaleString('en-US')} orders</p>)}</details>
 <details><summary>Forecast notes</summary><Data value={d.notes}/></details></div>
}

export function Remember({enabled}:{enabled:boolean}){
 const replay=useLoad(()=>api('/intelligence/replay'))
 const memory=useLoad(()=>api('/intelligence/memory'))
 const decision=useLoad<{name:string}>()
 return <><h1>Business Time Machine</h1><section className="panel"><h2>Historical replay</h2>
 <p>Choose a cutoff to compare the historical prediction with subsequent observations.</p>
 <form className="row" onChange={replay.clear} onSubmit={e=>{e.preventDefault();const {cutoff}=fields(e.currentTarget);replay.run(()=>api('/intelligence/replay',undefined,'?cutoff='+cutoff))}}>
 <Field name="cutoff" type="date" value="2018-06-30" min="2016-09-01" max="2018-10-31"/><button disabled={replay.busy}>Replay</button></form>
 <Status state={replay}/>{replay.data&&<ReplaySummary data={replay.data}/>}</section>
 <section className="panel"><h2>Decision memory</h2>
 {enabled?<p>In <a href="/investigate">Investigate</a>, select <strong>Save to decision memory</strong> before running a report. Decisions record your review without taking business actions.</p>:<p>Decision memory is unavailable in this workspace.</p>}
 <button disabled={!enabled||memory.busy||decision.busy} onClick={()=>memory.run()}>Load decisions</button>
 <Status state={memory}/><Status state={decision}/>
 {decision.data&&<p role="status">Decision recorded · {decision.data.name}</p>}
 {enabled&&memory.data?.length===0&&<p>No saved investigations yet.</p>}
 {enabled&&memory.data?.map(r=><article key={r.id}>
 <h3>{new Date(r.created_at).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'})}</h3><p>{r.summary}</p>
 <details><summary>Findings and recommendations</summary><Data value={r.verified_findings}/><Data value={r.recommendations}/></details>
 <h4>Decision history</h4>{!r.decisions.length&&<p>Awaiting review</p>}
 {r.decisions.map((event,i)=><p key={i}><strong>{event.decision}</strong> · {new Date(event.recorded_at).toLocaleString('en-GB')} {event.note}</p>)}
 <form className="row" onSubmit={async e=>{
 e.preventDefault()
 if(!enabled||decision.busy)return
 const form=e.currentTarget,f=fields(form)
 const result=await decision.run(async()=>{
   await api('/intelligence/memory/{memory_id}/decisions',{decision:f.decision as S['Decision']['decision'],note:f.note.trim()},'',String(r.id))
   return {name:f.decision}
 })
 if(result){form.reset();void memory.run()}
 }}><label>Decision<select name="decision" required defaultValue=""><option value="" disabled>Choose a decision</option><option value="defer">Defer</option><option value="approve">Approve</option><option value="decline">Decline</option></select></label>
 <Field name="note" type="text" label="Note (optional)" optional/><button disabled={decision.busy}>Record decision</button></form></article>)}</section></>
}
