// @vitest-environment jsdom
import {afterEach,it,expect,vi} from 'vitest'
import {cleanup,render,screen,fireEvent} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {Investigate} from './Analysis'
import {Remember,ReplaySummary} from './Decisions'
import type {S} from './service'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
const result:S['ReplayResult']={currency:'BRL',target_month:'2018-07',cutoff:'2018-06-30',predicted_brl:'1110718.99',predicted_orders:'6659.67',training:[],actual:{month:'2018-07',bookings_brl:'1058728.03',orders:6292},status:'scored',notes:[]}
it('shows July errors compared to actuals',()=>{
 const {container}=render(<ReplaySummary data={result}/>)
 expect(container.textContent).toContain('July 2018')
 expect(container.textContent).toContain('4.91%')
 expect(container.textContent).toContain('5.84%')
 expect(container.querySelectorAll('.replay-bar')).toHaveLength(4)
})
it.each([null,{month:'2018-07',bookings_brl:'0',orders:0}])('avoids invalid percentages with missing or zero actuals',actual=>{
 const {container}=render(<ReplaySummary data={{...result,actual}}/>)
 expect(container.textContent).not.toMatch(/NaN|Infinity|%/)
})
it('saves only by explicit request with agent disabled',async()=>{
 const fetch=vi.fn(async(_url:string,_options:RequestInit)=>Response.json({memory_id:'ABC'}))
 vi.stubGlobal('fetch',fetch)
 render(<MemoryRouter><Investigate enabled={false} agentSafe={false} memoryEnabled update={vi.fn()}/></MemoryRouter>)
 const box=screen.getByRole('checkbox') as HTMLInputElement
 expect(box.checked).toBe(false)
 fireEvent.click(box)
 fireEvent.click(screen.getByText('Run investigation'))
 expect(await screen.findByText(/Investigation saved/)).toBeTruthy()
 expect(JSON.parse(String(fetch.mock.calls[0][1].body)).save).toBe(true)
})
it('loads and appends a decision and refreshes the history',async()=>{
 const record={id:'abc',created_at:'2026-12-19T05:00Z',summary:'November report',decisions:[],verified_findings:[],recommendations:[]}
 const fetch=vi.fn(async(_url:string,_options:RequestInit)=>_options.method==='POST'?Response.json({decision:'defer'},{status:201}):Response.json([record]))
 vi.stubGlobal('fetch',fetch)
 render(<Remember enabled/>)
 fireEvent.click(screen.getByText('Load decisions'))
 fireEvent.change(await screen.findByLabelText('Decision'),{target:{value:'defer'}})
 fireEvent.click(screen.getByText('Record decision'))
 expect(await screen.findByText(/Decision recorded/)).toBeTruthy()
 expect(fetch.mock.calls[1][0]).toBe('/api/v1/intelligence/memory/abc/decisions')
 expect(JSON.parse(String(fetch.mock.calls[1][1].body))).toEqual({decision:'defer',note:''})
 expect(fetch).toHaveBeenCalledTimes(3)
})
