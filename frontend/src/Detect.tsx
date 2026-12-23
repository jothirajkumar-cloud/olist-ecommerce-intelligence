import {MetricsHelp} from './MetricsHelp'
import {useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {AtlasLink,readFilters} from './AtlasPage'
import {MetricTrend} from './Visuals'
import {ArrowUpRight,CalendarDays,MapPin,Layers,ScanLine,ChartNoAxesCombined,ShoppingBag,Users,Truck} from 'lucide-react'
import {api,useLoad,type S} from './service'
import {Data,Export,Field,fields,fmt,Plot,Status,title} from './ui'

import {formatAmount,money,symbols,type Currency} from './display'
export {formatAmount} from './display'
function Amounts({amounts,currency}:{amounts:(number|string)[],currency:Currency}){
 return <dl className="fx-amounts">{['Revenue','Average order value'].map((label,i)=>
  <div key={label}><dt>{label} · {currency}</dt><dd>{formatAmount(amounts[i],currency)}</dd></div>
 )}</dl>
}
export function Exchange({amounts}:{amounts:number[]}){
 const [target,set]=useState<Currency>('BRL')
 const result=useLoad<S['Display']>()
 const d=result.data
 return <section className="panel"><label className="compact">Display currency<select value={target} onChange={e=>{set(e.target.value as Currency);result.clear()}}>{Object.entries(symbols).map(([code,symbol])=><option key={code} value={code}>{symbol} {code}</option>)}</select></label>
 <Amounts amounts={amounts} currency="BRL"/>
 {target!=='BRL'&&<form onChange={result.clear} onSubmit={e=>{
 e.preventDefault();const f=fields(e.currentTarget)
 result.run(()=>api('/intelligence/convert',{amounts_brl:amounts,max_age_days:+f.age,quote:{target:target as 'INR'|'USD',units_per_brl:f.rate,source:f.source,rate_date:f.date}}))
 }}><div className="row">
 <Field name="rate" label={target+' per BRL'}/><Field name="source" type="text"/><Field name="date" type="date" label="Rate date"/><Field name="age" label="Max age in days" value={30} max={36500} step="1"/><button disabled={result.busy}>Convert</button></div>
 <Status state={result}/>{d&&<div className="fx-result" role="status">
 {d.status==='expired'?<h3>Quote expired</h3>:d.converted&&<Amounts amounts={d.converted} currency={target}/>}
 <p>{d.note}</p>
 <details><summary>Exchange rate details</summary><Data value={{quote:d.quote,checked_on:d.checked_on}}/></details>
 </div>}</form>}</section>
}
function Intelligence(){
 const task=useLoad(()=>api('/intelligence/center'),'center')
 const d=task.data
 return <section className="panel"><h2>Marketplace alerts</h2><p>Full dataset · Independent of overview filters</p><Status state={task}/>
 {d&&<><Data value={d.alerts}/>{d.trend.filter(v=>v.anomaly).map(v=><Link className="pair" key={v.month} to={'/investigate?month='+v.month}>{v.month} · {v.anomaly_reason}<ArrowUpRight/></Link>)}
 <Data value={{largest_changes:d.largest_changes,contributions:d.contributions,monthly_evidence:d.trend,notes:d.notes}}/></>}</section>
}
function Analytics({query}:{query:string}){
 const task=useLoad(()=>api('/analytics/summary',undefined,query),query)
 const [dim,set]=useState('all')
 const d=task.data
 return <section className="panel"><h2>Business analytics</h2><Status state={task}/>
 {d&&<><div className="row"><select aria-label="Dimension" value={dim} onChange={e=>set(e.target.value)}>{['all',...Object.keys(d).filter(k=>k!=='filters_applied')].map(k=><option key={k} value={k}>{title(k)}</option>)}</select><Export path="/analytics/export" query={query+'&dimension='+dim}/></div>
 {['all','sales_revenue'].includes(dim)&&<Plot rows={d.sales_revenue.quarterly_series} x="quarter" series={['product_revenue_brl','freight_revenue_brl']} bars/>}
 <Data value={dim==='all'?d:d[dim as keyof typeof d]}/></>}</section>
}
export function Detect({username}:{username:string}){
 const [search,updateSearch]=useSearchParams()
 const filters=readFilters(search.toString())
 const [tab,choose]=useState('Overview')
 const [metric,select]=useState('revenue_brl')
 const query='?'+new URLSearchParams(filters)
 const task=useLoad(()=>api('/overview',undefined,query),query)
 const d=task.data,k=d?.kpis
 const [options,save]=useState<S['FilterOptions']>()
 const list=options||d?.filter_options
 const hour=new Date().getHours()
 return <>
 <h1>Good {hour<12?'morning':hour<17?'afternoon':'evening'}, {username}.</h1>
 <div className="tabs">{['Overview','Business analytics','Intelligence'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>choose(t)}>{t}</button>)}</div>
 {tab==='Intelligence'?<Intelligence/>:<>
 {list&&<div className="row filters">{(['date_range','region','category'] as const).slice(0,tab==='Overview'?3:2).map((key,i)=>{
 const Icon=[CalendarDays,MapPin,Layers][i]
 return <label className="compact" key={key}><Icon/><select aria-label={title(key)} value={filters[key]} onChange={e=>{save(list);updateSearch({...filters,[key]:e.target.value},{replace:true})}}>
 {list[(['date_ranges','regions','categories'] as const)[i]].map(v=><option key={v.value} value={v.value}>{v.value==='all'?['All dates','All regions','All categories'][i]:v.label.split(' (')[0]}</option>)}</select></label>})}
 {tab==='Overview'&&<Export path="/overview/export" query={query}/>}</div>}
 {tab==='Business analytics'?<Analytics query={'?'+new URLSearchParams({date_range:filters.date_range,region:filters.region})}/>:<>
 <Status state={task}/>{task.error&&<button onClick={()=>task.run()}>Retry</button>}
 {d&&k&&<>
 <section className="metrics">{[
 {name:'Total revenue',value:money(k.total_revenue_brl),icon:ChartNoAxesCombined,trend:d.revenue_trends.map(v=>v.revenue_brl),delta:k.revenue_delta_pct},
 {name:'Orders',value:fmt(k.total_orders),icon:ShoppingBag,trend:d.revenue_trends.map(v=>v.orders),delta:k.orders_delta_pct},
 {name:'Unique customers',value:fmt(k.unique_customers),icon:Users},
 {name:'On-time delivery',value:fmt(k.on_time_delivery_pct,'_pct'),icon:Truck}
 ].map(m=><div key={m.name}><span><m.icon/>{m.name}</span><b>{m.value}</b>{m.trend&&<MetricTrend values={m.trend} delta={m.delta}/>}</div>)}</section>
 <MetricsHelp/>
 <AtlasLink data={d} query={query}/>
 <div className="split"><div className="space-y-5">
 <section className="panel"><div className="between"><h2>Monthly performance</h2><div className="switch">{['revenue_brl','orders'].map(v=><button key={v} aria-pressed={metric===v} onClick={()=>select(v)}>{title(v)}</button>)}</div></div>
 <Plot rows={d.revenue_trends} x="month" series={[metric]}/><details><summary>Monthly data</summary><Data value={d.revenue_trends}/></details></section>
 <section className="panel"><h2>Top categories</h2>{d.top_categories.slice(0,6).map(c=><div className="rank" key={c.category_key}><span>{c.category_label}</span><div><i style={{width:c.revenue_brl/Math.max(1,...d.top_categories.map(a=>a.revenue_brl))*100+'%'}}/></div><b>{money(c.revenue_brl)}</b></div>)}
 <Data value={{categories:d.top_categories,regions:d.region_shares,states:d.state_sales,order_statuses:d.order_statuses,all_metrics:k}}/></section></div>
 <aside><h2><ScanLine/> Evidence</h2>{!k.total_orders&&<p>No orders match these filters.</p>}{d.data_highlights.map(h=><article key={h.title}><h3>{h.title}</h3><p className="claim">{h.detail}</p></article>)}
 <Link className="action" to="/investigate">Investigate a month <ArrowUpRight/></Link>
 <h3>Source</h3><p>Olist · Brazil · BRL including freight</p><Data value={{applied_filters:d.filters_applied}}/></aside></div>
 <Exchange key={query} amounts={[k.total_revenue_brl,k.average_order_value_brl]}/></>}
 </>}</>}
 </>
}
