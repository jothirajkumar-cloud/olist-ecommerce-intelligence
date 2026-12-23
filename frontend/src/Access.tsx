import {createContext,useContext,useEffect,useRef,useState,type FormEvent,type ReactNode} from 'react'
import {ArrowRight,Eye,EyeOff,LockKeyhole,LogOut,Rotate3D,ShieldCheck} from 'lucide-react'
import {Logo,Parcel,shade} from './sales-atlas/Parcel'
import {Sky} from './sales-atlas/Motion'
import './access.css'

type Active={authenticated:true,username:string,expiresIn:number,sample:boolean}
type Guest={authenticated:false,sample:boolean}
type Session=Active|Guest
type Account=Pick<Active,'username'|'sample'> & {signOut:()=>void}
const SessionContext=createContext<Account|null>(null)
export const useAccount=()=>useContext(SessionContext)

export function SignOut(){
  const account=useAccount()
  if(!account)return null
  return <button type="button" className="sign-out" onClick={account.signOut} title="Sign out" aria-label="Sign out">
    <LogOut aria-hidden="true"/><span>Sign out</span>
  </button>
}

async function session(method:'GET'|'POST'|'DELETE',credentials?:{username:string,password:string}):Promise<Session>{
  const result=await fetch('/api/session',{
    method,credentials:'same-origin',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(15000),
    headers:{'X-Workspace-Request':'1',...(credentials?{'Content-Type':'application/json'}:{})},
    body:credentials?JSON.stringify(credentials):undefined,
  })
  if(!result.ok){
    if(result.status===429)throw new Error('Too many attempts. Wait a minute and try again.')
    if(result.status===401)throw new Error('Check your username and password and try again.')
    throw new Error('The private server could not complete this request.')
  }
  if(method==='DELETE')return {authenticated:false,sample:false}
  const value=await result.json()
  if(typeof value?.authenticated!=='boolean'||typeof value.sample!=='boolean'||
    (value.authenticated&&(typeof value.username!=='string'||!Number.isFinite(value.expiresIn)||value.expiresIn<0))||
    (method==='POST'&&!value.authenticated))throw new Error('The server did not confirm your session.')
  return value
}

function EntryArtwork(){
  return <div className="sa-atlas entry-art" style={shade('SP')}>
    <div className="sa-sky"><Sky/>
      <svg className="flight-line" viewBox="0 0 820 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path d="M-75 652 C120 677 269 648 355 430 S591 118 684 212 S622 347 614 258 S763 107 904 117"
          fill="none" stroke="#4870ad" strokeWidth="1.6" strokeDasharray="6 8"/>
        <path d="M-16 0l11-2 8-16h4L4-2l12 .3q6 .5 6 2t-6 2L4 3 7 19H3l-8-16-11-1-4 5h-2l2-7-2-7h2z"
          transform="translate(650 177) rotate(-38) scale(.76)" fill="#133d83"/>
      </svg>
    </div>
    <div className="parcel-display">
      <div className="sa-cast"/>
      <div className="sa-enter"><Parcel code="SP"/></div>
    </div>
    <div className="entry-hint"><Rotate3D aria-hidden="true"/>Drag to rotate</div>
  </div>
}

function Entry({children}:{children:ReactNode}){
  return <main className="entry">
    <div className="entry-left">
      <div className="entry-brand"><Logo/>E-Commerce</div>
      <section className="entry-form">{children}</section>
      <div className="entry-note"><ShieldCheck aria-hidden="true"/>Private workspace</div>
    </div>
    <EntryArtwork/>
  </main>
}

