import {createPortal} from 'react-dom'
import {useEffect,useRef,useState,type ReactNode,type Dispatch,type SetStateAction} from 'react'
import {ChevronDown,Bookmark,Calculator,MessageSquare,PenLine,History,RotateCcw} from 'lucide-react'
import {config,interpret,calculate,type V,type Result,type Card} from './engine'
import {CurrencyPicker,useCurrency} from './Currency'
import {displayValues,inputUnit,priceField,questionFor,type InputUnits} from './inputs'
import type {Currency} from '../src/money'
import {AuthorCredit,Evaluation} from './Reports'
import {Investigate,Checks} from './Analysis'
import {SalesAtlas} from '../src/sales-atlas/SalesAtlas'
import {data} from './Data'
import {go,type Page} from './navigation'

// Save the original request with a result. The same inputs can be rendered
// in any currency, including after navigating away from the workspace.
type Request={page:Page,input:V|string,unit:Currency}
function evaluate({page,input,unit}:Request,target:Currency){
  return typeof input==='string'?interpret(page,input,unit,target):calculate(page,input,unit,target)
}
function summary(card:Card){
  return [card.value,card.answer,...(card.details||[]).map(r=>r.join(' · '))].join(' ')
}
export type Saved={title:string,detail:string,status:string,request?:Request}
type Save=(title:string,detail:string,request?:Request)=>void
type Book={saved:Saved[],update:Dispatch<SetStateAction<Saved[]>>}
type Report=(tab:number,metric:number)=>ReactNode
type Mode='ask'|'numbers'|'note'
function Output({card,save,request}:{card:Card,save:Save,request:Request}){
  return <section className="p-card w-output">
    <div className="p-row"><h2>{card.name}</h2><span className="d-muted">{card.stored?'GPT-OSS 20B · Saved answer':'Calculated in this browser'}</span></div>
    {card.value&&<strong className="w-total">{card.value}</strong>}
    <p className="d-lead">{card.answer}</p>
    {card.details&&<dl className="d-neutral">{card.details.map(([a,b])=><div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl>}
    {card.calculation&&<details><summary>{card.stored?'Generated SQL':'View calculation'}</summary>{card.stored?<pre><code>{card.calculation}</code></pre>:<p>{card.calculation}</p>}</details>}
    <button className="d-light" onClick={()=>save(card.name,summary(evaluate(request,'BRL').card!),request)}><Bookmark/>Save to Remember</button>
  </section>
}
function Notebook({saved,update}:Book){
  const {currency}=useCurrency()
  return <section className="p-card w-notes"><h2>Saved decisions</h2>
    {!saved.length&&<p className="d-lead">No decisions yet. Write a note or save a result from another tab.</p>}
    <div className="d-list">{saved.map((s,i)=><article key={s.title+s.detail}>
      <div className="p-row"><h3>{s.title}</h3><span>{s.status}</span></div><p>{s.request?summary(evaluate(s.request,currency).card!):s.detail}</p>
      <div className="d-tools d-subrow">{['Approved','Deferred','Declined'].map((status,k)=><button key={status} className="d-light" aria-pressed={s.status===status} onClick={()=>update(r=>r.map((v,j)=>j===i?{...v,status}:v))}>{['Approve','Defer','Decline'][k]}</button>)}
        <button className="d-light" onClick={()=>update(r=>r.filter((_,j)=>i!==j))}>Remove</button></div>
    </article>)}</div>
  </section>
}
type LiveResult=Result&{request?:Request}
function Panels({r,save,report}:{r:LiveResult,save:Save,report:Report}){
  const {currency}=useCurrency()
  const [tab,select]=useState(r.tab||0)
  return <>
    {r.card&&r.request&&<Output card={evaluate(r.request,currency).card!} request={r.request} save={save}/>}
    {r.view==='detect'&&report(r.tab||0,r.metric||0)}
    {r.view==='investigate'&&<Investigate tab={tab} select={select} save={save} metric={r.metric}/>}
    {r.view==='verify'&&<Evaluation initial={r.metric} showSQL={!!r.tab}/>}
    {r.view==='check'&&<Checks/>}
  </>
}
function Fields({page,v,set}:{page:Page,v:V,set:(k:string,a:string)=>void}){
  const {symbol}=useCurrency()
  function number(k:string,name:string,optional=false){
    const label=priceField(page,k,v)?name+' ('+symbol+')':name
    const integer=/^(n[AB]?|capacity)$/.test(k)||page==='investigate'&&/^(start|end)$/.test(k)||page==='predict'&&k!=='growth'&&v.metric!=='bookings'
    return <label key={k}>{label}<input name={k} autoComplete="off" type="text" inputMode={integer?'numeric':k==='growth'||page==='verify'?'text':'decimal'} placeholder={optional?'Optional':undefined} maxLength={20} value={v[k]||''} onChange={e=>set(k,e.target.value)}/></label>
  }
  function choice(k:string,label:string,choices:string[][]){
    return <label>{label}<span className="d-select"><select name={k} value={v[k]||choices[0][0]} onChange={e=>set(k,e.target.value)}>{choices.map(([key,value])=><option key={key} value={key}>{value}</option>)}</select><ChevronDown/></span></label>
  }
  return <div className="w-inputs">
    {page==='predict'&&<div className="w-grid">
      {choice('metric','Forecast',[['orders','Orders'],['bookings','Gross bookings ('+symbol+')']])}
      {choice('method','Starting point',[['last','Latest month'],['both','Two-month average']])}
    </div>}
    {config[page].fields!.map(([group,inputs])=><fieldset className="w-grid" key={group}>
      <legend>{group}</legend>
      {inputs.filter(([k])=>k!=='prior'||v.method==='both').map(([k,n])=>number(k,n))}
    </fieldset>)}
    {page==='optimize'&&<div className="w-grid">
      {choice('goal','Goal',[['revenue','Highest revenue'],['rate','Lowest cancellation rate']])}
      {number('limit','Max cancellations (%)',true)}
    </div>}
  </div>
}
export function Workbench({page,saved,update,report}:Book&{page:Page,report:Report}){
  const {currency}=useCurrency()
  const t=config[page]
  const initial=t.direct?'numbers':'ask'
  const [mode,choose]=useState<Mode>(initial)
  const [v,setV]=useState<V>({})
  const [units,setUnits]=useState<InputUnits>({})
  const [typedUnit,setTypedUnit]=useState<Currency>(currency)
  const [question,type]=useState('')
  const [note,write]=useState('')
  const [expanded,toggle]=useState(false)
  const [error,warn]=useState('')
  const [result,show]=useState<LiveResult|null>(null)
  const [revision,bump]=useState(0)
  const target=useRef<HTMLDivElement>(null)
  const root=useRef<HTMLDivElement>(null)
  const drawer=useRef<HTMLButtonElement>(null)
  const [showBook,viewBook]=useState(page==='remember'&&saved.length>0)
  const dirty=Boolean(question||note||Object.keys(v).length||error||result||showBook)
  const numeric=mode==='numbers',memo=mode==='note'
  function clearAnswer(){show(null);warn('');viewBook(false)}
  function switchMode(next:Mode){choose(next);clearAnswer();toggle(false)}
  function reset(){
    switchMode(initial);type('');write('');setV({});setUnits({})
    requestAnimationFrame(()=>{root.current?.querySelector<HTMLElement>('textarea,input')?.focus({preventScroll:true})})
  }
  function edit(key:string,value:string){
    clearAnswer()
    if(key==='metric'){
      // These fields change meaning between order counts and booking values.
      setUnits({...units,latest:currency,prior:currency})
    }else if(priceField(page,key,v)){
      setUnits({...units,[key]:currency})
    }
    setV({...v,[key]:value})
  }
  function reveal(r:LiveResult){
    show(r);warn('');toggle(false);viewBook(r.view==='list');bump(n=>n+1)
  }
  const save:Save=(title,detail,request)=>{
    update(all=>all.some(x=>x.title===title&&x.detail===detail)?all:[{title,detail,request,status:'Pending'},...all])
    if(page==='remember'){write('');reveal({view:'list'})}
    else go('remember')
  }
  function run(example?:string){
    const ask=example??question
    if(example){type(example);setTypedUnit('BRL');choose('ask')}
    try{
      if(!example&&memo){
        if(!note.trim())throw Error('Write a decision before saving.')
        save('Decision note',note.trim());return
      }
      const unit=example?'BRL':numeric?inputUnit(page,v,units,currency):typedUnit
      const request:Request={page,unit,input:!example&&numeric?displayValues(page,v,units,unit):ask}
      const result=evaluate(request,currency)
      reveal(result.card?{...result,request}:result)
    }catch(e){show(null);viewBook(false);warn(e instanceof Error?e.message:'Check your inputs.')}
  }
  useEffect(()=>{
    if(!revision)return
    if(result?.view==='atlas'){window.scrollTo(0,0);return}
    const el=target.current
    if(el){
      el.focus({preventScroll:true})
      const top=el.getBoundingClientRect().top
      if(top>window.innerHeight*.63||top<65)el.scrollIntoView?.({block:'start'})
    }
  },[revision])
  if(result?.view==='atlas')return createPortal(<div className="w-map"><SalesAtlas currency={currency} accountControl={<CurrencyPicker/>} footerCredit={<AuthorCredit/>} rows={data.atlas} initialMetric={result.measure} initialState={result.state} period="Olist · 2016–2018" onClose={()=>{reset();window.scrollTo(0,0)}}/></div>,document.body)
  const button=(key:Mode,label:string,icon:ReactNode)=><button type="button" aria-pressed={mode===key} onClick={()=>switchMode(key)}>{icon}{label}</button>
  return <div className="w-main" ref={root}>
    <div className="w-start">
      <div className="w-heading">
        <h1>{t.title}</h1>
        {dirty&&<button type="button" className="w-reset" onClick={reset}><RotateCcw/>Clear</button>}
      </div>
      {page!=='ask'&&<p className="w-description">{t.help}</p>}
      <form className="p-card w-card" autoComplete="off" onSubmit={e=>{e.preventDefault();run()}}>
        {t.fields&&<div className="w-modes" role="group" aria-label="Input method">
          {button('ask','Ask a question',<MessageSquare/>)}
          {button('numbers',page==='remember'?'Check capacity':'Enter numbers',<Calculator/>)}
          {page==='remember'&&button('note','Write a note',<PenLine/>)}
        </div>}
        {numeric?<Fields page={page} v={displayValues(page,v,units,currency)} set={edit}/>:<div className="w-question">
          <label htmlFor="w-query">{memo?'What decision would you like to save?':t.prompt}</label>
          {page==='ask'&&<p>{t.help}</p>}
          <textarea id="w-query" rows={3} autoComplete="off" value={memo?note:typedUnit===currency?question:questionFor(page,question,typedUnit,currency)} maxLength={500} placeholder={memo?'Write your decision…':page==='atlas'?'Type a state or question…':'Type your question…'} onChange={e=>{clearAnswer();if(memo)write(e.target.value);else{type(e.target.value);setTypedUnit(currency)}}} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!memo&&!e.nativeEvent.isComposing){e.preventDefault();run()}}} />
        </div>}
        {error&&<p className="w-error" role="alert">{error}</p>}
        <div className="w-controls">
          <button className="w-toggle" type="button" ref={drawer} onClick={()=>toggle(!expanded)} aria-expanded={expanded} aria-controls="w-examples">Examples <ChevronDown/></button>
          <button className="p-open" type="submit" disabled={memo?!note.trim():numeric?!Object.keys(v).some(k=>!['method','metric','goal'].includes(k)&&v[k].trim()):!question.trim()}>{memo?'Save note':numeric&&page==='detect'?'Compare':t.action}</button>
        </div>
        <div id="w-examples" hidden={!expanded} className="w-examples" onKeyDown={e=>{if(e.key==='Escape'){toggle(false);drawer.current?.focus()}}}>
          {expanded&&t.examples.map(q=><button type="button" key={q} onClick={()=>run(q)}><MessageSquare/>{questionFor(page,q,'BRL',currency)}</button>)}
        </div>
      </form>
      {page==='remember'&&!!saved.length&&!showBook&&<button type="button" className="d-light w-saved" onClick={()=>reveal({view:'list'})}><History/>View saved decisions</button>}
    </div>
    {(result||showBook)&&<div tabIndex={-1} ref={target} className="w-result" role="region" aria-label="Results" aria-live="polite">
      {result&&<Panels key={revision} r={result} save={save} report={report}/>}
      {showBook&&<Notebook saved={saved} update={update}/>}
    </div>}
  </div>
}
