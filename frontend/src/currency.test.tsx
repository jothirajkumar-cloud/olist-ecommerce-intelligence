// @vitest-environment jsdom
import {it,expect,vi,afterEach} from 'vitest'
import {cleanup,render,screen,fireEvent} from '@testing-library/react'
import {Exchange,formatAmount} from './Detect'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it('formats rupees in lakh and crore groups while retaining cents',()=>{
 expect(formatAmount('237653298.60','INR')).toBe('₹23,76,53,298.60')
 expect(formatAmount('2389.95','INR')).toBe('₹2,389.95')
 expect(formatAmount(100000,'INR')).toBe('₹1,00,000.00')
 expect(formatAmount(0,'INR')).toBe('₹0.00')
 expect(formatAmount('1234567.00','USD')).toBe('$1,234,567.00')
 expect(formatAmount(15843553.24,'BRL')).toBe('R$ 15,843,553.24')
})
it('keeps raw API amounts and clears old results when changing currencies',async()=>{
 const fetch=vi.fn(async(_url:string,_init:RequestInit)=>Response.json({status:'converted',converted:['237653298.60','2389.95'],note:'Practice rate'}))
 vi.stubGlobal('fetch',fetch)
 const {container}=render(<Exchange amounts={[15843553.24,159.33]}/>)
 const select=screen.getByRole('combobox')
 fireEvent.change(select,{target:{value:'INR'}})
 fireEvent.change(screen.getByLabelText('INR per BRL'),{target:{value:'15'}})
 fireEvent.submit(container.querySelector('form')!)
 expect(await screen.findByText('₹23,76,53,298.60')).toBeTruthy()
 expect(screen.getByText('₹2,389.95')).toBeTruthy()
 expect(JSON.parse(String(fetch.mock.calls[0][1].body))).toMatchObject({amounts_brl:[15843553.24,159.33],quote:{target:'INR',units_per_brl:'15'}})
 fireEvent.change(select,{target:{value:'USD'}})
 expect(screen.queryByText('₹2,389.95')).toBeNull()
})
