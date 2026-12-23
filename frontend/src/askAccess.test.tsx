// @vitest-environment jsdom
import {afterEach,beforeEach,it,expect,vi} from 'vitest'
import {cleanup,render,screen,fireEvent} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {Ask,Verify} from './Analysis'
import {suggestions} from './AnalystTools'
import {askAccess} from './askAccess'
import {privateAllowed,type S} from './service'

const disabledId='llama-3.3-70b-versatile'
const small='openai/gpt-oss-20b',large='openai/gpt-oss-120b'
const health:S['HealthResponse']={status:'ok',default_model:disabledId,db_ready:true,
  db_size_mb:169.07,table_counts:{orders:99441},groq_configured:true}
function model(id:string,label:string,account_verified:boolean):S['GroqModelInfo']{
  return {id,label,account_verified,availability_note:'',context_window:131072,recommended_for:''}
}
const catalog:S['ModelsResponse']={default_model:disabledId,account_verified:true,verification_status:'Verified from cache',
  models:[model(disabledId,'Llama 3.3',false),model('llama-3.1-8b-instant','Llama 3.1',false),
          model(large,'OpenAI GPT-OSS 120B',true),model(small,'OpenAI GPT-OSS 20B',true)]}
beforeEach(()=>{
  vi.stubEnv('VITE_PRIVATE_MODE','false')
  vi.stubEnv('VITE_LIVE_ASK','true')
})
afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.unstubAllEnvs()})

