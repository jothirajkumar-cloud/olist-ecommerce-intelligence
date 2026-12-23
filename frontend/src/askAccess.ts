import type {S} from './service'

export type AskAccess =
  | {enabled:false,reason?:string}
  | {enabled:true,choices:S['GroqModelInfo'][],preferredId:string}

// A separate build switch keeps the benchmark, planner and decision settings unchanged.
// The private portal still handles authentication and all backend authorization.
export function askAccess(health?:S['HealthResponse'],catalog?:S['ModelsResponse'],failed=false):AskAccess {
  const allowed=import.meta.env.VITE_LIVE_ASK==='true'||import.meta.env.VITE_PRIVATE_MODE==='true'
  if(!allowed)return {enabled:false,reason:'Live questions are off in this build.'}
  if(health&&health.db_ready!==true)return {enabled:false,reason:'The orders database is unavailable. Check the local backend.'}
  if(health&&health.groq_configured!==true)return {enabled:false,reason:'The running backend has no Groq key configured.'}
  if(failed)return {enabled:false,reason:'The local server could not confirm model access. Refresh to retry.'}
  if(!health||!catalog)return {enabled:false,reason:'Checking the database and available models…'}
  if(/public demo/i.test(catalog.verification_status))return {enabled:false,reason:'Live questions are off in the public demo.'}
  if(catalog.account_verified!==true)return {enabled:false,reason:'Groq account verification is pending or failed. Refresh to retry.'}
  const choices=Array.isArray(catalog.models)?catalog.models.filter(m=>
    m?.account_verified===true && typeof m.id==='string' && m.id.trim().length>0
  ):[]
  if(!choices.length)return {enabled:false,reason:'No enabled Groq models were found for this account.'}
  const preferred=choices.find(m=>m.id===catalog.default_model)
    ??choices.find(m=>m.id==='openai/gpt-oss-20b')??choices[0]
  return {enabled:true,choices,preferredId:preferred.id}
}
