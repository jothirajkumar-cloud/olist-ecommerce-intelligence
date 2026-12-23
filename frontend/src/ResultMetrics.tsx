import type {S} from './service'
import {Data,fmt,title} from './ui'
import {money,count} from './display'

function metricValue(key:string,value:number){
  // These unsuffixed Olist amounts are in the database currency. Do not
  // infer a currency from unrelated fields such as revenue growth.
  const name=key.toLowerCase().replaceAll(' ','_')
  if(/^(?:total_)?(?:gross_bookings|revenue|freight|average_order_value|aov)$/.test(name))return money(value)
  return fmt(value,name)
}

export function ResultMetrics({data,rows}:{data:S['AnalystQueryResponse'],rows:Record<string,unknown>[]}){
  const keys=data.columns??[]
  if (data.status!=='ok'||data.chart?.chart_type!=='kpi'||data.truncated||rows.length!==1||
      !keys.length||keys.length>6||new Set(keys).size!==keys.length||
      !keys.every(k=>Number.isFinite(rows[0][k])))return <Data value={rows}/>
  const tokens=data.token_usage?.total_tokens
  return <div className="ev-kpi">
    <dl className="ev-stats">{keys.map(key=><div key={key}>
      <dt>{title(key)}</dt><dd>{metricValue(key,rows[0][key] as number)}</dd>
    </div>)}</dl>
    {Number.isFinite(tokens)&&<p>{count(tokens!)} tokens reported · {data.repaired?'SQL repaired':'No SQL repair'}</p>}
    <details><summary>Result table</summary><Data value={rows}/></details>
  </div>
}
