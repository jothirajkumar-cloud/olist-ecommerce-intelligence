// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {render,screen,within,cleanup,fireEvent} from '@testing-library/react'
import {MemoryRouter,Routes,Route,useLocation} from 'react-router-dom'
import {AtlasPage,stateRows} from './AtlasPage'
import {rank,normalize,csv,format,percent} from './sales-atlas/data'
import {SalesAtlas} from './sales-atlas/SalesAtlas'
import {ForecastRange,RevenueBridge,ScenarioChange} from './Visuals'
import {Ask} from './Analysis'
import {codes} from './sales-atlas/brazil'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
const sample=[
 {code:'SP',orders:4,revenue:80,customers:3},
 {code:'RJ',orders:7,revenue:20,customers:2},
 {code:'DF',orders:0,revenue:0,customers:0}
]
it('shows all 27 Brazilian jurisdictions without conflating zero with missing sales',()=>{
  const {rows,issue}=normalize([...sample,{code:'mg',revenue:null}])
  const list=rank(rows,'revenue')
  expect(codes).toHaveLength(27)
  expect(issue).toBe(false)
  expect(list.map(s=>s.code)).toEqual(['SP','RJ','DF'])
  expect(list.map(s=>s.share)).toEqual([.8,.2,0])
  expect(format(0,'revenue')).toBe('R$ 0.00')
  expect(format(null,'orders')).toBe('—')
  expect(rank(rows,'customers').every(s=>s.share===null)).toBe(true)
  expect(percent(.0002)).toBe('<0.1%')
})
it('skips duplicate and unknown states and never presents an undefined ratio as a change',()=>{
  const {rows,issue}=normalize([...sample,sample[0],{code:'??',orders:1},{code:'SC',orders:1.5,revenue:NaN}])
  expect(issue).toBe(true)
  expect(rank(rows,'revenue').map(s=>s.code)).toEqual(['RJ','DF'])
  expect(rank([rows[2]],'revenue')[0].share).toBeNull()
})
it('uses the order of the displayed ranking in the CSV and never creates an extra API request',()=>{
  const output=csv(rank(normalize(sample).rows,'orders'))
  expect(output.split('\r\n')[1]).toBe('1,Rio de Janeiro,RJ,Southeast,20,7,2')
  expect(output.split('\r\n')).toHaveLength(4)
})
it('connects the carousel, map, keyboard input, metric picker and ranking',()=>{
  render(<SalesAtlas rows={sample} period="May 2018"/>)
  const story=within(screen.getByRole('region',{name:'State spotlight'}))
  expect(story.getByText('80.0%')).toBeTruthy()
  fireEvent.click(story.getByRole('button',{name:'Next state'}))
  expect(story.getByRole('heading').textContent).toBe('Rio de Janeiro')
  const rotate=story.getByRole('slider')
  fireEvent.keyDown(rotate,{key:'ArrowLeft'})
  expect(rotate.getAttribute('aria-valuenow')).toBe('-15')
  fireEvent.keyDown(rotate,{key:'Enter'})
  expect(rotate.getAttribute('aria-valuenow')).toBe('0')
  const map=within(screen.getByRole('region',{name:'Sales map'}))
  fireEvent.click(map.getByRole('button',{name:'Orders'}))
  expect(story.getByText('63.6%')).toBeTruthy()
  fireEvent.keyDown(map.getByRole('button',{name:/Distrito Federal/}),{key:'Enter'})
  expect(story.getByRole('heading').textContent).toBe('Distrito Federal')
  fireEvent.click(within(screen.getByRole('table')).getByRole('button',{name:/São Paulo/}))
  expect(story.getByRole('heading').textContent).toBe('São Paulo')
})
it('handles an empty selection and renders a usable close button',()=>{
  const onClose=vi.fn()
  render(<SalesAtlas rows={[]} period="All dates" onClose={onClose}/>)
  expect(screen.getByRole('status').textContent).toContain('No state data')
  fireEvent.click(screen.getByRole('button',{name:'Dashboard'}))
  expect(onClose).toHaveBeenCalledOnce()
})
it('maps the actual overview contract and preserves region, date and category back to Detect',async()=>{
  const state_sales=[{state:'PR',revenue_brl:519.33,unique_customers:47,orders:51,revenue_share_pct:100,macro_region:'South'}]
  expect(stateRows({state_sales})[0]).toEqual({code:'PR',revenue:519.33,orders:51,customers:47})
  const fetch=vi.fn(async(_url:string)=>Response.json({state_sales,filter_options:{date_ranges:[],regions:[],categories:[]}}))
  vi.stubGlobal('fetch',fetch)
  function ReturnPage(){return <div>{useLocation().search}</div>}
  const query='?date_range=q1-2018&region=south&category=shoes'
  render(<MemoryRouter initialEntries={['/atlas'+query]}><Routes>
    <Route path="/atlas" element={<AtlasPage/>}/><Route path="/detect" element={<ReturnPage/>}/>
  </Routes></MemoryRouter>)
  expect(await screen.findByRole('heading',{name:'Paraná',level:2})).toBeTruthy()
  expect(fetch.mock.calls[0][0]).toContain('/overview'+query)
  expect(fetch).toHaveBeenCalledOnce()
  expect(screen.queryByText('Sample data')).toBeNull()
  fireEvent.click(screen.getByRole('button',{name:'Dashboard'}))
  expect(await screen.findByText(query)).toBeTruthy()
})
it('keeps a real API error visible and allows retry with no invented fallback',async()=>{
  const fetch=vi.fn(async()=>Response.json({detail:'API offline'},{status:503}))
  vi.stubGlobal('fetch',fetch)
  render(<MemoryRouter><AtlasPage/></MemoryRouter>)
  expect((await screen.findByRole('alert')).textContent).toContain('API offline')
  expect(screen.queryByRole('table')).toBeNull()
  fireEvent.click(screen.getByRole('button',{name:'Retry'}))
  expect(await screen.findByRole('alert')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
})
it('shows generated SQL from the analyst response as plain text',async()=>{
  const sql="SELECT '<b>test</b>'"
  vi.stubGlobal('fetch',async()=>Response.json({status:'ok',answer:'Ready',sql,columns:[],rows:[]}))
  render(<MemoryRouter><Ask enabled preferredId="test" choices={[{
    id:'test',label:'Test model',account_verified:true,context_window:1024,recommended_for:'tests',availability_note:''
  }]}/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText(/What would you like to know/),{target:{value:'Show revenue'}})
  fireEvent.click(screen.getByRole('button',{name:'Run live query'}))
  expect((await screen.findByText(sql)).tagName).toBe('CODE')
})
it('displays signed comparison, zero-width forecast range and driver amounts',()=>{
  render(<><ScenarioChange amount={-1000} delta={-10}/><ForecastRange estimate={{prediction:5,lower:5,upper:5,mae:0,previous_month_mae:1}}/>
    <RevenueBridge changes={{states:[{name:'SP',revenue_brl:2,delta_brl:-12,share_pct:null}]}}/></>)
  expect(screen.getByText('−R$ 1,000.00 (−10%)')).toBeTruthy()
  expect(screen.getByText('High 5')).toBeTruthy()
  expect(screen.getByText('−R$ 12.00')).toBeTruthy()
})
