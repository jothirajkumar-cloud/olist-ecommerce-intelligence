// @vitest-environment jsdom
import {it,expect,beforeEach,afterEach,vi} from 'vitest'
import {render,screen,cleanup,fireEvent,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {Verify} from './Analysis'
import {SummaryView} from './Evaluation'
import {ResultMetrics} from './ResultMetrics'
import {comparison,elapsed,evaluationAccess,historyQuery,readSummary,tokenText,verifiedRun,type Summary} from './benchmarkData'
import {privateAllowed,type S} from './service'

const small='openai/gpt-oss-20b', large='openai/gpt-oss-120b', off='unverified'
const catalog:S['ModelsResponse']={
  account_verified:true,verification_status:'Local catalog',default_model:large,
  models:[large,off,small].map(id=>({id,label:id,recommended_for:'Test',context_window:8000,account_verified:id!==off,availability_note:''}))
}
const ready:S['HealthResponse']={status:'ok',default_model:large,db_ready:true,groq_configured:true,db_size_mb:101,table_counts:{orders:99441}}
const local='127.0.0.1'
const access=()=>evaluationAccess(ready,catalog,false,local)
const summary:Summary={
  has_results:true,total_runs:2,models_evaluated:2,reference_failed_runs:0,execution_success_pct:100,correctness_pct:50,avg_latency_ms:5498.06,
  model_summaries:[{model:small,total_runs:1,correctness_pct:100,execution_success_pct:100,avg_latency_ms:5600},
    {model:large,total_runs:1,correctness_pct:0,execution_success_pct:100,avg_latency_ms:3300}],
  results:[{model:small,question:'Count all orders',sql:'SELECT COUNT(*) FROM orders',correct:true,token_usage:{total_tokens:2792},total_latency_ms:5498.06}]
}
const history=()=>screen.getByRole('button',{name:'Saved results'})
const create=()=>screen.getByRole('button',{name:'New benchmark'})
const view=()=>screen.getByRole('button',{name:'View results'})
const run=()=>screen.getByRole('button',{name:'Run live benchmark'}) as HTMLButtonElement
const permission=()=>screen.getByRole('checkbox') as HTMLInputElement
const setup=(state=access())=>render(<MemoryRouter><Verify {...state}/></MemoryRouter>)
const mock=(f:()=>Promise<Response>=async()=>Response.json(summary))=>{
  const spy=vi.fn((_path:string,_init:RequestInit)=>f())
  vi.stubGlobal('fetch',spy)
  return spy
}
beforeEach(()=>{
  vi.stubEnv('VITE_PRIVATE_MODE','false')
  vi.stubEnv('VITE_LIVE_ASK','true')
  vi.stubEnv('VITE_BENCHMARKS','true')
})
afterEach(()=>{cleanup();vi.unstubAllEnvs();vi.unstubAllGlobals();vi.restoreAllMocks()})

it('keeps public, off-host, failed, unavailable and build-disabled portals locked',()=>{
  const fetch=mock()
  expect(privateAllowed(catalog)).toBe(false)
  expect(access().live?.enabled).toBe(true)
  const denied=[
    evaluationAccess(ready,catalog,false,'example.test'),evaluationAccess(ready,catalog,true,local),
    evaluationAccess(ready,{...catalog,verification_status:'Public demo mode'},false,local),
    evaluationAccess(undefined,catalog,false,local),evaluationAccess(ready,undefined,false,local)
  ]
  vi.stubEnv('VITE_BENCHMARKS','false')
  for(const a of [...denied,access()]){
    expect(a.enabled).toBe(false)
    const ui=setup(a)
    expect(run().disabled).toBe(true)
    expect(screen.queryByRole('button',{name:'View results'})).toBeNull()
    ui.unmount()
  }
  expect(fetch).not.toHaveBeenCalled()
})
it('allows a history read with no key but still prevents a live submission',async()=>{
  const fetch=mock()
  setup(evaluationAccess({...ready,groq_configured:false},catalog,false,local))
  fireEvent.click(view())
  await screen.findByLabelText('Benchmark results')
  expect(fetch.mock.calls[0][0]).toBe('/api/v1/evaluation/benchmark/results')
  expect(fetch.mock.calls[0][1].body).toBeUndefined()
  fireEvent.click(create())
  expect(screen.getByRole('status').textContent).toContain('no Groq key')
  expect(run().disabled).toBe(true)
  expect(fetch).toHaveBeenCalledTimes(1)
})
it('selects one verified question by default and sends exactly one approved POST',async()=>{
  const fetch=mock()
  setup()
  fireEvent.click(create())
  const model=screen.getByLabelText('Model') as HTMLSelectElement
  expect(model.value).toBe(small)
  expect(Array.from(model.options).map(v=>v.value)).toEqual([large,small])
  expect((screen.getByLabelText('Questions') as HTMLSelectElement).value).toBe('1')
  expect(run().disabled).toBe(true)
  fireEvent.click(run())
  fireEvent.click(permission())
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(run())
  fireEvent.click(run())
  expect(run().disabled).toBe(true)
  expect((history() as HTMLButtonElement).disabled).toBe(true)
  expect(await screen.findByLabelText('Benchmark results')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(1)
  const [url,b]=fetch.mock.calls[0]
  expect(url).toBe('/api/v1/evaluation/benchmark/run')
  expect(b).toMatchObject({method:'POST',credentials:'same-origin',headers:{'X-Workspace-Request':'1'}})
  expect(JSON.parse(String(b.body))).toEqual({models:[small],limit_questions:1})
  expect(permission().checked).toBe(false)
  expect(screen.queryByRole('button',{name:'Export CSV'})).toBeNull()
  expect(run().disabled).toBe(true)
})
it('requires fresh consent for a model or count change and rejects invalid inputs',async()=>{
  const fetch=mock()
  setup()
  fireEvent.click(create())
  fireEvent.click(permission())
  fireEvent.change(screen.getByLabelText('Model'),{target:{value:large}})
  expect(run().disabled).toBe(true)
  fireEvent.click(permission())
  fireEvent.change(screen.getByLabelText('Questions'),{target:{value:'15'}})
  expect(permission().checked).toBe(false)
  for(const n of [0,-1,1.1,NaN,16])expect(verifiedRun(access(),small,n)).toBeNull()
  expect(verifiedRun(access(),off,1)).toBeNull()
  expect(verifiedRun({...access(),enabled:false},small,1)).toBeNull()
  fireEvent.click(permission())
  fireEvent.click(run())
  await screen.findByLabelText('Benchmark results')
  expect(JSON.parse(String(fetch.mock.calls[0][1].body))).toEqual({models:[large],limit_questions:15})
})
it('encodes the history query and applies the same filters to export only after a successful read',async()=>{
  const fetch=mock()
  const path='?model=openai%2Fgpt-oss-20b&search=May+%26+June'
  expect(historyQuery(small,' May & June ')).toBe(path)
  setup()
  fireEvent.change(screen.getByLabelText('Model'),{target:{value:small}})
  fireEvent.change(screen.getByLabelText('Search results'),{target:{value:' May & June '}})
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(view())
  const download=await screen.findByRole('button',{name:'Export CSV'})
  expect(fetch.mock.calls[0][0]).toBe('/api/v1/evaluation/benchmark/results'+path)
  fireEvent.click(download)
  expect(fetch.mock.calls[1][0]).toBe('/api/v1/evaluation/benchmark/export'+path)
  expect(fetch.mock.calls.every(([,b])=>!b.body)).toBe(true)
  fireEvent.change(screen.getByLabelText('Search results'),{target:{value:'new'}})
  expect(screen.queryByRole('button',{name:'Export CSV'})).toBeNull()
  expect(screen.queryByLabelText('Benchmark results')).toBeNull()
})
it('handles missing or unknown per-model fields without false measurements',()=>{
  expect(comparison([{},{}],'correctness_pct')).toEqual([])
  expect(comparison([{model:'A',correctness_pct:101},{model:'B',correctness_pct:90}],'correctness_pct')).toEqual([])
  expect(comparison([{model:'A',avg_latency_ms:0},{model:'B',avg_latency_ms:0}],'avg_latency_ms').map(p=>p.width)).toEqual([0,0])
  expect(tokenText({token_usage:{total_tokens:0}})).toBe('0 tokens')
  expect(tokenText({})).toBeUndefined()
  expect(tokenText({total_tokens:false})).toBeUndefined()
  expect(elapsed(69.16)).toBe('69.16 ms')
  expect(elapsed(NaN)).toBe('—')
  expect(()=>readSummary({...summary,correctness_pct:200})).toThrow()
  expect(()=>readSummary({...summary,results:[null as never]})).toThrow()
  expect(()=>readSummary({} as Summary)).toThrow()
})
it('shows reference failures, typed model comparisons, question SQL and reported tokens',()=>{
  render(<SummaryView summary={{...summary,reference_failed_runs:1}}/>)
  expect(screen.getByRole('status').textContent).toContain('1 reference check failed')
  const region=screen.getByLabelText('Benchmark results')
  expect(region.querySelector('dl')?.textContent).toContain('5.50 s')
  expect(region.querySelector('dl')?.textContent).toContain('50.00%')
  fireEvent.change(screen.getByLabelText('Compare'),{target:{value:'avg_latency_ms'}})
  expect(region.querySelector('.ev-bar')?.textContent).toContain('5.60 s')
  expect(region.textContent).toContain('2,792 tokens')
  expect(region.textContent).toContain('SELECT COUNT(*) FROM orders')
})
it('does not label empty results as a zero accuracy score',()=>{
  render(<SummaryView summary={{...summary,has_results:false,total_runs:0,models_evaluated:0,model_summaries:[],results:[]}}/>)
  expect(screen.getByRole('status').textContent).toContain('No saved runs')
  expect(document.querySelector('.ev-stats')).toBeNull()
})
it.each([
  ['timed out',async()=>{throw new DOMException('Timeout','TimeoutError')}],
  ['Rate limit',async()=>Response.json({detail:'Rate limit'},{status:429})],
  ['unexpected evaluation',async()=>Response.json({})]
] as const)('reports %s once and never resubmits on its own',async(text,respond)=>{
  const fetch=mock(respond)
  setup()
  fireEvent.click(create())
  fireEvent.click(permission())
  fireEvent.click(run())
  const alert=await screen.findByRole('alert')
  expect(alert.textContent).toContain(text)
  expect(alert.textContent).toContain('Check saved results')
  expect(fetch).toHaveBeenCalledOnce()
  expect(run().disabled).toBe(true)
})
it('shows single-row Ask results as BRL and count cards while preserving the result table',()=>{
  const data={status:'ok',columns:['distinct_orders','gross_bookings'],chart:{chart_type:'kpi'},token_usage:{total_tokens:2792},repaired:false} as S['AnalystQueryResponse']
  const rows=[{distinct_orders:99441,gross_bookings:15843553.24}]
  const ui=render(<ResultMetrics data={data} rows={rows}/>)
  expect(screen.getByText('R$ 15,843,553.24')).toBeTruthy()
  expect(within(screen.getByRole('table')).getByText('15,843,553.24')).toBeTruthy()
  expect(screen.getByText(/2,792 tokens reported/)).toBeTruthy()
  ui.rerender(<ResultMetrics data={{...data,truncated:true}} rows={rows}/>)
  expect(document.querySelector('.ev-stats')).toBeNull()
})
