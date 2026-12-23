import {useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {BrowserRouter,NavLink,Routes,Route,Navigate,useLocation} from 'react-router-dom'
import {LayoutDashboard,MessagesSquare,ScanSearch,ChartSpline,SlidersHorizontal,Waypoints,ShieldCheck,History,Database,Menu,X} from 'lucide-react'
import {askAccess} from './askAccess'
import {evaluationAccess} from './benchmarkData'
import {Detect} from './Detect'
import {Investigate,Ask,Predict,Verify,type Report} from './Analysis'
import {Scenario,Remember} from './Decisions'
import {api,useLoad,privateAllowed} from './service'
import './style.css'
import './workspace.css'
import {AtlasNav,AtlasPage} from './AtlasPage'
import {Logo} from './sales-atlas/Parcel'
import {Access,SignOut,useAccount} from './Access'

const pages=['Detect','Ask','Investigate','Predict','Simulate','Optimize','Verify','Remember']
const icons=[LayoutDashboard,MessagesSquare,ScanSearch,ChartSpline,SlidersHorizontal,Waypoints,ShieldCheck,History]
function App(){
 const account=useAccount()!
 if(account.sample) return <AtlasPage sample/>
 return <Workspace username={account.username}/>
}
function Workspace({username}:{username:string}){
 const [report,update]=useState<Report>()
 const [open,set]=useState(false)
 const menu=useRef<HTMLButtonElement>(null)
 useEffect(()=>{
   if(!open)return
   function escape(e:KeyboardEvent){
     if(e.key==='Escape'){set(false);menu.current?.focus()}
   }
   window.addEventListener('keydown',escape)
   return ()=>window.removeEventListener('keydown',escape)
 },[open])
 const path=useLocation().pathname
 const atlas=path==='/' || path==='/atlas'
 useEffect(()=>{window.scrollTo(0,0);set(false)},[path])
 const health=useLoad(()=>api('/health'),atlas?undefined:'health')
 const models=useLoad(()=>api('/models'),atlas?undefined:'models')
 const enabled=privateAllowed(models.data)
 const ask=askAccess(health.data,models.data,!!(models.error||health.error))
 const demo=/public demo/i.test(models.data?.verification_status||'')
 const memoryEnabled=enabled||(
   import.meta.env.VITE_DECISION_MEMORY==='true' && !demo && !!models.data &&
   health.data?.db_ready===true && window.location.hostname==='127.0.0.1'
 )
 const evaluation=evaluationAccess(health.data,models.data,!!(models.error||health.error))
 if(atlas) return <AtlasPage/>
 const page=pages.find(v=>'/'+v.toLowerCase()===path)||'Detect'

 function content(){
 return [<Detect username={username}/>,<Ask {...ask}/>,<Investigate report={report} update={update} enabled={enabled} memoryEnabled={memoryEnabled} agentSafe={enabled||(demo&&health.data?.groq_configured===false)}/>,<Predict/>,<Scenario/>,<Scenario key="opt" opt/>,<Verify {...evaluation} report={report}/>,<Remember enabled={memoryEnabled}/>]
 }
 return <div className="shell">
 <a href="#workspace" className="skip">Skip to workspace</a>
 <div className="rail"><div className="brand"><Logo/>E-Commerce<button ref={menu} className="menu" aria-label="Workspaces" aria-expanded={open} onClick={()=>set(!open)}>{open?<X/>:<Menu/>}</button></div>
 <nav className={open?'show':''}><AtlasNav/>{pages.map((p,i)=>{const Icon=icons[i];return <NavLink key={p} to={'/'+p.toLowerCase()} onClick={()=>{set(false);window.scrollTo(0,0)}}><Icon/>{p}</NavLink>})}</nav>
 <footer><div className="avatar">{username[0].toUpperCase()}</div><div className="owner-label">{username}<small>Local workspace</small></div></footer></div>
 <div className="body"><header><b>{page}</b><span><Database/> Olist Brazil, 2016–2018</span><small>{health.data?.db_ready?'● ':''}{enabled?'Private mode':health.error||models.error?'API unavailable':ask.enabled?'Ask ready':'Restricted'}</small><SignOut/></header>
 <main id="workspace" tabIndex={-1}><Routes>{content().map((el,i)=><Route key={i} path={'/'+pages[i].toLowerCase()} element={el}/>)}<Route path="*" element={<Navigate to="/detect" replace/>}/></Routes></main></div></div>
}
createRoot(document.getElementById('root')!).render(<BrowserRouter><Access><App/></Access></BrowserRouter>)
