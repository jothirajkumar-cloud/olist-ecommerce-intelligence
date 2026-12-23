import {useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {LayoutDashboard,MessagesSquare,ScanSearch,ChartSpline,SlidersHorizontal,Waypoints,ShieldCheck,History,Database,Menu,X,Globe2,ChartNoAxesCombined,MapPin,ShoppingBag,Wallet,Download,ChevronDown,BookOpen} from 'lucide-react'
import {Logo} from '../src/sales-atlas/Parcel'
import {SalesAtlas} from '../src/sales-atlas/SalesAtlas'
import {states,type StateCode} from '../src/sales-atlas/brazil'
import {decimal} from '../src/money'
import {CurrencyProvider,CurrencyPicker,useCurrency} from './Currency'
import {num,lateRate} from './metrics'
import {useData} from './Data'
import {pct,share,change as signed} from './dataModel'

import areas from './states.json'
import {Business,Evaluation,Credit,Switch} from './Reports'
import {CaseStudy} from './CaseStudy'
import {go,readRoute,tabs,type Page,type Route} from './navigation'
import {Workbench,type Saved} from './Workbench'

import './style.css'
import './dashboard.css'
import './workbench.css'

const icons=[LayoutDashboard,MessagesSquare,ScanSearch,ChartSpline,SlidersHorizontal,Waypoints,ShieldCheck,History]
const regionsByState=areas.map(a=>states[a.code as StateCode])
const regions=[...new Set(regionsByState.map(a=>a.region))].sort()

function Breakdown({initial=0}:{initial?:number}){
  const {currency,money}=useCurrency()
  const {areasByState}=useData()
  const [region,change]=useState('All regions')
  const [metric,setMetric]=useState(initial)
  const ranked=areasByState.filter(a=>region==='All regions'||a.region===region)
  const measure=(s:typeof ranked[number])=>metric===0?s.revenueCents:metric===1?s.orders:s.revenueCents/(s.orders||1)
  ranked.sort((a,b)=>measure(b)-measure(a))
  const total=ranked.reduce((s,r)=>s+r.revenueCents,0)
  const orders=ranked.reduce((s,r)=>s+r.orders,0)
  function download(){
    const link=document.createElement('a')
    const rows=ranked.map(s=>[s.code,s.name,s.region,s.orders,decimal(s.revenueCents,currency),decimal(s.revenueCents/(s.orders||1),currency)].join(','))
    const csv=['State code,State,Region,Orders,Gross bookings '+currency+',Average order '+currency,...rows].join('\r\n')
    link.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}))
    link.download='olist-state-sales.csv'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),3000)
  }
  return <section className="p-card">
    <div className="p-row"><h2>State performance</h2>
      <div className="d-tools"><label className="d-select"><MapPin/><select aria-label="Region" value={region} onChange={e=>change(e.target.value)}>{['All regions',...regions].map(r=><option key={r}>{r}</option>)}</select><ChevronDown/></label>
      <button className="d-light" onClick={download}><Download/>Export CSV</button></div>
    </div>
    <div className="d-subrow p-row">
      <p aria-live="polite">{num(orders)} orders · {money(total)} in gross bookings</p>
      <Switch label="Rank states by" names={['Bookings','Orders','Average order']} index={metric} select={setMetric}/></div>
    <div className="p-scroll"><table className="d-rank"><thead><tr><th>State</th><th>Region</th><th>Orders</th><th>Gross bookings</th><th>Average order</th></tr></thead>
      <tbody>{ranked.map(s=><tr key={s.code}><td>{s.name}<div className="p-track"><div style={{width:100*measure(s)/(measure(ranked[0])||1)+'%'}}/></div></td>
      <td>{s.region}</td><td>{num(s.orders)}</td><td>{money(s.revenueCents)}</td><td>{money(s.revenueCents/(s.orders||1))}</td></tr>)}</tbody></table></div>
  </section>
}
function Detect({initial=0,metric=0}:{initial?:number,metric?:number}){
  const {money}=useCurrency()
  const [index,select]=useState(initial)
  const {all,top,oct,nov}=useData()
  const kpis=[
    {icon:ChartNoAxesCombined,title:'Gross bookings',amount:money(all.cents),field:'gross'},
    {icon:ShoppingBag,title:'Orders',amount:num(all.orders),field:'orders'},
    {icon:Wallet,title:'Average order',amount:money(all.cents/all.orders),field:'avg'},
    {icon:MapPin,title:'Leading state',amount:all.cents?top.name:'—',field:'state'}
  ]
  return <>
    <div className="d-tabs" role="group" aria-label="Dashboard views">
      {['Overview','Business analytics','Intelligence'].map((t,i)=><button key={t} aria-pressed={index===i} onClick={()=>select(i)}>{t}</button>)}
    </div>
    {index===0?<><section className="d-kpis" aria-label="All dates, 2016 to 2018">
      {kpis.map(({icon:Icon,title,amount})=><div key={title}><span><Icon/>{title}</span><strong>{amount}</strong></div>)}
    </section>
    <Business metric={metric}/></>:index===1?<Breakdown initial={metric}/>:<section className="p-card"><h2>Marketplace alerts</h2>
      <div className="d-list">
        <article><h3>Delivery performance</h3><p>The late rate changed from {pct(lateRate(oct))} in October to {pct(lateRate(nov))} in November. The change in late deliveries was {signed(nov.late-oct.late,num)}.</p><button className="d-link" onClick={()=>go('investigate')}>Investigate delivery risk</button></article>
        <article><h3>Average order value</h3><p>October averaged {money(oct.bookingsCents/oct.orders)} per order and November averaged {money(nov.bookingsCents/nov.orders)}. Test how order size and cancellations affect revenue.</p><button className="d-link" onClick={()=>go('simulate')}>Simulate a scenario</button></article>
        <article><h3>{all.cents?top.name+' accounted for '+share(top.revenueCents,all.cents)+' of gross bookings':'No bookings in the current totals'}</h3><p>Compare all 27 destinations by sales, orders or customers across the full period.</p><button className="d-link" onClick={()=>go('atlas')}>Explore sales atlas</button></article>
      </div>
    </section>}
  </>
}
function App(){
  const [page,show]=useState(readRoute)
  const [open,toggle]=useState(false)
  const [saved,update]=useState<Saved[]>([])
  const menu=useRef<HTMLButtonElement>(null)
  const main=useRef<HTMLElement>(null)

  const current=page==='case-study'?'Case Study':tabs.find(t=>t.toLowerCase()===page)??'Sales atlas'
  useEffect(()=>{
    const navigate=()=>{
      toggle(false)
      show(readRoute())
      window.scrollTo(0,0)
      requestAnimationFrame(()=>{main.current?.focus({preventScroll:true})})
    }
    window.addEventListener('hashchange',navigate)
    return ()=>window.removeEventListener('hashchange',navigate)
  },[])
  useEffect(()=>{
    document.title=current+' | Olist E-Commerce Intelligence'
    if(!open)return
    const escape=(e:KeyboardEvent)=>{if(e.key==='Escape'){toggle(false);menu.current?.focus()}}
    window.addEventListener('keydown',escape)
    return ()=>window.removeEventListener('keydown',escape)
  },[current,open])
  function closeCurrent(name:Route){
    if(page===name){
      toggle(false)
      main.current?.focus({preventScroll:true})
      window.scrollTo(0,0)
    }
  }
  return <CurrencyProvider><div className="p-site d-shell">
    <button className="d-skip" onClick={()=>main.current?.focus()}>Skip to workspace</button>
    <aside className="d-rail">
      <div className="d-brand"><Logo/>E-Commerce
        <button className="d-menu" ref={menu} aria-controls="workspaces" aria-expanded={open} onClick={()=>toggle(!open)}>{open?<X/>:<Menu/>}{open?'Close':'Menu'}</button>
      </div>
      <nav aria-label="Workspaces" id="workspaces" className={open?'expanded':''}>
        <a className="d-study" aria-current={page==='case-study'?'page':undefined} onClick={()=>closeCurrent('case-study')} href="#case-study"><BookOpen/>Case Study</a>
        <a className="d-atlas"  aria-current={page==='atlas'?'page':undefined} onClick={()=>closeCurrent('atlas')} href="#atlas"><Globe2/>Sales atlas</a>
        {tabs.map((name,i)=>{const Icon=icons[i],route=name.toLowerCase() as Page;return <a key={name} href={'#'+route} aria-current={page===route?'page':undefined} onClick={()=>closeCurrent(route)}><Icon/>{name}</a>})}
      </nav>
      <div className="d-owner"><span><BookOpen/></span><div>Interactive demo<small>Olist Brazil</small></div></div>
    </aside>
    <div className="d-body">
      <header className="d-head"><b>{current}</b><span><Database/>Olist Brazil</span><CurrencyPicker/></header>
      <main ref={main} id="workspace" className="p-wrap" tabIndex={-1}>{page==='case-study'?<CaseStudy/>:<Workbench key={page} page={page} saved={saved} update={update} report={(tab,metric)=><Detect initial={tab} metric={metric}/>}/>}</main><Credit/>
    </div>
  </div></CurrencyProvider>
}
createRoot(document.getElementById('root')!).render(<App/>)
