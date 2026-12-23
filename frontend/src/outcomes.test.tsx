// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,render,fireEvent,screen} from '@testing-library/react'
import {Scenario} from './Decisions'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it.each([false,true])('shows readable revenue and order values in outcome cards, optimize=%s',async opt=>{
 vi.stubGlobal('ResizeObserver',class {observe(){} disconnect(){} unobserve(){}})
 const result=(orders:number)=>({inputs:{orders,aov_brl:100,cancellation_pct:5},revenue_brl:orders*95,revenue_brl_exact:orders*95+'.00'})
 const response=opt?{options:[{...result(1100),name:'Campaign',violations:[],delta_brl_exact:'9500.00',change_pct:10}],recommended:['Campaign'],assumptions:['Example']}:
 {baseline:result(1000),alternative:result(1100),delta_brl:9500,delta_brl_exact:'9500.00',change_pct:10,assumptions:['Example']}
 vi.stubGlobal('fetch',vi.fn(async()=>Response.json(response)))
 const {container}=render(<Scenario opt={opt}/>)
 for(const field of container.querySelectorAll('fieldset input[type=number]'))fireEvent.change(field,{target:{value:'5'}})
 fireEvent.submit(container.querySelector('form')!)
 expect(await screen.findByText('R$ 104,500.00')).toBeTruthy()
 expect(screen.getByText('1,100')).toBeTruthy()
 expect(container.querySelectorAll('.outcome-card').length).toBe(opt?1:2)
 expect(container.querySelector('table')).toBeNull()
})
