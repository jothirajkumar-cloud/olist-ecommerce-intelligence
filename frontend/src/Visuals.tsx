import {useState} from 'react'
import type {S} from './service'
import {format} from './sales-atlas/data'
import {title} from './ui'

const sign=(n:number)=>n>0?'+':n<0?'−':''
const tone=(n:number)=>n<0?'negative':n>0?'positive':''
const percentage=(n:number)=>sign(n)+Math.abs(n).toLocaleString('en-US',{maximumFractionDigits:2})+'%'

export function MetricTrend({values,delta}:{values:number[];delta?:number|null}){
  if(values.length<2&&delta==null) return null
  const low=Math.min(...values),high=Math.max(...values)
  const line=values.map((v,i)=>[1+i*70/(values.length-1||1),low===high?11:20-18*(v-low)/(high-low)].join(',')).join(' ')
  return <div className="metric-trend">
    {values.length>=2&&<svg viewBox="0 0 72 22" aria-hidden="true">
      <polyline points={line} stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" fill="none"/>
    </svg>}
    {delta!=null&&<span className={tone(delta)} title="Percentage change reported for this selection">{percentage(delta)}</span>}
  </div>
}

export function RevenueBridge({changes}:{changes:S['Investigation']['changes']}){
  const groups=Object.keys(changes).filter(k=>changes[k]?.length)
  const [selected,choose]=useState('')
  if(!groups.length) return null
  const dimension=groups.includes(selected)?selected:groups[0]
  const data=[...changes[dimension]].sort((a,b)=>Math.abs(b.delta_brl)-Math.abs(a.delta_brl)).slice(0,6)
  const max=Math.max(...data.map(c=>Math.abs(c.delta_brl)))||1
  return <section className="bridge">
    <div className="between"><h3>Largest revenue changes</h3>
      <select value={dimension} aria-label="Group revenue changes by" onChange={e=>choose(e.target.value)}>
        {groups.map(k=><option key={k} value={k}>{title(k)}</option>)}
      </select>
    </div>
    {data.map((c,i)=><div key={c.name+i} className="state-change">
      <span title={c.name}>{dimension==='category'?c.name.replaceAll('_',' ').replace(/\b\w/g,ch=>ch.toUpperCase()):c.name}</span><b aria-hidden="true"><i style={{
        width:50*Math.abs(c.delta_brl)/max+'%',left:c.delta_brl<0?50+50*c.delta_brl/max+'%':'50%',
        background:c.delta_brl<0?'#c04c29':'#0d7958'}}/></b>
      <strong className={tone(c.delta_brl)}>{sign(c.delta_brl)}{format(Math.abs(c.delta_brl),'revenue',true)}</strong>
    </div>)}
  </section>
}

export function ForecastRange({estimate:e,money}:{estimate?:S['Estimate']|null;money?:boolean}){
  if(!e||e.lower>e.prediction||e.upper<e.prediction)return null
  const show=(n:number)=>money?format(n,'revenue'):n.toLocaleString('en-US',{maximumFractionDigits:1})
  return <div className="estimate">
    <strong>{show(e.prediction)}</strong>
    <div className="range" aria-hidden="true"><i style={{left:(e.upper===e.lower?50:100*(e.prediction-e.lower)/(e.upper-e.lower))+'%'}}/></div>
    <div className="between"><span>Low {show(e.lower)}</span><span>High {show(e.upper)}</span></div>
  </div>
}

export function ScenarioChange({amount,delta}:{amount:number;delta:number|null}){
  return <p className={'change-summary '+tone(amount)}>{sign(amount)}{format(Math.abs(amount),'revenue')}
    {delta!=null?' ('+percentage(delta)+')':''}</p>
}