function SignIn({sample,expired,onOpen}:{sample:boolean;expired:boolean;onOpen:(value:Active)=>void}){
  const [visible,show]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const field=useRef<HTMLInputElement>(null)
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    if(busy)return
    const values=new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try{
      const value=await session('POST',{username:String(values.get('username')).trim(),password:String(values.get('password'))})
      if(value.authenticated)onOpen(value)
    }catch(reason){
      setError(reason instanceof Error && reason.name==='Error'?reason.message:'Connection lost. Check the private server and try again.')
      setBusy(false)
      show(false)
      if(field.current){field.current.value='';field.current.focus()}
    }
  }
  return <Entry>
    <h1>Sign in</h1>
    <p>{expired?'Your session ended. Sign in to continue.':sample?'Open the practice atlas with sample data.':'Open your sales atlas and analytics dashboard.'}</p>
    <form onSubmit={submit} method="post" action="/api/session">
      <label htmlFor="owner-name">Username</label>
      <input id="owner-name" name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} required maxLength={40}/>
      <label htmlFor="owner-pass">Password</label>
      <div className="entry-pass">
        <input id="owner-pass" ref={field} type={visible?'text':'password'} name="password" autoComplete="current-password" required maxLength={256}/>
        <button type="button" aria-label={visible?'Hide password':'Show password'} onClick={()=>show(v=>!v)}>
          {visible?<EyeOff aria-hidden="true"/>:<Eye aria-hidden="true"/>}
        </button>
      </div>
      {error&&<p role="alert">{error}</p>}
      <button className="enter-workspace" disabled={busy} type="submit">{busy?'Signing in…':'Sign in'}<ArrowRight aria-hidden="true"/></button>
    </form>
    <details><summary><LockKeyhole aria-hidden="true"/>Need help signing in?</summary>
      <p>Use the account you created in the terminal when you first started this app. Only the owner can sign in.</p>
    </details>
  </Entry>
}

export function Access({children}:{children:ReactNode}){
  const [current,set]=useState<Session>()
  const [problem,fail]=useState<'connection'|'logout'|null>(null)
  const [expired,expire]=useState(false)
  const sequence=useRef(0)
  const channel=useRef<BroadcastChannel|null>(null)
  const exitPending=useRef(false)
  function guest(timedOut=false){
    if(timedOut && exitPending.current)return
    sequence.current++
    set(was=>({authenticated:false,sample:was?.sample??false}))
    expire(timedOut)
    fail(null)
    exitPending.current=false
  }
  async function check(){
    if(exitPending.current)return
    const seq=++sequence.current
    try{
      const status=await session('GET')
      if(seq===sequence.current){set(status);fail(null)}
    }catch{
      if(seq===sequence.current){set(undefined);fail('connection')}
    }
  }
  function open(status:Active){
    sequence.current++
    set(status);expire(false);fail(null)
  }
  async function signOut(){
    if(exitPending.current&&!problem)return
    exitPending.current=true
    sequence.current++
    const sample=current?.sample??false
    set({authenticated:false,sample})
    fail(null)
    try{
      await session('DELETE')
      channel.current?.postMessage('signed-out')
      guest()
    }catch{fail('logout')}
  }
  useEffect(()=>{
    void check()
    const closed=()=>guest(true)
    const notices=typeof window.BroadcastChannel==='function'?new window.BroadcastChannel('atlas-access'):null
    channel.current=notices
    if(notices)notices.onmessage=e=>{if(e.data==='signed-out')guest()}
    window.addEventListener('atlas:session-ended',closed)
    return ()=>{sequence.current++;notices?.close();window.removeEventListener('atlas:session-ended',closed)}
  },[])
  useEffect(()=>{
    if(!current?.authenticated)return
    const timer=window.setTimeout(()=>guest(true),current.expiresIn*1000)
    const verify=()=>{if(!document.hidden)void check()}
    const restore=(e:PageTransitionEvent)=>{if(e.persisted)void check()}
    document.addEventListener('visibilitychange',verify)
    window.addEventListener('pageshow',restore)
    return ()=>{
      clearTimeout(timer)
      document.removeEventListener('visibilitychange',verify)
      window.removeEventListener('pageshow',restore)
    }
  },[current])
  if(problem){
    const logout=problem==='logout'
    return <Entry><h1>{logout?'Sign-out incomplete':'Server unavailable'}</h1>
      <p role="alert">{logout?'Retry sign-out or stop the local server to end all sessions.':'Start the private server and open http://127.0.0.1:8001 in this browser.'}</p>
      <button type="button" className="enter-workspace" onClick={logout?signOut:check}>{logout?'Retry sign-out':'Try again'}</button>
    </Entry>
  }
  if(!current||exitPending.current)return <div role="status" className="entry-loading">{exitPending.current?'Signing out…':'Checking your session…'}</div>
  if(!current.authenticated)return <SignIn sample={current.sample} expired={expired} onOpen={open}/>
  return <SessionContext.Provider value={{username:current.username,sample:current.sample,signOut}}>{children}</SessionContext.Provider>
}
