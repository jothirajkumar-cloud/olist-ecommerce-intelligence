import {useEffect,useRef,useState} from 'react'
import type {components,paths} from './api'
export type S=components['schemas']
type Path=keyof paths extends `/api/v1${infer P}` ? P : never
type Operation<P extends Path>=NonNullable<paths[`/api/v1${P}`]['get'|'post']>
type Body<P extends Path>=Operation<P> extends {requestBody:{content:{'application/json':infer B}}}?B:never
type ResponseData<P extends Path>=Operation<P> extends {responses:{200:{content:{'application/json':infer R}}}}?R:void
const base='/api/v1'
export function message(v:unknown):string{
 if(Array.isArray(v))return v.map(message).join(' · ')
 if(v && typeof v==='object'){
 const x=v as Record<string,unknown>
 if(x.msg)return [Array.isArray(x.loc)?x.loc.slice(1).join(' '):'',x.msg].join(' ').trim()
 return message(x.detail??x.message??x.error??JSON.stringify(x))
 }
 return String(v)
}
export async function api<P extends Path>(path:P,body?:Body<P>,query='',memoryId?:string):Promise<ResponseData<P>>{
 const response=await fetch(base+path.replace('{memory_id}',encodeURIComponent(memoryId??''))+query,{
   credentials:'same-origin',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(path==='/evaluation/benchmark/run'?600000:90000),
   ...(body?{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-Request':'1'},body:JSON.stringify(body)}:{})
 })
 if(response.status===401){
   window.dispatchEvent(new Event('atlas:session-ended'))
   throw Error('Sign in to continue.')
 }
 if(path.endsWith('/export')&&response.ok&&response.headers.get('content-type')?.includes('csv')){
 const link=document.createElement('a')
 link.href=URL.createObjectURL(await response.blob())
 link.download=path.split('/')[1]+'-olist.csv'
 link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 return undefined as ResponseData<P>
 }
 const raw=await response.text()
 let data
 try{data=raw?JSON.parse(raw):null}catch{throw Error('Unexpected server response ('+response.status+')')}
 if(!response.ok||data?.error||data?.status==='error')throw Error(message(data||response.statusText))
 return data
}
export function useLoad<T>(get?:()=>Promise<T>,key?:string){
 const [state,set]=useState<{data?:T,error?:string,busy?:boolean}>({busy:key!==undefined})
 const id=useRef(0)
 function clear(){id.current++;set({})}
 async function run(task=get){
 if(!task)return;const request=++id.current
 set({busy:true})
 try{const data=await task();if(request===id.current){set({data});return data}}
 catch(e){if(request===id.current)set({error:typeof e==='object'&&e&&'name' in e&&e.name==='TimeoutError'?'Request timed out. Try again.':e instanceof Error?e.message:'Request failed.'})}
 }
 useEffect(()=>{if(key!==undefined)void run();return ()=>{id.current++}},[key])
 return {...state,run,clear}
}
export function privateAllowed(models?:S['ModelsResponse']){
 return import.meta.env.VITE_PRIVATE_MODE==='true' && !!models && !/public demo/i.test(models.verification_status)
}
