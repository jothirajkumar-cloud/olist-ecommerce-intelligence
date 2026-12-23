import {TrendingUp, ShoppingBag, Truck, ChartColumn, Users, ArrowUpLeft} from 'lucide-react'
import type {ReactNode} from 'react'
import {Plot,title} from './ui'
import type {S} from './service'

export const suggestions = [
  [TrendingUp,'Which month generated the highest revenue?'],
  [ShoppingBag,'What were the five best-selling categories by units sold?'],
  [Truck,'Which five states had the highest percentage of late deliveries?'],
  [ChartColumn,'How did revenue and order volume change from November to December 2017?'],
  [Users,'How many unique customers placed more than one order?']
] as const

export function Suggestions({value,busy,pick}:{value:string,busy:boolean,pick:(q:string)=>void}){
  return <section className="ask-prompts" aria-labelledby="prompt-title">
    <h2 id="prompt-title">Suggested questions</h2>
    <p>Choose a question to edit it before sending.</p>
    <div>{suggestions.map(([Icon,text])=>
      <button type="button" key={text} disabled={busy} aria-pressed={value===text} onClick={()=>pick(text)}>
        <Icon size={19} aria-hidden="true"/><span>{text}</span><ArrowUpLeft size={16} aria-hidden="true"/>
      </button>)}</div>
  </section>
}

// Render a small subset of formatting as React text. Never inject model HTML.
function inline(text:string){
  return text.split(/\*\*([^*]+)\*\*/g).map((chunk,i)=>i%2?<strong key={i}>{chunk}</strong>:chunk.replaceAll('**',''))
}
export function Answer({text}:{text:string}){
  const blocks:ReactNode[]=[]
  let items:ReactNode[]=[]
  function flush(){
    if(items.length)blocks.push(<ul key={blocks.length}>{items}</ul>)
    items=[]
  }
  for(const raw of text.replace(/\s+[-–•]\s+(?=\*\*[^*]+:\*\*)/g,'\n').split(/\r?\n/)){
    const line=raw.trim()
    const content=line.replace(/^[-–*•]\s+/,'')
    const heading=content.match(/^\*\*([^*]+):\*\*\s*(.*)$/)
    if(heading){
      flush()
      blocks.push(<h3 key={blocks.length}>{heading[1]}</h3>)
      if(heading[2])blocks.push(<p key={blocks.length}>{inline(heading[2])}</p>)
    }else if(/^#{1,6}\s/.test(content)){
      flush()
      blocks.push(<h3 key={blocks.length}>{inline(content.replace(/^#+\s+/,''))}</h3>)
    }else if(content!==line){
      items.push(<li key={items.length}>{inline(content)}</li>)
    }else{
      flush()
      if(line)blocks.push(<p key={blocks.length}>{inline(line)}</p>)
    }
  }
  flush()
  return <div className="ask-answer">{blocks}</div>
}

export function AnswerChart({data,rows}:{data:S['AnalystQueryResponse'],rows:Record<string,unknown>[]}){
  const c=data.chart
  const keys=data.columns??[]
  if(data.status!=='ok'||rows.length<2||c?.chart_type==='table')return null
  const numeric=(key:string)=>keys.includes(key)&&rows.every(row=>Number.isFinite(row[key]))
  if(c?.x_key && keys.includes(c.x_key) && c.y_keys?.length && c.y_keys.every(numeric)){
    return <><h3>{c.title}</h3><Plot rows={rows} x={c.x_key} series={c.y_keys} bars={c.chart_type!=='line'}/></>
  }
  if(rows.length>24||keys.length!==2)return null
  const metric=keys.find(k=>numeric(k)&&/(revenue|orders|count|units|volume|sales|amount|customers|rate|pct|percent|days|quantity|total)/i.test(k)&&!/(^|_)id$/i.test(k))
  const label=keys.find(k=>k!==metric)
  if(!metric||!label||!rows.every(row=>typeof row[label]==='string'&&String(row[label]).trim())||
    new Set(rows.map(row=>row[label])).size!==rows.length)return null
  const chronological=rows.every((row,i)=>/^\d{4}-\d\d(-\d\d)?$/.test(String(row[label]))&&(!i||String(row[label])>String(rows[i-1][label])))
  return <><h3>{title(metric)} by {title(label)}</h3><Plot rows={rows} x={label} series={[metric]} bars={!chronological}/></>
}
