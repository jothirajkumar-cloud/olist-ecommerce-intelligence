// @vitest-environment jsdom
import {it,expect,afterEach,vi} from 'vitest'
import {render,screen,cleanup,fireEvent} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {CustomerView,DeliveryView,SellerView} from './Insights'
import {Investigate} from './Analysis'
import {fmt} from './ui'
import {money,pct} from './display'
import type {S} from './service'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
const customers:S['Customers']={
 currency:'BRL',reference_date:'2018-10-17',rules:'Delivered orders only.',median_spend_brl:107.78,
 segments:[['high_value',13285],['inactive',65963],['loyal',804],['regular',13306]].map(([key,n])=>({
  customers:Number(n),segment:String(key),monetary_brl:100.5,mean_frequency:1.031503,mean_recency_days:116.603839
 }))
}
const sellers:S['Sellers']={currency:'BRL',rules:'Test',sellers:[
 {seller:'abcdef0123456789abcdef0123456789',orders:1132,revenue_brl:249640.7,cancellation_pct:0.088339,late_pct:null,measured_deliveries:1124,elevated_risk:null},
 {seller:'sellerB',orders:1806,revenue_brl:235539.96,cancellation_pct:0.110742,late_pct:2.8,measured_deliveries:1772,elevated_risk:false}
]}
const delivery:S['Delivery']={currency:'BRL',as_of:'2018-10-17T17:30:18',validation_start:'2018-06-01',validation_orders:18603,brier_score:0.05306567629096208,baseline_brier:0.05253815021319939,beats_baseline:false,state_promise_brier:0.053675,overall_probability:0.081129,validation_missing_outcomes:368,notes:'Test',regions:[{region:'South',observations:430,probability:0.065,lower_95:.05,upper_95:.08}]}
it('respects currency precision without changing orders',()=>{
 expect(money(2296975.8)).toBe('R$ 2,296,975.80')
 expect(fmt(2296975.8,'total_revenue_brl')).toBe('R$ 2,296,975.80')
 expect(fmt(14148,'orders')).toBe('14,148')
 expect(money(0)).toBe('R$ 0.00')
 expect(pct(0.001)).toBe('<0.01%')
})
it('uses delivered buyer count and labels the segment shares',()=>{
 render(<CustomerView data={customers}/>)
 expect(screen.getByText(/93,358 distinct buyers/)).toBeTruthy()
 for(const s of ['High Value','70.66%','14.23%','0.86%','14.25%','R$ 107.78'])expect(screen.getByText(s)).toBeTruthy()
 expect(screen.getAllByText('116.6')).toHaveLength(4)
})
it('renders no fabricated shares for an empty group',()=>{
 render(<CustomerView data={{...customers,segments:[]}}/>)
 expect(screen.getByText(/No customers/)).toBeTruthy()
})
it('sorts the existing seller list and keeps the full ID',()=>{
 const {container}=render(<SellerView data={sellers}/>)
 const first=()=>container.querySelector('.seller-row summary') as HTMLElement
 expect(first().textContent).toContain('0.09%')
 expect(first().textContent).toContain('R$ 249,640.70')
 fireEvent.click(first())
 expect(screen.getByText(sellers.sellers[0].seller)).toBeTruthy()
 fireEvent.change(screen.getByLabelText('Rank by'),{target:{value:'orders'}})
 expect(first().textContent).toContain('sellerB')
 fireEvent.change(screen.getByLabelText('Rank by'),{target:{value:'late_pct'}})
 expect(first().textContent).toContain('2.80%')
 expect(sellers.sellers[0].orders).toBe(1132)
})
it('separates a measured rate from a Brier loss and shows interval bounds',()=>{
 render(<DeliveryView data={delivery}/>)
 for(const value of ['Baseline scored better','0.053066','0.052538','8.11%','6.50%','5.00% – 8.00%','18,603','368'])expect(screen.getByText(value)).toBeTruthy()
 expect(screen.getByText(/1.00% higher/)).toBeTruthy()
})
it.each([[.03,.04,'Model scored better'],[0,0,'Scores are tied'],[.02,0,'Baseline scored better'],[null,null,'Comparison unavailable']] as const)('handles scores %s and %s',(model,baseline,text)=>{
 const {container}=render(<DeliveryView data={{...delivery,baseline_brier:baseline,brier_score:model,overall_probability:null,beats_baseline:model==null||baseline==null?null:model<baseline}}/>)
 expect(screen.getByText(text)).toBeTruthy()
 expect(container.textContent).not.toMatch(/Infinity|NaN/)
})
it('keeps the original backend contract for all three reports',async()=>{
 const fetch=vi.fn(async(url:string)=>Response.json(url.includes('customers')?customers:url.includes('sellers')?sellers:delivery))
 vi.stubGlobal('fetch',fetch)
 render(<MemoryRouter><Investigate enabled={false} agentSafe={false} update={vi.fn()}/></MemoryRouter>)
 for(const [tab,content] of [['Customers','High Value'],['Sellers','R$ 249,640.70'],['Delivery risk','Baseline scored better']]){
  fireEvent.click(screen.getByRole('button',{name:tab}))
  expect(await screen.findByText(content)).toBeTruthy()
 }
 expect(fetch.mock.calls.map(args=>args[0])).toEqual(['/api/v1/intelligence/customers','/api/v1/intelligence/sellers?limit=20','/api/v1/intelligence/delivery-risk'])
})