function ui(){
  render(<MemoryRouter><Ask {...askAccess(health,catalog)}/></MemoryRouter>)
  return {
    button:screen.getByRole('button',{name:'Run live query'}),
    example:screen.getByRole('button',{name:suggestions[0][1]}),
    select:screen.getByRole('combobox',{hidden:true}) as HTMLSelectElement,
  }
}
it('uses active models only and sends the selected ID on explicit submit',async()=>{
  const fetch=vi.fn(async(_url:string,_init:RequestInit)=>Response.json({answer:'Result from API',rows:[],columns:[],status:'ok'}))
  vi.stubGlobal('fetch',fetch)
  const {button,example,select}=ui()
  expect(select.value).toBe(small)
  expect([...Array.from(select.options)].map(o=>o.value)).toEqual([large,small])
  expect(button.matches(':disabled')).toBe(true)
  fireEvent.click(example)
  expect(screen.queryByText(/Database check/)).toBeNull()
  expect(screen.queryByLabelText('Analyst result')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(button)
  fireEvent.click(button)
  expect(await screen.findByText('Result from API')).toBeTruthy()
  expect(fetch).toHaveBeenCalledOnce()
  const [url,init]=fetch.mock.calls[0]
  expect(url).toBe('/api/v1/analyst/query')
  expect(init).toMatchObject({method:'POST',credentials:'same-origin',headers:{'X-Workspace-Request':'1'}})
  expect(JSON.parse(String(init.body))).toEqual({model:small,question:suggestions[0][1]})
})
it('respects an active default or falls back to the only enabled model',()=>{
  expect(askAccess(health,{...catalog,default_model:large})).toMatchObject({enabled:true,preferredId:large})
  expect(askAccess(health,{...catalog,models:catalog.models.slice(0,3)})).toMatchObject({enabled:true,preferredId:large})
})
it('passes through a manual selection and reports errors without automatic retries',async()=>{
  const fetch=vi.fn(async(_url:string,_init:RequestInit)=>Response.json({detail:'Rate limit reached'},{status:429}))
  vi.stubGlobal('fetch',fetch)
  const {button,select,example}=ui()
  fireEvent.click(example)
  fireEvent.change(select,{target:{value:large}})
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(button)
  expect((await screen.findByRole('alert')).textContent).toContain('Rate limit reached')
  expect(fetch).toHaveBeenCalledOnce()
  expect(JSON.parse(String(fetch.mock.calls[0][1].body)).model).toBe(large)
  expect(screen.queryByLabelText('Analyst result')).toBeNull()
})
it('prevents submission of an unverified model even if added to the menu',()=>{
  const fetch=vi.fn()
  vi.stubGlobal('fetch',fetch)
  const {select,button,example}=ui()
  fireEvent.click(example)
  select.add(new Option('Disabled',disabledId))
  fireEvent.change(select,{target:{value:disabledId}})
  fireEvent.click(button)
  expect(fetch).not.toHaveBeenCalled()
})
it('requires both readiness checks, a verified account and at least one active model',()=>{
  for(const result of [
    askAccess(),askAccess(health),askAccess(health,catalog,true),
    askAccess({...health,db_ready:false},catalog),askAccess({...health,groq_configured:false},catalog),
    askAccess(health,{...catalog,verification_status:'Public demo mode'}),
    askAccess(health,{...catalog,account_verified:false}),
    askAccess(health,{...catalog,models:catalog.models.slice(0,2)}),
    askAccess(health,{...catalog,models:[model('','',true)]}),
  ])expect(result.enabled).toBe(false)
})
it('keeps the broader private features gated separately',()=>{
  expect(askAccess(health,catalog).enabled).toBe(true)
  expect(privateAllowed(catalog)).toBe(false)
  render(<MemoryRouter><Verify enabled={privateAllowed(catalog)} models={catalog}/></MemoryRouter>)
  expect(screen.getByRole('button',{name:'Run live benchmark'}).matches(':disabled')).toBe(true)
  vi.stubEnv('VITE_LIVE_ASK','false')
  expect(askAccess(health,catalog).enabled).toBe(false)
})

it('lets people edit every suggestion or enter free text without automatic requests',async()=>{
  const fetch=vi.fn(async(_url:string,_init:RequestInit)=>Response.json({
    answer:'- The table contains **99,441** orders. – **Operational takeaway:** Review volume.\n- Check dates\n- Verify counts',
    rows:[[99441]],columns:['orders'],sql:'SELECT COUNT(*) FROM orders',status:'ok'}))
  vi.stubGlobal('fetch',fetch)
  const {button}=ui()
  const input=screen.getByRole('textbox') as HTMLTextAreaElement
  expect(input.value).toBe('')
  expect(suggestions.length).toBe(5)
  for(const [,text] of suggestions){
    fireEvent.click(screen.getByRole('button',{name:text}))
    expect(input.value).toBe(text)
    expect(document.activeElement).toBe(input)
    fireEvent.change(input,{target:{value:text+' In 2017 only.'}})
    expect(input.value).toContain('2017 only')
  }
  fireEvent.change(input,{target:{value:'Count all orders'}})
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(button)
  const result=await screen.findByLabelText('Analyst result')
  expect(JSON.parse(String(fetch.mock.calls[0][1].body)).question).toBe('Count all orders')
  expect(result.querySelector('strong')?.textContent).toBe('99,441')
  expect(result.textContent).not.toContain('**')
  expect(result.querySelector('h3')?.textContent).toBe('Operational takeaway')
  expect(result.querySelectorAll('.ask-answer li').length).toBe(3)
  expect(result.querySelector('details')?.open).toBe(false)
  expect(result.querySelector('.plot')).toBeNull()
  fireEvent.click(screen.getByRole('button',{name:suggestions[2][1]}))
  expect(screen.queryByLabelText('Analyst result')).toBeNull()
  expect(fetch).toHaveBeenCalledOnce()
})
it('charts grouped metrics when the response has no chart hint',async()=>{
  vi.stubGlobal('ResizeObserver',class { observe(){} disconnect(){} unobserve(){} })
  vi.stubGlobal('fetch',vi.fn(async()=>Response.json({answer:'Two states',rows:[['SP',12],['RJ',8]],columns:['state','orders'],status:'ok'})))
  const {example,button}=ui()
  fireEvent.click(example)
  fireEvent.click(button)
  const result=await screen.findByLabelText('Analyst result')
  expect(result.querySelector('.plot')).toBeTruthy()
  expect(result.textContent).toContain('Orders by State')
})
