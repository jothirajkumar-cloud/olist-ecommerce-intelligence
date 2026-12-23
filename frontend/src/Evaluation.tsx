import {useRef,useState} from 'react'
import {BarChart3, CircleAlert, History, Play, Timer, ClipboardCheck} from 'lucide-react'
import {api} from './service'
import {Data,Export} from './ui'
import {count,pct} from './display'
import {
  comparison,elapsed,historyQuery,measures,modelName,readSummary,textField,tokenText,verifiedRun,
  type Detail,type EvaluationAccess,type Measure,type Summary
} from './benchmarkData'
import './evaluation.css'

function ModelChart({models}:{models:Detail[]}){
  const [metric,select]=useState<Measure>('correctness_pct')
  const choices=measures.filter(([key])=>comparison(models,key).length)
  if(!choices.length)return null
  const current=choices.find(([key])=>key===metric)??choices[0]
  const points=comparison(models,current[0])
  const time=current[0]==='avg_latency_ms'
  return <div className="ev-chart">
    <div className="between">
      <h3>Model comparison</h3>
      <label className="compact">Compare
        <select value={current[0]} onChange={e=>select(e.target.value as Measure)}>
          {choices.map(([id,name])=><option key={id} value={id}>{name}</option>)}
        </select>
      </label>
    </div>
    {points.map(p=><div className="ev-bar" key={p.name}>
      <span>{p.name}</span><i aria-hidden="true"><i style={{width:p.width+'%'}}/></i>
      <b>{time?elapsed(p.value):pct(p.value)}</b>
    </div>)}
    <p>{time?'Shorter times are faster. Bars use the slowest reported average as the scale. ':'Bars show percentages from 0 to 100. '}
       Compare models on the same questions. Saved runs may cover different sets.</p>
  </div>
}

function RunList({rows,models=false}:{rows:Detail[],models?:boolean}){
  const [visible,show]=useState(10)
  if(!rows.length)return null
  return <div className="ev-log">
    <h3>{models?'Model summaries':'Question results'} · {count(rows.length)}</h3>
    {rows.slice(0,visible).map((r,i)=>{
      const name=modelName(r)
      const label=models?name:textField(r,'question','question_text','prompt')
      const status=typeof r.correct==='boolean'?(r.correct?'Correct':'Incorrect'):textField(r,'status')
      const timing=models?r.avg_latency_ms:r.total_latency_ms??r.latency_ms
      const notes=[!models&&name,status,models&&typeof r.total_runs==='number'&&count(r.total_runs)+' runs',
        typeof timing==='number'&&elapsed(timing),tokenText(r)].filter(Boolean)
      return <details key={i}>
        <summary>{label||((models?'Model ':'Result ')+(i+1))}
          {notes.length>0&&<span>{notes.join(' · ')}</span>}
        </summary>
        <Data value={r}/>
      </details>
    })}
    {rows.length>visible&&<button type="button" className="secondary" onClick={()=>show(visible+10)}>Show more</button>}
  </div>
}

export function SummaryView({summary:d,live=false}:{summary:Summary,live?:boolean}){
  const failed=d.reference_failed_runs??0
  const any=d.has_results && d.total_runs>0
  return <section className="ev-results" aria-label="Benchmark results">
    <div className="between">
      <h3>{live?'Benchmark response':'Saved results'}</h3>
      <span>{count(d.total_runs)} {d.total_runs===1?'run':'runs'} · {count(d.models_evaluated)} {d.models_evaluated===1?'model':'models'}</span>
    </div>
    {failed>0&&<p className="ev-warning" role="status"><CircleAlert aria-hidden="true"/>
      {count(failed)} reference {failed===1?'check failed':'checks failed'}. Inspect the affected results before interpreting correctness.</p>}
    {!any?<p role="status">{live?'The server returned no scored results. Check saved results before repeating this run.':'No saved runs match this selection. Try all models or start a new benchmark.'}</p>:<>
      <dl className="ev-stats">
        <div><dt><ClipboardCheck aria-hidden="true"/>Correctness</dt><dd>{pct(d.correctness_pct)}</dd><small>Matches to reference answers</small></div>
        <div><dt><BarChart3 aria-hidden="true"/>Execution success</dt><dd>{pct(d.execution_success_pct)}</dd><small>Queries executed successfully</small></div>
        <div><dt><Timer aria-hidden="true"/>Average time</dt><dd>{elapsed(d.avg_latency_ms)}</dd><small>Per run, as reported</small></div>
      </dl>
      {d.total_runs===1&&<p>One run checks a single case. Use a larger set to assess overall performance.</p>}
      {live&&<p>These figures cover the results returned by the server, which may include earlier runs. Use Saved results to filter the history.</p>}
      <ModelChart key={live?'live':'history'} models={d.model_summaries??[]}/>
    </>}
    <RunList rows={d.model_summaries??[]} models/>
    <RunList rows={d.results??[]}/>
  </section>
}

