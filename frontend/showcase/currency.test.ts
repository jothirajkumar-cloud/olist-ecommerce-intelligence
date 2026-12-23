import {it,describe,expect} from 'vitest'
import {amounts,currencyCodes,decimal,formatMoney} from '../src/money'
import {format,normalize,rank,csv} from '../src/sales-atlas/data'
import {data} from './Data'
import {interpret,calculate,config} from './engine'
import {displayValues,inputUnit,questionFor,questionUnit} from './inputs'
import type {Page} from './navigation'

describe('Currency display',()=>{
  it('formats the same unrounded gross bookings for all three currencies',()=>{
    expect(formatMoney(data.all.cents,'BRL')).toBe('R$ 15,843,553.24')
    expect(formatMoney(data.all.cents,'INR')).toBe('₹26,14,18,628.46')
    expect(formatMoney(data.all.cents,'USD')).toBe('$3,010,275.12')
    expect(formatMoney(data.nov.bookingsCents,'INR')).toBe('₹1,94,55,872.21')
    expect(amounts('INR').signedMoney(-1)).toBe('−₹0.17')
    expect(decimal(1,'USD')).toBe('0.00')
    expect(formatMoney(15000,'INR')).toBe('₹2,475.00')
    expect(formatMoney(247500,'BRL','INR')).toBe('R$ 150.00')
  })
  it('converts atlas money, keeps counts and exports currency-labelled data',()=>{
    const rows=rank(normalize(data.atlas).rows,'revenue')
    expect(format(rows[0].revenue,'revenue',false,'INR')).toBe('₹9,77,07,688.98')
    expect(format(rows[0].orders,'orders',false,'INR')).toBe('41,746')
    expect(csv(rows,'USD')).toContain('Revenue (USD)')
    expect(csv(rows,'INR')).toContain(',97707688.98,41746,')
  })
  it('keeps the original units of untouched inputs across repeated switches',()=>{
    const raw={n:'8,000',a:'156.30',r:'2'}
    const u={a:'BRL'} as const
    expect(displayValues('simulate',raw,u,'INR')).toEqual({...raw,a:'2578.95'})
    const usd=displayValues('simulate',raw,u,'USD')
    expect(usd.a).toBe('29.70')
    expect(inputUnit('simulate',raw,u,'USD')).toBe('BRL')
    expect(displayValues('simulate',raw,u,'BRL')).toEqual(raw)
    expect(calculate('simulate',raw,'BRL','USD').card?.value).toBe('$232,824.48')
    expect(displayValues('predict',{metric:'orders',latest:'8000'},{latest:'BRL'},'USD').latest).toBe('8000')
  })
  it('calculates typed values in the selected currency and honours explicit markers',()=>{
    expect(calculate('simulate',{n:'8000',a:'2475',r:'2'},'INR','BRL').card?.value).toBe('R$ 1,176,000.00')
    expect(interpret('ask','8,000 orders at ₹2,475 with 2% cancellations','USD').card?.value).toBe('$223,440.00')
    expect(interpret('ask','8,000 orders at 2475 with 2% cancellations','INR').card?.value).toBe('₹1,94,04,000.00')
    expect(interpret('predict','What if ₹1,00,000 in bookings grows by 10%?','INR').card?.value).toBe('₹1,10,000.00')
    expect(interpret('detect','compare sales from R$ 100 to R$ 120','INR').card?.answer).toContain('₹1,980.00')
    expect(interpret('verify','Compare $100 with $99','INR').card?.value).toBe('Difference of ₹86.84')
    expect(questionFor('detect','compare bookings from 100 to 120','BRL','INR')).toBe('compare bookings from ₹1,650.00 to ₹1,980.00')
    expect(()=>questionUnit('₹240 or $1','INR')).toThrow('one currency')
  })
  it('keeps source SQL intact and converts only the saved financial result',()=>{
    const q=config.ask.examples[0]
    const result=interpret('ask',q,'INR').card
    expect(result?.calculation).toBe(interpret('ask',q).card?.calculation)
    expect(result?.answer).toContain('₹1,90,30,509.30')
    expect(interpret('ask',q,'USD').card?.answer).toContain('$219,139.20')
  })
  for(const target of currencyCodes)it('runs all 45 original examples in '+target,()=>{
    for (const page of Object.keys(config) as Page[]) {
      for (const q of config[page].examples) {
        const r=interpret(page,q,'BRL',target)
        expect(r.card?.value||r.view).toBeTruthy()
        const preview=questionFor(page,q,'BRL',target)
        expect(interpret(page,preview,target).view).toBe(r.view)
        if(target!=='BRL'){
          expect(preview).not.toContain('R$')
          expect(JSON.stringify(r.card??{})).not.toContain('R$')
        }
      }
    }
  })
})
