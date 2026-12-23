import {money} from './display'
import {Area,AreaChart,Bar,BarChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts'
import {LoaderCircle,Download} from 'lucide-react'
import {api,useLoad} from './service'
export const title=(s:string)=>s.replaceAll('_',' ').replace(/brl/g,'BRL').replace(/pct/g,'%').replace(/^./,c=>c.toUpperCase())
export const fmt=(v:unknown,k='')=>v==null?'—':typeof v==='number'&&k.endsWith('_brl')?money(v):typeof v==='number'?v.toLocaleString('en-US',{maximumFractionDigits:6})+(k.endsWith('_pct')?'%':''):typeof v==='boolean'?v?'Yes':'No':String(v)
export function Status({state}:{state:{busy?:boolean,error?:string}}){
 return state.busy?<p role="status" className="flex gap-2 items-center"><LoaderCircle className="motion-safe:animate-spin"/> Loading evidence…</p>:state.error?<p role="alert">{state.error}</p>:null
}
export function Export({path,query}:{path:'/overview/export'|'/analytics/export'|'/evaluation/benchmark/export',query:string}){
 const task=useLoad(()=>api(path,undefined,query))
 return <><button disabled={task.busy} onClick={()=>task.run()}><Download/> Export CSV</button><Status state={task}/></>
}
type Row=Record<string,unknown>
export function Data({value}:{value:unknown}){
 if(Array.isArray(value)){
 if(!value.length)return <p>No records returned.</p>
 if(value.every(v=>v&&typeof v==='object'&&!Array.isArray(v))){
 const keys=[...new Set(value.flatMap(Object.keys))]
 return <div className="scroll" tabIndex={0}><table><thead><tr>{keys.map(k=><th key={k}>{title(k)}</th>)}</tr></thead><tbody>{value.map((r,i)=><tr key={i}>{keys.map(k=><td key={k}>{r[k]&&typeof r[k]==='object'?<Data value={r[k]}/>:fmt(r[k],k)}</td>)}</tr>)}</tbody></table></div>
 }
 return <ul>{value.map((v,i)=><li key={i}><Data value={v}/></li>)}</ul>
 }
 if(value&&typeof value==='object')return <>{Object.entries(value).filter(([,v])=>v!==undefined).map(([k,v])=>v&&typeof v==='object'?<details key={k}><summary>{title(k)} {Array.isArray(v)&&' · '+v.length}</summary><Data value={v}/></details>:<div className="pair" key={k}><span>{title(k)}</span>{k==='sql'?<pre>{fmt(v)}</pre>:<strong>{fmt(v,k)}</strong>}</div>)}</>
 return <>{fmt(value)}</>
}
const colors=['#1954c2','#b54826','#157258','#7457c1']
export function Plot({rows,x,series,bars=false}:{rows:Row[],x:string,series:string[],bars?:boolean}){
 if(!rows.length)return <p>No data for this selection.</p>
 const Chart=bars?BarChart:AreaChart
 return <><div className="plot"><ResponsiveContainer width="100%" height="100%">
 <Chart data={rows} margin={{top:12,right:18,left:0,bottom:0}}>
 <CartesianGrid vertical={false} stroke="#dbe4df" strokeDasharray="4 4"/>
 <XAxis dataKey={x} tickLine={false} axisLine={false} minTickGap={24} tickMargin={10} tickFormatter={v=>/^\d{4}-\d\d$/.test(v)?new Date(v+'-01T12:00').toLocaleDateString('en-GB',{month:'short',year:'2-digit'}):String(v)}/>
 <YAxis tickLine={false} axisLine={false} width={53} tickFormatter={v=>Number(v).toLocaleString('en',{notation:'compact'})}/>
 <Tooltip formatter={(v,k)=>[fmt(v,String(k)),title(String(k))]} contentStyle={{borderRadius:8}}/>
 {series.map((k,i)=>bars?<Bar key={k} dataKey={k} fill={colors[i%4]} radius={[4,4,0,0]} isAnimationActive={false}/>:<Area key={k} dataKey={k} type="monotone" fill={colors[i%4]} fillOpacity={.09} stroke={colors[i%4]} strokeWidth={2.6} dot={{r:2,fill:colors[i%4]}} isAnimationActive={false}/>)}
 </Chart></ResponsiveContainer></div>
 {series.length>1&&<div className="row">{series.map((k,i)=><span key={k} style={{color:colors[i%4]}}>● {title(k)}</span>)}</div>}</>
}
export function Field({name,label=title(name),value,min=0,max,step='any',optional=false,type='number'}:{name:string,label?:string,value?:string|number,min?:number|string,max?:number|string,step?:string,optional?:boolean,type?:string}){
 return <label>{label}<input name={name} type={type} defaultValue={value} min={min} max={max} step={step} required={!optional}/></label>
}
export function fields(form:HTMLFormElement){return Object.fromEntries(new FormData(form)) as Record<string,string>}