type Snapshot={summary:Summary,query:string,live:boolean}
export function Evaluation(props:EvaluationAccess){
  const [tab,changeTab]=useState<'history'|'live'>('history')
  const [filter,filterBy]=useState('')
  const [search,setSearch]=useState('')
  const [selected,select]=useState('')
  const [questions,setQuestions]=useState('1')
  const [confirmed,approve]=useState(false)
  const [busy,loading]=useState(false)
  const [error,fail]=useState('')
  const [result,show]=useState<Snapshot>()
  const pending=useRef(false)
  const history=tab==='history'
  const live=props.live
  const models=props.enabled&&live?.enabled?live.choices:[]
  const model=selected||models.find(m=>m.id==='openai/gpt-oss-20b')?.id||
    (live?.enabled?live.preferredId:'')
  const current=models.find(m=>m.id===model)
  const n=Number(questions)
  const plan=verifiedRun(props,model,n)
  function reset(){
    approve(false)
    show(undefined)
    fail('')
  }
  async function submit(run:boolean){
    if(!props.enabled || pending.current || run!==(tab==='live') || (run&&(!confirmed||!plan)))return
    const query=historyQuery(filter,search)
    pending.current=true
    reset()
    loading(true)
    try{
      let summary:Summary
      if(run){
        if(!plan)return
        summary=await api('/evaluation/benchmark/run',plan)
      }else summary=await api('/evaluation/benchmark/results',undefined,query)
      show({summary:readSummary(summary),query,live:run})
    }catch(e){
      const message=typeof e==='object'&&e&&'name' in e&&e.name==='TimeoutError'?'The request timed out.':e instanceof Error?e.message:'The request failed.'
      fail(message+(run?' Check saved results before trying again. The server may still finish this run.':''))
    }finally{
      pending.current=false
      loading(false)
    }
  }
  return <section className="panel ev-panel" aria-label="Model evaluation">
    <div className="between">
      <h2>Model evaluation</h2>
      {props.enabled&&<div className="switch" role="group" aria-label="Evaluation mode">
        <button type="button" disabled={busy} aria-pressed={history} onClick={()=>{if(!history){reset();changeTab('history')}}}><History aria-hidden="true"/>Saved results</button>
        <button type="button" disabled={busy} aria-pressed={!history} onClick={()=>{if(history){reset();changeTab('live')}}}><Play aria-hidden="true"/>New benchmark</button>
      </div>}
    </div>
    {!props.enabled?<><p>Benchmark actions are disabled in this mode.</p><button type="button" disabled>Run live benchmark</button></>:history?
    <>
      <p>Review previous tests without running a new query. Regular Ask questions are separate from the benchmark history.</p>
      <form className="ev-fields" onSubmit={e=>{e.preventDefault();void submit(false)}}>
        <label>Model<select disabled={busy} value={filter} onChange={e=>{filterBy(e.target.value);reset()}}>
          <option value="">All models</option>
          {props.models?.models?.map(m=><option key={m.id} value={m.id}>{m.label||m.id}</option>)}
        </select></label>
        <label>Search results<input type="search" maxLength={200} disabled={busy} value={search} placeholder="Optional keyword" onChange={e=>{setSearch(e.target.value);reset()}}/></label>
        <button disabled={busy}>View results</button>
      </form>
    </>:
    <>
      <p>Test one model against the reference answers. Start with one question to check that everything works.</p>
      {!live?.enabled?<p role="status">{live?.reason||'Live evaluation is unavailable.'}</p>:<>
        <div className="ev-fields ev-plan">
          <label>Model<select value={model} disabled={busy} onChange={e=>{select(e.target.value);reset()}}>
            {models.map(m=><option key={m.id} value={m.id}>{m.label||m.id}</option>)}
          </select></label>
          <label>Questions<select disabled={busy} value={questions} onChange={e=>{setQuestions(e.target.value);reset()}}>
            {Array.from({length:15},(_,i)=><option key={i+1} value={i+1}>{i+1}</option>)}
          </select></label>
        </div>
        <div className="ev-approval">
          <p>Groq receives the test questions and relevant data. Each question can use several requests and may incur charges. Review your <a href="https://console.groq.com/settings/billing/plans" target="_blank" rel="noreferrer">plan</a> and <a href="https://console.groq.com/settings/limits" target="_blank" rel="noreferrer">limits</a>. The server saves the results locally.</p>
          <label><input type="checkbox" checked={confirmed} disabled={busy||!plan} onChange={e=>approve(e.target.checked)}/>
            <span>I approve {n} {n===1?'question':'questions'} with {current?.label||model}.</span></label>
        </div>
      </>}
      <button type="button" className="ev-run" disabled={busy||!confirmed||!plan} onClick={()=>void submit(true)}>
        <Play aria-hidden="true"/>Run live benchmark
      </button>
    </>}
    {busy&&<p role="status">{history?'Loading saved results…':'Running the benchmark. Keep this page open until the server responds.'}</p>}
    {error&&<p role="alert">{error}</p>}
    {result&&<><SummaryView summary={result.summary} live={result.live}/>
      {!result.live&&result.summary.has_results&&<Export path="/evaluation/benchmark/export" query={result.query}/>}
    </>}
  </section>
}
