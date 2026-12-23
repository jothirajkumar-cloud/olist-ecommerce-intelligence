import {askAccess, type AskAccess} from './askAccess'
import {privateAllowed, type S} from './service'
import {count} from './display'

export type EvaluationAccess = {enabled:boolean, models?:S['ModelsResponse'], live?:AskAccess}
export type Summary = S['EvaluationSummaryResponse']
export type Detail = Record<string, unknown>

// Only the signed-in dashboard renders this view. A local history read does not need
// a Groq key, while a new run uses exactly the same verified catalog as Ask.
export function evaluationAccess(
  health?:S['HealthResponse'], models?:S['ModelsResponse'], failed=false,
  host=window.location.hostname,
):EvaluationAccess {
  const build=import.meta.env.VITE_BENCHMARKS==='true'||privateAllowed(models)
  if (!build || host!=='127.0.0.1' || !models || !health || failed ||
      typeof models.verification_status!=='string' || /public demo/i.test(models.verification_status))
    return {enabled:false}
  return {enabled:true,models,live:askAccess(health,models,failed)}
}

export function historyQuery(model:string, search:string){
  const query=new URLSearchParams()
  if(model)query.set('model',model)
  if(search.trim())query.set('search',search.trim())
  return query.size?'?'+query.toString():''
}

export function verifiedRun(access:EvaluationAccess, model:string, questions:number){
  if(!access.enabled || !access.live?.enabled || !Number.isInteger(questions) ||
     questions<1 || questions>15 || !model.trim() ||
     !access.live.choices.some(m=>m.id===model && m.account_verified===true))return null
  return {models:[model],limit_questions:questions}
}

const isObject=(x:unknown):x is Detail => !!x && typeof x==='object' && !Array.isArray(x)
const nonnegative=(x:unknown):x is number => typeof x==='number' && Number.isFinite(x) && x>=0
const whole=(x:unknown):x is number => nonnegative(x) && Number.isSafeInteger(x)
export const validPercent=(x:unknown):x is number => nonnegative(x) && x<=100

export function readSummary(d:Summary):Summary{
  if(!isObject(d) || typeof d.has_results!=='boolean'||!whole(d.total_runs)||!whole(d.models_evaluated)||
    (d.reference_failed_runs!==undefined&&!whole(d.reference_failed_runs))||
    (d.has_results&&(!validPercent(d.correctness_pct)||!validPercent(d.execution_success_pct)||!nonnegative(d.avg_latency_ms)))||
    [d.model_summaries,d.results].some(rows=>rows!=null&&(!Array.isArray(rows)||!rows.every(isObject))))
    throw new Error('The server returned an unexpected evaluation format. Check the saved results before starting another test.')
  return d
}

// The API leaves these objects open-ended. Keep unknown fields in expandable
// details and draw a comparison only for explicit, finite measurements.
export function textField(entry:Detail, ...keys:string[]):string|undefined{
  for(const key of keys) {
    const value=entry[key]
    if (typeof value==='string' && value.trim())return value.trim()
  }
}
export function modelName(entry:Detail){return textField(entry,'model','model_id','model_used','model_name')}

export function tokenText(entry:Detail){
  const usage=isObject(entry.token_usage)?entry.token_usage:{}
  const n=entry.total_tokens??usage.total_tokens??entry.reported_tokens
  return whole(n)?count(n)+' tokens':undefined
}
export function elapsed(n:unknown){
  if(!nonnegative(n))return '—'
  return n<1000?count(Math.round(n*100)/100)+' ms':(n/1000).toFixed(2)+' s'
}
export const measures=[
  ['correctness_pct','Correctness'],['execution_success_pct','Execution success'],['avg_latency_ms','Average time']
] as const
export type Measure=typeof measures[number][0]
export function comparison(rows:Detail[],metric:Measure){
  const time=metric==='avg_latency_ms'
  const points=rows.flatMap(row=>{
    const name=modelName(row)
    const value=row[metric]
    if(!name||!nonnegative(value)||(!time&&!validPercent(value)))return []
    return [{name,value}]
  })
  if(points.length<2||new Set(points.map(p=>p.name)).size!==points.length)return []
  const scale=time?points.reduce((high,p)=>Math.max(high,p.value),0)||1:100
  return points.map(p=>({...p,width:100*p.value/scale}))
}
