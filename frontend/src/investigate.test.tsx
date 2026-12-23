// @vitest-environment jsdom
import {it,expect,vi,afterEach} from 'vitest'
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {Investigate} from './Analysis'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
function setup(agentSafe=false){
 const fetch=vi.fn(async(_url:string,_init:RequestInit)=>Response.json({ok:true}))
 vi.stubGlobal('fetch',fetch)
 render(<MemoryRouter initialEntries={['/investigate?month=2017-11']}><Investigate update={vi.fn()} enabled={false} agentSafe={agentSafe}/></MemoryRouter>)
 return {fetch,run:screen.getByText('Run investigation') as HTMLButtonElement,
   body:()=>JSON.parse(String(fetch.mock.calls[0][1].body))}
}
it.each(['revenue','late_pct','cancellation_pct'])('sends only the selected metric %s with the linked month',anomaly=>{
 const {run,body}=setup()
 expect(screen.queryByLabelText('Business question')).toBeNull()
 fireEvent.change(screen.getByLabelText('Focus'),{target:{value:anomaly}})
 fireEvent.click(run)
 expect(body()).toEqual({anomaly,month:'2017-11',save:false})
})
it('accepts an edited question alone, preserving month and excluding focus',async()=>{
 const {run,body,fetch}=setup()
 fireEvent.click(screen.getByText('By question'))
 expect(screen.queryByLabelText('Focus')).toBeNull()
 const input=screen.getByLabelText('Business question')
 fireEvent.change(input,{target:{value:'   '}})
 fireEvent.click(run)
 expect(fetch).not.toHaveBeenCalled()
 fireEvent.change(input,{target:{value:' How did revenue change? '}})
 fireEvent.click(run)
 expect(body()).toEqual({question:'How did revenue change?',month:'2017-11',save:false})
 await waitFor(()=>expect(run.disabled).toBe(false))
})
it('never submits a hidden question after switching back',()=>{
 const {run,body}=setup()
 fireEvent.click(screen.getByText('By question'))
 fireEvent.change(screen.getByLabelText('Business question'),{target:{value:'Revenue change?' }})
 fireEvent.click(screen.getByText('By metric'))
 fireEvent.change(screen.getByLabelText('Month (optional)'),{target:{value:''}})
 fireEvent.click(run)
 expect(body()).toEqual({anomaly:'revenue',month:null,save:false})
})
it('keeps the agent request separate',()=>{
 const {run,body,fetch}=setup(true)
 fireEvent.change(screen.getByLabelText('Execution'),{target:{value:'agent'}})
 fireEvent.change(screen.getByLabelText('Business question'),{target:{value:'Revenue change?' }})
 fireEvent.click(run)
 expect(fetch.mock.calls[0][0]).toBe('/api/v1/intelligence/agent')
 expect(body()).toEqual({question:'Revenue change?'})
})
