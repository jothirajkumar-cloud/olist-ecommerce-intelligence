import {it, expect} from 'vitest'
import {spec, check, initForm, adjust, groups, type Group} from './forms'
import {examples, derive, totals, withTotals} from './dataModel'
import {answer} from './questions'

it('accepts all prefilled fields and keeps exact values when applying without changes',()=>{
  for (const group of Object.keys(groups) as Group[]) {
    const count=spec(examples,group,0).labels?.length??1
    for(let i=0;i<count;i++){
      const s=spec(examples,group,i)
      const result=check(s,initForm(s))
      expect(result.data,group+' row '+i+' '+JSON.stringify(result.errors)+' '+result.error).toEqual(examples)
    }
  }
})
it('preserves totals for small, zero-value and large sales and keeps customers within orders',()=>{
  for(const orders of [1,10,1328,99441,10000000]){
    for(const cents of [0,1,123456789,1000000000000]){
      const data=withTotals(examples,orders,cents)
      expect(totals(data.areas)).toEqual({orders,cents})
      expect(data.areas.every(a=>a.customers<=a.orders&&(a.orders||!a.revenueCents))).toBe(true)
    }
  }
})
it('accepts the average first and recalculates for new order counts',()=>{
  const s=spec(examples,'totals',0)
  let v=adjust(examples,'totals',0,initForm(s),'avg','150','gross')
  v=adjust(examples,'totals',0,v,'orders','8,000','avg')
  expect(v.gross).toBe('1200000.00')
  const data=check(s,v).data!
  expect(derive(data).all).toEqual({orders:8000,cents:120000000})
  expect(data.months).toEqual(examples.months)
  expect(answer('How many orders?',derive(data)).value).toBe('8,000')
  expect(answer('Average order value?',derive(data)).value).toBe('R$ 150.00')
})
it('prevents invalid orders and impossible deliveries',()=>{
  const s=spec(examples,'totals',0)
  for(const orders of ['','-3','x','1.25','0','10000001'])expect(check(s,{...initForm(s),orders}).data).toBeUndefined()
  const m=spec(examples,'months',1)
  expect(check(m,{...initForm(m),late:'10000'}).error).toContain('Late deliveries')
})
it('answers custom inputs and excludes unsupported calculations',()=>{
  const ask=(q:string)=>answer(q,derive(examples))
  expect(ask('8000 orders at 150 with 2% cancellations').value).toBe('R$ 1,176,000.00')
  expect(ask('8000 × 150').value).toBe('1,200,000.00')
  expect(ask('November 2017 orders').value).toBe('7,544')
  expect(ask('500 orders at 10 with 120% cancellations').value).toBe('')
  expect(ask('500 orders at -10').value).toBe('')
})
