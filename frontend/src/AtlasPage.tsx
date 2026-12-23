import {SignOut} from './Access'
import {useMemo} from 'react'
import {Link,useLocation,useNavigate} from 'react-router-dom'
import {ArrowRight,Globe2,RefreshCw} from 'lucide-react'
import {SalesAtlas,type SalesRow} from './sales-atlas/SalesAtlas'
import {Logo,Mini} from './sales-atlas/Parcel'
import {api,useLoad,type S} from './service'
import {normalize,rank,percent} from './sales-atlas/data'

type Filters={date_range:string;region:string;category:string}
export function readFilters(search:string): Filters {
  const params=new URLSearchParams(search)
  return {
    date_range:params.get('date_range')||'all',
    region:params.get('region')||'all',
    category:params.get('category')||'all'
  }
}
export function stateRows(data:Pick<S['OverviewResponse'],'state_sales'>):SalesRow[] {
  return data.state_sales.map(r=>({
    code:r.state, revenue:r.revenue_brl, orders:r.orders, customers:r.unique_customers
  }))
}
function names(data:S['OverviewResponse'],filters:Filters){
  const opts=data.filter_options
  const lookup=(values:Record<string,string>[],value:string)=>
    value==='all'?'':values.find(v=>v.value===value)?.label?.split(' (')[0]||value
  const period=lookup(opts.date_ranges,filters.date_range)||'All dates'
  const region = lookup(opts.regions,filters.region)
  const category = lookup(opts.categories,filters.category)
  const scope=[region && 'Region / '+region,category && 'Category / '+category].filter(Boolean).join(' / ')
  return {period,scope}
}

export function AtlasLink({data,query}:{data:S['OverviewResponse'];query:string}){
  const ordered=rank(normalize(stateRows(data)).rows,'revenue')
  if(!ordered.length) return null
  const top=ordered[0]
  const label=top.share===null?'State sales':percent(top.share)+' of reported revenue in '+top.code
  return <Link className="atlas-launch" to={'/atlas'+query}>
    <div className="atlas-minis" aria-hidden="true">{ordered.slice(0,3).map(r=><Mini key={r.code} code={r.code}/>)}</div>
    <div><strong>Explore the sales atlas</strong><span>{label}</span></div>
    <ArrowRight/>
  </Link>
}

export function AtlasPage({sample=false}:{sample?:boolean}){
  const {search}=useLocation()
  const navigate=useNavigate()
  const filters=readFilters(search)
  const query='?'+new URLSearchParams(filters).toString()
  const task=useLoad(()=>api('/overview',undefined,query),query)
  const rows=useMemo(()=>task.data?stateRows(task.data):[],[task.data])
  const dashboard='/detect'+query
  if(!task.data) return <main className="atlas-wait">
    <div className="sa-brand"><Logo/> E-Commerce<SignOut/></div>
    <div className="atlas-wait-content">
      <div className="atlas-minis" aria-hidden="true"><Mini code="SP"/><Mini code="RJ"/><Mini code="MG"/></div>
      {task.error?<><h1>Sales data is unavailable</h1>
        <p role="alert">{task.error}</p>
        <p>Check the local API connection, then retry.</p></>:<h1 role="status">Loading state sales…</h1>}
      <div className="row">
        {task.error&&<button type="button" onClick={()=>task.run()}><RefreshCw/> Retry</button>}
        {!sample&&<Link className="action" to={dashboard}>Open dashboard <ArrowRight/></Link>}
      </div>
    </div>
  </main>
  const {period,scope}=names(task.data,filters)
  return <main className="atlas-root">
    <SalesAtlas rows={rows} period={period} sample={sample} filterLabel={scope} accountControl={<SignOut/>} onClose={sample?undefined:()=>navigate(dashboard)}/>
  </main>
}

export function AtlasNav(){
  const {pathname,search}=useLocation()
  return <Link className="atlas-nav" to={'/atlas'+(pathname==='/detect'?search:'')}><Globe2/>Sales atlas</Link>
}
