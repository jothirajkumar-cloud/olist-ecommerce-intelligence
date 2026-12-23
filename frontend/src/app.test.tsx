// @vitest-environment jsdom
import {afterEach,it,expect,vi} from 'vitest'
import {cleanup,render,screen,fireEvent} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {Ask,Verify} from './Analysis'
import {Remember,Scenario} from './Decisions'
import {api,message} from './service'
import {Data} from './ui'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it('locks inference, benchmarking and decision memory without blocking replay',()=>{
 const fetch=vi.fn()
 vi.stubGlobal('fetch',fetch)
 render(<MemoryRouter><Ask enabled={false}/><Verify enabled={false}/><Remember enabled={false}/></MemoryRouter>)
 for(const name of ['Run live query','Run live benchmark','Load decisions']){
 const button=screen.getByRole('button',{name})
 expect(button.matches(':disabled')).toBe(true)
 fireEvent.click(button)
 }
 expect(screen.getByText('Replay').matches(':disabled')).toBe(false)
 expect(fetch).not.toHaveBeenCalled()
})
it('rejects missing and invalid scenario inputs',()=>{
 render(<Scenario/>)
 const orders=screen.getAllByLabelText('Orders')[0] as HTMLInputElement
 expect(orders.checkValidity()).toBe(false)
 fireEvent.change(orders,{target:{value:'2.5'}})
 expect(orders.checkValidity()).toBe(false)
})
it('shows empty records',()=>{
 render(<Data value={[]}/>)
 expect(screen.getByText('No records returned.')).toBeTruthy()
})
it('extracts validation locations',()=>{
 expect(message({detail:[{loc:['body','orders'],msg:'Out of range'}]})).toBe('orders Out of range')
})
it('recognizes application errors even with HTTP success',async()=>{
 vi.stubGlobal('fetch',async()=>Response.json({error:{message:'Rejected'}}))
 await expect(api('/health')).rejects.toThrow('Rejected')
})
it('surfaces server failures',async()=>{
 vi.stubGlobal('fetch',async()=>Response.json({detail:'Unavailable'},{status:503}))
 await expect(api('/overview')).rejects.toThrow('Unavailable')
})
it('shows timeouts and allows a retry',async()=>{
 vi.stubGlobal('fetch',async()=>{throw new DOMException('Timeout','TimeoutError')})
 render(<Remember enabled={false}/>)
 fireEvent.click(screen.getByText('Replay'))
 expect((await screen.findByRole('alert')).textContent).toContain('timed out')
 expect(screen.getByText('Replay').matches(':disabled')).toBe(false)
})
